import unittest
from types import SimpleNamespace

import numpy as np

from aerospatial_tools.VisualQualification.aerial_replay import ReplayError
from aerospatial_tools.VisualQualification.public_aerial_replay import (
    process_decoded, score_references,
)


class PublicAerialReplayTests(unittest.TestCase):
    def setUp(self):
        self.frames = np.zeros((4, 32, 32), dtype=np.uint8)
        self.stamps = np.arange(4, dtype=np.int64) * 50_000_000
        self.truth = np.repeat(np.eye(4)[None], 4, axis=0)
        self.truth[:, 0, 3] = np.arange(4)

    def tracker(self, previous, current, intrinsics, before, after):
        self.assertGreater(after, before)
        return SimpleNamespace(status="relative", reason="tracked", rotation=np.eye(3),
                               translation_direction=(-1., 0., 0.), tracking_fraction=0.75,
                               candidate_tracks=50, inliers=40, occupied_cells=10,
                               inlier_fraction=0.8)

    def test_every_adjacent_pair_is_attempted_without_reference_feedback(self):
        tracking = process_decoded(iter(self.frames), self.stamps, np.eye(3), self.tracker)
        self.assertEqual(tracking["decoded_frames"], 4)
        self.assertEqual(len(tracking["outcomes"]), 3)
        self.truth[0, :, :] = np.nan
        result = score_references(tracking["outcomes"], self.truth)
        self.assertEqual(result["reference_frames"], 3)
        self.assertEqual(result["missing_reference_frame_indices"], [0])
        self.assertEqual(result["reference_pairs_scored"], 2)
        self.assertEqual(result["reference_pairs_missing"], 1)
        self.assertEqual(result["relative_position_error_unit_baseline"]["median"], 0.0)
        self.assertEqual(result["attitude_error_deg"]["p95"], 0.0)

    def test_truncated_or_extra_stream_is_fatal(self):
        for frames in (self.frames[:3], np.concatenate((self.frames, self.frames[:1]))):
            with self.subTest(count=len(frames)):
                with self.assertRaisesRegex(ReplayError, "decoder: frame count"):
                    process_decoded(iter(frames), self.stamps, np.eye(3), self.tracker)

    def test_report_degraded_even_with_valid_reference(self):
        result = process_decoded(iter(self.frames), self.stamps, np.eye(3), lambda *args:
                                 SimpleNamespace(status="planar", reason="degenerate",
                                                 candidate_tracks=40, inliers=35,
                                                 occupied_cells=9, tracking_fraction=.85,
                                                 inlier_fraction=.875))
        self.assertEqual(result["rejections"], {"planar:degenerate": 3})
        evidence = score_references(result["outcomes"], self.truth)
        self.assertEqual(evidence["reference_pairs_scored"], 0)
        self.assertEqual(evidence["reference_pairs_missing"], 0)
        self.assertIsNone(evidence["attitude_error_deg"]["median"])
