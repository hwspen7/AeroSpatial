"""Preview or atomically refresh a verified catalog snapshot in its existing frame."""
import argparse
from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
import re
import sqlite3

import numpy as np

from aerospatial_tools.landmark_search import MAX_REFERENCE, NoFeatureMatch, _revision, unique_matching
from aerospatial_tools.submap_alignment import _estimate, _snapshot
from aerospatial_tools.submap_catalog import (_CELLS, _LANDMARKS, _WINDOW_LANDMARKS,
                                               SubmapCatalog, _checksum, _identity, _inactive_sessions,
                                               _read_map, _tiles)


@dataclass(frozen=True)
class RefreshReport:
    session_id: str
    frame_id: str
    previous_snapshot: str
    next_snapshot: str
    applied: bool
    stable: int
    displaced: int
    indeterminate: int
    previous_unmatched: int
    current_unmatched: int


def snapshot_token(catalog, session):
    """Read the checked snapshot token without modifying the catalog."""
    if not catalog.read_only or catalog.db.in_transaction:
        raise ValueError('inspect requires an idle read-only catalog')
    db=catalog.db
    db.execute('BEGIN')
    try:
        frame,cal,digest,xyz,_=_snapshot(db,_identity(session))
        return dict(session_id=session,frame_id=frame,calibration=cal,snapshot=digest,landmarks=len(xyz))
    finally:
        db.rollback()


def _require_active_source(db, session):
    if session in _inactive_sessions(db):
        raise ValueError('cannot refresh a merged source; its snapshot is retained as merge lineage')


def _check_capacity(db, session, calibration, size, windows, work):
    total=db.execute('SELECT coalesce(sum(landmarks),0) FROM map_session WHERE id<>?',(session,)).fetchone()[0]
    window_count,window_work=db.execute('''SELECT coalesce(sum(window_count),0),coalesce(sum(work),0)
                                           FROM map_session WHERE calibration=? AND id<>?''',
                                        (calibration,session)).fetchone()
    if total+size>_LANDMARKS or window_count+windows>_CELLS or window_work+work>_WINDOW_LANDMARKS:
        raise ValueError('refreshed catalog exceeds capacity')


def refresh_snapshot(catalog, source, *, session, frame, expected_sha, apply=False,
                     expected_next_sha=None):
    """Refresh active snapshots with stationary geometry; merged originals stay immutable."""
    session,frame=_identity(session),_identity(frame)
    if (type(expected_sha) is not str or not re.fullmatch('[0-9a-f]{64}',expected_sha)
            or type(apply) is not bool or catalog.db.in_transaction or apply and catalog.read_only):
        raise ValueError('invalid refresh options')
    db=catalog.db
    db.execute('BEGIN')
    try:
        _require_active_source(db,session)
        stamp=_revision(db)
        old_frame,cal,old_digest,old,old_features=_snapshot(db,session)
        cell,old_review=db.execute('SELECT cell_m,reviewed FROM map_session WHERE id=?',(session,)).fetchone()
    finally:
        db.rollback()
    if frame!=old_frame or expected_sha!=old_digest:
        raise ValueError('stale snapshot or wrong coordinate frame')
    new,words,reviewed=_read_map(source,cal)
    if not 24<=len(new)<=MAX_REFERENCE:
        raise ValueError('refresh landmark count is outside bounds')
    if old_review and not reviewed:
        raise ValueError('a reviewed snapshot cannot be replaced by unreviewed geometry')
    new_features=np.frombuffer(words,dtype=np.uint8).reshape(-1,32)
    pairs,_=unique_matching(old_features,new_features,symmetric_aliases=True)
    n=len(pairs)
    if n<max(24, math.ceil(.40*max(len(old),len(new)))):
        raise NoFeatureMatch('insufficient shared geometry to verify the frame on refresh')
    transform,*_=_estimate(old,new,old_features,new_features,.025)
    matrix=np.asarray(transform)
    if np.linalg.norm(matrix[:3,:3]-np.eye(3),ord='fro')>.012:
        raise NoFeatureMatch('refresh would change the coordinate frame orientation')
    i,j=np.asarray(pairs).T
    shift=np.linalg.norm(new[j]-old[i],axis=1)
    stable=int(np.count_nonzero(shift<=.025))
    displaced=int(np.count_nonzero(shift>=.12))
    if stable<max(24,math.ceil(.80*n)):
        raise NoFeatureMatch('the registered frame lacks stationary support')
    tiles=list(_tiles(new,cell))
    if not tiles:
        raise ValueError('no refreshed submap has enough support')
    work=sum(len(indices) for _,indices in tiles)
    payload=new.tobytes()+words
    args=(session,frame,cal,cell,len(new),int(reviewed),len(tiles),work,payload)
    digest=_checksum(*args)
    if expected_next_sha is not None and digest.hex()!=expected_next_sha:
        raise ValueError('incoming snapshot differs from the preview')
    if apply:
        with db:
            db.execute('BEGIN IMMEDIATE')
            # Merging retires a source without modifying its digest; the
            # digest comparison cannot detect that concurrent state change.
            _require_active_source(db,session)
            current=db.execute('SELECT digest FROM map_session WHERE id=?',(session,)).fetchone()
            if current!=(bytes.fromhex(old_digest),):
                raise ValueError('stale refresh; catalog snapshot changed')
            _check_capacity(db,session,cal,len(new),len(tiles),work)
            db.execute('''UPDATE map_session SET landmarks=?,reviewed=?,window_count=?,work=?,payload=?,digest=?
                          WHERE id=?''',(*args[4:],digest,session))
    else:
        db.execute('BEGIN')
        try:
            _require_active_source(db,session)
            if _revision(db)!=stamp:
                raise ValueError('catalog changed during refresh preview; retry')
            _check_capacity(db,session,cal,len(new),len(tiles),work)
        finally:
            db.rollback()
    return RefreshReport(session,frame,old_digest,digest.hex(),apply,stable,displaced,n-stable-displaced,
                         len(old)-n,len(new)-n)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='command',required=True)
    inspect=commands.add_parser('inspect')
    inspect.add_argument('catalog',type=Path)
    inspect.add_argument('--session',required=True)
    update=commands.add_parser('refresh')
    update.add_argument('catalog',type=Path)
    update.add_argument('snapshot',type=Path)
    update.add_argument('--session',required=True)
    update.add_argument('--frame',required=True)
    update.add_argument('--expected-sha',required=True)
    update.add_argument('--apply',action='store_true')
    update.add_argument('--expect-next-sha')
    args=parser.parse_args()
    try:
        if getattr(args,'apply',False) and not re.fullmatch('[0-9a-f]{64}',args.expect_next_sha or ''):
            raise ValueError('--apply requires --expect-next-sha from the preview')
        if not args.catalog.is_file():
            raise ValueError('refresh requires an existing catalog')
        with SubmapCatalog(args.catalog,read_only=not getattr(args,'apply',False)) as catalog:
            if args.command=='inspect':
                result=snapshot_token(catalog,args.session)
            else:
                result=asdict(refresh_snapshot(catalog,args.snapshot,session=args.session,frame=args.frame,
                                                expected_sha=args.expected_sha,apply=args.apply,
                                                expected_next_sha=args.expect_next_sha))
        print(json.dumps(result,allow_nan=False))
    except (ValueError,OSError,sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    main()
