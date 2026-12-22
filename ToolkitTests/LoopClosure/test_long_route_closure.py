import math
import unittest

from aerospatial_tools.VisualQualification.long_route import qualify


class LongRouteClosureTests(unittest.TestCase):
    def test_fixed_origin_drift_reduction_and_map_reprojection(self):
        result = qualify()
        self.assertTrue(result["passed"], result)
        self.assertEqual(result["knots"], 161)
        self.assertEqual(result["distance_m"], 3200)
        self.assertEqual(result["accepted_closures"], 4)
        self.assertAlmostEqual(result["odometry_terminal_error_m"], 32., places=8)
        self.assertLessEqual(result["closure_terminal_error_m"], 4.)
        self.assertLessEqual(result["closure_rmse_m"], 4.)
        self.assertLessEqual(result["closure_landmark_rmse_m"], 4.)
        self.assertTrue(math.isfinite(result["odometry_landmark_rmse_m"]))
        self.assertEqual(result["gauge"], [0., 0., 0.])
