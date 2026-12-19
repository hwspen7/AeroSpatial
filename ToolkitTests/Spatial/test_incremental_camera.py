"""Regression coverage for incremental VIO and independent stereo scale."""
from pathlib import Path
import importlib.util
import json
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

try:
    import numpy as np
    import scipy
except ImportError as exc:
    raise unittest.SkipTest('requires mapping extras') from exc

from aerospatial_tools.camera_replay import replay
from aerospatial_tools.incremental_vio import CalibratedFrame, IncrementalVIO, StereoObservation
from aerospatial_tools.stereo_depth import feature_depth, rectified_depth


class IncrementalCameraTests(unittest.TestCase):
    def setUp(self):
        self.k = np.array([150., 150., 96., 64.])
        self.eye = np.eye(4)
        self.world = np.random.default_rng(12).uniform([-.8, -.5, 2], [.8, .5, 4], (50, 3))
        self.times = 1 + np.arange(8)*100_000_000
        self.samples = 1 + np.arange(71)*10_000_000
        self.imu = np.tile([0., 0., 9.80665, 0., 0., 0.], (len(self.samples), 1))

    def project(self, index):
        xyz = self.world - [index*.02, 0, 0]
        return xyz[:, :2]/xyz[:, 2, None]*self.k[:2]+self.k[2:]

    def frame(self, i):
        im = np.full((128, 192), i, np.uint8)
        z = np.full(im.shape, np.nan)
        x, y = np.rint(self.project(i)).astype(int).T
        # Pixel collisions are eliminated from the synthetic observations.
        keep = self.indices(i)
        z[y[keep], x[keep]] = self.world[keep, 2]
        return CalibratedFrame(self.times[i]+500, self.times[i], 200, im, self.eye, z)

    def indices(self, i):
        xy = np.rint(self.project(i)).astype(int)
        _, ids, count = np.unique(xy, axis=0, return_index=True, return_counts=True)
        return ids[count==1]

    def track(self, images):
        ids = [int(im[0, 0]) for im in images]
        return np.array([self.project(i)[self.indices(ids[0])] for i in ids])

    def test_camera_command_rejects_unproven_live_input_and_marks_accepted_replay(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            inbox, trusted = root / 'inbox', root / 'trusted'
            inbox.mkdir()
            trusted.mkdir()
            calibration = 'clock-negative-probe'
            (trusted / 'source.json').write_text(json.dumps({
                'schema': 'aerospatial.live-camera-source/1', 'capture_id': 'test-rig',
                'calibration': calibration, 'left_clock': 'independent-test-camera', 'right_clock': None,
                'imu': dict(source_clock='independent-test-imu', calibration_revision='enrolled-fit',
                            source_anchor_ns=70_000_001, host_anchor_ns=90_000_001, drift_ppb=20_000,
                            drift_uncertainty_ppb=1_000, anchor_uncertainty_ns=20_000,
                            source_first_ns=60_000_001, source_last_ns=1_000_000_001,
                            holdout=dict(source_ns=170_000_001, host_ns=190_002_001, uncertainty_ns=200)),
            }), encoding='utf-8')
            texture = np.random.default_rng(23).integers(0, 256, (128, 192), np.uint8)
            times = [100_000_001, 200_000_001]

            def frame(index):
                return dict(receipt_ns=[times[index]+500_000], exposure_ns=[times[index]],
                            uncertainty_ns=[50_000], luma=np.roll(texture, -3*index, axis=1)[None],
                            body_from_camera=self.eye[None], calibration=calibration,
                            depth_m=np.full((1, *texture.shape), 2., dtype=np.float32))

            initial = inbox / 'anchor.npz'
            np.savez(initial, **frame(0), clock_domain='host-monotonic', imu_mount='rig-body',
                     intrinsics=self.k, enu_from_body0=self.eye, velocity0=[.4, 0, 0], bias0=np.zeros(6))
            np.savez(inbox / 'next.npz', **frame(1),
                     imu_ns=100_000_001+10_000_000*np.arange(21),
                     imu=np.tile([0., 0., 9.80665, 0., 0., 0.], (21, 1)))
            base = [sys.executable, '-m', 'aerospatial_tools.camera_stream', str(initial), str(inbox)]
            live = subprocess.run([*base, '--live-proof-directory', str(trusted)], input='next.npz\n',
                                  capture_output=True, text=True, timeout=30)
            self.assertNotEqual(live.returncode, 0)
            self.assertIn('anchor.clock.json', live.stderr)
            self.assertFalse(live.stdout.strip(), 'a missing live timing proof cannot publish an observation')
            replay = subprocess.run([*base, '--replay'], input='next.npz\n',
                                    capture_output=True, text=True, timeout=30, check=True)
            result, = map(json.loads, replay.stdout.splitlines())
            self.assertEqual(result['status'], 'accepted')
            self.assertEqual(result['timing_provenance']['mode'], 'unverified-replay')
            self.assertFalse(result['timing_provenance']['hardware_attested'])
            self.assertEqual(result['exposure_ns'], [str(times[1])])

    def test_multiple_batches_preserve_origin_and_report_each_frame_once(self):
        first = self.frame(0)
        engine = IncrementalVIO(self.k, first, self.eye, [.2, 0, 0], np.zeros(6), self.track)
        first.depth_m[:] = np.nan
        first.image[:] = 10
        early, _ = engine.advance([self.frame(i) for i in range(1, 6)], self.samples, self.imu)
        late, _ = engine.advance([self.frame(i) for i in range(6, 8)], self.samples, self.imu)
        np.testing.assert_allclose(np.concatenate([early, late])[:, 0, 3],
                                   np.arange(1, 8)*.02, atol=2e-6)

    def test_missing_imu_and_duplicate_batches_do_not_advance_state(self):
        engine = IncrementalVIO(self.k, self.frame(0), self.eye, [.2, 0, 0], np.zeros(6), self.track)
        frame = self.frame(1)
        with self.assertRaisesRegex(ValueError, 'inertial coverage'):
            engine.advance([frame], self.samples[1:], self.imu[1:])
        p, _ = engine.advance([frame], self.samples, self.imu)
        self.assertAlmostEqual(p[0, 0, 3], .02, places=6)
        with self.assertRaisesRegex(ValueError, 'ordering'):
            engine.advance([frame], self.samples, self.imu)
        with self.assertRaisesRegex(ValueError, 'one to five'):
            engine.advance([self.frame(2)]*6, self.samples, self.imu)
        p, _ = engine.advance([self.frame(2)], self.samples, self.imu)
        self.assertAlmostEqual(p[0, 0, 3], .04, places=6)

    def test_expired_batch_is_not_published_and_can_retry_same_observation(self):
        engine = IncrementalVIO(self.k, self.frame(0), self.eye, [.2, 0, 0], np.zeros(6), self.track)
        args = ([self.frame(1)], self.samples, self.imu)
        with patch('aerospatial_tools.incremental_vio.perf_counter_ns', side_effect=[0, 101]):
            with self.assertRaisesRegex(ValueError, 'compute budget'):
                engine.advance(*args, max_compute_ns=100)
        with patch('aerospatial_tools.incremental_vio.perf_counter_ns', side_effect=[101]):
            with self.assertRaisesRegex(ValueError, 'before estimation'):
                engine.advance(*args, deadline_ns=100)
        with patch('aerospatial_tools.incremental_vio.perf_counter_ns', side_effect=[1, 101]):
            with self.assertRaisesRegex(ValueError, 'service deadline'):
                engine.advance(*args, deadline_ns=100)
        with patch('aerospatial_tools.incremental_vio.perf_counter_ns', side_effect=[0, 100]):
            poses, _ = engine.advance(*args, max_compute_ns=100, deadline_ns=100)
        self.assertAlmostEqual(poses[0, 0, 3], .02, places=6)

    def test_tracker_cannot_mutate_anchor_or_caller_frames_on_rejection(self):
        def write_then_fail(images):
            for im in images:
                im[:] = 250
            return []
        engine = IncrementalVIO(self.k, self.frame(0), self.eye, [.2, 0, 0], np.zeros(6), write_then_fail)
        frame = self.frame(1)
        with self.assertRaisesRegex(ValueError, 'pixel tracks'):
            engine.advance([frame], self.samples, self.imu)
        np.testing.assert_array_equal(frame.image, np.ones_like(frame.image))
        engine._track = self.track
        result, _ = engine.advance([frame], self.samples, self.imu)
        self.assertAlmostEqual(result[0, 0, 3], .02, places=6)

    def test_sparse_stereo_depth_rejects_ambiguous_and_missing_matches(self):
        rng = np.random.default_rng(18)
        left = rng.integers(0, 256, (128, 192), np.uint8)
        points = np.array([(x, y) for y in range(12, 115, 15) for x in range(24, 176, 15)])
        for disparity in (4, 8, 12, 24, 36, 48):
            with self.subTest(disparity=disparity):
                right = np.roll(left, -disparity, axis=1)
                perturbed = np.clip(right.astype(float)+rng.normal(0,2,right.shape)+6,0,255).astype(np.uint8)
                depth = feature_depth(left, perturbed, points, fx=160., baseline_m=.15)
                supported = depth[np.isfinite(depth)]
                self.assertGreater(len(supported), len(points)*.6)
                self.assertAlmostEqual(float(np.median(supported)), 24/disparity, delta=.04)
        for period, offset in [(8,20), (16,28), (32,44)]:
            tile = rng.integers(0, 256, (128, period), np.uint8)
            repeated = np.tile(tile, (1, 1+192//period))[:, :192]
            ambiguous = feature_depth(repeated, np.roll(repeated,-offset,axis=1), points,
                                      fx=160.,baseline_m=.15)
            self.assertFalse(np.isfinite(ambiguous).any())
        self.assertFalse(np.isfinite(feature_depth(left,left,points,fx=160.,baseline_m=.15)).any())

    def test_sparse_reverse_check_keeps_interleaved_output_order(self):
        rng = np.random.default_rng(52)
        left = rng.integers(0, 256, (96, 192), np.uint8)
        right = np.roll(left, -16, axis=1)
        points = np.array([(1, 15), (60, 20), (75, 0), (106, 34),
                           (190, 50), (102, 75), (40, 200), (60, 20)])
        depths = feature_depth(left, right, points, fx=160., baseline_m=.15)
        np.testing.assert_array_equal(np.isfinite(depths),
                                      [False, True, False, True, False, True, False, True])
        np.testing.assert_allclose(depths[np.isfinite(depths)], 1.5, atol=.03, rtol=0)
        self.assertEqual(depths[1], depths[-1])

    @unittest.skipUnless(importlib.util.find_spec('cv2'), 'requires OpenCV')
    def test_sparse_worker_uses_calibrated_pair_and_keeps_anchor_after_skew(self):
        import io
        from aerospatial_tools.camera_stream import serve

        t = self.times[:2]
        left = np.random.default_rng(23).integers(0, 256, (128, 192), np.uint8)
        right = np.roll(left,-12,axis=1)
        def pair(index, offset=0):
            stamp=t[index:index+1]
            return dict(receipt_ns=stamp+5_000_000, exposure_ns=stamp, uncertainty_ns=np.array([200]),
                        luma=left[None], body_from_camera=self.eye[None], right_luma=right[None],
                        right_exposure_ns=stamp+offset, right_uncertainty_ns=np.array([200]))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            initial=root/'initial.npz'
            np.savez(initial, **pair(0), clock_domain='host-monotonic', imu_mount='rig-body',
                     calibration='stereo-v1', intrinsics=self.k, enu_from_body0=self.eye,
                     velocity0=np.zeros(3), bias0=np.zeros(6), stereo_baseline_m=.16)
            for name, skew in [('bad',3_000_000),('good',0)]:
                np.savez(root/(name+'.npz'), **pair(1,skew), calibration='stereo-v1',
                         imu_ns=self.samples, imu=self.imu)
            out=io.StringIO()
            serve(initial,root,io.StringIO('bad.npz\ngood.npz\n'),out)
            import json
            bad,good=map(json.loads,out.getvalue().splitlines())
            self.assertEqual(bad['status'],'rejected')
            self.assertEqual(good['status'],'accepted')
            self.assertEqual(good['scale'],'calibrated-sparse-stereo-m')
            self.assertGreaterEqual(good['inliers'],12)

    @unittest.skipUnless(importlib.util.find_spec('cv2'), 'requires OpenCV')
    def test_stereo_scale_and_replay_provenance(self):
        left = np.random.default_rng(5).integers(0, 256, (128, 192), np.uint8)
        right = np.zeros_like(left)
        disparity = 12
        right[:, :-disparity] = left[:, disparity:]
        baseline = .16
        z = rectified_depth(left, right, fx=self.k[0], baseline_m=baseline)
        self.assertTrue(np.isnan(z[:, :disparity]).all())
        self.assertGreater(np.count_nonzero(np.isfinite(z)), z.size // 5)
        self.assertAlmostEqual(float(np.nanmedian(z)), 2., places=2)
        z2 = rectified_depth(left, right, fx=self.k[0], baseline_m=baseline*2)
        np.testing.assert_allclose(z2[np.isfinite(z)], 2*z[np.isfinite(z)])
        times = self.times[:3]
        with tempfile.TemporaryDirectory() as tmp:
            clip = Path(tmp)/'left.asluma'
            with clip.open('wb') as f:
                for t in times:
                    f.write(struct.pack('<8sQQQ', b'ASLUMA01', int(t)+500, 192, 128))
                    f.write(left.tobytes())
            inputs = dict(calibration='synthetic-stereo-v1', resolution_wh=[192, 128], intrinsics=self.k,
                          receipt_ns=times+500, exposure_ns=times, uncertainty_ns=np.array([200]*3),
                          clock_domain='host-monotonic', imu_mount='aircraft-body',
                          imu_ns=self.samples, imu=self.imu,
                          enu_from_body0=self.eye, velocity0=np.zeros(3), bias0=np.zeros(6),
                          body_from_camera=np.repeat(self.eye[None], len(times), axis=0),
                          right_exposure_ns=times, right_uncertainty_ns=np.full(len(times), 200),
                          stereo_baseline_m=baseline,
                          right_luma=np.repeat(right[None], len(times), axis=0))
            scene, mesh = replay(clip, inputs)
            self.assertEqual(len(scene['trajectory']), 3)
            self.assertEqual(scene['scale'], 'calibrated-stereo-baseline-m')
            self.assertTrue(scene['metric'])
            self.assertIsNotNone(mesh)
            with self.assertRaisesRegex(ValueError, 'not synchronized'):
                replay(clip, dict(inputs, right_exposure_ns=times+3_000_000))
            with self.assertRaisesRegex(ValueError, 'not synchronized'):
                replay(clip, dict(inputs, right_uncertainty_ns=np.full(len(times), 2_000_000)))
            with self.assertRaisesRegex(ValueError, 'exactly one'):
                replay(clip, dict(inputs, depth_m=np.ones((3, 128, 192))))
            del inputs['right_exposure_ns']
            with self.assertRaisesRegex(ValueError, 'exactly one'):
                replay(clip, inputs)

    @unittest.skipUnless(importlib.util.find_spec('cv2'), 'requires OpenCV')
    def test_repeated_pattern_alias_is_not_trusted_as_metric_depth(self):
        h, w = 128, 256
        rng = np.random.default_rng(8)
        for period, offset in [(8, 20), (16, 28), (32, 44)]:
            with self.subTest(period=period, offset=offset):
                tile = rng.integers(0, 256, (h, period), np.uint8)
                left = np.tile(tile, (1, 1+w//period))[:, :w]
                right = np.roll(left, -offset, axis=1)
                depth = rectified_depth(left, right, fx=180., baseline_m=.16)
                self.assertEqual(np.count_nonzero(np.isfinite(depth)), 0)

    @unittest.skipUnless(importlib.util.find_spec('cv2'), 'requires OpenCV')
    def test_stereo_rejects_missing_geometry_and_preserves_unique_matches(self):
        left = np.random.default_rng(3).integers(0, 256, (128, 256), np.uint8)
        for disparity in (4, 8, 12, 24, 36, 48):
            with self.subTest(disparity=disparity):
                right = np.zeros_like(left)
                right[:, :-disparity] = left[:, disparity:]
                z = rectified_depth(left, right, fx=180., baseline_m=.16)
                self.assertGreater(np.count_nonzero(np.isfinite(z)), 2000)
                self.assertAlmostEqual(float(np.nanmedian(z)), 28.8/disparity, delta=.025)
        blank = np.zeros_like(left)
        for image in (left, blank):
            self.assertFalse(np.isfinite(rectified_depth(image, image, fx=180., baseline_m=.16)).any())
        for baseline in (0., -.16, float('nan'), 3.):
            with self.assertRaises(ValueError):
                rectified_depth(left, left, fx=180., baseline_m=baseline)

    @unittest.skipUnless(importlib.util.find_spec('cv2'), 'requires OpenCV')
    def test_explicit_reset_requires_a_new_anchor_and_reports_a_distinct_frame(self):
        import io
        import json
        from aerospatial_tools.camera_stream import serve

        t=self.times[:4]
        image=np.random.default_rng(72).integers(0,256,(128,192),np.uint8)
        def frame(index):
            return dict(receipt_ns=t[index:index+1]+500, exposure_ns=t[index:index+1],
                        uncertainty_ns=np.array([200]), luma=image[None],
                        body_from_camera=self.eye[None],depth_m=np.full((1,128,192),2.,np.float32))
        def initial(index, label):
            body=self.eye.copy()
            body[0,3]=10.*index
            return dict(**frame(index),clock_domain='host-monotonic',imu_mount='rig-body',
                        calibration=label,intrinsics=self.k,enu_from_body0=body,
                        velocity0=np.zeros(3),bias0=np.zeros(6))
        with tempfile.TemporaryDirectory() as temp:
            inbox=Path(temp)
            np.savez(inbox/'initial.npz',**initial(0,'cal-v1'))
            np.savez(inbox/'new.npz',**initial(2,'cal-v2'))
            np.savez(inbox/'first.npz',**frame(1),calibration='cal-v1',imu_ns=self.samples,imu=self.imu)
            np.savez(inbox/'after.npz',**frame(3),calibration='cal-v2',imu_ns=self.samples,imu=self.imu)
            log=io.StringIO()
            serve(inbox/'initial.npz',inbox,io.StringIO(
                  'first.npz\nreset:initial.npz\nreset:new.npz\nfirst.npz\nafter.npz\n'),log,allow_reset=True)
            results=[json.loads(line) for line in log.getvalue().splitlines()]
            self.assertEqual([row['status'] for row in results],
                             ['accepted','rejected','reset','rejected','accepted'])
            self.assertEqual([results[i]['segment'] for i in (0,2,4)],[1,2,2])
            self.assertEqual(results[2]['anchor_exposure_ns'],str(t[2]))
            self.assertAlmostEqual(results[4]['pose_matrices'][0][0][3],0.,places=5)
            disabled=io.StringIO()
            serve(inbox/'initial.npz',inbox,io.StringIO('reset:new.npz\n'),disabled)
            self.assertEqual(json.loads(disabled.getvalue())['status'],'rejected')

    @unittest.skipUnless(importlib.util.find_spec('cv2'), 'requires OpenCV')
    def test_worker_emits_and_can_retry_before_end_of_stream(self):
        import json
        import queue
        import subprocess
        import sys
        import threading

        image = np.random.default_rng(9).integers(0, 256, (128, 192), np.uint8)
        t = self.times[:2]

        def frames(index):
            return dict(receipt_ns=t[index:index+1]+500, exposure_ns=t[index:index+1],
                        uncertainty_ns=np.array([200]), luma=image[None],
                        body_from_camera=self.eye[None],
                        depth_m=np.full((1, 128, 192), 2., dtype=np.float32))

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            initial = folder/'initial.npz'
            np.savez(initial, **frames(0), clock_domain='host-monotonic',
                     imu_mount='rig-body', calibration='worker-v1', intrinsics=self.k,
                     enu_from_body0=self.eye, velocity0=np.zeros(3), bias0=np.zeros(6))
            for name, stamps, imu in (('bad', self.samples[1:], self.imu[1:]),
                                       ('good', self.samples, self.imu)):
                np.savez(folder/(name+'.npz'), **frames(1), calibration='worker-v1',
                         imu_ns=stamps, imu=imu)

            (folder/'damaged.npz').write_bytes(b'PK\x03\x04bad archive')
            with (folder/'mislabeled.npz').open('wb') as f:
                np.save(f, np.zeros(1))
            np.savez_compressed(folder/'compressed.npz', **frames(1), calibration='worker-v1',
                                imu_ns=self.samples, imu=self.imu)

            from zipfile import ZipFile
            from io import BytesIO
            bogus = BytesIO()
            np.lib.format.write_array_header_1_0(
                bogus, dict(descr='<f8', fortran_order=False, shape=(1, 128, 192)))
            with ZipFile(folder/'good.npz') as source, ZipFile(folder/'bad_shape.npz', 'w') as target:
                for member in source.namelist():
                    target.writestr(member, bogus.getvalue() if member == 'depth_m.npy' else source.read(member))
            with subprocess.Popen([sys.executable, '-m', 'aerospatial_tools.camera_stream',
                                   str(initial), str(folder)], text=True, stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
                pending = queue.Queue()
                reader = threading.Thread(target=lambda: [pending.put(line) for line in child.stdout],
                                          daemon=True)
                reader.start()
                try:
                    for name, state in [('damaged', 'rejected'), ('mislabeled', 'rejected'),
                                        ('x'*4096, 'rejected'), ('bad_shape', 'rejected'),
                                        ('bad', 'rejected'), ('compressed', 'accepted'), ('good', 'rejected')]:
                        child.stdin.write(name+'.npz\n')
                        child.stdin.flush()
                        message = json.loads(pending.get(timeout=15))
                        self.assertEqual(message['status'], state)
                        if state == 'accepted':
                            self.assertEqual(message['exposure_ns'], [str(t[1])])
                            self.assertGreaterEqual(message['inliers'], 12)
                finally:
                    child.stdin.close()
                    try:
                        child.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait(timeout=10)
                    reader.join(timeout=5)
                self.assertEqual(child.returncode, 0, child.stderr.read())
