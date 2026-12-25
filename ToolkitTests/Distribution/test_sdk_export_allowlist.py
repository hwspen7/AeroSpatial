"""The installed native SDK surface is exact; private compiler symbols are rejected."""
import importlib.util
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[2]
FILE=ROOT/'Scripts'/'Validation'/'qualify-sdk-release.py'
spec=importlib.util.spec_from_file_location('release_exports',FILE)
gate=importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


class SDKExportAllowlist(unittest.TestCase):
    def test_pinned_surfaces_keep_legacy_and_reject_additions_or_removal(self):
        old=gate.expected_export_names(4)
        modern=gate.expected_export_names(6)
        self.assertTrue(old<modern)
        self.assertIn('as_graph_open_host_v1',old)
        self.assertEqual(modern-old,{
            'as_imu_bracket_v1','as_graph_profile_v1','as_clock_quality_register',
            'as_graph_open_host_with_clock_domains_v1','as_graph_open_with_clock_domains_v1',
            'as_imu_bracket_with_clock_domains_v1',
            'as_fit_rigid_3d','as_imu_preintegrate','as_pose_graph_accept_loop',
            'as_pose_graph_add_edge','as_pose_graph_add_node','as_pose_graph_create',
            'as_pose_graph_destroy','as_pose_graph_edge_count','as_pose_graph_get_node',
            'as_pose_graph_node_count','as_pose_graph_optimize','as_register_rigid_3d',
            'as_sparse_map_create','as_sparse_map_destroy','as_sparse_map_insert_keyframe',
            'as_sparse_map_insert_landmark','as_sparse_map_nearby','as_sparse_map_stats',
            'as_triangulate_observations','as_visual_spatial_support',
        })
        self.assertEqual(gate.require_exact_exports(modern,6),len(modern))
        for incorrect in (modern|{'as_private_implementation'},modern-{'as_graph_open_host_v1'}):
            with self.assertRaisesRegex(ValueError,'export boundary'):
                gate.require_exact_exports(incorrect,6)

    def test_unknown_abi_has_no_implicitly_approved_surface(self):
        with self.assertRaisesRegex(ValueError,'approved export surface'):
            gate.expected_export_names(99)
