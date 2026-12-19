"""Policy adapter for GitHub's Sigstore artifact attestation verifier."""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

REPOSITORY = "hwspen7/AeroSpatial"
CANONICAL_REF = "refs/heads/refactor/organized-source-layout"
SIGNER = REPOSITORY + "/.github/workflows/sdk-release-assets.yml"
SIGNATURE_LIMIT = 4 * 1024 * 1024


def checked_file(path, limit, purpose):
    file = Path(path)
    if not file.is_file() or file.is_symlink() or not 0 < file.stat().st_size <= limit:
        raise ValueError(f"missing or invalid SDK {purpose}: {file.name}")
    return file.resolve(strict=True)


def _fingerprint(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for data in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(data)
    return digest.hexdigest()


def _verify_pair(archive, manifest, bundle, build_revision, *, trusted_root, signer):
    """Check both subjects before any native loading; do not trust embedded roots."""
    if re.fullmatch(r"[0-9a-f]{40}", build_revision) is None:
        raise ValueError("exact trusted packaging revision required")
    bundle = checked_file(bundle, SIGNATURE_LIMIT, "attestation bundle")
    args = ["--repo", REPOSITORY, "--signer-workflow", signer,
            "--source-ref", CANONICAL_REF, "--source-digest", build_revision,
            "--signer-digest", build_revision, "--deny-self-hosted-runners",
            "--cert-oidc-issuer", "https://token.actions.githubusercontent.com",
            "--predicate-type", "https://slsa.dev/provenance/v1",
            "--bundle", str(bundle), "--format", "json"]
    if trusted_root is not None:
        root = checked_file(trusted_root, SIGNATURE_LIMIT, "independent trust root")
        if root == bundle or root.parent == bundle.parent:
            raise ValueError("obtain the SDK trust root independently of release assets")
        args.extend(("--custom-trusted-root", str(root)))
    subjects = []
    for file, limit, purpose in ((manifest, 16 * 1024, "manifest"),
                                 (archive, 256 * 1024 * 1024, "archive")):
        path = checked_file(file, limit, purpose)
        before = _fingerprint(path)
        result = subprocess.run(["gh", "attestation", "verify", str(path), *args],
                                timeout=90, check=False, capture_output=True, text=True)
        if result.returncode != 0:
            raise ValueError(f"signed SDK {purpose} rejected: {result.stderr.strip()[:1200]}")
        receipts = json.loads(result.stdout)
        if not isinstance(receipts, list) or not receipts or not all(
                isinstance(receipt, dict) and isinstance(receipt.get("verificationResult"), dict)
                for receipt in receipts):
            raise ValueError(f"signed SDK {purpose} has no independently verified receipt")
        if _fingerprint(path) != before:
            raise ValueError(f"signed SDK {purpose} changed during attestation verification")
        subjects.append(dict(name=path.name, sha256=before))
    return subjects


def verify_pair(archive, manifest, bundle, build_revision, *, trusted_root=None):
    return _verify_pair(archive, manifest, bundle, build_revision, trusted_root=trusted_root, signer=SIGNER)


def verify_negative_controls(archive, manifest, bundle, build_revision, trusted_root):
    """Run the real verifier against corrupted bytes and an unapproved signer."""
    def require_rejection(operation, message):
        try:
            operation()
        except ValueError as error:
            if not str(error).startswith(message):
                raise
        else:
            raise ValueError("signed SDK negative control unexpectedly succeeded")

    with tempfile.TemporaryDirectory(prefix="sdk-signature-rejection-") as work:
        changed = Path(work) / archive.name
        with archive.open("rb") as source, changed.open("xb") as target:
            first = source.read(1)
            if not first:
                raise ValueError("empty source archive in signature-negative test")
            target.write(bytes([first[0] ^ 1]))
            for block in iter(lambda: source.read(1024 * 1024), b""):
                target.write(block)
        require_rejection(lambda: verify_pair(changed, manifest, bundle, build_revision, trusted_root=trusted_root),
                          "signed SDK archive rejected:")
        require_rejection(lambda: _verify_pair(archive, manifest, bundle, build_revision, trusted_root=trusted_root,
                                               signer=REPOSITORY + "/.github/workflows/unapproved-signer.yml"),
                          "signed SDK manifest rejected:")
        require_rejection(lambda: verify_pair(archive, manifest, Path(work) / "absent.sigstore.json",
                                              build_revision, trusted_root=trusted_root),
                          "missing or invalid SDK attestation bundle:")
    return ["tampered-archive-rejected", "unknown-signer-rejected", "missing-signature-rejected"]


def verify_release_signatures(evidence, signed, legacy_revision, build_revision, *, trusted_root):
    from .sdk_supported_targets import TARGETS, verify_matrix

    receipt = verify_matrix(evidence, legacy_revision, build_revision)
    expected = {role: set() for role in ("old", "new")}
    matrix = []
    controls = None
    for runner, (system, arch, _) in TARGETS.items():
        stem = f"sdk-{system.lower()}-{arch}"
        for role in expected:
            bundle = f"{stem}.sigstore.json"
            expected[role].add(bundle)
            source = Path(evidence) / f"sdk-release-evidence-{runner}-{build_revision}" / role
            subjects = verify_pair(source / f"{stem}.tar.gz", source / f"{stem}.json",
                                   Path(signed) / role / bundle, build_revision, trusted_root=trusted_root)
            if controls is None:
                controls = verify_negative_controls(source / f"{stem}.tar.gz", source / f"{stem}.json",
                                                    Path(signed) / role / bundle, build_revision, trusted_root)
            matrix.append(dict(role=role, target=stem, subjects=subjects))
    for role, names in expected.items():
        directory = Path(signed) / role
        if directory.is_symlink() or {path.name for path in directory.iterdir()} != names:
            raise ValueError("signed SDK bundle set differs from supported target matrix")
    if len(matrix) != receipt["verified_archives"]:
        raise ValueError("signed SDK evidence coverage differs from supported target matrix")
    return dict(status="passed", signer=SIGNER, packaging_revision=build_revision,
                verified_archives=len(matrix), verification=matrix, negative_controls=controls)
