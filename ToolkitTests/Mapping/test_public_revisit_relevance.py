import unittest

import numpy as np

from aerospatial_tools.VisualQualification.public_revisit import sample_frontier, score_references


class PublicRevisitRelevanceTests(unittest.TestCase):
    def test_sample_frontier_is_nearest_without_changing_original_index(self):
        stamps = np.arange(45, dtype=np.int64) * 50_000_000
        self.assertEqual(sample_frontier(stamps).tolist(), [0, 20, 40])
        self.assertEqual(sample_frontier(np.delete(stamps, 20)).tolist(), [0, 39])

    def test_classify_after_estimation_availability_and_false_loops_separately(self):
        second = 1_000_000_000
        stamps = [0, 20 * second, 40 * second, 60 * second, 80 * second]
        poses = np.repeat(np.eye(4)[None], 5, axis=0)
        poses[1, 0, 3] = 0.10
        poses[2, 0, 3] = 1.00
        poses[3, 0, 3] = 0.23
        poses[4] = np.nan
        decisions = [
            dict(query=1, old=0, trace="first"),
            dict(query=2, old=0, trace="second"),
            dict(query=3, old=None, trace=None),
            dict(query=4, old=0, trace="missing"),
        ]
        result = score_references(stamps, poses, decisions)
        self.assertEqual(result["reference_eligible_positive_queries"], 2)
        self.assertEqual(result["accepted_true"], 1)
        self.assertEqual(result["accepted_false"], 1)
        self.assertEqual(result["accepted_missing_reference"], 1)
        self.assertEqual(result["recall"], .5)
        self.assertEqual(result["false_share_of_labelled_acceptances"], .5)
        self.assertEqual(result["false_positive_rate_negative_only_queries"], 1.)

    def test_unknown_indiscrete_and_unscorable_are_not_negative(self):
        stamps = [0, 30_000_000_000, 60_000_000_000]
        poses = np.repeat(np.eye(4)[None], 3, axis=0)
        poses[1, 0, 3] = .30
        poses[2] = np.nan
        result = score_references(stamps, poses, [
            dict(query=1, old=0, trace="indeterminate"),
            dict(query=2, old=1, trace="missing"),
        ])
        self.assertEqual(result["accepted_indeterminate"], 1)
        self.assertEqual(result["accepted_missing_reference"], 1)
        self.assertEqual(result["accepted_false"], 0)
        self.assertIsNone(result["false_share_of_labelled_acceptances"])
