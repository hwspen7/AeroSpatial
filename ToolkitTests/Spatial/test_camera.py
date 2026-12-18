from copy import deepcopy
from hashlib import sha256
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

    def proof_fixture(self):
        epoch=2**53+1000
        self.t=self.t+epoch
        self.imu_ns=self.imu_ns+epoch
        data=self.fixture()
        first=int(self.t[0])
        lower=1
        upper=200_000_020
        host=lambda ns: str(first+ns-10)
        proof=dict(schema='aerospatial.camera-capture-clock/1',clip_sha256=sha256(self.clip.read_bytes()).hexdigest(),
                   clock_domain='host-monotonic',source_clock='independent-camera',source_kind='measured-exposure',
                   capture_id='fixture-session',generation=7,calibration='rig-v1',drift_bound_ppm=0,
                   timing_anchors=[dict(source_ns=str(t),host_ns=host(t),uncertainty_ns=100) for t in (lower,upper)],
                   holdout=[dict(source_ns='50000010',host_ns=host(50_000_010),uncertainty_ns=100)],
                   frames=[dict(receipt_ns=str(int(receipt)),source_ns=str(10+i*100_000_000),sequence=30+i,
                                capture_id='fixture-session',generation=7,source_clock='independent-camera')
                           for i,receipt in enumerate(data['receipt_ns'])])
        return data,proof

    @unittest.skipUnless(importlib.util.find_spec('cv2'),'requires OpenCV')
    def test_bound_passive_camera_replay_keeps_integer_epoch_and_separate_clocks(self):
        side,proof=self.proof_fixture()
        out,mesh=replay(self.clip,side,capture_clock=proof)
        self.assertTrue(out['metric'])
        self.assertIsNotNone(mesh)
        self.assertEqual(out['clock_provenance']['validation'],'bound-to-independent-clock-input')
        self.assertFalse(out['clock_provenance']['hardware_attested'])
        self.assertEqual([row['time'] for row in out['trajectory']],list(map(str,self.t)))
        self.assertEqual([row['receipt_ns'] for row in out['trajectory']],list(map(str,self.t+500)))
        self.assertEqual([row['source_exposure_ns'] for row in out['trajectory']],['10','100000010','200000010'])
        legacy,_=replay(self.clip,side)
        self.assertNotIn('hardware_attested',legacy)
        np.testing.assert_allclose([row['xyz'] for row in out['trajectory']],
                                   [row['xyz'] for row in legacy['trajectory']])

    @unittest.skipUnless(importlib.util.find_spec('cv2'),'requires OpenCV')
    def test_clock_bound_replay_cli_only_exports_validated_output(self):
        side,proof=self.proof_fixture()
        path=self.folder/'clock.json'
        archive=self.folder/'clock-input.npz'
        out=self.folder/'clock-result'
        np.savez(archive,**side)
        command=[sys.executable,'-m','aerospatial_tools.camera_replay',str(self.clip),str(archive),
                 str(out),'--capture-clock',str(path)]
        path.write_text('null',encoding='utf-8')
        child=subprocess.run(command,capture_output=True,text=True,timeout=30)
        self.assertNotEqual(child.returncode,0)
        self.assertFalse(out.exists())
        path.write_text(json.dumps(proof),encoding='utf-8')
        subprocess.run(command,check=True,timeout=30)
        report=json.loads((out/'trajectory.json').read_bytes())
        self.assertEqual(report['clock_provenance']['generation'],7)
        self.assertFalse(report['clock_provenance']['hardware_attested'])
        self.assertTrue((out/'surface.ply').is_file())

    def test_clock_mapping_rounds_integer_ticks_with_an_independent_reference(self):
        from fractions import Fraction
        from aerospatial_tools.camera_replay import _validate_capture_clock
        side,proof=self.proof_fixture()
        low,high=1001,1_000_001_001
        host_low,host_high=2**53+177,2**53+1_000_125_177
        def truth(raw):
            exact=Fraction(host_low)+Fraction(raw-low,high-low)*(host_high-host_low)
            return (2*exact.numerator+exact.denominator)//(2*exact.denominator)
        proof['drift_bound_ppm']=2
        proof['timing_anchors']=[dict(source_ns=str(s),host_ns=str(h),uncertainty_ns=300)
                                 for s,h in ((low,host_low),(high,host_high))]
        proof['holdout']=[dict(source_ns=str(raw),host_ns=str(truth(raw)),uncertainty_ns=300)
                          for raw in (38261911,728491993)]
        raw=(50_000_627,471_000_903,999_939_111)
        exposure=tuple(truth(t) for t in raw)
        receipt=tuple(t+30_000 for t in exposure)
        for row,s,r in zip(proof['frames'],raw,receipt):
            row.update(source_ns=str(s),receipt_ns=str(r))
        kwargs=dict(clip_digest=proof['clip_sha256'],receipts=receipt,exposures=exposure,
                    errors=(5000,)*3,calibration=side['calibration'])
        self.assertEqual(_validate_capture_clock(proof,**kwargs)[1],list(raw))
        bad=(exposure[0],exposure[1]+1,exposure[2])
        with self.assertRaisesRegex(ValueError,'exposure'):
            _validate_capture_clock(proof,**dict(kwargs,exposures=bad))
        early=(receipt[0],exposure[1]+100,receipt[2])
        proof['frames'][1]['receipt_ns']=str(early[1])
        with self.assertRaisesRegex(ValueError,'extends beyond receipt'):
            _validate_capture_clock(proof,**dict(kwargs,receipts=early))

    def test_bound_replay_rejects_reconnect_mismatch_drift_and_receipt_substitution(self):
        side,proof=self.proof_fixture()
        def alter(key,index,field,value):
            candidate=deepcopy(proof)
            candidate[key][index][field]=value
            return candidate
        for bad in (dict(proof,source_kind='host-receipt'),
                    alter('frames',1,'generation',8),
                    alter('frames',1,'sequence',32),
                    alter('frames',1,'source_clock','other-clock'),
                    alter('frames',1,'source_ns','200000020'),
                    alter('frames',1,'source_ns','9223372036854775808'),
                    alter('frames',1,'receipt_ns','30'),
                    alter('holdout',0,'host_ns',str(int(self.t[0])+51_000_000)),
                    alter('timing_anchors',1,'host_ns',str(int(self.t[-1])+800_000)),
                    dict(proof,drift_bound_ppm=500)):
            with self.assertRaises(ValueError):
                replay(self.clip,side,capture_clock=bad)
        with self.assertRaisesRegex(ValueError,'exposure'):
            replay(self.clip,dict(side,exposure_ns=side['receipt_ns']),capture_clock=proof)
        with self.assertRaisesRegex(ValueError,'uncertainty'):
            replay(self.clip,dict(side,uncertainty_ns=np.zeros(3,dtype='int64')),capture_clock=proof)
        data=bytearray(self.clip.read_bytes())
        data[-5]^=1
        self.clip.write_bytes(data)
        with self.assertRaisesRegex(ValueError,'digest'):
            replay(self.clip,side,capture_clock=proof)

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
