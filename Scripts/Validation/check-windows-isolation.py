"""Exercise the public PowerShell validation path concurrently without rebuilding."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


def run():
    checkout = Path(__file__).resolve().parents[2]
    pwsh = shutil.which("pwsh")
    if not pwsh:
        raise RuntimeError("PowerShell 7 is required")
    with TemporaryDirectory(prefix="windows-check-isolation-") as tmp:
        root = Path(tmp)
        parent = root / "workspace with spaces"
        parent.mkdir()
        legacy = parent / "aerospatial-native-quality.jsonl"
        sentinel = b"existing file must never be consumed or removed\n"
        legacy.write_bytes(sentinel)
        env = dict(os.environ, TEMP=str(parent), TMP=str(parent), TMPDIR=str(parent))
        argv = [pwsh, "-NoProfile", "-NonInteractive", "-File",
                str(checkout / "Scripts/Run-Checks.ps1"), "-ValidationOnly",
                "-Python", sys.executable]
        children = [subprocess.Popen(argv, cwd=root, env=env, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True) for _ in range(2)]
        workspaces = []
        try:
            for child in children:
                output, _ = child.communicate(timeout=90)
                if child.returncode or "quality validation passed" not in output:
                    raise RuntimeError(f"parallel PowerShell validation failed: {output[-3500:]}")
                lines = [line.removeprefix("Check workspace: ")
                         for line in output.splitlines() if line.startswith("Check workspace: ")]
                if len(lines) != 1:
                    raise RuntimeError("missing or duplicate workspace receipt")
                workspaces.append(Path(lines[0]).resolve())
        finally:
            for child in children:
                if child.poll() is None:
                    child.kill()
                    child.communicate()
        if (len(set(workspaces)) != 2 or any(p.parent != parent.resolve() or p.exists() for p in workspaces)
                or set(parent.iterdir()) != {legacy} or legacy.read_bytes() != sentinel):
            raise RuntimeError("workspace ownership, cleanup, or preservation failed")
        print(json.dumps(dict(passed=True, platform=sys.platform, concurrent_invocations=2,
                              isolated_workspaces=2, retained_sha256=hashlib.sha256(sentinel).hexdigest()),
                         sort_keys=True))


if __name__ == "__main__":
    try:
        run()
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        raise SystemExit(str(error))
