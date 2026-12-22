import unittest

import cv2
import numpy as np

from aerospatial_tools.Observation.offline_joint_bridges import (
    alternate_candidates, camera, candidates, check, project, track,
)
from aerospatial_tools.Observation.offline_multisampling_map import verified_joint_links
from aerospatial_tools.Observation.offline_fragment_registration import graph_components


class JointBridgeTests(unittest.TestCase):
    shape = (480, 640)
    k = np.array([[450., 0, 320], [0, 450., 240], [0, 0, 1.]])

    def scene(self, shared=False, corrupt=False):
        # X_left = scale * R * X_right + t
        scale = 1.7
        rotation = cv2.Rodrigues(np.array([.02, -.04, .07]))[0]
        t = np.array([.1, -.3, .2])
        a = np.random.default_rng(17).uniform([-2.6, -1.6, 5], [2.6, 1.6, 8], (180, 3))
        b = (a - t) @ rotation / scale
        if corrupt:
            b[::3, 0] += .15
        poses = []
        for f, c in enumerate((-.5, 0., 0. if shared else .4, .9)):
            center = np.array([c, 0., 0.])
            r, u = (np.eye(3), -center) if f < 2 else (rotation, (t-center)/scale)
            poses.append(dict(frame=1 if shared and f == 2 else f,
                              rotation=r.tolist(), translation=u.tolist()))
        uv = [project(self.k, camera(p, x)) for p, x in zip(poses, (a, a, b, b))]
        return poses, uv, (scale, rotation, t)

    def test_similarity_direction_and_point_conservation(self):
        for shared in (False, True):
            poses, uv, truth = self.scene(shared)
            result = check(self.k, poses, uv, self.shape)
            self.assertTrue(result["accepted"], result)
            for key, value in zip(("scale", "rotation", "translation"), truth):
                np.testing.assert_allclose(result[key], value, atol=1e-6)
            result.update(target_component=0, source_component=1,
                          frames=[p["frame"] for p in poses])
            groups, edges = graph_components([{"points": [[1, 2, 3]]}, {"points": [[0, 0, 0]]}], [result])
            self.assertEqual((len(groups), edges, len(groups[0]["points"])), (1, 1, 2))
            np.testing.assert_allclose(groups[0]["points"][1], truth[2], atol=1e-6)

    def test_coherent_local_measurements_cannot_hide_bad_cross_projection(self):
        poses, uv, _ = self.scene(corrupt=True)
        result = check(self.k, poses, uv, self.shape)
        self.assertFalse(result["accepted"])
        self.assertEqual(result["reason"], "cross-projection-heldout-rejection")
        self.assertEqual(result["training_inliers"], 120)
        self.assertGreater(result["heldout_p95_px"], 2.)

    def test_no_parallax_or_sparse_support(self):
        poses, uv, _ = self.scene()
        self.assertFalse(check(self.k, poses, [v[:24] for v in uv], self.shape)["accepted"])
        poses[0] = poses[1]
        uv[0] = uv[1]
        self.assertFalse(check(self.k, poses, uv, self.shape)["accepted"])

    def test_no_texture_or_false_track_ids(self):
        frames = [0, 10, 10, 20]
        images = {f: np.zeros(self.shape, np.uint8) for f in range(21)}
        self.assertIsNone(track(images, frames)[0])
        im = np.random.default_rng(6).integers(0, 256, self.shape, dtype=np.uint8)
        uv, _, n = track({f: np.roll(im, f, 1) for f in images}, frames)
        self.assertGreater(n, 25)
        np.testing.assert_array_equal(uv[1], uv[2])
        self.assertLess(np.median(np.linalg.norm(uv[3]-uv[0]-[20, 0], axis=1)), .1)

    def test_common_boundary_and_interleaved_frames(self):
        def part(a, b):
            return dict(first_frame=a, last_frame=b, poses=[dict(frame=a), dict(frame=b)])
        parts = [part(0, 10), part(10, 20)]
        graph = {"components": [dict(source_multiview_components=[i], component_transforms=[])
                                 for i in range(2)]}
        jobs = candidates(parts, graph, np.arange(21)/30)
        self.assertEqual(jobs[0][3], [0, 10, 10, 20])
        alt = alternate_candidates(parts, [part(6, 12)], 5, graph)
        self.assertEqual(len(alt), 2)
        for _, _, _, frames, required in alt:
            self.assertTrue(set(frames) <= required)
        graph["components"].pop()
        with self.assertRaises(ValueError):
            candidates(parts, graph, np.arange(21)/30)

    def test_reject_invalid_edge_on_import(self):
        poses, uv, _ = self.scene()
        e = check(self.k, poses, uv, self.shape)
        e.update(target_component=0, source_component=5, frames=[0, 1, 2, 3])
        def admitted(edge):
            return list(verified_joint_links([edge], [{"poses": poses[:2]}], [{"poses": poses[2:]}], 5))
        self.assertEqual(len(admitted(e)), 1)
        self.assertEqual(admitted(dict(e, accepted=False)), [])
        for key, bad in (("heldout_p95_px", 2.01), ("scale", -1), ("rotation", (-np.eye(3)).tolist()),
                         ("heldout_count", 0), ("frames", [0, 1, 2, 2]), ("source_component", 3),
                         ("training_inliers", 0), ("translation", [np.nan, 0., 0.])):
            with self.subTest(key=key), self.assertRaises(ValueError):
                admitted(dict(e, **{key: bad}))

    def test_overlap_takes_priority_over_equally_near_gap(self):
        a = dict(first_frame=0, last_frame=10, poses=[{"frame": f} for f in (0, 10)])
        b = dict(first_frame=6, last_frame=18, poses=[{"frame": f} for f in (6, 12, 18)])
        jobs = alternate_candidates([a], [b], 2, {"components": []})
        self.assertEqual(jobs[0][3], [0, 10, 12, 6])

    def test_nonfinite_pixel_cannot_enter_fit(self):
        poses, uv, _ = self.scene()
        uv[1][0, 0] = np.inf
        self.assertFalse(check(self.k, poses, uv, self.shape)["accepted"])

    def test_review_rejects_missing_points_and_changed_video(self):
        from aerospatial_tools.Observation.offline_map_review import summarize
        g = dict(source_sha256="test", components=[dict(source_multiview_components=[0])],
                 original_multiview_components=1, points=25)
        with self.assertRaisesRegex(ValueError, "conservation"):
            summarize(g, dict(g, points=24), {}, {}, g, g)
        with self.assertRaisesRegex(ValueError, "identity"):
            summarize(g, g, {}, {}, dict(g, source_sha256="other"), g)

    def test_published_output_never_overwrites_existing_directory(self):
        from aerospatial_tools.Observation.offline_map_review import publish
        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileExistsError):
                publish(Path(tmp), Path(tmp), {})

    def test_boundary_count_is_not_the_number_of_groups(self):
        from aerospatial_tools.Observation.offline_map_review import open_boundaries
        graph = {"components": [{"source_multiview_components": [0, 2]},
                                {"source_multiview_components": [1]}]}
        parts = [dict(first_frame=a, last_frame=b) for a, b in [(0, 1), (1, 2), (3, 4)]]
        edge = dict(alternate=False, target_component=0, source_component=1, accepted=False,
                    reason="insufficient-spatial-support")
        rows = open_boundaries(graph, parts, {"checks": [edge]}, [0, 1, 2, 5, 6])
        self.assertEqual(len(rows), 2)
        self.assertTrue(rows[0]["common_image"])
        self.assertEqual(rows[1]["reason"], "outside-window")
        with self.assertRaises(ValueError):
            open_boundaries(graph, parts, {"checks": [dict(edge, accepted=True)]}, [0, 1, 2, 5, 6])
