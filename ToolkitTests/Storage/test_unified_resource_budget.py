"""Strict real-process and cross-workload admission checks."""
import mmap
import subprocess
import sys
from threading import Event, Thread
import unittest

from aerospatial_tools.process_memory import (
    ResourceBudget, ResourceBudgetExceeded, HardResourceLimitUnavailable,
    current_rss_bytes,
)


class UnifiedBudgetTests(unittest.TestCase):
    def test_concurrent_reservations_denied_released_and_retried(self):
        budget = ResourceBudget(64 << 20, maximum_rss_bytes=current_rss_bytes() + (72 << 20))
        ready, finish = Event(), Event()
        errors = []
        def allocate():
            try:
                with budget.reserve('decode', host_bytes=36 << 20):
                    with mmap.mmap(-1, 24 << 20) as pages:
                        for index in range(0, len(pages), mmap.PAGESIZE):
                            pages[index] = 1
                        ready.set()
                        if not finish.wait(10):
                            raise TimeoutError('test did not release decode')
            except BaseException as exc:
                errors.append(exc)
                ready.set()
        thread = Thread(target=allocate)
        thread.start()
        try:
            self.assertTrue(ready.wait(10))
            self.assertEqual(budget.reserved_bytes, (36 << 20, 0))
            for lane in ('inference', 'mapping', 'camera'):
                with self.assertRaises(ResourceBudgetExceeded), budget.reserve(lane, host_bytes=36 << 20):
                    self.fail('overcommitted operation executed')
        finally:
            finish.set()
            thread.join(10)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(budget.reserved_bytes, (0, 0))
        with self.assertRaisesRegex(RuntimeError, 'unavailable'), budget.reserve('inference', host_bytes=20 << 20):
            raise RuntimeError('unavailable')
        self.assertEqual(budget.reserved_bytes, (0, 0))
        with budget.reserve('mapping', host_bytes=55 << 20):
            self.assertEqual(budget.reserved_bytes, (55 << 20, 0))

    def test_absent_hard_authority_is_distinct_from_rss_measurement(self):
        with self.assertRaises(HardResourceLimitUnavailable):
            ResourceBudget(1, hard_address_space_bytes=1)

    def test_kernel_address_space_limit_refuses_real_overallocation(self):
        if not sys.platform.startswith('linux'):
            with self.assertRaises(HardResourceLimitUnavailable):
                ResourceBudget(1, hard_address_space_bytes=1)
            return
        script = '''
import mmap, resource
from aerospatial_tools.process_memory import ResourceBudget
cap=256*1024**2
resource.setrlimit(resource.RLIMIT_AS,(cap,cap))
budget=ResourceBudget(96*1024**2, hard_address_space_bytes=cap)
with budget.reserve('decode',host_bytes=64*1024**2):
    with mmap.mmap(-1,32*1024**2) as data:
        data[0]=1
try:
    mmap.mmap(-1,cap)
except (OSError,MemoryError):
    print('kernel-refused')
else:
    raise SystemExit('kernel did not refuse')
'''
        out=subprocess.run([sys.executable,'-c',script],capture_output=True,text=True,timeout=15,check=True)
        self.assertEqual(out.stdout.strip(),'kernel-refused')

    def test_real_decoder_blocks_other_operations_then_releases_for_retry(self):
        import io
        import json
        from pathlib import Path
        import cv2
        import numpy as np
        from ToolkitTests.Integration import test_p3_onnx_inference as onnx_fixtures
        from ToolkitTests.Spatial import test_p2_camera_checkpoint as camera_fixtures
        from aerospatial_tools.camera_stream import serve
        from aerospatial_tools.camera_checkpoint import CameraCheckpoint
        from aerospatial_tools.metric_slam import MetricMap
        from aerospatial_tools.onnx_inference import VerifiedONNXRunner
        from aerospatial_tools.video_source import VideoFileSource

        cv2.setNumThreads(1)
        for fixture_type in (onnx_fixtures.ONNXIntegrationTests,camera_fixtures.CameraCheckpointTests):
            fixture=fixture_type()
            self.addCleanup(fixture.doCleanups)
            fixture.setUp()
            if fixture_type is onnx_fixtures.ONNXIntegrationTests:
                onnx_fixture=fixture
            else:
                camera_fixture=fixture
        clip=Path(camera_fixture.root)/'shared.avi'
        writer=cv2.VideoWriter(str(clip),cv2.VideoWriter_fourcc(*'MJPG'),10,(96,64))
        self.assertTrue(writer.isOpened(),'real MJPEG writer is required')
        try:
            writer.write(np.full((64,96,3),65,dtype=np.uint8))
        finally:
            writer.release()
        budget=ResourceBudget(32 << 20)
        options=dict(resource_budget=budget,resource_workspace_bytes=20 << 20)
        source=VideoFileSource(clip,**options)
        runner=VerifiedONNXRunner(onnx_fixture.catalog,onnx_fixture.artifact,channels=1,width=2,height=2,**options)
        image=np.array([[0,64],[128,255]],dtype=np.uint8)
        reference=runner.infer(image)[1].output_sha256
        points={'a':(0,0,0),'b':(1,0,0),'c':(0,1,0),'d':(0,0,1)}
        output=io.StringIO()
        with MetricMap(':memory:','test',**options) as mapping, CameraCheckpoint(camera_fixture.state) as checkpoint:
            frames=source.frames()
            try:
                self.assertEqual(next(frames).index,0)
                with self.assertRaises(ResourceBudgetExceeded):
                    mapping.observe(1,points)
                with self.assertRaises(ResourceBudgetExceeded):
                    runner.infer(image)
                with self.assertRaises(ResourceBudgetExceeded):
                    serve(camera_fixture.initial,camera_fixture.root,io.StringIO('one.npz\n'),output,
                          checkpoint=checkpoint,**options)
                self.assertIsNone(checkpoint.load_versioned())
                self.assertEqual(mapping.db.execute('SELECT count(*) FROM metric_poses').fetchone(),(0,))
                self.assertEqual(output.getvalue(),'')
            finally:
                frames.close()
            self.assertEqual(budget.reserved_bytes,(0,0))
            mapping.observe(1,points)
            self.assertEqual(mapping.db.execute('SELECT count(*) FROM metric_poses').fetchone(),(1,))
            self.assertEqual(runner.infer(image)[1].output_sha256,reference)
            serve(camera_fixture.initial,camera_fixture.root,io.StringIO('one.npz\n'),output,
                  checkpoint=checkpoint,**options)
            self.assertEqual(json.loads(output.getvalue())['status'],'accepted')
            self.assertEqual(checkpoint.load_versioned()[0],1)
            self.assertEqual(budget.reserved_bytes,(0,0))

    def test_cuda_observation_uses_separate_ceiling_and_preserves_cpu_fallback(self):
        import numpy as np
        from aerospatial_tools.geometry_dispatch import (
            AcceleratorBudgetViolation, AcceleratorUnavailable, CUDADeviceSnapshot, CUDAResidencyBudget,
            dispatch_transform,
        )
        policy=ResourceBudget(1024,maximum_device_workspace_bytes=512,maximum_device_observed_bytes=1024)
        energy=CUDAResidencyBudget(policy.maximum_device_observed_bytes)
        before=CUDADeviceSnapshot('GPU-12345678-1234-1234-1234-123456789012',1792,2048)
        self.assertIsNone(energy.preflight(before,512))
        self.assertEqual(energy.preflight(before,769),'cuda-observed-residency-budget')
        self.assertEqual(energy.confirm(before,before),256)
        with self.assertRaises(AcceleratorBudgetViolation):
            energy.confirm(before,CUDADeviceSnapshot(before.uuid,768,2048))
        with policy.reserve('geometry',host_bytes=768):
            with self.assertRaises(ResourceBudgetExceeded), policy.reserve('device',host_bytes=0,device_bytes=512):
                self.fail('aggregate cap ignored')
        policy=ResourceBudget(1024)
        opts=dict(resource_budget=policy,resource_workspace_bytes=100,minimum_cuda_points=1)
        points=np.array([[1,2,3]],dtype=np.float64)
        result=dispatch_transform(points,np.eye(3),np.zeros(3),**opts)
        self.assertEqual(result.backend,'cpu')
        np.testing.assert_array_equal(result.points,points)
        with self.assertRaisesRegex(AcceleratorUnavailable,'device memory'):
            dispatch_transform(points,np.eye(3),np.zeros(3),preference='cuda',**opts)
        self.assertEqual(policy.reserved_bytes,(0,0))

    def test_background_solver_keeps_admission_until_collection(self):
        from aerospatial_tools.metric_slam import MetricMap
        points={'a':(0,0,0),'b':(1,0,0),'c':(0,1,0),'d':(0,0,1)}
        budget=ResourceBudget(48 << 20)
        with MetricMap(':memory:','test',loop_interval=1,max_frames=100,
                       resource_budget=budget,resource_workspace_bytes=20 << 20) as mapping:
            mapping.observe(1,points)
            self.assertEqual(budget.reserved_bytes,(20 << 20,0))
            with self.assertRaises(ResourceBudgetExceeded),budget.reserve('decode',host_bytes=32 << 20):
                self.fail('optimizer reservation vanished before collection')
            mapping.flush()
            self.assertEqual(budget.reserved_bytes,(0,0))
            mapping.observe(2,points)
            mapping.flush()
            self.assertEqual(mapping.db.execute('SELECT count(*) FROM metric_poses').fetchone(),(2,))
        self.assertEqual(budget.reserved_bytes,(0,0))
