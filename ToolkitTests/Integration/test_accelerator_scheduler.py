"""Real CPU inference and fail-closed heterogeneous execution policy."""
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest

import numpy as np
from ToolkitTests.Integration.test_onnx_inference import tiny_relu_onnx
from aerospatial_tools.accelerator_scheduler import ScheduledONNXRunner
from aerospatial_tools.model_catalog import ModelArtifact, ModelCatalog


class AcceleratorSchedulerTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path=Path(folder.name)/'relu.onnx'
        path.write_bytes(tiny_relu_onnx())
        self.catalog=ModelCatalog(path.parent)
        self.model=ModelArtifact('tiny-relu','1.0.0','onnx',path.name,
                                 sha256(path.read_bytes()).hexdigest(),4096,5,3,4)
        self.catalog.add(self.model)
        self.data=np.array([[0,77],[131,255]],dtype=np.uint8)

    def runner(self, **options):
        return ScheduledONNXRunner(self.catalog,self.model,channels=1,height=2,width=2,**options)

    def test_real_cpu_forward_with_exact_model_and_conditional_fallback(self):
        runner=self.runner(preference=('npu','gpu','cpu'),device_workspace_bytes=1)
        actual,summary=runner.infer(self.data)
        np.testing.assert_allclose(actual[0,0],self.data/255.,rtol=0,atol=1e-7)
        self.assertEqual(summary.runtime,'opencv-dnn-cpu')
        self.assertEqual(summary.output_sha256,sha256(actual.tobytes()).hexdigest())
        self.assertEqual(runner.last_dispatch.backend,'cpu')
        self.assertEqual(runner.last_dispatch.unavailable,('npu','gpu'))
        self.assertFalse(runner.last_dispatch.physical_qualification)

    def test_strict_unavailable_npu_does_not_publish_cpu_results(self):
        runner=self.runner(preference=('npu',),device_workspace_bytes=1)
        with self.assertRaisesRegex(RuntimeError,'no compatible'):
            runner.infer(self.data)
        self.assertIsNone(runner.last_dispatch)

    def test_unbudgeted_host_still_refuses_npu_and_cpu_fallback_runs_real_model(self):
        # A large enough declared workspace used to permit loading the QNN
        # provider when no ResourceBudget was supplied.
        strict=self.runner(preference=('npu',),device_workspace_bytes=4 << 20)
        with self.assertRaisesRegex(RuntimeError,'NPU allocation authority unavailable'):
            strict.infer(self.data)
        self.assertIsNone(strict.last_dispatch)
        automatic=self.runner(preference=('npu','cpu'),device_workspace_bytes=4 << 20)
        values,receipt=automatic.infer(self.data)
        self.assertEqual(automatic.last_dispatch.unavailable,('npu',))
        self.assertEqual(receipt.runtime,'opencv-dnn-cpu')
        np.testing.assert_allclose(values[0,0],self.data/255.,rtol=0,atol=1e-7)

    def test_resource_ceiling_wrong_input_and_changed_artifact_fail_closed(self):
        with self.assertRaisesRegex(MemoryError,'workspace'):
            self.runner(preference=('cpu',),host_workspace_bytes=1024).infer(self.data)
        runner=self.runner(preference=('cpu',))
        with self.assertRaises(ValueError):
            runner.infer(self.data.astype(np.float32))
        self.assertIsNone(runner.last_dispatch)
        runner.infer(self.data)
        self.catalog._file(self.model).write_bytes(b'different')
        with self.assertRaisesRegex(ValueError,'changed'):
            runner.infer(self.data)
        self.assertIsNone(runner.last_dispatch)

    def test_sub_tick_deadline_does_not_start_io_with_coarse_worker_clock(self):
        from unittest.mock import patch
        from aerospatial_tools import accelerator_scheduler as scheduler
        runner = self.runner(preference=("cpu",), deadline_ms=.001)
        with patch.object(scheduler, "monotonic_ns", return_value=0), \
                patch.object(scheduler, "perf_counter_ns", side_effect=(0, 10_000), create=True), \
                patch.object(scheduler, "Thread") as admission:
            with self.assertRaisesRegex(TimeoutError, "observed deadline"):
                runner.infer(self.data)
            admission.assert_not_called()
        self.assertIsNone(runner.last_dispatch)

    def test_distinct_profiles_and_preferences_are_rejected(self):
        from aerospatial_tools.accelerator_scheduler import require_provider_profile
        with self.assertRaises(ValueError):
            self.runner(preference=('cpu','cpu'))
        def event(provider):
            return {'cat':'Node','ph':'X','name':'Relu_kernel_time','args':{'provider':provider}}
        self.assertEqual(require_provider_profile([event('CUDAExecutionProvider')],'CUDAExecutionProvider'),1)
        for events in ([],[event('CPUExecutionProvider')],
                      [event('CUDAExecutionProvider'),event('CPUExecutionProvider')]):
            with self.assertRaisesRegex(RuntimeError,'placement'):
                require_provider_profile(events,'CUDAExecutionProvider')

    def test_deadline_rejects_before_publication_and_reuse_has_no_stale_receipt(self):
        runner=self.runner(preference=('cpu',),deadline_ms=.001)
        for _ in range(2):
            with self.assertRaisesRegex(TimeoutError,'observed deadline'):
                runner.infer(self.data)
            self.assertIsNone(runner.last_dispatch)

    def test_scheduled_paths_share_the_real_decoder_budget_and_retry(self):
        import cv2
        from aerospatial_tools.process_memory import ResourceBudget, ResourceBudgetExceeded
        from aerospatial_tools.video_source import VideoFileSource

        video=self.catalog.root/'shared.avi'
        writer=cv2.VideoWriter(str(video),cv2.VideoWriter_fourcc(*'MJPG'),10,(96,64))
        self.assertTrue(writer.isOpened(),'production MJPEG writer is required')
        try:
            writer.write(np.full((64,96,3),65,dtype=np.uint8))
        finally:
            writer.release()
        budget=ResourceBudget(16 << 20)
        runner=self.runner(preference=('cpu',),host_workspace_bytes=12 << 20,resource_budget=budget)
        reference,summary=runner.infer(self.data)
        frames=VideoFileSource(video,resource_budget=budget,resource_workspace_bytes=8 << 20).frames()
        try:
            frame=next(frames)
            self.assertEqual(budget.reserved_bytes,(8 << 20,0))
            for call,image in ((runner.infer,self.data),(runner.infer_video_frame,frame.image)):
                with self.assertRaises(ResourceBudgetExceeded):
                    call(image)
                self.assertIsNone(runner.last_dispatch)
                self.assertEqual(budget.reserved_bytes,(8 << 20,0))
        finally:
            frames.close()
        actual,retried=runner.infer(self.data)
        np.testing.assert_array_equal(reference,actual)
        self.assertEqual(summary.output_sha256,retried.output_sha256)
        decoded,decoded_report=runner.infer_video_frame(frame.image)
        self.assertEqual(decoded_report.runtime,'opencv-dnn-cpu')
        # MJPEG is lossy; check the real decoded pixels, not the encoder's
        # original input. This fixture is a spatially constant neutral gray.
        pixel=frame.image[0,0]
        np.testing.assert_array_equal(frame.image,np.broadcast_to(pixel,frame.image.shape))
        level=int(cv2.cvtColor(pixel.reshape(1,1,3),cv2.COLOR_BGR2GRAY)[0,0])
        np.testing.assert_allclose(decoded[0,0],np.full((2,2),level/255),rtol=0,atol=1e-7)
        self.assertEqual(budget.reserved_bytes,(0,0))

    def test_shared_acceleration_refuses_unverified_device_authority(self):
        from aerospatial_tools.process_memory import ResourceBudget
        budget=ResourceBudget(32 << 20,maximum_device_workspace_bytes=8 << 20,
                              maximum_device_observed_bytes=16 << 20)
        options=dict(host_workspace_bytes=12 << 20,device_workspace_bytes=8 << 20,resource_budget=budget)
        strict=self.runner(preference=('gpu','npu'),**options)
        with self.assertRaisesRegex(RuntimeError,'no compatible admitted backend: gpu, npu'):
            strict.infer(self.data)
        self.assertIsNone(strict.last_dispatch)
        permissive=self.runner(preference=('gpu','npu','cpu'),**options)
        actual,_=permissive.infer(self.data)
        np.testing.assert_allclose(actual[0,0],self.data/255.,rtol=0,atol=1e-7)
        self.assertEqual(permissive.last_dispatch.unavailable,('gpu','npu'))
        self.assertEqual(budget.reserved_bytes,(0,0))

    def test_shared_timeout_and_invalid_input_release_the_full_reservation(self):
        from aerospatial_tools.process_memory import ResourceBudget
        budget=ResourceBudget(12 << 20)
        runner=self.runner(preference=('cpu',),deadline_ms=.001,host_workspace_bytes=12 << 20,
                           resource_budget=budget)
        with self.assertRaisesRegex(TimeoutError,'observed deadline'):
            runner.infer(self.data)
        self.assertIsNone(runner.last_dispatch)
        self.assertEqual(budget.reserved_bytes,(0,0))
        valid=self.runner(preference=('cpu',),host_workspace_bytes=12 << 20,resource_budget=budget)
        valid.infer(self.data)
        with self.assertRaisesRegex(ValueError,'invalid decoded BGR frame'):
            valid.infer_video_frame(self.data)
        self.assertIsNone(valid.last_dispatch)
        self.assertEqual(budget.reserved_bytes,(0,0))

    def test_live_scheduler_terminates_unresponsive_child_without_publishing(self):
        import os
        import signal
        import time
        from concurrent.futures import ThreadPoolExecutor
        from aerospatial_tools.process_memory import ResourceBudget
        budget=ResourceBudget(12 << 20)
        runner=self.runner(preference=('cpu',),host_workspace_bytes=12 << 20,
                           resource_budget=budget,deadline_ms=1500)
        expected=runner.infer(self.data)[0]
        if os.name=='posix':
            import psutil
            from unittest.mock import patch
            from aerospatial_tools.Perception.contained_inference_worker import ContainedWorker
            real_request=ContainedWorker.request
            real_cleanup=ContainedWorker.cleanup
            stopped=[]
            presented_cleanup_delay=[]
            observed_pending_group=[]
            signalled=[]
            real_killpg=os.killpg

            def transient_group_presence(pid,sig):
                if sig==signal.SIGKILL and pid in stopped:
                    signalled.append(pid)
                if sig==0 and pid in stopped and len(observed_pending_group)<2:
                    # Emulate a transient group-exit observation after the
                    # actual leader has exited/reaped; subsequent queries
                    # use the native kernel.
                    observed_pending_group.append(pid)
                    return None
                return real_killpg(pid,sig)

            def stop_at_request_barrier(worker,payload,deadline_ns):
                # The real child is ready but cannot compute before receiving
                # the real request. Stop it at this barrier rather than racing
                # a small CPU inference from a process-list polling loop.
                worker.ready(deadline_ns)
                child=psutil.Process(worker.pid)
                os.kill(child.pid,signal.SIGSTOP)
                ready_by=min(time.monotonic()+1.,deadline_ns/1e9)
                while child.status()!=psutil.STATUS_STOPPED and time.monotonic()<ready_by:
                    time.sleep(.001)
                self.assertEqual(child.status(),psutil.STATUS_STOPPED)
                stopped.append(child.pid)
                return real_request(worker,payload,deadline_ns)

            def cleanup_with_delayed_reap(worker,*args,**kwargs):
                # Reproduce a scheduled-out supervisor on the exact real
                # stopped worker. The original 50 ms watchdog lead cannot
                # finish this legitimate cleanup inside the public wait.
                if worker.pid in stopped and worker.pid not in presented_cleanup_delay:
                    self.assertIn(worker.pid,signalled,
                                  "timeout must signal the child before deferred cleanup")
                    presented_cleanup_delay.append(worker.pid)
                    time.sleep(.075)
                return real_cleanup(worker,*args,**kwargs)

            with patch.object(ContainedWorker,'request',stop_at_request_barrier), \
                    patch.object(ContainedWorker,'cleanup',cleanup_with_delayed_reap), \
                    patch.object(os,'killpg',transient_group_presence):
                with ThreadPoolExecutor(max_workers=1) as executor:
                    underway=executor.submit(runner.infer,self.data)
                    with self.assertRaises(TimeoutError) as outcome:
                        underway.result(timeout=4)
            self.assertEqual(len(stopped),1,'exactly one real inference worker must stop')
            self.assertEqual(presented_cleanup_delay,stopped)
            self.assertEqual(observed_pending_group,stopped*2)
            self.assertIsNone(runner.last_dispatch)
            self.assertEqual(budget.reserved_bytes,(0,0),str(outcome.exception))
            with self.assertRaises(ProcessLookupError):
                os.kill(stopped[0],0)
        # Windows runs the actual blocking process test through its Job
        # Object in the containment suite; qualify real inference here too.
        result,_=runner.infer(self.data)
        np.testing.assert_array_equal(result,expected)
        self.assertEqual(budget.reserved_bytes,(0,0))

    def test_real_decoded_video_flows_through_scheduler(self):
        import cv2
        from aerospatial_tools.evidence_pipeline import EvidencePipelineConfig,index_video_evidence
        from aerospatial_tools.process_memory import ResourceBudget, ResourceBudgetExceeded
        video=self.catalog.root/'scene.avi'
        writer=cv2.VideoWriter(str(video),cv2.VideoWriter_fourcc(*'MJPG'),20,(192,160))
        self.assertTrue(writer.isOpened(),'production MJPEG writer is required')
        rng=np.random.default_rng(501)
        try:
            for _ in range(12):
                writer.write(rng.integers(0,255,(160,192,3),dtype=np.uint8))
        finally:
            writer.release()
        database=self.catalog.root/'evidence.sqlite3'
        budget=ResourceBudget(21 << 20)
        runner=self.runner(preference=('cpu',),host_workspace_bytes=12 << 20,resource_budget=budget)
        def process(session,decoder):
            return index_video_evidence(video,video,database,session=session,place_label='lab',
                                        calibration_id='unverified',
                                        config=EvidencePipelineConfig(reference_limit=3,stride=2),
                                        model_runner=runner,resource_budget=budget,
                                        decode_workspace_bytes=decoder,index_workspace_bytes=1 << 20)
        with self.assertRaises(ResourceBudgetExceeded):
            process('denied',9 << 20)
        self.assertEqual(budget.reserved_bytes,(0,0))
        from aerospatial_tools.spatial_evidence import SpatialEvidenceStore
        with SpatialEvidenceStore(database) as store:
            self.assertEqual(store.query(session='denied'),[])
        report=process('capture',8 << 20)
        self.assertGreater(report['model_inferences'],0)
        self.assertGreaterEqual(report['matched_keyframes'],2)
        self.assertEqual(len(report['model_output_chain_sha256']),64)
        self.assertEqual(runner.last_dispatch.backend,'cpu')
        self.assertEqual(budget.reserved_bytes,(0,0))
        from dataclasses import replace
        import sqlite3
        with SpatialEvidenceStore(database) as store:
            observations=store.query(session='capture')
            late=observations[1]
            store.add(replace(late,identifier=f'conflict-{late.frame_index}',session='conflict'))
            before=store.query()
        with self.assertRaises(sqlite3.IntegrityError):
            process('conflict',8 << 20)
        with SpatialEvidenceStore(database) as store:
            self.assertEqual(store.query(),before)
        self.assertEqual(budget.reserved_bytes,(0,0))
