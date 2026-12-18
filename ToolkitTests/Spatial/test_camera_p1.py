import importlib.util
import json
from pathlib import Path
import struct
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

from aerospatial_tools.feature_window import preintegrate, solve
from aerospatial_tools.camera_replay import read_clip, replay


class CameraTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.clip = self.folder/'clip.asluma'
        self.t = np.array([1,100000001,200000001])
        self.imu_ns = 1+np.arange(21)*10000000
        self.imu = np.tile([0.,0.,9.80665,0.,0.,0.],(21,1))
        self.ext = np.repeat(np.eye(4)[None],3,axis=0)
        self.k = np.array([150.,150.,80.,60.])
        self.world = np.random.default_rng(1).uniform([-1,-1,2],[1,1,4],(48,3))
        self.args = dict(times=self.t,depths=self.world[:,2],k=self.k,extrinsics=self.ext,
                         imu_ns=self.imu_ns,imu=self.imu,anchor=np.eye(4),velocity=np.zeros(3),
                         bias=np.zeros(6),uncertainty_ns=[100]*3)

    def project(self,poses):
        xyz = (self.world[None]-poses[:,None,:3,3]) @ poses[:,:3,:3]
        return xyz[:,:,:2]/xyz[:,:,2:]*self.k[:2]+self.k[2:]

    def test_rotation_bias_outliers_and_moving_gimbal(self):
        body = self.ext.copy()
        body[:,:3,:3] = Rotation.from_euler('z',[[0],[22.5],[45]],degrees=True).as_matrix()
        self.imu[:,5] = np.pi/.8+.02
        self.ext[:,:3,:3] = Rotation.from_euler('x',[[0],[4],[9]],degrees=True).as_matrix()
        self.ext[:,0,3] = [0,.02,.05]
        uv = self.project(body@self.ext)
        uv[1,0] += 30
        result = solve(tracks=uv,**self.args)
        self.assertEqual(result.inliers,47)
        self.assertLess(result.pixel_rms,.2)
        self.assertGreater(result.bias[5],0)
        np.testing.assert_allclose(result.bodies,body,atol=.005)

    def test_observability_timing_and_imu_gaps(self):
        self.args['velocity'] = [.2,0,0]
        body = self.ext.copy()
        body[:,0,3] = [0,.02,.04]
        uv = self.project(body)
        result = solve(tracks=uv,**self.args)
        np.testing.assert_allclose(result.bodies,body,atol=1e-7)
        for change in [dict(uncertainty_ns=[3000000]*3),dict(imu_ns=self.imu_ns+1),
                       dict(imu_ns=self.t,imu=self.imu[:3]),dict(depths=np.zeros(48)),
                       dict(extrinsics=self.ext[:2]),dict(tracks=np.zeros_like(uv))]:
            with self.assertRaises(ValueError):
                solve(**{**self.args,'tracks':uv,**change})

    def test_analytic_solver_matches_centered_jacobian_and_reference_fit(self):
        from scipy.optimize import least_squares

        times = 1 + np.arange(6)*50_000_000
        imu_ns = 1 + np.arange(26)*10_000_000
        ext = np.repeat(np.eye(4)[None],6,axis=0)
        ext[:,0,3]=np.linspace(.005,.055,6)
        ext[:,:3,:3]=Rotation.from_rotvec(np.c_[np.linspace(0.,.08,6),np.zeros((6,2))]).as_matrix()
        body = ext.copy()
        body[:, 0, 3] = .01*np.arange(6)
        body[:, :3, :3] = Rotation.from_rotvec(np.c_[np.zeros((6,2)), np.radians(np.arange(6))]).as_matrix()
        imu = np.tile([0., 0., 9.80665, 0., 0., np.radians(20)], (len(imu_ns),1))
        cameras=body@ext
        cam0=(self.world-cameras[0,:3,3])@cameras[0,:3,:3]
        uv = self.project(cameras) + np.random.default_rng(47).normal(0., .1, (6, 48, 2))
        args = {**self.args, 'tracks': uv, 'depths':cam0[:,2], 'velocity': [.2, 0., 0.], 'times': times,
                'imu_ns': imu_ns, 'imu': imu, 'extrinsics': ext, 'uncertainty_ns': [100]*6}
        counts = []
        def run(dense):
            def optimize(fn, x0, **kwargs):
                calls = 0
                def count(x):
                    nonlocal calls
                    calls += 1
                    return fn(x)
                if dense:
                    analytic = kwargs['jac']
                    # Validate derivatives at a perturbed pose/velocity/bias,
                    # not just at the initial near-zero residual.
                    point = x0 + np.random.default_rng(17).normal(0,.003,x0.shape)
                    axes = np.eye(len(point))*1e-6
                    numeric = np.column_stack([(fn(point+d)-fn(point-d))/2e-6 for d in axes])
                    np.testing.assert_allclose(analytic(point),numeric,atol=2e-5,rtol=2e-5)
                    kwargs['jac'] = '3-point'
                fit = least_squares(count, x0, **kwargs)
                counts.append(calls)
                return fit
            with patch('aerospatial_tools.feature_window.least_squares', side_effect=optimize):
                return solve(**args)

        dense, sparse = run(True), run(False)
        np.testing.assert_allclose(sparse.bodies, dense.bodies, atol=1e-5)
        np.testing.assert_allclose(sparse.bias, dense.bias, atol=1e-5)
        self.assertAlmostEqual(sparse.pixel_rms, dense.pixel_rms, places=5)
        self.assertLess(counts[1], counts[0])

    def test_batched_imu_midpoint_matches_scalar_reference(self):
        rng=np.random.default_rng(719)
        for count in (3,12,32,47):
            stamps=1+np.r_[0,np.cumsum(rng.integers(2_000_000,6_000_000,count-1))]
            start,end=int(stamps[0]+333),int(stamps[-1]-287)
            imu=rng.normal(size=(count,6)); imu[:,:3]+=[0.,0.,9.80665]
            bias=rng.normal(0,.005,6)

            def scalar(b):
                p,v,r=np.zeros(3),np.zeros(3),Rotation.identity()
                for i in range(count-1):
                    dt=(min(stamps[i+1],end)-max(stamps[i],start))*1e-9
                    sample=imu[i+1]-b
                    spin=sample[3:]*dt
                    acc=(r*Rotation.from_rotvec(spin*.5)).apply(sample[:3])
                    p+=v*dt+.5*acc*dt*dt
                    v+=acc*dt
                    r=r*Rotation.from_rotvec(spin)
                return np.r_[p,v,r.as_rotvec()]

            base,jac,duration=preintegrate(stamps,imu,start,end,bias)
            want=scalar(bias)
            np.testing.assert_allclose(base,want,atol=1e-12)
            np.testing.assert_allclose(jac,np.column_stack([(scalar(bias+d)-want)*1e5
                                                              for d in np.eye(6)*1e-5]),atol=1e-8)
            self.assertAlmostEqual(duration,(end-start)*1e-9)

    def fixture(self):
        image = np.random.default_rng(2).integers(0,256,(120,160),np.uint8)
        with self.clip.open('wb') as f:
            for t in self.t:
                f.write(struct.pack('<8sQQQ',b'ASLUMA01',int(t)+500,160,120))
                f.write(image.tobytes())
        return dict(receipt_ns=self.t+500,calibration='rig-v1',resolution_wh=[160,120],intrinsics=self.k,
                    exposure_ns=self.t,clock_domain='host-monotonic',uncertainty_ns=np.array([200]*3),imu_mount='aircraft-body',
                    imu_ns=self.imu_ns,imu=self.imu,body_from_camera=self.ext,enu_from_body0=np.eye(4),
                    velocity0=np.zeros(3),bias0=np.zeros(6),depth_m=np.full((3,120,160),2.,np.float32))

    def test_clip_header_host_clock_and_truncation(self):
        side = self.fixture()
        self.assertEqual(len(read_clip(self.clip)),3)
        with self.assertRaisesRegex(ValueError,'disagree'):
            replay(self.clip,dict(side,receipt_ns=self.t))
        with self.assertRaisesRegex(ValueError,'aircraft'):
            replay(self.clip,dict(side,imu_mount='phone'))
        with self.assertRaisesRegex(ValueError,'clock'):
            replay(self.clip,dict(side,exposure_ns=self.t+501))
        self.clip.write_bytes(self.clip.read_bytes()[:-1])
        with self.assertRaisesRegex(ValueError,'truncated'):
            read_clip(self.clip)

    @unittest.skipUnless(importlib.util.find_spec('cv2'),'requires OpenCV')
    def test_application_clip_to_feature_imu_scene_mesh_and_unscaled_fallback(self):
        side = self.fixture()
        path,out = self.folder/'s.npz',self.folder/'out'
        np.savez(path,**side)
        subprocess.run([sys.executable,'-m','aerospatial_tools.camera_replay',str(self.clip),str(path),str(out)],
                       check=True)
        result = json.loads((out/'trajectory.json').read_text())
        self.assertEqual(len(result['trajectory']),3)
        self.assertGreater(result['windows'][0]['inliers'],20)
        self.assertTrue((out/'surface.ply').stat().st_size>100)
        del side['depth_m']
        relative,mesh = replay(self.clip,side)
        self.assertFalse(relative['metric'])
        self.assertIsNone(mesh)
        self.assertIsNone(relative['edges'][0]['direction'])
