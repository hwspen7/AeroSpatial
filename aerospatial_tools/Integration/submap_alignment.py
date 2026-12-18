"""Estimate a read-only metric transform between two explicitly named map sessions."""
import argparse
from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
import sqlite3

import numpy as np

from aerospatial_tools.landmark_search import MAX_REFERENCE, NoFeatureMatch, _revision, unique_matching
from aerospatial_tools.metric_slam import _fit, _register
from aerospatial_tools.submap_catalog import (AmbiguousSubmap, SubmapCatalog, _CELLS, _WIDTH,
                                              _WINDOW_LANDMARKS, _checksum, _identity)


@dataclass(frozen=True)
class SessionAlignment:
    source_session: str
    source_frame: str
    source_snapshot: str
    target_session: str
    target_frame: str
    target_snapshot: str
    calibration: str
    target_from_source: tuple[tuple[float, ...], ...]
    matches: int
    inliers: int
    holdout_pairs: int
    holdout_inliers: int
    holdout_rms_m: float
    rms_m: float


def _snapshot(db, session):
    meta=db.execute('''SELECT frame,calibration,cell_m,landmarks,reviewed,window_count,work,
                              length(payload),length(digest)
                       FROM map_session WHERE id=?''',(session,)).fetchone()
    if meta is None:
        raise ValueError('alignment session not found')
    frame,cal,cell,n,review,windows,work,size,check=meta
    _identity(frame)
    if (type(cal) is not str or not 1<=len(cal)<=128 or type(cell) not in (float,int)
            or not .25<=cell<=100 or type(n) is not int or not 24<=n<=MAX_REFERENCE
            or review not in (0,1) or type(windows) is not int or not 1<=windows<=_CELLS
            or type(work) is not int or not 8<=work<=_WINDOW_LANDMARKS or size!=n*_WIDTH or check!=32):
        raise ValueError('invalid or oversized alignment snapshot')
    payload, digest=db.execute('SELECT payload,digest FROM map_session WHERE id=?',(session,)).fetchone()
    if (type(payload) is not bytes or type(digest) is not bytes
            or _checksum(session,frame,cal,cell,n,review,windows,work,payload)!=digest):
        raise ValueError('alignment snapshot checksum mismatch')
    xyz=np.frombuffer(payload,dtype='<f8',count=3*n).reshape(-1,3)
    if not np.isfinite(xyz).all() or np.abs(xyz).max()>1e7:
        raise ValueError('invalid alignment coordinates')
    features=np.frombuffer(payload,dtype=np.uint8,offset=24*n).reshape(-1,32)
    return frame,cal,digest.hex(),xyz,features


def _spread(xyz):
    spread=np.linalg.svd(xyz-xyz.mean(axis=0),compute_uv=False)/math.sqrt(len(xyz))
    if spread[1]<.06:
        raise NoFeatureMatch('alignment landmarks lack independent spatial spread')


def _errors(a,b,r,t):
    return np.linalg.norm(a@r.T+t-b,axis=1)


def _strict_mask(error,tolerance,minimum):
    mask=error<=tolerance
    if int(mask.sum())<max(minimum,math.ceil(.80*len(error))):
        raise NoFeatureMatch('insufficient alignment consensus')
    return mask


def _estimate(a,b,source_features,target_features,tolerance):
    pairs,aliases=unique_matching(source_features,target_features,symmetric_aliases=True)
    if aliases>=8:
        raise AmbiguousSubmap('repeated descriptors could hide an alternate frame transform')
    if len(pairs)<max(24,math.ceil(.10*min(len(a),len(b)))):
        raise NoFeatureMatch('insufficient overlap for frame alignment')
    # Stable under map insertion order. No geometry is inspected to select the holdout.
    pairs.sort(key=lambda ij: bytes(source_features[ij[0]]))
    left,right=np.asarray(pairs).T
    x,y=a[left],b[right]
    held=np.arange(len(x))%3==0
    try:
        r,t,train,_=_register(x[~held],y[~held],tolerance)
    except ValueError as exc:
        raise NoFeatureMatch(str(exc)) from exc
    _strict_mask(_errors(x[~held],y[~held],r,t),tolerance,12)
    err=_errors(x[held],y[held],r,t)
    good=_strict_mask(err,tolerance,8)
    for cloud in (x[~held][train],y[~held][train],x[held][good],y[held][good]):
        _spread(cloud)
    holdout_rms=float(np.sqrt(np.mean(err[good]**2)))
    proven=_strict_mask(_errors(x,y,r,t),tolerance,20)
    r_final,t_final=_fit(x[proven],y[proven])
    err_final=_errors(x,y,r_final,t_final)
    final=_strict_mask(err_final,tolerance,20)
    _strict_mask(err_final[held],tolerance,8)
    # Refitting must not materially move a transform established without the holdout.
    displacement=x[proven]@(r-r_final).T+t-t_final
    if (np.linalg.norm(r-r_final,ord='fro')>.012
            or np.linalg.norm(displacement,axis=1).max()>tolerance/2):
        raise NoFeatureMatch('frame transform unstable after refit')
    matrix=np.eye(4)
    matrix[:3,:3],matrix[:3,3]=r_final,t_final
    return (tuple(map(tuple,matrix.tolist())),len(pairs),int(final.sum()),int(held.sum()),
            int(good.sum()),holdout_rms,float(np.sqrt(np.mean(err_final[final]**2))))


def align_sessions(catalog, source, target, *, tolerance_m=.05):
    """Return target_from_source; never mutate the catalogue, maps or live tracking."""
    source,target=_identity(source),_identity(target)
    if source==target or type(tolerance_m) not in (float,int) or not .001<=tolerance_m<=.08:
        raise ValueError('invalid source, target or metric tolerance')
    if not catalog.read_only or catalog.db.in_transaction:
        raise ValueError('alignment requires an idle read-only catalog')
    db=catalog.db
    db.execute('BEGIN')
    try:
        stamp=_revision(db)
        a,ca,da,x,fx=_snapshot(db,source)
        b,cb,db_hash,y,fy=_snapshot(db,target)
    finally:
        db.rollback()
    if ca!=cb or a==b:
        raise ValueError('alignment requires distinct frames under the same calibration')
    evidence=_estimate(x,y,fx,fy,tolerance_m)
    if _revision(db)!=stamp:
        raise ValueError('catalog changed during alignment; retry')
    return SessionAlignment(source,a,da,target,b,db_hash,ca,*evidence)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('catalog',type=Path)
    parser.add_argument('--source',required=True)
    parser.add_argument('--target',required=True)
    parser.add_argument('--tolerance-m',type=float,default=.05)
    args=parser.parse_args()
    try:
        with SubmapCatalog(args.catalog,read_only=True) as catalog:
            result=align_sessions(catalog,args.source,args.target,tolerance_m=args.tolerance_m)
        print(json.dumps(asdict(result),allow_nan=False))
    except (ValueError,OSError,sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    main()
