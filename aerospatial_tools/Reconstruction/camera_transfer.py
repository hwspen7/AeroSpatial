"""Validate and preview or publish an encrypted copy of an exact camera checkpoint."""
import argparse
import json
import os
from pathlib import Path
import stat
import tempfile
from zipfile import BadZipFile
from zlib import error as CompressionError

from aerospatial_tools.camera_checkpoint import CameraCheckpoint, validated_snapshot_token
from aerospatial_tools.camera_sessions import _sidecars
from aerospatial_tools.camera_stream import restore_record
from aerospatial_tools.checkpoint_crypto import cipher_types, read_key_file


def _sync_parent(parent):
    if os.name!='posix':
        return 'not-verified'
    try:
        fd = os.open(parent,os.O_RDONLY | getattr(os,'O_DIRECTORY',0))
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        return 'not-verified'
    return 'synced'


def _durable_move_windows(source,destination):
    import ctypes
    from ctypes import wintypes
    move=ctypes.WinDLL('kernel32',use_last_error=True).MoveFileExW
    move.argtypes=(wintypes.LPCWSTR,wintypes.LPCWSTR,wintypes.DWORD)
    move.restype=wintypes.BOOL
    if not move(str(source.absolute()),str(destination.absolute()),0x8):  # MOVEFILE_WRITE_THROUGH; do not replace.
        raise ctypes.WinError(ctypes.get_last_error())


def transfer_checkpoint(source,destination,*,expected_token,target_key,source_key=None,publish=False,
                        durable=False):
    """Copy, authenticate, and publish without replacing either source or destination."""
    source,destination=Path(source),Path(destination)
    validated_snapshot_token(expected_token)
    if type(target_key) is not bytes or len(target_key)!=32 or type(publish) is not bool:
        raise ValueError('requires a 32-byte target key and explicit publish flag')
    if type(durable) is not bool or durable and not publish:
        raise ValueError('durable transfer requires explicit publication')
    cipher_types()
    if os.path.lexists(destination):
        raise ValueError('destination already exists')
    parent=destination.parent
    mode=parent.lstat().st_mode
    if not stat.S_ISDIR(mode) or (os.name=='posix' and mode & 0o077):
        raise ValueError('destination requires a private directory')
    if _sidecars(destination) or _sidecars(source):
        raise ValueError('live or interrupted checkpoints must be reconciled before copying')
    with CameraCheckpoint(source,read_only=True,encryption_key=source_key) as checkpoint:
        record=checkpoint.load_versioned()
    if record is None or record[3]!=expected_token:
        raise ValueError('source snapshot changed or has no committed state')
    generation,payload,ack,_=record
    restore_record(payload,ack)
    result=dict(status='preview',source_snapshot=expected_token,generation=generation,
                segment=ack['segment'])
    if not publish:
        return result
    with tempfile.TemporaryDirectory(dir=parent,prefix='.camera-transfer-',ignore_cleanup_errors=True) as work:
        stage=Path(work)/'stage.sqlite3'
        with CameraCheckpoint(stage,encryption_key=target_key) as writer:
            writer.seed_encrypted(generation,payload,ack)
        with CameraCheckpoint(stage,read_only=True,encryption_key=target_key) as reader:
            staged=reader.load_versioned()
        if staged is None or staged[:3]!=(generation,payload,ack):
            raise ValueError('encrypted verification copy differs from source')
        if _sidecars(destination):
            raise ValueError('destination now has checkpoint sidecars')
        # Linking within one filesystem publishes the verified file atomically
        # without replacing a destination created since the preflight.
        if durable:
            with stage.open('r+b') as output:
                os.fsync(output.fileno())
        if durable and os.name=='nt':
            _durable_move_windows(stage,destination)
            synced='write-through'
        else:
            os.link(stage,destination)
            synced=_sync_parent(parent)
        if durable and synced not in ('synced','write-through'):
            raise OSError('encrypted backup created but publication durability could not be verified')
        result.update(status='published',target_snapshot=staged[3],directory_sync=synced)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('destination',type=Path)
    parser.add_argument('--expected-checkpoint',required=True)
    parser.add_argument('--source-key-file',type=Path)
    parser.add_argument('--target-key-file',type=Path,required=True)
    parser.add_argument('--publish',action='store_true')
    args=parser.parse_args()
    try:
        print(json.dumps(transfer_checkpoint(args.source,args.destination,expected_token=args.expected_checkpoint,
              source_key=None if args.source_key_file is None else read_key_file(args.source_key_file),
              target_key=read_key_file(args.target_key_file),publish=args.publish),allow_nan=False))
    except (ValueError,OSError,EOFError,BadZipFile,CompressionError) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    main()
