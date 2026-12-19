"""Independent projection fixtures for passive ground-plane metric motion."""

from dataclasses import replace
import math
import time
import unittest

import numpy as np

from aerospatial_tools.Observation.ground_scale import GroundHeight, estimate_ground_scale


class GroundScaleTests(unittest.TestCase):
    def setUp(self):
        self.K = np.array(((1000., 0., 500.), (0., 1000., 400.), (0., 0., 1.)))
        self.down = np.diag((1., -1., -1.))
        self.h1 = GroundHeight(120., 0.05, 10., "surveyed-field", plane_certified=True)
        self.h2 = replace(self.h1, timestamp_s=10.5)
        self.points = np.array([(x, y, 0.) for x in np.linspace(-28., 28., 8)
                                for y in np.linspace(-24., 24., 8)])

    def projected(self, points, position, pose):
        camera = (points - position) @ pose
        projection = camera @ self.K.T
        return projection[:, :2] / projection[:, 2, None]

    def observations(self, x=1.2, y=-0.24, dz=0., second_rotation=None, points=None):
        if second_rotation is None:
            second_rotation = self.down
        if points is None:
            points = self.points
        return (self.projected(points, (0., 0., self.h1.meters), self.down),
                self.projected(points, (x, y, self.h1.meters + dz), second_rotation))

    def solve(self, uv=None, h1=True, h2=True, rotation=None, **kwargs):
        a, b = self.observations() if uv is None else uv
        if rotation is None:
            rotation = self.down
        options = {"first_time_s": 10., "second_time_s": 10.5,
                   "attitude_error_rad": math.radians(0.05)}
        options.update(kwargs)
        return estimate_ground_scale(a, b, self.K, self.down, rotation,
                                     self.h1 if h1 is True else h1,
                                     self.h2 if h2 is True else h2, **options)

    def refused(self, result, status, reason):
        self.assertEqual(result.status, status)
        self.assertEqual(result.reason, reason)
        self.assertIsNone(result.translation_m)
        self.assertIsNone(result.translation_error_bound_m)

    def test_high_altitude_slow_motion_with_rotation_and_climb(self):
        angle = math.radians(4.)
        rotation = self.down @ np.array(((math.cos(angle), 0., math.sin(angle)),
                                         (0., 1., 0.),
                                         (-math.sin(angle), 0., math.cos(angle))))
        uv = self.observations(dz=0.4, second_rotation=rotation)
        rng = np.random.default_rng(41)
        uv = tuple(a + rng.uniform(-0.4, 0.4, a.shape) for a in uv)
        result = self.solve(uv, h2=replace(self.h2, meters=120.4), rotation=rotation)
        self.assertEqual(result.status, "metric", result)
        error = math.dist(result.translation_m[:2], (1.2, -0.24))
        self.assertLess(error, 0.15)
        self.assertAlmostEqual(result.translation_m[2], 0.4)
        self.assertLess(error, result.translation_error_bound_m[0])
        self.assertGreaterEqual(len(result.inlier_indices), 48)
        self.assertGreater(result.parallax_px, 3.0)

    def test_subpixel_baseline_and_pure_rotation_never_export_meters(self):
        self.refused(self.solve(self.observations(x=0.15, y=0.)),
                     "insufficient_parallax", "rotation_compensated_motion_below_noise")
        angle = math.radians(7.)
        rotation = self.down @ np.array(((math.cos(angle), -math.sin(angle), 0.),
                                         (math.sin(angle), math.cos(angle), 0.),
                                         (0., 0., 1.)))
        uv = self.observations(x=0., y=0., second_rotation=rotation)
        self.refused(self.solve(uv, rotation=rotation), "insufficient_parallax",
                     "rotation_compensated_motion_below_noise")

    def test_missing_or_uncertified_ground_reference_and_orientation(self):
        self.refused(self.solve(h1=None), "relative", "missing_ground_reference")
        self.refused(self.solve(h1=replace(self.h1, datum="takeoff", plane_certified=False)),
                     "relative", "uncertified_ground_reference")
        self.refused(self.solve(h2=replace(self.h2, datum="unrelated-plane")),
                     "relative", "ground_datums_disagree")
        self.refused(self.solve(attitude_error_rad=None), "relative", "unbounded_attitude")
        self.refused(self.solve(attitude_error_rad=0.02), "relative", "unbounded_attitude")

    def test_stale_uncertain_and_nonphysical_height_refuse(self):
        self.refused(self.solve(h2=replace(self.h2, timestamp_s=10.41)),
                     "relative", "stale_ground_reference")
        self.refused(self.solve(h2=replace(self.h2, sigma_m=2.1)),
                     "relative", "uncertain_ground_height")
        self.refused(self.solve(h2=replace(self.h2, meters=float("inf"))),
                     "invalid", "invalid_ground_height")
        self.refused(self.solve(h2=replace(self.h2, meters=-1.)),
                     "invalid", "invalid_ground_height")

    def test_off_plane_majority_or_concentrated_features_refuse(self):
        points = self.points.copy()
        points[:, 2] = np.tile([0., 18., 31., 46.], 16)
        self.refused(self.solve(self.observations(x=4., points=points)),
                     "relative", "inconsistent_ground_plane")
        points = self.points.copy()
        points[:, :2] = 0.01 * points[:, :2] + 10.
        self.refused(self.solve(self.observations(points=points)),
                     "relative", "concentrated_ground_support")

    def test_sparse_foreground_is_excluded_without_suppressing_ground(self):
        points = self.points.copy()
        points[:8, 2] = 58.
        result = self.solve(self.observations(points=points))
        self.assertEqual(result.status, "metric", result)
        self.assertTrue(set(range(8)).isdisjoint(result.inlier_indices))
        self.assertLess(math.dist(result.translation_m, (1.2, -0.24, 0.)), 0.15)

    def test_tilt_disconnect_and_nonfinite_calibration(self):
        uv = self.observations()
        self.refused(self.solve((uv[0][:0], uv[1][:0])),
                     "relative", "insufficient_ground_tracks")
        self.refused(self.solve((uv[0], np.full_like(uv[1], np.nan))),
                     "invalid", "invalid_visual_tracks")
        self.refused(self.solve(rotation=np.eye(3)), "relative", "camera_not_downward")
        self.refused(self.solve(rotation=self.down * 0.5), "invalid", "invalid_camera_rotation")
        self.K[0, 0] = np.inf
        self.refused(self.solve(uv), "invalid", "invalid_camera_calibration")

    def test_timeout_resource_limit_and_time_order(self):
        self.refused(self.solve(deadline_s=time.monotonic() - 1.), "timeout", "deadline_expired")
        data = np.zeros((4097, 2))
        self.refused(self.solve((data, data)), "resource_limit", "track_budget_exceeded")
        self.refused(self.solve(second_time_s=10.), "invalid", "invalid_frame_times")
        self.refused(self.solve(second_time_s=10**1000), "invalid", "invalid_frame_times")
        a, b = self.observations()
        self.refused(self.solve((a.astype(complex) + 1j, b)),
                     "invalid", "invalid_input_shape")
        self.refused(self.solve(second_time_s=11.01), "relative", "frame_gap_exceeded")


if __name__ == "__main__":
    unittest.main()
