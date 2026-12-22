"""Real sealed recording admission for opt-in geographic and pose streams."""

import io
import json
from pathlib import Path
import tempfile
import unittest

from aerospatial_tools.Observation.consumer_recording import capture_manifest, qualify

IDENTITY = [[1,0,0,0], [0,1,0,0], [0,0,1,0], [0,0,0,1]]
FIRST = 10_000_000_000
GEO = {"latitude_deg": 40., "longitude_deg": -83., "height_m": 100.,
       "vertical_datum": "ellipsoid"}
SITE = {"origin": GEO, "frame_id": "surveyed-site"}


class SiteRecordingTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.video = Path(__file__).resolve().parents[2] / "Fixtures" / "h264-six-frames.264"
        self.config = dict(intrinsics=[[100,0,32],[0,100,32],[0,0,1]], world_from_camera=IDENTITY,
                           body_from_mount=IDENTITY, mount_from_camera=IDENTITY, fixed_mount=True,
                           first_receipt_ns=FIRST, epoch=1)

    def run_recording(self, cfg, rows):
        config, events = self.root/"config.json", self.root/"events.jsonl"
        config.write_text(json.dumps(cfg), encoding="utf-8")
        manifest = capture_manifest(io.StringIO("".join(json.dumps(x)+"\n" for x in rows)),
                                    events, self.video)
        output = self.root/"poses.jsonl"
        report = qualify(config, events, self.video, output, manifest)
        return report, [json.loads(x) for x in output.read_text().splitlines()]

    @staticmethod
    def frames(start=FIRST):
        return [dict(kind="frame", index=i, receipt_ns=start+i*100_000_000) for i in range(6)]

    def test_geo_and_pose_output_share_the_real_recording_engine(self):
        events = [dict(kind="geodetic", epoch=1, sequence=0, receipt_ns=FIRST,
                       position={**GEO, "height_m": 101.})] + self.frames(FIRST+100_000_000)
        report, estimates = self.run_recording(dict(self.config, site=SITE, pose_output_frame="surveyed-site"), events)
        self.assertEqual(report["frames"], 6)
        self.assertEqual(report["exposure_verified_frames"], 0)
        self.assertFalse(report["hardware_attested"])
        self.assertGreater(estimates[0]["fusion"]["position_m"][2], 0.0)
        self.assertEqual(estimates[0]["receipt_ns"], FIRST+100_000_000)
        self.assertIn("pose_output", estimates[0])
        self.assertEqual(report["pose_output_records"], 6)

    def test_undeclared_height_datum_refuses_without_publishing(self):
        point = dict(GEO)
        point.pop("vertical_datum")
        events = self.frames()[:1] + [dict(kind="geodetic", epoch=1, sequence=0, receipt_ns=FIRST,
                                            position=point)] + self.frames()[1:]
        with self.assertRaisesRegex(ValueError, "vertical datum"):
            self.run_recording(dict(self.config, site=SITE), events)
        self.assertFalse((self.root/"poses.jsonl").exists())

    def test_legacy_recording_still_emits_only_legacy_frame_values(self):
        report, frames = self.run_recording(self.config, self.frames())
        self.assertNotIn("pose_output_records", report)
        self.assertNotIn("pose_output", frames[0])
        self.assertEqual(report["frames"], 6)

    def test_platform_neutral_raw_measurements_reach_the_output_session(self):
        delay = {"delay_s": 0.01, "sigma_s": 0.0, "motion_rate_sigma": 1.0}
        raw = {
            "gnss": {"covariance": [[int(i == j) for j in range(6)] for i in range(6)],
                     "position_delay": delay, "velocity_delay": delay},
            "barometer": {"reference_pressure_pa": 101325., "reference_enu_height_m": 0.,
                          "mean_temperature_k": 288.15, "sigma_pressure_pa": 1.,
                          "sigma_reference_pressure_pa": 1., "sigma_temperature_k": 1.,
                          "sigma_datum_m": 1., "delay": delay},
            "magnetometer": {"east_declination_rad": 0., "sigma_declination_rad": .01,
                             "sigma_bearing_rad": .01, "delay": delay},
        }
        now = FIRST + 100_000_000
        events = [dict(kind="raw-gnss", epoch=1, sequence=0, receipt_ns=now,
                       geodetic_position=GEO, velocity_mps=[0, 0, 0]),
                  dict(kind="raw-pressure", epoch=1, sequence=0, receipt_ns=now,
                       pressure_pa=101325.),
                  dict(kind="raw-magnetic", epoch=1, sequence=0, receipt_ns=now,
                       bearing_rad=1.5707963267948966)]
        report, frames = self.run_recording(dict(self.config, site=SITE, pose_output_frame="surveyed-site",
                                                  raw_observation_model=raw),
                                            events + self.frames(now))
        self.assertEqual(report["dispositions"].get("accepted"), 3)
        self.assertEqual(len(frames), 6)
        first = frames[0]["pose_output"]
        self.assertEqual(first["tracking"]["state"], "initial")
        self.assertEqual(set(first["raw_observations"]), {"gnss", "barometer", "magnetometer"})
        self.assertEqual(first["raw_observations"]["gnss"]["effective_ns"]["gnss-position"],
                         str(now-10_000_000))
        self.assertEqual(first["raw_observations"]["gnss"]["time_basis"]["gnss-position"],
                         "modeled-on-host-clock")
        self.assertEqual(first["estimate_ns"], str(now))
        self.assertIsNone(first["hardware_exposure_ns"])

    def test_undeclared_raw_profile_refuses_without_publishing(self):
        rows = [dict(kind="raw-pressure", epoch=1, sequence=0, receipt_ns=FIRST,
                     pressure_pa=101325.)] + self.frames()
        with self.assertRaisesRegex(ValueError, "declared observation model"):
            self.run_recording(self.config, rows)
        self.assertFalse((self.root/"poses.jsonl").exists())

    def test_replay_keeps_capture_clock_separate_from_current_host_uptime(self):
        # A recording can come from another boot or machine with a very
        # different monotonic epoch. This is within existing signed ns bounds.
        first = 1 << 62
        report, frames = self.run_recording(dict(self.config, first_receipt_ns=first,
                                                  pose_output_frame="local-enu"), self.frames(first))
        self.assertEqual(report["pose_clock"], "replay-projected-host")
        first_pose = frames[0]["pose_output"]
        self.assertEqual(first_pose["clock"], "replay-projected-host")
        self.assertEqual(int(first_pose["arrival_ns"]), first)
        self.assertEqual(int(first_pose["estimate_ns"]), first)
        self.assertGreaterEqual(int(first_pose["publication_ns"]), first)
        self.assertIsNone(first_pose["hardware_exposure_ns"])
        self.assertEqual(int(first_pose["latency_ns"]), int(first_pose["publication_ns"])-first)
