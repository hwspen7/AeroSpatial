"""Commit a bounded civilian map union using pinned independent registration."""
import argparse
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import stat
from time import perf_counter_ns

import numpy as np

from aerospatial_tools.landmark_search import MAX_REFERENCE, unique_matching
from aerospatial_tools.metric_slam import _fit
from aerospatial_tools.map_rollback import _save_revision
from aerospatial_tools.submap_alignment import _estimate, _snapshot
from aerospatial_tools.submap_catalog import (
    AmbiguousSubmap, SubmapCatalog, _CELLS, _LANDMARKS, _WINDOW_LANDMARKS,
    _checksum, _identity, _inactive_sessions, _tiles,
)


_MAX_REGISTRATION=128*1024
_REGISTRATION='aerospatial.independent-map-registration/1'
_CROSS_RIG_REGISTRATION='aerospatial.cross-rig-map-registration'
_HEADER={'schema','units','source_frame','target_frame','source_snapshot','target_snapshot','references'}
_POINT={'id','role','source','target'}
_CROSS_RIG_HEADER=_HEADER|{'source_session','target_session','source_calibration',
                          'target_calibration','handedness','descriptors'}
_INDEPENDENT_MAX_ERROR_M=.02
_MAP_OVERLAP_TOLERANCE_M=.03


def _digest(value):
    if type(value) is not str or re.fullmatch('[0-9a-f]{64}',value) is None:
        raise ValueError('exact lowercase SHA-256 digest required')
    return bytes.fromhex(value)


def _object(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError('duplicate independent registration keys')
        result[key]=value
    return result


def _vector(value):
    if (type(value) is not list or len(value)!=3
            or any(type(q) not in (float,int) or not -1e7<=q<=1e7 for q in value)):
        raise ValueError('invalid metric registration point')
    return tuple(value)


def _read_registration(path, expected_hash):
    path=Path(path)
    if path.is_symlink():
        raise ValueError('require a bounded local independent registration file')
    flags=os.O_RDONLY|getattr(os,'O_NONBLOCK',0)|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_BINARY',0)
    with os.fdopen(os.open(path,flags),'rb') as reader:
        meta=os.fstat(reader.fileno())
        if not stat.S_ISREG(meta.st_mode) or not 0<meta.st_size<=_MAX_REGISTRATION:
            raise ValueError('require a bounded local independent registration file')
        raw=reader.read(_MAX_REGISTRATION+1)
    if len(raw)>_MAX_REGISTRATION or not hmac.compare_digest(hashlib.sha256(raw).digest(),expected_hash):
        raise ValueError('independent registration digest mismatch')
    try:
        proof=json.loads(raw,object_pairs_hook=_object)
    except (ValueError,RecursionError) as exc:
        raise ValueError('invalid independent registration JSON') from exc
    schema=proof.get('schema') if type(proof) is dict else None
    cross_rig=schema==_CROSS_RIG_REGISTRATION
    if (schema not in (_REGISTRATION,_CROSS_RIG_REGISTRATION)
            or proof.keys()!=(_CROSS_RIG_HEADER if cross_rig else _HEADER)
            or proof['units']!='meters' or type(proof['references']) is not list
            or not 16<=len(proof['references'])<=128
            or cross_rig and (proof['handedness']!='right'
                              or proof['descriptors']!='aerospatial-binary-landmarks')):
        raise ValueError('invalid independent registration contract')
    for field in ('source_snapshot','target_snapshot'):
        _digest(proof[field])
    for field in ('source_frame','target_frame'):
        _identity(proof[field])
    if cross_rig:
        for field in ('source_session','target_session'):
            _identity(proof[field])
        for field in ('source_calibration','target_calibration'):
            value=proof[field]
            if type(value) is not str or not 1<=len(value)<=128:
                raise ValueError('invalid registered calibration identity')
    seen=set()
    axes={'fit':([],[]),'holdout':([],[])}
    for marker in proof['references']:
        if type(marker) is not dict or marker.keys()!=_POINT:
            raise ValueError('invalid registration reference')
        name=_identity(marker['id'])
        role=marker['role']
        if name in seen or type(role) is not str or role not in axes:
            raise ValueError('duplicate or unclassified registration reference')
        seen.add(name)
        axes[role][0].append(_vector(marker['source']))
        axes[role][1].append(_vector(marker['target']))
    for column in (0,1):
        joined=axes['fit'][column]+axes['holdout'][column]
        if len(set(joined))!=len(joined):
            raise ValueError('survey reference reused across partitions')
    for role in axes:
        for values in axes[role]:
            if len(values)<8:
                raise ValueError(f'insufficient {role} survey references')
            cloud=np.asarray(values)
            s=np.linalg.svd(cloud-cloud.mean(axis=0),compute_uv=False)
            if s[2]/math.sqrt(len(cloud))<.035:
                raise ValueError(f'{role} survey references lack three-dimensional spread')
    fit_a,fit_b=map(np.asarray,axes['fit'])
    held_a,held_b=map(np.asarray,axes['holdout'])
    rotation,shift=_fit(fit_a,fit_b)
    for name,a,b in [('fit',fit_a,fit_b),('holdout',held_a,held_b)]:
        error=np.linalg.norm(a@rotation.T+shift-b,axis=1)
        maximum=float(np.max(error))
        if not np.all(np.isfinite(error)) or maximum>_INDEPENDENT_MAX_ERROR_M:
            raise ValueError(f'independent registration {name} exceeds 20 mm')
    return proof,rotation,shift,(len(held_a),maximum)


def _bind_registration(proof,source,target,source_row,target_row):
    fs,ca,ds,*_=source_row
    ft,cb,dt,*_=target_row
    if (ds,dt)!=(proof['source_snapshot'],proof['target_snapshot']):
        raise ValueError('registration does not bind both exact map snapshots')
    if proof['schema']==_CROSS_RIG_REGISTRATION:
        expected=(source,target,fs,ft,ca,cb)
        claimed=tuple(proof[f] for f in ('source_session','target_session','source_frame',
                                        'target_frame','source_calibration','target_calibration'))
        if expected!=claimed or ca==cb or fs==ft:
            raise ValueError('cross-rig registration conflicts with directed map identity')
    elif ca!=cb or fs==ft or (fs,ft)!=(proof['source_frame'],proof['target_frame']):
        raise ValueError('map frames or calibration conflict with independent registration')


def _agree_with_survey(x,y,fx,fy,rotation,shift,*,proof,tolerance_m=_MAP_OVERLAP_TOLERANCE_M):
    pairs,aliases=unique_matching(fx,fy,symmetric_aliases=True)
    if aliases:
        raise AmbiguousSubmap('ambiguous shared descriptors prevent survey validation')
    if proof['schema']==_CROSS_RIG_REGISTRATION:
        # Exact copies of fitted map points are not independent survey records.
        # The host verifies real-world provenance before pinning the proof.
        for points,direction in ((x,'source'),(y,'target')):
            controls={tuple(marker[direction]) for marker in proof['references']}
            if any(tuple(row) in controls for row in points):
                raise ValueError('survey reference reuses a mapped coordinate')
    alignment=_estimate(x,y,fx,fy,min(tolerance_m,_MAP_OVERLAP_TOLERANCE_M),matching=(pairs,aliases))
    measured=np.asarray(alignment[0])
    projected=x@rotation.T+shift
    alternative=x@measured[:3,:3].T+measured[:3,3]
    error=np.linalg.norm(projected-alternative,axis=1)
    if not np.all(np.isfinite(projected)) or np.abs(projected).max()>1e7 or np.max(error)>_INDEPENDENT_MAX_ERROR_M:
        raise ValueError('independent registration contradicts overlapping map geometry')
    left,right=map(np.asarray,zip(*pairs))
    if np.max(np.linalg.norm(projected[left]-y[right],axis=1))>_INDEPENDENT_MAX_ERROR_M:
        raise ValueError('inconsistent matching landmarks prevent an online merge')
    return projected,left,pairs,alignment


def _deadline(deadline_ns):
    if deadline_ns is not None and perf_counter_ns()>=deadline_ns:
        raise TimeoutError('map merge deadline expired')


def merge_sessions(catalog,source,target,registration,*,expected_source_snapshot,expected_target_snapshot,
                   registration_sha256,maximum_landmarks=MAX_REFERENCE,deadline_ns=None):
    """Write one target union and immutable lineage in the same SQLite commit."""
    source,target=_identity(source),_identity(target)
    if (catalog.read_only or catalog.db.in_transaction):
        raise ValueError('map merge requires an idle writable catalog')
    if (source==target or type(maximum_landmarks) is not int or not 24<=maximum_landmarks<=MAX_REFERENCE
            or deadline_ns is not None and (type(deadline_ns) is not int or deadline_ns<=0)):
        raise ValueError('invalid map merge parameters')
    expected_a,expected_b=_digest(expected_source_snapshot),_digest(expected_target_snapshot)
    proof_hash=_digest(registration_sha256)
    _deadline(deadline_ns)
    proof,rotation,shift,_=_read_registration(registration,proof_hash)
    if (proof['source_snapshot'],proof['target_snapshot'])!=(expected_source_snapshot,expected_target_snapshot):
        raise ValueError('registration does not bind both exact requested snapshots')
    db=catalog.db
    if db.execute('PRAGMA journal_mode').fetchone()[0] not in ('delete','truncate','persist','wal'):
        raise ValueError('map merge requires a durable SQLite journal')
    if db.execute('PRAGMA synchronous').fetchone()[0]<2:
        raise ValueError('map merge requires full SQLite synchronization')
    with db:
        db.execute('BEGIN IMMEDIATE')
        _deadline(deadline_ns)
        inactive=_inactive_sessions(db)
        if source in inactive or target in inactive:
            raise ValueError('map session already merged into an active target')
        source_row=_snapshot(db,source)
        target_row=_snapshot(db,target)
        _,_,actual_a,x,fx=source_row
        ft,cb,actual_b,y,fy=target_row
        if (actual_a,actual_b)!=(expected_source_snapshot,expected_target_snapshot):
            raise ValueError('source or target map snapshot changed')
        _bind_registration(proof,source,target,source_row,target_row)
        meta=db.execute('SELECT id,cell_m,reviewed FROM map_session WHERE id IN (?,?)',(source,target)).fetchall()
        edge_by_id={s:edge for s,edge,_ in meta}
        if len({review for _,_,review in meta})!=1:
            raise ValueError('source and target geometry have different review provenance')
        reviewed=meta[0][2]

        projected,left,pairs,_=_agree_with_survey(x,y,fx,fy,rotation,shift,proof=proof)
        unmatched=np.ones(len(x),dtype=bool)
        unmatched[left]=False
        added=int(np.count_nonzero(unmatched))
        count=len(y)+added
        if not added:
            raise ValueError('there are no new source landmarks to merge')
        stored=db.execute('SELECT coalesce(sum(landmarks),0) FROM map_session').fetchone()[0]
        if count>maximum_landmarks or stored+added>_LANDMARKS:
            raise ValueError('merged landmark capacity exceeded')
        cloud=np.asarray(np.vstack((y,projected[unmatched])),dtype='<f8')
        descriptors=np.vstack((fy,fx[unmatched]))
        cells=list(_tiles(cloud,edge_by_id[target]))
        total_windows,total_work=len(cells),sum(len(indices) for _,indices in cells)
        for other,w,work in db.execute('SELECT id,window_count,work FROM map_session WHERE calibration=?',(cb,)):
            if other not in inactive and other not in (source,target):
                total_windows+=w
                total_work+=work
        if not cells or total_windows>_CELLS or total_work>_WINDOW_LANDMARKS:
            raise ValueError('merged active search work exceeds capacity')
        windows=len(cells)
        work=sum(len(indices) for _,indices in cells)
        edge=edge_by_id[target]
        payload=cloud.tobytes()+descriptors.tobytes()
        output=_checksum(target,ft,cb,edge,count,reviewed,windows,work,payload)
        _deadline(deadline_ns)
        db.execute('''CREATE TABLE IF NOT EXISTS map_merge(
                    source TEXT PRIMARY KEY, target TEXT NOT NULL,
                    source_digest BLOB NOT NULL CHECK(length(source_digest)=32),
                    prior_target_digest BLOB NOT NULL CHECK(length(prior_target_digest)=32),
                    merged_digest BLOB NOT NULL CHECK(length(merged_digest)=32),
                    registration_digest BLOB NOT NULL UNIQUE CHECK(length(registration_digest)=32),
                    CHECK(source!=target))''')
        db.execute('INSERT INTO map_merge VALUES(?,?,?,?,?,?)',(source,target,expected_a,expected_b,output,proof_hash))
        rollback_revision=_save_revision(db,source,target,expected_b)
        changed=db.execute('''UPDATE map_session SET landmarks=?,window_count=?,work=?,payload=?,digest=?
                              WHERE id=? AND digest=?''',(count,windows,work,payload,output,target,expected_b))
        if changed.rowcount!=1:
            raise ValueError('map merge target changed before commit')
        _deadline(deadline_ns)
    return dict(status='merged',source=source,target=target,target_frame=ft,source_snapshot=actual_a,
                prior_target_snapshot=actual_b,target_snapshot=output.hex(),registration_sha256=proof_hash.hex(),
                new_landmarks=added,common_landmarks=len(pairs),tracking_updated=False,
                rollback_revision=rollback_revision)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('catalog',type=Path)
    parser.add_argument('--source',required=True)
    parser.add_argument('--target',required=True)
    parser.add_argument('--source-snapshot',required=True)
    parser.add_argument('--target-snapshot',required=True)
    parser.add_argument('--registration',type=Path,required=True)
    parser.add_argument('--registration-sha256',required=True)
    parser.add_argument('--timeout-ms',type=int,default=5000)
    parser.add_argument('--maximum-landmarks',type=int,default=MAX_REFERENCE)
    args=parser.parse_args()
    try:
        if not 1<=args.timeout_ms<=30000:
            raise ValueError('map merge timeout must be between 1 and 30000 ms')
        with SubmapCatalog(args.catalog,require_existing=True) as catalog:
            report=merge_sessions(catalog,args.source,args.target,args.registration,
                                  expected_source_snapshot=args.source_snapshot,
                                  expected_target_snapshot=args.target_snapshot,
                                  registration_sha256=args.registration_sha256,
                                  maximum_landmarks=args.maximum_landmarks,
                                  deadline_ns=perf_counter_ns()+args.timeout_ms*1_000_000)
        print(json.dumps(report,allow_nan=False))
    except (ValueError,OSError,sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    main()
