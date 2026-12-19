"""Host-owned deployment policy; no geographic inference or legal interpretation."""
from collections.abc import Mapping
from types import MappingProxyType
from uuid import uuid4

_ACTIONS = frozenset({"collect", "retain", "export"})
_DATA = frozenset({"camera", "session", "map"})


class DeploymentPolicy:
    """Immutable allowlists plus a mandatory host-controlled audit writer."""

    def __init__(self, regions, audit):
        if not isinstance(regions, Mapping) or not callable(audit):
            raise ValueError("host region matrix and audit writer required")
        rules = {}
        for region, entries in regions.items():
            if type(region) is not str or not region or region != region.strip() or not region.isprintable():
                raise ValueError("invalid deployment region")
            entries = frozenset(entries)
            if any(type(pair) is not tuple or len(pair) != 2
                   or pair[0] not in _ACTIONS or pair[1] not in _DATA for pair in entries):
                raise ValueError("invalid deployment rule")
            rules[region] = entries
        self._regions = MappingProxyType(rules)
        self._audit = audit

    def require(self, region, action, classification):
        known = type(region) is str and region in self._regions
        valid = type(action) is str and type(classification) is str and action in _ACTIONS and classification in _DATA
        allowed = known and valid and (action, classification) in self._regions[region]
        reason = ("allowed" if allowed else "unknown-region" if not known else
                  "invalid-operation" if not valid else "operation-not-allowed")
        event = dict(decision_id=uuid4().hex, region=region if known else None,
                     action=action if type(action) is str and action in _ACTIONS else None,
                     classification=classification if type(classification) is str and classification in _DATA else None,
                     allowed=allowed, reason=reason)
        try:
            if self._audit(event) is False:
                raise OSError("host audit refused the decision")
        except Exception as error:
            raise PermissionError("deployment audit unavailable") from error
        if not allowed:
            raise PermissionError(f"deployment policy: {reason}")


def enforce_deployment(policy, region, action, classification):
    """Legacy local behavior applies only when neither deployment input is supplied."""
    if policy is None:
        if region is not None:
            raise PermissionError("deployment region has no configured host policy")
        return
    if not isinstance(policy, DeploymentPolicy):
        raise PermissionError("invalid deployment policy object")
    policy.require(region, action, classification)
