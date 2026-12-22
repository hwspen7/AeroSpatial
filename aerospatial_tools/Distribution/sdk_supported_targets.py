"""Check the architecture support contract against actual packaged and loaded SDKs."""

import json
from pathlib import Path
import re
import runpy
import struct
import tempfile

# The packaging lanes are part of the external support contract, not inferred
# from what compiler or Python happens to be installed on the audit host.
TARGETS = {
    "ubuntu-22.04": ("Linux", "x86_64", "glibc 2.35 or later"),
    "windows-latest": ("Windows", "x86_64", "Windows"),
    "macos-latest": ("Darwin", "arm64", "macOS 27, minimum 27.0"),
}
REPORT_LIMIT = 128 * 1024
REVISION = re.compile(r"[0-9a-f]{40}\Z")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path, verifier, limit=REPORT_LIMIT):
    digest = verifier["file_sha"](path, limit)

    def unique_fields(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, f"duplicate release evidence field: {key}")
            result[key] = value
        return result

    data = json.loads(path.read_bytes(), object_pairs_hook=unique_fields)
    require(isinstance(data, dict), f"invalid release evidence document: {path.name}")
    return data, digest


def check_binary(library, system, arch, verifier):
    """Inspect actual machine fields, independent of the manifest and host text."""
    error = f"SDK binary does not match supported target {system}/{arch}"
    with library.open("rb") as binary:
        head = binary.read(64)
        require(len(head) >= (32 if system == "Darwin" else 64), error)
        if system == "Linux":
            require(head[:7] == b"\x7fELF\x02\x01\x01"
                    and struct.unpack_from("<HHI", head, 16) == (3, 62, 1)
                    and struct.unpack_from("<H", head, 52)[0] == 64, error)
        elif system == "Windows":
            offset = struct.unpack_from("<I", head, 60)[0]
            require(head[:2] == b"MZ" and 64 <= offset <= library.stat().st_size - 26, error)
            binary.seek(offset)
            pe = binary.read(26)
            require(len(pe) == 26 and pe[:6] == b"PE\0\0\x64\x86"
                    and struct.unpack_from("<H", pe, 22)[0] & 0x2000
                    and pe[24:] == b"\x0b\x02", error)
        else:
            magic, cpu, _, kind = struct.unpack_from("<4I", head)
            require((magic, cpu, kind) == (0xFEEDFACF, 0x0100000C, 6), error)
            binary.seek(0)
            verifier["macho_macos_minimum"](binary, arch)


def verify_archive(folder, run, revision, system, arch, verifier, abi, extract_to):
    stem = f"sdk-{system.lower()}-{arch}"
    manifest_path, archive = folder / f"{stem}.json", folder / f"{stem}.tar.gz"
    require(folder.is_dir() and not folder.is_symlink()
            and {path.name for path in folder.iterdir()} == {manifest_path.name, archive.name},
            f"SDK archive set differs from supported target {system}/{arch}")
    manifest, digest = read_json(manifest_path, verifier, verifier["MANIFEST_LIMIT"])
    archive_digest = verifier["file_sha"](archive, verifier["ARCHIVE_LIMIT"])
    require(manifest.get("archive_sha256") == archive_digest, f"SDK archive digest mismatch: {archive.name}")
    minor = manifest.get("abi_minor")
    require(manifest.get("schema") == verifier["SCHEMA"]
            and manifest.get("architecture") == arch and manifest.get("platform") == system
            and manifest.get("archive") == archive.name and manifest.get("revision") == revision
            and isinstance(manifest.get("release_tag"), str) and type(minor) is int and 0 <= minor <= 999,
            f"manifest does not match SDK target or revision: {manifest_path.name}")
    verifier["validate_tag"](manifest["release_tag"])
    verifier["extract"](archive, extract_to)
    library = abi.installed_artifact(extract_to, system=system)
    check_binary(library, system, arch, verifier)
    library_digest = verifier["file_sha"](library, verifier["ARCHIVE_LIMIT"])
    require(library_digest == manifest.get("library_sha256"), f"SDK library digest mismatch: {library.name}")
    require(isinstance(run, dict), "invalid native evidence")
    native = run.get("native")
    machine = native.get("machine") if isinstance(native, dict) else None
    if isinstance(machine, str):
        machine = {"amd64": "x86_64", "aarch64": "arm64"}.get(machine.lower(), machine.lower())
    require(isinstance(native, dict) and native.get("status") == "passed"
            and run.get("revision") == revision and run.get("tag") == manifest["release_tag"]
            and run.get("archive_sha256") == archive_digest and run.get("manifest_sha256") == digest
            and native.get("platform") == system and machine == arch
            and native.get("artifact") == library.name and native.get("abi") == f"1.{minor}"
            and native.get("sha256") == native.get("expected_sha256") == library_digest
            and isinstance(native.get("checks"), list) and bool(native["checks"])
            and native.get("legacy_runtime_client") == f"legacy-sdk-client: ABI 1.{minor} passed",
            f"native evidence does not match SDK archives for {system}/{arch}")
    return dict(archive_sha256=archive_digest, manifest_sha256=digest, library_sha256=library_digest,
                revision=revision, abi_minor=minor, tag=manifest["release_tag"])


def selected_targets(ci_active_targets=False):
    """CI retirement scope; full release verification is still the default."""
    if ci_active_targets:
        return {name: TARGETS[name] for name in ("ubuntu-22.04", "windows-latest")}
    return TARGETS


def verify_matrix(evidence, legacy_revision, current_revision, *, ci_active_targets=False):
    require(REVISION.fullmatch(legacy_revision) and REVISION.fullmatch(current_revision)
            and legacy_revision != current_revision, "two distinct pinned source revisions required")
    root = Path(evidence)
    expected = {f"sdk-release-evidence-{runner}-{current_revision}": target
                for runner, target in selected_targets(ci_active_targets).items()}
    require(root.is_dir() and not root.is_symlink()
            and set(p.name for p in root.iterdir()) == set(expected),
            "SDK target directories differ from the declared support contract")
    source = Path(__file__).resolve().parents[2]
    verifier = runpy.run_path(str(source / "Scripts/Validation/qualify-sdk-release.py"))
    abi = verifier["module"]("qualify-sdk-abi")
    rows = []
    with tempfile.TemporaryDirectory(prefix="sdk-supported-targets-") as tempdir:
        for lane_name, (system, arch, floor) in expected.items():
            lane = root / lane_name
            require(lane.is_dir() and not lane.is_symlink(), "invalid SDK target directory")
            report, report_digest = read_json(lane / "local-matrix.json", verifier)
            require(report.get("status") == "passed" and report.get("source") == "local-unpublished-assets"
                    and report.get("platform") == system and report.get("architecture") == arch,
                    f"failed or wrong-target runtime report for {system}/{arch}")
            results = report.get("results")
            require(isinstance(results, list) and len(results) == 2, "expected runtime logs for exactly two generations")
            row = dict(system=system, architecture=arch, runtime_scope=floor, native_report_sha256=report_digest)
            if system == "Darwin":
                mac, _ = read_json(lane / "macos-minimum-host.json", verifier)
                require(mac.get("passed") is True and mac.get("native") == report
                        and mac.get("architecture") == arch and isinstance(mac.get("os_release"), str)
                        and re.fullmatch(r"27\.0(?:\.[0-9]+)?", mac["os_release"])
                        and isinstance(mac.get("os_build"), str) and bool(mac["os_build"]),
                        "macOS floor runtime evidence does not match the native report")
                row["tested_macos_release"] = mac["os_release"]
                row["tested_macos_build"] = mac["os_build"]
            for index, (role, revision) in enumerate((("old", legacy_revision), ("new", current_revision))):
                row[role] = verify_archive(lane / role, results[index], revision, system, arch, verifier, abi,
                                           Path(tempdir) / f"{system}-{role}")
            require(row["old"]["abi_minor"] < row["new"]["abi_minor"] and row["old"]["tag"] != row["new"]["tag"],
                    "unsupported generation pairing")
            rows.append(row)
    return dict(status="passed", verified_targets=len(rows), verified_archives=2*len(rows), targets=rows,
                other_targets="not-verified-in-this-ci-run" if ci_active_targets else "unsupported",
                source="ci-active-targets-only" if ci_active_targets else "unpublished-ci-artifacts")
