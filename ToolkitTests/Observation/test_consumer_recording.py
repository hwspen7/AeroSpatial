import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest


class ConsumerRecordingTests(unittest.TestCase):
    def test_local_enu_and_iPhone_fused_snapshot_adapter(self):
        from aerospatial_tools.Observation.consumer_recording import DJIInput

        adapter = DJIInput(latitude=40, longitude=-83, altitude_offset_m=3, mount_signs=(1, -1, -1))
        sample = {"position":{"latitude":40.00001, "longitude":-82.99999},
                  "altitudeMeters":4, "headingDegrees":90,
                  "velocityENU":{"east":1, "north":2, "up":-3},
                  "gimbalAttitudeDegrees":{"roll":0, "pitch":-30, "yaw":20},
                  "uptime":10, "gimbalUptime":9.95, "connected":True, "source":"dji"}
        telemetry, mount = adapter.convert(sample, epoch=7, sequence=3)
        self.assertEqual(telemetry["epoch"], 7)
        self.assertEqual(telemetry["receipt_ns"], 10_000_000_000)
        self.assertAlmostEqual(telemetry["horizontal_m"][0], 0.854, delta=0.01)
        self.assertAlmostEqual(telemetry["horizontal_m"][1], 1.110, delta=0.01)
        self.assertEqual(telemetry["altitude_m"], 7)
        self.assertAlmostEqual(telemetry["heading_rad"], 0)
        self.assertEqual(telemetry["velocity_mps"], [1, 2, -3])
        self.assertEqual(mount["receipt_ns"], 9_950_000_000)
        self.assertAlmostEqual(mount["angles_rad"][1], 0.5235988, places=6)
        self.assertIsNone(adapter.convert(sample, epoch=7, sequence=4)[1])
        with self.assertRaises(ValueError):
            adapter.convert({**sample, "source":"simulator"}, epoch=7, sequence=5)

    def test_capture_and_sealed_replay_have_no_invented_exposure(self):
        from aerospatial_tools.Observation.consumer_recording import capture_manifest, qualify

        video_path = Path("Fixtures/h264-six-frames.264")
        config = {"intrinsics":[[100,0,32],[0,100,32],[0,0,1]],
                  "world_from_camera":[[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]],
                  "body_from_mount":[[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]],
                  "mount_from_camera":[[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]],
                  "fixed_mount":True,"first_receipt_ns":10_000_000_000,"epoch":1}
        rows = []
        for i in range(6):
            stamp = 10_000_000_000 + i*100_000_000
            rows += [{"kind":"telemetry","epoch":1,"sequence":i,"receipt_ns":stamp,
                      "horizontal_m":[i/2,0],"altitude_m":1},
                     {"kind":"frame","index":i,"receipt_ns":stamp}]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root/"config.json").write_text(json.dumps(config), encoding="utf-8")
            video = root/"video.264"
            video.write_bytes(video_path.read_bytes())
            events = root/"events.jsonl"
            data = "".join(json.dumps(row)+"\n" for row in rows)
            manifest = capture_manifest(io.StringIO(data), events, video)
            self.assertEqual(manifest["video_sha256"], hashlib.sha256(video.read_bytes()).hexdigest())
            report = qualify(root/"config.json", events, video, root/"estimates.jsonl", manifest)
            self.assertEqual(report["frames"], 6)
            self.assertEqual(report["exposure_verified_frames"], 0)
            self.assertEqual(report["evidence_kind"], "passive-host-replay")
            self.assertFalse(report["hardware_attested"])
            video.write_bytes(video.read_bytes()+b"x")
            with self.assertRaises(ValueError):
                qualify(root/"config.json", events, video, root/"bad.jsonl", manifest)
            self.assertFalse((root/"bad.jsonl").exists())
            with self.assertRaises(ValueError):
                capture_manifest(io.StringIO(data+'{"kind": "telemetry","kind": "frame"}\n'),
                                 root/"corrupt.jsonl", video)
            self.assertFalse((root/"corrupt.jsonl").exists())
