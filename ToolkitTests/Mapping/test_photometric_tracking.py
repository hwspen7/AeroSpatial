"""An exposure step must not look like a loss of otherwise tracked geometry."""
from unittest import TestCase
from unittest.mock import patch

import cv2
import numpy as np

from aerospatial_tools import camera_replay
from aerospatial_tools.incremental_vio import CalibratedFrame, IncrementalVIO, StereoObservation
from aerospatial_tools.tracking_status import VisualTrackingLost


class PhotometricTrackingTests(TestCase):
    def setUp(self):
        self.addCleanup(cv2.setNumThreads,cv2.getNumThreads())
        cv2.setNumThreads(1)
        self.image=np.random.default_rng(1532).integers(7,247,(192,256),np.uint8)
        self.eye=np.eye(4)
        self.intrinsics=[150.,150.,128.,96.]
        self.times=np.arange(11,dtype=np.int64)*10_000_000 + 1
        self.imu=np.tile([0.,0.,9.80665,0.,0.,0.],(len(self.times),1))

    def exposure(self,image):
        return np.rint(image.astype(float)*.5+12).astype(np.uint8)

    def frame(self, index, dark=False, unrelated=False):
        im=np.roll(self.image,-6*index,axis=1)
        if unrelated:
            im=np.random.default_rng(1908).integers(5,245,self.image.shape,np.uint8)
        right=np.roll(im,-12,axis=1)
        if dark:
            im,right=map(self.exposure,(im,right))
        time=1+index*100_000_000
        return CalibratedFrame(time,time,0,im,self.eye,None,StereoObservation(right,time,0))

    def test_raw_support_fails_but_same_calibrated_stereo_geometry_solves(self):
        initial,changed=self.frame(0),self.frame(1,dark=True)
        with self.assertRaisesRegex(VisualTrackingLost,'lost tracks'):
            getattr(camera_replay,'_track_brightness_constant',camera_replay.tracks)([initial.image,changed.image])
        prior_bytes=initial.image.tobytes(),changed.image.tobytes()
        engine=IncrementalVIO(self.intrinsics,initial,self.eye,[.8,0,0],np.zeros(6),
                              camera_replay.tracks,stereo_baseline_m=.16)
        pose,evidence=engine.advance([changed],self.times,self.imu)
        self.assertGreaterEqual(evidence.inliers,12)
        np.testing.assert_allclose(pose[0,:3,3],[.08,0.,0.],atol=.001,rtol=0)
        self.assertEqual(prior_bytes,(initial.image.tobytes(),changed.image.tobytes()))

    def test_normal_input_uses_the_existing_unchanged_tracker(self):
        first,next_frame=self.frame(0),self.frame(1)
        expected=getattr(camera_replay,'_track_brightness_constant',camera_replay.tracks)([first.image,next_frame.image])
        with patch.object(camera_replay,'_normalize_exposure',side_effect=AssertionError('unexpected fallback'),create=True):
            actual=camera_replay.tracks([first.image,next_frame.image])
        np.testing.assert_array_equal(expected,actual)

    def test_blank_and_unrelated_scenes_never_turn_into_pose(self):
        initial=self.frame(0)
        unrelated=self.frame(1,dark=True,unrelated=True)
        blank=np.zeros_like(self.image)
        time=unrelated.exposure_ns
        occluded=CalibratedFrame(time,time,0,blank,self.eye,None,StereoObservation(blank,time,0))
        engine=IncrementalVIO(self.intrinsics,initial,self.eye,[.8,0,0],np.zeros(6),
                              camera_replay.tracks,stereo_baseline_m=.16)
        for frame in (occluded,unrelated):
            with self.subTest(blank=frame is occluded):
                with self.assertRaises(ValueError):
                    engine.advance([frame],self.times,self.imu)
                self.assertEqual(engine._anchor.exposure_ns,initial.exposure_ns)
                np.testing.assert_array_equal(engine._body,self.eye)

    def test_raw_metric_corner_reserve_preserves_valid_weak_texture(self):
        pattern=np.random.default_rng(564)
        bright=pattern.integers(5,250,(144,256),np.uint8)
        weak=pattern.integers(96,160,(48,256),np.uint8)
        left=np.vstack((bright,weak))
        right=np.vstack((pattern.integers(5,250,bright.shape,np.uint8),np.roll(weak,-12,axis=1)))
        times=(1,100_000_001)
        f=[CalibratedFrame(t,t,0,np.roll(left,shift,axis=1),self.eye,None,
                            StereoObservation(np.roll(right,shift,axis=1),t,0))
           for t,shift in zip(times,(0,-6))]
        # Ordinary corners occupy the high-contrast area with no trustworthy
        # disparity; the real stereo translation resides in the weaker strip.
        engine=IncrementalVIO(self.intrinsics,f[0],self.eye,[.8,0,0],np.zeros(6),
                              camera_replay.tracks,stereo_baseline_m=.16)
        poses,evidence=engine.advance([f[1]],self.times,self.imu)
        self.assertGreaterEqual(evidence.inliers,12)
        np.testing.assert_allclose(poses[0,:3,3],[.08,0,0],atol=.001,rtol=0)
