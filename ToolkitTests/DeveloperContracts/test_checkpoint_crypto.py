"""Storage and process-boundary acceptance for opt-in encrypted checkpoints."""
import contextlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from ToolkitTests.Spatial import test_camera_checkpoint as camera_tests
except ImportError as exc:
    raise unittest.SkipTest('requires mapping and privacy extras') from exc

from aerospatial_tools.camera_checkpoint import CameraCheckpoint
from aerospatial_tools.camera_sessions import discover
from aerospatial_tools.checkpoint_crypto import CheckpointLocked, read_key_file


class EncryptedCheckpointTests(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root=Path(root.name)
        self.key=bytes(range(32))
        self.wrong=b'Z'*32
        self.path=self.root/'protected.sqlite3'
        self.payload=(b'PRIVATE_RAW_KEYFRAME' + bytes(range(256)))*10
        self.ack=dict(status='accepted',segment=1,batch='PRIVATE_CAPTURE.npz',calibration='PRIVATE_CALIBRATION')

    def envelope(self,path=None):
        with contextlib.closing(sqlite3.connect(path or self.path)) as db, db:
            return db.execute('SELECT version,generation,payload,acknowledgement,digest FROM camera_state').fetchone()

    def test_ciphertext_only_in_database_and_rollback_journal(self):
        with CameraCheckpoint(self.path,encryption_key=self.key) as db:
            db.commit(0,self.payload,self.ack)
            first=self.envelope()
            db.commit(1,self.payload,self.ack)
            second=self.envelope()
            self.assertEqual((second[0],second[1],second[3]),(2,2,'sealed'))
            self.assertNotEqual(first[2][:12],second[2][:12])
            self.assertNotEqual(first[2],second[2])
            db._db.execute('BEGIN IMMEDIATE')
            db._db.execute('UPDATE camera_state SET payload=?',(first[2],))
            journal=self.path.with_name(self.path.name+'-journal')
            self.assertTrue(journal.is_file())
            for contents in (self.path.read_bytes(),journal.read_bytes()):
                for needle in (b'PRIVATE_RAW_KEYFRAME',b'PRIVATE_CAPTURE.npz',b'PRIVATE_CALIBRATION',self.key):
                    self.assertNotIn(needle,contents)
            db._db.rollback()
        with CameraCheckpoint(self.path,read_only=True,encryption_key=self.key) as db:
            self.assertEqual(db.load(),(2,self.payload,self.ack))

    def test_wrong_missing_or_legacy_key_modes_do_not_write_or_create(self):
        with CameraCheckpoint(self.path,encryption_key=self.key) as db:
            db.commit(0,self.payload,self.ack)
        raw=self.path.read_bytes()
        for read_only in (False,True):
            for key in (None,self.wrong):
                with self.assertRaises(CheckpointLocked):
                    CameraCheckpoint(self.path,read_only=read_only,encryption_key=key)
        self.assertEqual(self.path.read_bytes(),raw)
        plain=self.root/'plain.sqlite3'
        with CameraCheckpoint(plain) as db:
            db.commit(0,self.payload,self.ack)
        raw=plain.read_bytes()
        with self.assertRaisesRegex(OSError,'not converted'):
            CameraCheckpoint(plain,encryption_key=self.key)
        self.assertEqual(plain.read_bytes(),raw)
        empty=self.root/'existing-empty.sqlite3'
        empty.touch(mode=0o600)
        with self.assertRaisesRegex(OSError,'new path'):
            CameraCheckpoint(empty,encryption_key=self.key)
        self.assertEqual(empty.read_bytes(),b'')
        bad=self.root/'never-created.sqlite3'
        with self.assertRaises(ValueError):
            CameraCheckpoint(bad,encryption_key=b'x')
        self.assertFalse(bad.exists())

    def test_rejects_tampering_generation_change_and_cross_database_row_substitution(self):
        with CameraCheckpoint(self.path,encryption_key=self.key) as db:
            db.commit(0,self.payload,self.ack)
        version,generation,payload,ack,_=self.envelope()
        changed=payload[:-1]+bytes([payload[-1]^1])
        for new_gen,new_data in ((generation,changed),(generation+1,payload)):
            digest=CameraCheckpoint._digest(new_gen,new_data,ack,version)
            with contextlib.closing(sqlite3.connect(self.path)) as db, db:
                db.execute('UPDATE camera_state SET generation=?,payload=?,digest=?',(new_gen,new_data,digest))
            with CameraCheckpoint(self.path,read_only=True,encryption_key=self.key) as db:
                with self.assertRaisesRegex(ValueError,'authentication failed'):
                    db.load()
        target=self.root/'other.sqlite3'
        with CameraCheckpoint(target,encryption_key=self.key) as db:
            db.commit(0,self.payload,self.ack)
        digest=CameraCheckpoint._digest(generation,payload,ack,version)
        with contextlib.closing(sqlite3.connect(target)) as db, db:
            db.execute('UPDATE camera_state SET payload=?,digest=?',(payload,digest))
        with CameraCheckpoint(target,read_only=True,encryption_key=self.key) as db:
            with self.assertRaisesRegex(ValueError,'authentication failed'):
                db.load()

    def test_private_key_file_validation(self):
        path=self.root/'key.bin'
        path.write_bytes(self.key)
        path.chmod(0o600)
        self.assertEqual(read_key_file(path),self.key)
        path.write_bytes(self.key+b'!')
        with self.assertRaisesRegex(ValueError,'exactly'):
            read_key_file(path)
        if os.name=='posix':
            path.write_bytes(self.key)
            path.chmod(0o644)
            with self.assertRaisesRegex(ValueError,'private'):
                read_key_file(path)
            alias=self.root/'key-link'
            alias.symlink_to(path)
            with self.assertRaisesRegex(ValueError,'private regular file'):
                read_key_file(alias)

    def test_process_loss_pinned_restore_and_mixed_read_only_discovery(self):
        fixture=camera_tests.CameraCheckpointTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        initial,root,state=fixture.initial,fixture.root,fixture.state
        keyfile=root/'key.bin'
        keyfile.write_bytes(self.key)
        keyfile.chmod(0o600)
        baseline=fixture.run_worker('one.npz\ntwo.npz\n',False)
        script = """
import io, os, sys
from pathlib import Path
from aerospatial_tools.camera_stream import serve
from aerospatial_tools.camera_checkpoint import CameraCheckpoint
from aerospatial_tools.checkpoint_crypto import read_key_file
class Interrupted:
    def write(self, message):
        os._exit(101)
with CameraCheckpoint(Path(sys.argv[3]),encryption_key=read_key_file(sys.argv[4])) as db:
    serve(Path(sys.argv[1]),Path(sys.argv[2]),io.StringIO('one.npz\\n'),Interrupted(),checkpoint=db)
"""
        child=subprocess.run([sys.executable,'-c',script,str(initial),str(root),str(state),str(keyfile)],timeout=20)
        self.assertEqual(child.returncode,101)
        with CameraCheckpoint(root/'empty.sqlite3'):
            pass
        raw=state.read_bytes()
        denied=discover(root)
        self.assertEqual([r['status'] for r in denied],['empty','locked'])
        self.assertEqual(discover(root,encryption_key=self.wrong),denied)
        args=[sys.executable,'-m','aerospatial_tools.camera_sessions',str(root),'--key-file',str(keyfile)]
        ready=json.loads(subprocess.check_output(args,timeout=20,text=True))['sessions'][1]
        self.assertEqual((ready['status'],ready['generation']),('resumable',1))
        self.assertEqual(state.read_bytes(),raw)
        initial.unlink()
        result=subprocess.run(fixture.cli('--checkpoint',state,'--checkpoint-key-file',keyfile,
                                          '--expected-checkpoint',ready['snapshot']),
                              input='two.npz\n',capture_output=True,text=True,check=True,timeout=20)
        resumed,final=map(json.loads,result.stdout.splitlines())
        fixture.assert_equal_pose(resumed['last_committed'],baseline[1])
        fixture.assert_equal_pose(final,baseline[2])

    def test_precommit_expiry_rolls_back_encrypted_state_and_exact_retry(self):
        with CameraCheckpoint(self.path,encryption_key=self.key) as db:
            db.commit(0,self.payload,self.ack)
            original=self.path.read_bytes()
            clock=[100_000_000]
            def delay(sql):
                if sql.startswith('INSERT OR REPLACE'):
                    clock[0]+=25_000_000
            db._db.set_trace_callback(delay)
            with patch('aerospatial_tools.camera_checkpoint.perf_counter_ns',side_effect=lambda:clock[0]):
                with self.assertRaisesRegex(ValueError,'precommit budget'):
                    db.commit(1,self.payload+b'x',self.ack,deadline_ns=120_000_000)
            db._db.set_trace_callback(None)
            self.assertEqual(db.load(),(1,self.payload,self.ack))
            self.assertEqual(self.path.read_bytes(),original)
            self.assertEqual(db.commit(1,self.payload+b'x',self.ack),2)
            self.assertEqual(db.load(),(2,self.payload+b'x',self.ack))
