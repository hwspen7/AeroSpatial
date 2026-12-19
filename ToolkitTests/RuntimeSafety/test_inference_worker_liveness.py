"""A provably suspended owned child must not spend its whole execution window."""

import os
from pathlib import Path
from queue import SimpleQueue
import signal
from tempfile import TemporaryDirectory
from time import monotonic_ns
from unittest import TestCase
from unittest.mock import patch

from aerospatial_tools.Perception import contained_inference_worker as worker_module


class InferenceWorkerLivenessTests(TestCase):
    def test_reported_stop_uses_the_existing_early_termination_path(self):
        with TemporaryDirectory() as directory:
            worker = worker_module.ContainedWorker('test', Path(directory))
            with self.assertRaisesRegex(TimeoutError, 'externally stopped'):
                with worker:
                    worker.ready(monotonic_ns() + 3_000_000_000)
                    real_thread = worker_module._thread

                    def stall_transport(fn):
                        return SimpleQueue() if fn.__name__ in ('send', 'receive') else real_thread(fn)

                    with patch.object(worker, '_stop_probe', create=True,
                                      return_value=lambda: True), patch.object(
                                          worker_module, '_thread', side_effect=stall_transport):
                        worker.request(b'block', monotonic_ns() + 1_000_000_000)
            self.assertTrue(worker.reaped)

    def test_kernel_suspended_child_is_reaped_and_never_publishes(self):
        with TemporaryDirectory() as directory:
            worker = worker_module.ContainedWorker('test', Path(directory))
            worker.ready(monotonic_ns() + 5_000_000_000)
            expected = 'externally stopped' if os.name == 'posix' else 'deadline expired'
            with self.assertRaisesRegex(TimeoutError, expected):
                with worker:
                    if os.name == 'posix':
                        os.kill(worker.pid, signal.SIGSTOP)
                    worker.request(b'block', monotonic_ns() + (1_000_000_000 if os.name == 'posix'
                                                                else 200_000_000))
            self.assertTrue(worker.reaped)
            if os.name == 'posix':
                with self.assertRaises(ProcessLookupError):
                    os.kill(worker.pid, 0)

    def test_unobservable_child_state_preserves_original_transport_deadline(self):
        with TemporaryDirectory() as directory:
            worker = worker_module.ContainedWorker('test', Path(directory))
            with self.assertRaisesRegex(TimeoutError, 'deadline expired'):
                with worker:
                    worker.ready(monotonic_ns() + 5_000_000_000)
                    with patch.object(worker, '_stop_probe', return_value=lambda: False,
                                      create=True):
                        worker.request(b'block', monotonic_ns() + 200_000_000)
            self.assertTrue(worker.reaped)
