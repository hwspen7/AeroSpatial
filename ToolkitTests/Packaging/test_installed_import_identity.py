"""The legacy and grouped names must be one implementation in a fresh installation."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import textwrap
import unittest
import venv
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
PROBE = textwrap.dedent("""
    import importlib
    from pathlib import Path
    import pickle
    import sys
    from unittest.mock import patch
    import aerospatial_tools

    package = Path(aerospatial_tools.__file__).resolve()
    assert package.is_relative_to(Path(sys.prefix).resolve()), package
    pairs = {
        "Integration.graph_sdk": ("Graph", "Port", "GraphError"),
        "Reconstruction.camera_checkpoint": ("CameraCheckpoint", "CheckpointLocked"),
        "Data.events": ("Event", "InvalidSession"),
        "Data.protocol": ("TransportPacket", "ProtocolError"),
        "Transport.bus_events": ("BusEnvelope", "InvalidBusEvent"),
        "Data.audit_rules": ("CommandPairingRule",),
        "Validation.audit_gate": ("main",),
    }
    for grouped, symbols in pairs.items():
        group = "aerospatial_tools." + grouped
        flat = "aerospatial_tools." + grouped.split(".")[-1]
        names = (group, flat) if sys.argv[1] == "group-first" else (flat, group)
        first, second = map(importlib.import_module, names)
        assert first is second, (group, first, second)
        assert sys.modules[group] is sys.modules[flat] is first
        assert importlib.import_module(group.rsplit(".", 1)[0]).__dict__[flat.rsplit(".", 1)[-1]] is first
        for symbol in symbols:
            assert getattr(first, symbol) is getattr(second, symbol), (group, symbol)
    flat = importlib.import_module("aerospatial_tools.graph_sdk")
    grouped = importlib.import_module("aerospatial_tools.Integration.graph_sdk")
    with patch("aerospatial_tools.graph_sdk.SDK_TYPED_GRAPH", 908):
        assert grouped.SDK_TYPED_GRAPH == 908
    assert pickle.loads(pickle.dumps(grouped.Port)) is flat.Port
    try:
        raise grouped.GraphError(2)
    except flat.GraphError:
        pass
    else:
        raise AssertionError("exception identity")
    assert importlib.reload(grouped) is flat
    assert importlib.import_module("aerospatial_tools.Observation.audit_rules") is (
        importlib.import_module("aerospatial_tools.audit_rules"))
    assert importlib.import_module("aerospatial_tools.CameraService.request_framing") is (
        importlib.import_module("aerospatial_tools.request_framing"))
""")


class InstalledImportIdentityTests(unittest.TestCase):
    def run_command(self, args, cwd):
        result = subprocess.run(list(map(str, args)), cwd=cwd, env={
            key: value for key, value in os.environ.items() if key not in
            ("PYTHONPATH", "PYTHONHOME", "PYTHONUSERBASE")
        }, capture_output=True, text=True, timeout=90)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def test_clean_wheel_matches_imports_in_both_orders_and_runs_both_cli_paths(self):
        with TemporaryDirectory() as directory:
            workspace = Path(directory)
            inputs = workspace / "source"
            inputs.mkdir()
            for name in ("pyproject.toml", "LICENSE"):
                shutil.copyfile(ROOT / name, inputs / name)
            shutil.copytree(ROOT / "aerospatial_tools", inputs / "aerospatial_tools",
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            self.run_command((sys.executable, "-m", "pip", "wheel", "--no-index", "--no-deps",
                              "--no-build-isolation", "--wheel-dir", workspace, inputs), workspace)
            wheel, = workspace.glob("aerospatial_tools-*.whl")
            with ZipFile(wheel) as artifact:
                metadata, = (name for name in artifact.namelist() if name.endswith(".dist-info/METADATA"))
                license_notice, = (name for name in artifact.namelist() if name.endswith(".dist-info/licenses/LICENSE"))
                self.assertIn(b"License-Expression: MIT", artifact.read(metadata))
                self.assertEqual(artifact.read(license_notice), (ROOT / "LICENSE").read_bytes())
            environment = workspace / "venv"
            venv.EnvBuilder(with_pip=False).create(environment)
            python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            site = Path(self.run_command((python, "-I", "-c",
                        "import sysconfig; print(sysconfig.get_path('purelib'))"), workspace).strip())
            self.run_command((sys.executable, "-m", "pip", "install", "--no-index", "--no-deps",
                              "--target", site, wheel), workspace)
            for order in ("flat-first", "group-first"):
                self.run_command((python, "-I", "-c", PROBE, order), workspace)
            for entry in ("aerospatial_tools.audit_gate", "aerospatial_tools.Validation.audit_gate",
                          "aerospatial_tools", "aerospatial_tools.cli", "aerospatial_tools.Integration.cli"):
                output = self.run_command((python, "-I", "-m", entry, "--help"), workspace)
                self.assertIn("usage:", output)
