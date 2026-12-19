import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch


class WindowsCheckPreflightTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        script = Path(__file__).resolve().parents[2] / "Scripts/Distribution/check-windows-prerequisites.py"
        cls.preflight = staticmethod(runpy.run_path(str(script))["check"])

    def test_every_artifact_required_and_sdk_load_verified(self):
        with tempfile.TemporaryDirectory() as work:
            names = ("AEROSPATIAL_SDK", "AEROSPATIAL_NATIVE_PROBE",
                     "AEROSPATIAL_WIRE_PROBE", "AEROSPATIAL_QOS_PROBE")
            paths = {name: str(Path(work) / name) for name in names}
            for path in paths.values():
                Path(path).write_bytes(b"fixture")
            with patch.dict(os.environ, paths, clear=True):
                receipt = self.preflight("artifacts", sdk_loader=lambda _: object())
                self.assertEqual(set(receipt["required_artifacts"]), set(names))
                for missing in names:
                    with self.subTest(missing=missing), patch.dict(os.environ, {missing: "missing"}):
                        with self.assertRaisesRegex(ValueError, missing):
                            self.preflight("artifacts", sdk_loader=lambda _: object())
                with self.assertRaises(OSError):
                    self.preflight("artifacts", sdk_loader=lambda _: (_ for _ in ()).throw(OSError("ABI")))

    def test_unimportable_optional_dependency_fails_early(self):
        def absent(name):
            if name == "onnxruntime":
                raise ImportError("fixture")
        with self.assertRaisesRegex(ValueError, "onnxruntime"):
            self.preflight("dependencies", importer=absent)
        receipt = self.preflight("dependencies", importer=lambda _: object())
        self.assertIn("onnxruntime", receipt["required_dependencies"])
