"""List resumable local camera sessions, without opening any session for writing."""
import argparse
import os
from pathlib import Path
import re
import stat
from zipfile import BadZipFile
from zlib import error as CompressionError

from aerospatial_tools.camera_checkpoint import CameraCheckpoint
from aerospatial_tools.camera_stream import restore_record
from aerospatial_tools.checkpoint_crypto import CheckpointLocked, read_key_file


_ENTRY_LIMIT = 1024
_SESSION_LIMIT = 32
_SCAN_BYTES = 384 * 1024**2
_NAME = re.compile(r'([A-Za-z0-9][A-Za-z0-9_.-]{0,63})\.sqlite3\Z')


def discover(directory, *, encryption_key=None):
    """Return validated resume choices, not a guessed 'most recent' camera."""
    return [item for item,_,_ in checkpoint_inventory(directory,encryption_key=encryption_key)]


def _identity(info):
    return (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns,info.st_mode,info.st_nlink)


def _sidecars(path):
    return any(os.path.lexists(str(path)+suffix) for suffix in ('-journal','-wal','-shm'))


def checkpoint_inventory(directory, *, encryption_key=None):
    """Collect validated rows plus observed main-file metadata, without repair."""
    directory = Path(directory)
    mode = directory.lstat().st_mode
    if not stat.S_ISDIR(mode) or (os.name=='posix' and mode & 0o077):
        raise ValueError('expected a private local checkpoint directory (mode 0700 on POSIX)')
    choices = []
    total_bytes = 0
    with os.scandir(directory) as entries:
        for count, entry in enumerate(entries, 1):
            if count > _ENTRY_LIMIT:
                raise ValueError('checkpoint directory entry limit exceeded')
            name = _NAME.fullmatch(entry.name)
            if name is None or not entry.is_file(follow_symlinks=False):
                continue
            try:
                # On Windows DirEntry.stat omits device, inode and link count.
                # The full lstat is required to reject aliases consistently.
                info = Path(entry.path).lstat()
            except FileNotFoundError:
                continue
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                continue
            if len(choices) == _SESSION_LIMIT:
                raise ValueError('checkpoint directory session limit exceeded')
            total_bytes += info.st_size
            if total_bytes > _SCAN_BYTES:
                raise ValueError('checkpoint directory read budget exceeded')
            choices.append((name[1], Path(entry.path), info))

    results = []
    for name,path,info in sorted(choices):
        item = dict(session_id=name, checkpoint=path.name)
        try:
            if _sidecars(path) or _identity(path.lstat())!=_identity(info):
                raise ValueError('checkpoint is busy or changed during discovery')
            try:
                with CameraCheckpoint(path, read_only=True) as checkpoint:
                    record = checkpoint.load_versioned(maximum_payload_bytes=info.st_size)
            except CheckpointLocked:
                if encryption_key is None:
                    raise
                with CameraCheckpoint(path, read_only=True, encryption_key=encryption_key) as checkpoint:
                    record = checkpoint.load_versioned(maximum_payload_bytes=info.st_size)
            if record is None:
                item['status'] = 'empty'
            else:
                generation, data, ack, token = record
                _, _, scale, calibration, exposure = restore_record(data, ack)
                if _sidecars(path) or _identity(path.lstat())!=_identity(info):
                    raise ValueError('checkpoint changed during load')
                item.update(status='resumable', snapshot=token, generation=generation,
                            segment=ack['segment'], scale=scale, calibration=calibration,
                            last_exposure_ns=str(exposure))
        except CheckpointLocked:
            item['status'] = 'locked'
        except (ValueError, OSError, EOFError, BadZipFile, CompressionError):
            # Do not repair, consume or silently substitute a different source.
            item['status'] = 'unavailable'
        results.append((item,info.st_mtime_ns,info.st_size))
    return results


def main():
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    parser.add_argument('--key-file',type=Path)
    args = parser.parse_args()
    try:
        key = None if args.key_file is None else read_key_file(args.key_file)
        print(json.dumps(dict(sessions=discover(args.directory,encryption_key=key)),allow_nan=False))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    main()
