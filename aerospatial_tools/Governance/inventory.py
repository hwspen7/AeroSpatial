"""Compare reviewed capture/export boundaries with the source checkout."""
import json
from pathlib import Path
import re
import subprocess

_REGISTRY = Path("Docs/Safety/governance-inventory.json")
_DOC = Path("Docs/Safety/DATA_GOVERNANCE.md")
_TERMS = re.compile(r"capture|export|record|sanitize|redact|publish|share|upload|videoFeed|didUpdateVideoData|startUpdatingLocation|startDeviceMotionUpdates|ReceiveVideo", re.I)
_DECL = re.compile(r"\b(?:def|func|class|struct|enum)\s+([A-Za-z_]\w*)\s*(?:\(|:|\{|<)")
_BINDING = re.compile(r"\b(AVCaptureSession|AVCaptureDeviceInput|AVAudioRecorder|AVAudioEngine|didUpdateVideoData|startUpdatingLocation|startDeviceMotionUpdates|ShareLink|UIActivityViewController|URLSession|CLLocationManager|DJIVideoFeedListener)\b")


def discover(root, paths=None):
    if paths is None:
        tracked = subprocess.check_output(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], cwd=root)
        paths = tracked.decode("utf-8").split("\0")
    found = {}
    for name in sorted(set(paths)):
        path = root / name
        if not path.is_file() or path.suffix not in {".swift", ".py", ".cpp", ".h", ".js"}:
            continue
        if not name.startswith(("App/", "Core/", "Adapters/", "Observation/", "Demo/",
                                "Kernel/", "Studio/", "aerospatial_tools/", "Scripts/", "Examples/")):
            if "/" in name or paths is None:
                continue
        if "Governance/" in name or name.endswith("/audit_gate.py"):
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.lstrip().startswith(("#", "//", "/*", "*")):
                continue
            for match in _DECL.finditer(line):
                symbol = match[1]
                if _TERMS.search(symbol):
                    found[name+"::"+symbol] = "entrypoint"
            for api in _BINDING.findall(line):
                found[name+"::"+api] = "platform-binding"
    return found


def verify(root):
    root = Path(root)
    manifest = json.loads((root / _REGISTRY).read_text(encoding="utf-8"))
    source = discover(root)
    rows = manifest["entrypoints"]
    registered = {row["source"]: row["type"] for row in rows}
    missing = sorted(source.keys() - registered.keys())
    stale = sorted(registered.keys() - source.keys())
    drift = sorted(key for key in source.keys() & registered.keys() if source[key]!=registered[key])
    doc = (root / _DOC).read_text(encoding="utf-8")
    callback = (root/"App/Devices/DJIEncodedVideoReceiver.swift").read_text(encoding="utf-8")
    required = (
        "optional passive DJI encoded-video callback", "receipt time, not exposure proof",
        "no automatic remote upload", "operator opt-in", "host authorization",
        "[source inventory](governance-inventory.json)",
    )
    false_claim = re.search(r"(?i)\b(?:never|does not|neither)\b[^.\n]{0,75}\bingest(?:s)?\b[^.\n]{0,35}\b(?:live|camera|video)\b",doc)
    verified = (all(x in doc for x in required) and not false_claim
                and "#if canImport(DJISDK)" in callback
                and "didUpdateVideoData" in callback and "receivedAtNanoseconds:" in callback)
    described = all(row.get("flow") in {"capture-or-receive", "local-store", "local-export",
                                         "transport-boundary"} and row.get("responsibility")
                    for row in rows)
    return dict(passed=bool(not(missing or stale or drift) and verified and described
                            and len(registered)==len(rows)),
                discovered=len(source), registered=len(registered), missing=missing,
                stale=stale, drift=drift, platform_contract=bool(verified), documented=described)
