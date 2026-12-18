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
