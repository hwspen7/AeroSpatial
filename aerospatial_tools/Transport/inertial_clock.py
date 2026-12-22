"""Validate independently enrolled inertial time before a sensor-fusion commit."""
from hashlib import sha256
import json
import re

import numpy as np


FUSION_CLOCK_BUDGET_NS=2_000_000
MAX_CLOCK=(1 << 63)-1
_SCALE=1_000_000_000
_MAX_DRIFT_PPB=500_000
_FIELDS={'source_clock','calibration_revision','source_anchor_ns','host_anchor_ns','drift_ppb',
         'drift_uncertainty_ppb','anchor_uncertainty_ns','source_first_ns','source_last_ns','holdout'}


def _integer(value, low=1, high=MAX_CLOCK):
    if type(value) is not int or not low<=value<=high:
        raise ValueError('invalid IMU clock calibration numeric value')
    return value


def _name(value):
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,96}',value):
        raise ValueError('invalid IMU source clock or calibration revision')
    return value


def _ceil(value, divisor):
    return (value+divisor-1)//divisor


def _mapping(clock, sample, source_error):
    difference=sample-clock['source_anchor_ns']
    adjustment=(abs(difference*clock['drift_ppb'])+_SCALE//2)//_SCALE
    if difference*clock['drift_ppb']<0:
        adjustment=-adjustment
    host=clock['host_anchor_ns']+difference+adjustment
    uncertainty=(clock['anchor_uncertainty_ns']+
                 _ceil(abs(difference)*clock['drift_uncertainty_ppb'],_SCALE)+
                 _ceil(source_error*(_SCALE+abs(clock['drift_ppb'])),_SCALE)+1)
    if host-uncertainty<=0 or host+uncertainty>MAX_CLOCK:
        raise ValueError('IMU clock mapping exceeds host nanosecond range')
    return host,uncertainty


def prepare_inertial_clock(clock, excluded):
    if not isinstance(clock,dict) or set(clock)!=_FIELDS:
        raise ValueError('missing IMU calibration enrollment or invalid calibration fields')
    source=_name(clock['source_clock'])
    _name(clock['calibration_revision'])
    if source in excluded or source=='host-monotonic':
        raise ValueError('IMU source clock must be independent of camera and host clocks')
    first,last=_integer(clock['source_first_ns']),_integer(clock['source_last_ns'])
    anchor=_integer(clock['source_anchor_ns'])
    _integer(clock['host_anchor_ns'])
    _integer(clock['drift_ppb'],-_MAX_DRIFT_PPB,_MAX_DRIFT_PPB)
    _integer(clock['drift_uncertainty_ppb'],0,_MAX_DRIFT_PPB)
    _integer(clock['anchor_uncertainty_ns'],0,FUSION_CLOCK_BUDGET_NS)
    holdout=clock['holdout']
    if not isinstance(holdout,dict) or set(holdout)!={'source_ns','host_ns','uncertainty_ns'}:
        raise ValueError('missing independent IMU calibration holdout')
    held_source=_integer(holdout['source_ns'])
    held_host=_integer(holdout['host_ns'])
    held_error=_integer(holdout['uncertainty_ns'],0,FUSION_CLOCK_BUDGET_NS)
    if not first<anchor<last or not first<held_source<last or held_source==anchor:
        raise ValueError('IMU calibration holdout must be distinct and inside its validity window')
    _mapping(clock,first,0)
    _mapping(clock,last,0)
    center,error=_mapping(clock,held_source,0)
    if error+held_error>FUSION_CLOCK_BUDGET_NS or abs(center-held_host)>error+held_error:
        raise ValueError('independent IMU calibration holdout contradicts the timing budget')
    return clock


def inertial_identity(clock):
    payload=json.dumps(clock,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')
    return dict(source_clock=clock['source_clock'],calibration_revision=clock['calibration_revision'],
                calibration_sha256=sha256(payload).hexdigest())


def check_restored_inertial_clock(clock, receipt):
    if not isinstance(receipt,dict) or any(receipt.get(key)!=value for key,value in inertial_identity(clock).items()):
        raise ValueError('checkpoint IMU calibration revision or enrolled clock changed')


def verify_inertial_batch(clock, proof, data, anchor, frames):
    stamped=proof.get('inertial_clock')
    if (not isinstance(stamped,dict) or set(stamped)!={'source_clock','calibration_revision'}
            or not {'imu_source_ns','imu_uncertainty_ns'}.issubset(data.files)):
        raise ValueError('missing IMU source clock, calibration revision or sample timing proof')
    if stamped['source_clock']!=clock['source_clock']:
        raise ValueError('IMU source clock is not enrolled')
    if stamped['calibration_revision']!=clock['calibration_revision']:
        raise ValueError('IMU calibration revision is not enrolled')
    raw=np.asarray(data['imu_source_ns'])
    claimed=np.asarray(data['imu_ns'])
    errors=np.asarray(data['imu_uncertainty_ns'])
    if (raw.ndim!=1 or not 2<=len(raw)<=200_000
            or any(array.shape!=raw.shape or array.dtype.kind not in 'iu' for array in (raw,claimed,errors))):
        raise ValueError('invalid IMU clock sample arrays')
    cameras=[anchor,*frames]
    cameras.extend(frame.stereo for frame in tuple(cameras) if frame.stereo is not None)
    left=min(int(f.exposure_ns)-int(f.uncertainty_ns) for f in cameras)
    right=max(int(f.exposure_ns)+int(f.uncertainty_ns) for f in cameras)
    camera_bound=max(int(f.uncertainty_ns) for f in cameras)
    mapped=[]
    first_upper=last_lower=maximum=previous_source=previous_upper=None
    for source,estimate,uncertainty in zip(raw,claimed,errors):
        source,estimate,uncertainty=int(source),int(estimate),int(uncertainty)
        if (not clock['source_first_ns']<=source<=clock['source_last_ns']
                or previous_source is not None and source<=previous_source):
            raise ValueError('IMU source samples regress or exceed calibration validity')
        if not 0<=uncertainty<=FUSION_CLOCK_BUDGET_NS:
            raise ValueError('IMU sample uncertainty exceeds budget')
        host,error=_mapping(clock,source,uncertainty)
        combined=error+camera_bound
        if combined>FUSION_CLOCK_BUDGET_NS:
            raise ValueError('combined camera and IMU uncertainty exceeds fusion timing budget')
        if estimate!=host:
            raise ValueError('archive IMU mapped timestamps contradict independently enrolled calibration')
        if previous_upper is not None and host-error<=previous_upper:
            raise ValueError('IMU timing uncertainty makes sample order ambiguous')
        previous_source,previous_upper=source,host+error
        first_upper=previous_upper if first_upper is None else first_upper
        last_lower=host-error
        maximum=combined if maximum is None else max(maximum,combined)
        mapped.append(host)
    if first_upper>left or last_lower<right:
        raise ValueError('IMU timing proof does not bracket camera exposures with uncertainty')
    summary=dict(**inertial_identity(clock),first_mapped_ns=str(mapped[0]),last_mapped_ns=str(mapped[-1]),
                 maximum_alignment_uncertainty_ns=maximum,samples=len(mapped))
    return np.asarray(mapped,dtype=np.int64),summary
