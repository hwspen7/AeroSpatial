"""Read actual current process RSS for cooperative host admission."""
from dataclasses import dataclass


class ResidentMemoryLimit(ValueError):
    """A host checkpoint exceeded its configured current RSS threshold."""


def current_rss_bytes():
    """Current process resident bytes; never silently substitute peak or virtual memory."""
    try:
        import psutil
    except ImportError as exc:
        raise OSError('resident memory monitoring requires the mapping extra') from exc
    try:
        resident = psutil.Process().memory_info().rss
    except (OSError, psutil.Error) as exc:
        raise OSError('cannot measure current resident memory') from exc
    if type(resident) is not int or not 0 < resident < 2**63:
        raise OSError('invalid resident memory measurement')
    return resident


@dataclass(frozen=True)
class ResidentMemoryGuard:
    limit_bytes: int

    def __post_init__(self):
        if type(self.limit_bytes) is not int or not 0 < self.limit_bytes < 2**63:
            raise ValueError('invalid resident memory limit')

    def check(self):
        observed = current_rss_bytes()
        if observed > self.limit_bytes:
            raise ResidentMemoryLimit(f'resident memory {observed} B exceeds {self.limit_bytes} B')
        return observed
