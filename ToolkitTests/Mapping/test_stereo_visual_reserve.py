"""Exercise bounded stereo support recovery through the real inertial solver."""

from unittest import TestCase
from unittest.mock import patch

import cv2
import numpy as np

from aerospatial_tools import camera_replay, incremental_vio
from aerospatial_tools.incremental_vio import CalibratedFrame, IncrementalVIO, StereoObservation
from aerospatial_tools.tracking_status import VisualTrackingLost


class StereoVisualReserveTests(TestCase):
    def setUp(self):
        self.addCleanup(cv2.setNumThreads, cv2.getNumThreads())
        cv2.setNumThreads(1)
        self.eye = np.eye(4)
        self.intrinsics = [150., 150., 128., 96.]
        self.times = np.arange(11, dtype=np.int64) * 10_000_000 + 1
        self.imu = np.tile([0., 0., 9.80665, 0., 0., 0.], (len(self.times), 1))
        raw = np.random.default_rng(1532).integers(7, 247, (192, 256), np.uint8)
        first, second = raw, np.roll(raw, -6, axis=1)
        self.frames = [
            CalibratedFrame(t, t, 0, left, self.eye, None,
                            StereoObservation(np.roll(left, -12, axis=1), t, 0))
            for t, left in ((1, first), (100_000_001, second))
        ]
        self.faulty = camera_replay.spatial_reserve_tracks([first, second]).copy()
        self.faulty[1] += np.random.default_rng(899).uniform(-26, 26, self.faulty[1].shape)

    def engine(self):
        return IncrementalVIO(self.intrinsics, self.frames[0], self.eye,
                              [.8, 0, 0], np.zeros(6), camera_replay.tracks,
                              stereo_baseline_m=.16)

    def test_stereo_reserve_recovers_after_inconsistent_primary_reprojection(self):
        inputs = tuple(frame.image.tobytes() for frame in self.frames)
        with patch.object(camera_replay, 'tracks', return_value=self.faulty.copy()):
            poses, evidence = self.engine().advance(self.frames[1:], self.times, self.imu)
        self.assertGreaterEqual(evidence.inliers, 12)
        np.testing.assert_allclose(poses[0, :3, 3], [.08, 0., 0.], atol=.001, rtol=0)
        self.assertEqual(inputs, tuple(frame.image.tobytes() for frame in self.frames))

    def test_both_invalid_support_sets_leave_an_exact_retry(self):
        original = camera_replay.tracks
        with patch.object(camera_replay, 'tracks', return_value=self.faulty.copy()) as primary:
            worker = self.engine()
            with patch.object(camera_replay, 'spatial_reserve_tracks',
                              return_value=self.faulty.copy()) as reserve:
                with self.assertRaises(VisualTrackingLost):
                    worker.advance(self.frames[1:], self.times, self.imu)
            reserve.assert_called_once()
            self.assertEqual(worker._anchor.exposure_ns, self.frames[0].exposure_ns)
            np.testing.assert_array_equal(worker._body, self.eye)
            np.testing.assert_array_equal(worker._velocity, [.8, 0, 0])
            np.testing.assert_array_equal(worker._bias, np.zeros(6))
            primary.side_effect = original
            retry, _ = worker.advance(self.frames[1:], self.times, self.imu)
        clean, _ = self.engine().advance(self.frames[1:], self.times, self.imu)
        np.testing.assert_array_equal(retry, clean)

    def test_budget_and_sensor_faults_do_not_spend_the_reserve(self):
        with patch.object(camera_replay, 'tracks', return_value=self.faulty.copy()), \
                patch.object(camera_replay, 'spatial_reserve_tracks') as reserve:
            worker = self.engine()
            with patch.object(incremental_vio, 'perf_counter_ns', side_effect=[0, 101]):
                with self.assertRaisesRegex(ValueError, 'compute budget before stereo reserve'):
                    worker.advance(self.frames[1:], self.times, self.imu, max_compute_ns=100)
            with self.assertRaisesRegex(ValueError, 'missing inertial coverage'):
                worker.advance(self.frames[1:], self.times[1:], self.imu[1:])
            corrupt = self.imu.copy()
            corrupt[0, 0] = np.nan
            with self.assertRaisesRegex(ValueError, 'invalid inertial measurements'):
                worker.advance(self.frames[1:], self.times, corrupt)
            reserve.assert_not_called()
            self.assertEqual(worker._anchor.exposure_ns, self.frames[0].exposure_ns)
            np.testing.assert_array_equal(worker._body, self.eye)

    def test_cross_exposure_stereo_rejects_anchor_depth_outliers(self):
        rng = np.random.default_rng(40)
        world = rng.uniform([-.7, -.4, 1.2], [.7, .4, 3.4], (48, 3))
        intrinsics = np.array(self.intrinsics)
        cameras = np.stack([world, world - [.08, 0., 0.]])
        uv = cameras[..., :2] / cameras[..., 2, None] * intrinsics[:2] + intrinsics[2:]
        depths = cameras[..., 2].copy()
        depths[0, ::4] += .5
        good = incremental_vio._cross_exposure_stereo_mask(uv, depths, intrinsics)
        np.testing.assert_array_equal(np.flatnonzero(~good), np.arange(0, 48, 4))
        depths[1] = np.nan
        with self.assertRaises(VisualTrackingLost):
            incremental_vio._cross_exposure_stereo_mask(uv, depths, intrinsics)

    def test_cross_exposure_stereo_needs_a_rigid_scene(self):
        rng = np.random.default_rng(116)
        intrinsics = np.array(self.intrinsics)
        xyz = rng.uniform([-.7, -.4, 1.2], [.7, .4, 3.4], (2, 48, 3))
        uv = xyz[..., :2] / xyz[..., 2, None] * intrinsics[:2] + intrinsics[2:]
        with self.assertRaises(VisualTrackingLost):
            incremental_vio._cross_exposure_stereo_mask(uv, xyz[..., 2], intrinsics)

    def test_rejected_joint_fit_requires_another_stereo_measurement(self):
        actual_solve = incremental_vio.solve
        rejected = incremental_vio.InconsistentWindowFit('injected conflicting joint fit')
        worker = self.engine()
        original_depth = incremental_vio.feature_depth
        attempts = []
        def reject_once(*args, **kwargs):
            attempts.append(None)
            if len(attempts) == 1:
                raise rejected
            return actual_solve(*args, **kwargs)

        with patch.object(incremental_vio, 'solve', side_effect=reject_once) as injected:
            with patch.object(incremental_vio, 'feature_depth', wraps=original_depth) as ranging:
                poses, evidence = worker.advance(self.frames[1:], self.times, self.imu)
        self.assertEqual(injected.call_count, 2)
        self.assertTrue(any(np.array_equal(call.args[0], self.frames[1].image)
                            for call in ranging.call_args_list))
        self.assertGreaterEqual(evidence.inliers, 12)
        np.testing.assert_allclose(poses[0, :3, 3], [.08, 0., 0.], atol=.001, rtol=0)
