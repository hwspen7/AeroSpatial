"""Schema-selected session auditing without any observation presets."""

from dataclasses import dataclass
from pathlib import Path

from .audit_models import AuditResult, AuditRule
from .events import read_events


@dataclass(frozen=True)
class AuditSchema:
    name: str
    rules: tuple[AuditRule, ...]

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("audit schema requires a name")
        names = set()
        for rule in self.rules:
            if rule.name in names:
                raise ValueError(f"duplicate audit rule: {rule.name}")
            names.add(rule.name)


def audit_session(path: Path, *, schema: AuditSchema) -> AuditResult:
    events = list(read_events(path))
    findings = [finding for rule in schema.rules for finding in rule.inspect(events)]
    return AuditResult(len(events), findings, [rule.name for rule in schema.rules])
