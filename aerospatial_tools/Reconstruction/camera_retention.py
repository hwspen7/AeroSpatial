"""Preview retention or retire one explicitly confirmed camera checkpoint after durable backup."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
from time import time_ns
from zipfile import BadZipFile
from zlib import error as CompressionError

from aerospatial_tools.camera_checkpoint import CameraCheckpoint, checkpoint_directory_lease, validated_snapshot_token
from aerospatial_tools.camera_sessions import _SCAN_BYTES, _identity, _sidecars, checkpoint_inventory
from aerospatial_tools.camera_stream import restore_record
from aerospatial_tools.camera_transfer import _sync_parent, transfer_checkpoint
from aerospatial_tools.checkpoint_crypto import CheckpointLocked, read_key_file


_DAY = 86400 * 10**9
_MAX_CLOCK = 2**63-1
_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z')
_UTC = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z\Z')


def _time(value):
    if _UTC.fullmatch(value) is None:
        raise ValueError('as-of time must be UTC YYYY-MM-DDTHH:MM:SSZ')
    stamp=datetime.fromisoformat(value[:-1]).replace(tzinfo=timezone.utc)
    elapsed=stamp-datetime(1970,1,1,tzinfo=timezone.utc)
    return (elapsed.days*86400+elapsed.seconds)*10**9


def preview(directory, *, max_age_days, keep_latest, protected=(), as_of_ns=None, encryption_key=None):
    """Review by filesystem modification time, never by a camera exposure clock."""
    now=time_ns() if as_of_ns is None else as_of_ns
    if (type(now) is not int or not 0<now<=_MAX_CLOCK
            or type(max_age_days) is not int or not 1<=max_age_days<=36500
            or type(keep_latest) is not int or not 1<=keep_latest<=32):
        raise ValueError('invalid retention time, age or minimum keep count')
    if not isinstance(protected,(tuple,list)) or len(protected)>32:
        raise ValueError('expected a bounded list of protected session IDs')
    if any(type(s) is not str or _ID.fullmatch(s) is None for s in protected):
        raise ValueError('invalid protected session identifier')
    rows=checkpoint_inventory(directory,encryption_key=encryption_key)
    pinned=set(protected)
    unknown=pinned-{item['session_id'] for item,_,_ in rows}
    if unknown:
        raise ValueError('protected session not found in the trusted inventory')
    timestamps=sorted((mtime for item,mtime,_ in rows
                       if item['status']=='resumable' and 0<mtime<=now),reverse=True)
    # Keep all ties at the cutoff instead of selecting by filename order.
    newest_floor=timestamps[min(keep_latest,len(timestamps))-1] if timestamps else None
    age_floor=now-max_age_days*_DAY
    decisions=[]
    counts={k:0 for k in ('keep','hold','review')}
    sizes=counts.copy()
    for item,mtime,size in rows:
        name=item['session_id']
        if item['status']!='resumable':
            decision,reason='hold',item['status']
        elif not 0<mtime<=now:
            decision,reason='hold','invalid-file-time'
        elif name in pinned:
            decision,reason='keep','explicitly-protected'
        elif mtime>=newest_floor:
            decision,reason='keep','newest-or-tied'
        elif mtime>=age_floor:
            decision,reason='keep','within-retention-window'
        else:
            decision,reason='review','older-than-retention-window'
        counts[decision]+=1
        sizes[decision]+=size
        decisions.append(dict(session_id=name,checkpoint=item['checkpoint'],file_mtime_ns=str(mtime),
                              main_file_bytes=size,decision=decision,reason=reason))
    return dict(mode='retention-preview',time_basis='filesystem-mtime',as_of_ns=str(now),
                max_age_days=max_age_days,keep_latest=keep_latest,
                counts=counts,main_file_bytes_by_decision=sizes,sessions=decisions)


def _checked_file(path):
    info=path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or not 0<info.st_size<=_SCAN_BYTES
            or _sidecars(path)):
        raise ValueError('expected a private, quiescent checkpoint within the backup read limit')
    return info


def _snapshot(path,info,key,*,require_encrypted=False):
    def read(secret):
        with CameraCheckpoint(path,read_only=True,encryption_key=secret) as session:
            row=session.load_versioned(maximum_payload_bytes=info.st_size)
        if row is None:
            raise ValueError('checkpoint has no resumable state')
        restore_record(row[1],row[2])
        return row
    if require_encrypted:
        return read(key)
    try:
        return read(None)
    except CheckpointLocked:
        if key is None:
            raise
        return read(key)


def verify_backup(directory,session_id,backup,*,expected_token,backup_key,max_age_days,keep_latest,
                  protected=(),as_of_ns=None,encryption_key=None):
    """Read-only verification; never grants approval to remove an active file."""
    validated_snapshot_token(expected_token)
    if type(session_id) is not str or _ID.fullmatch(session_id) is None:
        raise ValueError('invalid session identifier')
    if type(backup_key) is not bytes or len(backup_key)!=32:
        raise ValueError('requires a 32-byte encrypted-backup key')
    root=Path(directory)
    backup=Path(backup)
    parent_mode=backup.parent.lstat().st_mode
    if (not stat.S_ISDIR(parent_mode) or (os.name=='posix' and parent_mode&0o077)
            or backup.parent.resolve()==root.resolve()):
        raise ValueError('backup requires a separate private directory')
    now=time_ns() if as_of_ns is None else as_of_ns
    policy=dict(max_age_days=max_age_days,keep_latest=keep_latest,protected=protected,
                as_of_ns=now,encryption_key=encryption_key)
    def review_candidate():
        decision=next((row for row in preview(root,**policy)['sessions'] if row['session_id']==session_id),None)
        if decision is None or decision['decision']!='review':
            raise ValueError('session is not an eligible verified retention review candidate')
        return decision
    first=review_candidate()
    source=root/first['checkpoint']
    a,b=_checked_file(source),_checked_file(backup)
    if (a.st_dev,a.st_ino)==(b.st_dev,b.st_ino):
        raise ValueError('backup must not alias the source checkpoint')
    try:
        upstream=_snapshot(source,a,encryption_key)
        if upstream[3]!=expected_token:
            raise ValueError('source snapshot changed')
        archived=_snapshot(backup,b,backup_key,require_encrypted=True)
    except (OSError,EOFError,BadZipFile,CompressionError) as exc:
        raise ValueError('checkpoint backup could not be verified') from exc
    if archived[:3]!=upstream[:3]:
        raise ValueError('encrypted backup does not match the source generation and logical state')
    if review_candidate()!=first or (_identity(_checked_file(source)),_identity(_checked_file(backup)))!=(
            _identity(a),_identity(b)):
        raise ValueError('checkpoint or eligibility changed during backup verification')
    return dict(mode='retention-backup-verification',status='backup-verified',session_id=session_id,
                generation=upstream[0],distinct_filesystem=a.st_dev!=b.st_dev,
                independent_media_attested=False,retirement_authorized=False)




def _unlink_windows_verified(path,expected):
    """Refuse sharing and mark the exact open file for deletion on close."""
    import ctypes
    import msvcrt
    from ctypes import wintypes
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    create=kernel.CreateFileW
    create.argtypes=(wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,wintypes.LPVOID,
                     wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE)
    create.restype=wintypes.HANDLE
    close=kernel.CloseHandle
    close.argtypes=(wintypes.HANDLE,)
    close.restype=wintypes.BOOL
    disposition=kernel.SetFileInformationByHandle
    disposition.argtypes=(wintypes.HANDLE,ctypes.c_int,wintypes.LPVOID,wintypes.DWORD)
    disposition.restype=wintypes.BOOL
    # DELETE | FILE_READ_ATTRIBUTES, no sharing, OPEN_EXISTING, no reparse traversal.
    handle=create(str(path.absolute()),0x10080,0,None,3,0x00200000,None)
    if handle==wintypes.HANDLE(-1).value:
        error=ctypes.get_last_error()
        if error in (32,33):
            raise OSError('checkpoint is busy with an open file handle; encrypted backup was retained')
        raise ctypes.WinError(error)
    try:
        fd=msvcrt.open_osfhandle(handle,os.O_RDONLY|os.O_BINARY)
    except BaseException:
        close(handle)
        raise
    try:
        actual=os.fstat(fd)
        if _identity(actual)!=_identity(expected):
            raise ValueError('source checkpoint changed before retirement')
        # FILE_DISPOSITION_INFO.DeleteFile is a single BOOLEAN.
        delete=ctypes.c_ubyte(1)
        if not disposition(handle,4,ctypes.byref(delete),ctypes.sizeof(delete)):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        os.close(fd)

def retire_checkpoint(directory,session_id,backup,*,expected_token,backup_key,confirmed,
                      max_age_days,keep_latest,protected=(),as_of_ns=None,encryption_key=None):
    """Remove one inactive checkpoint only after a durable, exact encrypted backup."""
    if confirmed is not True:
        raise ValueError('retirement requires explicit --confirm-delete')
    validated_snapshot_token(expected_token)
    if type(session_id) is not str or _ID.fullmatch(session_id) is None:
        raise ValueError('invalid session identifier')
    if type(backup_key) is not bytes or len(backup_key)!=32:
        raise ValueError('retirement requires a 32-byte encrypted-backup key')
    root=Path(directory)
    backup=Path(backup)
    mode=root.lstat().st_mode
    if not stat.S_ISDIR(mode) or (os.name=='posix' and mode&0o077):
        raise ValueError('retirement requires a private checkpoint directory')
    root=root.resolve(strict=True)
    mode=backup.parent.lstat().st_mode
    if (not stat.S_ISDIR(mode) or (os.name=='posix' and mode&0o077)
            or backup.parent.resolve(strict=True)==root):
        raise ValueError('backup requires a separate private directory')
    policy=dict(max_age_days=max_age_days,keep_latest=keep_latest,protected=protected,
                as_of_ns=time_ns() if as_of_ns is None else as_of_ns,encryption_key=encryption_key)
    with checkpoint_directory_lease(root,retirement=True):
        decision=next((row for row in preview(root,**policy)['sessions'] if row['session_id']==session_id),None)
        if decision is None or decision['decision']!='review':
            raise ValueError('session is not an eligible verified retention review candidate')
        source=root/decision['checkpoint']
        source_file=_checked_file(source)
        record=_snapshot(source,source_file,encryption_key)
        if record[3]!=expected_token:
            raise ValueError('source snapshot changed')
        # Plaintext can coexist with encrypted sessions in one directory.
        source_key=encryption_key
        if source_key is not None:
            try:
                _snapshot(source,source_file,None)
            except CheckpointLocked:
                pass
            else:
                source_key=None
        published=transfer_checkpoint(source,backup,expected_token=expected_token,target_key=backup_key,
                                      source_key=source_key,publish=True,durable=True)
        archived_file=_checked_file(backup)
        verified=verify_backup(root,session_id,backup,expected_token=expected_token,backup_key=backup_key,
                               **policy)
        # Catch old/noncooperating SQLite writers too. No database pages are written.
        fence=None
        try:
            fence=sqlite3.connect(source.as_uri()+'?mode=rw',uri=True,timeout=.25)
            fence.execute('BEGIN EXCLUSIVE')
            # All checkpoint writers from this version take the directory lease.
            # Windows requires a deny-sharing deletion handle, which cannot
            # open until this SQLite handle closes. Keep the directory lease.
            if os.name=='nt':
                fence.close()
                fence=None
            if _identity(_checked_file(source))!=_identity(source_file):
                raise ValueError('source checkpoint changed before retirement')
            if _identity(_checked_file(backup))!=_identity(archived_file):
                raise ValueError('verified backup changed before retirement')
            if os.name=='posix' and _sync_parent(root)!='synced':
                raise OSError('source directory synchronization is unavailable')
            if os.name=='nt':
                _unlink_windows_verified(source,source_file)
                source_sync='handle-close'
            else:
                source.unlink()
                source_sync=_sync_parent(root)
        except sqlite3.Error as exc:
            raise OSError('checkpoint is busy or unavailable; encrypted backup was retained') from exc
        finally:
            if fence is not None:
                fence.close()
        return dict(mode='retention-execution',status='retired',session_id=session_id,
                    generation=verified['generation'],backup_snapshot=published['target_snapshot'],
                    backup_directory_sync=published['directory_sync'],source_directory_sync=source_sync)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    parser.add_argument('--max-age-days',type=int,required=True)
    parser.add_argument('--keep-latest',type=int,required=True)
    parser.add_argument('--protect',action='append',default=[])
    parser.add_argument('--as-of',help='UTC YYYY-MM-DDTHH:MM:SSZ (default: current wall clock)')
    parser.add_argument('--key-file',type=Path)
    operation=parser.add_mutually_exclusive_group()
    operation.add_argument('--verify-session')
    operation.add_argument('--delete-session')
    parser.add_argument('--confirm-delete',action='store_true')
    parser.add_argument('--backup',type=Path)
    parser.add_argument('--backup-key-file',type=Path)
    parser.add_argument('--expected-checkpoint')
    args=parser.parse_args()
    try:
        as_of=None if args.as_of is None else _time(args.as_of)
        source_key=None if args.key_file is None else read_key_file(args.key_file)
        options=dict(max_age_days=args.max_age_days,keep_latest=args.keep_latest,protected=args.protect,
                     as_of_ns=as_of,encryption_key=source_key)
        verification=(args.verify_session,args.backup,args.backup_key_file,args.expected_checkpoint)
        if args.delete_session is not None:
            if not args.confirm_delete:
                raise ValueError('retirement requires explicit --confirm-delete')
            if any(value is None for value in (args.backup,args.backup_key_file,args.expected_checkpoint)):
                raise ValueError('retirement requires --backup, --backup-key-file and --expected-checkpoint')
            result=retire_checkpoint(args.directory,args.delete_session,args.backup,
                                     expected_token=args.expected_checkpoint,
                                     backup_key=read_key_file(args.backup_key_file),confirmed=True,**options)
        elif args.confirm_delete:
            raise ValueError('--confirm-delete requires --delete-session')
        elif any(value is not None for value in verification):
            if any(value is None for value in verification):
                raise ValueError('verification requires --verify-session, --backup, --backup-key-file and --expected-checkpoint')
            result=verify_backup(args.directory,args.verify_session,args.backup,
                                 expected_token=args.expected_checkpoint,
                                 backup_key=read_key_file(args.backup_key_file),**options)
        else:
            result=preview(args.directory,**options)
        print(json.dumps(result,allow_nan=False))
    except (OSError,ValueError,EOFError,BadZipFile,CompressionError) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    main()
