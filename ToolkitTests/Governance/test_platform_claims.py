"""Negative controls for the checked platform boundary."""
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from aerospatial_tools.Governance.platform_claims import INPUTS, README_CLAIMS, verify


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
        self.assert_each_public_readme_claim_is_required()

    def test_a_fused_gps_value_cannot_be_claimed_as_raw_gnss(self):
        path = self.root / "platform-boundary.json"
        contract = json.loads(path.read_text())
        next(row for row in contract["rows"] if row[0] == "Raw GNSS")[1] = "Available"
        path.write_text(json.dumps(contract))
        self.refused("platform-matrix")

    def test_missing_duplicate_and_unreviewed_matrix_rows_are_rejected(self):
        path = self.root / "platform-boundary.json"
        original = path.read_text()
        for action in ("missing", "duplicate", "unreviewed"):
            with self.subTest(action=action):
                contract = json.loads(original)
                rows = contract["rows"]
                row = next(row for row in rows if row[0] == "Raw GNSS")
                if action == "missing":
                    rows.remove(row)
                elif action == "duplicate":
                    rows.append(row)
                else:
                    rows.append(["Surveyed flight", "Verified", "None"])
                path.write_text(json.dumps(contract))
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
        self.change_scope("DJI consumer SDK provides verified camera exposure timestamps.")
        self.refused("platform-prose")

    def assert_each_public_readme_claim_is_required(self):
        path = self.root / "README.md"
        original = path.read_text(encoding="utf-8")
        for claim in README_CLAIMS:
            with self.subTest(claim=claim):
                self.assertEqual(original.count(claim), 1)
                path.write_text(original.replace(claim, ""), encoding="utf-8")
                self.refused("readme-positioning")
        path.write_text(original, encoding="utf-8")
        self.assertTrue(verify(self.root)["passed"])

    def test_standalone_mobile_targets_stay_retired(self):
        for name in ("App", "AppTests", "Podfile", "project.yml"):
            with self.subTest(name=name):
                path = self.root / name
                path.touch()
                self.refused("retired-mobile-app")
                path.unlink()

    def test_host_clock_cannot_be_claimed_as_exposure(self):
        path = self.root / "platform-boundary.json"
        contract = json.loads(path.read_text())
        next(row for row in contract["rows"] if row[0] == "Callback time")[1] = "Verified exposure"
        path.write_text(json.dumps(contract))
        self.refused("platform-matrix")

    def test_missing_portable_video_contract_is_rejected(self):
        source = "Observation/Video/VideoPacketPublisher.swift"
        (self.root / source).unlink()
        self.refused("missing-or-damaged:" + source)

    def change_scope(self, claim):
        path = self.root / "platform-boundary.json"
        contract = json.loads(path.read_text())
        contract["scope"] += " " + claim
        path.write_text(json.dumps(contract))

    def test_aircraft_command_claim_is_rejected(self):
        self.change_scope("The engine sends aircraft flight-control commands.")
        self.refused("platform-prose")
