"""Offline anchor recovery must select one coherent sensor-only replay."""

from pathlib import Path
from unittest import TestCase
import runpy

import numpy as np


class StereoAnchorReplayTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runner = staticmethod(runpy.run_path(str(
            Path(__file__).resolve().parents[2] / 'Scripts/Validation/qualify-sequence-truth.py'
        ))['estimate_with_anchor_recovery'])

    def setUp(self):
        self.frontier = np.array([10, 20, 30])
        self.attempts = []

    def trajectory(self, indices, *, startup_error=None, recovery=True, key=1):
        selected = self.frontier[indices]
        return (self.frontier, selected, np.full((len(selected), 4, 4), key),
                None, startup_error, [(1, 'loss')], {'passed': recovery}, {})

    def test_retry_uses_original_frontier_and_one_pose_history(self):
        primary = self.trajectory([0, 2], key=1)
        recovered = self.trajectory([0, 1, 2], key=2)
        def attempt(*, preserve_metric_anchor):
            self.attempts.append(preserve_metric_anchor)
            return recovered if preserve_metric_anchor else primary
        self.assertIs(self.runner(attempt), recovered)
        self.assertEqual(self.attempts, [False, True])

    def test_completed_or_invalid_primary_is_not_replayed(self):
        cases = [self.trajectory([0, 1, 2]),
                 self.trajectory([0], startup_error='invalid input'),
                 self.trajectory([0, 2], recovery=False)]
        for primary in cases:
            with self.subTest(primary=primary):
                def attempt(*, preserve_metric_anchor):
                    self.assertFalse(preserve_metric_anchor)
                    return primary
                self.assertIs(self.runner(attempt), primary)

    def test_unqualified_retry_cannot_replace_the_primary(self):
        primary = self.trajectory([0, 2])
        wrong_frontier = list(self.trajectory([0, 1, 2], key=2))
        wrong_frontier[0] = np.array([10, 21, 30])
        for alternate in (self.trajectory([0, 1], key=2),
                          self.trajectory([0, 1, 2], recovery=False, key=2),
                          self.trajectory([0, 1, 2], startup_error='invalid input', key=2),
                          tuple(wrong_frontier)):
            with self.subTest(alternate=alternate):
                def attempt(*, preserve_metric_anchor):
                    return alternate if preserve_metric_anchor else primary
                self.assertIs(self.runner(attempt), primary)
