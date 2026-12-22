"""Public, offline recording-to-map entry point using the recorded-flight pipeline."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

GEOMETRY = 'relative-geometry-original-resolution.json'
DENSE = 'relative-geometry-native-dense.json'
PATCHES = 'relative-3d-patches-with-correspondences.json'
MULTIVIEW = 'relative-multiview-map-observations.json'


def digest(path):
    value = sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''):
            value.update(block)
    return value.hexdigest()


def write(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, allow_nan=False, separators=(',', ':'))
        stream.write('\n')


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def arguments(parser):
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--video', type=Path, help='Original MP4 or MOV recording')
    source.add_argument('--archive', type=Path, help='Previously prepared recorded-flight archive')
    parser.add_argument('--legacy-python', type=Path, help='Optional original vision Python interpreter for archive replay')
    parser.add_argument('--output', type=Path, required=True, help='New result directory')
    parser.add_argument('--diagonal-fov', type=float, help='Nominal lens field of view in degrees (required with video)')
    parser.add_argument('--stride', type=int, help='Frame interval for visual observations (default: 5)')
    parser.add_argument('--telemetry', type=Path, help='Original DJI Fly TXT log for this video')
    parser.add_argument('--decoded-telemetry', type=Path, help='Existing decoder JSON matching the original TXT SHA-256')
    parser.add_argument('--allow-dji-key-request', action='store_true', help='Authorize the separate decoder to request DJI decryption keys')
    parser.add_argument('--video-start', help='Timezone-qualified UTC time of the first video frame; defaults to container creation metadata')
    parser.add_argument('--offset-range', type=float, nargs=2, metavar=('MIN', 'MAX'), help='Evidence-based clock search interval in seconds (required with telemetry)')


def validate_options(args):
    if args.output.exists() or args.output.is_symlink():
        raise FileExistsError('result directory already exists')
    if not args.output.parent.is_dir():
        raise ValueError('output parent directory must exist')
    if args.archive:
        if any(x is not None for x in (args.diagonal_fov, args.stride, args.telemetry,
                                      args.decoded_telemetry, args.video_start, args.offset_range)) or args.allow_dji_key_request:
            raise ValueError('archive replay uses its own immutable source inputs; omit raw-video options')
        if not args.archive.is_dir():
            raise ValueError('archive directory does not exist')
        if args.legacy_python is not None and not args.legacy_python.is_file():
            raise ValueError('legacy Python interpreter does not exist')
        return
    if args.legacy_python is not None:
        raise ValueError('--legacy-python is only supported for archive replay')
    if not args.video.is_file():
        raise ValueError('video file does not exist')
    if args.diagonal_fov is None or not math.isfinite(args.diagonal_fov) or not 0 < args.diagonal_fov < 180:
        raise ValueError('provide the camera nominal diagonal field of view in degrees')
    if args.stride is not None and args.stride <= 0:
        raise ValueError('stride must be positive')
    if args.telemetry is None:
        if any(x is not None for x in (args.decoded_telemetry, args.video_start, args.offset_range)) or args.allow_dji_key_request:
            raise ValueError('telemetry options require the original DJI TXT log')
    else:
        if not args.telemetry.is_file():
            raise ValueError('DJI TXT log does not exist')
        if args.decoded_telemetry is not None and not args.decoded_telemetry.is_file():
            raise ValueError('decoded telemetry file does not exist')
        bounds = args.offset_range
        if bounds is None or not all(math.isfinite(x) for x in bounds) or bounds[0] >= bounds[1]:
            raise ValueError('provide a finite, increasing --offset-range for the clock review')
        if args.decoded_telemetry is not None and args.allow_dji_key_request:
            raise ValueError('an existing decoded log does not need a DJI key request')


def probe(video):
    """Read decoded presentation stamps independently of the OpenCV front end."""
    binary = shutil.which('ffprobe')
    if binary is None:
        raise RuntimeError('install FFmpeg with ffprobe on PATH')
    call = [binary, '-v', 'error', '-select_streams', 'v', '-show_streams', '-show_format',
            '-show_frames', '-show_entries',
            'stream=index,width,height:stream_tags=creation_time:format_tags=creation_time:frame=best_effort_timestamp_time',
            '-of', 'json', str(video.resolve())]
    result = subprocess.run(call, capture_output=True, text=True, check=False)
    if result.returncode or result.stderr.strip():
        raise ValueError('ffprobe could not decode the complete video')
    data = json.loads(result.stdout)
    if len(data.get('streams', [])) != 1:
        raise ValueError('exactly one video stream is required')
    try:
        stamps = [float(x['best_effort_timestamp_time']) for x in data['frames']]
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError('video has missing presentation timestamps') from exc
    if len(stamps) < 2 or not all(math.isfinite(x) for x in stamps) or any(b <= a for a, b in zip(stamps, stamps[1:])):
        raise ValueError('video presentation timestamps must be finite and strictly increasing')
    stream = data['streams'][0]
    creation = stream.get('tags', {}).get('creation_time') or data.get('format', {}).get('tags', {}).get('creation_time')
    return {'source_sha256': digest(video), 'decoder': 'ffprobe',
            'provenance': 'decoded-file-presentation-time-relative-to-first-frame',
            'original_first_pts_s': stamps[0], 'presentation_seconds': [x-stamps[0] for x in stamps],
            'width': int(stream['width']), 'height': int(stream['height']), 'container_creation_utc': creation}


def observe(video, timeline, fov, stride):
    import cv2
    import numpy as np
    from aerospatial_tools.VisualFrontend.aerial_frontend import estimate_aerial_pair

    if digest(video) != timeline['source_sha256']:
        raise ValueError('video identity changed')
    pts = timeline['presentation_seconds']
    width, height = timeline['width'], timeline['height']
    focal = math.hypot(width, height) / (2 * math.tan(math.radians(fov / 2)))
    k = np.array([[focal, 0, (width-1)/2], [0, focal, (height-1)/2], [0, 0, 1.]])
    cap = cv2.VideoCapture(str(video))
    rows, previous, count = [], None, 0
    try:
        while True:
            ok, image = cap.read()
            if not ok:
                break
            frame = count
            count += 1
            if frame >= len(pts) or image.shape[:2] != (height, width):
                raise ValueError('decoded frame geometry or count disagrees with timeline')
            if frame % stride and frame != len(pts)-1:
                continue
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            if previous is not None:
                old_frame, old = previous
                pair = estimate_aerial_pair(old, gray, k, 1_000_000_000+round(pts[old_frame]*1e9),
                                            1_000_000_000+round(pts[frame]*1e9))
                rows.append({'first_frame': old_frame, 'second_frame': frame,
                             'first_pts_s': pts[old_frame], 'second_pts_s': pts[frame],
                             'status': pair.status, 'reason': pair.reason,
                             'nominal_relative_rotation': None if pair.rotation is None else pair.rotation.tolist(),
                             'translation_unit_direction': pair.translation_direction,
                             'scale_provenance': pair.scale_provenance, 'inliers': pair.inliers,
                             'median_reprojection_px': pair.median_reprojection_px})
                if len(rows) % 40 == 0:
                    print(f'Observed {len(rows)} image pairs', flush=True)
            previous = frame, gray
    finally:
        cap.release()
    if count != len(pts) or not rows:
        raise ValueError('incomplete video decode')
    return {'scope': 'unscaled nominal image geometry', 'source_sha256': timeline['source_sha256'],
            'nominal_intrinsics': k.tolist(), 'nominal_diagonal_fov_deg': fov, 'stride': stride,
            'width': width, 'rows': rows, 'counts': dict(Counter(x['status'] for x in rows)),
            'independent_truth': 0}


def decode_txt(args):
    if args.decoded_telemetry is not None:
        payload = read(args.decoded_telemetry)
    else:
        from aerospatial_tools.Observation.offline_dji_txt import build_payload
        try:
            from pydjirecord import DJILog
        except ImportError as exc:
            raise RuntimeError('install the optional authorized pydjirecord decoder or supply --decoded-telemetry') from exc
        raw = args.telemetry.read_bytes()
        payload = build_payload(raw, DJILog.from_bytes(raw), decode=True,
                                allow_request=args.allow_dji_key_request, api_key=os.environ.get('DJI_API_KEY'))
    if not isinstance(payload, dict) or payload.get('decrypted') != 1 or payload.get('source_sha256') != digest(args.telemetry) or not payload.get('frames'):
        raise ValueError('decoded TXT identity or content mismatch')
    return payload


def telemetry_track(payload):
    """One reported position source, never duplicated or called independent truth."""
    from aerospatial_tools.HostIO.site_geodesy import GeodeticPoint, LocalSite
    from aerospatial_tools.Observation.offline_recorded_fusion import timestamp, collapse_samples

    samples, site = [], None
    for index, frame in enumerate(payload['frames']):
        try:
            t = timestamp(frame['custom']['date_time'])
            osd = frame['osd']
            lat, lon, height = (float(osd[k]) for k in ('latitude', 'longitude', 'height'))
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        if t <= 1e9 or not all(math.isfinite(x) for x in (t, lat, lon, height)) or not (-90 <= lat <= 90 and -180 <= lon <= 180) or lat == lon == 0:
            continue
        if site is None:
            site = LocalSite(GeodeticPoint(lat, lon, 0.), 'offline-recorded-enu')
        samples.append((t, [*site.horizontal_enu(lat, lon), height], index))
    times, pos, ids = collapse_samples(samples)
    return [{'reported_time_s': float(t), 'position_m': p.tolist(), 'source_txt_frames': i,
             'quality': 'single-source-DJI-position-unvalidated'} for t, p, i in zip(times, pos, ids)]


def align_telemetry(args, source, timeline, multiview, payload):
    """Review actual reported time; decline global placement without supporting evidence."""
    import numpy as np
    from aerospatial_tools.Observation.offline_clock_review import run as clock_review
    from aerospatial_tools.Observation.offline_global_tracks import priors, STRIDE
    from aerospatial_tools.Observation.offline_recorded_fusion import timestamp

    write(source/'txt-decoded.json', payload)
    track = telemetry_track(payload)
    start_value = args.video_start or timeline['container_creation_utc']
    if not start_value:
        raise ValueError('video has no creation time; provide --video-start with timezone')
    start = datetime.fromtimestamp(timestamp(start_value), timezone.utc).isoformat()
    write(source/'manifest.json', {'video_creation_utc': start, 'video_duration_s': timeline['presentation_seconds'][-1],
                                   'files': {'video.mp4': {'sha256': timeline['source_sha256'], 'bytes': (source/'video.mp4').stat().st_size}},
                                   'timing_origin': 'operator-supplied' if args.video_start else 'container-creation-time-candidate'})
    lo, hi = args.offset_range
    write(source/'combined-source-associations.json', {'scope': 'operator-bounded clock search; no DAT associations',
                                                     'clock_search_bounds_s': {'min': lo, 'max': hi}})
    write(source/'recorded-fusion-native-dense.json', {'scope': 'single related DJI TXT position source',
          'recorded_trajectory': track, 'source_identity': {n: digest(source/n) for n in ('txt-decoded.json', 'video-timeline.json', DENSE)},
          'independent_reference': 0, 'metric_map': 0})
    clock = clock_review(source, DENSE)
    write(source/'clock-review-native-dense.json', clock)
    if clock['same_recording_relative_clock_supported'] != 1:
        return track, clock, 'clock-review-rejected'
    first = min(c['first_frame'] for c in multiview['components'])
    last = max(c['last_frame'] for c in multiview['components'])
    frames = np.unique(np.r_[np.arange(first, last, STRIDE), last])
    try:
        # The same preflight checks as the global solver; do not relax the position or temporal gates.
        priors(source, {'digest': timeline['source_sha256'], 'times': np.array(timeline['presentation_seconds'])[frames]})
    except ValueError as exc:
        if str(exc) not in ('unsupported telemetry interval', 'insufficient scale baseline'):
            raise
        return track, clock, str(exc)
    return track, clock, 'ready'


def local_result(dest, multiview, timeline, registered):
    import numpy as np
    from aerospatial_tools.Observation.offline_map_export import write_ply
    from aerospatial_tools.Observation.offline_local_view import render

    clouds = dest/'components'
    clouds.mkdir()
    cameras = []
    view = []
    for index, component in enumerate(multiview['components']):
        points = component['landmarks']
        write_ply(clouds/f'component-{index:03d}.ply', [(index, points)])
        poses = []
        for pose in component['poses']:
            frame = pose['frame']
            r, t = np.asarray(pose['rotation']), np.asarray(pose['translation'])
            poses.append({'frame': frame, 'pts_s': timeline['presentation_seconds'][frame],
                          'center': (-r.T@t).tolist(), 'rotation_world_to_camera': r.tolist()})
        cameras.append({'component': index, 'poses': poses})
        view.append({'id': f'local-{index}', 'label': f'Local component {index}', 'points': points, 'path': [p['center'] for p in poses]})
    # Registered pair clouds belong to a separate, evidence-checked coordinate graph.
    links = dest/'registered-components'
    links.mkdir()
    for index, group in enumerate(registered['components']):
        write_ply(links/f'group-{index:03d}.ply', [(index, group['points'])])
        view.append({'id': f'group-{index}', 'label': f'Registered group {index}', 'points': group['points'], 'path': []})
    write(dest/'cameras.json', {'coordinates': 'independent arbitrary-unit component frames', 'components': cameras})
    (dest/'AeroSpatial-flight.html').write_text(render(view), encoding='utf-8')


def run_raw(args, source, dest):
    from aerospatial_tools.Observation.offline_relative_reconstruction import run as pairs
    from aerospatial_tools.Observation.offline_multiview_map import run as multiview_run
    from aerospatial_tools.Observation.offline_relative_map import merge_patches
    from aerospatial_tools.Observation.offline_fragment_registration import run as register
    import numpy as np

    payload = decode_txt(args) if args.telemetry is not None else None
    source.mkdir(mode=0o700)
    # Copy locally: inputs stay read-only, and all downstream identity checks refer to the same bytes.
    shutil.copyfile(args.video, source/'video.mp4')
    timeline = probe(source/'video.mp4')
    if digest(args.video) != timeline['source_sha256']:
        raise ValueError('original video changed during intake')
    write(source/'video-timeline.json', timeline)
    visual = observe(source/'video.mp4', timeline, args.diagonal_fov, args.stride or 5)
    write(source/GEOMETRY, visual)
    write(source/DENSE, visual)
    patch = pairs(source, GEOMETRY, carry=False)
    write(source/PATCHES, patch)
    multiview = multiview_run(source)
    if not multiview['components']:
        raise ValueError('no geometrically admitted 3D component; use footage with texture and camera translation')
    write(source/MULTIVIEW, multiview)
    parts, checks = merge_patches(patch['patches'], visual['rows'], np.asarray(visual['nominal_intrinsics']), optimize=True)
    write(source/'relative-map.json', {'source_sha256': visual['source_sha256'], 'components': parts, 'link_checks': checks,
                                     'metric_map': 0, 'independent_reference': 0})
    registered = register(source, 'relative-map.json', PATCHES, GEOMETRY, neighbor_span=3)
    dest.mkdir(mode=0o700)
    write(dest/'registered-relative-map.json', registered)
    write(dest/MULTIVIEW, multiview)
    write(dest/'visual-observations.json', visual)
    write(dest/'video-timeline.json', timeline)
    local_result(dest, multiview, timeline, registered)
    summary = {'mode': 'video-only' if args.telemetry is None else 'video-and-DJI-TXT',
               'video_sha256': timeline['source_sha256'], 'frames': len(timeline['presentation_seconds']),
               'landmarks': multiview['landmarks'], 'poses': multiview['poses'], 'local_components': multiview['component_count'],
               'pair_components_before': registered['original_components'], 'pair_components_after': registered['result_components'],
               'global_status': 'not-requested', 'independent_reference': 0, 'metric_map': 0, 'verified_exposure_alignment': 0}
    if args.telemetry is not None:
        track, clock, status = align_telemetry(args, source, timeline, multiview, payload)
        write(dest/'telemetry-trajectory.json', {'coordinates': 'reported DJI local ENU, unvalidated', 'positions': track})
        write(dest/'clock-review.json', clock)
        summary['global_status'] = status
        if status == 'ready':
            from aerospatial_tools.Observation.offline_global_map import run as global_run
            result = global_run(source, dest/'global')
            summary['global_status'] = 'provisional-candidate'
            summary['global'] = result
    write(dest/'summary.json', summary)
    return summary


def replay_archive(archive, dest, temporary, legacy_python=None):
    from aerospatial_tools.Observation.offline_multiview_map import run as multiview_run
    from aerospatial_tools.Observation.offline_global_map import run as global_run

    restored = temporary/'restored.json'
    if legacy_python is None:
        write(restored, multiview_run(archive))
    else:
        completed = subprocess.run([str(legacy_python.resolve()), '-m',
            'aerospatial_tools.Observation.offline_multiview_map', str(archive.resolve()), str(restored.resolve())], check=False)
        if completed.returncode or not restored.is_file():
            raise RuntimeError('original vision interpreter could not restore the archive')
    return global_run(archive, dest, restored=restored)


def run(args):
    validate_options(args)
    if sys.version_info < (3, 11):
        raise RuntimeError('recorded reconstruction requires Python 3.11 or newer')
    try:
        import cv2  # noqa: F401
        import numpy  # noqa: F401
        import scipy  # noqa: F401
    except ImportError as exc:
        raise RuntimeError('install reconstruction dependencies with pip install -e ".[mapping]"') from exc
    with tempfile.TemporaryDirectory(prefix='aero-reconstruct-', dir=args.output.parent) as name:
        temp = Path(name)
        dest = temp/'result'
        result = (replay_archive(args.archive, dest, temp, args.legacy_python) if args.archive else run_raw(args, temp/'source', dest))
        if args.output.exists() or args.output.is_symlink():
            raise FileExistsError('result directory already exists')
        os.rename(dest, args.output)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    arguments(parser)
    print(json.dumps(run(parser.parse_args()), indent=2, allow_nan=False))
