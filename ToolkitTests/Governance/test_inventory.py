from pathlib import Path
from tempfile import TemporaryDirectory
from shutil import copyfile
import subprocess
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

    def test_unregistered_source_and_false_video_claim_fail(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            relpaths = ("Docs/Safety/governance-inventory.json",
                        "Docs/Safety/DATA_GOVERNANCE.md",
                        "Observation/Video/VideoPacketPublisher.swift")
            for name in relpaths:
                dest = root/name
                dest.parent.mkdir(parents=True, exist_ok=True)
                copyfile(ROOT/name, dest)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            new = root/"Observation/Video/Unexpected.swift"
            new.write_text("func startCapture() {}\n")
            receipt = verify(root)
            self.assertFalse(receipt["passed"])
            self.assertIn("Observation/Video/Unexpected.swift::startCapture", receipt["missing"])
            doc = root/relpaths[1]
            doc.write_text(doc.read_text().replace("host-supplied encoded video", "device source"))
            self.assertFalse(verify(root)["platform_contract"])


    def test_native_transport_is_visible_to_the_inventory(self):
        import tempfile
        from pathlib import Path
        from aerospatial_tools.Governance.inventory import discover
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target = root/"Kernel/include/camera_bus.h"
            target.parent.mkdir(parents=True)
            target.write_text("ASBusStatus as_bus_publish_camera(void);")
            assert discover(root, ["Kernel/include/camera_bus.h"]) == {
                "Kernel/include/camera_bus.h::as_bus_publish_camera": "native-binding"
            }
