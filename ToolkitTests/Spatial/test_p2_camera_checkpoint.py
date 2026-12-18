"""Crash, persistence, and numerical-equivalence qualification for host camera state."""
import io
import json
import os
from pathlib import Path
import queue
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

try:
    import cv2
    import numpy as np
    from aerospatial_tools.camera_stream import serve
except ImportError as exc:
    raise unittest.SkipTest('requires mapping extras') from exc

from aerospatial_tools.camera_checkpoint import CameraCheckpoint


class CameraCheckpointTests(unittest.TestCase):
    def setUp(self):
        area = tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.root = Path(area.name)
        self.initial = self.root/'initial.npz'
        self.state = self.root/'state.sqlite3'
        self.times = 1 + np.arange(8)*100_000_000
        self.samples = 1 + np.arange(71)*10_000_000
        self.imu = np.tile([0., 0., 9.80665, 0., 0., 0.], (len(self.samples),1))
        self.image = np.random.default_rng(23).integers(0,256,(128,192),np.uint8)
        self.eye = np.eye(4)
        self.init(0,self.initial,'v1')
        self.init(4,self.root/'new.npz','v2')
        self.batch([1,2],'one.npz','v1')
        self.batch([3],'two.npz','v1')
        self.batch([5,6],'three.npz','v2')
        self.batch([7],'four.npz','v2')
        self.batch([3],'gap.npz','v1',bad=True)
        cv2.setNumThreads(1)

    def frames(self, ids):
        t = self.times[ids]
        return dict(receipt_ns=t+500, exposure_ns=t, uncertainty_ns=np.full(len(t),200),
                    luma=np.array([np.roll(self.image,-3*i,axis=1) for i in ids]),
                    body_from_camera=np.repeat(self.eye[None],len(t),axis=0),
                    depth_m=np.full((len(t),128,192),2.,np.float32))

    def init(self,i,path,label):
        matrix=self.eye.copy()
        matrix[0,3]=i*.04
        np.savez(path,**self.frames([i]),clock_domain='host-monotonic',imu_mount='rig-body',
                 calibration=label,intrinsics=[150.,150.,96.,64.],enu_from_body0=matrix,
                 velocity0=[.4,0.,0.],bias0=np.zeros(6))

    def batch(self,ids,name,label,bad=False):
        cut = -2 if bad else 0
        np.savez(self.root/name,**self.frames(ids),calibration=label,
                 imu_ns=self.samples[cut:],imu=self.imu[cut:])

    def cli(self,*extra):
        return [sys.executable,'-m','aerospatial_tools.camera_stream',str(self.initial),str(self.root),
                '--ready-event','--allow-explicit-reset',*map(str,extra)]

    def run_worker(self,lines,checkpoint=True):
        extra = ('--checkpoint',self.state) if checkpoint else ()
        child=subprocess.run(self.cli(*extra),input=lines,text=True,capture_output=True,timeout=30,check=True)
        return list(map(json.loads,child.stdout.splitlines()))

    def assert_equal_pose(self, a, b):
        self.assertEqual(a['status'], 'accepted')
        self.assertEqual(a['exposure_ns'],b['exposure_ns'])
        self.assertEqual(a['segment'],b['segment'])
        np.testing.assert_allclose(a['pose_matrices'],b['pose_matrices'],rtol=0,atol=1e-11)

    @staticmethod
    def read_line(child):
        result=queue.Queue(maxsize=1)
        threading.Thread(target=lambda: result.put(child.stdout.readline()),daemon=True).start()
        return json.loads(result.get(timeout=15))

    def test_kill_and_restart_equivalent_to_uninterrupted_nonzero_trajectory(self):
        baseline=self.run_worker('one.npz\ntwo.npz\nreset:new.npz\nthree.npz\nfour.npz\n',False)
        with subprocess.Popen(self.cli('--checkpoint',self.state),stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True) as child:
            try:
                ready=self.read_line(child)
                self.assertEqual(ready['checkpoint_generation'],0)
                child.stdin.write('one.npz\n')
                child.stdin.flush()
                first=self.read_line(child)
                self.assert_equal_pose(first,baseline[1])
            finally:
                child.kill()
                child.wait(timeout=10)
        self.initial.unlink()   # Resume from the committed image/state, not the old initial file.
        recovered=self.run_worker('one.npz\ngap.npz\ntwo.npz\nreset:new.npz\nthree.npz\n')
        self.assertEqual(recovered[0]['last_committed'],first)
        self.assertEqual([x['status'] for x in recovered],['ready','rejected','rejected','accepted','reset','accepted'])
        self.assert_equal_pose(recovered[3],baseline[2])
        self.assertAlmostEqual(recovered[3]['pose_matrices'][0][0][3],.12,delta=.002)
        self.assert_equal_pose(recovered[5],baseline[4])
        self.assertAlmostEqual(recovered[5]['pose_matrices'][-1][0][3],.08,delta=.002)
        again, final=self.run_worker('four.npz\n')
        self.assertEqual((again['segment'],again['checkpoint_generation']),(2,4))
        self.assert_equal_pose(final,baseline[5])

    def test_durable_ack_exists_even_if_the_pipe_did_not_receive_it(self):
        script = '''
import io,os,sys
from pathlib import Path
from aerospatial_tools.camera_stream import serve
from aerospatial_tools.camera_checkpoint import CameraCheckpoint
class FailedPipe:
    def write(self,message):
        os._exit(91)
with CameraCheckpoint(Path(sys.argv[3])) as db:
    serve(Path(sys.argv[1]),Path(sys.argv[2]),io.StringIO('one.npz\\n'),FailedPipe(),checkpoint=db,max_precommit_ns=5_000_000_000)
'''
        child=subprocess.run([sys.executable,'-c',script,str(self.initial),str(self.root),str(self.state)],timeout=30)
        self.assertEqual(child.returncode,91)
        ready, next_batch=self.run_worker('two.npz\n')
        self.assertEqual(ready['last_committed']['batch'],'one.npz')
        self.assertEqual(next_batch['status'],'accepted')

    def test_sql_failure_rolls_back_checkpoint_and_in_memory_state(self):
        with CameraCheckpoint(self.state) as checkpoint:
            with checkpoint._db:
                checkpoint._db.execute('''CREATE TRIGGER fail_checkpoint BEFORE INSERT ON camera_state
                                           BEGIN SELECT RAISE(ABORT,'test storage fault'); END''')
            class Feed(io.StringIO):
                requests=0
                def readline(inner,*args):
                    inner.requests+=1
                    if inner.requests==2:
                        self.assertIsNone(checkpoint.load())
                        with checkpoint._db:
                            checkpoint._db.execute('DROP TRIGGER fail_checkpoint')
                    return super().readline(*args)
            out=io.StringIO()
            serve(self.initial,self.root,Feed('one.npz\none.npz\n'),out,checkpoint=checkpoint,
                  max_precommit_ns=5_000_000_000)
            bad, good=map(json.loads,out.getvalue().splitlines())
            self.assertEqual(bad['status'],'rejected')
            self.assertEqual(good['status'],'accepted')
            self.assertEqual(checkpoint.load()[0],1)

    def test_dirty_sqlite_process_cannot_publish_a_partial_update(self):
        self.run_worker('one.npz\n')
        child=subprocess.run([sys.executable,'-c',
            "import os,sqlite3,sys; db=sqlite3.connect(sys.argv[1]); "
            "db.execute('PRAGMA cache_size=2'); db.execute('BEGIN IMMEDIATE'); "
            "db.execute('UPDATE camera_state SET payload=zeroblob(2097152)'); os._exit(92)",
            str(self.state)],timeout=10)
        self.assertEqual(child.returncode,92)
        ready, result=self.run_worker('two.npz\n')
        self.assertEqual((ready['checkpoint_generation'],result['status']),(1,'accepted'))

    def test_checksum_stale_writer_and_unsupported_database_refuse(self):
        self.run_worker('one.npz\n')
        with CameraCheckpoint(self.state) as checkpoint:
            generation, payload, ack=checkpoint.load()
            with CameraCheckpoint(self.state) as other:
                with self.assertRaisesRegex(ValueError,'stale'):
                    other.commit(0,payload,ack)
            self.assertEqual(checkpoint.load()[0],generation)
            with checkpoint._db:
                checkpoint._db.execute('UPDATE camera_state SET payload=zeroblob(length(payload))')
            with self.assertRaisesRegex(ValueError,'checksum'):
                checkpoint.load()
        bad=subprocess.run(self.cli('--checkpoint',self.state),input='',text=True,capture_output=True,timeout=10)
        self.assertNotEqual(bad.returncode,0)
        self.assertIn('checksum',bad.stderr)
        with CameraCheckpoint(self.state) as checkpoint:
            with checkpoint._db:
                checkpoint._db.execute('UPDATE camera_state SET version=99')
            with self.assertRaisesRegex(ValueError,'unsupported'):
                checkpoint.load()
        if os.name=='posix':
            self.state.chmod(0o644)
            with self.assertRaisesRegex(ValueError,'private'):
                CameraCheckpoint(self.state)

    def test_stereo_state_retains_calibration_and_depth_mode(self):
        right=np.roll(self.image,-12,axis=1)
        def stereo(ids):
            f=self.frames(ids)
            del f['depth_m']
            f['luma']=np.repeat(self.image[None],len(ids),axis=0)
            f['right_luma']=np.repeat(right[None],len(ids),axis=0)
            f['right_exposure_ns']=self.times[ids]
            f['right_uncertainty_ns']=np.full(len(ids),200)
            return f
        np.savez(self.initial,**stereo([0]),clock_domain='host-monotonic',imu_mount='rig-body',
                 calibration='stereo',intrinsics=[150.,150.,96.,64.],enu_from_body0=self.eye,
                 velocity0=np.zeros(3),bias0=np.zeros(6),stereo_baseline_m=.16)
        for i,name in enumerate(('one.npz','two.npz'),1):
            np.savez(self.root/name,**stereo([i]),calibration='stereo',imu_ns=self.samples,imu=self.imu)
        baseline=self.run_worker('one.npz\ntwo.npz\n',False)
        self.run_worker('one.npz\n')
        self.initial.unlink()
        ready, pose=self.run_worker('two.npz\n')
        self.assertEqual(ready['scale'],'calibrated-sparse-stereo-m')
        self.assertEqual(ready['calibration'],'stereo')
        self.assert_equal_pose(pose,baseline[2])

    def test_an_unrelated_sqlite_file_is_not_adopted_or_modified(self):
        with sqlite3.connect(self.state) as unrelated:
            unrelated.execute('CREATE TABLE other_db(important TEXT)')
            unrelated.execute("INSERT INTO other_db VALUES('preserve')")
        self.state.chmod(0o600)
        raw=self.state.read_bytes()
        with self.assertRaisesRegex(OSError,'not an AeroSpatial'):
            CameraCheckpoint(self.state)
        self.assertEqual(self.state.read_bytes(),raw)

    def test_durable_checkpoint_does_not_promise_a_hard_service_deadline(self):
        denied=subprocess.run(self.cli('--checkpoint',self.state,'--max-service-ms',100),
                              input='',text=True,capture_output=True,timeout=10)
        self.assertEqual(denied.returncode,2)
        self.assertIn('bounded service deadline',denied.stderr)
        self.assertFalse(self.state.exists())

    def run_timed(self, checkpoint, requests, *, reset=False, output=None):
        out = io.StringIO() if output is None else output
        now = [1_000_000_000]
        # Deterministic shared monotonic clock across host, solver and journal.
        tick = lambda: now[0]
        def read(*args):
            now[0] = 1_000_000_000
            return requests.readline(*args)
        class Source:
            def readline(self, *args):
                return read(*args)
        source = Source()
        return now, out, lambda: self._serve_timed(checkpoint, source, out, tick, reset)

    def _serve_timed(self, checkpoint, source, out, tick, reset):
        with (patch('aerospatial_tools.camera_stream.perf_counter_ns', tick),
              patch('aerospatial_tools.incremental_vio.perf_counter_ns', tick),
              patch('aerospatial_tools.camera_checkpoint.perf_counter_ns', tick)):
            serve(self.initial, self.root, source, out, allow_reset=reset,
                  checkpoint=checkpoint, max_precommit_ns=20_000_000)

    def test_staged_pose_timeout_rolls_back_disk_and_memory_then_exact_retry(self):
        baseline = self.run_worker('one.npz\ntwo.npz\n', False)
        with CameraCheckpoint(self.state) as state:
            outer = self
            class Feed(io.StringIO):
                count = 0
                def readline(inner, *args):
                    inner.count += 1
                    if inner.count == 2:
                        outer.assertIsNone(state.load())
                        state._db.set_trace_callback(None)
                    return super().readline(*args)
            now, out, run = self.run_timed(state, Feed('one.npz\none.npz\ntwo.npz\n'))
            def expire_after_insert(sql):
                if sql.startswith('INSERT OR REPLACE'):
                    now[0] += 21_000_000
            state._db.set_trace_callback(expire_after_insert)
            run()
            late, first, second = map(json.loads,out.getvalue().splitlines())
            self.assertRegex(late['reason'], 'precommit budget')
            self.assertEqual(late['status'], 'rejected')
            self.assert_equal_pose(first, baseline[1])
            self.assert_equal_pose(second, baseline[2])
            self.assertEqual(state.load()[0], 2)

    def test_expired_reset_preserves_existing_calibration_generation_and_segment(self):
        self.run_worker('one.npz\n')
        baseline = self.run_worker('one.npz\ntwo.npz\nreset:new.npz\nthree.npz\n', False)
        with CameraCheckpoint(self.state) as state:
            before = state.load()
            outer = self
            class Feed(io.StringIO):
                count = 0
                def readline(inner, *args):
                    inner.count += 1
                    if inner.count == 2:
                        outer.assertEqual(state.load(), before)
                        state._db.set_trace_callback(None)
                    return super().readline(*args)
            now, out, run = self.run_timed(state,
                Feed('reset:new.npz\ntwo.npz\nreset:new.npz\nthree.npz\n'), reset=True)
            def expire_after_insert(sql):
                if sql.startswith('INSERT OR REPLACE'):
                    now[0] += 21_000_000
            state._db.set_trace_callback(expire_after_insert)
            run()
            late, prior, reset, nxt = map(json.loads,out.getvalue().splitlines())
            self.assertRegex(late['reason'], 'precommit budget')
            self.assert_equal_pose(prior, baseline[2])
            self.assertEqual((reset['status'],reset['segment'],reset['calibration']), ('reset',2,'v2'))
            self.assert_equal_pose(nxt, baseline[4])
            self.assertEqual(state.load()[0], 4)

    def test_elapsed_during_final_commit_is_not_a_rejection_even_when_pipe_breaks(self):
        self.run_worker('one.npz\n')
        class BrokenOnce(io.StringIO):
            def write(inner, message):
                if not inner.getvalue():
                    super().write('pipe closed')
                    raise BrokenPipeError('simulated pipe failure')
                return super().write(message)
        with CameraCheckpoint(self.state) as state:
            now, out, run = self.run_timed(state, io.StringIO('reset:new.npz\n'), reset=True,
                                          output=BrokenOnce())
            def expire_during_commit(sql):
                if sql == 'COMMIT':
                    now[0] += 21_000_000
            state._db.set_trace_callback(expire_during_commit)
            with self.assertRaises(BrokenPipeError):
                run()
            self.assertEqual(out.getvalue(), 'pipe closed')  # No second write claiming rejection.
        ready, old_reset, pose = self.run_worker('reset:new.npz\nthree.npz\n')
        ack = ready['last_committed']
        self.assertEqual((ready['checkpoint_generation'],ack['status'],ack['segment']), (2,'reset',2))
        self.assertEqual(old_reset['status'], 'rejected')
        self.assertEqual((pose['status'],pose['segment']), ('accepted',2))

    def test_cli_precommit_budget_success_and_validation(self):
        budget = ('--max-precommit-ms',5000)
        for extra in (budget, ('--checkpoint',self.state,'--max-precommit-ms',0),
                      ('--checkpoint',self.state,*budget,'--max-service-ms',5000)):
            denied = subprocess.run(self.cli(*extra),input='',text=True,capture_output=True,timeout=15)
            self.assertEqual(denied.returncode,2,denied.stderr)
            self.assertFalse(self.state.exists())
        child = subprocess.run(self.cli('--checkpoint',self.state,*budget),
                               input='one.npz\nreset:new.npz\nthree.npz\n',text=True,
                               capture_output=True,timeout=20,check=True)
        self.assertEqual([json.loads(x)['status'] for x in child.stdout.splitlines()],
                         ['ready','accepted','reset','accepted'])
        ready, pose = self.run_worker('four.npz\n')
        self.assertEqual((ready['checkpoint_generation'],pose['segment']), (3,2))

    def test_write_lock_wait_budget_released_retry_keeps_generation(self):
        self.run_worker('one.npz\n')
        with CameraCheckpoint(self.state) as state, sqlite3.connect(self.state) as blocker:
            previous = state.load()
            blocker.execute('BEGIN IMMEDIATE')
            now, out, run = self.run_timed(state, io.StringIO('two.npz\n'))
            run()
            rejected = json.loads(out.getvalue())
            self.assertEqual(rejected['status'], 'rejected')
            self.assertRegex(rejected['reason'], 'checkpoint commit failed')
            self.assertEqual(state._db.execute('PRAGMA busy_timeout').fetchone(), (20,))
            self.assertEqual(state.load(), previous)
            blocker.rollback()
            now, out, run = self.run_timed(state, io.StringIO('two.npz\n'))
            run()
            self.assertEqual(json.loads(out.getvalue())['status'], 'accepted')
            self.assertEqual(state.load()[0], 2)
