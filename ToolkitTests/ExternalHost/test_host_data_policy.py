import tempfile
import unittest
from pathlib import Path

from aerospatial_tools.Privacy.host_data_policy import HostDataStore


class HostDataPolicyTests(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root=Path(directory.name)
        self.grants=set()
        self.audit=[]
        self.active='old'
        self.keys={'old':b'a'*32,'next':b'b'*32}
        self.store=self.open()

    def open(self):
        return HostDataStore(self.root,lambda action,subject: action in self.grants,
                             lambda: (self.active,self.keys[self.active]),self.keys.__getitem__,self.audit.append)

    def test_each_denial_precedes_use_of_files_or_keys(self):
        self.keys.clear()
        for name,invoke in (
            ('write',lambda:self.store.write('scene',b'input')),
            ('read',lambda:self.store.read('scene')),
            ('share',lambda:self.store.export('scene',self.root/'out',action='share')),
            ('backup',lambda:self.store.export('scene',self.root/'out',action='backup')),
        ):
            with self.assertRaises(PermissionError):
                invoke()
            self.assertEqual(self.audit[-1]['action'],name)
            self.assertEqual(self.audit[-1]['outcome'],'denied')
        self.assertEqual(list(self.root.iterdir()),[])

    def test_rotation_restart_export_and_recovery(self):
        self.grants.update(('write','read','share','backup'))
        self.store.write('scene',b'private payload')
        self.active='next'
        self.store.rotate('scene')
        self.keys.pop('old')
        other=self.open()
        self.assertEqual(other.read('scene'),b'private payload')
        for action in ('share','backup'):
            destination=self.root/action
            other.export('scene',destination,action=action)
            self.assertNotIn(b'private payload',destination.read_bytes())
        with tempfile.TemporaryDirectory() as restored:
            recovery=HostDataStore(restored,lambda action,subject: action in self.grants,
                                   lambda: (self.active,self.keys[self.active]),
                                   self.keys.__getitem__,self.audit.append)
            with self.assertRaises(ValueError):
                recovery.restore('other',(self.root/'backup').read_bytes())
            recovery.restore('scene',(self.root/'backup').read_bytes())
            self.assertEqual(recovery.read('scene'),b'private payload')
        self.assertIn('rotated',[entry['outcome'] for entry in self.audit])

    def test_tampering_key_loss_audit_outage_and_no_clobber(self):
        self.grants.update(('write','read','share'))
        self.store.write('scene',b'private payload')
        original=(self.root/'scene.vault').read_bytes()
        path=self.root/'existing'
        path.write_bytes(b'untouched')
        with self.assertRaises(FileExistsError):
            self.store.export('scene',path,action='share')
        self.assertEqual(path.read_bytes(),b'untouched')
        self.keys.clear()
        with self.assertRaises(OSError):
            self.store.read('scene')
        self.keys['old']=b'a'*32
        (self.root/'scene.vault').write_bytes(original[:-1]+bytes([original[-1]^1]))
        with self.assertRaises(ValueError):
            self.store.read('scene')
        def outage(_):
            raise TimeoutError('audit offline')
        unavailable=HostDataStore(self.root,lambda *_: True,lambda: ('old',b'a'*32),self.keys.__getitem__,outage)
        with self.assertRaises(TimeoutError):
            unavailable.write('unstored',b'private payload')
        self.assertFalse((self.root/'unstored.vault').exists())

    def test_approved_rotation_recovers_exact_receipt_when_terminal_audit_unavailable(self):
        self.grants.update(('write','read'))
        self.store.write('scene',b'private payload')
        self.active='next'
        def reject_terminal(event):
            if event['outcome']=='rotated':
                raise TimeoutError('host receipt sink down')
            self.audit.append(event)
        failing=HostDataStore(self.root,lambda *_: True,lambda: (self.active,self.keys[self.active]),
                              self.keys.__getitem__,reject_terminal)
        with self.assertRaises(OSError) as problem:
            failing.rotate('scene')
        self.assertTrue(problem.exception.committed)
        self.assertFalse(problem.exception.receipt_confirmed)
        approval=self.audit[-1]
        self.assertEqual(approval['outcome'],'rotation-approved')
        self.assertEqual(problem.exception.receipt['publication_id'],approval['publication_id'])
        self.keys.pop('old')
        other=self.open()
        self.assertEqual(other.read('scene'),b'private payload')
        recovered=other.recover_publication('scene')
        self.assertEqual(recovered,approval['publication_id'])
        self.assertEqual(self.audit[-1]['publication_id'],recovered)
        self.assertNotIn('failed',[event['outcome'] for event in self.audit])

    def test_directory_permission_error_does_not_publish_before_rename(self):
        import os
        from unittest.mock import patch
        if os.name != 'posix':
            return  # Windows uses write-through rename; POSIX has a directory preflight.
        self.grants.update(('write','read'))
        real_fsync=os.fsync
        def reject_directory(fd):
            import stat
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                raise PermissionError('directory durability unavailable')
            return real_fsync(fd)
        with patch('os.fsync',side_effect=reject_directory):
            with self.assertRaises(PermissionError):
                self.store.write('scene',b'private payload')
        self.assertEqual(list(self.root.iterdir()),[])

    def test_post_rename_sync_failure_reports_visible_but_uncertain_commit(self):
        import os
        from unittest.mock import patch
        if os.name != 'posix':
            return
        self.grants.update(('write','read'))
        target=self.root/'scene.vault'
        real_fsync=os.fsync
        def reject_after_rename(fd):
            import stat
            if stat.S_ISDIR(os.fstat(fd).st_mode) and target.exists():
                raise OSError('interrupted directory sync')
            return real_fsync(fd)
        with patch('os.fsync',side_effect=reject_after_rename):
            with self.assertRaises(OSError) as problem:
                self.store.write('scene',b'private payload')
        self.assertTrue(problem.exception.published)
        self.assertIsNone(problem.exception.durable)
        self.assertNotIn('failed',[event['outcome'] for event in self.audit])
        self.assertEqual(self.open().read('scene'),b'private payload')

    def test_abrupt_process_exit_after_rename_reopens_authenticated_generation(self):
        import os
        import subprocess
        import sys
        if os.name != 'posix':
            return  # This injection intercepts the POSIX directory barrier.
        self.grants.update(('write','read'))
        self.store.write('scene',b'private payload')
        target=self.root/'scene.vault'
        previous=target.read_bytes()
        code="""
import os,stat,sys
from pathlib import Path
from aerospatial_tools.Privacy.host_data_policy import HostDataStore
root=Path(sys.argv[1])
original=(root/'scene.vault').read_bytes()
actual=os.fsync
def interrupt_after_replace(fd):
    if stat.S_ISDIR(os.fstat(fd).st_mode) and (root/'scene.vault').read_bytes()!=original:
        os._exit(97)
    return actual(fd)
os.fsync=interrupt_after_replace
keys={'old':b'a'*32,'next':b'b'*32}
HostDataStore(root,lambda *_: True,lambda: ('next',keys['next']),keys.__getitem__,lambda _: None).rotate('scene')
"""
        result=subprocess.run((sys.executable,'-c',code,str(self.root)),capture_output=True,
                              text=True,timeout=15)
        self.assertEqual(result.returncode,97,result.stderr)
        self.assertNotEqual(target.read_bytes(),previous)
        self.keys.pop('old')
        reopened=self.open()
        self.assertEqual(reopened.read('scene'),b'private payload')
        self.assertEqual(len(reopened.recover_publication('scene')),64)
        self.grants.remove('read')
        with self.assertRaises(PermissionError):
            reopened.recover_publication('scene')
