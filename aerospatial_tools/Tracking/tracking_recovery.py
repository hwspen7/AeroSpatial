"""Bounded fresh map recovery for a retained calibrated rig."""
from contextlib import contextmanager, ExitStack
from hashlib import sha256
import json
from sqlite3 import DatabaseError
from time import perf_counter_ns

import numpy as np

from aerospatial_tools.feature_window import inertial_samples
from aerospatial_tools.incremental_vio import IncrementalVIO
from aerospatial_tools.landmark_search import rgbd_features, stereo_map_features
from aerospatial_tools.submap_catalog import (SubmapCatalog, _SESSIONS, _LANDMARKS,
                                              _WIDTH, _checksum, _inactive_sessions)
from aerospatial_tools.tracking_handoff import _matches_pose, checked_tracking_context


class RecoveryCatalogRevoked(ValueError):
    """The durable recovered pose refers to a missing or superseded survey."""


@contextmanager
def pin_recovery_catalog(path, calibration=None, context=None):
    """Keep an admitted catalog snapshot immutable through durable pose commit."""
    with ExitStack() as stack:
        try:
            catalog=stack.enter_context(SubmapCatalog(path,read_only=True))
            if catalog.db.execute('PRAGMA journal_mode').fetchone()[0] not in ('delete','truncate','persist'):
                raise ValueError('tracking recovery requires a rollback-journal catalog')
            catalog.db.execute('BEGIN')
            catalog.db.execute('SELECT count(*) FROM map_session').fetchone()
            if context is not None:
                verify_recovery_snapshot(catalog.db,calibration,context)
        except RecoveryCatalogRevoked:
            raise
        except (DatabaseError,OSError,ValueError,TypeError) as exc:
            raise RecoveryCatalogRevoked('tracking recovery catalog unavailable or invalid') from exc
        yield


def verify_recovery_snapshot(db, calibration, context):
    """Use the exact sorted active digest set used by the catalog query."""
    inactive = _inactive_sessions(db)
    rows = db.execute("""SELECT id,frame,calibration,cell_m,landmarks,reviewed,window_count,
                                 work,length(payload),length(digest)
                          FROM map_session WHERE calibration=? ORDER BY id LIMIT ?""",
                      (calibration,_SESSIONS+1)).fetchall()
    active=[row for row in rows if row[0] not in inactive]
    if (len(rows)>_SESSIONS or not any((row[0],row[1])==(context['session_id'],context['frame_id'])
                                     for row in active)
            or any(not 8<=row[4]<=_LANDMARKS or row[8]!=row[4]*_WIDTH or row[9]!=32 for row in active)
            or sum(row[4] for row in active)>_LANDMARKS):
        raise RecoveryCatalogRevoked('tracking recovery survey is retired or invalid')
    key = sha256(b'AeroSpatial submap search set v1')
    for row in active:
        payload,digest=db.execute('SELECT payload,digest FROM map_session WHERE id=?',(row[0],)).fetchone()
        if not isinstance(payload,bytes) or digest!=_checksum(*row[:8],payload):
            raise RecoveryCatalogRevoked('tracking recovery survey data checksum changed')
        key.update(digest)
    if key.hexdigest()!=context['catalog_snapshot']:
        raise RecoveryCatalogRevoked('tracking recovery survey snapshot changed')


def _end_of_freshness(frames, loss_boundary, maximum_age):
    expiration = min(f.exposure_ns + maximum_age - f.uncertainty_ns for f in frames)
    now = perf_counter_ns()
    if (not loss_boundary < frames[0].exposure_ns - frames[0].uncertainty_ns
            or expiration < now
            or any(f.receipt_ns > now for f in frames)
            or any(b.receipt_ns <= a.receipt_ns
                   or b.exposure_ns - a.exposure_ns <= a.uncertainty_ns + b.uncertainty_ns
                   for a,b in zip(frames,frames[1:]))):
        raise ValueError('stale, overlapping or unordered tracking recovery exposures')
    return expiration


def recover_tracking(estimator, frames, imu_ns, imu, catalog_path, surveyed_frame,
                     calibration, loss_boundary, maximum_age, deadline, max_compute_ns):
    """Generate a candidate against an already pinned, leveled catalog view."""
    frames = [estimator._validate_frame(f) for f in frames]
    if any(f.image.shape != estimator._anchor.image.shape
           or not np.array_equal(f.body_from_camera, estimator._anchor.body_from_camera)
           for f in frames):
        raise ValueError('tracking recovery requires the enrolled rigid camera calibration')
    expiry = _end_of_freshness(frames, loss_boundary, maximum_age)
    end = expiry if deadline is None else min(deadline, expiry)
    imu_ns, imu = inertial_samples([f.exposure_ns for f in frames], imu_ns, imu)
    hits = []
    with SubmapCatalog(catalog_path, read_only=True) as catalog:
        for frame in frames:
            if perf_counter_ns() > end:
                raise ValueError('tracking recovery expired before catalog match')
            if frame.stereo is None:
                points, descriptors = rgbd_features(frame.image, frame.depth_m, estimator._k)
            else:
                points, descriptors = stereo_map_features(frame.image, frame.stereo.right_image,
                                                          estimator._k, estimator._baseline)
            hit = catalog.query(frame.exposure_ns, points, descriptors, calibration=calibration)
            if hit.frame_id != surveyed_frame:
                raise ValueError('recovery candidate uses an unsurveyed frame')
            if hits and (hit.session_id, hit.snapshot) != (hits[0].session_id, hits[0].snapshot):
                raise ValueError('recovery map identity or snapshot changed')
            hits.append(hit)

    camera = np.repeat(np.eye(4)[None], len(frames), axis=0)
    for matrix, hit in zip(camera, hits):
        matrix[:3,:3], matrix[:3,3] = hit.pose.rotation, hit.pose.position
    first, second = (matrix @ np.linalg.inv(f.body_from_camera)
                     for matrix,f in zip(camera[:2],frames[:2]))
    delta_s = (frames[1].exposure_ns-frames[0].exposure_ns)*1e-9
    velocity = (second[:3,3]-first[:3,3])/delta_s
    trial = IncrementalVIO(estimator._k, frames[0], first, velocity, estimator._bias,
                           estimator._track, stereo_baseline_m=estimator._baseline,
                           max_features=estimator._max_features)
    trial._first_from_enu = np.eye(4)
    poses, evidence = trial.advance(frames[1:], imu_ns, imu, max_compute_ns=max_compute_ns,
                                    deadline_ns=end)
    if not all(_matches_pose(observed, estimated) for observed,estimated in zip(camera[1:],poses)):
        raise ValueError('map-based recovery disagrees with held-out visual-inertial poses')
    # Audit identity only, not an authorization token. Every catalog pose and
    # the pinned snapshot are included, including those held out from seeding.
    record = [calibration, surveyed_frame, hits[0].session_id, hits[0].snapshot,
              [int(f.exposure_ns) for f in frames], camera.tolist()]
    digest = sha256(json.dumps(record,allow_nan=False,separators=(',',':')).encode()).hexdigest()
    context = checked_tracking_context(dict(session_id=hits[0].session_id,frame_id=surveyed_frame,
                                            catalog_snapshot=hits[0].snapshot,
                                            independent_state_sha256=digest), surveyed_frame)
    return trial, poses, evidence, context, end
