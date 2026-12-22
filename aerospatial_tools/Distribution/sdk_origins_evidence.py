"""Join build-time SDK dependency inventories to the exact distributed archives."""

from pathlib import Path
import runpy
import tempfile

from .sdk_supported_targets import selected_targets, read_json, require, verify_matrix


def verify_origins(evidence, legacy_revision, current_revision, *, ci_active_targets=False):
    root = Path(__file__).resolve().parents[2]
    inventory_gate = runpy.run_path(str(root / "Scripts/Distribution/check-software-and-data-manifest.py"))
    inventory = inventory_gate["load_manifest"](root)
    inventory_gate["verify"](root, inventory)
    summary = dict(status="passed", platform_count=len(inventory["platforms"]), software_count=len(inventory["components"]),
                   external_asset_count=len(inventory["external_assets"]), binary_evidence=[])
    if evidence is None:
        require(legacy_revision is None and current_revision is None and not ci_active_targets,
                "provide both revisions with package evidence")
        summary["scope"] = "repository-inventory"
        return summary
    require(isinstance(legacy_revision, str) and isinstance(current_revision, str), "provide both exact source revisions")
    matrix = verify_matrix(evidence, legacy_revision, current_revision, ci_active_targets=ci_active_targets)
    verifier = runpy.run_path(str(root / "Scripts/Validation/qualify-sdk-release.py"))
    with tempfile.TemporaryDirectory(prefix="sdk-origins-") as work:
        for runner, (system, arch, _) in selected_targets(ci_active_targets).items():
            lane = Path(evidence) / f"sdk-release-evidence-{runner}-{current_revision}"
            target = f"{system.lower()}-{arch}"
            row = next(row for row in matrix["targets"] if row["system"] == system and row["architecture"] == arch)
            for role in ("old", "new"):
                report, digest = read_json(lane / f"software-origins-{role}.json", verifier, 256 * 1024)
                items = report.get("binary_evidence")
                require(isinstance(items, list) and len(items) == 1, "expected exactly one build dependency inventory")
                item = items[0]
                imports = item.get("imported_dependencies")
                require(item["target"] == target and item["sdk_sha256"] == row[role]["library_sha256"]
                        and isinstance(imports, dict) and imports
                        and inventory_gate["classify"](inventory, target, imports) == imports,
                        "build inventory does not describe the pinned SDK runtime")
                package = lane / role / f"sdk-{target}.tar.gz"
                unpacked = Path(work) / f"{target}-{role}"
                verifier["extract"](package, unpacked)
                payload = {path.relative_to(unpacked).as_posix(): inventory_gate["digest"](path)
                           for path in unpacked.rglob("*") if path.is_file()}
                require(payload == item["install_members"], "build inventory payload differs from the pinned SDK archive")
                summary["binary_evidence"].append(dict(role=role, target=target, inventory_sha256=digest,
                                                      archive_sha256=row[role]["archive_sha256"]))
    require(len(summary["binary_evidence"]) == matrix["verified_archives"], "incomplete SDK provenance evidence")
    summary["scope"] = "ci-active-targets-only" if ci_active_targets else "exact-package-and-runtime-evidence"
    return summary
