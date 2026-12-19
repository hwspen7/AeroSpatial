"""Reproduce the two platform-neutral editable CLI checks from a fresh venv."""
from __future__ import annotations

import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile

COMMANDS = ("aerospatial", "aerospatial-device-kit")
INSTALL = "python -m pip install -e ."


def verify_document(root, *, document=None):
    p = document or Path(root)/"Docs/Development/DEVELOPMENT.md"
    text = p.read_text(encoding="utf-8")
    for language, setup in (("sh", ("python3 -m venv .venv", ". .venv/bin/activate")),
                            ("powershell", ("py -3 -m venv .venv", r".\.venv\Scripts\Activate.ps1"))):
        lines = [*setup, INSTALL, *(command+" --help" for command in COMMANDS)]
        if "\n".join(lines) not in re.findall(r"^```"+language+r"\n(.*?)\n```$", text, re.M | re.S):
            raise ValueError(f"missing or stale {language} editable install recipe")
    return True


def clean_environment():
    without = {"PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "__PYVENV_LAUNCHER__"}
    return {key: value for key, value in os.environ.items() if key.upper() not in without}


def run(command, cwd, env, *, timeout=240):
    completed = subprocess.run([str(arg) for arg in command], cwd=cwd, env=env,
                               capture_output=True, text=True, timeout=timeout)
    if completed.returncode:
        raise RuntimeError(f"{command[-1]}: exit {completed.returncode}: "
                           f"{(completed.stdout+completed.stderr)[-3500:]}")
    return completed.stdout + completed.stderr


def environment(root, root_work, env):
    folder = Path(root_work)/"isolated"
    run([sys.executable, "-m", "venv", folder], root, env)
    bin_dir = folder/("Scripts" if os.name=="nt" else "bin")
    return bin_dir, bin_dir/("python.exe" if os.name=="nt" else "python")


def verify(root):
    root = Path(root).resolve()
    verify_document(root)
    env = clean_environment()
    with tempfile.TemporaryDirectory(prefix="editable-cli-") as work:
        bin_dir, python = environment(root, work, env)
        run([python, "-m", "pip", "install", "-e", "."], root, env)
        helps = {}
        for name in COMMANDS:
            executable = bin_dir/(name+(".exe" if os.name=="nt" else ""))
            first = next((line for line in run([executable, "--help"], Path(work), env).splitlines() if line.startswith("usage:")), "")
            if not first.startswith("usage:"):
                raise ValueError(f"installed {name} help did not show usage")
            helps[name] = first
        check = ("from importlib.metadata import distribution;"
                 "import json; d=json.loads(distribution('aerospatial-tools').read_text('direct_url.json'));"
                 "assert d['dir_info']['editable'] is True; print(d['url'])")
        location = run([python, "-I", "-c", check], Path(work), env).strip()
        expected = root.as_uri()
        if location != expected:
            raise ValueError(f"editable install is not rooted in the documented checkout: {location}")
    return dict(passed=True, platform=platform.system(), python=platform.python_version(), cli_help=helps,
                editable_root=True, invoked_off_checkout=True)
