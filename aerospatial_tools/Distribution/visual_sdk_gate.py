"""Score one executable acceptance of the exact Linux visual SDK archive."""
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


def installed(root):
    root = Path(root).resolve()
    tools = root / "Scripts" / "Distribution"
    report = {}
    failure = None
    try:
        revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True, cwd=root, timeout=10).strip()
        with ExitStack() as stack:
            supplied = os.environ.get("AEROSPATIAL_VISUAL_SDK_BUNDLE")
            if supplied:
                archive = Path(supplied).resolve(strict=True)
            else:
                scratch = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="aero-installed-visual-")))
                archive = scratch / "aerospatial-visual-sdk.tar.gz"
                subprocess.run([sys.executable, str(tools / "build-visual-sdk.py"), str(archive)],
                               cwd=root, stdout=sys.stderr, stderr=sys.stderr, timeout=300, check=True)
            program = [sys.executable, str(tools / "qualify-visual-sdk.py"), str(archive),
                       "--expected-revision", revision]
            if os.environ.get("AEROSPATIAL_VISUAL_SDK_SUDO_ISOLATION") == "1":
                program.append("--sudo-isolation")
            qualification = subprocess.run(program, cwd=root, capture_output=True,
                                           text=True, timeout=90, check=False)
            sys.stderr.write(qualification.stderr)
            if qualification.returncode != 0:
                raise ValueError(qualification.stderr.strip() or
                                 f"installed visual SDK rejected with exit {qualification.returncode}")
            report = json.loads(qualification.stdout)
            if (not isinstance(report, dict)
                    or report.get("passed") is not True or report.get("source") != revision
                    or report.get("no_system_python") is not True
                    or report.get("isolation") != "networkless-empty-chroot"):
                raise ValueError("visual SDK package could not establish the exact-source acceptance")
            if not re.fullmatch(r"[0-9a-f]{64}", str(report.get("archive_sha256", ""))):
                raise ValueError("visual SDK package receipt is missing its content digest")
            with archive.open("rb") as payload:
                digest = sha256()
                for block in iter(lambda: payload.read(1 << 20), b""):
                    digest.update(block)
                if digest.hexdigest() != report["archive_sha256"]:
                    raise ValueError("visual SDK archive changed after the isolated runtime check")
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        failure = str(error)
    if not isinstance(report, dict):
        report = {}
    print(json.dumps(dict(passed=failure is None, expected=1, discovered=1, run=1,
                          failures=int(failure is not None), errors=0, skipped=0, expected_failures=0,
                          package=report, failure=failure), sort_keys=True))
    return int(failure is not None)
