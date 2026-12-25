"""Parity checks between C++17 Kernel/Mapping and pure-Python reference paths."""
from __future__ import annotations

import os
import unittest

import numpy as np

from aerospatial_tools.Mapping.loop_closure import LoopClosureValidator, MetricLoopEvidence
from aerospatial_tools.Mapping.native_mapping import load_mapping_sdk
from aerospatial_tools.Mapping.pose_graph import PoseGraph, RelativeEdge
from aerospatial_tools.Mapping.sparse_map import Keyframe, Landmark, SparseSpatialMap
from aerospatial_tools.Mapping.visual_geometry import triangulate_observations


def _sdk_available() -> bool:
    return load_mapping_sdk() is not None


@unittest.skipUnless(_sdk_available(), "libaerospatial_sdk with mapping kernel is not built")
class NativeMappingParityTests(unittest.TestCase):
    def test_sparse_map_native_matches_python(self):
        os.environ["AEROSPATIAL_DISABLE_NATIVE_MAPPING"] = "1"
        try:
            py_map = SparseSpatialMap(maximum_landmarks=64, maximum_keyframes=16, cell_size_m=2.0)
        finally:
            os.environ.pop("AEROSPATIAL_DISABLE_NATIVE_MAPPING", None)
        native_map = SparseSpatialMap(maximum_landmarks=64, maximum_keyframes=16, cell_size_m=2.0)
        self.assertIsNotNone(native_map._native_handle)
        self.assertIsNone(py_map._native_handle)

        points = [
            Landmark(f"lm-{idx}", (float(idx) * 0.6, float(idx % 3) * 0.5, 1.0), 0.1, "cam", 1, 1000 + idx)
            for idx in range(20)
        ]
        for pt in points:
            py_map.insert_landmark(pt)
            native_map.insert_landmark(pt)

        kf = Keyframe("kf-1", 2000, 1, "cal-a", ("lm-0", "lm-1", "lm-2"))
        py_map.insert_keyframe(kf)
        native_map.insert_keyframe(kf)

        py_hits = py_map.nearby((1.2, 0.5, 1.0), 2.5, maximum_results=10)
        native_hits = native_map.nearby((1.2, 0.5, 1.0), 2.5, maximum_results=10)
        self.assertEqual([x.identifier for x in py_hits], [x.identifier for x in native_hits])

    def test_pose_graph_native_matches_python(self):
        def build_graph() -> PoseGraph:
            graph = PoseGraph(maximum_nodes=16, maximum_edges=32)
            graph.add_pose("a", (0.0, 0.0, 0.0), (0.0, 0.0, 0.0))
            graph.add_pose("b", (10.3, 0.2, -0.1), (0.0, 0.0, 0.02))
            graph.add_pose("c", (10.5, 10.4, 0.15), (0.0, 0.0, -0.02))
            graph.add_pose("d", (0.4, 10.5, 0.25), (0.0, 0.0, 0.01))
            graph.add_edge(RelativeEdge("a", "b", (10.0, 0.0, 0.0), (0.0, 0.0, 0.0), 0.2, 0.05))
            graph.add_edge(RelativeEdge("b", "c", (0.0, 10.0, 0.0), (0.0, 0.0, 0.0), 0.2, 0.05))
            graph.add_edge(RelativeEdge("c", "d", (-10.0, 0.0, 0.0), (0.0, 0.0, 0.0), 0.2, 0.05))
            gate = LoopClosureValidator()
            accepted = gate.accept(
                MetricLoopEvidence("d", "a", 15, "cal-a", 30, 0.85, (0.0, -10.0, 0.0), (0.0, 0.0, 0.0), 0.1, 0.03, 5.0),
                graph,
            )
            self.assertTrue(accepted)
            return graph

        native_sol = build_graph().optimize()
        os.environ["AEROSPATIAL_DISABLE_NATIVE_MAPPING"] = "1"
        try:
            py_sol = build_graph().optimize()
        finally:
            os.environ.pop("AEROSPATIAL_DISABLE_NATIVE_MAPPING", None)

        self.assertTrue(native_sol.success)
        self.assertTrue(py_sol.success)
        self.assertLess(native_sol.root_mean_square_normalized_residual, 1e-4)
        for key in ("a", "b", "c", "d"):
            np.testing.assert_allclose(native_sol.poses[key][0], py_sol.poses[key][0], atol=1e-3)
            np.testing.assert_allclose(native_sol.poses[key][1], py_sol.poses[key][1], atol=1e-3)

    def test_triangulation_native_matches_python(self):
        proj_first = np.array(
            [[500.0, 0.0, 320.0, 0.0], [0.0, 500.0, 240.0, 0.0], [0.0, 0.0, 1.0, 0.0]],
            dtype=np.float64,
        )
        proj_second = np.array(
            [[500.0, 0.0, 320.0, -500.0], [0.0, 500.0, 240.0, 0.0], [0.0, 0.0, 1.0, 0.0]],
            dtype=np.float64,
        )
        world = np.array([[0.5, -0.4, 5.0], [-1.2, 0.7, 7.5], [0.0, 0.0, 500.0]], dtype=np.float64)
        hom = np.column_stack([world, np.ones(len(world))])
        uv_first = (proj_first @ hom.T).T
        uv_first = uv_first[:, :2] / uv_first[:, 2:3]
        uv_second = (proj_second @ hom.T).T
        uv_second = uv_second[:, :2] / uv_second[:, 2:3]

        native_xyz, native_idx = triangulate_observations(
            uv_first, uv_second, proj_first, proj_second, maximum_reprojection_error=2.0, minimum_parallax_degrees=1.0
        )
        self.assertEqual(native_idx, (0, 1))
        np.testing.assert_allclose(native_xyz, world[:2], atol=1e-6)


    def test_rigid_registration_native_matches_python(self):
        from aerospatial_tools.Mapping.metric_slam import _register

        rot_true = np.array([[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]], dtype=np.float64)
        trans_true = np.array([2.5, -1.0, 0.75], dtype=np.float64)
        rng = np.random.default_rng(7)
        local_pts = rng.uniform(-3.0, 3.0, size=(30, 3))
        world_pts = local_pts @ rot_true.T + trans_true
        world_pts[-3:] += np.array([4.0, -5.0, 3.0])

        r_cpp, t_cpp, mask_cpp, rms_cpp = _register(local_pts, world_pts, 0.05)
        os.environ["AEROSPATIAL_DISABLE_NATIVE_MAPPING"] = "1"
        try:
            r_py, t_py, mask_py, rms_py = _register(local_pts, world_pts, 0.05)
        finally:
            os.environ.pop("AEROSPATIAL_DISABLE_NATIVE_MAPPING", None)

        np.testing.assert_allclose(r_cpp, r_py, atol=1e-6)
        np.testing.assert_allclose(t_cpp, t_py, atol=1e-6)
        np.testing.assert_array_equal(mask_cpp, mask_py)
        self.assertLess(abs(rms_cpp - rms_py), 1e-6)

    def test_large_sparse_pose_graph_native_matches_python(self):
        def build_large() -> PoseGraph:
            count = 80
            graph = PoseGraph(maximum_nodes=128, maximum_edges=256)
            for idx in range(count):
                drift = 0.015 * idx
                graph.add_pose(f"n{idx}", (float(idx) + drift, 0.5 * drift, 0.0), (0.0, 0.0, 0.0))
            for idx in range(count - 1):
                graph.add_edge(RelativeEdge(f"n{idx}", f"n{idx + 1}", (1.0, 0.0, 0.0), (0.0, 0.0, 0.0), 0.2, 0.05))
            graph.add_edge(RelativeEdge(f"n{count - 1}", "n0", (-(count - 1.0), 0.0, 0.0), (0.0, 0.0, 0.0), 0.1, 0.02))
            return graph

        native_sol = build_large().optimize()
        os.environ["AEROSPATIAL_DISABLE_NATIVE_MAPPING"] = "1"
        try:
            py_sol = build_large().optimize()
        finally:
            os.environ.pop("AEROSPATIAL_DISABLE_NATIVE_MAPPING", None)

        self.assertTrue(native_sol.success)
        self.assertTrue(py_sol.success)
        self.assertLess(native_sol.root_mean_square_normalized_residual, 1e-3)
        np.testing.assert_allclose(native_sol.poses["n79"][0], py_sol.poses["n79"][0], atol=1e-2)

    def test_imu_preintegration_native_matches_python(self):
        from aerospatial_tools.Reconstruction.feature_window import preintegrate

        rng = np.random.default_rng(123)
        count = 60
        stamps = np.arange(count, dtype=np.int64) * 5_000_000 + 1_000_000_000
        imu = np.column_stack([
            rng.normal(0.0, 0.8, size=(count, 3)) + np.array([0.2, -0.1, 9.81]),
            rng.normal(0.0, 0.25, size=(count, 3)),
        ])
        bias = np.array([0.05, -0.03, 0.02, 0.004, -0.002, 0.003], dtype=np.float64)

        base_cpp, jac_cpp, dur_cpp = preintegrate(stamps, imu, int(stamps[2]), int(stamps[50]), bias)
        os.environ["AEROSPATIAL_DISABLE_NATIVE_MAPPING"] = "1"
        try:
            base_py, jac_py, dur_py = preintegrate(stamps, imu, int(stamps[2]), int(stamps[50]), bias)
        finally:
            os.environ.pop("AEROSPATIAL_DISABLE_NATIVE_MAPPING", None)

        np.testing.assert_allclose(base_cpp, base_py, atol=1e-10)
        np.testing.assert_allclose(jac_cpp, jac_py, atol=1e-6)
        self.assertAlmostEqual(dur_cpp, dur_py, places=12)

    def test_visual_spatial_support_native_matches_python(self):
        from aerospatial_tools.Mapping.native_mapping import visual_spatial_support_native

        rng = np.random.default_rng(99)
        first_uv = np.column_stack([rng.uniform(0, 640, 40), rng.uniform(0, 480, 40)])
        second_uv = first_uv + np.array([4.0, -3.0])
        mask = np.ones(40, dtype=bool)
        mask[:5] = False
        res = visual_spatial_support_native(first_uv, second_uv, mask, (480, 640))
        self.assertIsNotNone(res)
        inliers, cells, ok = res
        self.assertEqual(inliers, 35)
        self.assertGreaterEqual(cells, 6)
        self.assertTrue(ok)

if __name__ == "__main__":
    unittest.main()
