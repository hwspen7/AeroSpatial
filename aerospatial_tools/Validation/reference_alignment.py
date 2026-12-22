"""Fit independent surveyed controls and verify withheld spatial and clock observations."""

from hashlib import sha256
import json
import math
from pathlib import Path
import re

MAX_CALIBRATION_BYTES=512*1024
MAX_PAIR_SKEW_NS=5_000_000
_CONTROL_LIMIT_M=.03


def _string(value):
    return type(value) is str and re.fullmatch(r'[A-Za-z0-9_.-]{1,96}',value) is not None


def _stamp(value):
    if (type(value) is not str or re.fullmatch(r'[1-9][0-9]{0,18}',value) is None
            or int(value)>=2**63):
        raise ValueError('invalid calibrated clock timestamp')
    return int(value)


def _uncertainty(value):
    if type(value) is not int or not 0<value<=2_000_000:
        raise ValueError('invalid calibrated clock uncertainty')
    return value


def _object(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError('duplicate alignment field')
        result[key]=value
    return result


def _nonfinite(_):
    raise ValueError('nonfinite alignment field')


def _decode(payload):
    try:
        return json.loads(payload,object_pairs_hook=_object,parse_constant=_nonfinite)
    except RecursionError as exc:
        raise ValueError('alignment document exceeds nesting bound') from exc


def _read_calibration(path):
    with Path(path).open('rb') as file:
        content=file.read(MAX_CALIBRATION_BYTES+1)
    if len(content)>MAX_CALIBRATION_BYTES:
        raise ValueError('alignment calibration exceeds byte limit')
    return content


def _vectors(rows):
    result=[]
    for row in rows:
        if not isinstance(row,dict) or not _string(row.get('id')):
            raise ValueError('invalid surveyed marker identifier')
        coords=[]
        for key in ('reference_xyz','map_xyz'):
            value=row.get(key)
            if (not isinstance(value,list) or len(value)!=3 or any(type(v) not in (float,int)
                    or not -1e7<=v<=1e7 or not math.isfinite(v) for v in value)):
                raise ValueError('invalid surveyed coordinates in meters')
            coords.append(tuple(value))
        result.append((row['id'],*coords))
    return result


def _space(calibration):
    import numpy as np

    fit=calibration.get('fit_controls')
    holdout=calibration.get('held_out_controls')
    if not isinstance(fit,list) or not 4<=len(fit)<=256 or not isinstance(holdout,list) or not 3<=len(holdout)<=256:
        raise ValueError('at least four fit and three held-out surveyed controls are required')
    fit,holdout=_vectors(fit),_vectors(holdout)
    combined=fit+holdout
    if any(len({v[col] for v in combined})!=len(combined) for col in range(3)):
        raise ValueError('fit and validation markers must be unique and disjoint')
    source,target=(np.array([row[i] for row in fit],dtype=float) for i in (1,2))
    s0,t0=source.mean(axis=0),target.mean(axis=0)
    s,t=source-s0,target-t0
    if min(np.linalg.svd(s,compute_uv=False)[-1],np.linalg.svd(t,compute_uv=False)[-1])<.01:
        raise ValueError('surveyed fit controls must span three dimensions')
    u,_,vh=np.linalg.svd(s.T@t)
    rotation=u@vh
    if np.linalg.det(rotation)<=0:
        raise ValueError('surveyed controls require an inconsistent reflection')
    offset=t0-s0@rotation
    fit_errors=np.linalg.norm(source@rotation+offset-target,axis=1)
    h_s,h_t=(np.array([row[i] for row in holdout],dtype=float) for i in (1,2))
    if min(np.linalg.svd(h_s-h_s.mean(axis=0),compute_uv=False)[1],
           np.linalg.svd(h_t-h_t.mean(axis=0),compute_uv=False)[1])<.01:
        raise ValueError('spatial holdout controls must span a plane')
    validation_errors=np.sort(np.linalg.norm(h_s@rotation+offset-h_t,axis=1))
    if max(fit_errors.max(),validation_errors[-1])>_CONTROL_LIMIT_M:
        raise ValueError('spatial holdout or fit residual exceeds three centimeters')
    summary=dict(fit_count=len(fit),held_out_count=len(holdout),fit_max_error_m=float(fit_errors.max()),
                 held_out_p95_m=float(validation_errors[math.ceil(.95*len(holdout))-1]))
    return lambda points:(np.array(points)@rotation+offset).tolist(),summary


def _clock(calibration,reference):
    def point(row):
        if not isinstance(row,dict):
            raise ValueError('clock calibration point must be an object')
        return _stamp(row.get('reference_ns')),_stamp(row.get('target_ns')),_uncertainty(row.get('uncertainty_ns'))

    anchors,holdouts=calibration.get('clock_anchors'),calibration.get('clock_holdout')
    drift=calibration.get('drift_bound_ppm')
    if (not isinstance(anchors,list) or len(anchors)!=2 or not isinstance(holdouts,list)
            or not 3<=len(holdouts)<=64 or type(drift) is not int or not 0<=drift<=500):
        raise ValueError('two clock anchors and at least three independent clock holdouts are required')
    a,b=map(point,anchors)
    span,host_span=b[0]-a[0],b[1]-a[1]
    if not 0<span<=3_600_000_000_000 or not 0<host_span or abs(host_span-span)*1_000_000>500*span:
        raise ValueError('invalid calibrated clock span or rate')
    instrument=_uncertainty(reference.get('clock_uncertainty_ns'))
    device=_uncertainty(calibration.get('target_clock_uncertainty_ns'))

    def project(raw):
        x=raw-a[0]
        if not 0<=x<=span:
            raise ValueError('reference clock extrapolation is forbidden')
        q,r=divmod(x*host_span,span)
        bound=max(a[2],b[2])+(min(x,span-x)*drift+999_999)//1_000_000+1
        return a[1]+q+int(2*r>=span),bound

    worst=0
    previous_source,previous_target=a[:2]
    for raw,target,sigma in map(point,holdouts):
        if not previous_source<raw<b[0] or not previous_target<target<b[1]:
            raise ValueError('distinct clock holdout points must be ordered and inside anchors')
        center,bound=project(raw)
        residual=abs(center-target)
        if residual>bound+sigma:
            raise ValueError('clock holdout contradicts calibrated error bound')
        worst=max(worst,residual)
        previous_source,previous_target=raw,target

    def convert(stamps):
        epochs,proof=zip(*(project(x) for x in stamps))
        combined=max(proof)+instrument+device
        if combined>MAX_PAIR_SKEW_NS:
            raise ValueError('combined clock uncertainty exceeds the five millisecond limit')
        return epochs,combined

    return convert,worst


def review_independent(scene,reference,calibration,*,scene_digest,reference_digest,calibration_digest,
                       max_skew_ns=None,divergence_m=.1):
    from aerospatial_tools.trajectory_review import _trajectory, review

    if (not isinstance(calibration,dict)
            or calibration.get('schema')!='aerospatial.independent-trajectory-registration/1'
            or calibration.get('fit_source')!='surveyed-control-points'):
        raise ValueError('expected independent surveyed calibration manifest')
    if scene_digest!=calibration.get('map_sha256'):
        raise ValueError('map digest contradicts calibration')
    if reference_digest!=calibration.get('reference_sha256'):
        raise ValueError('reference digest contradicts calibration')
    source,stamps,points,_=_trajectory(reference)
    if reference.get('units')!='m' or calibration.get('units')!='m':
        raise ValueError('metric calibration in meters required')
    if (reference.get('role')!='independent-reference' or source!=calibration.get('reference_frame_id')
            or not _string(source) or not _string(calibration.get('target_frame_id'))):
        raise ValueError('independent reference frame identity mismatch')
    if (not _string(reference.get('capture_id')) or reference['capture_id']!=calibration.get('capture_id')
            or not _string(reference.get('clock_id')) or reference['clock_id']!=calibration.get('reference_clock')
            or not _string(calibration.get('target_clock')) or calibration['target_clock']==reference['clock_id']):
        raise ValueError('capture identity or calibrated clock identity mismatch')
    producer_ids=[reference.get('producer_id'),calibration.get('estimate_producer_id'),calibration.get('survey_producer_id')]
    if not all(map(_string,producer_ids)) or len(set(producer_ids))!=len(producer_ids):
        raise ValueError('distinct independent reference, estimator and survey producers are required')

    rigid,space=_space(calibration)
    map_clock,worst_clock_error=_clock(calibration,reference)
    mapped,combined=map_clock(stamps)
    target=calibration['target_frame_id']
    target_points=rigid(points)
    radius=MAX_PAIR_SKEW_NS-combined
    if max_skew_ns is not None:
        if type(max_skew_ns) is not int or not 0<=max_skew_ns<=radius:
            raise ValueError('requested skew and uncertainty exceed calibrated timing limit')
        radius=max_skew_ns
    result=review(dict(metric=True,shared_frame_id=target,trajectory=scene['trajectory']),
                  dict(metric=True,shared_frame_id=target,trajectory=[
                      dict(time=str(t),xyz=p) for t,p in zip(mapped,target_points)]),
                  max_skew_ns=radius,divergence_m=divergence_m)
    result['map_export_sha256']=scene_digest
    result['registration']=dict(space,registration_sha256=calibration_digest,reference_sha256=reference_digest,
        hardware_attested=False,max_clock_holdout_error_ns=worst_clock_error,clock_uncertainty_ns=combined)
    return result


def review_registered_export(scene_path,reference_path,calibration_path,**options):
    from aerospatial_tools.trajectory_review import _read_bytes, _map_document

    raw_map=_read_bytes(Path(scene_path))
    raw_ref=_read_bytes(Path(reference_path))
    raw_cal=_read_calibration(calibration_path)
    digests=[sha256(x).hexdigest() for x in (raw_map,raw_ref,raw_cal)]
    return review_independent(_map_document(_decode(raw_map)),_decode(raw_ref),_decode(raw_cal),
                              scene_digest=digests[0],reference_digest=digests[1],calibration_digest=digests[2],
                              **options)
