"""Host-owned access, audit and key callbacks for encrypted observation storage."""

import json
import os
from pathlib import Path
import re
import stat
from tempfile import mkstemp
from threading import RLock

from aerospatial_tools.vault import _cipher, _MAX_PLAINTEXT

_ID=re.compile(r'[A-Za-z0-9_-]{1,128}\Z')
_ACTIONS=frozenset(('read','write','share','backup'))
_ENVELOPE=b'ASPOLICY\x00'


def _identifier(value):
    if type(value) is not str or _ID.fullmatch(value) is None:
        raise ValueError('invalid opaque data or key identifier')
    return value


class HostDataStore:
    """A dedicated host-owned root; callbacks run synchronously under its lock.

    Access callback must return exactly True. Audit callback must persist
    its event or raise; pending receipts cannot imply a successful commit.
    The host serializes writers from different instances or processes.
    """
    def __init__(self,root,authorize,active_key,resolve_key,audit):
        if not all(callable(f) for f in (authorize,active_key,resolve_key,audit)):
            raise TypeError('all trusted host policy hooks are required')
        self._root=Path(root).resolve(strict=True)
        if not self._root.is_dir():
            raise ValueError('directory required')
        self._authorize,self._active,self._resolve,self._audit=authorize,active_key,resolve_key,audit
        self._lock=RLock()

    def _event(self,action,subject,outcome,**metadata):
        self._audit(dict(action=action,subject=subject,outcome=outcome,**metadata))

    def _permit(self,action,subject):
        _identifier(subject)
        if action not in _ACTIONS:
            raise ValueError('invalid data operation')
        try:
            permitted=self._authorize(action,subject) is True
        except Exception:
            self._event(action,subject,'policy-unavailable')
            raise
        self._event(action,subject,'authorized' if permitted else 'denied')
        if not permitted:
            raise PermissionError('host grant missing')

    def _path(self,subject):
        return self._root/(subject+'.vault')

    def _load(self,subject):
        path=self._path(subject)
        flags=os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0)|getattr(os,'O_BINARY',0)
        if path.is_symlink():
            raise PermissionError('symlinked data record refused')
        with os.fdopen(os.open(path,flags),'rb') as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError('data record is not a regular file')
            blob=stream.read(_MAX_PLAINTEXT+512)
        if len(blob)>=_MAX_PLAINTEXT+512:
            raise ValueError('stored record exceeds envelope limit')
        return blob

    @staticmethod
    def _aad(subject,key_id):
        return _ENVELOPE+json.dumps([subject,key_id],separators=(',',':')).encode('ascii')

    def _encrypt(self,subject,payload):
        if type(payload) is not bytes or not 0<len(payload)<=_MAX_PLAINTEXT:
            raise ValueError('invalid record size')
        key_id,key=self._active()
        identifier=_identifier(key_id).encode('ascii')
        nonce=os.urandom(12)
        return _ENVELOPE+identifier+b'\x00'+nonce+_cipher(key).encrypt(
            nonce,payload,self._aad(subject,key_id)),key_id

    def _decrypt(self,subject,blob):
        if not blob.startswith(_ENVELOPE):
            raise ValueError('invalid record envelope')
        identifier,separator,body=blob[len(_ENVELOPE):].partition(b'\x00')
        if not separator or not 28<len(body)<=_MAX_PLAINTEXT+28:
            raise ValueError('invalid record envelope')
        key_id=_identifier(identifier.decode('ascii'))
        try:
            key=self._resolve(key_id)
        except KeyError as exc:
            raise OSError('host key unavailable') from exc
        from cryptography.exceptions import InvalidTag
        try:
            return _cipher(key).decrypt(body[:12],body[12:],self._aad(subject,key_id)),key_id
        except InvalidTag as exc:
            raise ValueError('record authentication failed') from exc

    @staticmethod
    def _publish(target,blob,*,replace=False):
        target=Path(target)
        fd,temporary=mkstemp(prefix='.host-data-',dir=target.parent)
        artifact=Path(temporary)
        try:
            with os.fdopen(fd,'wb') as output:
                output.write(blob)
                output.flush()
                os.fsync(output.fileno())
            if replace:
                os.replace(artifact,target)
            else:
                os.link(artifact,target)
        finally:
            artifact.unlink(missing_ok=True)

    def write(self,subject,payload):
        with self._lock:
            self._permit('write',subject)
            try:
                blob,key_id=self._encrypt(subject,payload)
                self._event('write',subject,'publication-approved',key_id=key_id)
                self._publish(self._path(subject),blob)
            except Exception:
                self._event('write',subject,'failed')
                raise

    def read(self,subject):
        with self._lock:
            self._permit('read',subject)
            try:
                payload,key_id=self._decrypt(subject,self._load(subject))
                self._event('read',subject,'recovery-approved',key_id=key_id)
                return payload
            except Exception:
                self._event('read',subject,'failed')
                raise

    def export(self,subject,target,*,action):
        if action not in ('share','backup'):
            raise ValueError('select the share or backup policy explicitly')
        with self._lock:
            self._permit(action,subject)
            try:
                blob=self._load(subject)
                _,key_id=self._decrypt(subject,blob)
                self._event(action,subject,'publication-approved',key_id=key_id)
                self._publish(target,blob)
            except Exception:
                self._event(action,subject,'failed')
                raise

    def rotate(self,subject):
        with self._lock:
            self._permit('read',subject)
            self._permit('write',subject)
            try:
                payload,prior=self._decrypt(subject,self._load(subject))
                blob,current=self._encrypt(subject,payload)
                if prior==current:
                    raise ValueError('rotation requires a distinct key identifier')
                self._event('write',subject,'rotation-approved',prior_key_id=prior,key_id=current)
                self._publish(self._path(subject),blob,replace=True)
            except Exception:
                self._event('write',subject,'failed')
                raise
            self._event('write',subject,'rotated',prior_key_id=prior,key_id=current)

    def restore(self,subject,encrypted_backup):
        """Restore an authenticated backup without overwriting any live record."""
        with self._lock:
            self._permit('write',subject)
            try:
                if type(encrypted_backup) is not bytes or len(encrypted_backup)>=_MAX_PLAINTEXT+512:
                    raise ValueError('invalid backup size')
                _,key_id=self._decrypt(subject,encrypted_backup)
                self._event('write',subject,'restore-approved',key_id=key_id)
                self._publish(self._path(subject),encrypted_backup)
            except Exception:
                self._event('write',subject,'failed')
                raise
