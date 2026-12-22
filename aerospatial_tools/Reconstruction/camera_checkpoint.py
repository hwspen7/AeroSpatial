"""Opt-in durable state for a local camera worker, never a motion command."""
from contextlib import contextmanager
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
from time import perf_counter_ns

from aerospatial_tools.checkpoint_crypto import CheckpointLocked, Cipher, cipher_types


_MAX_STATE = 96 * 1024**2   # One maximal float64 depth frame and 8-bit luma.
_MAX_ACK = 32768
_FORMAT = 1
_APPLICATION_ID = 0x41535643  # ASVC
_ENCRYPTED_ID = 0x41535645    # ASVE
_ENCRYPTED_FORMAT = 2
_SEALED_ACK = "sealed"



@contextmanager
def checkpoint_directory_lease(directory, *, retirement=False):
    """Writers share a persistent directory lease; retirement takes it exclusively."""
    path=Path(directory)/'.camera-writer-lease'
    flags=os.O_CREAT|os.O_RDWR|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0)
    if path.is_symlink():
        raise ValueError('checkpoint lease must not be a symlink')
    fd=os.open(path,flags,0o600)
    try:
        info=os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or (os.name=='posix' and info.st_mode&0o077):
            raise ValueError('checkpoint lease must be a private regular file')
        try:
            if os.name=='posix':
                import fcntl
                fcntl.flock(fd,(fcntl.LOCK_EX if retirement else fcntl.LOCK_SH)|fcntl.LOCK_NB)
            elif os.name=='nt':
                _lock_checkpoint_windows(fd,retirement)
            else:
                raise OSError('checkpoint directory locking is unavailable')
        except BlockingIOError as exc:
            raise OSError('checkpoint directory is busy with a writer or retirement') from exc
        named=path.lstat()
        if (named.st_dev,named.st_ino)!=(info.st_dev,info.st_ino) or named.st_nlink!=1:
            raise ValueError('checkpoint lease changed while opening')
        yield
    finally:
        os.close(fd)


def _lock_checkpoint_windows(fd, retirement):
    import ctypes
    import msvcrt
    from ctypes import wintypes
    class Overlapped(ctypes.Structure):
        _fields_=[('internal',ctypes.c_size_t),('internal_high',ctypes.c_size_t),
                  ('offset',wintypes.DWORD),('offset_high',wintypes.DWORD),('event',wintypes.HANDLE)]
    lock=ctypes.WinDLL('kernel32',use_last_error=True).LockFileEx
    lock.argtypes=(wintypes.HANDLE,wintypes.DWORD,wintypes.DWORD,wintypes.DWORD,wintypes.DWORD,
                   ctypes.POINTER(Overlapped))
    lock.restype=wintypes.BOOL
    if not lock(msvcrt.get_osfhandle(fd),3 if retirement else 1,0,1,0,ctypes.byref(Overlapped())):
        error=ctypes.get_last_error()
        if error in (33,997):
            raise BlockingIOError('Windows checkpoint lease is held')
        raise ctypes.WinError(error)


class CameraCheckpoint:
    """One atomic SQLite row; a stale owner cannot replace a newer commit."""

    def __init__(self, path, *, read_only=False, require_existing=False, encryption_key=None):
        if encryption_key is not None and (type(encryption_key) is not bytes or len(encryption_key)!=32):
            raise ValueError('checkpoint encryption requires a 32-byte key')
        types = cipher_types() if encryption_key is not None else None
        self._lease=None
        path=Path(path)
        if not read_only:
            lease=checkpoint_directory_lease(path.parent)
            lease.__enter__()
            self._lease=lease
        try:
            self._open(path,read_only,require_existing,encryption_key,types)
        except BaseException:
            if self._lease is not None:
                self._lease.__exit__(None,None,None)
            raise

    def _open(self,path,read_only,require_existing,encryption_key,types):
        self.read_only = read_only
        self._cipher = None
        self._application_id = _APPLICATION_ID if types is None else _ENCRYPTED_ID
        self._format = _FORMAT if types is None else _ENCRYPTED_FORMAT
        fresh = False
        path = Path(path)
        if path.is_symlink() or path.exists() and not path.is_file():
            raise ValueError('checkpoint must be a regular local file')
        if not path.exists():
            if read_only or require_existing:
                raise ValueError('an existing checkpoint is required')
            try:
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:
                pass
            else:
                os.close(fd)
                fresh = True
        if path.is_symlink() or not path.is_file() or (os.name=='posix' and path.stat().st_mode & 0o077):
            raise ValueError('checkpoint must be private (mode 0600 on POSIX)')
        try:
            uri = path.absolute().as_uri() + ('?mode=ro' if read_only else '?mode=rw')
            self._db = sqlite3.connect(uri, uri=True, timeout=.25)
        except sqlite3.Error as exc:
            raise OSError('cannot open camera checkpoint') from exc
        try:
            self._db.execute('PRAGMA trusted_schema=OFF')
            marker = self._check_container(allow_unmarked=not read_only and (types is None or fresh))
            if marker == _ENCRYPTED_ID:
                row = self._db.execute('SELECT salt,verifier FROM camera_seal WHERE id=1').fetchone()
                if row is None or type(row[1]) is not bytes or len(row[1])!=32:
                    raise ValueError('invalid encrypted checkpoint metadata')
                self._cipher = Cipher(encryption_key,row[0],types,verifier=row[1])
            if read_only:
                return
            # Single SQLite rollback journal. A transaction must reach durable
            # commit before the worker publishes a corresponding acknowledgement.
            mode = self._db.execute('PRAGMA journal_mode=DELETE').fetchone()[0]
            if mode != 'delete':
                raise ValueError('rollback journal unavailable')
            self._db.execute('PRAGMA synchronous=EXTRA')
            self._db.execute('PRAGMA secure_delete=ON')
            with self._db:
                self._db.execute('BEGIN IMMEDIATE')
                marker = self._check_container(allow_unmarked=types is None or fresh)
                if marker and types is not None and self._cipher is None:
                    raise ValueError('checkpoint was initialized by another writer; reopen it')
                self._db.execute('''CREATE TABLE IF NOT EXISTS camera_state (
                    id INTEGER PRIMARY KEY CHECK (id=1), version INTEGER NOT NULL,
                    generation INTEGER NOT NULL CHECK (generation>0),
                    payload BLOB NOT NULL, acknowledgement TEXT NOT NULL, digest BLOB NOT NULL)''')
                if not marker:
                    if types is not None:
                        salt=os.urandom(32)
                        self._cipher=Cipher(encryption_key,salt,types)
                        self._db.execute('CREATE TABLE camera_seal (id INTEGER PRIMARY KEY CHECK (id=1), '
                                         'salt BLOB NOT NULL, verifier BLOB NOT NULL)')
                        self._db.execute('INSERT INTO camera_seal VALUES (1,?,?)',(salt,self._cipher.verifier))
                    self._db.execute(f'PRAGMA application_id={self._application_id}')
        except CheckpointLocked:
            self._db.close()
            raise
        except (sqlite3.Error, ValueError) as exc:
            self._db.close()
            raise OSError(f'cannot initialize camera checkpoint: {exc}') from exc

    def _check_container(self, *, allow_unmarked=False):
        marker = self._db.execute('PRAGMA application_id').fetchone()[0]
        if marker == self._application_id:
            return marker
        if marker == _ENCRYPTED_ID:
            raise CheckpointLocked('encrypted checkpoint requires its original key')
        if self._application_id == _ENCRYPTED_ID:
            if marker or not allow_unmarked:
                raise ValueError('encryption requires a new path; existing plaintext checkpoints are not converted')
        if marker or not allow_unmarked or self._db.execute('SELECT 1 FROM sqlite_master LIMIT 1').fetchone():
            raise ValueError('not an AeroSpatial camera checkpoint')
        return marker

    def __enter__(self):
        return self

    def __exit__(self, *_):
        try:
            self._db.close()
        finally:
            if self._lease is not None:
                self._lease.__exit__(None,None,None)
                self._lease=None

    @staticmethod
    def _digest(generation, payload, ack, version=_FORMAT):
        h = hashlib.sha256(f'{version}:{generation}:'.encode('ascii'))
        h.update(payload)
        h.update(ack.encode('utf-8'))
        return h.digest()

    def load(self):
        record = self.load_versioned()
        return None if record is None else record[:3]

    def load_versioned(self, *, maximum_payload_bytes=_MAX_STATE+_MAX_ACK+Cipher.OVERHEAD):
        if type(maximum_payload_bytes) is not int or maximum_payload_bytes < 0:
            raise ValueError('invalid checkpoint read budget')
        try:
            with self._db:
                self._db.execute('BEGIN')
                row = self._db.execute('''SELECT version,generation,length(payload),
                                       length(CAST(acknowledgement AS BLOB)),length(digest)
                                       FROM camera_state WHERE id=1''').fetchone()
                if row is None:
                    return None
                version, gen, size, count, check = row
                overhead = _MAX_ACK+Cipher.OVERHEAD if self._cipher is not None else 0
                if (version != self._format or type(gen) is not int or not 0 < gen < 2**63
                        or type(size) is not int or not 0 < size <= min(_MAX_STATE+overhead, maximum_payload_bytes)
                        or type(count) is not int or not 0 < count <= _MAX_ACK or check != 32):
                    raise ValueError('unsupported or oversized camera checkpoint')
                payload, ack, digest = self._db.execute('''SELECT payload,acknowledgement,digest
                                                          FROM camera_state WHERE id=1''').fetchone()
                if (not isinstance(payload, bytes) or not isinstance(ack, str) or not isinstance(digest, bytes)
                        or not hmac.compare_digest(self._digest(gen,payload,ack,version), digest)):
                    raise ValueError('camera checkpoint checksum mismatch')
                if self._cipher is not None:
                    if ack!=_SEALED_ACK or len(payload)<=Cipher.OVERHEAD:
                        raise ValueError('invalid encrypted checkpoint envelope')
                    payload,ack=self._cipher.unseal(gen,payload,_MAX_ACK,_MAX_STATE)
                try:
                    response = json.loads(ack, parse_constant=_reject_json_constant)
                except (ValueError, RecursionError) as exc:
                    raise ValueError('invalid camera checkpoint acknowledgement JSON') from exc
                if (not isinstance(response,dict) or response.get('status') not in ('accepted','reset','tracking-lost')
                        or type(response.get('segment')) is not int or not 0 < response['segment'] <= gen+1):
                    raise ValueError('invalid camera checkpoint acknowledgement')
                return gen, payload, response, f'{gen}:{digest.hex()}'
        except sqlite3.Error as exc:
            raise OSError('camera checkpoint read failed') from exc

    def commit(self, expected, payload, response, *, deadline_ns=None, precommit_check=None):
        return self._write(expected, expected+1, payload, response, deadline_ns=deadline_ns,
                           precommit_check=precommit_check)

    def seed_encrypted(self, generation, payload, response):
        """Import a verified snapshot only into an empty encrypted checkpoint."""
        if self._cipher is None:
            raise ValueError('import requires an encrypted destination')
        return self._write(0,generation,payload,response)

    def _write(self, expected, generation, payload, response, *, deadline_ns=None, precommit_check=None):
        if self.read_only:
            raise ValueError('cannot commit to a read-only checkpoint')

        def set_busy_timeout():
            # SQLite's busy timer is millisecond-based and cooperative. This
            # avoids the default 250 ms lock wait on a short admission budget.
            remaining = 250 if deadline_ns is None else (deadline_ns-perf_counter_ns())//1_000_000
            if remaining < 0:
                raise ValueError('camera checkpoint exceeded precommit budget')
            self._db.execute(f'PRAGMA busy_timeout={min(250, remaining)}')

        if deadline_ns is not None and (type(deadline_ns) is not int or deadline_ns < 0):
            raise ValueError('invalid checkpoint deadline')

        ack = json.dumps(response, allow_nan=False, separators=(',',':'))
        if not 0 < len(payload) <= _MAX_STATE or len(ack.encode('utf-8')) > _MAX_ACK:
            raise ValueError('camera checkpoint exceeds capacity')
        if type(generation) is not int or not 0 < generation < 2**63:
            raise ValueError('camera checkpoint generation overflow')
        if self._cipher is not None:
            payload,ack=self._cipher.seal(generation,payload,ack),_SEALED_ACK
        digest = self._digest(generation,payload,ack,self._format)
        if precommit_check is not None:
            precommit_check()
        try:
            set_busy_timeout()
            with self._db:
                self._db.execute('BEGIN IMMEDIATE')
                old = self._db.execute('SELECT generation FROM camera_state WHERE id=1').fetchone()
                if (old[0] if old is not None else 0) != expected:
                    raise ValueError('stale camera checkpoint writer; restart to recover')
                self._db.execute('INSERT OR REPLACE INTO camera_state VALUES (1,?,?,?,?,?)',
                                 (self._format,generation,payload,ack,digest))
                # Still reversible here. Once SQLite starts the final commit,
                # do not reinterpret a durable success as a rejected request.
                if precommit_check is not None:
                    precommit_check()
                if deadline_ns is not None:
                    set_busy_timeout()
                    if perf_counter_ns() > deadline_ns:
                        raise ValueError('camera checkpoint exceeded precommit budget')
        except sqlite3.Error as exc:
            raise OSError('camera checkpoint commit failed') from exc
        return generation


def _reject_json_constant(_):
    raise ValueError('non-finite checkpoint number')


def validated_snapshot_token(value):
    if type(value) is not str or re.fullmatch(r'[1-9][0-9]{0,18}:[0-9a-f]{64}', value) is None:
        raise ValueError('invalid checkpoint snapshot token')
    if int(value.split(':', 1)[0]) >= 2**63:
        raise ValueError('invalid checkpoint snapshot generation')
    return value
