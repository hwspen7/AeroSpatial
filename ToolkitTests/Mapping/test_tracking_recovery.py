"""Real occlusion/recovery checks over the production worker and catalog."""
import json
from pathlib import Path
import sqlite3
import subprocess
import unittest
from hashlib import sha256
from time import perf_counter_ns

import numpy as np
from ToolkitTests.Storage import test_submap_handoff
from aerospatial_tools.camera_checkpoint import CameraCheckpoint


class TrackingRecoveryTests(unittest.TestCase):
    def setUp(self):
        fixture=test_submap_handoff.SubmapHandoffTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.fixture=fixture
        self.rig=fixture.fixture
        self.rig.root=Path(self.rig.root)
        self.rotation,self.origin=fixture.anchor_batch(age=1_500_000_000)
        frames=self.rig.frames([3])
        frames['luma'][:]=0
        self.batch('occluded.npz',frames)
        self.batch('malformed.npz',frames,imu=np.empty((0,6)))
        self.batch('candidate.npz',self.rig.frames([4,5,6]))
        self.batch('outside.npz',self.rig.frames([4,5,6]),calibration='wrong')
        self.batch('after.npz',self.rig.frames([7]))
        self.frame='frame-accepted-anchor'

    def batch(self,name,frames,imu=None,calibration='v1'):
        np.savez(self.rig.root/name,**frames,calibration=calibration,imu_ns=self.rig.samples,
                 imu=self.rig.imu if imu is None else imu)

    def run_worker(self,requests,*options):
        proc=subprocess.run(self.rig.cli('--checkpoint',self.rig.state,
                            '--relocalization-catalog',self.fixture.catalog,
                            '--relocalization-max-age-ms','60000',
                            '--tracking-recovery-frame',self.frame,*options),
                            input=''.join(request+'\n' for request in requests),text=True,
                            capture_output=True,timeout=45)
        self.assertEqual(proc.returncode,0,proc.stderr)
        return [json.loads(line) for line in proc.stdout.splitlines()]

    def test_occlusion_latches_loss_reacquires_without_stale_anchor_and_reopens(self):
        ready,tracked,broken,lost,blocked,bad=self.run_worker(
            ['one.npz','malformed.npz','occluded.npz','after.npz','reacquire:outside.npz'])
        self.assertEqual(tracked['tracking']['state'],'tracking')
        self.assertEqual(broken['tracking']['reason'],'invalid_input')
        self.assertEqual(broken['tracking']['state'],'tracking')
        self.assertEqual((lost['status'],lost['tracking']['state']),('tracking-lost','lost'))
        self.assertEqual(lost['tracking']['reason'],'visual_support_lost')
        for response in (lost,blocked,bad):
            self.assertFalse(response['pose_valid'])
            self.assertNotIn('pose_matrices',response)
        self.assertEqual(blocked['tracking']['reason'],'reacquisition_required')
        ready,recovered=self.run_worker(['reacquire:candidate.npz'])
        self.assertEqual(ready['tracking']['state'],'lost')
        self.assertEqual(ready['checkpoint_generation'],2)
        self.assertEqual(recovered['transition'],'catalog-reacquired')
        self.assertEqual(recovered['frame'],self.frame)
        pose=np.asarray(recovered['pose_matrices'])[-1]
        np.testing.assert_allclose(pose[:3,3],self.origin+[0,.16,0],atol=.025,rtol=0)
        ready,follow=self.run_worker(['after.npz'])
        self.assertEqual(ready['checkpoint_generation'],3)
        self.assertEqual(follow['tracking']['state'],'tracking')
        self.assertTrue(follow['pose_valid'])
        np.testing.assert_allclose(np.asarray(follow['pose_matrices'])[-1,:3,3],
                                   self.origin+[0,.20,0],atol=.025,rtol=0)

    def test_explicit_sensor_mode_survives_loss_reacquisition_and_durable_ack(self):
        option=('--sensor-mode','depth-imu')
        _,tracked,lost=self.run_worker(['one.npz','occluded.npz'],*option)
        self.assertTrue(tracked['pose_valid'])
        self.assertFalse(lost['pose_valid'])
        self.assertEqual(lost['sensor_mode'],'depth-imu')
        with CameraCheckpoint(self.rig.state,read_only=True) as db:
            self.assertEqual(db.load()[2],lost)
        self.batch('wrong-mode.npz',{k:v for k,v in self.rig.frames([4,5,6]).items() if k!='depth_m'})
        _,refused,recovered=self.run_worker(['reacquire:wrong-mode.npz','reacquire:candidate.npz'],*option)
        self.assertEqual(refused['error_code'],'sensor-mode-input-mismatch')
        self.assertFalse(refused['pose_valid'])
        self.assertEqual((recovered['sensor_mode'],recovered['position_unit']),('depth-imu','meters'))
        with CameraCheckpoint(self.rig.state,read_only=True) as db:
            self.assertEqual(db.load()[2],recovered)
        _,follow=self.run_worker(['after.npz'],*option)
        self.assertTrue(follow['pose_valid'])
        self.assertEqual((follow['sensor_mode'],follow['position_unit']),('depth-imu','meters'))
        with CameraCheckpoint(self.rig.state,read_only=True) as db:
            self.assertEqual(db.load()[2],follow)

    def test_ambiguous_candidate_never_advances_durable_generation(self):
        self.run_worker(['one.npz','occluded.npz'])
        # Duplicate the identical descriptors and geometry in an independent
        # frame; the solver must not select our preferred frame as a tie-break.
        with sqlite3.connect(self.fixture.catalog) as db:
            import aerospatial_tools.submap_catalog as catalog_module
            row=list(db.execute('SELECT * FROM map_session').fetchone())
            row[0]='duplicate'
            row[1]='another-frame'
            row[-1]=catalog_module._checksum(*row[:-1])
            db.execute('INSERT INTO map_session VALUES(?,?,?,?,?,?,?,?,?,?)',row)
        ready,rejected=self.run_worker(['reacquire:candidate.npz'])
        self.assertEqual(ready['checkpoint_generation'],2)
        self.assertFalse(rejected['pose_valid'])
        self.assertEqual(rejected['tracking']['state'],'lost')
        self.assertRegex(rejected['reason'],'ambiguous|independent')
        with CameraCheckpoint(self.rig.state,read_only=True) as db:
            self.assertEqual(db.load()[0],2)

    def test_failed_recovery_commit_keeps_lost_state_and_allows_retry(self):
        self.run_worker(['one.npz','occluded.npz'])
        with sqlite3.connect(self.rig.state) as db:
            db.execute("""CREATE TRIGGER fail_recovery BEFORE INSERT ON camera_state
                          BEGIN SELECT RAISE(ABORT,'recovery storage failure'); END""")
        ready,rejected=self.run_worker(['reacquire:candidate.npz'])
        self.assertEqual(ready['checkpoint_generation'],2)
        self.assertFalse(rejected['pose_valid'])
        self.assertEqual(rejected['tracking']['state'],'lost')
        self.assertIn('checkpoint commit failed',rejected['reason'])
        with sqlite3.connect(self.rig.state) as db:
            self.assertEqual(db.execute('SELECT generation FROM camera_state').fetchone(),(2,))
            db.execute('DROP TRIGGER fail_recovery')
        _,recovered=self.run_worker(['reacquire:candidate.npz'])
        self.assertEqual(recovered['transition'],'catalog-reacquired')

    def test_expired_recovery_and_stale_reset_preserve_durable_loss(self):
        self.run_worker(['one.npz','occluded.npz'])
        expired_ready,expired=self.run_worker(['reacquire:candidate.npz'],'--max-precommit-ms','1')
        self.assertEqual((expired_ready['checkpoint_generation'],expired['tracking']['state']),(2,'lost'))
        self.assertRegex(expired['reason'],'deadline|expired|budget')
        self.rig.init(3,self.rig.root/'stale.npz','v1')
        ready,rejected=self.run_worker(['reset:stale.npz'])
        self.assertEqual((ready['checkpoint_generation'],rejected['tracking']['state']),(2,'lost'))
        self.assertIn('loss boundary',rejected['reason'])
        _,recovered=self.run_worker(['reacquire:candidate.npz'])
        self.assertEqual(recovered['transition'],'catalog-reacquired')

    def test_stereo_reacquisition_uses_sparse_scaled_map_geometry(self):
        def stereo(frames):
            del frames['depth_m']
            frames.update(right_luma=np.roll(frames['luma'],-12,axis=2),
                          right_exposure_ns=frames['exposure_ns'],
                          right_uncertainty_ns=frames['uncertainty_ns'])
            return frames
        np.savez(self.rig.initial,**stereo(self.rig.frames([0])),
                 clock_domain='host-monotonic',imu_mount='rig-body',calibration='v1',
                 intrinsics=self.fixture.k,enu_from_body0=self.rig.eye,velocity0=[.4,0,0],
                 bias0=np.zeros(6),stereo_baseline_m=.16)
        for name,ids in [('one.npz',[1,2]),('candidate.npz',[4,5,6]),('after.npz',[7])]:
            self.batch(name,stereo(self.rig.frames(ids)))
        frames=self.rig.frames([3])
        frames['luma'][:]=0
        self.batch('occluded.npz',stereo(frames))
        ready,accepted,lost,recovered,follow=self.run_worker(
            ['one.npz','occluded.npz','reacquire:candidate.npz','after.npz'])
        self.assertEqual(ready['scale'],'calibrated-sparse-stereo-m')
        self.assertEqual(accepted['status'],'accepted')
        self.assertEqual(lost['tracking']['state'],'lost')
        self.assertEqual(recovered['transition'],'catalog-reacquired')
        self.assertTrue(follow['pose_valid'])
        np.testing.assert_allclose(np.asarray(follow['pose_matrices'])[-1,:3,3],
                                   self.origin+[0,.20,0],atol=.025,rtol=0)

    def test_enrolled_recovery_rejects_corrupt_proof_and_bridges_same_generation_gap(self):
        from ToolkitTests.Integration import test_production_capture_sync
        from aerospatial_tools.landmark_search import rgbd_features
        from aerospatial_tools.metric_slam import MetricMap
        from aerospatial_tools.submap_catalog import SubmapCatalog

        live=test_production_capture_sync.ProductionCaptureSyncTests()
        self.addCleanup(live.doCleanups)
        live.setUp()
        shift=perf_counter_ns()-3_000_000_000
        live.times+=shift
        live.receipts+=shift
        live.raw_imu+=shift
        live.imu_times+=shift
        for name in ('source_anchor_ns','host_anchor_ns','source_first_ns','source_last_ns'):
            live.imu_clock[name]+=shift
        for key in ('source_ns','host_ns'):
            live.imu_clock['holdout'][key]+=shift
        live.source_time=lambda host: int(host)-47_000_000+(int(host)-100_000_001-shift)//100_000
        live.make('initial',[0],initial=True)
        live.make('first',[1,2])
        live.make('later',[8])
        occluded=live.make('occluded',[3])
        path=live.inbox/'occluded.npz'
        with np.load(path) as archive:
            fields=dict(archive)
        fields['luma'][:]=0
        np.savez(path,**fields)
        occluded['archive_sha256']=sha256(path.read_bytes()).hexdigest()
        live.save_proof('occluded',occluded)
        # Sequence 5 was dropped; only explicit lost-state recovery may cross it.
        live.make('candidate',[5,6,7])
        live.make('bad-candidate',[5,6,7],imu_timestamp_error=1)
        live.make('other-generation',[5,6,7],generation=2)
        catalog=live.root/'catalog.sqlite3'
        metric=live.root/'scene.sqlite3'
        points,descriptors=rgbd_features(np.roll(live.image,-6,axis=1),
                                       np.full_like(live.image,2,dtype=np.float32),self.fixture.k)
        ids=[f'k{i}' for i in range(len(points))]
        with MetricMap(metric,'fixture-calibration') as store:
            for n in (1,2):
                store.observe(n,dict(zip(ids,points)),descriptors=dict(zip(ids,map(bytes,descriptors))))
        with SubmapCatalog(catalog) as store:
            store.add(metric,session_id='surveyed',frame_id='surveyed-enu',calibration='fixture-calibration')
        options=('--checkpoint',live.state,'--relocalization-catalog',catalog,
                 '--tracking-recovery-frame','surveyed-enu','--relocalization-max-age-ms','60000')
        ready,accepted,lost=live.run_worker('first.npz\noccluded.npz\n',*options)
        self.assertTrue(accepted['pose_valid'])
        self.assertEqual(lost['tracking']['state'],'lost')
        ready,wrong,unproven,recovered,later=live.run_worker(
            'reacquire:other-generation.npz\nreacquire:bad-candidate.npz\nreacquire:candidate.npz\nlater.npz\n',
            *options)
        self.assertEqual(ready['checkpoint_generation'],2)
        self.assertIn('continuity',wrong['reason'])
        self.assertIn('mapped timestamps',unproven['reason'])
        self.assertEqual(recovered['transition'],'catalog-reacquired')
        self.assertEqual(recovered['capture_clock']['left']['generation'],1)
        self.assertEqual(recovered['timing_provenance']['mode'],'verified-live-source')
        self.assertFalse(recovered['timing_provenance']['hardware_attested'])
        self.assertTrue(later['pose_valid'])

    def test_retired_origin_never_reopens_or_publishes_recovered_pose(self):
        self.run_worker(['one.npz','occluded.npz','reacquire:candidate.npz'])
        with sqlite3.connect(self.fixture.catalog) as db:
            row=db.execute('SELECT * FROM map_session').fetchone()
            db.execute('DELETE FROM map_session WHERE id=?',(row[0],))
        ready,rejected=self.run_worker(['after.npz'])
        self.assertEqual(ready['tracking']['state'],'lost')
        self.assertEqual(ready['tracking']['reason'],'catalog_revoked')
        self.assertEqual(ready['checkpoint_generation'],4)
        self.assertFalse(rejected['pose_valid'])
        self.assertNotIn('pose_matrices',rejected)
        with sqlite3.connect(self.fixture.catalog) as db:
            db.execute('INSERT INTO map_session VALUES(?,?,?,?,?,?,?,?,?,?)',row)
        # Revocation is latched even if a former snapshot is restored.
        ready,rejected=self.run_worker(['after.npz'])
        self.assertEqual(ready['tracking']['state'],'lost')
        self.assertFalse(rejected['pose_valid'])
