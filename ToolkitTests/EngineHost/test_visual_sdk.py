"""Discriminating service contract tests, independent of process packaging."""
import json
import struct
import tempfile
import unittest
from time import perf_counter_ns
from unittest.mock import patch
from pathlib import Path

import numpy as np

from aerospatial_tools.HostIO.visual_worker import VisualSession, RequestError, serve


def payload(metadata, gray, depth):
    encoded = json.dumps(metadata).encode()
    return struct.pack('<I', len(encoded)) + encoded + gray.tobytes() + depth.astype('<f4').tobytes()


class VisualSDKTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.database = Path(self.temporary.name) / "visual.sqlite"
        self.service = VisualSession(self.database)
        self.addCleanup(self.service.close)
        self.config = json.dumps(dict(mode="depth", calibration="test-rig",
                                      intrinsics=[210, 210, 160, 120], max_frames=30,
                                      max_landmarks=4000)).encode()
        self.gray = np.random.default_rng(83).integers(0, 256, (240, 320), dtype=np.uint8)
        self.depth = np.full(self.gray.shape, 2, dtype="<f4")

    def frame(self, stamp, shift=0, depth=None):
        metadata = dict(receipt_ns=stamp, width=320, height=240)
        return payload(metadata, np.roll(self.gray, -shift, axis=1),
                       self.depth if depth is None else depth)

    def test_metric_pose_and_live_map_include_only_committed_frames(self):
        self.service.dispatch(1, self.config)
        first = self.service.dispatch(2, self.frame(100_000_000))
        next_pose = self.service.dispatch(2, self.frame(150_000_000, 2))
        self.assertEqual(first["position_m"], [0, 0, 0])
        self.assertAlmostEqual(next_pose["position_m"][0], 4/210, delta=.02)
        self.assertEqual(next_pose["frontier"], 2)
        self.assertEqual(next_pose["receipt_ns"], "150000000")
        self.assertIsNone(next_pose["exposure_ns"])
        scene = self.service.dispatch(3, b"")
        self.assertEqual(len(scene["trajectory"]), 2)
        self.assertGreater(len(scene["points"]), 100)
        self.assertEqual(scene["trajectory"][-1]["time"], "150000000")
        recovered = self.service.dispatch(4, self.frame(170_000_000))
        self.assertEqual(recovered["state"], "relocalized")
        self.assertLess(abs(recovered["position_m"][0]), .02)
        self.assertEqual(len(self.service.dispatch(3, b"")["trajectory"]), 2)

    def test_stale_admission_is_distinct_and_keeps_last_pose(self):
        self.service.dispatch(1, self.config)
        self.service.dispatch(2, self.frame(100_000_000))
        with self.assertRaisesRegex(RequestError, "^stale:"):
            self.service.dispatch(2, self.frame(100_000_000))
        self.assertEqual(len(self.service.dispatch(3, b"")["trajectory"]), 1)

    def test_bad_data_and_capacity_do_not_advance_frontier(self):
        config = json.loads(self.config)
        config["max_frames"] = 1
        self.service.dispatch(1, json.dumps(config).encode())
        self.service.dispatch(2, self.frame(100_000_000))
        with self.assertRaisesRegex(RequestError, "^resource-limit:"):
            self.service.dispatch(2, self.frame(150_000_000))
        with self.assertRaisesRegex(RequestError, "^invalid:"):
            self.service.dispatch(4, self.frame(160_000_000)[:-1])
        bad = self.depth.copy()
        bad[0, 0] = np.nan
        with self.assertRaisesRegex(RequestError, "^invalid:"):
            self.service.dispatch(4, self.frame(160_000_000, depth=bad))
        self.assertEqual(len(self.service.dispatch(3, b"")["trajectory"]), 1)

    def test_transport_rejects_untrusted_header_without_reading_body(self):
        import io
        incoming = io.BytesIO(struct.pack(">4sIIIQ", b"ASVW", 1, 1, 256*1024**2+1, 1))
        outgoing = io.BytesIO()
        self.assertEqual(serve(self.service, incoming, outgoing), 2)
        self.assertEqual(outgoing.getvalue(), b"")

    def test_metric_deadline_inside_transaction_rolls_back(self):
        from aerospatial_tools.Mapping.metric_slam import MetricMap

        with MetricMap(self.database.with_name("legacy.sqlite"), "legacy-rig") as legacy:
            self.assertEqual(legacy.db.execute("PRAGMA journal_mode").fetchone(), ("delete",))
        self.service.dispatch(1, self.config)
        self.assertEqual(self.service.map.db.execute("PRAGMA journal_mode").fetchone(), ("wal",))
        self.assertEqual(self.service.map.db.execute("PRAGMA synchronous").fetchone(), (2,))
        self.service.dispatch(2, self.frame(100_000_000))
        expires = perf_counter_ns() + 10_000_000_000
        with patch("aerospatial_tools.Mapping.metric_slam.perf_counter_ns",
                   side_effect=[0, 0, expires]):
            with self.assertRaisesRegex(TimeoutError, "before commit"):
                self.service.dispatch(2, self.frame(150_000_000, 2), deadline_ns=expires)
        self.assertEqual(len(self.service.dispatch(3, b"")["trajectory"]), 1)
        self.assertEqual(self.service.dispatch(2, self.frame(150_000_000, 2))["frontier"], 2)

    def test_inertial_modes_follow_known_pose_but_enroll_sparse_map_keyframes(self):
        transform = np.eye(4).tolist()
        for mode in ("depth-imu", "stereo-imu"):
            with self.subTest(mode=mode):
                worker = VisualSession(self.database.with_name(mode+".sqlite"))
                try:
                    config = dict(json.loads(self.config), mode=mode, initial_body=transform,
                                  initial_velocity=[4/210/.05, 0, 0], initial_bias=[0]*6)
                    if mode == "stereo-imu":
                        config["stereo_baseline_m"] = 20/210
                    worker.dispatch(1, json.dumps(config).encode())
                    self.assertEqual(worker.loop.map.db.execute('PRAGMA journal_mode').fetchone(), ('wal',))
                    self.assertEqual(worker.loop.map.db.execute('PRAGMA synchronous').fetchone(), (2,))
                    for frame in range(3):
                        exposure = 100_000_001 + 50_000_000 * frame
                        meta = dict(width=320, height=240, receipt_ns=exposure+500_000,
                                    exposure_ns=exposure, uncertainty_ns=50_000, body_from_camera=transform)
                        gray = np.roll(self.gray, -2*frame, axis=1)
                        if frame:
                            meta.update(imu_ns=[exposure-50_000_000, exposure-25_000_000, exposure],
                                        imu=[[0, 0, 9.80665, 0, 0, 0]]*3)
                        if mode == "stereo-imu":
                            meta.update(right_exposure_ns=exposure, right_uncertainty_ns=50_000)
                            encoded = json.dumps(meta).encode()
                            data = struct.pack("<I", len(encoded)) + encoded + gray.tobytes() + np.roll(gray,-10,axis=1).tobytes()
                        else:
                            data = payload(meta, gray, self.depth)
                        with patch.object(worker.loop.map, "_scene",
                                          side_effect=AssertionError("pose replies must not render the whole map")):
                            reply = worker.dispatch(2, data)
                        self.assertEqual(reply["bundle_adjusted"], bool(frame))
                        self.assertAlmostEqual(reply["position_m"][0], frame*4/210, delta=.02)
                        self.assertEqual(reply["map_keyframe"], not frame)
                    scene = worker.dispatch(3, b"")
                    self.assertEqual(len(scene["trajectory"]), 3)
                    self.assertGreater(len(scene["landmarks"]), 100)
                finally:
                    worker.close()
                reopened = VisualSession(self.database.with_name(mode+".sqlite"))
                try:
                    state = reopened.dispatch(1, json.dumps(config).encode())
                    self.assertEqual(state["state"], "needs-independent-anchor")
                    self.assertEqual(state["frontier"], 3)
                    self.assertEqual(reopened.dispatch(3, b""), scene)
                finally:
                    reopened.close()

    def test_unknown_mode_is_rejected_without_opening_database(self):
        config = json.loads(self.config)
        config["mode"] = "fictional-depth-from-monocular-callback"
        with self.assertRaisesRegex(RequestError, "^unsupported:"):
            self.service.dispatch(1, json.dumps(config).encode())
        self.assertFalse(self.database.exists())


if __name__ == "__main__":
    unittest.main()
