"""Read actual host RSS for cooperative process or process-tree admission."""
from dataclasses import dataclass
import sys


RSS_SCOPES = ('process','tree','process-peak')


class ResidentMemoryLimit(ValueError):
    """A host checkpoint exceeded its configured current RSS threshold."""


def _psutil():
    try:
        import psutil
    except ImportError as exc:
        raise OSError('resident memory monitoring requires the mapping extra') from exc
    return psutil


def _resident(process):
    resident=process.memory_info().rss
    if type(resident) is not int or not 0<resident<2**63:
        raise OSError('invalid resident memory measurement')
    return resident


def current_rss_bytes():
    """Current process resident bytes; never silently substitute peak or virtual memory."""
    psutil=_psutil()
    try:
        return _resident(psutil.Process())
    except (OSError,psutil.Error) as exc:
        raise OSError('cannot measure current resident memory') from exc


def peak_rss_bytes():
    """Host high-water estimate, in bytes; never substitute current or virtual memory."""
    if sys.platform.startswith('linux'):
        peak=_linux_peak_rss()
    elif sys.platform=='darwin':
        import resource
        try:
            # Darwin's getrusage reports bytes, unlike Linux's ru_maxrss.
            peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        except (OSError,ValueError) as exc:
            raise OSError('cannot measure process-peak resident memory') from exc
    elif sys.platform=='win32':
        psutil=_psutil()
        try:
            # Windows PeakWorkingSetSize is already in bytes.
            peak=psutil.Process().memory_info().peak_wset
        except (AttributeError,OSError,psutil.Error) as exc:
            raise OSError('cannot measure process-peak resident memory') from exc
    else:
        raise OSError('process-peak resident memory scope unsupported on this host')
    if type(peak) is not int or not 0<peak<2**63:
        raise OSError('invalid process-peak resident memory measurement')
    return peak


def _linux_peak_rss():
    try:
        with open('/proc/self/status','rb') as status:
            raw=status.read(65537)
    except OSError as exc:
        raise OSError('cannot measure process-peak resident memory') from exc
    rows=[line.split() for line in raw.splitlines() if line.startswith(b'VmHWM:')]
    if (len(raw)>65536 or len(rows)!=1 or len(rows[0])!=3 or rows[0][2]!=b'kB'
            or not rows[0][1].isdigit() or len(rows[0][1])>16):
        raise OSError('invalid process-peak resident memory measurement')
    return int(rows[0][1])*1024


def current_tree_rss_bytes():
    """Conservative sum of real resident bytes of the current process and its descendants.

    Use two bounded membership observations and do not silently omit a
    vanishing, inaccessible or substituted process. Shared pages can be
    counted more than once. This is admission sampling, not an OS limit.
    """
    psutil=_psutil()
    try:
        root=psutil.Process()

        def membership():
            descendants=root.children(recursive=True)
            if len(descendants)>128:
                raise OSError('resident memory process-tree exceeds the 128-descendant sampling limit')
            found=(root,*descendants)
            if len({p.pid for p in found})!=len(found):
                raise OSError('ambiguous resident memory process-tree membership')
            # Check PID identity, not only numeric pid, across the observations.
            identities={(p.pid,p.create_time()) for p in found}
            return found,identities

        for _ in range(2):
            try:
                first,before=membership()
                measured=sum(_resident(p) for p in first)
                _,after=membership()
                if before==after and all(p.is_running() for p in first):
                    if not 0<measured<2**63:
                        raise OSError('invalid process-tree resident memory total')
                    return measured
            except psutil.NoSuchProcess:
                continue
        raise OSError('cannot reliably sample a changing resident memory process-tree')
    except psutil.Error as exc:
        raise OSError('cannot measure resident memory of the process-tree') from exc


@dataclass(frozen=True)
class ResidentMemoryGuard:
    limit_bytes: int
    scope: str='process'

    def __post_init__(self):
        if type(self.limit_bytes) is not int or not 0<self.limit_bytes<2**63:
            raise ValueError('invalid resident memory limit')
        if self.scope not in RSS_SCOPES:
            raise ValueError('invalid resident memory scope')

    def check(self):
        if self.scope=='process-peak':
            observed=max(peak_rss_bytes(),current_rss_bytes())
        elif self.scope=='tree':
            observed=current_tree_rss_bytes()
        else:
            observed=current_rss_bytes()
        if observed>self.limit_bytes:
            label={'tree':' process-tree','process-peak':' process-peak'}.get(self.scope,'')
            raise ResidentMemoryLimit(f'resident memory{label} {observed} B exceeds {self.limit_bytes} B')
        return observed


def resident_memory_guard(limit_bytes,scope):
    if scope not in RSS_SCOPES:
        raise ValueError('invalid resident memory scope')
    if limit_bytes is None:
        if scope!='process':
            raise ValueError(f'{scope} resident memory scope requires an explicit limit')
        return None
    return ResidentMemoryGuard(limit_bytes,scope=scope)


class ResourceBudgetExceeded(ResidentMemoryLimit):
    """A shared budget rejected an operation before it could publish results."""


class HardResourceLimitUnavailable(OSError):
    """The requested operating-system limit could not be established."""


def _check_address_space_limit(limit):
    if not sys.platform.startswith('linux'):
        raise HardResourceLimitUnavailable('kernel address-space limit not qualified on this host')
    try:
        import resource
        soft, hard = resource.getrlimit(resource.RLIMIT_AS)
    except (ImportError, AttributeError, OSError, ValueError) as exc:
        raise HardResourceLimitUnavailable('kernel address-space limit unavailable') from exc
    if not 0 < soft <= hard <= limit:
        raise HardResourceLimitUnavailable('finite kernel address-space limits at or below policy required')


class ResourceBudget:
    """Shared in-process admission plus opt-in, verified OS address-space limit.

    Reservation bytes are an application's workspace allowance, not memory
    counters. RSS measures the selected host scope. Ordinary CUDA residency
    is observation only; an optional physical NVIDIA dmem authority requires
    independent kernel and driver cap verification.
    """
    def __init__(self, maximum_workspace_bytes, *, maximum_rss_bytes=None, rss_scope='process',
                 maximum_device_workspace_bytes=0, maximum_device_observed_bytes=None,
                 hard_address_space_bytes=None,hard_group_path=None,hard_group_memory_bytes=None,
                 hard_device_group_path=None,hard_device_uuid=None,hard_device_bytes=None):
        from threading import Lock
        for name, value, minimum in (
            ('workspace', maximum_workspace_bytes, 1),
            ('device workspace', maximum_device_workspace_bytes, 0),
        ):
            if type(value) is not int or not minimum <= value < 2**63:
                raise ValueError(f'invalid {name} ceiling')
        if maximum_device_workspace_bytes > maximum_workspace_bytes:
            raise ValueError('device workspace exceeds the shared ceiling')
        hard_device=(hard_device_group_path,hard_device_uuid,hard_device_bytes)
        self._kernel_device=None
        if any(value is not None for value in hard_device):
            if (any(value is None for value in hard_device)
                    or type(hard_device_bytes) is not int
                    or not 0<maximum_device_workspace_bytes<=hard_device_bytes<=2**40):
                raise ValueError('hard NVIDIA cap requires exact group, UUID and compatible workspace')
            if hard_group_path is not None and hard_device_group_path!=hard_group_path:
                raise ValueError('hard host and device authorities must bind the same job')
            from aerospatial_tools.device_memory_domain import NvidiaDeviceMemoryDomain
            self._kernel_device=NvidiaDeviceMemoryDomain(*hard_device)
        if ((maximum_device_workspace_bytes and self._kernel_device is None or
                maximum_device_observed_bytes is not None) and (
                not maximum_device_workspace_bytes or type(maximum_device_observed_bytes) is not int
                or not maximum_device_workspace_bytes<=maximum_device_observed_bytes<=2**40)):
            raise ValueError('device reservations require a separate observation ceiling or device authority')
        self._kernel_group=None
        if hard_group_path is not None or hard_group_memory_bytes is not None:
            if hard_address_space_bytes is not None:
                raise ValueError('select one kind of kernel host memory authority')
            if maximum_device_workspace_bytes and self._kernel_device is None:
                raise HardResourceLimitUnavailable('host cgroup does not establish a device memory cap')
            from aerospatial_tools.cgroup_budget import KernelMemoryDomain
            self._kernel_group=KernelMemoryDomain(hard_group_path,hard_group_memory_bytes)
            self._kernel_group.check()
        if hard_address_space_bytes is not None:
            if (type(hard_address_space_bytes) is not int or not 0 < hard_address_space_bytes < 2**63
                    or rss_scope == 'tree'):
                raise ValueError('hard address-space mode only bounds this process')
            if maximum_device_workspace_bytes and self._kernel_device is None:
                raise HardResourceLimitUnavailable('no hard device-memory limit verified')
            _check_address_space_limit(hard_address_space_bytes)
        if self._kernel_device is not None:
            snapshot=self._kernel_device.check()
            if maximum_device_workspace_bytes>snapshot.limit_bytes:
                raise ValueError('declared device workspace exceeds the effective kernel limit')
        self._workspace = maximum_workspace_bytes
        self._device = maximum_device_workspace_bytes
        self._device_observed=maximum_device_observed_bytes
        self._hard = hard_address_space_bytes
        self._rss = resident_memory_guard(maximum_rss_bytes,rss_scope)
        self._lock = Lock()
        self._host_reserved = self._device_reserved = 0

    @property
    def maximum_device_observed_bytes(self):
        return self._device_observed

    @property
    def hard_process_bound(self):
        return self._hard is not None

    @property
    def hard_group_bound(self):
        return self._kernel_group is not None

    @property
    def hard_device_uuid(self):
        return None if self._kernel_device is None else self._kernel_device.device_uuid

    def check_device(self):
        if self._kernel_device is None:
            raise HardResourceLimitUnavailable('no hard device memory authority selected')
        return self._kernel_device.check()

    @property
    def reserved_bytes(self):
        with self._lock:
            return self._host_reserved,self._device_reserved

    def worker_scope(self):
        """Describe the verified policy, not process-local reservation counters."""
        from hashlib import sha256
        import json

        def fingerprint(identity):
            if identity is None:
                return None
            return sha256(json.dumps(identity,separators=(',',':')).encode('ascii')).hexdigest()

        self.check_host()
        device_group=None
        if self._kernel_device is not None:
            self.check_device()
            device_group=self._kernel_device.group
        group=self._kernel_group
        resident=self._rss
        host_identity=None if group is None else group._anchor
        if self._hard is not None:
            import resource
            host_identity=resource.getrlimit(resource.RLIMIT_AS)
        limits=dict(maximum_workspace_bytes=self._workspace,
                    maximum_rss_bytes=None if resident is None else resident.limit_bytes,
                    rss_scope='process' if resident is None else resident.scope,
                    maximum_device_workspace_bytes=self._device,
                    maximum_device_observed_bytes=self._device_observed,
                    hard_address_space_bytes=self._hard,
                    hard_group_path=None if group is None else group.group,
                    hard_group_memory_bytes=None if group is None else group.ceiling,
                    hard_device_group_path=device_group,
                    hard_device_uuid=self.hard_device_uuid,
                    hard_device_bytes=None if device_group is None else self._kernel_device.ceiling)
        return dict(limits=limits,host_identity=fingerprint(host_identity),
                    device_identity=fingerprint(None if device_group is None else self._kernel_device._identity))

    @classmethod
    def from_worker_scope(cls,scope):
        if (type(scope) is not dict or set(scope)!={'limits','host_identity','device_identity'}
                or type(scope['limits']) is not dict):
            raise ValueError('invalid worker resource scope')
        budget=cls(**scope['limits'])
        if budget.worker_scope()!=scope:
            raise HardResourceLimitUnavailable('worker kernel identity or limits differ from admitted policy')
        return budget

    def check_host(self):
        if self._hard is not None:
            _check_address_space_limit(self._hard)
        resident=0 if self._rss is None else self._rss.check()
        charged=0 if self._kernel_group is None else self._kernel_group.check().current_bytes
        return max(resident,charged)

    def reserve(self, role, *, host_bytes, device_bytes=0):
        from contextlib import contextmanager
        if (not isinstance(role,str) or not role or len(role)>80 or type(host_bytes) is not int
                or type(device_bytes) is not int or min(host_bytes,device_bytes)<0
                or not 0<host_bytes+device_bytes<2**63):
            raise ValueError('invalid resource reservation')
        @contextmanager
        def lease():
            with self._lock:
                used=self.check_host()
                host=self._host_reserved+host_bytes
                device=self._device_reserved+device_bytes
                if host+device>self._workspace or device>self._device:
                    raise ResourceBudgetExceeded(f'{role}: shared workspace ceiling exceeded')
                # Deliberately conservative: resident pages may include some of
                # the outstanding workspace. Sampling gaps remain possible.
                if self._rss is not None and used+host>self._rss.limit_bytes:
                    raise ResourceBudgetExceeded(f'{role}: observed host residency plus workspace exceeds limit')
                if self._kernel_group is not None and used+host>self._kernel_group.memory_limit_bytes:
                    raise ResourceBudgetExceeded(f'{role}: kernel group usage plus workspace exceeds limit')
                if self._kernel_device is not None and device_bytes:
                    observed=self.check_device()
                    if device>observed.headroom_bytes:
                        raise ResourceBudgetExceeded(f'{role}: kernel device headroom plus workspace exceeds limit')
                self._host_reserved,self._device_reserved=host,device
            try:
                yield
            finally:
                with self._lock:
                    self._host_reserved-=host_bytes
                    self._device_reserved-=device_bytes
        return lease()


def budget_allocation(budget, role, workspace_bytes, *, device_bytes=0):
    from contextlib import nullcontext
    if budget is None:
        if workspace_bytes is not None:
            raise ValueError('workspace requires a shared resource budget')
        return nullcontext()
    if not isinstance(budget,ResourceBudget) or type(workspace_bytes) is not int or workspace_bytes<1:
        raise ValueError('shared resource budget requires explicit workspace bytes')
    return budget.reserve(role,host_bytes=workspace_bytes,device_bytes=device_bytes)


def check_host_budgets(resident,shared):
    if resident is not None:
        resident.check()
    if shared is not None:
        shared.check_host()
