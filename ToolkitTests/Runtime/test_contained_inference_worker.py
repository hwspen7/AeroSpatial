from hashlib import sha256
from dataclasses import asdict
import json
import os
from pathlib import Path
import signal
import tempfile
from time import monotonic_ns
import unittest

import numpy as np

from aerospatial_tools.Perception.contained_inference_worker import (
    ContainedWorker, WorkerProtocolError,
)


from aerospatial_tools.Perception.inference_exchange import (
    open_input, open_output, open_result, write_input, write_output,
)


def deadline(seconds=5):
    return monotonic_ns()+int(seconds*1e9)


class ContainedInferenceWorkerTests(unittest.TestCase):
    def test_real_cpu_protocol_and_lifecycle(self):
        with tempfile.TemporaryDirectory() as directory:
            with ContainedWorker('test',Path(directory)) as worker:
                result=worker.request(b'cpu',deadline())
                self.assertEqual(result,sha256(b'cpu').digest())
                with self.assertRaises(ValueError):
                    worker.request(b'again',deadline())
            self.assertTrue(worker.reaped)

    def test_stopped_or_blocked_child_times_out_is_reaped_and_can_be_replaced(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(TimeoutError):
                with ContainedWorker('test',Path(directory)) as worker:
                    worker.ready(deadline())
                    if os.name=='posix':
                        os.kill(worker.pid,signal.SIGSTOP)
                    try:
                        worker.request(b'block',deadline(.2))
                    except TimeoutError:
                        self.assertTrue(worker._kill_sent)
                        self.assertIsNotNone(worker._reap_result)
                        raise
            self.assertTrue(worker.reaped)
            if os.name=='posix':
                with self.assertRaises(ProcessLookupError):
                    os.kill(worker.pid,0)
            with ContainedWorker('test',Path(directory)) as replacement:
                self.assertEqual(replacement.request(b'next',deadline()),sha256(b'next').digest())
            self.assertTrue(replacement.reaped)

    def test_cleanup_reaps_a_real_child_without_timed_process_polling(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory:
            worker = ContainedWorker('test', Path(directory))
            self.addCleanup(worker.cleanup)
            worker.ready(deadline())
            with patch.object(worker._process, 'wait', wraps=worker._process.wait) as reap:
                self.assertTrue(worker.cleanup())
                self.assertTrue(worker.reaped)
                reap.assert_called_once_with()
            if os.name == 'posix':
                with self.assertRaises(ProcessLookupError):
                    os.kill(worker.pid, 0)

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

    def test_invalid_target_deadline_and_child_results_are_not_published(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                ContainedWorker('os',Path(directory))
            for payload in (b'bad_result',b'failure'):
                with self.subTest(payload=payload), self.assertRaises(WorkerProtocolError):
                    with ContainedWorker('test',Path(directory)) as worker:
                        worker.request(payload,deadline())
                self.assertTrue(worker.reaped)
            with self.assertRaises(TimeoutError):
                with ContainedWorker('test',Path(directory)) as worker:
                    worker.request(b'expired',deadline(-1))
            self.assertTrue(worker.reaped)

    def test_real_worker_runs_verified_onnx_and_returns_pinned_array(self):
        from ToolkitTests.Integration.test_onnx_inference import tiny_relu_onnx
        from aerospatial_tools.model_catalog import ModelArtifact
        with tempfile.TemporaryDirectory() as directory:
            folder=Path(directory)
            raw=tiny_relu_onnx()
            (folder/'model.onnx').write_bytes(raw)
            image=np.array([[0,77],[131,255]],dtype=np.uint8)
            item=ModelArtifact('tiny-relu','1.0.0','onnx','model.onnx',
                               sha256(raw).hexdigest(),4096,5,3,4)
            generation='a8b7c6d5e4f3021100a8b7c6d5e4f302'
            request=dict(schema='aerospatial.inference-request/1',generation=generation,
                         image=write_input(folder,image),decoded=False,model=asdict(item),
                         runner=dict(channels=1,height=2,width=2,preference=['cpu'],
                                     host_workspace_bytes=1<<22,device_workspace_bytes=1<<22,
                                     max_output_elements=4,deadline_ms=3000),
                         authority=None)
            with ContainedWorker('onnx',folder) as worker:
                record=worker.request(json.dumps(request).encode(),deadline())
            response=json.loads(record)
            self.assertEqual(response['generation'],generation)
            self.assertEqual(response['dispatch']['backend'],'cpu')
            self.assertEqual(response['summary']['runtime'],'opencv-dnn-cpu')
            result,summary,receipt=open_result(folder,record,generation=generation,max_elements=4,
                                               preference=('cpu',),artifact=item)
            self.assertEqual(response['summary']['output_sha256'],sha256(result.tobytes()).hexdigest())
            np.testing.assert_allclose(result[0,0],image/255.,rtol=0,atol=1e-7)
            self.assertEqual(summary.output_sha256,response['summary']['output_sha256'])
            self.assertEqual(receipt.backend,'cpu')
            with self.assertRaises(ValueError):
                open_result(folder,record,generation='b'*32,max_elements=4,
                            preference=('cpu',),artifact=item)
            response['dispatch']['physical_qualification']=True
            with self.assertRaises(ValueError):
                open_result(folder,json.dumps(response).encode(),generation=generation,
                            max_elements=4,preference=('cpu',),artifact=item)
            (folder/'result.bin').unlink()
            from aerospatial_tools.process_memory import ResourceBudget
            shared=ResourceBudget(1<<23)
            request['authority']=shared.worker_scope()
            with shared.reserve('test parent admission',host_bytes=1<<22):
                with ContainedWorker('onnx',folder) as worker:
                    authoritative=worker.request(json.dumps(request).encode(),deadline())
                current,_,_=open_result(folder,authoritative,generation=generation,max_elements=4,
                                        preference=('cpu',),artifact=item)
                np.testing.assert_array_equal(current,result)
                self.assertEqual(shared.reserved_bytes,(1<<22,0))
            self.assertEqual(shared.reserved_bytes,(0,0))

    def test_authority_roundtrip_does_not_accept_altered_kernel_identity(self):
        from aerospatial_tools.process_memory import HardResourceLimitUnavailable, ResourceBudget
        budget=ResourceBudget(32<<20)
        declared=budget.worker_scope()
        child=ResourceBudget.from_worker_scope(json.loads(json.dumps(declared)))
        self.assertEqual(child.worker_scope(),declared)
        self.assertEqual(child.reserved_bytes,(0,0))
        for name in ('host_identity','device_identity'):
            with self.subTest(name=name), self.assertRaises(HardResourceLimitUnavailable):
                ResourceBudget.from_worker_scope(dict(declared,**{name:'0'*64}))


def handle_request(data):
    """A fixed test-only entry with real process behavior and CPU work."""
    if data==b'block':
        import threading
        threading.Event().wait(60)
    if data==b'bad_result':
        return {'not':'a byte frame'}
    if data==b'failure':
        raise SystemExit(27)
    return sha256(data).digest()


class InferenceExchangeTests(unittest.TestCase):
    def setUp(self):
        scope=tempfile.TemporaryDirectory()
        self.addCleanup(scope.cleanup)
        self.folder=Path(scope.name)

    def test_exact_noncontiguous_input_and_maximum_decoded_layout(self):
        for image in (np.arange(120,dtype=np.uint8).reshape(10,12)[:,::2],
                      np.zeros((4096,4096,3),dtype=np.uint8)):
            descriptor=write_input(self.folder,image)
            self.assertEqual(descriptor['sha256'],sha256(image.tobytes()).hexdigest())
            received=open_input(self.folder,descriptor)
            np.testing.assert_array_equal(received,image)
            (self.folder/'input.bin').unlink()

    def test_output_exact_digest_shape_type_and_limit(self):
        values=np.array([[[[0.1,0.2],[0.3,0.4]]]],dtype=np.float32)
        descriptor=write_output(self.folder,values,max_elements=4)
        reopened=open_output(self.folder,descriptor,max_elements=4)
        np.testing.assert_array_equal(reopened,values)
        self.assertTrue(reopened.flags.writeable)
        for changes in ({'shape':[5]}, {'shape':[True,4]}, {'sha256':'0'*64}, {'dtype':'object'},
                        {'path':'elsewhere.bin'}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                open_output(self.folder,dict(descriptor,**changes),max_elements=4)
        with self.assertRaises(ValueError):
            open_output(self.folder,descriptor,max_elements=3)
        (self.folder/'result.bin').write_bytes(b'\xff'*(values.nbytes+1))
        with self.assertRaises(ValueError):
            open_output(self.folder,descriptor,max_elements=4)

    def test_refuses_nonfinite_values_and_existing_exchange_files(self):
        with self.assertRaises(ValueError):
            write_output(self.folder,np.array([float('inf')],dtype=np.float32),max_elements=4)
        image=np.ones((2,2),dtype=np.uint8)
        descriptor=write_input(self.folder,image)
        with self.assertRaises(FileExistsError):
            write_input(self.folder,np.zeros_like(image))
        np.testing.assert_array_equal(open_input(self.folder,descriptor),image)
        (self.folder/'input.bin').write_bytes(b'\x00'*4)
        with self.assertRaises(ValueError):
            open_input(self.folder,descriptor)
