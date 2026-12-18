"""Real CPU inference and fail-closed heterogeneous execution policy."""
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest

import numpy as np
from ToolkitTests.Integration.test_p3_onnx_inference import tiny_relu_onnx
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

    def test_real_decoded_video_flows_through_scheduler(self):
        import cv2
        from aerospatial_tools.evidence_pipeline import EvidencePipelineConfig,index_video_evidence
        video=self.catalog.root/'scene.avi'
        writer=cv2.VideoWriter(str(video),cv2.VideoWriter_fourcc(*'MJPG'),20,(192,160))
        self.assertTrue(writer.isOpened(),'production MJPEG writer is required')
        rng=np.random.default_rng(501)
        try:
            for _ in range(12):
                writer.write(rng.integers(0,255,(160,192,3),dtype=np.uint8))
        finally:
            writer.release()
        runner=self.runner(preference=('cpu',))
        report=index_video_evidence(video,video,self.catalog.root/'evidence.sqlite3',
                                    session='capture',place_label='lab',calibration_id='unverified',
                                    config=EvidencePipelineConfig(reference_limit=3,stride=2),model_runner=runner)
        self.assertGreater(report['model_inferences'],0)
        self.assertEqual(len(report['model_output_chain_sha256']),64)
        self.assertEqual(runner.last_dispatch.backend,'cpu')
