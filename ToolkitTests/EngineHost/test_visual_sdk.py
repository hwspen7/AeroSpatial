"""Discriminating service contract tests, independent of process packaging."""
import json
import struct
import tempfile
import unittest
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
        incoming = io.BytesIO(struct.pack(">4sIII", b"ASVW", 1, 1, 256*1024**2+1))
        outgoing = io.BytesIO()
        self.assertEqual(serve(self.service, incoming, outgoing), 2)
        self.assertEqual(outgoing.getvalue(), b"")

    def test_unknown_mode_is_rejected_without_opening_database(self):
        config = json.loads(self.config)
        config["mode"] = "fictional-depth-from-monocular-callback"
        with self.assertRaisesRegex(RequestError, "^unsupported:"):
            self.service.dispatch(1, json.dumps(config).encode())
        self.assertFalse(self.database.exists())


if __name__ == "__main__":
    unittest.main()
