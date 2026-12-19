"""Verify the known timing units and marker transform before scoring TUM-VIE."""
from pathlib import Path
import runpy
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation

ROOT=Path(__file__).resolve().parents[2]
SCRIPT=ROOT/'Scripts/Validation/qualify-tumvie-sequence.py'


class TUMVIEPublicAdapter(unittest.TestCase):
    def module(self):
        return runpy.run_path(str(SCRIPT))

    def test_integer_nanosecond_synthesis_does_not_reset_source_anchors(self):
        stamp=self.module()['time_ns']
        self.assertEqual(stamp('1.102848000000000000e+06'),1102848000)
        self.assertEqual(stamp('2.054518476999999955e+07'),20545184770)
        with self.assertRaisesRegex(ValueError,'timestamp'):
            stamp('NaN')

    def test_bounded_metric_reuse_estimates_dark_frames_without_using_them_as_anchors(self):
        source=runpy.run_path(str(ROOT/'Scripts/Validation/qualify-sequence-truth.py'))
        prefix=source['visual_prefix']
        stamp=1_000_001+np.arange(31,dtype=np.int64)*50_000_000
        calls=[]
        def measure(before,after,intrinsics,baseline):
            calls.append((before.index,after.index))
            if before.index%2:
                raise ValueError('insufficient genuine metric depth')
            p=np.eye(4)
            p[0,3]=-.003*(after.index-before.index)
            return p
        with patch.dict(prefix.__globals__,{'startup_relative_camera':measure}):
            poses=prefix(lambda index:SimpleNamespace(index=index,exposure_ns=stamp[index]),stamp,
                         [150.,150.,96.,64.],.1,np.eye(4))
        self.assertIn((1,2),calls)
        self.assertIn((0,2),calls)
        self.assertEqual(len(poses),len(stamp))
        np.testing.assert_allclose(poses[:,0,3],.003*np.arange(len(stamp)),atol=1e-14)

    def test_supported_endpoint_selection_keeps_every_intermediate_exposure(self):
        source=runpy.run_path(str(ROOT/'Scripts/Validation/qualify-sequence-truth.py'))
        choices=source['supported_batch_stops']
        def get(index):
            return SimpleNamespace(index=index,exposure_ns=1_000_001+50_000_000*index)
        def support(anchor,new,fx,baseline):
            if anchor.index%2:
                raise ValueError('no independent stereo support in this anchor')
        with patch.dict(choices.__globals__,{'startup_metric_correspondences':support}):
            first=choices(1,8,get,[150.,150.,96.,64.],.1)
            self.assertEqual(first,[5,3])
            self.assertEqual(list(range(1,first[0])),[1,2,3,4])
            second=choices(first[0],8,get,[150.,150.,96.,64.],.1)
            self.assertEqual(second,[8,7])
            self.assertEqual(list(range(first[0],second[0])),[5,6,7])

    def test_marker_pose_uses_independently_calibrated_inverse_transform(self):
        m=self.module()
        ref=np.r_[.4,.5,.6,Rotation.from_euler('x',20,degrees=True).as_quat()]
        marker=m['pose'](ref)
        axes=Rotation.from_euler('y',15,degrees=True).as_quat()
        body_from_marker=m['pose'](np.r_[1.,2.,3.,axes])
        body_from_camera=m['pose'](np.r_[2.,-4.,5.,[0.,0.,0.,1.]])
        gt=m['reference_poses'](np.array([10,15,20]),np.array([10,20]),np.array([ref,ref]),
                               body_from_marker,body_from_camera)
        for frame in gt:
            np.testing.assert_allclose(frame@np.linalg.inv(body_from_camera)@body_from_marker,marker,atol=1e-14)
        self.assertTrue(np.isnan(m['reference_poses'](np.array([9,21]),np.array([10,20]),np.array([ref,ref]),
                                                    body_from_marker,body_from_camera)).all())
