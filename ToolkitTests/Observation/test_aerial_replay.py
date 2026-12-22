import json
import subprocess
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import cv2
import numpy as np

from aerospatial_tools.VisualQualification.aerial_replay import (
    COMPRESSION_MATRIX,
    ReplayError,
    build_scene,
    encode_decode,
    measure_scene,
    receipt_schedule,
)


class AerialReplayTests(unittest.TestCase):
    def test_receipt_jitter_is_seeded_ordered_and_independent(self):
        acquisition = np.arange(21, dtype=np.int64) * 50_000_000
        receipt = receipt_schedule(acquisition)
        np.testing.assert_array_equal(receipt, receipt_schedule(acquisition))
        residual = receipt - acquisition
        self.assertGreater(np.ptp(residual), 10_000_000)
        self.assertTrue(np.all((residual >= 68_000_000) & (residual <= 92_000_000)))
        self.assertTrue(np.all(np.diff(receipt) > 0))
        with self.assertRaisesRegex(ReplayError, "timing"):
            receipt_schedule(np.array([0, 0, 50_000_000]))

    def test_exact_relative_truth_and_reversed_translation(self):
        scene = build_scene("compression", count=6)
        expected = iter(zip(scene.positions, scene.positions[1:],
                            scene.orientations, scene.orientations[1:]))

        def estimate(previous, current, intrinsics, prior_arrival, arrival):
            np.testing.assert_array_equal(intrinsics, scene.intrinsics)
            self.assertGreater(arrival, prior_arrival)
            p, q, first, second = next(expected)
            delta = second.T @ (p - q)
            return SimpleNamespace(status="relative", rotation=second.T @ first,
                                   translation_direction=delta / np.linalg.norm(delta),
                                   candidate_tracks=8, inliers=8, occupied_cells=4,
                                   inlier_fraction=1.0, tracking_fraction=0.8, reason="accepted")

        result = measure_scene(scene, scene.frames, estimate)
        self.assertEqual(result["tracking_success_rate"], 1.0)
        self.assertLess(result["attitude_error_deg"]["p95"], 1e-5)
        self.assertLess(result["relative_position_error_unit_baseline"]["p95"], 1e-8)
        self.assertTrue(result["passed"])
        self.assertAlmostEqual(result["track_quality"]["feature_tracking_success_rate"]["median"], 0.8)

        expected = iter(zip(scene.positions, scene.positions[1:],
                            scene.orientations, scene.orientations[1:]))

        def reversed_estimate(*arguments):
            result = estimate(*arguments)
            result.translation_direction *= -1
            return result

        reversed_result = measure_scene(scene, scene.frames, reversed_estimate)
        self.assertEqual(reversed_result["tracking_success_rate"], 1.0)
        self.assertGreater(reversed_result["relative_position_error_unit_baseline"]["p95"], 1.99)
        self.assertFalse(reversed_result["passed"])

    def test_degraded_and_malformed_results_do_not_pass(self):
        scene = build_scene("weak-texture", count=6)
        result = measure_scene(scene, scene.frames, lambda *args: SimpleNamespace(
            status="degraded", reason="insufficient spatial support", candidate_tracks=4,
            inliers=1, occupied_cells=1, inlier_fraction=0.25, tracking_fraction=0.2,
        ))
        self.assertFalse(result["passed"])
        self.assertEqual(result["tracking_success_rate"], 0.0)
        self.assertIn("insufficient spatial support", result["rejections"])
        json.dumps(result, allow_nan=False)
        with self.assertRaisesRegex(ReplayError, "tracking"):
            measure_scene(scene, scene.frames, lambda *args: SimpleNamespace(
                status="relative", rotation=np.eye(3), translation_direction=np.full(3, np.nan),
                reason="invalid", candidate_tracks=4, inliers=1, occupied_cells=1,
                inlier_fraction=0.25, tracking_fraction=0.2,
            ))
        with self.assertRaisesRegex(ReplayError, "decoder"):
            measure_scene(scene, scene.frames[:-1], lambda *args: None)

    def test_fixture_changes_are_real_and_have_published_truth(self):
        normal = build_scene("compression", count=6)
        replay = build_scene("compression", count=6)
        np.testing.assert_array_equal(normal.frames, replay.frames)
        self.assertEqual(normal.frames.shape, (6, 360, 640))
        for label in ("weak-texture", "rapid-motion", "lighting-change", "moving-objects"):
            with self.subTest(scenario=label):
                scene = build_scene(label, count=6)
                self.assertFalse(np.array_equal(normal.frames, scene.frames))
                self.assertTrue(np.all(np.diff(scene.timestamps_ns) > 0))
        weak = build_scene("weak-texture", count=6)
        self.assertLess(np.count_nonzero(cv2.Canny(weak.frames[0], 20, 50)),
                        np.count_nonzero(cv2.Canny(normal.frames[0], 20, 50)))

    def test_real_h264_bytes_and_reported_keyframes(self):
        scene = build_scene("compression", count=22)
        for settings in COMPRESSION_MATRIX:
            with self.subTest(settings=settings):
                decoded, evidence = encode_decode(scene.frames, settings)
                self.assertEqual(decoded.shape, scene.frames.shape)
                self.assertFalse(np.array_equal(decoded, scene.frames))
                self.assertEqual(evidence["codec"], "h264")
                self.assertEqual(evidence["keyframe_indices"], list(range(0, 22, settings.gop)))
                self.assertGreater(evidence["measured_bitrate_bps"], 0)
                self.assertEqual(len(evidence["bitstream_sha256"]), 64)
        with self.assertRaisesRegex(ReplayError, "encoder"):
            encode_decode(scene.frames, COMPRESSION_MATRIX[0], ffmpeg="/nonexistent-ffmpeg")

    def test_timed_out_and_damaged_codec_payloads_fail_visibly(self):
        scene = build_scene("compression", count=6)
        with patch("subprocess.run", side_effect=subprocess.TimeoutExpired("ffmpeg", 30)):
            with self.assertRaisesRegex(ReplayError, "encoder:.*timed out"):
                encode_decode(scene.frames, COMPRESSION_MATRIX[0])
        for payload in (b"", b"{damaged", b"[]"):
            with self.subTest(payload=payload):
                with patch("subprocess.run", side_effect=[
                    subprocess.CompletedProcess([], 0, stdout=b""),
                    subprocess.CompletedProcess([], 0, stdout=payload),
                ]):
                    with self.assertRaisesRegex(ReplayError, "decoder probe: malformed metadata"):
                        encode_decode(scene.frames, COMPRESSION_MATRIX[0])
        bad_buffer = np.empty((62, 360, 640), np.uint8)
        with self.assertRaisesRegex(ReplayError, "encoder:.*out-of-budget"):
            encode_decode(bad_buffer, COMPRESSION_MATRIX[0])
