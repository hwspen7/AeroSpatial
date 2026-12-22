"""Verify that the distributed-language evidence covers the supported assets."""

from pathlib import Path, PurePosixPath, PureWindowsPath
import runpy

from .sdk_supported_targets import selected_targets, read_json, require, verify_matrix


def check_language_receipt(native, pin, system):
    languages = native.get("installed_language_contracts")
    require(isinstance(languages, dict), "missing installed language evidence")
    require(languages.get("sdk_sha256") == native.get("sha256") == pin["library_sha256"],
            "language evidence SHA-256 differs from the packaged library")
    path = PureWindowsPath if system == "Windows" else PurePosixPath
    require(isinstance(languages.get("library_path"), str) and path(languages["library_path"]).is_absolute(),
            "language evidence must record the installed absolute library load path")
    minor = pin["abi_minor"]
    require(native.get("status") == "passed"
            and native.get("legacy_runtime_client") == f"legacy-sdk-client: ABI 1.{minor} passed",
            "missing independent legacy C SDK invocation")
    require(languages["c"].get("status") == "passed"
            and languages["c"].get("verdict") == f"installed-c-sdk: ABI 1.{minor} passed",
            "missing current C SDK runtime evidence")
    require(languages["python"].get("status") == "passed"
            and languages["python"].get("verdict") == "Python ABI negotiation, graph, and calibrated IMU bracket",
            "missing Python SDK runtime evidence")
    swift = languages["swift"]
    require((system == "Windows" and swift.get("status") == "not-supported")
            or (system != "Windows" and swift.get("status") == "passed"
                and swift.get("verdict") == f"installed-swift-sdk: ABI 1.{minor} passed"),
            "missing or unsupported Swift SDK runtime evidence")
    return languages


def verify_language_matrix(evidence, legacy_revision, current_revision, public_support_receipt=None,
                           *, ci_active_targets=False):
    require(not (public_support_receipt and ci_active_targets), "publication requires the full target matrix")
    root = Path(evidence)
    verifier = runpy.run_path(str(Path(__file__).resolve().parents[2] / "Scripts/Validation/qualify-sdk-release.py"))
    if public_support_receipt is None:
        support = verify_matrix(root, legacy_revision, current_revision, ci_active_targets=ci_active_targets)
    else:
        support, _ = read_json(public_support_receipt, verifier)
        require(support.get("source") == "unpublished-ci-artifacts" and support.get("status") == "passed"
                and support.get("verified_archives") == 6 and support.get("verified_targets") == 3,
                "invalid independently pinned support receipt")
    rows = []
    source = "published-github-release" if public_support_receipt else "local-unpublished-assets"
    file = "published-matrix.json" if public_support_receipt else "local-matrix.json"
    lanes = {f"sdk-release-evidence-{runner}-{current_revision}": (system, arch)
             for runner, (system, arch, _) in selected_targets(ci_active_targets).items()}
    require(root.is_dir() and not root.is_symlink()
            and {path.name for path in root.iterdir()} == set(lanes), "language matrix target directories differ")
    for lane, (system, arch) in lanes.items():
        pins = [p for p in support["targets"] if p["system"] == system and p["architecture"] == arch]
        require(len(pins) == 1, "expected one support entry for each language target")
        report, report_sha = read_json(root / lane / file, verifier)
        require(report.get("status") == "passed" and report.get("source") == source
                and report.get("platform") == system and report.get("architecture") == arch
                and isinstance(report.get("results"), list) and len(report["results"]) == 2,
                "language evidence does not match the requested source and architecture")
        for index, (role, rev) in enumerate((("old", legacy_revision), ("new", current_revision))):
            row, pin = report["results"][index], pins[0][role]
            require(row.get("revision") == pin["revision"] == rev and row.get("tag") == pin["tag"]
                    and row.get("archive_sha256") == pin["archive_sha256"]
                    and row.get("manifest_sha256") == pin["manifest_sha256"]
                    and row["native"].get("sha256") == pin["library_sha256"]
                    and row["native"].get("legacy_runtime_client") ==
                              f"legacy-sdk-client: ABI 1.{pin['abi_minor']} passed",
                    "language result does not match the exact pinned release")
            if role == "new":
                languages = check_language_receipt(row["native"], pin, system)
        rows.append(dict(system=system, architecture=arch, report_sha256=report_sha, **languages))
    return dict(status="passed", source="ci-active-targets-only" if ci_active_targets else source,
                verified_targets=len(rows), targets=rows)
