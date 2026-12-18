import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

try:
    import numpy as np
    from scipy.spatial.transform import Rotation
except ImportError as exc:
    raise unittest.SkipTest('requires mapping extras') from exc

from aerospatial_tools.metric_slam import MetricMap
from aerospatial_tools.dense_mesh import project, reconstruct, transform_points
from aerospatial_tools.visual_inertial import VisualInertial


def cloud(seed=1):
    rng = np.random.default_rng(seed)
    return {str(i): x for i, x in enumerate(rng.uniform(-1, 1, (32, 3)))}


def loop(m, n=4):
    points = cloud()
    for i in range(n):
        pose = {}
        for k, v in points.items():
            if int(k)//8 == 0 and i in (0, n-1):
                pose[k] = v
            if int(k)//8 == 1 and i in (0, 1):
                pose[k] = v - [.1*i, 0, 0]
            if int(k)//8 == 2 and 1 <= i < n-1:
                pose[k] = v - [.1*i + (.03 if i == 1 else 0), 0, 0]
            if int(k)//8 == 3 and i >= n-2:
                pose[k] = v - [.1*i if i < n-1 else 0, 0, 0]
        m.observe(i + 1, pose)


class RefinementTests(unittest.TestCase):
    def test_online_revisit_decreases_residual_and_rebuilds_landmarks(self):
        with MetricMap(':memory:', 'k', loop_interval=4, max_frames=4) as m:
            loop(m)
            result = m.last_refinement
            self.assertEqual((result.frames, result.loops), (4, 1))
            self.assertLess(result.after_m, result.before_m * .9)
            scene = m.scene()
            np.testing.assert_array_equal(scene['trajectory'][0]['xyz'], [0, 0, 0])
            for p in scene['points']:
                expected = []
                for t, x, y, z in m.db.execute('SELECT time_ns,x,y,z FROM metric_tracks WHERE id=?', (p['id'],)):
                    pose = scene['trajectory'][t-1]
                    expected.append(np.reshape(pose['rotation'], (3,3)) @ [x,y,z] + pose['xyz'])
                np.testing.assert_allclose(p['xyz'], np.mean(expected, axis=0), atol=1e-9)

    def test_sql_failure_rolls_back_and_no_false_loop_with_few_features(self):
        with MetricMap(':memory:', 'k') as m:
            loop(m, 15)
            before = m.scene()
            m.db.execute("""CREATE TRIGGER refuse BEFORE UPDATE ON metric_points
                         BEGIN SELECT RAISE(ABORT,'test rejection'); END""")
            import sqlite3
            with self.assertRaises(sqlite3.IntegrityError):
                m.optimize()
            self.assertEqual(m.scene(), before)
            m.db.execute('DROP TRIGGER refuse')
            self.assertGreater(m.optimize().loops, 0)
        with MetricMap(':memory:', 'k') as m:
            for i in range(1, 6):
                m.observe(i, dict(list(cloud().items())[:4]))
            self.assertIsNone(m.optimize())

    def test_optimizer_error_preserves_original_registration(self):
        with MetricMap(':memory:', 'k', max_frames=4, loop_interval=4) as m:
            with patch('aerospatial_tools.pose_graph.PoseGraph.optimize', side_effect=ValueError):
                loop(m)
                with self.assertRaises(ValueError):
                    m.flush()
            self.assertEqual(len(m.scene()['trajectory']), 4)
            self.assertEqual(m.db.execute('SELECT max(time_ns) FROM metric_tracks').fetchone()[0], 4)


    def test_completed_optimizer_failure_does_not_reject_valid_foreground_frame(self):
        from concurrent.futures import Future
        with MetricMap(':memory:','k') as m:
            m.observe(1,cloud())
            job=Future()
            job.set_exception(RuntimeError('worker failed'))
            m._job=m._version(),job
            self.assertEqual(m.observe(2,cloud()).timestamp_ns,2)
            self.assertEqual(len(m.scene()['trajectory']),2)
            self.assertEqual(m.refinement_failures,1)
            with self.assertRaisesRegex(ValueError,'worker failed'):
                m.flush()
            self.assertIsNone(m.flush())

    def test_failed_background_submit_does_not_report_committed_observation_as_failure(self):
        with MetricMap(':memory:','k',max_frames=8,loop_interval=1) as m:
            with patch.object(m,'_schedule',side_effect=RuntimeError('submit failed')):
                self.assertEqual(m.observe(1,cloud()).timestamp_ns,1)
                self.assertEqual(m.observe(2,cloud()).timestamp_ns,2)
            self.assertEqual(len(m.scene()['trajectory']),2)
            self.assertEqual(m.refinement_failures,2)
            with self.assertRaisesRegex(ValueError,'submit failed'):
                m.flush()
            self.assertIsNone(m.flush())

    def test_no_revisit_for_continuous_visibility_and_no_silent_truncation(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/'map.db'
            with MetricMap(path,'k') as m:
                for i in range(12):
                    m.observe(i+1, {k:v-[i*.1,0,0] for k,v in cloud().items()})
                result = m.optimize()
                self.assertEqual((result.loops,result.covisibility),(0,9))
            for limit in [dict(max_frames=6),dict(max_points=8)]:
                with self.assertRaises(ValueError):
                    MetricMap(path,'k',**limit)

    def test_worker_does_not_lock_writer_and_stale_revision_is_discarded(self):
        from threading import Event
        from aerospatial_tools.map_refinement import refine
        started, release = Event(), Event()
        def busy(db, tolerance):
            started.set()
            self.assertTrue(release.wait(5))
            return refine(db,tolerance)
        with MetricMap(':memory:','k',max_frames=10,loop_interval=4) as m:
            with patch('aerospatial_tools.map_refinement.refine',side_effect=busy):
                loop(m)
                try:
                    self.assertTrue(started.wait(5))
                    self.assertFalse(m.db.in_transaction)
                    m.observe(5,cloud())
                    self.assertEqual(len(m.scene()['trajectory']),5)
                finally:
                    release.set()
                m.flush()
                self.assertGreaterEqual(m.discarded,1)


class SurfaceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        with MetricMap(self.path/'map.db', 'lens') as m:
            m.observe(1, cloud())
            m.observe(2, cloud())
            self.scene = m.scene()
        self.depth = np.full((4, 6), 2., dtype=np.float32)
        self.k = (10, 10, 2, 1)

    def mesh(self, **kwargs):
        return reconstruct(self.scene, [(1, self.depth), (2, self.depth)], self.k, step=1, **kwargs)

    def test_surface_fusion_topology_and_cli(self):
        mesh = self.mesh()
        self.assertEqual((len(mesh.vertices), len(mesh.faces)), (24, 30))
        self.assertTrue((mesh.hits == 2).all())
        self.assertEqual(len(set(map(tuple, np.sort(mesh.faces, axis=1)))), 30)
        for i in (1, 2):
            np.save(self.path/f'{i}.npy', self.depth)
        out = self.path/'mesh.ply'
        result = subprocess.run([sys.executable, '-m', 'aerospatial_tools.dense_mesh',
            str(self.path/'map.db'), str(self.path), str(out), '--calibration', 'lens',
            '--step', '1', '--intrinsics', *map(str, self.k)], check=True, capture_output=True)
        self.assertIn(b'30 faces', result.stdout)
        self.assertIn('element face 30', out.read_text())
        with self.assertRaises(FileExistsError):
            mesh.save(out)

    def test_sampling_never_bridges_unsampled_trench_or_ridge(self):
        for value in (np.nan,0,4,np.inf):
            d = np.full((5,5),2.)
            d[:,1] = value
            mesh = reconstruct(self.scene,[(1,d),(2,d)],self.k,step=2)
            self.assertEqual(len(mesh.faces),4)
            self.assertTrue((mesh.vertices[mesh.faces,0] >= 0).all())

    def test_occlusions_and_invalid_depth(self):
        self.depth[:, 3:] += 1
        self.depth[0, 0] = np.nan
        self.depth[-1, -1] = np.inf
        mesh = self.mesh()
        self.assertEqual(len(mesh.vertices), 22)
        self.assertTrue(np.isfinite(mesh.vertices).all())
        self.assertEqual(len(mesh.faces), 22)
        self.assertLess(np.ptp(mesh.vertices[mesh.faces, 2], axis=1).max(), .001)
        self.depth[:] = 0
        with self.assertRaises(ValueError):
            self.mesh()

    def test_rejects_mismatch_improper_transform_and_overflow(self):
        for kwargs in ({'max_vertices': 10}, {'max_faces': 4}, {'backend': 'unknown'}):
            with self.assertRaises(ValueError):
                self.mesh(**kwargs)
        for times in ([1], [1, 3], [1, 2, 3]):
            with self.assertRaises(ValueError):
                reconstruct(self.scene, [(i, self.depth) for i in times], self.k)
        with self.assertRaises(ValueError):
            transform_points([[1, 2, 3]], -np.eye(3), [0, 0, 0])
        with patch.dict(sys.modules, {'aerospatial_tools.cuda_geometry': None}):
            with self.assertRaises(RuntimeError):
                self.mesh(backend='cuda')


@unittest.skipUnless(os.environ.get('NUMBA_ENABLE_CUDASIM') == '1' or
                     os.environ.get('AEROSPATIAL_TEST_CUDA') == '1', 'CUDA or simulator required')
class CudaParity(unittest.TestCase):
    def test_project_and_transform(self):
        from numba import cuda, config
        if os.environ.get('AEROSPATIAL_TEST_CUDA') == '1':
            self.assertFalse(config.ENABLE_CUDASIM)
            self.assertTrue(cuda.is_available())
        else:
            self.assertTrue(config.ENABLE_CUDASIM)
        r = Rotation.from_rotvec([.2, -.5, .9]).as_matrix()
        t = np.array([2., -.25, 3.])
        p = np.random.default_rng(3).normal(size=(137, 3))
        np.testing.assert_allclose(transform_points(p, r, t, backend='cuda'), p @ r.T + t, atol=1e-10)
        depth = np.linspace(.1, 12, 17*19).reshape(17, 19)
        depth[0, ::2] = [0, np.nan, np.inf, -1, 101, .05, 100, .1, 1, 4]
        for step in (1, 2):
            args = depth, (200, 210, 9.2, 8.25), r, t
            np.testing.assert_allclose(project(*args, step=step, backend='cuda'),
                                       project(*args, step=step), atol=1e-10, equal_nan=True)


@unittest.skipUnless(os.getenv('AEROSPATIAL_SDK'), 'native SDK required')
class VisualInertialTests(unittest.TestCase):
    origin = 2**60 + 3
    offset = 4000000

    def setUp(self):
        self.m = self.enter_map()
        self.m.observe(self.origin, cloud())
        self.body = np.eye(4)
        self.body[:3, 3] = [12, 4, 1]
        self.cam = np.eye(4)
        self.cam[:3, 3] = [.3, .1, .05]
        self.cam[:3, :3] = Rotation.from_rotvec([.3, .6, .5]).as_matrix()

    def enter_map(self):
        mapping = MetricMap(':memory:', 'rig')
        self.addCleanup(mapping.db.close)
        return mapping

    def make(self, calibration='rig'):
        f = VisualInertial(os.environ['AEROSPATIAL_SDK'], self.m, calibration=calibration,
            enu_from_body=self.body, body_from_camera=self.cam, initial_std=[1, .1, .01, .001, .001],
            noise=[.1, .01, .001, .001, .05], camera_offset_ns=self.offset,
            position_std_m=.01, maximum_nis=16)
        self.addCleanup(f.close)
        return f

    def feed(self, f, i):
        f.imu(self.origin+self.offset+i*10000000, [0,0,9.80665], [0,0,0])

    def test_rotating_lever_arm_and_delay_match_in_order(self):
        a, b = self.make(), self.make()
        delta = np.eye(4)
        delta[:3, :3] = Rotation.from_rotvec([0, 0, .2]).as_matrix()
        delta[:3, 3] = [.12, -.03, .04]
        motion = np.linalg.inv(self.cam) @ delta @ self.cam
        time = self.origin+30000000
        self.m.observe(time, {k:(v-motion[:3,3])@motion[:3,:3] for k,v in cloud().items()})
        for i in range(1, 11):
            self.feed(a, i)
            self.feed(b, i)
            if i == 3:
                a.correct(time)
        b.correct(time)
        x, y = a.snapshot(), b.snapshot()
        self.assertEqual((x.predicted, x.corrected, x.healthy), (10, 1, True))
        np.testing.assert_allclose(x.position_enu, [12.12, 3.97, 1.04], atol=.0001)
        np.testing.assert_array_equal(x.position_enu, y.position_enu)
        np.testing.assert_array_equal(x.covariance, y.covariance)
        self.assertGreater(np.linalg.eigvalsh(x.covariance).min(), 0)
        with self.assertRaises(ValueError):
            b.correct(time)

    def test_candidate_rejection_cannot_leak_to_export(self):
        f = self.make()
        self.feed(f,1)
        t = self.origin + 5000000
        self.m.observe(t,{**{k:v-[50,0,0] for k,v in cloud().items()},'bad':[0,1,2]},
                       descriptors={'bad':b'x'*32})
        self.assertEqual(len(self.m.scene()['trajectory']),1)
        with self.assertRaisesRegex(ValueError,'outlier'):
            f.correct(t)
        self.assertEqual(self.m.db.execute("SELECT status FROM visual_review WHERE time_ns=?",(t,)).fetchone()[0],'rejected')
        self.assertEqual(len(self.m.scene()['trajectory']),1)
        self.assertNotIn('bad',[p['id'] for p in self.m.scene()['points']])
        self.m.observe(t+5000000,{**cloud(),'bad':[1,2,3]},descriptors={'bad':b'y'*32})
        f.correct(t+5000000)
        self.assertEqual(len(self.m.scene()['trajectory']),2)
        self.assertTrue(all(p['hits']==2 for p in self.m.scene()['points'] if p['id']!='bad'))
        row = self.m.db.execute("SELECT hits,descriptor FROM confirmed_points WHERE id='bad'").fetchone()
        self.assertEqual(row,(1,b'y'*32))

    def test_database_rejection_rolls_back_filter_and_allows_35ms_retry(self):
        import sqlite3
        f = self.make()
        for i in range(1,6):
            self.feed(f,i)
        t = self.origin+35000000
        self.m.observe(t,cloud())
        with self.assertRaisesRegex(ValueError,'uncertainty'):
            f.correct(t,time_error_ns=3_000_000)
        self.m.db.execute("CREATE TRIGGER fail BEFORE UPDATE ON confirmed_points BEGIN SELECT RAISE(ABORT,'fail'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            f.correct(t)
        self.assertEqual(f.snapshot().corrected,0)
        self.m.db.execute('DROP TRIGGER fail')
        f.correct(t)
        self.assertEqual(f.snapshot().corrected,1)

    def test_gap_and_inconsistent_measurements_fail_closed(self):
        with self.assertRaises(ValueError):
            self.make('wrong')
        f = self.make()
        self.feed(f, 1)
        for dt in (5000000, 10000000):
            self.m.observe(self.origin+dt, {k:v-100 for k,v in cloud().items()})
            with self.assertRaises(ValueError):
                f.correct(self.origin+dt)
        self.assertEqual(f.snapshot().outliers, 2)
        np.testing.assert_allclose(f.snapshot().position_enu, [12,4,1])
        with self.assertRaises(ValueError):
            self.feed(f, 30)
        self.assertFalse(f.snapshot().healthy)
        f.close()
        with self.assertRaises(RuntimeError):
            f.snapshot()

    def test_complete_refined_map_imu_replay_and_mesh(self):
        rng = np.random.default_rng(17)
        xyz = rng.uniform([-1, -1, 1], [1, 1, 3], (90, 3))
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/'rig.db'
            with MetricMap(path, 'demo', max_frames=64, loop_interval=16, tolerance_m=.04) as m:
                for i in range(32):
                    local = xyz - [.1*(i*.05)**2, 0, 0]
                    if i:
                        local += rng.normal(0, .001, xyz.shape)
                        local[:10] += .5
                    pose = m.observe(self.origin+50000000*i, {str(k):x for k,x in enumerate(local)})
                    if i:
                        self.assertEqual((pose.inliers, pose.rejected), (80, 10))
                self.assertEqual(m.last_refinement.frames, 32)
                self.assertLessEqual(m.last_refinement.after_m, m.last_refinement.before_m+1e-8)
            with MetricMap(path, 'demo') as m:
                with VisualInertial(os.environ['AEROSPATIAL_SDK'], m, calibration='demo',
                        enu_from_body=np.eye(4), body_from_camera=np.eye(4),
                        initial_std=[.1,.1,.1,.001,.001], noise=[.02,.01,.0001,.0001,.05],
                        camera_offset_ns=0, position_std_m=.01, maximum_nis=16) as vio:
                    for i in range(1,32):
                        for j in range(5):
                            vio.imu(self.origin+((i-1)*5+j+1)*10000000, [.2,0,9.80665], [0,0,0])
                        vio.correct(self.origin+i*50000000)
                        estimate = vio.snapshot()
                        error = np.asarray(estimate.position_enu)-[.1*(i*.05)**2, 0, 0]
                        self.assertLess(np.linalg.norm(error), .002)
                    self.assertEqual((estimate.predicted, estimate.corrected, estimate.healthy), (155,31,True))
                depth = np.full((120,160), 2., dtype=np.float32)
                depth[20:45,60:90] = 3
                depth[10:17,:] = np.nan
                frames = ((self.origin+50000000*i,depth) for i in range(32))
                mesh = reconstruct(m.scene(), frames, (160,160,80,60), step=4)
                mesh.save(Path(root)/'mesh.ply')
                self.assertGreater(len(mesh.faces), 1500)
                self.assertLess(mesh.faces.max(), len(mesh.vertices))
                self.assertLess(np.ptp(mesh.vertices[mesh.faces,2], axis=1).max(), .1)
