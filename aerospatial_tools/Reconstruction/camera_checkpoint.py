"""Opt-in durable state for a local camera worker, never a motion command."""
import hashlib
import hmac
import json
import os
from pathlib import Path
import sqlite3
from time import perf_counter_ns


_MAX_STATE = 96 * 1024**2   # One maximal float64 depth frame and 8-bit luma.
_MAX_ACK = 32768
_FORMAT = 1
_APPLICATION_ID = 0x41535643  # ASVC


class CameraCheckpoint:
    """One atomic SQLite row; a stale owner cannot replace a newer commit."""

    def __init__(self, path):
        path = Path(path)
        if path.is_symlink() or path.exists() and not path.is_file():
            raise ValueError('checkpoint must be a regular local file')
        if not path.exists():
            try:
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:
                pass
            else:
                os.close(fd)
        if path.is_symlink() or not path.is_file() or (os.name=='posix' and path.stat().st_mode & 0o077):
            raise ValueError('checkpoint must be private (mode 0600 on POSIX)')
        try:
            self._db = sqlite3.connect(path, timeout=.25)
        except sqlite3.Error as exc:
            raise OSError('cannot open camera checkpoint') from exc
        try:
            # Single SQLite rollback journal. A transaction must reach durable
            # commit before the worker publishes a corresponding acknowledgement.
            self._check_container()
            mode = self._db.execute('PRAGMA journal_mode=DELETE').fetchone()[0]
            if mode != 'delete':
                raise ValueError('rollback journal unavailable')
            self._db.execute('PRAGMA synchronous=EXTRA')
            self._db.execute('PRAGMA secure_delete=ON')
            with self._db:
                self._db.execute('BEGIN IMMEDIATE')
                self._check_container()
                self._db.execute('''CREATE TABLE IF NOT EXISTS camera_state (
                    id INTEGER PRIMARY KEY CHECK (id=1), version INTEGER NOT NULL,
                    generation INTEGER NOT NULL CHECK (generation>0),
                    payload BLOB NOT NULL, acknowledgement TEXT NOT NULL, digest BLOB NOT NULL)''')
                self._db.execute(f'PRAGMA application_id={_APPLICATION_ID}')
        except (sqlite3.Error, ValueError) as exc:
            self._db.close()
            raise OSError(f'cannot initialize camera checkpoint: {exc}') from exc

    def _check_container(self):
        marker = self._db.execute('PRAGMA application_id').fetchone()[0]
        if marker == _APPLICATION_ID:
            return
        if marker or self._db.execute('SELECT 1 FROM sqlite_master LIMIT 1').fetchone():
            raise ValueError('not an AeroSpatial camera checkpoint')

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self._db.close()

    @staticmethod
    def _digest(generation, payload, ack):
        h = hashlib.sha256(f'{_FORMAT}:{generation}:'.encode('ascii'))
        h.update(payload)
        h.update(ack.encode('utf-8'))
        return h.digest()

    def load(self):
        try:
            with self._db:
                self._db.execute('BEGIN')
                row = self._db.execute('''SELECT version,generation,length(payload),
                                       length(CAST(acknowledgement AS BLOB)),length(digest)
                                       FROM camera_state WHERE id=1''').fetchone()
                if row is None:
                    return None
                version, gen, size, count, check = row
                if (version != _FORMAT or type(gen) is not int or not 0 < gen < 2**63
                        or type(size) is not int or not 0 < size <= _MAX_STATE
                        or type(count) is not int or not 0 < count <= _MAX_ACK or check != 32):
                    raise ValueError('unsupported or oversized camera checkpoint')
                payload, ack, digest = self._db.execute('''SELECT payload,acknowledgement,digest
                                                          FROM camera_state WHERE id=1''').fetchone()
                if (not isinstance(payload, bytes) or not isinstance(ack, str) or not isinstance(digest, bytes)
                        or not hmac.compare_digest(self._digest(gen,payload,ack), digest)):
                    raise ValueError('camera checkpoint checksum mismatch')
                response = json.loads(ack)
                if (not isinstance(response,dict) or response.get('status') not in ('accepted','reset')
                        or type(response.get('segment')) is not int or not 0 < response['segment'] <= gen+1):
                    raise ValueError('invalid camera checkpoint acknowledgement')
                return gen, payload, response
        except sqlite3.Error as exc:
            raise OSError('camera checkpoint read failed') from exc

    def commit(self, expected, payload, response, *, deadline_ns=None):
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
        generation = expected+1
        if not 0 < generation < 2**63:
            raise ValueError('camera checkpoint generation overflow')
        digest = self._digest(generation,payload,ack)
        try:
            set_busy_timeout()
            with self._db:
                self._db.execute('BEGIN IMMEDIATE')
                old = self._db.execute('SELECT generation FROM camera_state WHERE id=1').fetchone()
                if (old[0] if old is not None else 0) != expected:
                    raise ValueError('stale camera checkpoint writer; restart to recover')
                self._db.execute('INSERT OR REPLACE INTO camera_state VALUES (1,?,?,?,?,?)',
                                 (_FORMAT,generation,payload,ack,digest))
                # Still reversible here. Once SQLite starts the final commit,
                # do not reinterpret a durable success as a rejected request.
                if deadline_ns is not None:
                    set_busy_timeout()
                    if perf_counter_ns() > deadline_ns:
                        raise ValueError('camera checkpoint exceeded precommit budget')
        except sqlite3.Error as exc:
            raise OSError('camera checkpoint commit failed') from exc
        return generation
