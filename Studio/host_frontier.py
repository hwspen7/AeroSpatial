"""Explicit, private durable frontiers for operator-enrolled Studio hosts."""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
from secrets import token_hex
import stat
import time

MAX_RECORD = 16384
LOCK_TIMEOUT = 1


def json_bytes(value):
    return json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode("ascii")


class FrontierFile:
    def __init__(self, path, source, snapshot):
        if os.name != "posix":
            raise ValueError("durable host frontiers require an owner-private POSIX directory")
        requested = Path(path)
        self.name = requested.name
        if self.name in ("", ".", ".."):
            raise ValueError("invalid durable host frontier filename")
        self.parent = requested.parent.resolve(strict=True)
        self.binding = [source, str(snapshot.resolve())]

    @contextmanager
    def locked(self):
        import fcntl
        fd = os.open(self.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            info = os.fstat(fd)
            if info.st_uid != os.geteuid() or info.st_mode & 0o077:
                raise PermissionError("frontier directory must be private")
            deadline = time.monotonic() + LOCK_TIMEOUT
            while True:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("host frontier lock timed out")
                    time.sleep(.01)
            yield fd
        finally:
            os.close(fd)

    def _file_bytes(self, fd):
        file_fd = os.open(self.name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=fd)
        with os.fdopen(file_fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                    or info.st_mode & 0o077 or info.st_nlink != 1 or not 1 <= info.st_size <= MAX_RECORD):
                raise PermissionError("invalid private frontier file")
            data = stream.read(MAX_RECORD + 1)
            if len(data) != info.st_size:
                raise ValueError("invalid frontier length")
        return data

    def read(self, fd):
        record = json.loads(self._file_bytes(fd))
        if not isinstance(record, list) or len(record) != 2:
            raise ValueError("invalid frontier record")
        payload, digest = record
        if (digest != sha256(json_bytes(payload)).hexdigest()
                or type(payload) is not list or len(payload) != 2 or payload[0] != self.binding):
            raise ValueError("invalid frontier enrollment or integrity")
        values = payload[1]
        if values is None:
            return None
        if (type(values) is not list or len(values) != 4
                or not all(type(v) is int and 1 <= v <= 2**53 - 1 for v in values[:3])
                or type(values[3]) is not str or len(values[3]) != 64):
            raise ValueError("invalid frontier values")
        fingerprint = bytes.fromhex(values[3])
        if len(fingerprint) != 32:
            raise ValueError("invalid frontier fingerprint")
        return (*values[:3], fingerprint)

    def write(self, fd, values, *, initialize=False):
        payload = [self.binding, None if values is None else [*values[:3], values[3].hex()]]
        data = json_bytes([payload, sha256(json_bytes(payload)).hexdigest()])
        if len(data) > MAX_RECORD:
            raise ValueError("frontier capacity")
        temp = ".host-frontier-" + token_hex(16)
        out = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
        try:
            with os.fdopen(out, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            if initialize:
                os.link(temp, self.name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
            else:
                os.replace(temp, self.name, src_dir_fd=fd, dst_dir_fd=fd)
        finally:
            try:
                os.unlink(temp, dir_fd=fd)
            except FileNotFoundError:
                pass
        os.fsync(fd)
