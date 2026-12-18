"""Incremental VIO worker for a trusted local calibrated producer."""
import argparse
from contextlib import contextmanager
import json
from math import prod
from pathlib import Path
import sys
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED, ZIP_STORED
from zlib import error as CompressionError

import numpy as np

from aerospatial_tools.camera_replay import tracks
from aerospatial_tools.incremental_vio import CalibratedFrame, IncrementalVIO


FRAME_FIELDS = {'receipt_ns', 'exposure_ns', 'uncertainty_ns', 'luma', 'body_from_camera', 'depth_m'}
INITIAL_FIELDS = FRAME_FIELDS | {'calibration', 'clock_domain', 'imu_mount', 'intrinsics',
                                 'enu_from_body0', 'velocity0', 'bias0'}
BATCH_FIELDS = FRAME_FIELDS | {'calibration', 'imu_ns', 'imu'}
MAX_ARCHIVE_BYTES = 256 * 1024**2
MAX_LINE = 1024


@contextmanager
def _archive(path, fields):
    # Both passes use one opened file, so atomic replacement cannot mix versions.
    with path.open('rb') as stream:
        with ZipFile(stream) as archive:
            items = archive.infolist()
            if (len(items) != len(fields) or {i.filename for i in items} != {f'{k}.npy' for k in fields}
                    or sum(i.file_size for i in items) > MAX_ARCHIVE_BYTES):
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
    with _archive(initial, INITIAL_FIELDS) as data:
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

    for line in iter(lambda: source.readline(MAX_LINE + 1), ''):
        if len(line) > MAX_LINE:
            while line and not line.endswith('\n'):
                line = source.readline(MAX_LINE + 1)
            print(json.dumps(dict(batch=None, status='rejected', reason='camera stream request too long')),
                  file=output, flush=True)
            continue
        name = line.strip()
        if not name:
            continue
        try:
            with _archive(_file(inbox, name), BATCH_FIELDS) as data:
                frames = read_frames(data, 1, 5)
                run_calibration = np.asarray(data['calibration'])
                if run_calibration.shape or run_calibration.dtype.kind != 'U' or str(run_calibration) != calibration:
                    raise ValueError('camera stream calibration changed')
                poses, evidence = estimator.advance(frames, data['imu_ns'], data['imu'])
            result = dict(batch=name, status='accepted', scale='aligned-depth-m', calibration=calibration,
                          frame='first-sensor-meters', pose_matrices=poses.tolist(),
                          exposure_ns=[str(int(f.exposure_ns)) for f in frames],
                          inliers=evidence.inliers, pixel_rms=evidence.pixel_rms)
        except (ValueError, KeyError, OSError, EOFError, BadZipFile, CompressionError) as exc:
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
