"""Estimate a read-only metric transform between two explicitly named map sessions."""
import argparse
from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
import re
import sqlite3

import numpy as np

from aerospatial_tools.landmark_search import MAX_REFERENCE, NoFeatureMatch, _revision, unique_matching
from aerospatial_tools.metric_slam import _fit, _register
from aerospatial_tools.submap_catalog import (AmbiguousSubmap, SubmapCatalog, _CELLS, _WIDTH,
                                              _WINDOW_LANDMARKS, _checksum, _identity, _inactive_sessions)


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


@dataclass(frozen=True)
class CrossRigAlignment(SessionAlignment):
    source_calibration: str
    registration_sha256: str
    survey_holdout_pairs: int
    survey_holdout_max_m: float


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


def _estimate(a,b,source_features,target_features,tolerance,*,matching=None):
    pairs,aliases=(unique_matching(source_features,target_features,symmetric_aliases=True)
                   if matching is None else matching)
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


def align_sessions(catalog, source, target, *, tolerance_m=.05, registration=None,
                   registration_sha256=None):
    """Return target_from_source; never mutate the catalogue, maps or live tracking."""
    source,target=_identity(source),_identity(target)
    if source==target or type(tolerance_m) not in (float,int) or not .001<=tolerance_m<=.08:
        raise ValueError('invalid source, target or metric tolerance')
    if not catalog.read_only or catalog.db.in_transaction:
        raise ValueError('alignment requires an idle read-only catalog')
    if (registration is None)!=(registration_sha256 is None):
        raise ValueError('cross-rig alignment requires both registration file and trusted digest')
    db=catalog.db
    db.execute('BEGIN')
    try:
        stamp=_revision(db)
        if registration is not None and ({source,target} & _inactive_sessions(db)):
            raise ValueError('cross-rig registration references a retired source or target')
        source_row=_snapshot(db,source)
        target_row=_snapshot(db,target)
    finally:
        db.rollback()
    a,ca,da,x,fx=source_row
    b,cb,db_hash,y,fy=target_row
    if registration is not None:
        # Lazy bridge: independent verification also serves the durable merge.
        from aerospatial_tools.online_map_merge import (
            _CROSS_RIG_REGISTRATION, _agree_with_survey, _bind_registration, _digest,
            _read_registration,
        )
        proof,rotation,shift,(survey_pairs,survey_error)=_read_registration(
            registration,_digest(registration_sha256))
        if proof['schema']!=_CROSS_RIG_REGISTRATION:
            raise ValueError('cross-rig alignment requires directed cross-rig registration')
        _bind_registration(proof,source,target,source_row,target_row)
        _,_,_,evidence=_agree_with_survey(
            x,y,fx,fy,rotation,shift,proof=proof,tolerance_m=tolerance_m)
        matrix=np.eye(4)
        matrix[:3,:3],matrix[:3,3]=rotation,shift
        if _revision(db)!=stamp:
            raise ValueError('catalog changed during alignment; retry')
        # Return the surveyed transform measured without either holdout.
        return CrossRigAlignment(source,a,da,target,b,db_hash,cb,
                                 tuple(map(tuple,matrix.tolist())),*evidence[1:],
                                 ca,registration_sha256,survey_pairs,survey_error)
    if ca!=cb or a==b:
        raise ValueError('alignment requires distinct frames under the same calibration')
    evidence=_estimate(x,y,fx,fy,tolerance_m)
    if _revision(db)!=stamp:
        raise ValueError('catalog changed during alignment; retry')
    return SessionAlignment(source,a,da,target,b,db_hash,ca,*evidence)


def aligned_map_view(catalog,source,target,*,expected_source_snapshot,expected_target_snapshot,
                     tolerance_m=.05,duplicate_tolerance_m=.02):
    """Build an inert, two-session view only; neither relocalize nor change map state.

    Transform source-only coordinates into the verified target frame. Preserve
    target geometry exactly, merging metadata only for a mutually unique
    descriptor match independently consistent with the measured transform.
    """
    expected=(expected_source_snapshot,expected_target_snapshot)
    if not all(type(value) is str and re.fullmatch('[0-9a-f]{64}',value) for value in expected):
        raise ValueError('explicit source and target snapshot digests required')
    if (type(duplicate_tolerance_m) not in (int,float) or type(tolerance_m) not in (int,float)
            or not .001<=duplicate_tolerance_m<=min(.04,tolerance_m)):
        raise ValueError('invalid duplicate tolerance for aligned map view')
    alignment=align_sessions(catalog,source,target,tolerance_m=tolerance_m)
    if (alignment.source_snapshot,alignment.target_snapshot)!=expected:
        raise ValueError('source or target snapshot changed since alignment was inspected')
    db=catalog.db
    db.execute('BEGIN')
    try:
        current=_revision(db)
        source_frame,source_calibration,source_hash,x,fx=_snapshot(db,alignment.source_session)
        target_frame,target_calibration,target_hash,y,fy=_snapshot(db,alignment.target_session)
    finally:
        db.rollback()
    if (source_hash,target_hash)!=expected or (source_frame,target_frame)!=(
            alignment.source_frame,alignment.target_frame) or source_calibration!=target_calibration:
        raise ValueError('source or target snapshot changed during aligned view preparation')

    matrix=np.asarray(alignment.target_from_source)
    transformed=x@matrix[:3,:3].T+matrix[:3,3]
    if not np.isfinite(transformed).all() or np.abs(transformed).max()>1e7:
        raise ValueError('transformed view exceeds supported metric bounds')
    pairs,aliases=unique_matching(fx,fy,symmetric_aliases=True)
    if aliases or len(pairs)!=alignment.matches:
        raise AmbiguousSubmap('ambiguous landmark descriptors cannot define a merged map view')
    source_indices,target_indices=np.asarray(pairs).T
    residual=np.linalg.norm(transformed[source_indices]-y[target_indices],axis=1)
    if not np.isfinite(residual).all() or np.any(residual>duplicate_tolerance_m):
        raise NoFeatureMatch('conflicting corresponding landmarks; no merged view emitted')

    source_index_by_target={int(j):int(i) for i,j in pairs}
    matched_source=set(source_index_by_target.values())
    points=[dict(id='target:'+str(i),xyz=xyz.tolist(),target_index=i,
                 source_index=source_index_by_target.get(i)) for i,xyz in enumerate(y)]
    points.extend(dict(id='source:'+str(i),xyz=xyz.tolist(),target_index=None,source_index=i)
                  for i,xyz in enumerate(transformed) if i not in matched_source)
    if _revision(db)!=current:
        raise ValueError('catalog changed during aligned view; retry')
    return dict(schema='aerospatial.aligned-map-view/1',frame_id=target_frame,source_frame_id=source_frame,
                source_session=alignment.source_session,target_session=alignment.target_session,
                calibration=alignment.calibration,source_snapshot=source_hash,target_snapshot=target_hash,
                target_from_source=alignment.target_from_source,holdout_pairs=alignment.holdout_pairs,
                holdout_inliers=alignment.holdout_inliers,holdout_rms_m=alignment.holdout_rms_m,
                duplicate_pairs=len(pairs),maximum_duplicate_error_m=float(residual.max()),
                tracking_authorized=False,points=points)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('catalog',type=Path)
    parser.add_argument('--source',required=True)
    parser.add_argument('--target',required=True)
    parser.add_argument('--tolerance-m',type=float,default=.05)
    parser.add_argument('--aligned-view',action='store_true',help='print inert verified map view instead of transform')
    parser.add_argument('--registration',type=Path)
    parser.add_argument('--registration-sha256')
    parser.add_argument('--source-snapshot')
    parser.add_argument('--target-snapshot')
    parser.add_argument('--duplicate-tolerance-m',type=float,default=.02)
    args=parser.parse_args()
    if args.aligned_view and (args.registration is not None or args.registration_sha256 is not None):
        parser.error('use the independently registered merge for a cross-rig union')
    if not args.aligned_view and (args.source_snapshot is not None or args.target_snapshot is not None):
        parser.error('snapshot arguments require --aligned-view')
    try:
        with SubmapCatalog(args.catalog,read_only=True) as catalog:
            if args.aligned_view:
                result=aligned_map_view(catalog,args.source,args.target,
                                        expected_source_snapshot=args.source_snapshot,
                                        expected_target_snapshot=args.target_snapshot,
                                        tolerance_m=args.tolerance_m,duplicate_tolerance_m=args.duplicate_tolerance_m)
            else:
                result=asdict(align_sessions(catalog,args.source,args.target,tolerance_m=args.tolerance_m,
                                             registration=args.registration,
                                             registration_sha256=args.registration_sha256))
        print(json.dumps(result,allow_nan=False))
    except (ValueError,OSError,sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    main()
