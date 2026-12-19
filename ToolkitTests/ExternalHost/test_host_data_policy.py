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
