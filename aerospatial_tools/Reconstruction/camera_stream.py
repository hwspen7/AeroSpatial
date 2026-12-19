"""Incremental VIO worker for a trusted local calibrated producer."""
import argparse
from contextlib import contextmanager, nullcontext
from copy import copy
from io import BytesIO
from hashlib import sha256
from hmac import compare_digest
import json
from math import prod
from pathlib import Path
from secrets import token_bytes
from sqlite3 import DatabaseError
import sys
from time import perf_counter_ns
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED, ZIP_STORED
from zlib import error as CompressionError

import numpy as np

from aerospatial_tools.camera_replay import tracks
from aerospatial_tools.capture_sync import (check_continuity, check_enrolled_capture, load_live_source,
                                             proof_for_frames, read_proven_archive)
from aerospatial_tools.Transport.inertial_clock import (check_restored_inertial_clock, inertial_identity,
                                                        verify_inertial_batch)
from aerospatial_tools.process_memory import (RSS_SCOPES, ResidentMemoryGuard, budget_allocation,
                                              check_host_budgets, resident_memory_guard)
from aerospatial_tools.Observation.capture_mount import RIGID_BODY_MOUNT, rigid_body_mount
from aerospatial_tools.incremental_vio import CalibratedFrame, IncrementalVIO, StereoObservation
from aerospatial_tools.Validation.sensor_modes import (SensorModeError, infer_input_mode,
                                                        match_mode, require_mode)
from aerospatial_tools.tracking_status import VisualTrackingLost
from aerospatial_tools.tracking_recovery import (RecoveryCatalogRevoked, pin_recovery_catalog,
                                                recover_tracking, verify_recovery_snapshot)


FRAME_FIELDS = {'receipt_ns', 'exposure_ns', 'uncertainty_ns', 'luma', 'body_from_camera', 'depth_m'}
INITIAL_FIELDS = FRAME_FIELDS | {'calibration', 'clock_domain', 'imu_mount', 'intrinsics',
                                 'enu_from_body0', 'velocity0', 'bias0'}
BATCH_FIELDS = FRAME_FIELDS | {'calibration', 'imu_ns', 'imu'}
STEREO_FIELDS = {'right_luma', 'right_exposure_ns', 'right_uncertainty_ns'}
STEREO_INITIAL = (INITIAL_FIELDS - {'depth_m'}) | STEREO_FIELDS | {'stereo_baseline_m'}
STEREO_BATCH = (BATCH_FIELDS - {'depth_m'}) | STEREO_FIELDS
IMU_TIME_FIELDS = {'imu_source_ns','imu_uncertainty_ns'}
MAX_ARCHIVE_BYTES = 256 * 1024**2
MAX_LINE = 1024


@contextmanager
def _archive(path, fields, *, sensor_mode=None, anchor_with_expected_imu=False):
    # Both passes use one opened file, so atomic replacement cannot mix versions.
    with (BytesIO(path) if isinstance(path, bytes) else path.open('rb')) as stream:
        with ZipFile(stream) as archive:
            items = archive.infolist()
            names = {i.filename for i in items}
            if len(items) != len(names) or sum(i.file_size for i in items) > MAX_ARCHIVE_BYTES:
                raise ValueError('unexpected or oversized camera archive members')
            if sensor_mode is not None and all(name.endswith('.npy') for name in names):
                actual=infer_input_mode((name[:-4] for name in names),
                                        anchor_with_expected_imu=anchor_with_expected_imu)
                match_mode(sensor_mode,actual)
            if not any(names == {f'{k}.npy' for k in schema} for schema in fields):
                raise ValueError('unexpected or oversized camera archive members')
            for item in items:
                if item.compress_type not in (ZIP_DEFLATED, ZIP_STORED) or item.flag_bits & 1:
                    raise ValueError('unsupported camera archive encoding')
                with archive.open(item) as payload:
                    version = np.lib.format.read_magic(payload)
                    parser = {(1, 0): np.lib.format.read_array_header_1_0,
                              (2, 0): np.lib.format.read_array_header_2_0}.get(version)
                    if parser is None:
                        raise ValueError('unsupported camera ndarray header')
                    header_at = payload.tell()
                    prefix_size = 2 if version == (1, 0) else 4
                    prefix = payload.read(prefix_size)
                    if len(prefix) != prefix_size or int.from_bytes(prefix, 'little') > 4096:
                        raise ValueError('invalid or oversized camera ndarray header')
                    payload.seek(header_at)
                    shape, _, dtype = parser(payload, max_header_size=4096)
                    if (len(shape) > 4 or any(n < 0 for n in shape) or dtype.kind not in 'uifU'
                            or prod(shape) * dtype.itemsize != item.file_size - payload.tell()):
                        raise ValueError('camera ndarray shape, type or storage length mismatch')
        stream.seek(0)
        with np.load(stream, allow_pickle=False, max_header_size=4096) as data:
            yield data


def read_frames(data, minimum, maximum):
    receipt, time, error = (np.asarray(data[k]) for k in ('receipt_ns', 'exposure_ns', 'uncertainty_ns'))
    images, transforms = (np.asarray(data[k]) for k in ('luma', 'body_from_camera'))
    if (images.ndim != 3 or not minimum <= len(images) <= maximum
            or any(v.shape != (len(images),) for v in (receipt, time, error))
            or transforms.shape != (len(images), 4, 4)):
        raise ValueError('invalid camera stream frame batch')
    if 'depth_m' in data.files:
        depth = np.asarray(data['depth_m'])
        if depth.shape != images.shape:
            raise ValueError('aligned depth shape mismatch')
        return [CalibratedFrame(*args) for args in zip(receipt, time, error, images, transforms, depth)]
    right, rt, ru = (np.asarray(data[key]) for key in ('right_luma', 'right_exposure_ns', 'right_uncertainty_ns'))
    if right.shape != images.shape or rt.shape != time.shape or ru.shape != error.shape:
        raise ValueError('stereo frame batch shape mismatch')
    return [CalibratedFrame(r, t, u, im, transform, None, StereoObservation(ri, ti, ui))
            for r, t, u, im, transform, ri, ti, ui in zip(receipt, time, error, images, transforms,
                                                        right, rt, ru)]


def _file(folder, name):
    candidate = folder / name
    if (not name or Path(name).name != name or candidate.suffix != '.npz'
            or candidate.is_symlink() or not candidate.is_file()):
        raise ValueError('expected an NPZ filename inside the input directory')
    return candidate


def _open_segment(path, *, checkpoint=False, require_exposure_proof=False, proof_directory=None,
                  sensor_mode=None):
    proof = None
    if require_exposure_proof:
        path,proof = read_proven_archive(path,MAX_ARCHIVE_BYTES,proof_directory=proof_directory)
    extra = {'first_from_enu','max_features'} if checkpoint else set()
    with _archive(path,(INITIAL_FIELDS | extra,STEREO_INITIAL | extra),sensor_mode=sensor_mode,
                  anchor_with_expected_imu=True) as data:
        if (str(data['clock_domain']) != 'host-monotonic'
                or rigid_body_mount(data['imu_mount']) != RIGID_BODY_MOUNT):
            raise ValueError('requires mapped exposure times and rigidly mounted IMU')
        version = np.asarray(data['calibration'])
        if version.shape or version.dtype.kind != 'U' or not str(version).strip():
            raise ValueError('missing calibration version')
        calibration = str(version)
        first, = read_frames(data, 1, 1)
        measured = None if proof is None else proof_for_frames(proof,[first],calibration)
        stereo = first.stereo is not None
        baseline = np.asarray(data['stereo_baseline_m']) if stereo else None
        if stereo and (baseline.shape or baseline.dtype.kind != 'f'):
            raise ValueError('stereo baseline must be a scalar in meters')
        estimator = IncrementalVIO(data['intrinsics'], first, data['enu_from_body0'],
                                   data['velocity0'], data['bias0'], tracks,
                                   stereo_baseline_m=float(baseline) if stereo else None,
                                   max_features=int(data['max_features'].item()) if checkpoint else None)
        if checkpoint:
            from aerospatial_tools.visual_inertial import _transform
            estimator._first_from_enu = _transform(data['first_from_enu']).copy()
        schema, scale = ((STEREO_BATCH,STEREO_BATCH | IMU_TIME_FIELDS), 'calibrated-sparse-stereo-m') if stereo else ((BATCH_FIELDS,BATCH_FIELDS | IMU_TIME_FIELDS), 'aligned-depth-m')
    result = estimator, schema, scale, calibration, int(first.exposure_ns)
    return (*result,measured) if require_exposure_proof else result


def _checkpoint(estimator, calibration):
    f = estimator._anchor
    fields = dict(receipt_ns=[f.receipt_ns], exposure_ns=[f.exposure_ns], uncertainty_ns=[f.uncertainty_ns],
                  luma=f.image[None], body_from_camera=f.body_from_camera[None], calibration=calibration,
                  clock_domain='host-monotonic', imu_mount=RIGID_BODY_MOUNT, intrinsics=estimator._k,
                  enu_from_body0=estimator._body, velocity0=estimator._velocity, bias0=estimator._bias,
                  first_from_enu=estimator._first_from_enu, max_features=estimator._max_features)
    if f.stereo is None:
        fields['depth_m'] = f.depth_m[None]
    else:
        fields.update(right_luma=f.stereo.right_image[None], right_exposure_ns=[f.stereo.exposure_ns],
                      right_uncertainty_ns=[f.stereo.uncertainty_ns], stereo_baseline_m=estimator._baseline)
    stream = BytesIO()
    np.savez(stream, **fields)
    return stream.getvalue()


def _resume(payload):
    estimator, schema, scale, calibration, exposure = _open_segment(payload, checkpoint=True)
    return estimator, schema, scale, calibration, exposure


def restore_record(payload, response):
    """Decode the verified checkpoint and reconcile metadata with its anchor."""
    result = _resume(payload)
    _, _, scale, calibration, exposure = result
    if response['status'] in ('reset','tracking-lost'):
        last_stamp = response.get('anchor_exposure_ns')
    else:
        exposures = response.get('exposure_ns')
        last_stamp = exposures[-1] if isinstance(exposures,list) and exposures else None
    tracking_context=response.get('tracking_context')
    if tracking_context is not None:
        from aerospatial_tools.tracking_handoff import checked_tracking_context
        checked_tracking_context(tracking_context,response.get('frame'))
        if response['status'] not in ('accepted','tracking-lost') or not np.array_equal(result[0]._first_from_enu,np.eye(4)):
            raise ValueError('checkpoint does not preserve surveyed tracking frame')
    elif response.get('frame')!='first-sensor-meters':
        # Refuse unexpected post-transition metadata, while preserving legacy
        # acknowledgements that omit their implicit initial camera frame.
        if response.get('frame') is not None:
            raise ValueError('checkpoint has unexpected tracking frame')
    if (scale != response.get('scale') or calibration != response.get('calibration')
            or str(exposure) != last_stamp):
        raise ValueError('checkpoint state contradicts its acknowledgement')
    if response['status']=='tracking-lost':
        loss = response.get('tracking')
        boundary = loss.get('loss_boundary_ns') if isinstance(loss,dict) else None
        if (not isinstance(boundary,str) or not boundary.isascii() or not boundary.isdecimal()
                or len(boundary)>19 or not exposure<=int(boundary)<2**63
                or loss.get('state')!='lost' or loss.get('reason') not in ('visual_support_lost','catalog_revoked')
                or response.get('pose_valid') is not False or 'pose_matrices' in response):
            raise ValueError('invalid durable tracking loss acknowledgement')
    if 'catalog_recovery_bound' in response and (
            response['catalog_recovery_bound'] is not True or tracking_context is None
            or response['status']!='accepted'):
        raise ValueError('invalid durable recovered catalog binding')
    return result


def _locate_candidate(path, catalog_path, calibration, segment, last_exposure, maximum_age):
    # The result is a camera pose proposal in the map's coordinate frame, not
    # an IMU bootstrap, segment transition, or accepted camera batch.
    from aerospatial_tools.landmark_search import rgbd_features
    from aerospatial_tools.submap_catalog import SubmapCatalog

    fields=('calibration','clock_domain','exposure_ns','receipt_ns','uncertainty_ns',
            'luma','depth_m','intrinsics')
    with _archive(path, (set(fields),)) as data:
        arrays={field:np.asarray(data[field]) for field in fields}
    for name,expected in (('calibration',calibration),('clock_domain','host-monotonic')):
        value=arrays[name]
        if value.shape or value.dtype.kind!='U' or value.item()!=expected:
            raise ValueError(f'relocalization {name} mismatch')
    stamps=[arrays[key] for key in ('exposure_ns','receipt_ns','uncertainty_ns')]
    if any(value.shape or value.dtype.kind not in 'iu' for value in stamps):
        raise ValueError('invalid relocalization timestamps')
    exposure,receipt,uncertainty=(int(value) for value in stamps)
    def verify_freshness():
        now=perf_counter_ns()
        if (not 0<=uncertainty<=2_000_000 or not last_exposure<exposure-uncertainty
                or not 0<exposure<=receipt<=now or now-exposure+uncertainty>maximum_age):
            raise ValueError('stale or untrustworthy relocalization observation')
    verify_freshness()
    key=sha256(b'AeroSpatial RGB-D observation 1')
    for name,value in arrays.items():
        key.update(repr((name,value.dtype.str,value.shape)).encode('ascii')+b'\0')
        key.update(memoryview(np.ascontiguousarray(value)).cast('B'))
    points,descriptors=rgbd_features(arrays['luma'],arrays['depth_m'],arrays['intrinsics'])
    try:
        with SubmapCatalog(catalog_path,read_only=True) as catalog:
            hit=catalog.query(exposure,points,descriptors,calibration=calibration)
    except DatabaseError as exc:
        raise ValueError('relocalization catalog unavailable or unreadable') from exc
    verify_freshness()
    result = dict(status='relocalization-candidate',segment=segment,calibration=calibration,
                session_id=hit.session_id,frame_id=hit.frame_id,catalog_snapshot=hit.snapshot,
                observation_sha256=key.hexdigest(),exposure_ns=str(exposure),uncertainty_ns=uncertainty,
                camera_rotation=hit.pose.rotation.tolist(),camera_position_m=hit.pose.position.tolist(),
                inliers=hit.pose.inliers,rms_m=hit.pose.rms_m)
    # This fingerprint compares results, not identities or authorization.
    # In particular it is not a permit to overwrite an active estimator.
    evaluation=json.dumps([last_exposure,result],sort_keys=True,separators=(',',':'),
                          allow_nan=False).encode('utf-8')
    result['candidate_token']=sha256(b'AeroSpatial RGB-D candidate 1\0'+evaluation).hexdigest()
    return result


def _map_anchor(estimator, catalog_path, calibration, segment, maximum_age, worker_nonce):
    """Match retained RGB-D from a committed batch, never a producer-supplied duplicate."""
    from aerospatial_tools.landmark_search import rgbd_features
    from aerospatial_tools.submap_catalog import SubmapCatalog

    anchor = estimator._anchor
    if anchor.depth_m is None:
        raise ValueError('map anchor requires accepted aligned RGB-D; stereo is not supported')

    def verify_freshness():
        now = perf_counter_ns()
        if not (0 < anchor.exposure_ns <= anchor.receipt_ns <= now
                and now - anchor.exposure_ns + anchor.uncertainty_ns <= maximum_age):
            raise ValueError('accepted RGB-D anchor is stale or outside the host clock')

    verify_freshness()
    points, descriptors = rgbd_features(anchor.image, anchor.depth_m, estimator._k)
    try:
        with SubmapCatalog(catalog_path, read_only=True) as catalog:
            hit = catalog.query(anchor.exposure_ns, points, descriptors, calibration=calibration)
    except DatabaseError as exc:
        raise ValueError('relocalization catalog unavailable or unreadable') from exc
    verify_freshness()
    first_from_camera = estimator._first_from_enu @ estimator._body @ anchor.body_from_camera
    map_from_camera = np.eye(4)
    map_from_camera[:3, :3] = hit.pose.rotation
    map_from_camera[:3, 3] = hit.pose.position
    map_from_first = map_from_camera @ np.linalg.inv(first_from_camera)
    if not np.all(np.isfinite(map_from_first)):
        raise ValueError('non-finite map alignment')
    result = dict(status='map-anchor-proposal', segment=segment, calibration=calibration,
                  session_id=hit.session_id, frame_id=hit.frame_id, catalog_snapshot=hit.snapshot,
                  anchor_exposure_ns=str(anchor.exposure_ns),
                  expires_monotonic_ns=str(anchor.exposure_ns + maximum_age - anchor.uncertainty_ns),
                  map_from_first_sensor=map_from_first.tolist(), inliers=hit.pose.inliers, rms_m=hit.pose.rms_m)
    # This comparison token is worker-scoped and matches the exact accepted anchor and
    # reviewed result. It cannot authorize a reset, map write, or estimator update.
    review = json.dumps(result, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    result['anchor_token'] = sha256(b'AeroSpatial accepted map anchor 1\0' + worker_nonce + review).hexdigest()
    return result


def serve(initial, inbox, source, output, *, resource_budget=None, resource_workspace_bytes=None,
          policy=None, region=None, **options):
    """Consume local requests while accounting for the retained estimator and its workspace."""
    from aerospatial_tools.Governance.regional import enforce_deployment
    enforce_deployment(policy, region, "collect", "camera")
    enforce_deployment(policy, region, "retain", "camera")
    with budget_allocation(resource_budget,'camera stream',resource_workspace_bytes):
        return _serve(initial,inbox,source,output,resource_budget=resource_budget,**options)


def _serve(initial, inbox, source, output, *, max_compute_ns=None, max_service_ns=None,
          max_precommit_ns=None, ready_event=False, allow_reset=False, checkpoint=None,
          expected_checkpoint=None, max_rss_bytes=None, rss_scope='process', relocalization_catalog=None,
          relocalization_max_age_ns=2_000_000_000, require_exposure_proof=False,
          resource_budget=None,allow_map_handoff=False,live_proof_directory=None,calibrated_replay=False,
          sensor_mode=None,tracking_recovery_frame=None):
    """Consume one local filename per line; emit one result before reading the next."""
    mode_fields={}
    if sensor_mode is not None:
        contract=require_mode(sensor_mode,'stream')
        mode_fields=dict(sensor_mode=sensor_mode,position_unit=contract['position_unit'])
    if require_exposure_proof and live_proof_directory is None:
        raise ValueError('live exposure proof requires --live-proof-directory; use --calibrated-replay for archive proof')
    if calibrated_replay and live_proof_directory is not None:
        raise ValueError('live source and calibrated replay are mutually exclusive')
    live=live_proof_directory is not None
    proof_directory=enrolled=imu_summary=None
    if live:
        proof_directory,enrolled=load_live_source(live_proof_directory,inbox)
        imu_summary=inertial_identity(enrolled['imu'])
        if initial.resolve().parent!=inbox.resolve():
            raise ValueError('live camera initialization must use the acquisition inbox')
    require_exposure_proof=live or calibrated_replay
    timing = dict(mode=('verified-live-source' if live else 'unverified-calibrated-replay'
                        if calibrated_replay else 'unverified-replay'),
                  exposure=('calibrated-sensor-exposure' if live else 'calibrated-archive-time'
                            if calibrated_replay else 'unverified-archive-time'),
                  hardware_attested=False)
    if type(allow_map_handoff) is not bool or allow_map_handoff and (
            relocalization_catalog is None or checkpoint is None):
        raise ValueError('map state handoff requires an explicitly enabled catalog and durable checkpoint')
    if tracking_recovery_frame is not None:
        from aerospatial_tools.submap_catalog import _identity
        if (_identity(tracking_recovery_frame)=='first-sensor-meters'
                or relocalization_catalog is None or checkpoint is None):
            raise ValueError('tracking recovery requires a surveyed map frame, catalog and durable checkpoint')
    if max_service_ns is not None and (type(max_service_ns) is not int or not 0 < max_service_ns <= 60_000_000_000):
        raise ValueError('invalid service budget')
    if checkpoint is not None and max_service_ns is not None:
        raise ValueError('durable checkpoint cannot be combined with a bounded service deadline')
    if max_precommit_ns is not None:
        if checkpoint is None:
            raise ValueError('durable precommit budget requires a checkpoint')
        if type(max_precommit_ns) is not int or not 0 < max_precommit_ns <= 60_000_000_000:
            raise ValueError('invalid durable precommit budget')
    if relocalization_catalog is not None and (
            type(relocalization_max_age_ns) is not int or not 0<relocalization_max_age_ns<=60_000_000_000):
        raise ValueError('invalid relocalization age budget')
    budget = max_precommit_ns if checkpoint is not None else max_service_ns
    guard = resident_memory_guard(max_rss_bytes,rss_scope)
    check_rss = (None if guard is None and resource_budget is None else
                 lambda: check_host_budgets(guard,resource_budget))
    storage_checks = {} if check_rss is None else {'precommit_check':check_rss}
    if check_rss is not None:
        check_rss()
    if expected_checkpoint is not None:
        from aerospatial_tools.camera_checkpoint import validated_snapshot_token
        validated_snapshot_token(expected_checkpoint)
        if checkpoint is None:
            raise ValueError('a snapshot token requires an existing checkpoint')
        pinned = checkpoint.load_versioned()
        if pinned is None or pinned[3] != expected_checkpoint:
            raise ValueError('checkpoint snapshot changed; inspect it again')
        recovered = pinned[:3]
        del pinned
    else:
        recovered = checkpoint.load() if checkpoint is not None else None
    capture_clock = None
    tracking_context = None
    if recovered is None:
        initial_segment = _open_segment(initial,require_exposure_proof=require_exposure_proof,
                                        proof_directory=proof_directory,sensor_mode=sensor_mode)
        estimator, schema, scale, calibration, last_exposure = initial_segment[:5]
        if require_exposure_proof:
            capture_clock = initial_segment[5]
        del initial_segment
        segment = 1
        generation = 0
        last_response = None
    else:
        generation, payload, last_response = recovered
        estimator, schema, scale, calibration, last_exposure = restore_record(payload, last_response)
        if sensor_mode is not None:
            match_mode(sensor_mode,'depth-imu' if estimator._anchor.stereo is None else 'stereo-imu')
        segment = last_response['segment']
        tracking_context = last_response.get('tracking_context')
        capture_clock = last_response.get('capture_clock')
        old_timing=last_response.get('timing_provenance',{})
        old_live=old_timing.get('mode')=='verified-live-source'
        if require_exposure_proof != (capture_clock is not None) or live!=old_live:
            raise ValueError('checkpoint exposure-proof admission mode does not agree with the worker')
        del payload
    del recovered
    if live:
        check_enrolled_capture(enrolled,capture_clock,calibration)
        if last_response is not None:
            check_restored_inertial_clock(enrolled['imu'],last_response.get('inertial_clock'))
    loss_boundary = (int(last_response['tracking']['loss_boundary_ns'])
                     if last_response is not None and last_response['status']=='tracking-lost' else None)
    lost_reason = last_response['tracking']['reason'] if loss_boundary is not None else None
    catalog_bound = last_response is not None and last_response.get('catalog_recovery_bound') is True
    if catalog_bound and (relocalization_catalog is None or tracking_recovery_frame!=tracking_context['frame_id']):
        raise ValueError('reopening recovered tracking requires its surveyed frame and catalog')
    phase = 'lost' if loss_boundary is not None else (
        'tracking' if last_response is not None and last_response['status']=='accepted' else 'initializing')

    def tracking(reason=None):
        result = dict(state=phase, reason=reason or (lost_reason if phase=='lost' else
                                                    'pose_available' if phase=='tracking' else 'awaiting_frames'))
        if loss_boundary is not None:
            result['loss_boundary_ns']=str(loss_boundary)
        return result

    def mark_loss(name, code, detail, boundary, *, measured=None, inertial=None, deadline=None):
        nonlocal phase,loss_boundary,lost_reason,catalog_bound,last_response,generation,capture_clock,has_accepted_anchor
        phase,loss_boundary,lost_reason,catalog_bound,has_accepted_anchor='lost',boundary,code,False,False
        loss = dict(batch=name,status='tracking-lost',reason=detail,scale=scale,
                    calibration=calibration,segment=segment,pose_valid=False,
                    frame='first-sensor-meters' if tracking_context is None else tracking_context['frame_id'],
                    anchor_exposure_ns=str(last_exposure),tracking=tracking(),timing_provenance=timing,**mode_fields)
        clock = capture_clock if measured is None else measured
        if clock is not None:
            loss['capture_clock']=clock
        imu_clock=(last_response or {}).get('inertial_clock') if inertial is None else inertial
        if imu_clock is not None:
            loss['inertial_clock']=imu_clock
        if tracking_context is not None:
            loss['tracking_context']=tracking_context
        if checkpoint is not None:
            generation=checkpoint.commit(generation,_checkpoint(estimator,calibration),loss,
                                         deadline_ns=deadline,**storage_checks)
        last_response,capture_clock=loss,clock
        return loss

    def recovered_catalog():
        return (pin_recovery_catalog(relocalization_catalog,calibration,tracking_context)
                if catalog_bound else nullcontext())

    if catalog_bound:
        try:
            with recovered_catalog():
                pass
        except RecoveryCatalogRevoked as exc:
            mark_loss(None,'catalog_revoked',str(exc),last_exposure+estimator._anchor.uncertainty_ns)

    has_accepted_anchor = last_response is not None and last_response['status'] == 'accepted'
    worker_nonce = token_bytes(32) if relocalization_catalog is not None else None
    if check_rss is not None:
        check_rss()
    if ready_event:
        event = dict(status='ready', scale=scale, calibration=calibration, segment=segment,
                     timing_provenance=timing,pose_valid=False,tracking=tracking(),**mode_fields)
        if capture_clock is not None:
            event['capture_clock'] = capture_clock
        if imu_summary is not None:
            event['inertial_clock']=imu_summary
        if tracking_context is not None:
            event['tracking_context']=tracking_context
        if checkpoint is not None:
            event.update(checkpoint_generation=generation, last_committed=last_response)
        print(json.dumps(event, allow_nan=False), file=output, flush=True)

    for line in iter(lambda: source.readline(MAX_LINE + 1), ''):
        if len(line) > MAX_LINE:
            while line and not line.endswith('\n'):
                line = source.readline(MAX_LINE + 1)
            print(json.dumps(dict(batch=None, status='rejected', reason='camera stream request too long',
                                       timing_provenance=timing, pose_valid=False,tracking=tracking('invalid_input'))),
                  file=output, flush=True)
            continue
        name = line.strip()
        if not name:
            continue
        deadline = None if budget is None else perf_counter_ns()+budget
        try:
            if check_rss is not None:
                check_rss()
            if catalog_bound:
                with recovered_catalog():
                    pass
            if name.startswith('reacquire:'):
                if tracking_recovery_frame is None or phase!='lost':
                    raise ValueError('explicit tracking recovery requires lost state and a surveyed catalog')
                archive_path = _file(inbox,name.removeprefix('reacquire:'))
                measured = inertial = None
                if require_exposure_proof:
                    archive_path,proof = read_proven_archive(archive_path, MAX_ARCHIVE_BYTES,
                                                             proof_directory=proof_directory)
                with _archive(archive_path,schema,sensor_mode=sensor_mode) as data:
                    frames = read_frames(data, 3, 5)
                    archive_calibration = np.asarray(data['calibration'])
                    if (archive_calibration.shape or archive_calibration.dtype.kind!='U'
                            or str(archive_calibration)!=calibration):
                        raise ValueError('tracking recovery calibration changed')
                    if require_exposure_proof:
                        measured = proof_for_frames(proof,frames,calibration)
                        check_continuity(capture_clock,measured,recovering=True)
                    if live:
                        check_enrolled_capture(enrolled,measured,calibration)
                        imu_ns,inertial=verify_inertial_batch(enrolled['imu'],proof[0],data,frames[0],frames[1:])
                    else:
                        imu_ns=data['imu_ns']
                    imu = data['imu']
                with pin_recovery_catalog(relocalization_catalog):
                    trial,poses,evidence,context,end = recover_tracking(
                        estimator, frames, imu_ns, imu, relocalization_catalog, tracking_recovery_frame,
                        calibration, loss_boundary, relocalization_max_age_ns, deadline, max_compute_ns)
                    response=dict(batch=name,status='accepted',transition='catalog-reacquired',
                                  scale=scale,calibration=calibration,segment=segment+1,
                                  frame=context['frame_id'],pose_matrices=poses.tolist(),
                                  exposure_ns=[str(int(f.exposure_ns)) for f in frames[1:]],
                                  inliers=evidence.inliers,pixel_rms=evidence.pixel_rms,
                                  tracking_context=context,timing_provenance=timing,
                                  tracking=dict(state='tracking',reason='catalog_reacquired'),
                                  pose_valid=True,catalog_recovery_bound=True,**mode_fields)
                    if measured is not None:
                        response['capture_clock']=measured
                    if inertial is not None:
                        response['inertial_clock']=inertial
                    if allow_map_handoff:
                        response['handoff_body_from_camera']=[f.body_from_camera.tolist() for f in frames[1:]]
                    if check_rss is not None:
                        check_rss()
                    generation=checkpoint.commit(generation,_checkpoint(trial,calibration),response,
                                                 deadline_ns=end,**storage_checks)
                result = last_response = response
                segment += 1
                estimator,tracking_context,last_exposure=trial,context,int(frames[-1].exposure_ns)
                has_accepted_anchor = True
                phase,loss_boundary,catalog_bound='tracking',None,True
                if measured is not None:
                    capture_clock=measured
            elif phase=='lost' and not name.startswith('reset:'):
                result = dict(batch=name,status='rejected',reason='tracking is lost; reacquire or reset explicitly',
                              tracking=tracking('reacquisition_required'),pose_valid=False)
            elif name.startswith(('locate:','verify-locate:')):
                if relocalization_catalog is None:
                    raise ValueError('relocalization candidate lookup is not enabled')
                action,_,path=name.partition(':')
                expected=None
                if action=='verify-locate':
                    expected,sep,path=path.partition(':')
                    if not sep or len(expected)!=64 or any(c not in '0123456789abcdef' for c in expected):
                        raise ValueError('invalid relocalization candidate token')
                result = _locate_candidate(_file(inbox,path),
                                           relocalization_catalog,calibration,segment,last_exposure,
                                           relocalization_max_age_ns)
                if check_rss is not None:
                    check_rss()
                if deadline is not None and perf_counter_ns()>deadline:
                    raise ValueError('relocalization candidate exceeded service deadline')
                if expected is not None:
                    if not compare_digest(expected,result['candidate_token']):
                        raise ValueError('relocalization candidate changed')
                    result['status']='relocalization-candidate-verified'
                result['batch']=name
            elif name == 'map-anchor' or name.startswith('verify-map-anchor:'):
                if relocalization_catalog is None:
                    raise ValueError('relocalization is not enabled')
                if not has_accepted_anchor:
                    raise ValueError('map anchor requires a successful camera batch')
                expected = name.partition(':')[2]
                if name != 'map-anchor' and (len(expected) != 64 or any(c not in '0123456789abcdef' for c in expected)):
                    raise ValueError('invalid map anchor token')
                result = _map_anchor(estimator, relocalization_catalog, calibration, segment,
                                     relocalization_max_age_ns, worker_nonce)
                if check_rss is not None:
                    check_rss()
                now = perf_counter_ns()
                if (deadline is not None and now > deadline) or now > int(result['expires_monotonic_ns']):
                    raise ValueError('map anchor exceeded its deadline or expired')
                if expected:
                    if not compare_digest(expected, result['anchor_token']):
                        raise ValueError('map anchor changed; verify a fresh proposal')
                    result['status'] = 'map-anchor-verified'
                result['batch'] = name
            elif name.startswith('apply-map-handoff:'):
                if not allow_map_handoff or not has_accepted_anchor or last_response is None:
                    raise ValueError('map state handoff requires a recent committed camera batch')
                from aerospatial_tools.submap_catalog import SubmapCatalog
                from aerospatial_tools.tracking_handoff import prepare_tracking_handoff
                digest, sep, proof_file = name.removeprefix('apply-map-handoff:').partition(':')
                if not sep:
                    raise ValueError('map state handoff needs a pinned independent state file')
                # Keep the same catalog generation visible until the camera
                # checkpoint commits. A rollback-journal reader prevents a
                # competing catalog writer from committing during this step.
                try:
                    with SubmapCatalog(relocalization_catalog,read_only=True) as pinned_catalog:
                        if pinned_catalog.db.execute('PRAGMA journal_mode').fetchone()[0] not in (
                                'delete','truncate','persist'):
                            raise ValueError('tracking handoff requires a rollback-journal catalog')
                        pinned_catalog.db.execute('BEGIN')
                        pinned_catalog.db.execute('SELECT count(*) FROM map_session').fetchone()
                        if catalog_bound:
                            verify_recovery_snapshot(pinned_catalog.db,calibration,tracking_context)
                        proposal=_map_anchor(estimator,relocalization_catalog,calibration,segment,
                                             relocalization_max_age_ns,worker_nonce)
                        trial, context, expiry=prepare_tracking_handoff(
                            estimator,proposal,last_response,inbox,proof_file,digest)
                        end=expiry if deadline is None else min(expiry,deadline)
                        result=dict(batch=name,status='accepted',transition='verified-map-state',
                                    segment=segment,calibration=calibration,scale=scale,
                                    exposure_ns=[str(last_exposure)],frame=context['frame_id'],
                                    pose_matrices=[(trial._body@trial._anchor.body_from_camera).tolist()],
                                    tracking_context=context,timing_provenance=timing,
                                    tracking=tracking(),pose_valid=True,**mode_fields)
                        if capture_clock is not None:
                            result['capture_clock']=capture_clock
                        if live:
                            result['inertial_clock']=last_response['inertial_clock']
                        generation=checkpoint.commit(generation,_checkpoint(trial,calibration),result,
                                                     deadline_ns=end,**storage_checks)
                except DatabaseError as exc:
                    raise ValueError('tracking handoff catalog or storage unavailable') from exc
                estimator,tracking_context,last_response=trial,context,result
                catalog_bound=False
            elif name.startswith('reset:'):
                if not allow_reset:
                    raise ValueError('explicit segment reset is not enabled')
                candidate = _open_segment(_file(inbox, name.removeprefix('reset:')),
                                          require_exposure_proof=require_exposure_proof,
                                          proof_directory=proof_directory,sensor_mode=sensor_mode)
                if require_exposure_proof:
                    check_continuity(capture_clock,candidate[5],reset=True)
                if live:
                    check_enrolled_capture(enrolled,candidate[5],candidate[3])
                if (loss_boundary is not None
                        and candidate[4]-candidate[0]._anchor.uncertainty_ns <=loss_boundary):
                    raise ValueError('replacement anchor must follow the tracking loss boundary')
                if candidate[4] <= last_exposure:
                    raise ValueError('replacement anchor must be newer than the last accepted exposure')
                if deadline is not None and perf_counter_ns() > deadline:
                    raise ValueError('replacement segment exceeded service deadline')
                result = dict(batch=name, status='reset', segment=segment+1, scale=candidate[2],
                              calibration=candidate[3], anchor_exposure_ns=str(candidate[4]),
                              frame='first-sensor-meters',timing_provenance=timing,pose_valid=False,
                              tracking=dict(state='initializing',reason='awaiting_frames'),**mode_fields)
                if require_exposure_proof:
                    result['capture_clock'] = candidate[5]
                if live:
                    result['inertial_clock']=imu_summary
                if check_rss is not None:
                    check_rss()
                if checkpoint is not None:
                    generation = checkpoint.commit(generation, _checkpoint(candidate[0],candidate[3]),
                                                   result, deadline_ns=deadline, **storage_checks)
                estimator, schema, scale, calibration, last_exposure = candidate[:5]
                if require_exposure_proof:
                    capture_clock = candidate[5]
                segment += 1
                tracking_context=None
                last_response=result if checkpoint is not None else None
                has_accepted_anchor = False
                phase,loss_boundary,catalog_bound='initializing',None,False
            else:
                archive_path = _file(inbox,name)
                measured = inertial = imu_ns = None
                if require_exposure_proof:
                    archive_path,proof = read_proven_archive(archive_path,MAX_ARCHIVE_BYTES,proof_directory=proof_directory)
                    if check_rss is not None:
                        check_rss()
                    if deadline is not None and perf_counter_ns()>deadline:
                        raise ValueError('camera exposure proof exceeded service deadline')
                with _archive(archive_path,schema,sensor_mode=sensor_mode) as data:
                    frames = read_frames(data, 1, 5)
                    run_calibration = np.asarray(data['calibration'])
                    if run_calibration.shape or run_calibration.dtype.kind != 'U' or str(run_calibration) != calibration:
                        raise ValueError('camera stream calibration changed')
                    if require_exposure_proof:
                        measured = proof_for_frames(proof,frames,calibration)
                        check_continuity(capture_clock,measured)
                        if live:
                            check_enrolled_capture(enrolled,measured,calibration)
                        if deadline is not None and perf_counter_ns()>deadline:
                            raise ValueError('camera exposure proof exceeded service deadline')
                    if live:
                        imu_ns,inertial=verify_inertial_batch(enrolled['imu'],proof[0],data,estimator._anchor,frames)
                        if deadline is not None and perf_counter_ns()>deadline:
                            raise ValueError('IMU clock proof exceeded service deadline')
                    else:
                        imu_ns=data['imu_ns']
                    trial = (estimator if checkpoint is None and check_rss is None and not require_exposure_proof
                             else copy(estimator))
                    estimation_started = perf_counter_ns()
                    try:
                        poses, evidence = trial.advance(frames, imu_ns, data['imu'],
                                                        max_compute_ns=max_compute_ns, deadline_ns=deadline)
                    except VisualTrackingLost as exc:
                        # A timeout, memory rejection or malformed input is
                        # never operational evidence of visual loss.
                        failed_at=perf_counter_ns()
                        if (deadline is not None and failed_at>deadline
                                or max_compute_ns is not None and failed_at-estimation_started>max_compute_ns):
                            raise ValueError('pose batch exceeded estimation deadline') from exc
                        if check_rss is not None:
                            check_rss()
                        boundary = max(int(f.exposure_ns)+int(f.uncertainty_ns) for f in frames)
                        loss=mark_loss(name,'visual_support_lost',str(exc),boundary,
                                       measured=measured,inertial=inertial,deadline=deadline)
                        print(json.dumps(loss,allow_nan=False),file=output,flush=True)
                        continue
                result = dict(batch=name, status='accepted', scale=scale, calibration=calibration, segment=segment,
                              frame='first-sensor-meters' if tracking_context is None else tracking_context['frame_id'],
                              pose_matrices=poses.tolist(),
                              exposure_ns=[str(int(f.exposure_ns)) for f in frames],
                              inliers=evidence.inliers, pixel_rms=evidence.pixel_rms,timing_provenance=timing,
                              tracking=dict(state='tracking',reason='pose_available'),pose_valid=True,**mode_fields)
                if measured is not None:
                    result['capture_clock'] = measured
                if live:
                    result['inertial_clock']=inertial
                if tracking_context is not None:
                    result['tracking_context']=tracking_context
                if allow_map_handoff:
                    result['handoff_body_from_camera']=[f.body_from_camera.tolist() for f in frames]
                if catalog_bound:
                    result['catalog_recovery_bound']=True
                if check_rss is not None:
                    check_rss()
                with recovered_catalog():
                    if checkpoint is not None:
                        generation = checkpoint.commit(generation, _checkpoint(trial,calibration),
                                                       result, deadline_ns=deadline, **storage_checks)
                estimator = trial
                if checkpoint is not None:
                    last_response=result
                if measured is not None:
                    capture_clock = measured
                last_exposure = int(frames[-1].exposure_ns)
                has_accepted_anchor = True
                phase = 'tracking'
        except RecoveryCatalogRevoked as exc:
            if catalog_bound:
                try:
                    result=mark_loss(name,'catalog_revoked',str(exc),
                                     last_exposure+estimator._anchor.uncertainty_ns,deadline=deadline)
                except (ValueError,OSError) as persist_error:
                    result=dict(batch=name,status='rejected',reason=str(persist_error),
                                tracking=tracking('catalog_revoked'),pose_valid=False)
            else:
                result=dict(batch=name,status='rejected',reason=str(exc),
                            tracking=tracking('candidate_rejected'),pose_valid=False,tracking_attempt='recovering')
        except (ValueError, KeyError, OSError, EOFError, BadZipFile, CompressionError) as exc:
            reason = 'candidate_rejected' if name.startswith('reacquire:') else 'invalid_input'
            result = dict(batch=name, status='rejected', reason=str(exc),tracking=tracking(reason),
                          pose_valid=False)
            if name.startswith('reacquire:'):
                result['tracking_attempt']='recovering'
            if isinstance(exc,SensorModeError):
                result['error_code']=exc.code
        finally:
            # Neither a rejected trial nor the previous request's image arrays
            # should stay alive while the worker awaits the next input.
            frames = poses = evidence = trial = candidate = run_calibration = archive_path = proof = measured = inertial = imu_ns = imu = None
        result.setdefault('tracking',tracking())
        result.setdefault('pose_valid',False)
        if 'timing_provenance' not in result:
            result['timing_provenance']=dict(mode=timing['mode'],exposure='not-an-admitted-exposure',
                                             hardware_attested=False)
        print(json.dumps(result, allow_nan=False), file=output, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('initial', type=Path)
    parser.add_argument('inbox', type=Path)
    parser.add_argument('--max-compute-ms', type=int, help='reject late pose batches without advancing state')
    parser.add_argument('--max-service-ms', type=int, help='include archive loading in the pose commit deadline')
    parser.add_argument('--max-precommit-ms', type=int,
                        help='durable admission budget through staging; excludes final storage sync and output')
    parser.add_argument('--ready-event', action='store_true', help='emit initialization acknowledgement')
    parser.add_argument('--allow-explicit-reset', action='store_true',
                        help='accept a reset:filename.npz request containing a new calibrated anchor')
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--replay',action='store_true',help='explicit legacy unverified file replay (default)')
    mode.add_argument('--calibrated-replay',action='store_true',
                      help='validate archive exposure proof without claiming live source admission')
    mode.add_argument('--live-proof-directory',type=Path,
                      help='separate host-controlled directory containing source enrollment and clock proofs')
    parser.add_argument('--require-exposure-proof',action='store_true',
                        help='compatibility assertion for live mode; requires --live-proof-directory')
    parser.add_argument('--checkpoint', type=Path,
                        help='opt in to local durable recovery; stores the last frame and pose')
    parser.add_argument('--checkpoint-key-file', type=Path, help='encrypt a new checkpoint with a private raw key')
    parser.add_argument('--expected-checkpoint', help='resume only the exact inspected generation and digest')
    parser.add_argument('--max-rss-mib',type=int,help='cooperative RSS admission in MiB')
    parser.add_argument('--rss-scope',choices=RSS_SCOPES,default='process',
                        help='current process, current tree, or host process high-water RSS')
    parser.add_argument('--relocalization-catalog',type=Path,help='enable read-only locate and map-anchor requests')
    parser.add_argument('--relocalization-max-age-ms',type=int,default=2000)
    parser.add_argument('--allow-map-state-handoff',action='store_true',
                        help='permit pinned independent measured tracking state to transition a durable estimator')
    parser.add_argument('--tracking-recovery-frame',
                        help='enable explicit recovery in this host-surveyed gravity-aligned catalog frame')
    parser.add_argument('--opencv-threads', type=int, default=1)
    parser.add_argument('--sensor-mode',help='require an exact camera/IMU combination from sensor-modes')
    args = parser.parse_args()
    if args.sensor_mode is not None:
        try:
            require_mode(args.sensor_mode,'stream')
        except SensorModeError as exc:
            parser.exit(1,f'camera stream: {exc}\n')
    if args.max_compute_ms is not None and not 1 <= args.max_compute_ms <= 60000:
        parser.error('compute budget must be between 1 and 60000 ms')
    if args.max_service_ms is not None and not 1 <= args.max_service_ms <= 60000:
        parser.error('service budget must be between 1 and 60000 ms')
    if args.max_precommit_ms is not None:
        if args.checkpoint is None or not 1 <= args.max_precommit_ms <= 60000:
            parser.error('--max-precommit-ms requires --checkpoint and must be between 1 and 60000')
    if args.checkpoint is None and (args.expected_checkpoint is not None or args.checkpoint_key_file is not None):
        parser.error('checkpoint snapshot and key options require --checkpoint')
    if args.rss_scope!='process' and args.max_rss_mib is None:
        parser.error(f'{args.rss_scope} RSS scope requires --max-rss-mib')
    if args.max_rss_mib is not None and not 1 <= args.max_rss_mib <= 65536:
        parser.error('RSS admission limit must be between 1 and 65536 MiB')
    if not 1<=args.relocalization_max_age_ms<=60000:
        parser.error('relocalization age must be between 1 and 60000 ms')
    if not 1 <= args.opencv_threads <= 16:
        parser.error('OpenCV thread count must be between 1 and 16')
    if args.require_exposure_proof and args.live_proof_directory is None:
        parser.error('--require-exposure-proof requires --live-proof-directory; use --calibrated-replay for archive proof')
    if not args.inbox.is_dir():
        parser.error('inbox must be a directory')
    import cv2
    cv2.setNumThreads(args.opencv_threads)
    max_rss = None if args.max_rss_mib is None else args.max_rss_mib*1024**2
    options = dict(ready_event=args.ready_event, allow_reset=args.allow_explicit_reset, max_rss_bytes=max_rss,
                   sensor_mode=args.sensor_mode,
                   require_exposure_proof=args.require_exposure_proof,calibrated_replay=args.calibrated_replay,
                   live_proof_directory=args.live_proof_directory,
                   rss_scope=args.rss_scope,tracking_recovery_frame=args.tracking_recovery_frame,
                   relocalization_catalog=args.relocalization_catalog,allow_map_handoff=args.allow_map_state_handoff,
                   relocalization_max_age_ns=args.relocalization_max_age_ms*1_000_000,
                   max_compute_ns=None if args.max_compute_ms is None else args.max_compute_ms*1_000_000,
                   max_service_ns=None if args.max_service_ms is None else args.max_service_ms*1_000_000,
                   max_precommit_ns=None if args.max_precommit_ms is None else args.max_precommit_ms*1_000_000)
    if args.checkpoint is not None and args.max_service_ms is not None:
        parser.error('--checkpoint cannot guarantee a bounded service deadline')
    try:
        if max_rss is not None:
            ResidentMemoryGuard(max_rss,scope=args.rss_scope).check()  # Fail before creating/opening a checkpoint.
        if args.checkpoint is None:
            serve(args.initial, args.inbox, sys.stdin, sys.stdout, **options)
        else:
            from aerospatial_tools.camera_checkpoint import CameraCheckpoint
            from aerospatial_tools.checkpoint_crypto import read_key_file
            key = None if args.checkpoint_key_file is None else read_key_file(args.checkpoint_key_file)
            with CameraCheckpoint(args.checkpoint, require_existing=args.expected_checkpoint is not None,
                                  encryption_key=key) as state:
                serve(args.initial, args.inbox, sys.stdin, sys.stdout, checkpoint=state,
                      expected_checkpoint=args.expected_checkpoint, **options)
    except (OSError, ValueError, EOFError, BadZipFile, CompressionError) as exc:
        parser.exit(1, f'camera stream: {exc}\n')


if __name__ == '__main__':
    main()
