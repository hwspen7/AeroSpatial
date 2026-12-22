"""Build the relocatable Linux visual SDK using pinned upstream binary inputs."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tarfile
import tempfile
from urllib.parse import unquote, urlsplit
from urllib.request import urlopen

from visual_sdk_notices import notices

ROOT = Path(__file__).resolve().parents[2]
REQUIREMENTS = {"numpy", "opencv-python-headless", "psutil", "scipy"}


def _run(args, **options):
    subprocess.run([os.fspath(x) for x in args], check=True, **options)


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def wheel_lock():
    source = ROOT / "Scripts/Dependencies/runtime.lock"
    chunks = re.split(r"(?m)(?=^[a-z0-9_-]+==)", source.read_text())
    entries = [part for part in chunks if part.split("==", 1)[0] in REQUIREMENTS]
    if {part.split("==", 1)[0] for part in entries} != REQUIREMENTS:
        raise RuntimeError("missing reviewed visual worker dependency")
    return "".join(entries)


def visual_sdk_guide(readme):
    _, marker, body = readme.partition("## Visual SDK\n")
    content, next_heading, _ = body.partition("\n## ")
    if (not marker or not next_heading or "PACKAGE/include" not in content
            or "PACKAGE/share/aerospatial/host.c" not in content):
        raise ValueError("README visual SDK usage is missing or incomplete")
    return "# Installed visual SDK\n\n" + content.strip() + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("--python-archive", type=Path, help="local copy of the exact pinned upstream archive")
    parser.add_argument("--wheelhouse", type=Path, help="consume pinned wheels from local storage")
    options = parser.parse_args()
    archive = options.archive.resolve()
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise SystemExit("the distributed visual worker is qualified for Linux x86_64 only")
    if archive.exists():
        raise SystemExit("refusing to overwrite an existing SDK archive")
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT).strip():
        raise SystemExit("visual SDK build requires a clean tracked source checkout")
    pin = json.loads((ROOT / "Scripts/Dependencies/toolchains.json").read_text())["clock_python"]
    with tempfile.TemporaryDirectory(prefix="aerospatial-visual-build-") as scratch:
        work = Path(scratch)
        upstream = options.python_archive
        if upstream is None:
            upstream = work / "pinned-python.tar.gz"
            with urlopen(pin["archive"], timeout=120) as response, upstream.open("wb") as output:
                shutil.copyfileobj(response, output)
        if sha256(upstream) != pin["sha256"]:
            raise SystemExit("bundled Python runtime digest mismatch")
        release = work / "package"
        release.mkdir()
        with tarfile.open(upstream, "r:gz") as source:
            source.extractall(release, filter="data")
        interpreter = release / "python/bin/python3"
        script = "import sysconfig;print(sysconfig.get_path('purelib'))"
        site = Path(subprocess.check_output([interpreter, "-I", "-c", script], text=True).strip())
        if not site.is_relative_to(release):
            raise SystemExit("bundled runtime resolves modules outside staging")
        lock = work / "visual-runtime.lock"
        lock.write_text(wheel_lock())
        wheels = options.wheelhouse.resolve() if options.wheelhouse else work / "wheels"
        if options.wheelhouse is None:
            wheels.mkdir()
            _run([interpreter, "-I", "-m", "pip", "--isolated", "download", "--no-deps",
                  "--only-binary=:all:", "--require-hashes", "-r", lock, "-d", wheels])
        receipt = work / "installed-wheels.json"
        _run([interpreter, "-I", "-m", "pip", "--isolated", "install", "--no-deps", "--no-compile",
              "--only-binary=:all:", "--no-index", "--find-links", wheels, "--require-hashes", "-r", lock,
              "--report", receipt])
        installed = json.loads(receipt.read_text())["install"]
        if {row["metadata"]["name"].lower().replace("_", "-") for row in installed} != REQUIREMENTS:
            raise SystemExit("bundled wheels do not match the selected dependency roles")
        wheel_pins = {}
        for row in installed:
            item = row["download_info"]
            location = urlsplit(item["url"])
            wheel = Path(unquote(location.path)).resolve()
            digest = item["archive_info"]["hashes"]["sha256"]
            if location.scheme != "file" or wheel.parent != wheels.resolve() or sha256(wheel) != digest:
                raise SystemExit("installed wheel origin mismatch")
            wheel_pins[wheel.name] = digest
        sources = subprocess.check_output(["git", "ls-files", "-z", "--", "aerospatial_tools"],
                                          cwd=ROOT).split(b"\0")
        for path in map(os.fsdecode, filter(None, sources)):
            destination = site / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / path, destination)
        _run([interpreter, "-I", "-B", "-c",
              "import cv2,numpy,scipy,psutil; from aerospatial_tools.HostIO.visual_worker import VisualSession"])
        build = work / "c-sdk"
        _run(["cmake", "-S", ROOT / "Kernel/VisualSDK", "-B", build,
              "-DCMAKE_BUILD_TYPE=Release", f"-DCMAKE_INSTALL_PREFIX={release}"])
        _run(["cmake", "--build", build, "--config", "Release"])
        _run(["cmake", "--install", build, "--config", "Release"])
        docs = release / "share/aerospatial"
        docs.mkdir(parents=True)
        shutil.copy(ROOT / "LICENSE", docs / "LICENSE")
        guide = visual_sdk_guide((ROOT / "README.md").read_text(encoding="utf-8"))
        (docs / "VISUAL_SDK.md").write_text(guide, encoding="utf-8")
        shutil.copy(ROOT / "Examples/SDKLanguage/visual_sdk_host.c", docs / "host.c")
        shutil.copy(lock, docs)
        (docs / "worker-inputs.json").write_text(json.dumps(dict(
            python=pin, wheels=wheel_pins,
            source=revision, platform="linux-x86_64", notices=notices(release)), indent=2, sort_keys=True)+"\n")
        with tarfile.open(archive, "x:gz") as output:
            output.add(release, arcname="aerospatial-visual-sdk")
    print(json.dumps(dict(archive=str(archive), sha256=sha256(archive), platform="linux-x86_64"), sort_keys=True))


if __name__ == "__main__":
    main()
