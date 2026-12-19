"""Restore an exact committed map revision and reactivate its merged source."""

import argparse
import json
from pathlib import Path
import sqlite3
from time import perf_counter_ns
from uuid import uuid4

import numpy as np

from aerospatial_tools.submap_alignment import _snapshot
from aerospatial_tools.submap_catalog import (
    SubmapCatalog, _CELLS, _LANDMARKS, _SESSIONS, _WIDTH, _WINDOW_LANDMARKS,
    _checksum, _identity, _inactive_sessions, _tiles,
)
from aerospatial_tools.landmark_search import MAX_REFERENCE


def _save_revision(db, source, target, prior_digest):
    """Retain the old target in the same transaction as publication of its successor."""
    db.execute('''CREATE TABLE IF NOT EXISTS map_prior_revision(
                        source TEXT PRIMARY KEY,
                        revision TEXT NOT NULL UNIQUE,
                        landmarks INTEGER NOT NULL, window_count INTEGER NOT NULL,
                        work INTEGER NOT NULL, payload BLOB NOT NULL)''')
    revision=uuid4().hex
    saved=db.execute('''INSERT INTO map_prior_revision(source,revision,landmarks,window_count,work,payload)
                        SELECT ?,?,landmarks,window_count,work,payload FROM map_session
                        WHERE id=? AND digest=?''',(source,revision,target,prior_digest))
    if saved.rowcount!=1:
        raise ValueError('map merge target changed before revision capture')
    return revision


def _check_reactivation(db, source, target, inactive, old_stats):
    """Check the entire post-rollback catalog, including maps added after the merge."""
    rows=db.execute('SELECT id,calibration,landmarks,window_count,work FROM map_session LIMIT ?',
                    (_SESSIONS+1,)).fetchall()
    active_work={}
    stored=0
    if len(rows)>_SESSIONS:
        raise ValueError('catalog capacity exceeded')
    for session,calibration,count,windows,work in rows:
        if session==target:
            count,windows,work=old_stats
        if (type(calibration) is not str or not 1<=len(calibration)<=128
                or type(count) is not int or not 8<=count<=_LANDMARKS
                or type(windows) is not int or not 1<=windows<=_CELLS
                or type(work) is not int or not 8<=work<=_WINDOW_LANDMARKS):
            raise ValueError('invalid catalog metadata while restoring revision')
        stored+=count
        if session not in inactive or session==source:
            w,n=active_work.get(calibration,(0,0))
            active_work[calibration]=(w+windows,n+work)
    if stored>_LANDMARKS or any(w>_CELLS or n>_WINDOW_LANDMARKS for w,n in active_work.values()):
        raise ValueError('rollback catalog capacity exceeded; source cannot be reactivated')


def rollback_merge(catalog, source, *, expected_revision, expected_target_snapshot, deadline_ns=None):
    """Roll back one tip merge, requiring both its unique receipt and current target hash.

    Merges predating retained revisions cannot be restored by this operation.
    No catalog rows change until both retained maps and all active limits pass.
    """
    from aerospatial_tools.online_map_merge import _deadline, _digest

    source=_identity(source)
    if catalog.read_only or catalog.db.in_transaction:
        raise ValueError('map rollback requires an idle writable catalog')
    if (type(expected_revision) is not str or len(expected_revision)!=32
            or any(c not in '0123456789abcdef' for c in expected_revision)
            or deadline_ns is not None and (type(deadline_ns) is not int or deadline_ns<=0)):
        raise ValueError('invalid map rollback parameters')
    expected=_digest(expected_target_snapshot)
    _deadline(deadline_ns)
    db=catalog.db
    if (db.execute('PRAGMA journal_mode').fetchone()[0] not in ('delete','truncate','persist','wal')
            or db.execute('PRAGMA synchronous').fetchone()[0]<2):
        raise ValueError('map rollback requires durable full SQLite synchronization')
    with db:
        db.execute('BEGIN IMMEDIATE')
        _deadline(deadline_ns)
        inactive=_inactive_sessions(db)
        if source not in inactive:
            raise ValueError('no active merge for requested source')
        target,source_digest,prior,merged=db.execute(
            'SELECT target,source_digest,prior_target_digest,merged_digest FROM map_merge WHERE source=?',
            (source,)).fetchone()
        if target in inactive:
            raise ValueError('target has a downstream merge; roll it back first')
        if merged!=expected:
            raise ValueError('merge target snapshot changed')
        _,_,current_source,*_=_snapshot(db,source)
        frame,cal,current_target,*_=_snapshot(db,target)
        if current_source!=source_digest.hex() or current_target!=expected_target_snapshot:
            raise ValueError('source or target map snapshot changed')
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='map_prior_revision'").fetchone():
            raise ValueError('merge has no retained prior revision')
        meta=db.execute('''SELECT revision,landmarks,window_count,work,length(payload)
                           FROM map_prior_revision WHERE source=?''',(source,)).fetchone()
        if meta is None:
            raise ValueError('merge has no retained prior revision')
        revision,count,windows,work,size=meta
        if revision!=expected_revision:
            raise ValueError('map rollback revision changed')
        if (type(count) is not int or not 24<=count<=MAX_REFERENCE or size!=count*_WIDTH
                or type(windows) is not int or not 1<=windows<=_CELLS
                or type(work) is not int or not 8<=work<=_WINDOW_LANDMARKS):
            raise ValueError('invalid retained map revision metadata')
        payload=db.execute('SELECT payload FROM map_prior_revision WHERE source=?',(source,)).fetchone()[0]
        edge,reviewed=db.execute('SELECT cell_m,reviewed FROM map_session WHERE id=?',(target,)).fetchone()
        if type(payload) is not bytes or _checksum(target,frame,cal,edge,count,reviewed,windows,work,payload)!=prior:
            raise ValueError('retained map revision checksum mismatch')
        cloud=np.frombuffer(payload,dtype='<f8',count=count*3).reshape(-1,3)
        if not np.isfinite(cloud).all() or np.abs(cloud).max()>1e7:
            raise ValueError('invalid retained map revision coordinates')
        tiles=list(_tiles(cloud,edge))
        if len(tiles)!=windows or sum(len(points) for _,points in tiles)!=work:
            raise ValueError('invalid retained map revision search work')
        _check_reactivation(db,source,target,inactive,(count,windows,work))
        _deadline(deadline_ns)
        restored=db.execute('''UPDATE map_session SET landmarks=?,window_count=?,work=?,payload=?,digest=?
                               WHERE id=? AND digest=?''',(count,windows,work,payload,prior,target,merged))
        reactivated=db.execute('DELETE FROM map_merge WHERE source=? AND merged_digest=?',(source,merged))
        consumed=db.execute('DELETE FROM map_prior_revision WHERE source=? AND revision=?',(source,revision))
        if (restored.rowcount,reactivated.rowcount,consumed.rowcount)!=(1,1,1):
            raise ValueError('map rollback dependencies changed before commit')
        _deadline(deadline_ns)
    return dict(status='rolled-back',source=source,target=target,target_frame=frame,
                source_snapshot=current_source,target_snapshot=prior.hex(),replaced_snapshot=current_target,
                rollback_revision=revision,tracking_updated=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('catalog',type=Path)
    parser.add_argument('--source',required=True)
    parser.add_argument('--expected-revision',required=True)
    parser.add_argument('--expected-target-snapshot',required=True)
    parser.add_argument('--timeout-ms',type=int,default=5000)
    args=parser.parse_args()
    try:
        if not 1<=args.timeout_ms<=30000:
            raise ValueError('map rollback timeout must be between 1 and 30000 ms')
        with SubmapCatalog(args.catalog,require_existing=True) as catalog:
            report=rollback_merge(catalog,args.source,expected_revision=args.expected_revision,
                                  expected_target_snapshot=args.expected_target_snapshot,
                                  deadline_ns=perf_counter_ns()+args.timeout_ms*1_000_000)
    except (ValueError,OSError,sqlite3.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(report,allow_nan=False))


if __name__=='__main__':
    main()
