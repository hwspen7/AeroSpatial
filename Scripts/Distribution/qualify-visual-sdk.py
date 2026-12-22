"""Exercise only a relocated visual archive and platform libraries, offline."""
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

from visual_sdk_notices import notices


def run(command, **kwargs):
    return subprocess.run([os.fspath(x) for x in command], check=True, text=True, **kwargs)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def isolated_libraries(root, installed, host):
    """Select actual ELF dependency closure, not the host's entire /usr."""
    libraries = set()
    files = {host}
    for path in installed.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        if path.parent.name != "bin" and ".so" not in path.name:
            continue
        with path.open("rb") as stream:
            if stream.read(4) == b"\x7fELF":
                files.add(path)
    # Audit individual ELF objects with the wheel-private directories
    # available. Transitive RPATH can otherwise make ldd on a dependency
    # differ from loading it as a legitimate parent module. The real
    # isolated run below does not set this variable.
    wheel_paths = sorted(path for path in installed.rglob("*.libs") if path.is_dir())
    env = dict(PATH="/usr/bin:/bin", LC_ALL="C",
               LD_LIBRARY_PATH=os.pathsep.join(map(str, [installed / "python/lib", *wheel_paths])))
    for file in sorted(files):
        line_items = run(["ldd", file], capture_output=True, env=env).stdout
        if "not found" in line_items:
            raise RuntimeError(f"unresolved runtime dependency: {file.name}: {line_items}")
        for path in re.findall(r"(?m)^\s*(?:[^\n]+ => )?(/[^\n]+?)\s+\(0x[0-9a-f]+\)", line_items):
            source = Path(path)
            if source.is_relative_to(installed) or source.resolve().is_relative_to(installed):
                continue
            if not path.startswith(("/lib/", "/lib64/", "/usr/lib/", "/usr/lib64/")):
                raise RuntimeError(f"undeclared non-platform runtime dependency: {path}")
            if "python" in source.name.lower():
                raise RuntimeError(f"system Python dependency is prohibited: {source.name}")
            libraries.add(source)
    for source in sorted(libraries):
        destination = root / source.relative_to("/")
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        os.chmod(destination, 0o755)
    return sorted(str(path) for path in libraries)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("--expected-revision", required=True)
    parser.add_argument("--sudo-isolation", action="store_true",
                        help="when user namespaces are blocked, use hosted CI sudo for network isolation and chroot")
    options = parser.parse_args()
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise SystemExit("visual package qualification requires Linux x86_64")
    if not re.fullmatch(r"[0-9a-f]{40}", options.expected_revision):
        raise SystemExit("exact source revision required")
    environment = dict(PATH="/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin", LANG="C", LC_ALL="C")
    with tempfile.TemporaryDirectory(prefix="aerospatial-visual-qualification-") as work:
        work = Path(work)
        unpacked = work / "extraction"
        jail = work / "empty-root"
        unpacked.mkdir()
        jail.mkdir()
        with tarfile.open(options.archive, "r:gz") as archive:
            archive.extractall(unpacked, filter="data")
        package = jail / "relocated component"
        shutil.move(unpacked / "aerospatial-visual-sdk", package)
        declared = json.loads((package / "share/aerospatial/worker-inputs.json").read_text())
        if declared["source"] != options.expected_revision or declared["platform"] != "linux-x86_64":
            raise SystemExit("archive does not describe the exact candidate source and platform")
        if len(declared["wheels"]) != 4 or not all(re.fullmatch("[0-9a-f]{64}", pin) for pin in declared["wheels"].values()):
            raise SystemExit("archive wheel provenance is incomplete")
        checked = notices(package)
        if checked != declared.get("notices"):
            raise SystemExit("packaged upstream license notice inventory drift")
        host = jail / "host"
        run([os.environ.get("CC", "cc"), "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
             "-I", package / "include", package / "share/aerospatial/host.c",
             package / "lib/libaerospatial_visual.a", "-lm", "-o", host])
        libraries = isolated_libraries(jail, package, host)
        state = jail / "state"
        state.mkdir()
        # No shell, executable search path, Python, source tree or network is
        # available from the clean root. Only the relocated runtime may load.
        if any(path.name.startswith("python") and not path.is_relative_to(package)
               for path in jail.rglob("*")):
            raise SystemExit("unexpected system Python in the isolated root")
        chroot = shutil.which("chroot", path=environment["PATH"])
        unshare = shutil.which("unshare", path=environment["PATH"])
        if not chroot or not unshare:
            raise SystemExit("required namespace isolation commands not found")
        if options.sudo_isolation:
            sudo = shutil.which("sudo", path=environment["PATH"])
            if sudo is None:
                raise SystemExit("requested sudo is unavailable")
            os.chmod(state, 0o777)  # sandbox-local empty root; probe writes as nobody
            isolation = [sudo, "-n", unshare, "--net", chroot, "--userspec=65534:65534"]
        else:
            isolation = [unshare, "--user", "--map-root-user", "--net", chroot]
        result = run([*isolation, jail, "/host", "/relocated component", "/state"],
                     capture_output=True, env=environment, timeout=60)
        report = json.loads(result.stdout)
        if (not report.get("passed") or report.get("frames", 0) < 20 or report.get("pose_p95_ms", 151) > 150
                or not report.get("point_count") or not report.get("inertial_bundle_adjustment")
                or not report.get("passive_no_exposure") or not report.get("relocalized")):
            raise RuntimeError("isolated C host failed the actual pose, map, timing or recovery requirements")
        for name in ("depth_imu", "stereo_imu"):
            evidence = report[name]
            if (evidence["frames"] != report["frames"] or evidence["map_keyframes"] < 2
                    or evidence["pose_p95_ms"] > 150 or evidence["pose_max_ms"] > 1000
                    or evidence["max_error_m"] > .02):
                raise RuntimeError(f"isolated {name} did not qualify")
        report.update(archive_sha256=digest(options.archive), source=declared["source"],
                      isolation="networkless-empty-chroot", no_system_python=True,
                      platform_libraries=libraries, wheel_hashes=declared["wheels"],
                      verified_upstream_notices=len(checked))
        print(json.dumps(report, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.stderr or str(error)) from error
