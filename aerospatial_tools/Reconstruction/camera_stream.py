"""Incremental VIO worker for a trusted local calibrated producer."""
import argparse
import json
from pathlib import Path
import sys
from zipfile import BadZipFile

import numpy as np

from aerospatial_tools.camera_replay import tracks
from aerospatial_tools.incremental_vio import CalibratedFrame, IncrementalVIO


def read_frames(data, minimum, maximum):
    receipt, time, error = (np.asarray(data[k]) for k in ('receipt_ns', 'exposure_ns', 'uncertainty_ns'))
    images, transforms, depth = (np.asarray(data[k])
                                 for k in ('luma', 'body_from_camera', 'depth_m'))
    if (images.ndim != 3 or not minimum <= len(images) <= maximum
            or any(v.shape != (len(images),) for v in (receipt, time, error))
            or transforms.shape != (len(images), 4, 4) or depth.shape != images.shape):
        raise ValueError('invalid camera stream frame batch')
    return [CalibratedFrame(*args) for args in zip(receipt, time, error, images, transforms, depth)]


def _file(folder, name):
    candidate = folder / name
    if (not name or Path(name).name != name or candidate.suffix != '.npz'
            or candidate.is_symlink() or not candidate.is_file()):
        raise ValueError('expected an NPZ filename inside the input directory')
    return candidate


def serve(initial, inbox, source, output):
    """Consume one local filename per line; emit one result before reading the next."""
    with np.load(initial, allow_pickle=False) as data:
        if (str(data['clock_domain']) != 'host-monotonic'
                or str(data['imu_mount']) not in ('aircraft-body', 'rig-body')):
            raise ValueError('requires mapped exposure times and rigidly mounted IMU')
        version = np.asarray(data['calibration'])
        if version.shape or version.dtype.kind != 'U' or not str(version).strip():
            raise ValueError('missing calibration version')
        calibration = str(version)
        first, = read_frames(data, 1, 1)
        estimator = IncrementalVIO(data['intrinsics'], first, data['enu_from_body0'],
                                   data['velocity0'], data['bias0'], tracks)

    for line in iter(lambda: source.readline(1025), ''):
        if len(line) > 1024:
            raise ValueError('camera stream request too long')
        name = line.strip()
        if not name:
            continue
        try:
            with np.load(_file(inbox, name), allow_pickle=False) as data:
                frames = read_frames(data, 1, 5)
                run_calibration = np.asarray(data['calibration'])
                if run_calibration.shape or run_calibration.dtype.kind != 'U' or str(run_calibration) != calibration:
                    raise ValueError('camera stream calibration changed')
                poses, evidence = estimator.advance(frames, data['imu_ns'], data['imu'])
            result = dict(batch=name, status='accepted', scale='aligned-depth-m', calibration=calibration,
                          frame='first-sensor-meters', pose_matrices=poses.tolist(),
                          exposure_ns=[str(int(f.exposure_ns)) for f in frames],
                          inliers=evidence.inliers, pixel_rms=evidence.pixel_rms)
        except (ValueError, KeyError, OSError, EOFError, BadZipFile) as exc:
            result = dict(batch=name, status='rejected', reason=str(exc))
        print(json.dumps(result, allow_nan=False), file=output, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('initial', type=Path)
    parser.add_argument('inbox', type=Path)
    args = parser.parse_args()
    if not args.inbox.is_dir():
        parser.error('inbox must be a directory')
    serve(args.initial, args.inbox, sys.stdin, sys.stdout)


if __name__ == '__main__':
    main()
