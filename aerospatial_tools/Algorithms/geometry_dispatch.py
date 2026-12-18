"""Evidence-carrying CPU/CUDA selection for passive XYZ transforms."""
from dataclasses import dataclass
from threading import Lock
from time import perf_counter_ns

import numpy as np

from aerospatial_tools.dense_mesh import _project_prepared, _projection_inputs, rigid, transform_points


_CUDA = Lock()  # Serialize our own probe/admit/execute; external processes are not reserved.


class AcceleratorUnavailable(RuntimeError):
    """The explicitly required physical accelerator cannot be admitted."""


@dataclass(frozen=True)
class GeometryDispatch:
    points: np.ndarray
    backend: str
    reason: str
    elapsed_ns: int
    estimated_device_workspace_bytes: int
    device_free_bytes: int | None


def _physical_cuda():
    try:
        from numba import config, cuda
    except ImportError:
        return 'cuda-dependency-missing',None
    if config.ENABLE_CUDASIM:
        return 'cuda-simulator',None
    try:
        if not cuda.is_available():
            return 'cuda-unavailable',None
        info=cuda.current_context().get_memory_info()
        free,total=info
        if type(free) is not int or type(total) is not int or not 0<=free<=total or total<=0:
            return 'cuda-memory-unavailable',None
        return 'physical-cuda',free
    except Exception:
        return 'cuda-probe-failed',None


def _policy(preference,minimum_cuda_points,maximum_cuda_bytes,device_headroom_bytes):
    if (preference not in ('auto','cpu','cuda') or type(minimum_cuda_points) is not int
            or not 1<=minimum_cuda_points<=1048576 or type(maximum_cuda_bytes) is not int
            or not 1<=maximum_cuda_bytes<=2**40 or type(device_headroom_bytes) is not int
            or not 0<=device_headroom_bytes<=2**40):
        raise ValueError('invalid geometry dispatch policy')


def _dispatch(count,estimate,operation,valid,*,preference,minimum_cuda_points,maximum_cuda_bytes,
              device_headroom_bytes):
    def run(backend,reason,free=None):
        start=perf_counter_ns()
        result=operation(backend)
        elapsed=perf_counter_ns()-start
        if (result.shape!=(count,3) or not np.isfinite(result[valid]).all()
                or not np.isnan(result[~valid]).all()):
            raise RuntimeError('invalid geometry backend output')
        return GeometryDispatch(result,backend,reason,elapsed,estimate,free)

    if preference=='cpu':
        return run('cpu','explicit-cpu')
    if preference=='auto' and count<minimum_cuda_points:
        return run('cpu','below-cuda-batch-threshold')
    if estimate>maximum_cuda_bytes:
        if preference=='cuda':
            raise AcceleratorUnavailable('cuda-workspace-budget')
        return run('cpu','cuda-workspace-budget')
    with _CUDA:
        reason,free=_physical_cuda()
        if free is not None and free<estimate+device_headroom_bytes:
            reason='cuda-device-headroom'
        if reason=='physical-cuda':
            return run('cuda',reason,free)
    if preference=='cuda':
        raise AcceleratorUnavailable(reason)
    return run('cpu',reason,free)

def dispatch_transform(points, rotation, translation, *, preference='auto', minimum_cuda_points=4096,
                       maximum_cuda_bytes=64*1024**2, device_headroom_bytes=16*1024**2):
    """Compute one real transform. Auto fallback happens before any CUDA execution."""
    _policy(preference,minimum_cuda_points,maximum_cuda_bytes,device_headroom_bytes)
    p=np.ascontiguousarray(points,dtype=np.float64)
    r,t=rigid(rotation,translation)
    if (p.ndim!=2 or p.shape[1]!=3 or not 1<=len(p)<=1048576
            or not np.isfinite(p).all() or np.abs(p).max()>1e6):
        raise ValueError('invalid XYZ batch')
    return _dispatch(len(p),2*p.nbytes+r.nbytes+t.nbytes,
                     lambda backend: transform_points(p,r,t,backend=backend),
                     np.ones(len(p),dtype=bool),preference=preference,minimum_cuda_points=minimum_cuda_points,
                     maximum_cuda_bytes=maximum_cuda_bytes,device_headroom_bytes=device_headroom_bytes)


def dispatch_project(depth, intrinsics, rotation, translation, *, step=1, preference='auto',
                     minimum_cuda_points=4096, maximum_cuda_bytes=64*1024**2, device_headroom_bytes=16*1024**2):
    """Project one RGB-D depth image with per-frame backend provenance."""
    _policy(preference,minimum_cuda_points,maximum_cuda_bytes,device_headroom_bytes)
    z,k,r,t=_projection_inputs(depth,intrinsics,rotation,translation,step)
    valid=(np.isfinite(z)&(z>=.05)&(z<=100)).ravel()
    # Padded host input is contiguous. Device estimate counts depth, XYZ
    # projection and transform arrays, and the three calibration arrays.
    estimate=z.nbytes+z.size*3*8*2+k.nbytes+r.nbytes+t.nbytes
    return _dispatch(z.size,estimate,lambda backend: _project_prepared(z,k,r,t,step,backend),valid,
                     preference=preference,minimum_cuda_points=minimum_cuda_points,
                     maximum_cuda_bytes=maximum_cuda_bytes,device_headroom_bytes=device_headroom_bytes)
