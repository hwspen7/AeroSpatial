"""Validate the SDK camera pose matrix with real replay and worker entry points."""
from io import StringIO
import json
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


class SensorModeMatrix(unittest.TestCase):
    def test_public_query_lists_exact_camera_imu_pairs_and_outputs(self):
        from aerospatial_tools.Validation.sensor_modes import sensor_capabilities

        published = sensor_capabilities()
        result = subprocess.run([sys.executable, '-S', '-m', 'aerospatial_tools', 'sensor-modes'],
                                capture_output=True, text=True, timeout=30, check=True)
        self.assertEqual(json.loads(result.stdout), published)
        expected = {
            ('monocular', False): ('relative-edges', None),
            ('monocular', True): (None, None),
            ('stereo', False): (None, None),
            ('stereo', True): ('metric-trajectory', 'metric-poses'),
            ('depth', False): (None, None),
            ('depth', True): ('metric-trajectory', 'metric-poses'),
        }
        self.assertEqual(len(published['modes']),len(expected))
        for mode in published['modes']:
            route = mode['routes']
            self.assertEqual((route['replay']['output'],route['stream']['output']),
                             expected[(mode['camera'],mode['imu'])])
            for support in route.values():
                self.assertEqual(support['supported'],support['output'] is not None)
                self.assertEqual(support['position_unit'],
                                 'meters' if support['output'] in ('metric-trajectory','metric-poses') else None)
                self.assertEqual(support['python_extra'],'mapping' if support['supported'] else None)
        published['modes'].clear()
        self.assertEqual(len(sensor_capabilities()['modes']),len(expected))

    def configure(self, folder, name):
        import numpy as np

        camera,has_imu = (name[:-4],True) if name.endswith('-imu') else (name,False)
        initial = folder / 'initial.npz'
        batch = folder / 'batch.npz'
        clip = folder / 'capture.asluma'
        eye = np.eye(4)
        image = np.random.default_rng(23).integers(0,256,(128,192),np.uint8)
        times = np.array([100_000_001,200_000_001,300_000_001])
        images = np.array([np.roll(image,-3*i,axis=1) for i in range(len(times))])
        right = np.roll(images,-12,axis=2)
        depths = np.full(images.shape,2.,np.float32)
        imu_ns = 100_000_001+10_000_000*np.arange(21)
        samples = np.tile([0.,0.,9.80665,0.,0.,0.],(len(imu_ns),1))
        receipt = times+500_000
        calibration = 'independent-test-rig'
        k = np.array([150.,150.,96.,64.])

        with clip.open('wb') as stream:
            for stamp, frame in zip(receipt,images):
                stream.write(struct.pack('<8sQQQ',b'ASLUMA01',int(stamp),192,128))
                stream.write(frame.tobytes())
        fields = dict(calibration=calibration,intrinsics=k,enu_from_body0=eye,
                      velocity0=[.4,0,0],bias0=np.zeros(6),clock_domain='host-monotonic',
                      imu_mount='aircraft-body')
        def frames(part):
            result = dict(receipt_ns=receipt[part],exposure_ns=times[part],
                          uncertainty_ns=np.array([200]*len(times))[part],
                          body_from_camera=np.repeat(eye[None],len(times),axis=0)[part])
            if camera=='depth':
                result['depth_m']=depths[part]
            elif camera=='stereo':
                result.update(right_luma=right[part],right_exposure_ns=times[part],
                              right_uncertainty_ns=result['uncertainty_ns'])
            return result
        sidecar = dict(**fields,**frames(slice(None)),resolution_wh=[192,128])
        if has_imu:
            sidecar.update(imu_ns=imu_ns,imu=samples)
        anchor_fields = fields.copy()
        if camera=='stereo':
            anchor_fields['stereo_baseline_m']=sidecar['stereo_baseline_m']=.16
        np.savez(initial,**anchor_fields,**frames(slice(0,1)),luma=images[:1])
        batch_fields = dict(**frames(slice(1,2)),luma=images[1:2],calibration=calibration)
        if has_imu:
            batch_fields.update(imu_ns=imu_ns,imu=samples)
        np.savez(batch,**batch_fields)
        return clip, sidecar, initial, batch

    def test_replay_executes_every_supported_algorithm_without_scale_substitution(self):
        from aerospatial_tools.camera_replay import replay

        for mode in ('monocular','stereo-imu','depth-imu'):
            with self.subTest(mode=mode), TemporaryDirectory() as work:
                clip,sidecar,_,_ = self.configure(Path(work),mode)
                scene,mesh = replay(clip,sidecar,sensor_mode=mode)
                self.assertEqual(scene['sensor_mode'],mode)
                if mode=='monocular':
                    self.assertFalse(scene['metric'])
                    self.assertEqual(scene['product'],'relative-camera-edges')
                    self.assertIsNone(scene['position_unit'])
                    self.assertIsNone(mesh)
                    self.assertEqual(len(scene['edges']),2)
                    self.assertNotIn('trajectory',scene)
                    self.assertNotIn('pose_matrices',scene)
                else:
                    self.assertTrue(scene['metric'])
                    self.assertEqual(scene['position_unit'],'meters')
                    self.assertEqual(len(scene['trajectory']),3)
                    self.assertTrue(scene['windows'])
                    self.assertIsNotNone(mesh)
                    self.assertTrue(any(abs(row['xyz'][0])>.01 for row in scene['trajectory']))

    def test_unsupported_replay_modes_fail_before_creating_output(self):
        import numpy as np

        for mode in ('monocular-imu','stereo','depth'):
            with self.subTest(mode=mode), TemporaryDirectory() as work:
                root = Path(work)
                clip,sidecar,_,_ = self.configure(root,mode)
                archive,output = root/'sidecar.npz',root/'scene'
                np.savez(archive,**sidecar)
                child = subprocess.run([sys.executable,'-m','aerospatial_tools.camera_replay',
                                        str(clip),str(archive),str(output),'--sensor-mode',mode],
                                       capture_output=True,text=True,timeout=30)
                self.assertEqual(child.returncode,1,child.stderr)
                self.assertIn('unsupported-sensor-mode',child.stderr)
                self.assertFalse(child.stdout.strip())
                self.assertFalse(output.exists())

    def test_declared_replay_mode_rejects_unconsumed_missing_and_conflicting_sensors(self):
        from aerospatial_tools.camera_replay import replay
        from aerospatial_tools.Validation.sensor_modes import SensorModeError

        with TemporaryDirectory() as work:
            clip,sidecar,_,_ = self.configure(Path(work),'monocular-imu')
            with self.assertRaisesRegex(SensorModeError,'sensor-mode-input-mismatch'):
                replay(clip,sidecar,sensor_mode='monocular')
        with TemporaryDirectory() as work:
            clip,sidecar,_,_ = self.configure(Path(work),'depth-imu')
            with self.assertRaisesRegex(SensorModeError,'sensor-mode-input-mismatch'):
                replay(clip,sidecar,sensor_mode='stereo-imu')
            del sidecar['imu']
            with self.assertRaisesRegex(SensorModeError,'sensor-mode-input-mismatch'):
                replay(clip,sidecar,sensor_mode='depth-imu')
            with self.assertRaisesRegex(SensorModeError,'unknown-sensor-mode'):
                replay(clip,sidecar,sensor_mode='unrecognized')

    def test_worker_accepts_both_metric_combinations_and_refuses_mismatched_batch(self):
        import numpy as np
        from aerospatial_tools.camera_stream import serve

        for mode in ('stereo-imu','depth-imu'):
            with self.subTest(mode=mode), TemporaryDirectory() as work:
                root=Path(work)
                _,_,initial,batch = self.configure(root,mode)
                with np.load(batch,allow_pickle=False) as incoming:
                    np.savez(root/'missing-imu.npz',**{k:incoming[k] for k in incoming.files if k!='imu'})
                log=StringIO()
                serve(initial,root,StringIO('missing-imu.npz\nbatch.npz\n'),log,
                      sensor_mode=mode,ready_event=True)
                ready,bad,good = [json.loads(line) for line in log.getvalue().splitlines()]
                self.assertEqual((ready['status'],bad['status'],good['status']),('ready','rejected','accepted'))
                self.assertEqual(ready['sensor_mode'],mode)
                self.assertEqual(bad['error_code'],'sensor-mode-input-mismatch')
                self.assertNotIn('pose_matrices',bad)
                self.assertEqual((good['sensor_mode'],good['position_unit']),(mode,'meters'))
                self.assertEqual(len(good['pose_matrices']),1)
                self.assertGreater(float(good['pose_matrices'][0][0][3]),.01)

    def test_unsupported_worker_modes_do_not_create_checkpoints_or_pose_results(self):
        for mode in ('monocular','monocular-imu','stereo','depth'):
            with self.subTest(mode=mode), TemporaryDirectory() as work:
                root=Path(work)
                _,_,initial,batch=self.configure(root,mode)
                checkpoint=root/'checkpoint.db'
                child=subprocess.run([sys.executable,'-m','aerospatial_tools.camera_stream',
                                      str(initial),str(root),'--sensor-mode',mode,
                                      '--checkpoint',str(checkpoint)],
                                     input=batch.name+'\n',capture_output=True,text=True,timeout=30)
                self.assertEqual(child.returncode,1,child.stderr)
                self.assertIn('unsupported-sensor-mode',child.stderr)
                self.assertFalse(child.stdout.strip())
                self.assertFalse(checkpoint.exists())

    def test_pinned_mode_reaches_both_process_entry_points(self):
        import numpy as np

        with TemporaryDirectory() as work:
            root=Path(work)
            clip,sidecar,initial,batch=self.configure(root,'depth-imu')
            archive,scene=root/'sidecar.npz',root/'scene'
            np.savez(archive,**sidecar)
            replay=[sys.executable,'-m','aerospatial_tools.camera_replay',str(clip),str(archive),
                    str(scene),'--sensor-mode','depth-imu']
            subprocess.run(replay,capture_output=True,text=True,timeout=30,check=True)
            self.assertEqual(json.loads((scene/'trajectory.json').read_bytes())['sensor_mode'],'depth-imu')
            self.assertTrue((scene/'surface.ply').is_file())
            stream=[sys.executable,'-m','aerospatial_tools.camera_stream',str(initial),str(root)]
            pinned=subprocess.run([*stream,'--sensor-mode','depth-imu'],input=batch.name+'\n',
                                  capture_output=True,text=True,timeout=30,check=True)
            legacy=subprocess.run(stream,input=batch.name+'\n',capture_output=True,text=True,
                                  timeout=30,check=True)
            current,old=json.loads(pinned.stdout),json.loads(legacy.stdout)
            self.assertEqual((current['status'],old['status']),('accepted','accepted'))
            self.assertEqual((current['sensor_mode'],current['position_unit']),('depth-imu','meters'))
            self.assertEqual(current['pose_matrices'],old['pose_matrices'])

    def test_unpinned_legacy_fallback_remains_relative_and_reports_ignored_inertial_data(self):
        from aerospatial_tools.camera_replay import replay

        with TemporaryDirectory() as work:
            clip,sidecar,_,_ = self.configure(Path(work),'monocular-imu')
            old,old_mesh = replay(clip,sidecar)
            del sidecar['imu'], sidecar['imu_ns']
            current,new_mesh = replay(clip,sidecar,sensor_mode='monocular')
            self.assertEqual(old['edges'],current['edges'])
            self.assertTrue(old['legacy_ignored_imu'])
            self.assertIsNone(old_mesh)
            self.assertIsNone(new_mesh)
            self.assertFalse(old['metric'])
            self.assertNotIn('trajectory',old)
