"""Descriptor and geometric falsification of read-only map relocalization."""
import contextlib
import json
from pathlib import Path
import subprocess
import sys
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

try:
    import cv2
    import numpy as np
    from scipy.spatial.transform import Rotation
except ImportError as exc:
    raise unittest.SkipTest('requires mapping extras') from exc

from aerospatial_tools.landmark_search import rgbd_features
from aerospatial_tools.metric_slam import MetricMap, _register


class RelocalizationTests(unittest.TestCase):
    def setUp(self):
        area=tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.path=Path(area.name)/'landmarks.sqlite3'
        self.rng=np.random.default_rng(13059)
        self.xyz=self.rng.uniform([-2,-1,1],[2,1,4],(64,3))
        self.desc=self.rng.integers(0,256,(64,32),np.uint8)
        self.ids=[f'point-i{i:04}' for i in range(len(self.xyz))]
        self.points=dict(zip(self.ids,self.xyz))
        self.descriptors=dict(zip(self.ids,map(bytes,self.desc)))
        cv2.setNumThreads(1)

    def seed_map(self, *, visits=2):
        with MetricMap(self.path,'survey-v1') as m:
            for t in range(1,visits+1):
                m.observe(t,self.points,descriptors=self.descriptors)

    def test_reopened_map_recovers_noisy_se3_without_landmark_ids_or_writes(self):
        self.seed_map()
        original=self.path.read_bytes()
        with MetricMap(self.path,'survey-v1') as m:
            initial=m._version()
            for seed in range(24):
                q=np.random.default_rng(seed)
                rot=Rotation.random(random_state=q).as_matrix()
                t=q.uniform(-3,3,3)
                order=q.permutation(64)
                xyz=(self.xyz[order]-t)@rot+q.normal(0,.002,(64,3))
                xyz[:9]+=q.uniform(.25,.8,(9,3))
                descriptors=self.desc[order].copy()
                descriptors[:, :3] ^= np.uint8(1)
                # New scene features can be present if a stable portion overlaps.
                image=np.vstack([xyz,q.uniform(-1,1,(24,3))])
                words=np.vstack([descriptors,q.integers(0,256,(24,32),np.uint8)])
                rec=m.relocalize_features(10+seed,image,words,calibration='survey-v1')
                self.assertGreaterEqual(rec.inliers,55)
                self.assertLess(np.linalg.norm(rec.position-t),.005)
                self.assertLess(Rotation.from_matrix(rec.rotation@rot.T).magnitude(),.004)
                self.assertLess(rec.rms_m,.005)
                self.assertEqual(rec.inliers+rec.rejected,len(words))
                self.assertEqual(rec.added,0)
            self.assertEqual(m._version(),initial)
        self.assertEqual(original,self.path.read_bytes())

    def test_identical_visual_words_in_two_locations_do_not_select_either(self):
        self.seed_map()
        other_ids=[f'duplicate-{i}' for i in range(64)]
        with MetricMap(self.path,'survey-v1') as m:
            for t in (3,4):
                m.observe(t,dict(self.points,**dict(zip(other_ids,self.xyz+[20,0,0]))),
                          descriptors=dict(self.descriptors,**dict(zip(other_ids,map(bytes,self.desc)))))
            with self.assertRaisesRegex(ValueError,'unambiguous'):
                m.relocalize_features(10,self.xyz,self.desc,calibration='survey-v1')
            # A caller with independent trusted world bounds may constrain the query.
            rec=m.relocalize_features(10,self.xyz,self.desc,calibration='survey-v1',
                                      bounds=([-3,-2,0],[3,2,5]))
            self.assertEqual(rec.inliers,64)
            np.testing.assert_allclose(rec.position,[0,0,0],atol=1e-10)

    def test_visual_similarity_alone_cannot_override_3d_geometry(self):
        self.seed_map()
        with MetricMap(self.path,'survey-v1') as m:
            for seed in range(32):
                q=np.random.default_rng(seed)
                xyz=q.uniform(-3,3,(64,3))
                with self.assertRaisesRegex(ValueError,'geometric|consensus'):
                    m.relocalize_features(10+seed,xyz,self.desc,calibration='survey-v1')
            # Same geometry but unrelated looks cannot qualify either.
            unrelated=self.rng.integers(0,256,self.desc.shape,np.uint8)
            with self.assertRaisesRegex(ValueError,'unambiguous'):
                m.relocalize_features(10,self.xyz,unrelated,calibration='survey-v1')
            with self.assertRaisesRegex(ValueError,'calibration mismatch'):
                m.relocalize_features(11,self.xyz,self.desc,calibration='another-rig')
            with self.assertRaisesRegex(ValueError,'bounds'):
                m.relocalize_features(12,self.xyz,self.desc,calibration='survey-v1',bounds=([0,0,0],[0,0,0]))

    def test_one_visit_or_pending_review_cannot_relocalize(self):
        self.seed_map(visits=1)
        with MetricMap(self.path,'survey-v1') as m:
            with self.assertRaisesRegex(ValueError,'verified reference'):
                m.relocalize_features(10,self.xyz,self.desc,calibration='survey-v1')
            m.observe(2,self.points,descriptors=self.descriptors)
            with m.db:
                # Represent a reviewed database with a rejected track and no
                # confirmed metric observations. Candidate data still exists.
                m.db.execute("INSERT INTO visual_review(time_ns,status) VALUES(2,'rejected')")
            self.assertTrue(m.reviewing)
            with self.assertRaisesRegex(ValueError,'verified reference'):
                m.relocalize_features(10,self.xyz,self.desc,calibration='survey-v1')
            with m.db:
                m.db.execute('INSERT INTO confirmed_points SELECT * FROM metric_points')
                m.db.execute('UPDATE metric_points SET descriptor=zeroblob(32)')
            rec=m.relocalize_features(10,self.xyz,self.desc,calibration='survey-v1')
            self.assertEqual(rec.inliers,64)

    def test_resource_cap_and_changed_snapshot_fail_closed(self):
        self.seed_map()
        with MetricMap(self.path,'survey-v1') as m:
            with patch('aerospatial_tools.landmark_search.MAX_REFERENCE',20):
                with self.assertRaisesRegex(ValueError,'reference capacity'):
                    m.relocalize_features(10,self.xyz,self.desc,calibration='survey-v1')
            def another_writer(*args):
                with contextlib.closing(sqlite3.connect(self.path)) as second, second:
                    second.execute('UPDATE metric_points SET hits=hits+1')
                return _register(*args)
            with patch('aerospatial_tools.metric_slam._register',another_writer):
                with self.assertRaisesRegex(ValueError,'map changed'):
                    m.relocalize_features(10,self.xyz,self.desc,calibration='survey-v1')
            self.assertEqual(m.relocalize_features(10,self.xyz,self.desc,calibration='survey-v1').inliers,64)
            with m.db:
                m.db.execute("UPDATE metric_points SET descriptor=x'01' WHERE id=?", (self.ids[0],))
            with self.assertRaisesRegex(ValueError,'invalid stored'):
                m.relocalize_features(11,self.xyz,self.desc,calibration='survey-v1')

    def test_actual_reference_capacity_does_not_hide_duplicate_regions(self):
        self.seed_map()
        with MetricMap(self.path,'survey-v1') as m:
            count=8192-len(self.points)
            other=self.rng.integers(0,256,(count,32),np.uint8)
            with m.db:
                m.db.executemany('INSERT INTO metric_points VALUES(?,50,1,2,2,1,2,?)',
                                 ((f'noise-{i}', d.tobytes()) for i,d in enumerate(other)))
            self.assertEqual(m.relocalize_features(12,self.xyz,self.desc,calibration='survey-v1').inliers,64)
            with m.db:
                m.db.execute("INSERT INTO metric_points VALUES('zzzz',50,1,2,2,1,2,?)",(self.desc[0].tobytes(),))
            with self.assertRaisesRegex(ValueError,'reference capacity'):
                m.relocalize_features(12,self.xyz,self.desc,calibration='survey-v1')
            bounded=m.relocalize_features(12,self.xyz,self.desc,calibration='survey-v1',
                                          bounds=([-3,-2,0],[3,2,5]))
            self.assertEqual(bounded.inliers,64)

    def test_real_orb_pixels_with_translation_and_occlusion(self):
        h,w=240,320
        image=self.rng.integers(0,256,(h,w),np.uint8)
        plane=np.full((h,w),2.,np.float32)
        intrinsics=[180.,180.,w/2,h/2]
        with MetricMap(self.path,'survey-v1',tolerance_m=.025) as m:
            m.rgbd(1,image,plane,intrinsics)
            m.rgbd(2,image,plane,intrinsics)
        translated=cv2.warpAffine(image,np.float32([[1,0,-9],[0,1,0]]),(w,h))
        translated[:, :48]=0
        with MetricMap(self.path,'survey-v1',tolerance_m=.025) as m:
            answer=m.relocalize_rgbd(50,translated,plane,intrinsics,calibration='survey-v1')
            self.assertGreater(answer.inliers,95)
            np.testing.assert_allclose(answer.position,[.1,0,0],atol=.003)
            self.assertLess(Rotation.from_matrix(answer.rotation).magnitude(),.005)
            unrelated=self.rng.integers(0,256,(h,w),np.uint8)
            with self.assertRaisesRegex(ValueError,'unambiguous'):
                m.relocalize_rgbd(51,unrelated,plane,intrinsics,calibration='survey-v1')
            with self.assertRaisesRegex(ValueError,'features'):
                m.relocalize_rgbd(52,translated,np.full_like(plane,np.nan),intrinsics,calibration='survey-v1')

    def test_read_only_cli_returns_pose_and_never_creates_missing_map(self):
        image=self.rng.integers(0,256,(160,220),np.uint8)
        depth=np.full(image.shape,2.,np.float32)
        calibration=[180.,180.,110.,80.]
        with MetricMap(self.path,'survey-v1') as m:
            m.rgbd(1,image,depth,calibration)
            m.rgbd(2,image,depth,calibration)
        root=self.path.parent
        archive=root/'frame.npz'
        np.savez(archive,luma=image,depth_m=depth,intrinsics=calibration)
        before=self.path.read_bytes()
        opts=['--calibration','survey-v1','--time-ns','9007199254740993']
        cli=[sys.executable,'-m','aerospatial_tools.landmark_search']
        call=subprocess.run([*cli,str(self.path),str(archive),*opts],
                            capture_output=True,text=True,timeout=12,check=True)
        payload=json.loads(call.stdout)
        self.assertEqual(payload['time_ns'],'9007199254740993')
        self.assertEqual(payload['mode'],'read-only-recovery-candidate')
        self.assertGreater(payload['inliers'],30)
        self.assertEqual(self.path.read_bytes(),before)
        missing=root/'does-not-exist.sqlite3'
        call=subprocess.run([*cli,str(missing),str(archive),*opts],capture_output=True,text=True,timeout=12)
        self.assertNotEqual(call.returncode,0)
        self.assertFalse(missing.exists())
        self.assertEqual(call.stdout,'')

    def test_keypoints_rounded_off_image_are_skipped(self):
        sample=np.zeros((12,16),np.uint8)
        class Orb:
            def detectAndCompute(self,*args):
                keys=[cv2.KeyPoint(15.9,11.9,1),cv2.KeyPoint(7,6,1)]
                return keys,np.vstack([np.zeros(32,np.uint8),np.ones(32,np.uint8)])
        with patch('cv2.ORB_create',return_value=Orb()):
            pts, descriptors=rgbd_features(sample,np.ones(sample.shape),[10.,10.,7.,6.])
        np.testing.assert_array_equal(pts,[[0,0,1]])
        np.testing.assert_array_equal(descriptors,np.ones((1,32),np.uint8))
