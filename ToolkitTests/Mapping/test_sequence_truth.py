"""Cold-start trajectory score includes every sample and catches independent metric failures."""
import unittest
import runpy
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation


class SequenceTruthTests(unittest.TestCase):
    def data(self):
        stamp=500_000_001+np.arange(61,dtype=np.int64)*50_000_000
        est=np.repeat(np.eye(4)[None],len(stamp),axis=0)
        est[:,0,3]=np.linspace(0,4,len(stamp))
        est[:,2,3]=np.sin(np.linspace(0,2,len(stamp)))
        rot=Rotation.from_euler('z',70,degrees=True).as_matrix()
        gt=est.copy()
        gt[:,:3,:3]=rot@est[:,:3,:3]
        gt[:,:3,3]=est[:,:3,3]@rot.T+[3,2,1]
        return stamp,est,gt

    def test_only_translation_and_yaw_are_gauge(self):
        from aerospatial_tools.Validation.sequence_truth import score_trajectory
        stamp,est,gt=self.data()
        result=score_trajectory(stamp,est,gt,len(stamp))
        self.assertTrue(result['passed'])
        self.assertAlmostEqual(result['position_rmse_m'],0,places=10)
        self.assertAlmostEqual(result['attitude_rmse_deg'],0,places=10)
        self.assertGreater(result['relative_pair_count'],0)
        est[:,:3,:3]=Rotation.from_euler('x',15,degrees=True).as_matrix()
        attitude=score_trajectory(stamp,est,gt,len(stamp))
        self.assertFalse(attitude['checks']['attitude'])
        self.assertTrue(attitude['checks']['position'])

    def test_scale_drift_and_missing_tail_cannot_pass(self):
        from aerospatial_tools.Validation.sequence_truth import score_trajectory
        stamp,est,gt=self.data()
        est[:,:3,3]*=2
        scaled=score_trajectory(stamp,est,gt,len(stamp))
        self.assertFalse(scaled['checks']['relative_position'])
        self.assertFalse(scaled['checks']['position'])
        short=score_trajectory(stamp[:-2],est[:-2],gt[:-2],len(stamp))
        self.assertEqual(short['covered_frames'],59)
        self.assertFalse(short['checks']['coverage'])
        missing=gt.copy()
        missing[-1]=np.nan
        absent=score_trajectory(stamp,est,missing,len(stamp))
        self.assertFalse(absent['checks']['coverage'])
        missing[0]=np.nan
        self.assertIsNotNone(score_trajectory(stamp,est,missing,len(stamp))['position_rmse_m'])

    def test_initializer_uses_only_static_imu_and_declared_gravity(self):
        from aerospatial_tools.Validation.sequence_truth import initialize
        from aerospatial_tools.feature_window import GRAVITY
        pose=Rotation.from_euler('x',35,degrees=True).as_matrix()
        stamps=1_000_000+np.arange(101,dtype=np.int64)*5_000_000
        readings=np.column_stack((np.repeat((pose.T@-GRAVITY)[None],len(stamps),axis=0),
                                  np.tile([.002,-.001,.004],(len(stamps),1))))
        starting,velocity,bias=initialize(stamps,readings,1_000_000)
        np.testing.assert_allclose(starting[:3,:3]@readings[0,:3],-GRAVITY,atol=1e-12)
        np.testing.assert_array_equal(starting[:3,3],[0,0,0])
        np.testing.assert_array_equal(velocity,[0,0,0])
        np.testing.assert_allclose(bias[3:],[.002,-.001,.004])
        readings[:,3]+=.5
        with self.assertRaisesRegex(ValueError,'stationary'):
            initialize(stamps,readings,1_000_000)

    def test_moving_bootstrap_fits_metric_velocity_and_gravity_from_sensor_only(self):
        from aerospatial_tools.Validation.sequence_truth import initialize_moving
        from aerospatial_tools.feature_window import GRAVITY
        samples=1_000_000+np.arange(321,dtype=np.int64)*5_000_000
        views=samples[::10]
        t=(views-views[0])/1e9
        orientation=Rotation.from_euler('y',22,degrees=True).as_matrix()
        local_gravity=orientation.T@GRAVITY
        world_accel=np.array([.6,.4,.2])  # A genuine dynamic start, not a stationary shortcut.
        local_accel=orientation.T@world_accel
        velocity=np.array([.3,-.2,.1])
        local_views=np.repeat(np.eye(4)[None],len(views),axis=0)
        local_views[:,:3,3]=t[:,None]*velocity+.5*t[:,None]**2*local_accel
        readings=np.tile(np.r_[local_accel-local_gravity,0.,0.,0.],(len(samples),1))
        pose,world_velocity,bias=initialize_moving(samples,readings,views,local_views)
        np.testing.assert_allclose(pose[:3,:3]@local_gravity,GRAVITY,atol=1e-10)
        np.testing.assert_allclose(pose[:3,:3].T@world_velocity,velocity,atol=1e-10)
        np.testing.assert_array_equal(pose[:3,3],[0,0,0])
        np.testing.assert_array_equal(bias,np.zeros(6))
        local_views[9,0,3]+=1
        with self.assertRaisesRegex(ValueError,'fit'):
            initialize_moving(samples,readings,views,local_views)

    def test_real_visual_tracking_rejects_lost_image_and_exactly_retries(self):
        from aerospatial_tools.camera_replay import tracks
        from aerospatial_tools.incremental_vio import CalibratedFrame, IncrementalVIO
        qualifier=runpy.run_path(str(Path(__file__).resolve().parents[2]/
                                    'Scripts/Validation/qualify-sequence-truth.py'))
        image=np.random.default_rng(23).integers(0,256,(128,192),np.uint8)
        first=100_000_001
        eye=np.eye(4)
        depth=np.full(image.shape,2.,np.float32)
        def frame(i):
            stamp=first+i*100_000_000
            return CalibratedFrame(stamp+500_000,stamp,50_000,np.roll(image,-3*i,axis=1),eye,depth)
        estimator=IncrementalVIO([150.,150.,96.,64.],frame(0),eye,[.4,0,0],np.zeros(6),tracks)
        imu_stamps=first+np.arange(21)*10_000_000
        measurements=np.tile([0.,0.,9.80665,0.,0.,0.],(len(imu_stamps),1))
        poses,evidence=qualifier['negative_control'](estimator,[frame(1),frame(2)],imu_stamps,measurements)
        self.assertTrue(evidence['state_unchanged'])
        self.assertTrue(evidence['retry_exact'])
        self.assertLess(abs(poses[-1,0,3]-.08),.01)

    def test_timing_and_pose_validation_fail_closed(self):
        from aerospatial_tools.Validation.sequence_truth import score_trajectory
        stamp,est,gt=self.data()
        stamp[4]=stamp[3]
        with self.assertRaisesRegex(ValueError,'timestamp'):
            score_trajectory(stamp,est,gt,len(stamp))
        stamp,est,gt=self.data()
        est[1,0,0]=2
        with self.assertRaisesRegex(ValueError,'rigid'):
            score_trajectory(stamp,est,gt,len(stamp))
