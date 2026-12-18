"""Synchronized end-to-end projection timings. Includes transfers and excludes warm-up."""
import argparse
import json
import time
import numpy as np
from aerospatial_tools.dense_mesh import project


def benchmark(backend, width, height, repeats):
    if (backend not in ('cpu', 'cuda') or not 2 <= width <= 4096 or not 2 <= height <= 2160
            or width*height > 1048576 or not 3 <= repeats <= 1000):
        raise ValueError('invalid benchmark dimensions or repetition count')
    if backend == 'cuda':
        from numba import cuda, config
        if config.ENABLE_CUDASIM or not cuda.is_available():
            raise RuntimeError('a physical CUDA device is required for timings')
    rng = np.random.default_rng(57)
    depth = rng.uniform(.2, 40, size=(height, width)).astype(np.float32)
    depth[::19, ::23] = 0
    args = (depth, [610, 620, width/2, height/2],
            [[0., 0., 1.], [0., 1., 0.], [-1., 0., 0.]], [1.12, -2., .43])
    expected = project(*args)
    actual = project(*args, backend=backend)
    np.testing.assert_allclose(actual, expected, rtol=1e-10, atol=1e-10, equal_nan=True)
    elapsed = []
    for _ in range(repeats):
        start = time.perf_counter_ns()
        actual = project(*args, backend=backend)
        elapsed.append((time.perf_counter_ns()-start)*1e-6)
    np.testing.assert_allclose(actual, expected, rtol=1e-10, atol=1e-10, equal_nan=True)
    return dict(backend=backend, width=width, height=height, repeats=repeats,
                p50_ms=float(np.median(elapsed)), p95_ms=float(np.percentile(elapsed, 95)),
                p99_ms=float(np.percentile(elapsed, 99)),
                max_abs_error_m=float(np.nanmax(np.abs(actual-expected))))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend', choices=['cpu', 'cuda'], required=True)
    parser.add_argument('--width', type=int, default=640)
    parser.add_argument('--height', type=int, default=480)
    parser.add_argument('--repeats', type=int, default=100)
    print(json.dumps(benchmark(**vars(parser.parse_args())), allow_nan=False))
