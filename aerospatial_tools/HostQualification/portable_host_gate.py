"""Build and run an independent Swift host with the portable product as its only dependency."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    root = Path.cwd()
    fixture = (root / "Examples/SDKLanguage/portable_host.swift").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="portable-host-") as directory:
        host = Path(directory)
        (host / "Sources").mkdir()
        (host / "Sources/main.swift").write_text(fixture, encoding="utf-8")
        (host / "Package.swift").write_text(
            "// swift-tools-version: 5.9\nimport PackageDescription\n"
            "let package = Package(name: \"IndependentSpatialHost\", platforms: [.macOS(\"27.0\")], "
            "dependencies: [.package(name: \"AeroSpatial\", path: " + json.dumps(str(root)) + ")], "
            "targets: [.executableTarget(name: \"Host\", dependencies: "
            "[.product(name: \"AeroSpatialPortableCore\", package: \"AeroSpatial\")], path: \"Sources\")])\n",
            encoding="utf-8",
        )
        try:
            result = subprocess.run(
                ["swift", "run", "--package-path", str(host), "--jobs", "2", "Host"],
                check=True, text=True, capture_output=True, timeout=360,
                env=dict(os.environ, CLANG_MODULE_CACHE_PATH=str(host / "module-cache"),
                         XDG_CACHE_HOME=str(host / "cache")),
            )
            expected = ("portable-core: native geometry, two host topics, two host clocks, "
                        "backpressure, loss, limits\nportable-core: host clock graph")
            modules = {path.stem for path in (host / ".build").rglob("*.swiftmodule") if path.is_file()}
            forbidden = modules & {"AeroSpatialCore", "AeroSpatialObservation", "AeroSpatialDemo"}
            if result.stdout.strip() != expected or forbidden or "AeroSpatialPortableCore" not in modules:
                raise ValueError(f"unexpected linkage or execution: {sorted(modules)} / {result.stdout!r}")
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            print(getattr(error, "stderr", "") or str(error), file=sys.stderr)
            return 1
        print(json.dumps(dict(passed=True, dependency="AeroSpatialPortableCore", result=expected), sort_keys=True))
    return 0
