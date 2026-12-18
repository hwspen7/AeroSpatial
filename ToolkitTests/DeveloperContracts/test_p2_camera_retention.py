"""Retention plans protect unverified, recently updated and explicitly kept sessions."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch

from ToolkitTests.Spatial import test_p2_camera_checkpoint as camera_tests
from aerospatial_tools.camera_checkpoint import CameraCheckpoint
from aerospatial_tools.camera_retention import _DAY, _time, preview
from aerospatial_tools.camera_sessions import discover, restore_record


class CameraRetentionTests(unittest.TestCase):
    def setUp(self):
        fixture=camera_tests.CameraCheckpointTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        fixture.run_worker('one.npz\n')
        self.payload=fixture.state.read_bytes()
        fixture.state.unlink()
        self.root=fixture.root
        self.now=_time('2026-12-18T15:00:00Z')

    def named(self,name,days,*,data=None,extra_ns=0):
        path=self.root/(name+'.sqlite3')
        path.write_bytes(self.payload if data is None else data)
        path.chmod(0o600)
        stamp=self.now-days*_DAY+extra_ns
        os.utime(path,ns=(stamp,stamp))
        return path

    def plan(self,*,keep=1,protect=(),key=None):
        return preview(self.root,max_age_days=30,keep_latest=keep,
                       protected=protect,encryption_key=key,as_of_ns=self.now)

    def test_ties_and_boundaries_in_utc_no_data_changes(self):
        for name,days in [('tied-a',32),('tied-b',32),('expired',90),('protected',100),('future',-1)]:
            self.named(name,days)
        # First prove ties at a cutoff older than the age policy.
        out=self.plan(protect=('protected',))
        report={r['session_id']:r for r in out['sessions']}
        self.assertEqual(report['tied-a']['reason'],'newest-or-tied')
        self.assertEqual(report['tied-b']['reason'],'newest-or-tied')
        self.assertEqual(report['future']['reason'],'invalid-file-time')
        self.assertEqual(report['expired']['decision'],'review')
        self.assertEqual(report['protected']['reason'],'explicitly-protected')
        self.named('boundary',30)
        self.named('past-boundary',30,extra_ns=-1000)
        before={p.name:(p.read_bytes(),p.stat().st_mtime_ns) for p in self.root.glob('*.sqlite3')}
        out=self.plan(protect=('protected',))
        report={r['session_id']:r for r in out['sessions']}
        self.assertEqual(report['boundary']['decision'],'keep')
        self.assertEqual(report['past-boundary']['decision'],'review')
        self.assertEqual(sum(out['counts'].values()),7)
        self.assertEqual(sum(out['main_file_bytes_by_decision'].values()),sum(len(raw) for raw,_ in before.values()))
        self.assertEqual(before,{p.name:(p.read_bytes(),p.stat().st_mtime_ns) for p in self.root.glob('*.sqlite3')})

    def test_busy_corrupt_and_empty_sessions_are_never_review_candidates(self):
        self.named('valid-old',90)
        self.named('valid-new',1)
        busy=self.named('busy',90)
        sentinel=Path(str(busy)+'-wal')
        sentinel.write_bytes(b'untouched-sidecar')
        bad=self.named('corrupt',90,data=b'not sqlite')
        with CameraCheckpoint(self.root/'empty.sqlite3'):
            pass
        raw=bad.read_bytes()
        with patch('aerospatial_tools.camera_sessions.CameraCheckpoint',wraps=CameraCheckpoint) as opener:
            out=self.plan()
        self.assertNotIn(busy,[c.args[0] for c in opener.call_args_list])
        report={r['session_id']:r for r in out['sessions']}
        self.assertEqual(report['valid-old']['decision'],'review')
        for name in ('busy','corrupt','empty'):
            self.assertEqual(report[name]['decision'],'hold')
        self.assertEqual(sentinel.read_bytes(),b'untouched-sidecar')
        self.assertEqual(bad.read_bytes(),raw)

    def test_snapshot_that_changes_during_verification_is_held(self):
        path=self.named('running',95)
        before=path.read_bytes()
        with patch('aerospatial_tools.camera_sessions.restore_record',side_effect=self._change(path)):
            result=discover(self.root)
        self.assertEqual(result,[dict(session_id='running',checkpoint='running.sqlite3',status='unavailable')])
        self.assertEqual(path.read_bytes(),before)

    def _change(self,path):
        def change(payload,ack):
            outcome=restore_record(payload,ack)
            stamp=self.now-40*_DAY
            os.utime(path,ns=(stamp,stamp))
            return outcome
        return change

    def test_encrypted_locked_is_held_wrong_key_or_no_key(self):
        try:
            import cryptography
        except ImportError as exc:
            self.skipTest(str(exc))
        self.named('new',1)
        plain=self.named('temporary-input',80)
        key=b'k'*32
        target=self.root/'private-old.sqlite3'
        with CameraCheckpoint(plain,read_only=True) as src, CameraCheckpoint(target,encryption_key=key) as dst:
            _,payload,ack=src.load()
            dst.commit(0,payload,ack)
        plain.unlink()
        stamp=self.now-80*_DAY
        os.utime(target,ns=(stamp,stamp))
        for wrong in (None,b'!'*32):
            row=self.plan(key=wrong)['sessions'][1]
            self.assertEqual((row['session_id'],row['decision'],row['reason']),('private-old','hold','locked'))
        self.assertEqual(self.plan(key=key)['sessions'][1]['decision'],'review')

    def test_cli_requires_explicit_policy_and_reports_only_main_file_metadata(self):
        self.named('old',80)
        self.named('new',1)
        cmd=[sys.executable,'-m','aerospatial_tools.camera_retention',str(self.root),
             '--max-age-days','30','--keep-latest','1','--as-of','2026-12-18T15:00:00Z']
        value=json.loads(subprocess.check_output(cmd,text=True,timeout=20))
        self.assertEqual(value['counts'],dict(keep=1,hold=0,review=1))
        self.assertNotIn('snapshot',value['sessions'][0])
        self.assertNotIn('calibration',value['sessions'][0])
        for arg in [cmd[:-1]+['2026-12-18T10:00:00-05:00'],cmd+['--protect','missing'],cmd+['--delete']]:
            child=subprocess.run(arg,text=True,capture_output=True,timeout=20)
            self.assertEqual(child.returncode,2)
        with self.assertRaises(ValueError):
            self.plan(keep=0)
        self.assertTrue((self.root/'old.sqlite3').is_file())
