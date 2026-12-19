"""Actual camera worker admission with known exposure truth and injected delivery jitter."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np


class ProductionCaptureSyncTests(unittest.TestCase):
    def setUp(self):
        area=TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.root=Path(area.name)
        self.state=self.root/'session.sqlite3'
        self.inbox=self.root/'inbox'
        self.trust=self.root/'trust'
        self.inbox.mkdir()
        self.trust.mkdir()
        self.image=np.random.default_rng(23).integers(0,256,(128,192),np.uint8)
        self.eye=np.eye(4)
        self.times=100_000_001+100_000_000*np.arange(9)
        self.receipts=self.times+np.array([500_000,9_200_000,1_300_000,7_700_000,2_000_000,
                                         3_300_000,6_000_000,1_500_000,4_700_000])
        self.imu_times=100_000_001+10_000_000*np.arange(81)
        self.imu=np.tile([0.,0.,9.80665,0.,0.,0.],(len(self.imu_times),1))
        self.make('initial', [0], initial=True)
        self.make('first', [1,2])
        self.make('next', [3])
        self.make('reset', [4], initial=True,generation=2)
        self.make('fresh', [5,6],generation=2)

    @staticmethod
    def source_time(host):
        return int(host)-47_000_000+(int(host)-100_000_001)//100_000

    def make(self,name,ids,*,initial=False,generation=1,mono='left-clock',skew=0,stereo=False,truncated_imu=False):
        t=self.times[ids]
        pixels=np.array([np.roll(self.image,-3*i,axis=1) for i in ids])
        archive=dict(exposure_ns=t,receipt_ns=self.receipts[ids],uncertainty_ns=np.full(len(ids),50_000),
                     luma=pixels,body_from_camera=np.repeat(self.eye[None],len(ids),axis=0),
                     calibration='fixture-calibration')
        if stereo:
            archive.update(right_luma=np.roll(pixels,-10,axis=2),right_exposure_ns=t+skew,
                           right_uncertainty_ns=np.full(len(ids),50_000))
            if initial:
                archive['stereo_baseline_m']=.15
        else:
            archive['depth_m']=np.full((len(ids),*self.image.shape),2.,np.float32)
        if initial:
            matrix=self.eye.copy()
            matrix[0,3]=ids[0]*.04
            archive.update(enu_from_body0=matrix,intrinsics=[150.,150.,96.,64.],
                           velocity0=[.4,0.,0.],bias0=np.zeros(6),imu_mount='rig-body',
                           clock_domain='host-monotonic')
        else:
            tail=slice(-2,None) if truncated_imu else slice(None)
            archive.update(imu_ns=self.imu_times[tail],imu=self.imu[tail])
        path=self.inbox/(name+'.npz')
        np.savez(path,**archive)
        digest=sha256(path.read_bytes()).hexdigest()
        def proof(clock,sensor_times):
            anchor_lo=int(sensor_times[0])-30_000_000
            anchor_hi=int(sensor_times[-1])+30_000_000
            held_out=int(sensor_times[0])+10_000_000
            def point(host,noise=0):
                return dict(source_ns=str(self.source_time(host)),host_ns=str(host+noise),uncertainty_ns=300)
            return dict(schema='aerospatial.camera-archive-clock/1',archive_sha256=digest,
                        clock_domain='host-monotonic',source_kind='measured-exposure',
                        capture_id='simulation-calibrated-rig',source_clock=clock,generation=generation,
                        calibration='fixture-calibration',drift_bound_ppm=20,
                        timing_anchors=[point(anchor_lo),point(anchor_hi)],holdout=[point(held_out,80)],
                        frames=[dict(generation=generation,source_clock=clock,
                                     capture_id='simulation-calibrated-rig',
                                     sequence=i+1-(4 if generation==2 else 0),
                                     receipt_ns=str(self.receipts[i]),source_ns=str(self.source_time(host)))
                                for i,host in zip(ids,sensor_times)])
        record=proof(mono,t)
        if stereo:
            record['stereo_right']=proof('right-clock',t+skew)
        self.save_proof(name,record)
        return record

    def save_proof(self,name,record):
        (self.trust/(name+'.clock.json')).write_text(json.dumps(record),encoding='utf-8')

    def run_worker(self,requests,*extra,initial='initial',check=True):
        config=dict(schema='aerospatial.live-camera-source/1',capture_id='simulation-calibrated-rig',
                    calibration='fixture-calibration',left_clock='left-clock',
                    right_clock='right-clock' if initial.startswith('stereo') else None)
        (self.trust/'source.json').write_text(json.dumps(config),encoding='utf-8')
        cmd=[sys.executable,'-m','aerospatial_tools.camera_stream',str(self.inbox/(initial+'.npz')),
             str(self.inbox),'--require-exposure-proof','--live-proof-directory',str(self.trust),
             '--ready-event','--allow-explicit-reset',*map(str,extra)]
        process=subprocess.run(cmd,input=requests,text=True,capture_output=True,timeout=35,check=check)
        if not check:
            return process
        return list(map(json.loads,process.stdout.splitlines()))

    def test_live_camera_and_replay_have_distinct_provenance(self):
        inbox=self.root/'comparison-inbox'
        trusted=self.root/'trusted-clock'
        inbox.mkdir()
        trusted.mkdir()
        config=dict(schema='aerospatial.live-camera-source/1',capture_id='simulation-calibrated-rig',
                    calibration='fixture-calibration',left_clock='left-clock',right_clock=None)
        (trusted/'source.json').write_text(json.dumps(config),encoding='utf-8')
        for name in ('initial','first','next'):
            (self.inbox/(name+'.npz')).replace(inbox/(name+'.npz'))
            (self.trust/(name+'.clock.json')).replace(inbox/(name+'.clock.json'))
        argv=[sys.executable,'-m','aerospatial_tools.camera_stream',str(inbox/'initial.npz'),
              str(inbox),'--ready-event']
        def worker(*args,requests='first.npz\n'):
            return subprocess.run([*argv,*map(str,args)],input=requests,text=True,capture_output=True,timeout=30)
        replay=worker('--replay')
        self.assertEqual(replay.returncode,0,replay.stderr)
        events=list(map(json.loads,replay.stdout.splitlines()))
        self.assertEqual(events[-1]['timing_provenance'],
                         dict(mode='unverified-replay',exposure='unverified-archive-time',hardware_attested=False))
        checked_replay=worker('--calibrated-replay')
        self.assertEqual(checked_replay.returncode,0,checked_replay.stderr)
        self.assertEqual(json.loads(checked_replay.stdout.splitlines()[-1])['timing_provenance']['mode'],'calibrated-replay')
        missing=worker('--require-exposure-proof')
        self.assertNotEqual(missing.returncode,0)
        self.assertIn('--live-proof-directory',missing.stderr)
        forged=worker('--live-proof-directory',trusted)
        self.assertNotEqual(forged.returncode,0)  # Proof inside the inbox only.
        (inbox/'initial.clock.json').replace(trusted/'initial.clock.json')
        (inbox/'first.clock.json').replace(trusted/'first.clock.json')
        valid=worker('--require-exposure-proof','--live-proof-directory',trusted,
                     '--checkpoint',self.state,requests='first.npz\nnext.npz\n')
        self.assertEqual(valid.returncode,0,valid.stderr)
        ready,accepted,rejected=map(json.loads,valid.stdout.splitlines())
        self.assertEqual([ready['status'],accepted['status'],rejected['status']],['ready','accepted','rejected'])
        self.assertEqual(accepted['timing_provenance']['mode'],'verified-live-source')
        self.assertEqual(accepted['timing_provenance']['exposure'],'calibrated-sensor-exposure')
        self.assertEqual(accepted['capture_clock']['left']['maximum_uncertainty_ns'],50_000)
        self.assertFalse(accepted['timing_provenance']['hardware_attested'])
        replay_promotion=worker('--replay','--checkpoint',self.state)
        self.assertNotEqual(replay_promotion.returncode,0)
        self.assertIn('exposure-proof admission mode',replay_promotion.stderr)
        (trusted/'source.json').write_text(json.dumps(config | {'left_clock':'not-enrolled'}),encoding='utf-8')
        wrong=worker('--live-proof-directory',trusted,'--checkpoint',self.state)
        self.assertNotEqual(wrong.returncode,0)
        self.assertIn('enrolled exposure source',wrong.stderr)

    def test_production_worker_uses_calibrated_exposure_under_jitter_and_safe_reconnect(self):
        events=self.run_worker('first.npz\nfirst.npz\nfresh.npz\nnext.npz\nreset:reset.npz\nfresh.npz\n')
        self.assertEqual([x['status'] for x in events],
                         ['ready','accepted','rejected','rejected','accepted','reset','accepted'])
        self.assertEqual([int(x) for x in events[1]['exposure_ns']],self.times[[1,2]].tolist())
        clock=events[1]['capture_clock']['left']
        self.assertEqual(clock['receipt_ns'],list(map(str,self.receipts[[1,2]])))
        self.assertEqual(clock['source_exposure_ns'],list(map(lambda t:str(self.source_time(t)),self.times[[1,2]])))
        self.assertLessEqual(clock['maximum_holdout_error_ns'],100)
        self.assertFalse(events[1]['capture_clock']['hardware_attested'])
        self.assertEqual(events[-1]['capture_clock']['left']['generation'],2)
        self.assertEqual(events[-1]['segment'],2)

    def test_missing_corrupt_or_contradictory_proof_preserves_durable_retry(self):
        base=self.make('first',[1,2])
        self.make('bad-holdout',[1,2])
        proof=json.loads((self.trust/'bad-holdout.clock.json').read_text())
        proof['holdout'][0]['host_ns']=str(int(proof['holdout'][0]['host_ns'])+4_000_000)
        self.save_proof('bad-holdout',proof)
        bad_digest=self.make('bad-digest',[1,2])
        bad_digest['archive_sha256']='a'*64
        self.save_proof('bad-digest',bad_digest)
        wrong_generation=self.make('wrong-generation',[1,2])
        wrong_generation['frames'][0]['generation']=3
        self.save_proof('wrong-generation',wrong_generation)
        reordered=self.make('reordered',[1,2])
        reordered['frames'].reverse()
        self.save_proof('reordered',reordered)
        receipt=self.make('receipt',[1,2])
        receipt['source_kind']='host-receipt'
        self.save_proof('receipt',receipt)
        self.make('missing',[1,2])
        (self.trust/'missing.clock.json').unlink()
        self.make('too-large',[1,2])
        (self.trust/'too-large.clock.json').write_bytes(b'x'*(1024*1024+1))
        noninteger=self.make('noninteger',[1,2])
        noninteger_path=self.inbox/'noninteger.npz'
        with np.load(noninteger_path,allow_pickle=False) as record:
            invalid_archive=dict(record)
        invalid_archive['exposure_ns']=np.array([np.inf,23.0])
        np.savez(noninteger_path,**invalid_archive)
        noninteger['archive_sha256']=sha256(noninteger_path.read_bytes()).hexdigest()
        self.save_proof('noninteger',noninteger)
        self.make('insufficient-imu',[1,2],truncated_imu=True)
        requests=[f'{name}.npz' for name in ('bad-holdout','bad-digest','wrong-generation','reordered',
                                              'receipt','missing','too-large','insufficient-imu','noninteger','first')]
        events=self.run_worker('\n'.join(requests)+'\n','--checkpoint',self.state)
        self.assertTrue(all(x['status']=='rejected' for x in events[1:-1]),events)
        self.assertIn('held-out',events[1]['reason'])
        self.assertIn('digest',events[2]['reason'])
        self.assertEqual(events[-1]['status'],'accepted')
        self.assertEqual(events[-1]['capture_clock']['left']['capture_id'],base['capture_id'])
        resumed=self.run_worker('first.npz\nnext.npz\n','--checkpoint',self.state)
        self.assertEqual(resumed[0]['last_committed'],events[-1])
        self.assertEqual([x['status'] for x in resumed],['ready','rejected','accepted'])
        legacy_run=subprocess.run([sys.executable,'-m','aerospatial_tools.camera_stream',str(self.inbox/'initial.npz'),
                                   str(self.inbox),'--checkpoint',str(self.state),'--ready-event'],
                                  input='',capture_output=True,text=True,timeout=15)
        self.assertNotEqual(legacy_run.returncode,0)
        self.assertIn('exposure-proof admission mode',legacy_run.stderr)

    def test_dual_clock_proof_and_skew_in_production_stereo_path(self):
        self.make('stereo-init',[0],initial=True,stereo=True,skew=20_000)
        self.make('unsynced',[1],stereo=True,skew=3_000_000)
        absent=self.make('missing-right',[1],stereo=True,skew=20_000)
        absent.pop('stereo_right')
        self.save_proof('missing-right',absent)
        self.make('valid-stereo',[1],stereo=True,skew=20_000)
        events=self.run_worker('missing-right.npz\nunsynced.npz\nvalid-stereo.npz\n',initial='stereo-init')
        self.assertEqual([x['status'] for x in events],['ready','rejected','rejected','accepted'],events)
        self.assertEqual(events[-1]['capture_clock']['right']['source_clock'],'right-clock')

    def test_startup_time_limit_and_denied_proof_do_not_publish(self):
        self.make('bad-initial',[0],initial=True)
        path=self.trust/'bad-initial.clock.json'
        if os.name=='posix':
            path.unlink()
            path.symlink_to(self.trust/'initial.clock.json')
        else:
            path.unlink()
        denied=self.run_worker('first.npz\n',initial='bad-initial',check=False)
        self.assertNotEqual(denied.returncode,0)
        self.assertEqual(denied.stdout,'')
        deadline=self.run_worker('first.npz\n','--max-service-ms','1')
        self.assertEqual([x['status'] for x in deadline],['ready','rejected'])
        self.assertIn('deadline',deadline[-1]['reason'])


if __name__=='__main__':
    unittest.main()
