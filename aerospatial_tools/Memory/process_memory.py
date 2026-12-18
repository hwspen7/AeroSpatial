"""Read actual current RSS for cooperative process or process-tree admission."""
from dataclasses import dataclass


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
        if self.scope not in ('process','tree'):
            raise ValueError('invalid resident memory scope')

    def check(self):
        observed=current_tree_rss_bytes() if self.scope=='tree' else current_rss_bytes()
        if observed>self.limit_bytes:
            label=' process-tree' if self.scope=='tree' else ''
            raise ResidentMemoryLimit(f'resident memory{label} {observed} B exceeds {self.limit_bytes} B')
        return observed


def resident_memory_guard(limit_bytes,scope):
    if scope not in ('process','tree'):
        raise ValueError('invalid resident memory scope')
    if limit_bytes is None:
        if scope!='process':
            raise ValueError('process-tree resident memory scope requires an explicit limit')
        return None
    return ResidentMemoryGuard(limit_bytes,scope=scope)
