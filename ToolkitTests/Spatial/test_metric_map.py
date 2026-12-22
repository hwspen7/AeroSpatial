import importlib.util
import tempfile
import unittest
from pathlib import Path

if importlib.util.find_spec('numpy') is None:
    raise unittest.SkipTest('mapping requires numpy')
import numpy as np
from aerospatial_tools.metric_slam import MetricMap


class MetricMapTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'session.sqlite3'
        self.p = {str(i): v for i, v in enumerate(np.random.default_rng(3).normal(size=(16, 3)))}

    def test_pose_outlier_rejection_new_landmark_and_revisit(self):
        r = np.array([[0., -1, 0], [1, 0, 0], [0, 0, 1]])
        t = np.array([2., 1, .5])
        with MetricMap(self.path, 'lens1') as m:
            m.observe(1, self.p)
            frame = {k: (v-t)@r for k, v in self.p.items()}
            frame['0'] += 20
            frame['added'] = [0., 0., 0.]
            fit = m.observe(2, frame)
            np.testing.assert_allclose(fit.position, t, atol=1e-10)
            np.testing.assert_allclose(fit.rotation, r, atol=1e-10)
            self.assertEqual((fit.inliers, fit.rejected, fit.added), (15, 1, 1))
        with MetricMap(self.path, 'lens1') as m:
            self.assertEqual(len(m.scene()['points']), 17)
            np.testing.assert_allclose(m.observe(3, self.p).position, 0, atol=1e-10)
            self.assertEqual(m.scene()['points'][0]['hits'], 2)
        with self.assertRaises(ValueError):
            MetricMap(self.path, 'other')

    def test_read_only_relocalization_after_reopen_and_rejection(self):
        with MetricMap(self.path,'lens1') as m:
            m.observe(1,self.p)
        rotation = np.array([[0., -1, 0],[1,0,0],[0,0,1]])
        translation = np.array([2.,1.,.5])
        observed={k:(v-translation)@rotation for k,v in self.p.items()}
        observed['0']=observed['0']+20
        with MetricMap(self.path,'lens1') as m:
            before=m.db.total_changes
            fit=m.relocalize(2,observed,calibration='lens1')
            self.assertEqual((fit.inliers,fit.rejected,fit.added),(15,1,0))
            np.testing.assert_allclose(fit.position,translation,atol=1e-10)
            np.testing.assert_allclose(fit.rotation,rotation,atol=1e-10)
            self.assertEqual(m.db.total_changes,before)
            self.assertEqual(len(m.scene()['trajectory']),1)
            with self.assertRaisesRegex(ValueError,'calibration'):
                m.relocalize(2,observed,calibration='other')
            with self.assertRaisesRegex(ValueError,'insufficient known'):
                m.relocalize(2,{f'unknown-{k}':v for k,v in observed.items()},calibration='lens1')
            with m.db:
                m.db.execute("INSERT INTO visual_review(time_ns,status) VALUES(1,'candidate')")
            with self.assertRaisesRegex(ValueError,'insufficient known'):
                m.relocalize(2,observed,calibration='lens1')
            self.assertFalse(m.db.in_transaction)

    def test_noisy_closed_trajectory(self):
        # This bound applies only to the synthetic correspondences below.
        rng = np.random.default_rng(829)
        truth = rng.uniform(-10, 10, (80, 3))
        errors = []
        with MetricMap(self.path, 'synthetic', tolerance_m=.04) as m:
            m.observe(1, {str(i): v for i, v in enumerate(truth)})
            for frame in range(1, 301):
                angle = frame / 300 * 2 * np.pi
                c, s = np.cos(angle), np.sin(angle)
                t = np.array([3*s, 3*(1-c), np.sin(2*angle)])
                rotation = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
                local = (truth-t) @ rotation + rng.normal(0, .005, truth.shape)
                subset = rng.choice(80, 48, replace=False)
                local[subset[:9]] += rng.uniform(1, 5, (9, 3))
                pose = m.observe(frame+1, {str(k): local[k] for k in subset})
                self.assertEqual((pose.rejected, pose.inliers), (9, 39))
                errors.append(np.linalg.norm(pose.position-t))
            self.assertLess(max(errors), .01)
            self.assertEqual(len(m.scene()['trajectory']), 301)

    def test_read_only_export(self):
        import json
        from aerospatial_tools.scene_export import export_scene
        with MetricMap(self.path, 'a') as m:
            m.observe(2**60 + 1, self.p)
        before = self.path.read_bytes()
        target = self.path.with_suffix('.json')
        export_scene(self.path, target)
        scene = json.loads(target.read_text())
        self.assertEqual(scene['trajectory'][0]['time'], str(2**60+1))
        self.assertEqual(len(scene['points']), 16)
        with self.assertRaises(FileExistsError):
            export_scene(self.path, target)
        ply = target.with_suffix('.ply')
        export_scene(self.path, ply, ply=True)
        self.assertIn('element vertex 16', ply.read_text())
        self.assertEqual(self.path.read_bytes(), before)

    def test_degenerate_and_failed_update_are_atomic(self):
        with MetricMap(self.path, 'a', max_points=16) as m:
            line = {k: [int(k), 0, 0] for k in self.p}
            with self.assertRaises(ValueError):
                m.observe(1, line)
            m.observe(1, self.p)
            before = m.scene()
            for t, points in [(1, self.p), (2, line), (2, {**self.p, 'x': [1,2,3]}),
                              (2, {**self.p, '0': [0, np.nan, 0]})]:
                with self.assertRaises(ValueError):
                    m.observe(t, points)
                self.assertEqual(m.scene(), before)

    @unittest.skipUnless(importlib.util.find_spec('cv2'), 'RGB-D needs OpenCV')
    def test_rgbd(self):
        with MetricMap(self.path, 'lens') as m:
            image = np.random.default_rng(8).integers(0, 256, (240, 320), dtype=np.uint8)
            args = image, np.full(image.shape, 2., dtype=np.float32), (200, 200, 160, 120)
            m.rgbd(1, *args)
            pose = m.rgbd(2, *args)
            self.assertGreater(pose.inliers, 50)
            np.testing.assert_allclose(pose.position, 0, atol=1e-8)
