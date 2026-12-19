"""Tests for the passive offline map-scale acceptance gate."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from aerospatial_tools.MapQualification.large_map_scale import ARCHIVE_SHA256, recorded, run_scenario


class LargeMapScaleTests(unittest.TestCase):
    def test_full_synthetic_capacity_and_real_process_measurement(self):
        report = run_scenario("synthetic")
        self.assertIs(report["passed"], True)
        self.assertEqual(report["landmarks"], 16_384)
        self.assertEqual(report["sessions"], 16)
        self.assertEqual(report["merged_landmarks"], 8_192)
        self.assertEqual(report["window_boundary"], 64)
        self.assertEqual(report["window_work"], 32_768)
        self.assertEqual(report["shared_landmarks"], 512)
        self.assertEqual(report["source_kind"], "synthetic")
        self.assertEqual(report["refusals"], [
            "merged-landmarks", "window-limit", "landmarks", "sessions", "aggregate-window-work"])
        self.assertGreater(report["merge_elapsed_ns"], 0)
        self.assertGreater(report["peak_rss_bytes"], 0)
        self.assertLessEqual(report["map_max_error_m"], 1e-7)

    def test_substituted_archive_fails_cli_with_machine_readable_report(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "point-clouds.zip"
            path.write_bytes(b"not a Redwood archive")
            with self.assertRaisesRegex(ValueError, ARCHIVE_SHA256):
                recorded(path)
            result = subprocess.run(
                [sys.executable, "-m", "aerospatial_tools.MapQualification.large_map_scale",
                 "--recorded-archive", str(path)], capture_output=True, text=True, timeout=10)
        self.assertNotEqual(result.returncode, 0)
        report = json.loads(result.stdout)
        self.assertIs(report["passed"], False)
        self.assertIn("sha256", report["error"].lower())
