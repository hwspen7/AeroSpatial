"""Optional Numba CUDA kernels. Import only for explicit accelerator use."""
import math
import numpy as np
from numba import cuda


@cuda.jit
def _project(depth, calibration, step, output):
    i = cuda.grid(1)
    if i >= output.shape[0]:
        return
    y = i // depth.shape[1]
    x = i % depth.shape[1]
    z = depth[y, x]
    if not math.isfinite(z) or z < .05 or z > 100.0:
        output[i, 0] = output[i, 1] = output[i, 2] = math.nan
        return
    output[i, 0] = (x * step - calibration[2]) * z / calibration[0]
    output[i, 1] = (y * step - calibration[3]) * z / calibration[1]
    output[i, 2] = z


@cuda.jit
def _transform(points, rotation, translation, output):
    i = cuda.grid(1)
    if i < points.shape[0]:
        for j in range(3):
            output[i, j] = (points[i, 0] * rotation[j, 0] +
                            points[i, 1] * rotation[j, 1] +
                            points[i, 2] * rotation[j, 2] + translation[j])


def transform(points, rotation, translation, *, depth=None, calibration=None, step=1):
    if not cuda.is_available():
        raise RuntimeError('CUDA explicitly requested but unavailable')
    count = depth.size if depth is not None else len(points)
    blocks = (count + 127) // 128
    if depth is not None:
        source = cuda.device_array((count, 3), dtype=np.float64)
        _project[blocks, 128](cuda.to_device(depth), cuda.to_device(calibration), step, source)
    else:
        source = cuda.to_device(points)
    result = cuda.device_array((count, 3), dtype=np.float64)
    _transform[blocks, 128](source, cuda.to_device(rotation), cuda.to_device(translation), result)
    return result.copy_to_host()
