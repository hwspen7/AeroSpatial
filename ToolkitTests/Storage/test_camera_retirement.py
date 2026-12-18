"""End-to-end retirement with a real encrypted backup and independent writer."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

from ToolkitTests.Spatial import test_p2_camera_checkpoint as fixtures
from aerospatial_tools.camera_checkpoint import CameraCheckpoint


class CameraRetirementTests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixtures.CameraCheckpointTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.run_worker('one.npz\n')
        self.source=self.fixture.state
        self.recent=self.source.with_name('keep.sqlite3')
        self.recent.write_bytes(self.source.read_bytes())
        self.recent.chmod(0o600)
        then=time.time()-90*86400
        os.utime(self.source,(then,then))
        with CameraCheckpoint(self.source,read_only=True) as db:
            self.record=db.load_versioned()
        self.archive_dir=Path(tempfile.mkdtemp(dir=self.source.parent))
        self.archive=self.archive_dir/'retired.sqlite3'
        self.key=os.urandom(32)
        self.keyfile=self.archive_dir/'key'
        self.keyfile.write_bytes(self.key)
        self.keyfile.chmod(0o600)

    def command(self,*extra):
        return [sys.executable,'-m','aerospatial_tools.camera_retention',str(self.source.parent),
                '--max-age-days','30','--keep-latest','1',*map(str,extra)]

    def options(self,*,token=None,path=None):
        return ('--delete-session','state','--backup',path or self.archive,
                '--backup-key-file',self.keyfile,'--expected-checkpoint',token or self.record[3])

    def run_cli(self,*extra):
        return subprocess.run(self.command(*extra),capture_output=True,text=True,timeout=20)

    def test_dry_run_then_actual_unlink_exact_encrypted_backup_and_replay(self):
        old=self.source.read_bytes()
        dry=self.run_cli()
        self.assertEqual(dry.returncode,0,dry.stderr)
        self.assertEqual(json.loads(dry.stdout)['counts']['review'],1)
        self.assertEqual(self.source.read_bytes(),old)
        self.assertFalse(self.archive.exists())
        unconfirmed=self.run_cli(*self.options())
        self.assertEqual(unconfirmed.returncode,2,unconfirmed.stderr)
        self.assertIn('confirm-delete',unconfirmed.stderr)
        self.assertFalse(self.archive.exists())
        retired=self.run_cli(*self.options(),'--confirm-delete')
        self.assertEqual(retired.returncode,0,retired.stderr)
        self.assertEqual(json.loads(retired.stdout)['status'],'retired')
        self.assertFalse(self.source.exists())
        self.assertTrue(self.recent.is_file())
        with CameraCheckpoint(self.archive,read_only=True,encryption_key=self.key) as db:
            self.assertEqual(db.load_versioned()[:3],self.record[:3])
        resumed=subprocess.run(self.fixture.cli('--checkpoint',self.archive,'--checkpoint-key-file',self.keyfile),
                               input='two.npz\n',capture_output=True,text=True,timeout=20,check=True)
        self.assertEqual(json.loads(resumed.stdout.splitlines()[-1])['status'],'accepted')

    def test_refuses_busy_writer_and_preserves_source(self):
        before=self.source.read_bytes()
        child=subprocess.Popen(self.fixture.cli('--checkpoint',self.source),stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            ready=self.fixture.read_line(child)
            self.assertEqual(ready['checkpoint_generation'],1)
            attempt=self.run_cli(*self.options(),'--confirm-delete')
            self.assertEqual(attempt.returncode,2,attempt.stderr)
            self.assertIn('busy',attempt.stderr)
            self.assertFalse(self.archive.exists())
            self.assertEqual(self.source.read_bytes(),before)
        finally:
            child.stdin.close()
            child.wait(timeout=10)
            child.stdout.close()
            child.stderr.close()

    def test_stale_token_existing_backup_and_policy_fail_closed(self):
        before=self.source.read_bytes()
        stale=self.run_cli(*self.options(token='1:'+'f'*64),'--confirm-delete')
        self.assertEqual(stale.returncode,2,stale.stderr)
        self.assertIn('snapshot changed',stale.stderr)
        self.assertFalse(self.archive.exists())
        self.archive.write_bytes(b'keep this unrelated file')
        occupied=self.run_cli(*self.options(),'--confirm-delete')
        self.assertEqual(occupied.returncode,2,occupied.stderr)
        self.assertIn('already exists',occupied.stderr)
        self.assertEqual(self.archive.read_bytes(),b'keep this unrelated file')
        protected=self.run_cli(*self.options(),'--protect','state','--confirm-delete')
        self.assertEqual(protected.returncode,2,protected.stderr)
        self.assertIn('not an eligible',protected.stderr)
        self.assertEqual(self.source.read_bytes(),before)

    def test_corrupt_source_not_touched_and_bad_backup_location_fails(self):
        before=self.source.read_bytes()
        missing=self.run_cli(*self.options(path=self.archive_dir/'nonexistent'/'out.sqlite3'),'--confirm-delete')
        self.assertEqual(missing.returncode,2,missing.stderr)
        self.assertEqual(self.source.read_bytes(),before)
        broken=before[:128]+b'invalid and truncated sqlite contents'
        self.source.write_bytes(broken)
        attempt=self.run_cli(*self.options(),'--confirm-delete')
        self.assertEqual(attempt.returncode,2,attempt.stderr)
        self.assertIn('not an eligible',attempt.stderr)
        self.assertFalse(self.archive.exists())
        self.assertEqual(self.source.read_bytes(),broken)

    def test_real_backup_write_failure_does_not_remove_the_source(self):
        before=self.source.read_bytes()
        args=self.command(*self.options(),'--confirm-delete')
        if os.name=='posix':
            # Set an actual kernel file-size limit in the worker, not a fake
            # SQLite error or fake transfer. It can still read the source.
            harness=('import resource,runpy,signal; '
                     'signal.signal(signal.SIGXFSZ,signal.SIG_IGN); '
                     'resource.setrlimit(resource.RLIMIT_FSIZE,(8192,8192)); '
                     'runpy.run_module("aerospatial_tools.camera_retention",run_name="__main__")')
            refused=subprocess.run([sys.executable,'-c',harness,*args[3:]],
                                   capture_output=True,text=True,timeout=20)
            self.assertEqual(refused.returncode,2,refused.stderr)
            self.assertRegex(refused.stderr,r'initialize|disk|write|I/O')
            self.archive_dir.chmod(0o500)
            try:
                denied=self.run_cli(*self.options(),'--confirm-delete')
                self.assertEqual(denied.returncode,2,denied.stderr)
                self.assertRegex(denied.stderr,r'ermission denied|Access is denied|Operation not permitted')
            finally:
                self.archive_dir.chmod(0o700)
        else:
            # On Windows a regular file cannot serve as a private output directory.
            denied=self.run_cli(*self.options(path=self.keyfile/'archive'),'--confirm-delete')
            self.assertEqual(denied.returncode,2,denied.stderr)
        self.assertEqual(self.source.read_bytes(),before)
        self.assertFalse(self.archive.exists())
        self.assertEqual(set(self.archive_dir.iterdir()),{self.keyfile})

    def test_busy_sqlite_reader_keeps_verified_archive_and_allows_fresh_retry(self):
        import sqlite3
        before=self.source.read_bytes()
        reader=sqlite3.connect(self.source)
        self.addCleanup(reader.close)
        reader.execute('BEGIN')
        reader.execute('SELECT generation FROM camera_state').fetchone()
        denied=self.run_cli(*self.options(),'--confirm-delete')
        self.assertEqual(denied.returncode,2,denied.stderr)
        self.assertIn('busy',denied.stderr)
        self.assertEqual(self.source.read_bytes(),before)
        with CameraCheckpoint(self.archive,read_only=True,encryption_key=self.key) as saved:
            self.assertEqual(saved.load_versioned()[:3],self.record[:3])
        reader.rollback()
        if os.name=='nt':
            # Rolling back removes the SQL transaction, not its Windows file
            # handle. The deny-sharing deletion open must still refuse safely.
            held_backup=self.archive.with_name('still-open.sqlite3')
            held=self.run_cli(*self.options(path=held_backup),'--confirm-delete')
            self.assertEqual(held.returncode,2,held.stderr)
            self.assertIn('busy',held.stderr)
            self.assertEqual(self.source.read_bytes(),before)
            with CameraCheckpoint(held_backup,read_only=True,encryption_key=self.key) as saved:
                self.assertEqual(saved.load_versioned()[:3],self.record[:3])
        reader.close()
        fresh=self.archive.with_name('retry.sqlite3')
        retried=self.run_cli(*self.options(path=fresh),'--confirm-delete')
        self.assertEqual(retried.returncode,0,retried.stderr)
        self.assertFalse(self.source.exists())
        with CameraCheckpoint(fresh,read_only=True,encryption_key=self.key) as saved:
            self.assertEqual(saved.load_versioned()[:3],self.record[:3])
