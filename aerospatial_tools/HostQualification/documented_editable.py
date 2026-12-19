"""Reproduce the two platform-neutral editable CLI checks from a fresh venv."""
from __future__ import annotations

import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
from urllib.request import url2pathname

COMMANDS = ("aerospatial", "aerospatial-device-kit")
INSTALL = "python -m pip install -e ."


def exact_block(text, language, lines):
    expected = "\n".join(lines)
    if expected not in re.findall(r"^```"+language+r"\n(.*?)\n```$", text, re.M | re.S):
        raise ValueError(f"missing or stale {language} command recipe")
    return expected


def shell_recipe(root, *, windows, document=None):
    p = document or Path(root)/"Docs/Development/DEVELOPMENT.md"
    text = p.read_text(encoding="utf-8")
    language, setup = (
        ("powershell", ("py -3 -m venv .venv", r".\.venv\Scripts\Activate.ps1")) if windows else
        ("sh", ("python3 -m venv .venv", ". .venv/bin/activate")))
    return exact_block(text, language, [*setup, INSTALL, *(c+" --help" for c in COMMANDS)])


def verify_document(root, *, document=None):
    for windows in (False, True):
        shell_recipe(root, windows=windows, document=document)
    return True


def run_shell(recipe, root, env):
    if os.name == "nt":
        command = ["pwsh", "-NoProfile", "-NonInteractive", "-Command",
                   "$ErrorActionPreference = 'Stop'; $PSNativeCommandUseErrorActionPreference = $true;\n"+recipe]
    else:
        command = ["sh", "-eu", "-c", recipe]
    return run(command, root, env)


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


def require_editable_uri(location, expected):
    """Require metadata to designate the same local checkout directory."""
    parsed = urlsplit(location)
    if parsed.scheme != "file" or parsed.netloc or parsed.query or parsed.fragment:
        raise ValueError("editable metadata must be a local unqualified file URI")
    path = Path(url2pathname(parsed.path))
    if not path.is_absolute():
        raise ValueError("editable metadata must designate an absolute directory")
    try:
        same_checkout = path.is_dir() and path.samefile(expected)
    except (OSError, ValueError):
        same_checkout = False
    if not same_checkout:
        raise ValueError(f"editable install is not rooted in the documented checkout: {location}")


def verify(root):
    root = Path(root).resolve()
    verify_document(root)
    env = clean_environment()
    with tempfile.TemporaryDirectory(prefix="editable-cli-") as work:
        staged = Path(work)/"source"
        staged.mkdir()
        for name in ("pyproject.toml", "LICENSE"):
            shutil.copy2(root/name, staged/name)
        shutil.copytree(root/"aerospatial_tools", staged/"aerospatial_tools",
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        exact_help = run_shell(shell_recipe(root, windows=os.name == "nt"), staged, env)
        if not all(f"usage: {command} " in exact_help for command in COMMANDS):
            raise ValueError("documented shell recipe did not emit both console help results")
        bin_dir = staged/".venv"/("Scripts" if os.name == "nt" else "bin")
        python = bin_dir/("python.exe" if os.name == "nt" else "python")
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
        require_editable_uri(location, staged)
    return dict(passed=True, platform=platform.system(), python=platform.python_version(), cli_help=helps,
                editable_root=True, invoked_off_checkout=True,
                documented_shell="powershell" if os.name=="nt" else "sh")
