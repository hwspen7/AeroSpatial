import math
import unittest

import numpy as np

from aerospatial_tools.Observation.consumer_fusion import ConsumerFusion, Telemetry

S = 1_000_000_000
TIME = 10 * S


def sample(index, at=TIME, **fields):
    return Telemetry(epoch=1, sequence=index, receipt_ns=at, **fields)


class ConsumerObservationTests(unittest.TestCase):
    def test_telemetry_observations_affect_pose_and_uncertainty(self):
        core = ConsumerFusion(TIME, epoch=1)
        same = core.snapshot(TIME)
        result = core.observe(sample(1, horizontal_m=(3.0, -1.0), altitude_m=3.0,
                                     heading_rad=0.2, velocity_mps=(1, 0, 0)),
                              TIME)
        self.assertEqual(result.used, ("horizontal", "altitude", "heading", "velocity"))
        pose = result.pose
        self.assertGreater(pose.position_m[0], same.position_m[0])
        self.assertLess(pose.position_m[1], same.position_m[1])
        self.assertGreater(pose.position_m[2], same.position_m[2])
        self.assertGreater(pose.velocity_mps[0], same.velocity_mps[0])
        self.assertGreater(pose.heading_rad, same.heading_rad)
        self.assertTrue(np.all(np.diag(pose.covariance) < np.diag(same.covariance)))
        self.assertGreater(np.linalg.eigvalsh(pose.covariance).min(), 0)

    def test_telemetry_delay_stale_duplicate_corrupt_and_jump(self):
        core = ConsumerFusion(TIME, epoch=1, velocity_mps=(2, 0, 0))
        model = core.model
        reading = sample(1, horizontal_m=(-2 * model.delay_s, 0))
        receipt = core.observe(reading, TIME)
        self.assertAlmostEqual(receipt.pose.position_m[0], 0, places=10)
        self.assertEqual(receipt.effective_ns, TIME - round(model.delay_s * S))
        self.assertGreater(receipt.pose.covariance[0][0], 0)
        self.assertEqual(core.observe(reading, TIME).reason, "duplicate-or-reordered")
        self.assertEqual(core.snapshot(TIME), receipt.pose)
        self.assertEqual(core.observe(sample(2, TIME - S, altitude_m=8), TIME).reason, "stale")
        self.assertEqual(core.observe(sample(2, altitude_m=math.nan), TIME).reason, "invalid")
        self.assertEqual(core.observe(sample(2, horizontal_m=(10_000, 0)), TIME).reason, "innovation")
        self.assertEqual(core.snapshot(TIME), receipt.pose)

    def test_generation_timeout_capacity_and_recovery(self):
        core = ConsumerFusion(TIME, epoch=1)
        self.assertEqual(core.observe(sample(1, altitude_m=1), TIME).reason, "accepted")
        after = TIME + S
        self.assertEqual(core.snapshot(after).quality, "degraded")
        self.assertEqual(core.observe_many((sample(i, after, altitude_m=1) for i in range(2, 164)), after),
                         "capacity")
        self.assertEqual(core.snapshot(after).quality, "degraded")
        core.disconnect(2, after)
        self.assertEqual(core.observe(sample(3, after, altitude_m=1), after).reason, "wrong-epoch")
        current = Telemetry(epoch=2, sequence=0, receipt_ns=after, altitude_m=1)
        self.assertEqual(core.observe(current, after).reason, "accepted")
        self.assertEqual(core.snapshot(after).quality, "bounded")
        with self.assertRaises(ValueError):
            core.snapshot(TIME)

    def test_offset_fixed_drift_and_jitter(self):
        from aerospatial_tools.Observation.callback_alignment import OffsetTracker

        def rate(t):
            return math.sin(7*t) + 0.6*math.cos(11*t) + 0.2*math.sin(t*t/2)

        for mode in ("fixed", "drift", "jitter"):
            tracker = OffsetTracker()
            results = []
            for i in range(150):
                t = i / 20
                delay = 0.10 + (t * 0.01 if mode == "drift" else 0)
                jitter = 0.01 * math.sin(i * 2.4) if mode == "jitter" else 0
                tracker.push("telemetry", TIME + round(t*S), rate(t))
                stamp = TIME + round((t + delay + jitter)*S)
                tracker.push("video", stamp, rate(t))
                results.append(tracker.estimate(stamp))
            final = results[-1]
            self.assertEqual(final.state, "inferred")
            self.assertLessEqual(abs(final.offset_ns - round(delay*S)), 25_000_000)
            self.assertGreaterEqual(final.sigma_ns, 5_000_000)
            if mode == "drift":
                self.assertEqual(final.trend, "drifting")
            self.assertEqual(final.provenance, "inferred-relative-callback-offset")

    def test_offset_step_flat_and_timeout(self):
        from aerospatial_tools.Observation.callback_alignment import OffsetTracker

        def motion(t):
            return math.sin(6*t + t*t/7) + 0.4*math.cos(13*t)

        tracker = OffsetTracker()
        reports = []
        for i in range(150):
            t = i / 20
            offset = 0.10 if i < 75 else 0.18
            tracker.push("telemetry", TIME + round(t*S), motion(t))
            t_video = TIME + round((t + offset)*S)
            tracker.push("video", t_video, motion(t))
            reports.append(tracker.estimate(t_video))
        self.assertEqual(reports[65].state, "inferred")
        self.assertTrue(any(result.reason == "discontinuity" for result in reports[75:115]))
        self.assertEqual(reports[-1].state, "inferred")
        self.assertLessEqual(abs(reports[-1].offset_ns - 180_000_000), 25_000_000)
        self.assertEqual(tracker.estimate(t_video+S).reason, "stale")
        for mode, expect in (("flat", "unexcited"), ("alias", "ambiguous")):
            tracker = OffsetTracker()
            for i in range(75):
                t = i/20
                ordinate = 0.045*motion(t) if mode == "flat" else math.sin(10*math.pi*t)
                tracker.push("telemetry", TIME + round(t*S), ordinate)
                stamp = TIME + round(t*S)
                tracker.push("video", stamp, ordinate)
            self.assertEqual(tracker.estimate(stamp).reason, expect)
        self.assertFalse(tracker.push("video", stamp, 1.0))
        self.assertFalse(tracker.push("video", stamp+1, math.inf))
        tracker.reset()
        self.assertEqual(tracker.estimate(stamp).reason, "insufficient")

    def test_moving_mount_changes_solved_body_heading(self):
        from scipy.spatial.transform import Rotation
        from aerospatial_tools.Observation.moving_mount import MovingMount

        translation = np.eye(4)
        translation[:3, 3] = (0.5, -0.25, 0.1)
        mount = MovingMount(epoch=1, body_from_mount=translation, mount_from_camera=np.eye(4),
                            delay_sigma_s=0)
        self.assertTrue(mount.push(1, TIME, (0, 0, 0.2)))
        self.assertTrue(mount.push(1, TIME+100_000_000, (0, 0, 0.4)))
        camera = np.eye(4)
        camera[:3,:3] = Rotation.from_euler("z", 0.4).as_matrix()
        camera[:3,3] = Rotation.from_euler("z", 0.1).apply(translation[:3,3])
        value = mount.solve(camera, TIME, TIME+100_000_000)
        self.assertEqual(value.reason, "accepted")
        self.assertAlmostEqual(value.heading_rad, 0.1, places=9)
        self.assertLess(np.linalg.norm(value.world_from_body[:3,3]), 1.e-10)
        self.assertGreater(value.sigma_rad, 0)
        fixed = MovingMount(epoch=1, body_from_mount=translation, mount_from_camera=np.eye(4), fixed=True)
        self.assertAlmostEqual(fixed.solve(camera, TIME, TIME).heading_rad, 0.4, places=9)

    def test_mount_delay_missing_stale_corrupt_and_epoch(self):
        from aerospatial_tools.Observation.moving_mount import MovingMount

        def fresh(**kwargs):
            return MovingMount(epoch=1, body_from_mount=np.eye(4), mount_from_camera=np.eye(4), **kwargs)

        mount = fresh()
        identity = np.eye(4)
        self.assertEqual(mount.solve(identity, TIME, TIME).reason, "missing")
        self.assertFalse(mount.push(1, TIME, (0, math.nan, 0)))
        self.assertTrue(mount.push(1, TIME, (0, 0, 0)))
        self.assertFalse(mount.push(1, TIME, (0, 0, 0)))
        self.assertTrue(mount.push(1, TIME+300_000_000, (0, 0, 0)))
        self.assertEqual(mount.solve(identity, TIME, TIME+300_000_000).reason, "stale")
        mount.reset(2)
        self.assertFalse(mount.push(1, TIME+400_000_000, (0, 0, 0)))
        self.assertEqual(mount.solve(identity, TIME+300_000_000, TIME+400_000_000).reason, "missing")
        mount = fresh()
        self.assertTrue(mount.push(1, TIME, (0, 0, 0)))
        self.assertTrue(mount.push(1, TIME+100_000_000, (0, 0, 0.5)))
        self.assertEqual(mount.solve(identity, TIME, TIME+100_000_000).reason, "uncertain")
        broken = identity.copy()
        broken[0,0] = -1
        self.assertEqual(mount.solve(broken, TIME, TIME+100_000_000).reason, "invalid-pose")

    def test_compressed_monocular_video_keeps_scale_and_exposure_unproven(self):
        from pathlib import Path
        from aerospatial_tools.Observation.consumer_camera import PassiveCameraEngine
        from aerospatial_tools.Observation.moving_mount import MovingMount
        from aerospatial_tools.video_source import VideoFileSource

        k = ((100.0, 0.0, 32.0), (0.0, 100.0, 32.0), (0.0, 0.0, 1.0))
        mount = MovingMount(epoch=1, body_from_mount=np.eye(4), mount_from_camera=np.eye(4), fixed=True)
        engine = PassiveCameraEngine(k, ConsumerFusion(TIME, epoch=1), mount, np.eye(4))
        raw = Path("Fixtures/h264-six-frames.264")
        count = 0
        for f in VideoFileSource(raw, maximum_frames=6).frames():
            count += 1
            t = TIME + f.index * 100_000_000
            engine.telemetry(sample(f.index, t, horizontal_m=(f.index/2, 0), altitude_m=1), t)
            v = engine.frame(f.image, t)
            self.assertEqual(v.scale_provenance, "telemetry-only")
            self.assertFalse(v.hardware_exposure_verified)
            self.assertIn(v.visual, ("initial", "lost"))
            self.assertIsNone(v.visual_heading)
        self.assertEqual(count, 6)
        self.assertGreater(v.fusion.position_m[0], 0.5)
        self.assertEqual(engine.frame(np.zeros((64,64), dtype=np.uint8), t).visual, "stale")
        self.assertEqual(engine.frame(np.zeros((2,2), dtype=np.float64), t+1).visual, "invalid")
        engine.disconnect(2, t + 100_000_000)
        self.assertEqual(engine.frame(np.zeros((64,64), dtype=np.uint8), t+120_000_000).visual, "initial")
        self.assertEqual(engine.fusion.snapshot(t+120_000_000).quality, "degraded")

    def test_channel_delays_remain_independent_in_one_fused_packet(self):
        from aerospatial_tools.Observation.consumer_fusion import ObservationModel

        model = ObservationModel(horizontal_delay=(0.2, 0.04), altitude_delay=(0.3, 0.06),
                                 heading_delay=(0.01, 0.01), velocity_delay=(0.05, 0.02))
        core = ConsumerFusion(TIME, epoch=1, velocity_mps=(2, 0, 1), model=model)
        v = core.observe(sample(1, horizontal_m=(-0.4,0), altitude_m=-0.3,
                                heading_rad=0, velocity_mps=(2,0,1)), TIME)
        self.assertEqual(dict(v.channel_time_ns), {"horizontal":TIME-200_000_000,
                         "altitude":TIME-300_000_000,"heading":TIME-10_000_000,
                         "velocity":TIME-50_000_000})
        for point in v.pose.position_m:
            self.assertAlmostEqual(point, 0)
        with self.assertRaises(ValueError):
            ObservationModel(horizontal_delay=(0.8, 0.01))
        with self.assertRaises(ValueError):
            ObservationModel(velocity_delay=(0, math.nan))

    def test_native_polynomial_degeneracy_drops_only_the_observation(self):
        import cv2
        from unittest.mock import patch
        from aerospatial_tools.visual_geometry import recover_motion_from_correspondences

        random = np.random.default_rng(71)
        points = np.column_stack((random.uniform(-1,1,80), random.uniform(-1,1,80), random.uniform(2,5,80)))
        intrinsics = np.array(((400.0,0,320),(0,400,240),(0,0,1)))
        def project(xyz):
            img = xyz@intrinsics.T
            return img[:,:2]/img[:,2:]
        before = project(points)
        after = project(points+np.array((.1,.01,.02)))
        with patch.object(cv2,"findEssentialMat",side_effect=cv2.error("degenerate polynomial")):
            self.assertIsNone(recover_motion_from_correspondences(before,after,intrinsics))
        result = recover_motion_from_correspondences(before,after,intrinsics)
        self.assertIsNotNone(result)
        self.assertGreaterEqual(result.inliers,12)

    def test_drifting_offset_covers_the_report_epoch(self):
        from aerospatial_tools.Observation.callback_alignment import OffsetTracker

        tracker = OffsetTracker()
        for i in range(150):
            t = i/20
            delay = 0.10 + 0.01*t
            rate = math.sin(7*t) + 0.6*math.cos(11*t) + 0.2*math.sin(t*t/2)
            visible = TIME + round((t+delay)*S)
            tracker.push("telemetry", TIME+round(t*S), rate)
            tracker.push("video", visible, rate)
            result = tracker.estimate(visible)
        self.assertEqual(result.state, "inferred")
        self.assertEqual(result.trend, "drifting")
        self.assertLessEqual(abs(result.offset_ns-round(delay*S)), math.sqrt(3.84)*result.sigma_ns)
