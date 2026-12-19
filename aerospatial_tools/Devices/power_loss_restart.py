"""Read-only intake for witnessed controlled power-loss recovery evidence."""
from hashlib import sha256
from pathlib import Path
import re

from .capture_intake import _hash, _observed, _relative
from .physical_attestation import _hex, _load, verify_review

_SCHEMA = "aerospatial.power-loss-restart"
_BOUNDARIES = {"before-commit", "after-commit-before-ack", "after-ack"}


def _fields(obj, names):
    return isinstance(obj, dict) and set(obj) == set(names.split())


def _label(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:+ -]{0,127}", value))


def _read_digest(path):
    return _hash(path, _observed(path, 64 << 20), 64 << 20)


def inspect_capture(report, instrument, *, commit, review=None, trust=None, rehearsal=False):
    report, instrument = Path(report), Path(instrument)
    report_hash, instrument_hash = _read_digest(report), _read_digest(instrument)
    data, trace = _load(report), _load(instrument)
    if (not _fields(data, "schema source commit capture_id device trials")
            or data["schema"] != _SCHEMA or not _hex(commit, 40) or data["commit"] != commit
            or not _hex(data["capture_id"], 32)):
        raise ValueError("invalid power-loss receipt or mismatched candidate")
    source = "software-rehearsal" if rehearsal else "instrument-export"
    if data["source"] != source:
        raise ValueError("invalid source for selected evidence mode")
    device = data["device"]
    if not _fields(device, "platform firmware storage filesystem instrument") or not all(
            _label(value) for value in device.values()):
        raise ValueError("missing device, firmware, filesystem, or independent instrument identity")
    rows = data["trials"]
    if not isinstance(rows, list) or not 3 <= len(rows) <= 14 or not isinstance(trace, list) or len(trace) != len(rows):
        raise ValueError("requires repeated instrument-bound cuts")
    hashes = {"report": report_hash, "instrument": instrument_hash}
    seen, boundaries, paths = set(), set(), set()
    previous_mount = 0
    base = report.resolve(strict=True).parent
    for row, pulse in zip(rows, trace):
        if not _fields(row, "trial boundary baseline acknowledged recovered damaged_before damaged_after"):
            raise ValueError("invalid trial receipt")
        trial, boundary = row["trial"], row["boundary"]
        if (not isinstance(trial, str) or not re.fullmatch(r"cut-[a-z0-9-]{1,32}", trial)
                or trial in seen or not isinstance(boundary, str) or boundary not in _BOUNDARIES):
            raise ValueError("duplicate or malformed controlled cut")
        seen.add(trial)
        boundaries.add(boundary)
        if (not _fields(pulse, "trial boundary acknowledged boot_before boot_after armed unpowered restored mounted")
                or pulse["trial"] != trial or pulse["boundary"] != boundary
                or type(pulse["acknowledged"]) is not int or not _label(pulse["boot_before"]) or not _label(pulse["boot_after"])
                or pulse["boot_before"] == pulse["boot_after"]):
            raise ValueError("invalid instrument identity or no observed reboot")
        times = [pulse[k] for k in ("armed", "unpowered", "restored", "mounted")]
        if not all(type(t) is int and 0 < t < 1 << 63 for t in times) or not previous_mount < times[0] < times[1] < times[2] < times[3]:
            raise ValueError("invalid instrument off/on/remount ordering")
        previous_mount = times[-1]
        baseline, recovered, acknowledged = row["baseline"], row["recovered"], row["acknowledged"]
        if (not isinstance(baseline, list) or not 2 <= len(baseline) <= 128 or not isinstance(recovered, list)
                or any(not _fields(t, "generation digest") or type(t["generation"]) is not int
                       or t["generation"] != i or not _hex(t["digest"], 64) for i, t in enumerate(baseline, 1))
                or type(acknowledged) is not int or pulse["acknowledged"] != acknowledged
                or acknowledged != len(baseline) - int(boundary != "after-ack")):
            raise ValueError("invalid independent baseline or acknowledged frontier")
        if recovered != baseline[:len(recovered)] or any(
                type(t.get("generation")) is not int for t in recovered if isinstance(t, dict)):
            raise ValueError("recovered output is not a complete baseline prefix")
        if len(recovered) < acknowledged:
            raise ValueError("lost acknowledged transaction")
        if boundary == "before-commit" and len(recovered) != acknowledged:
            raise ValueError("uncommitted transaction exposed")
        pair = []
        for field in ("damaged_before", "damaged_after"):
            value = row[field]
            if not isinstance(value, str):
                raise ValueError("missing damage evidence")
            path = _relative(base, value)
            identity = _observed(path, 64 << 20)[:2]
            if path in paths or identity in paths:
                raise ValueError("damage snapshots must be distinct evidence files")
            paths.update((path, identity))
            pair.append(_read_digest(path))
        if pair[0] != pair[1]:
            raise ValueError("raw damage evidence was overwritten")
        hashes["raw-" + trial] = pair[0]
    if boundaries != _BOUNDARIES:
        raise ValueError("before-commit, after-commit-before-ack and after-ack cuts are required")
    if _read_digest(report) != report_hash or _read_digest(instrument) != instrument_hash:
        raise ValueError("receipt changed during inspection")
    if rehearsal:
        if review is not None or trust is not None:
            raise ValueError("a software rehearsal cannot use a physical review")
        return dict(passed=False, hardware_attested=False, source=source, contract_valid=True, trials=len(rows))
    if review is None or trust is None:
        raise ValueError("independent witness review and owner trust store are required")
    witness = verify_review(review, trust, profile="power-loss-restart", commit=commit,
                            capture_id=data["capture_id"], source=source, digests=hashes)
    return dict(passed=True, hardware_attested=True, source=source, witness=witness, trials=len(rows),
                commit=commit, capture_id=data["capture_id"], device=device)
