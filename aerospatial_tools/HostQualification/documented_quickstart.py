"""Run the documented offline demo and the locked Python suite independently."""
from __future__ import annotations

import json
import os
from pathlib import Path
import platform
import re
import shutil
import tempfile

from .documented_editable import clean_environment, environment, exact_block, run, run_shell

LOCK = "Scripts/Dependencies/runtime.lock"
DEMO = (("validate", "Fixtures/session.jsonl"), ("report", "Fixtures/session.jsonl"))
SNIPPET = "python -m pip install --require-hashes --only-binary=:all: -r " + LOCK
NATIVE = {
    "AEROSPATIAL_NATIVE_PROBE": "aerospatial-native-probe",
    "AEROSPATIAL_WIRE_PROBE": "aerospatial-wire-probe",
    "AEROSPATIAL_QOS_PROBE": "aerospatial-qos-probe",
}


def shell_recipe(root, *, windows):
    text = (Path(root)/"README.md").read_text(encoding="utf-8")
    if "### No-extras offline demo" not in text or "### Full strict regression" not in text:
        raise ValueError("missing README quickstart sections")
    section = text.split("### No-extras offline demo", 1)[1].split("### Full strict regression", 1)[0]
    language = "powershell" if windows else "sh"
    return exact_block(section, language, ["python -m aerospatial_tools "+" ".join(args) for args in DEMO])


def verify_document(root):
    text = (Path(root)/"README.md").read_text(encoding="utf-8")
    shell_recipe(root, windows=False)
    shell_recipe(root, windows=True)
    boundary = text.index("### Full strict regression")
    demo = text[text.index("### No-extras offline demo"):boundary]
    strict = text[boundary:]
    if "unittest discover" in demo or not all(
        "python -m aerospatial_tools " + " ".join(args) in demo for args in DEMO
    ) or SNIPPET not in strict or "python -m pip install --no-deps --no-build-isolation -e ." not in strict:
        raise ValueError("documented demo and locked regression commands diverge")
    return True


def suite_count(output):
    result = re.search(r"(?m)^Ran ([1-9]\d*) tests? in [\d.]+s\s*\n\s*OK\s*$", output)
    if result is None:
        raise ValueError("strict Python output lacks a nonempty zero-failure zero-skip result")
    return int(result[1])


def demo_gate(root, scratch, env):
    scratch.mkdir()
    bin_dir, python = environment(root, scratch, env)
    absent = ("from importlib.util import find_spec;"
              "assert all(find_spec(m) is None for m in "
              "('numpy','scipy','cv2','cryptography','onnx','onnxruntime'))")
    run([python, "-I", "-c", absent], scratch, env)
    demo_env = dict(env, PATH=str(bin_dir)+os.pathsep+env.get("PATH", ""))
    output = run_shell(shell_recipe(root, windows=os.name=="nt"), root, demo_env)
    decoder = json.JSONDecoder()
    validate, end = decoder.raw_decode(output.lstrip())
    report = json.loads(output.lstrip()[end:].strip())
    if validate["issue_count"] != 0 or validate["total_records"] <= 0 or report["integrity"] != validate:
        raise ValueError("offline demo did not validate and report the same checked-in fixture")
    return validate["total_records"]


def verify_demo(root):
    root = Path(root).resolve()
    verify_document(root)
    with tempfile.TemporaryDirectory(prefix="offline-quickstart-") as scratch:
        count = demo_gate(root, Path(scratch)/"demo", clean_environment())
    return dict(passed=True, platform=platform.system(), demo_records=count,
                extras_installed_in_demo=False, documented_shell="powershell" if os.name=="nt" else "sh")


def native_environment(root, scratch, env):
    system = platform.system()
    exe = ".exe" if system=="Windows" else ""
    sdk = {"Windows": "aerospatial_sdk.dll", "Darwin": "libaerospatial_sdk.dylib",
           "Linux": "libaerospatial_sdk.so"}.get(system)
    if sdk is None:
        raise ValueError("unqualified native build platform")
    binaries = dict(NATIVE)
    binaries = {key:name+exe for key,name in binaries.items()}
    binaries["AEROSPATIAL_SDK"] = sdk
    if all(key in env and Path(env[key]).is_file() for key in binaries):
        return dict(env)
    build = scratch/"native"
    if not shutil.which("cmake", path=env.get("PATH")):
        raise ValueError("CMake and a native compiler are required for the strict Python suite")
    run(["cmake", "-S", root/"Kernel", "-B", build, "-DCMAKE_BUILD_TYPE=Release",
         "-DAEROSPATIAL_SHARED_SDK=ON"], root, env)
    run(["cmake", "--build", build, "--config", "Release", "--parallel", "4"],
        root, env, timeout=600)
    native = {}
    for key, name in binaries.items():
        candidates = [path for path in build.rglob(name) if path.is_file() and
                      path.parent in {build, build/"Release"}]
        if len(candidates)!=1:
            raise ValueError(f"native build did not produce exactly one {name}")
        native[key] = str(candidates[0])
    return dict(env, **native)


def verify(root):
    root = Path(root).resolve()
    verify_document(root)
    env = clean_environment()
    with tempfile.TemporaryDirectory(prefix="documented-quickstart-") as work:
        scratch = Path(work)
        count = demo_gate(root, scratch/"demo", env)
        bin_dir, python = environment(root, scratch, env)
        strict = native_environment(root, scratch, env)
        strict["PATH"] = str(bin_dir)+os.pathsep+strict.get("PATH", "")
        strict["NUMBA_ENABLE_CUDASIM"] = "1"
        run([python, "-m", "pip", "install", "--require-hashes", "--only-binary=:all:",
             "-r", LOCK], root, strict, timeout=900)
        run([python, "-m", "pip", "install", "--no-deps", "--no-build-isolation", "-e", "."],
            root, strict)
        cli = bin_dir/("aerospatial.exe" if os.name=="nt" else "aerospatial")
        if "usage:" not in run([cli, "spatial-demo", "--help"], scratch, strict):
            raise ValueError("mapping demo help unavailable from the locked installation")
        mapping = json.loads(run([cli, "spatial-demo", "--seed", "42"], scratch, strict))
        if mapping["status"] != "passed":
            raise ValueError("locked mapping demo failed")
        output = run([python, root/"Scripts/Validation/run-regression-suite.py", "all"],
                     root, strict, timeout=1800)
        passed = suite_count(output)
    return dict(passed=True, platform=platform.system(), demo_records=count, extras_installed_in_demo=False,
                strict_tests=passed, strict_skips=0, strict_failures=0, lock=LOCK,
                installed_mapping_demo_passed=True)
