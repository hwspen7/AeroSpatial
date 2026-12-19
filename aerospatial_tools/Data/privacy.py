"""Opt-in privacy-reduced export; raw logs are never overwritten."""

from __future__ import annotations

import json
import os
import secrets
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from .events import read_events
from .validation import validate

_START = datetime(2000, 1, 1, tzinfo=timezone.utc)
_FIELDS = frozenset(("yaw", "pitch", "roll", "gimbal_pitch", "battery_percent", "target_pitch"))
_KINDS = frozenset(("session_start", "session_end", "head", "telemetry", "calibration",
                    "arm", "disarm", "gimbal_command", "gimbal_feedback", "other"))
_SOURCES = frozenset(("simulator", "dji", "airpods", "app", "advisor", "safety", "supervisor", "other"))
_MAX_DURATION = 366 * 86400


def redact_session(source: Path, destination: Path, *, policy=None, region=None) -> int:
    """Export explicitly shareable observation fields and coarse classifications."""
    from aerospatial_tools.Governance.regional import enforce_deployment
    enforce_deployment(policy, region, "export", "session")
    if source.resolve() == destination.resolve():
        raise ValueError("input and output paths must differ")
    if destination.exists():
        raise FileExistsError(f"refusing to overwrite: {destination}")
    if validate(source).issue_count:
        raise ValueError("source recording fails sequence/timestamp integrity validation")
    events = list(read_events(source))
    if not events:
        raise ValueError("source recording is empty")
    anchor = events[0].uptime
    if events[-1].uptime - anchor > _MAX_DURATION:
        raise ValueError("recording duration exceeds supported privacy export bounds")
    ids: dict[str | None, str] = {}
    counters: dict[str | None, int] = {}
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n",
                                         dir=destination.parent, delete=False) as stream:
            temporary = Path(stream.name)
            for item in events:
                source_id = item.session_id
                if source_id not in ids:
                    ids[source_id] = "anon-" + secrets.token_hex(12)
                    counters[source_id] = 0
                elapsed = item.uptime - anchor
                fields = {name: value for name, value in item.fields.items() if name in _FIELDS}
                timestamp = item.fields.get("head_timestamp")
                if (item.kind == "gimbal_command" and timestamp is not None
                        and max(0, anchor - _MAX_DURATION) <= timestamp <= item.uptime):
                    fields["head_timestamp"] = round(timestamp - anchor, 6)
                record = {
                    "schemaVersion": 1, "sessionId": ids[source_id],
                    "sequence": counters[source_id], "uptime": round(elapsed, 6),
                    "wallTime": (_START + timedelta(seconds=elapsed)).isoformat().replace("+00:00", "Z"),
                    "kind": item.kind if item.kind in _KINDS else "other",
                    "source": item.source if item.source in _SOURCES else "other", "fields": fields,
                }
                stream.write(json.dumps(record, sort_keys=True, allow_nan=False) + "\n")
                counters[source_id] += 1
        # Publish the complete staged inode, without overwriting a raced-in destination.
        os.link(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return len(events)
