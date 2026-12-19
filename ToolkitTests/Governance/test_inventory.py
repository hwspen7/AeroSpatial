from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from aerospatial_tools.Governance.inventory import discover, verify

ROOT = Path(__file__).resolve().parents[2]


class InventoryTests(unittest.TestCase):
    def test_current_checkout_contract(self):
        self.assertTrue(verify(ROOT)["passed"])

    def test_discovery_detects_new_entrypoints(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            source = root / "camera.py"
            source.write_text("def export_recording(path):\n    return path\n")
            self.assertIn("camera.py::export_recording", discover(root, ["camera.py"]))
            source.write_text("def handle_attachment(payload):\n    return payload\n")
            self.assertNotIn("camera.py::export_recording", discover(root, ["camera.py"]))
