"""Deterministic regression coverage for delayed Windows Job Object accounting."""

import unittest

from aerospatial_tools.Perception.contained_inference_worker import ContainedWorker


class WindowsJobCleanupTests(unittest.TestCase):
    def test_job_accounting_lag_is_verified_within_cleanup_grace(self):
        from unittest.mock import Mock, patch
        from aerospatial_tools.Perception import contained_inference_worker as module

        worker = ContainedWorker.__new__(ContainedWorker)
        worker._process = Mock()
        worker._reaped = True
        worker._reap_result = None
        worker._kill_sent = False
        job = worker._job = Mock()
        job.active.side_effect = (1, 1, 0)
        elapsed = 0

        def advance(seconds):
            nonlocal elapsed
            elapsed += round(seconds * 1e9)

        with patch.object(module, 'perf_counter_ns', side_effect=lambda: elapsed, create=True), \
                patch.object(module, 'sleep', side_effect=advance, create=True), \
                patch.object(module.os, 'killpg', side_effect=ProcessLookupError, create=True):
            self.assertTrue(worker.cleanup())
        self.assertGreater(elapsed, 0)
        self.assertLess(elapsed, 200_000_000)
        self.assertEqual(job.active.call_count, 3)
        job.terminate.assert_called_once_with()
        job.close.assert_called_once_with()
        self.assertIsNone(worker._job)
        worker._process.stdin.close.assert_called_once_with()
        worker._process.stdout.close.assert_called_once_with()

    def test_job_cleanup_preserves_pending_resources_at_shared_grace_cutoff(self):
        from unittest.mock import Mock, patch
        from aerospatial_tools.Perception import contained_inference_worker as module

        worker = ContainedWorker.__new__(ContainedWorker)
        worker._process = Mock()
        worker._reaped = False
        worker._kill_sent = True
        worker._reap_result = Mock()
        job = worker._job = Mock()
        job.active.return_value = 1
        elapsed = 0

        def advance(seconds):
            nonlocal elapsed
            elapsed += round(seconds * 1e9)

        def reap(*, timeout):
            self.assertGreaterEqual(timeout, .15)
            self.assertLessEqual(timeout, .2)
            advance(.15)
            return True, 0

        worker._reap_result.get.side_effect = reap
        with patch.object(module, 'perf_counter_ns', side_effect=lambda: elapsed, create=True), \
                patch.object(module, 'sleep', side_effect=advance, create=True), \
                patch.object(module.os, 'killpg', side_effect=ProcessLookupError, create=True):
            self.assertFalse(worker.cleanup())
            self.assertTrue(worker.reaped)
            self.assertEqual(elapsed, 200_000_000)
            self.assertIs(worker._job, job)
            job.terminate.assert_called_once_with()
            job.close.assert_not_called()
            worker._process.stdin.close.assert_not_called()
            worker._process.stdout.close.assert_not_called()
            # A subsequent independent observation may release the reservation.
            job.active.return_value = 0
            self.assertTrue(worker.cleanup())
        self.assertIsNone(worker._job)
        job.close.assert_called_once_with()
