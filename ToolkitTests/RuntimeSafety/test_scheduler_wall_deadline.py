"""End-to-end expiry at host I/O, request staging, execution and cleanup."""
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
import unittest
from unittest.mock import patch

import numpy as np

from aerospatial_tools.Perception import accelerator_scheduler as scheduler
from aerospatial_tools.Perception.contained_inference_worker import ContainedWorker
from aerospatial_tools.process_memory import ResourceBudget
from ToolkitTests.Integration.test_onnx_inference import tiny_relu_onnx
from aerospatial_tools.model_catalog import ModelArtifact, ModelCatalog
from hashlib import sha256


class SchedulerWallDeadlineTests(unittest.TestCase):
    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.model_path = self.root / 'trusted.onnx'
        model = tiny_relu_onnx()
        self.model_path.write_bytes(model)
        self.artifact = ModelArtifact('relu-test', '1.0.0', 'onnx', self.model_path.name,
                                      sha256(model).hexdigest(), 4096, 5, 3, 4)
        self.catalog = ModelCatalog(self.root)
        self.catalog.add(self.artifact)
        self.image = np.arange(4, dtype=np.uint8).reshape(2, 2)
        self.budget = ResourceBudget(12 << 20)
        self.runner = scheduler.ScheduledONNXRunner(
            self.catalog, self.artifact, channels=1, width=2, height=2, preference=('cpu',),
            host_workspace_bytes=12 << 20, resource_budget=self.budget, deadline_ms=1200)

    def good(self):
        result, summary = self.runner.infer(self.image)
        np.testing.assert_allclose(result[0, 0], self.image / 255, atol=1e-7)
        self.assertEqual(self.runner.last_dispatch.backend, 'cpu')
        self.assertEqual(self.runner.last_dispatch.elapsed_ns, summary.elapsed_ns)
        self.assertEqual(self.budget.reserved_bytes, (0, 0))

    def run_fault(self, entered, release, arm=lambda: None):
        self.good()
        arm()
        with ThreadPoolExecutor(max_workers=1) as executor:
            start = monotonic()
            future = executor.submit(self.runner.infer, self.image)
            try:
                self.assertTrue(entered.wait(.95), 'the injected boundary must be reached before expiry')
                # FutureTimeout is the same type as a workload TimeoutError
                # on some Python versions. Require the future itself to be done.
                try:
                    future.result(timeout=1.55 - (monotonic() - start))
                except FutureTimeout as timeout:
                    self.assertTrue(future.done(), 'the public API failed to return before test guard')
                    self.assertRegex(str(timeout), 'deadline')
                else:
                    self.fail('blocked work was published')
                elapsed = monotonic() - start
                self.assertLess(elapsed, 1.55)
                self.assertGreaterEqual(elapsed, 1.05)
                self.assertIsNone(self.runner.last_dispatch)
                self.assertEqual(self.budget.reserved_bytes, (12 << 20, 0))
                with self.assertRaisesRegex(TimeoutError, 'deadline'):
                    self.runner.infer(self.image)
                self.assertIsNone(self.runner.last_dispatch)
            finally:
                release.set()
        limit = monotonic() + 4
        while monotonic() < limit:
            with self.runner._lock:
                if self.runner._active is None:
                    break
            sleep(.01)
        with self.runner._lock:
            self.assertIsNone(self.runner._active)
        self.assertEqual(self.budget.reserved_bytes, (0, 0))
        self.assertIsNone(self.runner.last_dispatch)
        print(f'wall_expiry_seconds={elapsed:.4f}', flush=True)

    def test_model_read_before_temporary_directory(self):
        real_open = Path.open
        entered, release = Event(), Event()
        blocked_reads = []
        armed = Event()
        real_worker = ContainedWorker.__init__

        class SlowRead:
            def __init__(self, file):
                self.file = file

            def __enter__(self):
                self.file.__enter__()
                return self

            def __exit__(self, *args):
                return self.file.__exit__(*args)

            def read(self, size):
                entered.set()
                release.wait(8)
                return self.file.read(size)

        expected_model = self.model_path.resolve(strict=True)

        def fault(path, *args, **kwargs):
            file = real_open(path, *args, **kwargs)
            if armed.is_set() and not release.is_set() and path.resolve(strict=True) == expected_model:
                return SlowRead(file)
            return file

        def start(*args, **kwargs):
            # First warm-up really runs. A worker after a cancelled read
            # would demonstrate invalid continuation across the expiry.
            blocked_reads.append(True)
            return real_worker(*args, **kwargs)

        with patch.object(Path, 'open', fault), patch.object(ContainedWorker, '__init__', start):
            self.run_fault(entered, release, armed.set)
            self.assertEqual(blocked_reads, [True])
        self.good()

    def test_staging_blocked_inside_private_directory(self):
        from aerospatial_tools.Perception import inference_exchange as exchange
        real_write = exchange.write_input
        entered, release = Event(), Event()
        folders = []

        def fault(folder, value):
            folders.append(folder)
            if len(folders) == 2:
                entered.set()
                release.wait(8)
            return real_write(folder, value)

        with patch.object(exchange, 'write_input', fault):
            self.run_fault(entered, release)
        self.assertEqual(len(folders), 2)
        self.assertTrue(all(not folder.exists() for folder in folders))
        self.good()

    def test_cleanup_includes_capsule_removal_and_never_publishes_late(self):
        entered, release = Event(), Event()
        folders = []

        class BlockCleanup(TemporaryDirectory):
            def __enter__(self):
                folder = super().__enter__()
                folders.append(Path(folder))
                self.block = len(folders) == 2
                return folder

            def __exit__(self, *args):
                if self.block:
                    entered.set()
                    release.wait(8)
                return super().__exit__(*args)

        with patch.object(scheduler, 'TemporaryDirectory', BlockCleanup):
            self.run_fault(entered, release)
        self.assertEqual(len(folders), 2)
        self.assertTrue(all(not folder.exists() for folder in folders))
        self.good()

    def test_staging_permission_error_never_publishes_and_can_retry(self):
        from aerospatial_tools.Perception import inference_exchange as exchange
        with patch.object(exchange, 'write_input', side_effect=PermissionError('write denied')):
            with self.assertRaisesRegex(PermissionError, 'write denied'):
                self.runner.infer(self.image)
        self.assertIsNone(self.runner.last_dispatch)
        self.assertEqual(self.budget.reserved_bytes, (0, 0))
        self.good()
