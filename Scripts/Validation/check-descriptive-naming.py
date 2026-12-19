#!/usr/bin/env python3
"""Audit tracked paths and text for release-stage identifiers."""

from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[2]
MILESTONE = re.compile(
    r"(?<![A-Za-z0-9])(?:[P][0-9]{1,2}|[p][0-4]|[Hh]-?0[1-6])"
    r"(?![A-Za-z0-9])"
)
VERSION_PATH = re.compile(r"(?<![A-Za-z0-9])[Vv][0-9]+(?![A-Za-z0-9])")
NUMBERED_VERSION_LABEL = re.compile(
    r"(?i)(?<![A-Za-z0-9])(?:stage|phase|milestone)\s*[-: ]\s*[v]?[0-9]+\b"
)
CAMEL_MILESTONE = re.compile(r"[P][0-4](?=[A-Z_])")
VERSION_HEADING = re.compile(r"(?i)^#{1,6}\s+[v][0-9]+(?:[ :–—-]|$)")
OBSOLETE_REVIEW_ROW = re.compile(r"^\| [EA][0-9]{2} \|")
LENS_COMPATIBILITY = {
    "Core/Geometry/CameraLens.swift",
    "Docs/Architecture/MATHEMATICAL_FOUNDATION.md",
    "Kernel/Estimation/calibration.cpp",
    "Kernel/include/aerospatial_calibration.h",
    "Tests/Geometry/CameraLensTests.swift",
}


def issues(root):
    paths = subprocess.check_output(
        ["git", "ls-files", "-z"], cwd=root
    ).decode("utf-8").split("\0")
    for name in filter(None, paths):
        if MILESTONE.search(name) or CAMEL_MILESTONE.search(name) or VERSION_PATH.search(name):
            yield f"{name}: obsolete staged path"
        try:
            raw = (root / name).read_bytes()
            if b"\0" in raw:
                continue
            lines = raw.decode("utf-8").splitlines()
        except UnicodeDecodeError:
            continue
        for index, line in enumerate(lines, 1):
            candidates = [match.group() for match in MILESTONE.finditer(line)]
            if name in LENS_COMPATIBILITY:
                candidates = [token for token in candidates if token not in {f"{chr(112)}{component}" for component in (1, 2)}]
            if name == "aerospatial_tools/Reconstruction/stereo_depth.py":
                # OpenCV's published smoothness penalty keyword arguments.
                line = re.sub(r"\b[P][12](?==)", "penalty", line)
                candidates = [match.group() for match in MILESTONE.finditer(line)]
            if (candidates or NUMBERED_VERSION_LABEL.search(line) or
                    VERSION_HEADING.search(line) or CAMEL_MILESTONE.search(line) or
                    OBSOLETE_REVIEW_ROW.search(line)):
                yield f"{name}:{index}: {line}"


def main():
    found = list(issues(ROOT))
    for issue in found:
        print(issue)
    print(f"Stage naming matches: {len(found)}")
    return int(bool(found))


if __name__ == "__main__":
    raise SystemExit(main())
