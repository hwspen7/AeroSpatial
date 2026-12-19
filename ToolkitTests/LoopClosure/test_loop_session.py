"""Exercise the host-facing receive path without trusting synthetic detections as truth."""

from contextlib import ExitStack
from time import perf_counter_ns
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from aerospatial_tools.Observation.consumer_camera import PassiveCameraEngine
from aerospatial_tools.Observation.consumer_fusion import ConsumerFusion
from aerospatial_tools.Observation.moving_mount import MovingMount


class PassiveLoopEntryTests(TestCase):
    def test_keyframe_cadence_quality_and_reconnect_without_metric_authority(self):
        start = 1_000_000_000
        step = 1_000_000_000
        mount = MovingMount(epoch=3, body_from_mount=np.eye(4),
                            mount_from_camera=np.eye(4), fixed=True)
        fusion = ConsumerFusion(start, epoch=3)
        image = np.random.default_rng(9).integers(0, 255, (128, 128), np.uint8)
        calibration = np.array([[140., 0., 64.], [0., 140., 64.], [0., 0., 1.]])
        recorder = SimpleNamespace(calls=[], resets=[])
        def observe(frame, **options):
            recorder.calls.append((frame, options))
            return SimpleNamespace(status="projective", reason="verified-projective",
                                   candidates=(), evidence=None)
        recorder.observe = observe
        recorder.reset = recorder.resets.append
        with patch("aerospatial_tools.Observation.consumer_camera.PlaceRecognizer", return_value=recorder):
            engine = PassiveCameraEngine(calibration, fusion, mount, np.eye(4),
                                         place_calibration_id="passive-test")
        first = engine.frame(image, start)
        self.assertEqual(first.place["status"], "projective")
        self.assertIsNone(first.visual_translation_m)
        self.assertFalse(first.hardware_exposure_verified)
        self.assertIsNone(engine.frame(image, start + step//2).place)
        self.assertEqual(engine.frame(image, start + step, deadline_ns=perf_counter_ns()-1).visual,
                         "timeout")
        self.assertEqual(len(recorder.calls), 1)
        second = engine.frame(image, start+step)
        self.assertEqual(second.place["status"], "projective")
        a, b = [c[0] for c in recorder.calls]
        self.assertEqual((a.sequence, b.sequence, a.epoch, b.epoch), (0, 1, 3, 3))
        self.assertEqual((a.depth_m, b.depth_m), (None, None))
        engine.disconnect(4, start+2*step)
        rebound = engine.frame(image, start+2*step)
        self.assertEqual(rebound.place["status"], "projective")
        self.assertEqual(recorder.resets, [4])
        self.assertEqual((recorder.calls[-1][0].sequence, recorder.calls[-1][0].epoch), (0, 4))

    def test_sealed_replay_reports_place_enrollment_without_inventing_exposure(self):
        from hashlib import sha256
        import io, json, tempfile
        from pathlib import Path
        from aerospatial_tools.Observation.consumer_recording import capture_manifest, qualify

        video = Path("Fixtures/h264-six-frames.264")
        identity = np.eye(4).tolist()
        config = dict(intrinsics=[[100,0,32],[0,100,32],[0,0,1]], world_from_camera=identity,
                      body_from_mount=identity, mount_from_camera=identity, fixed_mount=True,
                      first_receipt_ns=1_000_000_000, epoch=1, place_calibration_id="passive-test",
                      place_keyframe_interval_ns=100_000_000)
        callbacks = [dict(kind="frame",index=i,receipt_ns=1_000_000_000+i*100_000_000)
                     for i in range(6)]
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root/"calibration").write_text(json.dumps(config),encoding="utf-8")
            events, output = root/"events", root/"output"
            manifest = capture_manifest(io.StringIO("".join(json.dumps(x)+"\n" for x in callbacks)),
                                        events, video)
            self.assertEqual(manifest["video_sha256"],sha256(video.read_bytes()).hexdigest())
            report = qualify(root/"calibration", events, video, output, manifest)
            self.assertEqual(sum(report["place_dispositions"].values()),6)
            rows = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
            self.assertTrue(all(isinstance(row["place"]["reason"],str) and row["place"]["reason"] for row in rows))
            self.assertTrue(all(row["visual_translation_m"] is None and not row["hardware_exposure_verified"]
                               for row in rows))


class EmbeddedLoopSessionTests(TestCase):
    def test_map_refusal_does_not_enroll_place_and_exact_retry_succeeds(self):
        from aerospatial_tools.Tracking.loop_session import LoopMappingSession
        from aerospatial_tools.Tracking.global_loop import LoopFrame
        from aerospatial_tools.Mapping.pose_graph import RelativeEdge
        from aerospatial_tools.VisualFrontend.place_recognition import PlaceFrame
        import tempfile
        from pathlib import Path

        image = np.random.default_rng(5).integers(0, 255, (180, 240), np.uint8)
        k = np.array([[160., 0., 120.], [0., 160., 90.], [0., 0., 1.]])
        with tempfile.TemporaryDirectory() as work, ExitStack() as cleanup:
            session = LoopMappingSession(Path(work)/"global.sqlite", "shared-camera", "trusted-host")
            cleanup.callback(session.close)
            a = PlaceFrame("first", 0, 0, 1_000_000_000, "shared-camera", image, k)
            b = PlaceFrame("second", 1, 0, 2_000_000_000, "shared-camera", image, k)
            first = session.observe(a, LoopFrame("first", a.receipt_ns, {"origin": (0., 0., 4.)}),
                                    expected_revision=0)
            self.assertEqual(first.scene["revision"], 1)
            self.assertEqual(first.closure_status, "none")
            old = session.snapshot()
            edge = RelativeEdge("first", "second", (1., 0., 0.), (0., 0., 0.))
            metric = LoopFrame("second", b.receipt_ns, {"new": (0., 0., 4.)})
            with self.assertRaises(ValueError):
                session.observe(b, metric, edge, expected_revision=0)
            self.assertEqual(session.snapshot(), old)
            result = session.observe(b, metric, edge, expected_revision=1)
            self.assertEqual(result.scene["revision"], 2)
            self.assertEqual(result.scene["landmarks"]["new"], (1., 0., 4.))
            self.assertEqual(result.scene["closures"], {})

    def test_image_geometric_loop_is_durable_and_independently_reversible(self):
        from pathlib import Path
        import tempfile
        from ToolkitTests.LoopClosure.test_place_recognition import corner_scene, frame, moved
        from aerospatial_tools.Tracking.loop_session import LoopMappingSession
        from aerospatial_tools.Tracking.global_loop import LoopFrame, LoopProof
        from aerospatial_tools.Mapping.pose_graph import RelativeEdge

        scene = corner_scene(26)
        depth = np.full(scene.shape, 8., dtype=np.float32)
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "route.sqlite"
            session = LoopMappingSession(path, "aerial-lens", "calibrated-camera")
            clean = LoopMappingSession(Path(work) / "counterfactual.sqlite",
                                       "aerial-lens", "calibrated-camera")
            try:
                current_revision = plain_revision = 0
                for i in range(12):
                    key = f"frame-{i}"
                    picture = scene if i == 0 else moved(scene, 12., -8.) if i == 11 else corner_scene(100+i)
                    image = frame(key, i, picture, epoch=0, depth=depth)
                    point = LoopFrame(key, image.receipt_ns, {key: (0., 0., 4.)})
                    edge = None if not i else RelativeEdge(f"frame-{i-1}", key,
                                                            (.15, 0., 0.), (0., 0., 0.))
                    observed = session.observe(image, point, edge, expected_revision=current_revision)
                    current_revision = observed.scene["revision"]
                    baseline = clean.map.append(point, edge, epoch=0, expected_revision=plain_revision)
                    plain_revision = baseline["revision"]
                self.assertEqual(observed.closure_status, "accepted", observed.closure_reason)
                trace_id = observed.closure_reason
                accepted = observed.scene["closures"][trace_id]
                self.assertEqual(accepted["proof"]["verification"]["association_sha256"],
                                 observed.place.evidence.associations_sha256)
                self.assertLess(np.linalg.norm(observed.scene["landmarks"][key]-
                                               np.array([-.24, .16, 4.])), .03)
                self.assertGreater(abs(baseline["landmarks"][key][0]-
                                       observed.scene["landmarks"][key][0]), 1.)
                contradiction = LoopProof(
                    RelativeEdge("frame-0", key, (1.65, 0., 0.), (0., 0., 0.), .005, .0005),
                    "aerial-lens", "a"*64, "independent-survey", image.receipt_ns+1, 25, 1., 3.)
                undone = session.revoke(trace_id, contradiction, epoch=0,
                                         expected_revision=current_revision)
                self.assertEqual(undone["trajectory"], baseline["trajectory"])
                self.assertEqual(undone["landmarks"], baseline["landmarks"])
                self.assertFalse(undone["closures"][trace_id]["active"])
            finally:
                session.close()
                clean.close()
            reopened = LoopMappingSession(path, "aerial-lens", "calibrated-camera")
            try:
                self.assertEqual(reopened.snapshot(), undone)
            finally:
                reopened.close()

            retained = LoopMappingSession(Path(work)/"posting-failure.sqlite",
                                          "aerial-lens", "calibrated-camera")
            try:
                revision = 0
                for i in range(11):
                    key = f"frame-{i}"
                    picture = scene if i == 0 else corner_scene(100+i)
                    image = frame(key, i, picture, epoch=0, depth=depth)
                    metric = LoopFrame(key, image.receipt_ns, {key: (0., 0., 4.)})
                    edge = None if not i else RelativeEdge(f"frame-{i-1}", key,
                                                            (.15, 0., 0.), (0., 0., 0.))
                    revision = retained.observe(image, metric, edge, expected_revision=revision).scene["revision"]
                image = frame("frame-11", 11, moved(scene, 12., -8.), epoch=0, depth=depth)
                metric = LoopFrame(image.frame_id, image.receipt_ns, {})
                edge = RelativeEdge("frame-10", image.frame_id, (.15, 0., 0.), (0., 0., 0.))
                with patch.object(retained.places, "commit", return_value=False):
                    refusal = retained.observe(image, metric, edge, expected_revision=revision)
                self.assertEqual(refusal.closure_status, "refused")
                self.assertEqual(refusal.scene["closures"], {})
                self.assertIn(image.frame_id, refusal.scene["trajectory"])
            finally:
                retained.close()
