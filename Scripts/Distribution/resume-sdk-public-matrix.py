#!/usr/bin/env python3
"""Dispatch only public-download verification, after anonymous release preflight."""

import argparse
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[2]
REPO = "hwspen7/AeroSpatial"
LEGACY_REVISION = "a0929f934da5e2a516437254f87556d68eeb62e2"
TARGETS = {("Linux", "x86_64"): "linux", ("Windows", "x86_64"): "windows", ("Darwin", "arm64"): "macos"}
PINS = ("old", "new")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def resume(receipt, *, lookup, dispatch, check_only=False):
    require(isinstance(receipt, dict) and receipt.get("status") == "passed"
            and receipt.get("source") == "unpublished-ci-artifacts" and receipt.get("verified_targets") == 3
            and receipt.get("verified_archives") == 6, "expected an exact supported-target package receipt")
    roles, inputs, observed = {}, {}, set()
    rows = receipt.get("targets")
    require(isinstance(rows, list) and len(rows) == 3, "invalid targets in package receipt")
    for row in rows:
        key = (row["system"], row["architecture"])
        require(key in TARGETS and key not in observed, "unsupported or duplicate SDK target in package receipt")
        observed.add(key)
        for role in PINS:
            pin = row[role]
            tag, revision, digest = pin["tag"], pin["revision"], pin["manifest_sha256"]
            require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", tag) and ".." not in tag
                    and not tag.endswith((".", ".lock")) and re.fullmatch(r"[0-9a-f]{40}", revision)
                    and re.fullmatch(r"[0-9a-f]{64}", digest), "invalid SDK package pin")
            identity = (tag, revision)
            require(roles.setdefault(role, identity) == identity, "SDK package target pins disagree")
            inputs[f"{role}_manifest_sha_{TARGETS[key]}"] = digest
    require(roles["old"][0] != roles["new"][0] and roles["old"][1] != roles["new"][1]
            and roles["old"][1] == LEGACY_REVISION,
            "invalid released generation pairing")
    for role in PINS:
        tag, _ = roles[role]
        try:
            release = lookup(f"https://api.github.com/repos/{REPO}/releases/tags/{tag}")
        except HTTPError as error:
            if error.code == 404:
                print(f"public release is absent: {REPO}/{tag} (HTTP 404); no matrix dispatched", file=sys.stderr)
                return 22
            raise
        require(isinstance(release, dict) and release.get("draft") is False
                and release.get("prerelease") is True and release.get("tag_name") == tag
                and release.get("published_at"), "expected an anonymous, publicly visible prerelease")
        inputs[f"{role}_tag"] = tag
    if check_only:
        print("both SDK prereleases are publicly visible; no matrix dispatched")
        return 0
    inputs["candidate_revision"] = roles["new"][1]
    command = ["gh", "workflow", "run", "sdk-release-assets.yml", "--repo", REPO, "--ref", roles["new"][0]]
    for key, value in sorted(inputs.items()):
        command.extend(("-f", f"{key}={value}"))
    # The hosted job refuses any tag target whose SHA differs from the pinned
    # candidate and performs its own anonymous tag, digest, and signature checks.
    return dispatch(command, timeout=60, check=False).returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path, help="target-support-receipt.json from the exact signed build")
    parser.add_argument("--check-only", action="store_true", help="check anonymous visibility without dispatch")
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT))
    helper = runpy.run_path(str(ROOT / "Scripts/Validation/qualify-sdk-release.py"))
    try:
        helper["file_sha"](args.receipt, 128 * 1024)
        return resume(json.loads(args.receipt.read_bytes()),
                      lookup=lambda url: helper["download"](url, None, helper["API_LIMIT"]),
                      dispatch=subprocess.run, check_only=args.check_only)
    except (ValueError, TypeError, KeyError, OSError, subprocess.SubprocessError) as error:
        parser.exit(1, f"SDK public matrix refused: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
