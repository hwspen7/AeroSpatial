"""Live CLI acceptance of non-destructive migration and recovery from a verified backup."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

try:
    import cryptography
    from ToolkitTests.Spatial import test_camera_checkpoint as fixtures
except ImportError as exc:
    raise unittest.SkipTest('requires mapping and privacy extras') from exc

from aerospatial_tools.camera_checkpoint import CameraCheckpoint
from aerospatial_tools.camera_transfer import transfer_checkpoint


class CameraTransferTests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixtures.CameraCheckpointTests()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.root=self.fixture.root
        self.source=self.fixture.state
        self.target=self.root/'migrated.sqlite3'
        self.key=b'T'*32
        self.keyfile=self.root/'target-key.bin'
        self.keyfile.write_bytes(self.key)
        self.keyfile.chmod(0o600)
        self.baseline=self.fixture.run_worker('one.npz\ntwo.npz\n',False)
        self.fixture.run_worker('one.npz\n')
        with CameraCheckpoint(self.source,read_only=True) as db:
            self.token=db.load_versioned()[3]

    def move(self,*,publish=False,target=None,token=None):
        return transfer_checkpoint(self.source,target or self.target,expected_token=token or self.token,
                                   target_key=self.key,publish=publish)

    def test_preview_does_not_write_then_encrypted_migration_and_trajectory_parity(self):
        original=self.source.read_bytes()
        before=set(self.root.iterdir())
        self.assertEqual(self.move()['status'],'preview')
        self.assertEqual(before,set(self.root.iterdir()))
        outcome=self.move(publish=True)
        self.assertEqual(outcome['status'],'published')
        self.assertEqual(self.source.read_bytes(),original)
        self.assertNotIn(b'one.npz',self.target.read_bytes())
        self.fixture.initial.unlink()
        run=subprocess.run(self.fixture.cli('--checkpoint',self.target,'--checkpoint-key-file',
                            self.keyfile,'--expected-checkpoint',outcome['target_snapshot']),
                           input='two.npz\n',capture_output=True,text=True,check=True,timeout=20)
        ready,pose=map(json.loads,run.stdout.splitlines())
        self.assertEqual((ready['checkpoint_generation'],ready['segment']),(1,1))
        self.fixture.assert_equal_pose(pose,self.baseline[2])
        self.assertEqual(self.source.read_bytes(),original)

    def test_preview_and_publish_reject_stale_token_existing_destination_and_bad_key(self):
        original=self.source.read_bytes()
        for publish in (False,True):
            with self.assertRaisesRegex(ValueError,'snapshot changed'):
                self.move(publish=publish,token='1:'+'a'*64)
            self.assertFalse(self.target.exists())
        self.target.write_bytes(b'unrelated')
        with self.assertRaisesRegex((ValueError,FileExistsError),'already exists'):
            self.move(publish=True)
        self.assertEqual(self.target.read_bytes(),b'unrelated')
        self.assertEqual(self.source.read_bytes(),original)
        with self.assertRaises(ValueError):
            transfer_checkpoint(self.source,self.root/'bad-key.sqlite3',expected_token=self.token,
                                target_key=b'x',publish=True)
        self.assertFalse((self.root/'bad-key.sqlite3').exists())

    def test_independent_encrypted_backup_recovers_after_primary_damage_and_rejects_wrong_key(self):
        backup=self.root/'backup.sqlite3'
        moved=self.move(publish=True,target=backup)
        original_backup=backup.read_bytes()
        self.source.write_bytes(b'unrecoverable damaged primary')
        damaged_bytes=self.source.read_bytes()
        with self.assertRaises(ValueError):
            transfer_checkpoint(backup,self.target,expected_token=moved['target_snapshot'],
                                source_key=b'Z'*32,target_key=self.key,publish=True)
        self.assertFalse(self.target.exists())
        restored=transfer_checkpoint(backup,self.target,expected_token=moved['target_snapshot'],
                                     source_key=self.key,target_key=b'R'*32,publish=True)
        with CameraCheckpoint(self.target,read_only=True,encryption_key=b'R'*32) as db:
            generation,payload,reply,*_=db.load_versioned()
            self.assertEqual((generation,reply['batch']),(1,'one.npz'))
            self.assertTrue(payload.startswith(b'PK'))
        self.assertEqual(restored['status'],'published')
        self.assertEqual(backup.read_bytes(),original_backup)
        self.assertEqual(self.source.read_bytes(),damaged_bytes)

    def test_corrupt_source_lacks_publish_and_partial_failed_transfer_leaves_no_staging(self):
        with CameraCheckpoint(self.source) as db, db._db:
            db._db.execute('UPDATE camera_state SET digest=zeroblob(32)')
        original=self.source.read_bytes()
        before=set(self.root.iterdir())
        with self.assertRaisesRegex(ValueError,'checksum'):
            self.move(publish=True)
        self.assertEqual(self.source.read_bytes(),original)
        self.assertEqual(set(self.root.iterdir()),before)

    def test_cli_preview_is_default_and_publish_uses_exact_token(self):
        args=[sys.executable,'-m','aerospatial_tools.camera_transfer',str(self.source),str(self.target),
              '--expected-checkpoint',self.token,'--target-key-file',str(self.keyfile)]
        raw=subprocess.check_output(args,text=True,timeout=20)
        self.assertEqual(json.loads(raw)['status'],'preview')
        self.assertFalse(self.target.exists())
        raw=subprocess.check_output(args+['--publish'],text=True,timeout=20)
        self.assertEqual(json.loads(raw)['status'],'published')
        self.assertTrue(self.target.is_file())

    def test_os_publish_failure_preserves_source_and_cleans_private_stage(self):
        import os
        if os.name == 'nt':
            import ctypes
            from ctypes import wintypes
            limit_value = wintypes.DWORD()
            query = ctypes.WinDLL('kernel32', use_last_error=True).GetVolumeInformationW
            query.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD, wintypes.LPDWORD,
                              wintypes.LPDWORD, wintypes.LPDWORD, wintypes.LPWSTR, wintypes.DWORD]
            query.restype = wintypes.BOOL
            if not query(self.root.anchor, None, 0, None, ctypes.byref(limit_value), None, None, 0):
                raise ctypes.WinError(ctypes.get_last_error())
            limit = limit_value.value
        else:
            limit = os.pathconf(self.root, 'PC_NAME_MAX')
        before=set(self.root.iterdir())
        data=self.source.read_bytes()
        with self.assertRaises(OSError):
            self.move(publish=True,target=self.root/('x'*(limit+1)))
        self.assertEqual(set(self.root.iterdir()),before)
        self.assertEqual(self.source.read_bytes(),data)
