"""Evidence-carrying CPU/CUDA selection for passive XYZ transforms."""
from contextlib import ExitStack
from dataclasses import dataclass
import re
from threading import Lock
from time import perf_counter_ns

import numpy as np

from aerospatial_tools.process_memory import ResourceBudgetExceeded, budget_allocation, check_host_budgets
from aerospatial_tools.dense_mesh import _project_prepared, _projection_inputs, rigid, transform_points


_CUDA = Lock()  # Serialize our own probe/admit/execute; external processes are not reserved.


class AcceleratorUnavailable(RuntimeError):
    """The explicitly required physical accelerator cannot be admitted."""


class AcceleratorBudgetViolation(RuntimeError):
    """An executed accelerator result cannot meet the selected accounting gate."""


@dataclass(frozen=True)
class CUDADeviceSnapshot:
    uuid: str | None
    free_bytes: int
    total_bytes: int

    @property
    def accounting_valid(self):
        return (type(self.uuid) is str and re.fullmatch(
                    r'(?:GPU|MIG)-[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}',self.uuid
                ) is not None
                and type(self.free_bytes) is int and type(self.total_bytes) is int
                and 0<=self.free_bytes<=self.total_bytes<2**63 and self.total_bytes>0)

    @property
    def used_bytes(self):
        return self.total_bytes-self.free_bytes


@dataclass(frozen=True)
class CUDAResidencyBudget:
    """Cooperative admission for measured device-scope occupancy, not a hard cap."""
    maximum_bytes: int

    def __post_init__(self):
        if type(self.maximum_bytes) is not int or not 1<=self.maximum_bytes<=2**40:
            raise ValueError('invalid CUDA observed residency budget')

    def preflight(self,before,workspace_bytes):
        if not isinstance(before,CUDADeviceSnapshot) or not before.accounting_valid:
            return 'cuda-accounting-unverified'
        if type(workspace_bytes) is not int or workspace_bytes<0:
            raise ValueError('invalid CUDA workspace estimate')
        if before.used_bytes+workspace_bytes>self.maximum_bytes:
            return 'cuda-observed-residency-budget'
        return None

    def confirm(self,before,after):
        if (not isinstance(before,CUDADeviceSnapshot) or not before.accounting_valid
                or not isinstance(after,CUDADeviceSnapshot) or not after.accounting_valid
                or before.uuid.casefold()!=after.uuid.casefold()
                or before.total_bytes!=after.total_bytes):
            raise AcceleratorBudgetViolation('CUDA accounting changed after execution; result rejected')
        if max(before.used_bytes,after.used_bytes)>self.maximum_bytes:
            raise AcceleratorBudgetViolation('CUDA observed residency exceeded budget; result rejected')
        return after.used_bytes



@dataclass(frozen=True)
class GeometryDispatch:
    points: np.ndarray
    backend: str
    reason: str
    elapsed_ns: int
    estimated_device_workspace_bytes: int
    device_free_bytes: int | None
    cuda_observed_used_before_bytes: int | None = None
    cuda_observed_used_after_bytes: int | None = None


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
        context=cuda.current_context()
        free,total=context.get_memory_info()
        if type(free) is not int or type(total) is not int or not 0<=free<=total or total<=0:
            return 'cuda-memory-unavailable',None
        try:
            identity=getattr(context.device,'uuid',None)
        except Exception:
            identity=None
        return 'physical-cuda',CUDADeviceSnapshot(identity,free,total)
    except Exception:
        return 'cuda-probe-failed',None


def _policy(preference,minimum_cuda_points,maximum_cuda_bytes,device_headroom_bytes):
    if (preference not in ('auto','cpu','cuda') or type(minimum_cuda_points) is not int
            or not 1<=minimum_cuda_points<=1048576 or type(maximum_cuda_bytes) is not int
            or not 1<=maximum_cuda_bytes<=2**40 or type(device_headroom_bytes) is not int
            or not 0<=device_headroom_bytes<=2**40):
        raise ValueError('invalid geometry dispatch policy')


def _dispatch(count,estimate,operation,valid,*,preference,minimum_cuda_points,maximum_cuda_bytes,
              device_headroom_bytes,residency_budget=None,resource_budget=None):
    def run(backend,reason,free=None,before=None):
        observed_before=observed_after=None
        start=perf_counter_ns()
        result=operation(backend)
        elapsed=perf_counter_ns()-start
        if (result.shape!=(count,3) or not np.isfinite(result[valid]).all()
                or not np.isnan(result[~valid]).all()):
            raise RuntimeError('invalid geometry backend output')
        if before is not None:
            after_reason,after=_physical_cuda()
            observed_before=before.used_bytes
            observed_after=residency_budget.confirm(before,after if after_reason=='physical-cuda' else None)
        check_host_budgets(None,resource_budget)
        return GeometryDispatch(result,backend,reason,elapsed,estimate,free,observed_before,observed_after)

    if preference=='cpu':
        return run('cpu','explicit-cpu')
    if preference=='auto' and count<minimum_cuda_points:
        return run('cpu','below-cuda-batch-threshold')
    if estimate>maximum_cuda_bytes:
        if preference=='cuda':
            raise AcceleratorUnavailable('cuda-workspace-budget')
        return run('cpu','cuda-workspace-budget')
    if resource_budget is not None and resource_budget.maximum_device_observed_bytes is None:
        if preference=='cuda':
            raise AcceleratorUnavailable('shared budget disallows device memory')
        return run('cpu','shared budget disallows device memory')
    with _CUDA, ExitStack() as lease:
        reason,snapshot=_physical_cuda()
        free=None if snapshot is None else snapshot.free_bytes
        if free is not None and free<estimate+device_headroom_bytes:
            reason='cuda-device-headroom'
        if reason=='physical-cuda' and residency_budget is not None:
            reason=residency_budget.preflight(snapshot,estimate) or reason
        if reason=='physical-cuda' and resource_budget is not None:
            try:
                lease.enter_context(resource_budget.reserve('CUDA geometry',host_bytes=0,device_bytes=estimate))
            except ResourceBudgetExceeded:
                reason='shared device workspace exceeded'
        if reason=='physical-cuda':
            return run('cuda',reason,free,snapshot if residency_budget is not None else None)
    if preference=='cuda':
        raise AcceleratorUnavailable(reason)
    return run('cpu',reason,free)

def _observed_gate(maximum_cuda_observed_bytes,resource_budget):
    if resource_budget is not None and resource_budget.maximum_device_observed_bytes is not None:
        observed=resource_budget.maximum_device_observed_bytes
        maximum_cuda_observed_bytes=(observed if maximum_cuda_observed_bytes is None else
                                    min(CUDAResidencyBudget(maximum_cuda_observed_bytes).maximum_bytes,observed))
    return None if maximum_cuda_observed_bytes is None else CUDAResidencyBudget(maximum_cuda_observed_bytes)


def dispatch_transform(points, rotation, translation, *, preference='auto', minimum_cuda_points=4096,
                       maximum_cuda_bytes=64*1024**2, device_headroom_bytes=16*1024**2,
                       maximum_cuda_observed_bytes=None,resource_budget=None,resource_workspace_bytes=None):
    """Compute one real transform. Auto fallback happens before any CUDA execution."""
    _policy(preference,minimum_cuda_points,maximum_cuda_bytes,device_headroom_bytes)
    with budget_allocation(resource_budget,'geometry',resource_workspace_bytes):
        budget=_observed_gate(maximum_cuda_observed_bytes,resource_budget)
        p=np.ascontiguousarray(points,dtype=np.float64)
        r,t=rigid(rotation,translation)
        if (p.ndim!=2 or p.shape[1]!=3 or not 1<=len(p)<=1048576
                or not np.isfinite(p).all() or np.abs(p).max()>1e6):
            raise ValueError('invalid XYZ batch')
        return _dispatch(len(p),2*p.nbytes+r.nbytes+t.nbytes,
                         lambda backend: transform_points(p,r,t,backend=backend),
                         np.ones(len(p),dtype=bool),preference=preference,minimum_cuda_points=minimum_cuda_points,
                         maximum_cuda_bytes=maximum_cuda_bytes,device_headroom_bytes=device_headroom_bytes,
                         residency_budget=budget,resource_budget=resource_budget)


def dispatch_project(depth, intrinsics, rotation, translation, *, step=1, preference='auto',
                         minimum_cuda_points=4096, maximum_cuda_bytes=64*1024**2, device_headroom_bytes=16*1024**2,
                           maximum_cuda_observed_bytes=None,resource_budget=None,resource_workspace_bytes=None):
    """Project one RGB-D depth image with per-frame backend provenance."""
    _policy(preference,minimum_cuda_points,maximum_cuda_bytes,device_headroom_bytes)
    with budget_allocation(resource_budget,'geometry',resource_workspace_bytes):
        budget=_observed_gate(maximum_cuda_observed_bytes,resource_budget)
        z,k,r,t=_projection_inputs(depth,intrinsics,rotation,translation,step)
        valid=(np.isfinite(z)&(z>=.05)&(z<=100)).ravel()
        # Padded host input is contiguous. Device estimate counts depth, XYZ
        # projection and transform arrays, and the three calibration arrays.
        estimate=z.nbytes+z.size*3*8*2+k.nbytes+r.nbytes+t.nbytes
        return _dispatch(z.size,estimate,lambda backend: _project_prepared(z,k,r,t,step,backend),valid,
                         preference=preference,minimum_cuda_points=minimum_cuda_points,
                         maximum_cuda_bytes=maximum_cuda_bytes,device_headroom_bytes=device_headroom_bytes,
                         residency_budget=budget,resource_budget=resource_budget)
