import math
import unittest
from dataclasses import replace

import numpy as np

from aerospatial_tools.Observation.rolling_shutter import (
    OrientationSample, RollingShutterCalibration, correct_rolling_shutter,
)


class RollingShutterTests(unittest.TestCase):
    camera = np.array([[600., 0, 640.], [0, 600., 359.5], [0, 0, 1]])
    center = 1_000_000_000
    now = center + 20_000_000
    calibration = RollingShutterCalibration(
        width=1280, height=720, readout_ns=20_000_000, timing_error_ns=0,
        max_bracket_ns=10_000_000, max_age_ns=50_000_000,
        angular_speed_bound_rad_s=2.01, orientation_error_rad=1e-10,
    )

    @classmethod
    def samples(cls):
        return [OrientationSample(cls.center + t, cls.center + t, 7,
                                  (0., math.sin(t*1e-9), 0., math.cos(t*1e-9)))
                for t in range(-20_000_000, 21_000_000, 10_000_000)]

    def fixture(self, reverse=False, velocity=0.):
        # Forward physical scan: solve the implicit exposed row by fixed-point
        # iteration using direct world-to-camera coordinates, independent of
        # the inverse sparse observation model and its quaternion library.
        points, reference = [], []
        for v in np.linspace(48, 671, 11):
            for u in np.linspace(145, 1123, 9):
                z = 12 + (u % 17) * 0.9
                x, y = z*(u-640)/600, z*(v-359.5)/600
                row = v
                for _ in range(20):
                    t = (row/719 - 0.5) * (-0.02 if reverse else 0.02)
                    displaced_x = x-velocity*t
                    s, c = math.sin(2*t), math.cos(2*t)
                    xc, zc = c*displaced_x-s*z, s*displaced_x+c*z
                    row = 359.5+600*y/zc
                points.append((640+600*xc/zc, row))
                reference.append((u, v))
        return np.array(points), np.array(reference)

    def correct(self, points, **overrides):
        args = dict(intrinsics=self.camera, frame_center_ns=self.center,
                    now_ns=self.now, epoch=7, calibration=self.calibration,
                    orientation_samples=self.samples(), translation_bound_m_s=0.,
                    min_depth_m=10., max_residual_px=0.5)
        args.update(overrides)
        return correct_rolling_shutter(points, **args)

    def test_scan_directions_correct_projected_scene(self):
        for reverse in (False, True):
            with self.subTest(reverse=reverse):
                measured, reference = self.fixture(reverse)
                result = self.correct(measured, calibration=replace(self.calibration, bottom_to_top=reverse))
                self.assertEqual(result.status, "corrected")
                before = np.sqrt(np.mean(np.sum((measured-reference)**2, axis=1)))
                after = np.sqrt(np.mean(np.sum((result.points_px-reference)**2, axis=1)))
                print(f"reverse={reverse} before_rms_px={before:.9f} after_rms_px={after:.9f}")
                self.assertGreaterEqual(before, 3.)
                self.assertLessEqual(after, 0.05)
                self.assertFalse(result.points_px.flags.writeable)

    def test_translation_bound_and_budget_refusal(self):
        measured, reference = self.fixture(velocity=1.)
        corrected = self.correct(measured, translation_bound_m_s=1., max_residual_px=5.)
        self.assertEqual(corrected.status, "corrected")
        error = float(np.max(np.linalg.norm(corrected.points_px-reference, axis=1)))
        print(f"translation_max_px={error:.9f} bound_px={corrected.residual_bound_px:.9f}")
        self.assertGreater(error, 0.)
        self.assertLessEqual(error, corrected.residual_bound_px)
        rejected = self.correct(measured, translation_bound_m_s=1.)
        self.assertEqual(rejected.status, "over-budget")
        np.testing.assert_array_equal(rejected.points_px, measured)

    def test_stale_missing_future_duplicate_and_disconnect(self):
        measured, _ = self.fixture()
        samples = self.samples()
        for reason, overrides in (
            ("missing", dict(orientation_samples=samples[2:])),
            ("missing", dict(orientation_samples=[])),
            ("missing", dict(now_ns=self.center+5_000_000)),
            ("stale", dict(now_ns=self.now+50_000_000)),
            ("stale", dict(orientation_samples=samples[::2])),
            ("disconnected", dict(epoch=8)),
            ("invalid", dict(orientation_samples=[samples[0], *samples])),
            ("invalid", dict(orientation_samples=[replace(samples[0], world_from_camera_xyzw=(0., 0., float("nan"), 1.)), *samples[1:]])),
        ):
            with self.subTest(reason=reason, overrides=overrides):
                result = self.correct(measured, **overrides)
                self.assertEqual(result.status, reason)
                self.assertIsNone(result.residual_bound_px)
                np.testing.assert_array_equal(result.points_px, measured)

    def test_capacity_invalid_points_timing_and_motion(self):
        measured, _ = self.fixture()
        self.assertEqual(self.correct(np.zeros((5001, 2))).status, "capacity")
        self.assertEqual(self.correct(measured, orientation_samples=self.samples()*33).status, "capacity")
        self.assertEqual(self.correct([(0., float("nan"))]).status, "invalid")
        self.assertEqual(self.correct(measured, min_depth_m=0.).status, "invalid")
        self.assertEqual(self.correct(measured, calibration=replace(self.calibration, angular_speed_bound_rad_s=1.)).status, "invalid")
        self.assertEqual(self.correct(measured, calibration=replace(self.calibration, timing_error_ns=11_000_000)).status, "missing")
        timing_uncertain = self.correct(measured, calibration=replace(self.calibration, timing_error_ns=5_000_000))
        self.assertEqual(timing_uncertain.status, "over-budget")
        self.assertGreater(timing_uncertain.residual_bound_px, 0.5)
