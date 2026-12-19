# Host deployment policy

The host defines where and for what purpose it may collect, retain, and
export each data class. AeroSpatial does not choose jurisdictions, infer
consent, or certify legal compliance. A regional designation is not a
substitute for source consent, access grants, or onward disclosure review.

Managed Python hosts create a policy once and give it to production
camera ingestion and local export operations. Region names below are host
labels, not jurisdiction identifiers:

```python
from aerospatial_tools.Governance.regional import DeploymentPolicy
from aerospatial_tools.privacy import redact_session

policy = DeploymentPolicy({
    "managed-collection": {("collect", "camera"), ("retain", "camera")},
    "approved-review": {("export", "session"), ("export", "map")},
}, audit=append_durable_decision)

redact_session(source, destination, policy=policy, region="approved-review")
```

The host supplies `append_durable_decision` and owns its access controls,
confidentiality, retention and failure handling. The hook must raise or
return false if it cannot record the decision; that failure denies I/O.
The decision includes an event ID, configured region if known, action,
classification, verdict, and reason, without source paths or capture
content. Camera ingest and its local retained state require separate
collection and retention permissions. The existing local scene and
session export functions require an export decision when a deployment
policy or region is given. Destinations outside these supported adapters
must enforce host decisions before copying, transmitting, or sharing.
Legacy purely local calls without either argument are maintained; they
provide no regional authorization. Run `audit-gate regional-policy` to
exercise allow, default/unknown deny, and audit failure.
