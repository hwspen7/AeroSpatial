"""Compatibility entry for the observation application's session audit schema."""

from __future__ import annotations

from pathlib import Path
from .audit_core import AuditSchema, audit_session
from .audit_models import AuditResult, AuditRule
from .audit_rules import CommandPairingRule, GimbalEnvelopeRule, SensorAgeRule

DEFAULT_RULES: tuple[AuditRule, ...] = (SensorAgeRule(), GimbalEnvelopeRule(), CommandPairingRule())


def audit(path: Path, rules: tuple[AuditRule, ...] = DEFAULT_RULES) -> AuditResult:
    return audit_session(path, schema=AuditSchema("legacy-observation-session", rules))
