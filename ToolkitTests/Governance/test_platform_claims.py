"""Negative controls for the checked platform boundary."""
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from aerospatial_tools.Governance.platform_claims import INPUTS, verify


class PlatformClaimsTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        checkout = Path(__file__).resolve().parents[2]
        for name in INPUTS:
            dest = self.root / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(checkout / name, dest)

    def alter(self, path, before, after):
        target = self.root / path
        value = target.read_text(encoding="utf-8")
        self.assertEqual(value.count(before), 1)
        target.write_text(value.replace(before, after), encoding="utf-8")

    def refused(self, reason):
        report = verify(self.root)
        self.assertFalse(report["passed"], report)
        self.assertIn(reason, report["failed"], report)

    def test_checked_rows_match_real_platform_boundaries(self):
        report = verify(self.root)
        self.assertTrue(report["passed"], report)
        self.assertEqual(report["rows"], 15)
        self.assertFalse(report["hardware_attested"])

    def test_a_fused_gps_value_cannot_be_claimed_as_raw_gnss(self):
        self.alter("Docs/Architecture/PLATFORM_BOUNDARY.md",
                   "| Raw GNSS | Not exposed |", "| Raw GNSS | Available |")
        self.refused("platform-matrix")

    def test_missing_duplicate_and_unreviewed_matrix_rows_are_rejected(self):
        path = self.root / "Docs/Architecture/PLATFORM_BOUNDARY.md"
        original = path.read_text(encoding="utf-8")
        row = next(line for line in original.splitlines() if line.startswith("| Raw GNSS |"))
        for replacement in ("", row + "\n" + row, row + "\n| Surveyed flight | Verified | None |"):
            with self.subTest(replacement=replacement):
                path.write_text(original.replace(row, replacement), encoding="utf-8")
                self.refused("platform-matrix")

    def test_video_clock_quality_cannot_be_upgraded(self):
        self.alter("Observation/Video/VideoPacketPublisher.swift",
                   "var quality: SpatialQuality = [.valid, .clockEstimated, .lowConfidence]",
                   "var quality: SpatialQuality = [.valid]")
        self.refused("video-clock-quality")

    def test_readme_cannot_claim_physical_qualification(self):
        path = self.root / "README.md"
        with path.open("a", encoding="utf-8") as doc:
            doc.write("\nPhysical DJI flight is verified.\n")
        self.refused("readme-positioning")
        with (self.root / "Docs/Architecture/PLATFORM_BOUNDARY.md").open("a", encoding="utf-8") as doc:
            doc.write("\nDJI consumer SDK provides verified camera exposure timestamps.\n")
        self.refused("platform-prose")

    def test_standalone_mobile_targets_stay_retired(self):
        for name in ("App", "AppTests", "Podfile", "project.yml"):
            with self.subTest(name=name):
                path = self.root / name
                path.touch()
                self.refused("retired-mobile-app")
                path.unlink()

    def test_host_clock_cannot_be_claimed_as_exposure(self):
        self.alter("Docs/Architecture/PLATFORM_BOUNDARY.md",
                   "| Callback time | Host monotonic receipt |",
                   "| Callback time | Verified exposure |")
        self.refused("platform-matrix")

    def test_missing_portable_video_contract_is_rejected(self):
        source = "Observation/Video/VideoPacketPublisher.swift"
        (self.root / source).unlink()
        self.refused("missing-or-damaged:" + source)

    def test_aircraft_command_claim_is_rejected(self):
        path = self.root / "Docs/Architecture/PLATFORM_BOUNDARY.md"
        path.write_text(path.read_text() + "\nThe engine sends aircraft flight-control commands.\n")
        self.refused("platform-prose")
