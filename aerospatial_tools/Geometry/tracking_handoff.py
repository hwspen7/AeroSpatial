"""Verify independently measured passive tracking state before durable transition."""
from copy import copy
from hashlib import sha256
from hmac import compare_digest
import json
from pathlib import Path
import re
import os
import stat
from time import perf_counter_ns

import numpy as np

from aerospatial_tools.submap_catalog import _identity
from aerospatial_tools.visual_inertial import _transform, _vector


_FIELDS={'schema','units','clock_domain','calibration','session_id','frame_id','catalog_snapshot',
         'anchor_token','gravity_map_m_s2','velocity_map_m_s','body_imu_bias','references'}
_CONTEXT={'session_id','frame_id','catalog_snapshot','independent_state_sha256'}
_GRAVITY=np.array([0.,0.,-9.80665])
_MAX_STATE_EVIDENCE=32768


def _digest(value):
    if type(value) is not str or re.fullmatch('[0-9a-f]{64}',value) is None:
        raise ValueError('exact tracking handoff digest required')
    return value


def checked_tracking_context(context,current_frame):
    if type(context) is not dict or context.keys()!=_CONTEXT:
        raise ValueError('invalid tracking context')
    _identity(context['session_id'])
    frame=_identity(context['frame_id'])
    if frame!=current_frame or frame=='first-sensor-meters':
        raise ValueError('tracking context contradicts frame identity')
    for key in ('catalog_snapshot','independent_state_sha256'):
        _digest(context[key])
    return context


def _object(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError('duplicate independent tracking state key')
        result[key]=value
    return result


def _numbers(value):
    # Do not silently re-interpret string or Boolean coordinate values.
    if type(value) is list:
        return all(_numbers(element) for element in value)
    return type(value) in (float,int) and -1e7<=value<=1e7


def _matches_pose(left,right):
    angle=float(np.trace(left[:3,:3].T@right[:3,:3]))
    return angle>=1+2*np.cos(np.deg2rad(2)) and np.linalg.norm(left[:3,3]-right[:3,3])<=.025


def prepare_tracking_handoff(estimator,proposal,accepted,directory,filename,expected_digest):
    """Return a candidate only; caller owns the single-writer durable transition."""
    _digest(expected_digest)
    if (type(filename) is not str or re.fullmatch(r'[A-Za-z0-9_.-]{1,96}\.json',filename) is None):
        raise ValueError('expected an independent tracking state JSON filename')
    path=Path(directory)/filename
    if path.is_symlink():
        raise ValueError('tracking handoff evidence must be a local regular file')
    flags=os.O_RDONLY|getattr(os,'O_NONBLOCK',0)|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_BINARY',0)
    with os.fdopen(os.open(path,flags),'rb') as reader:
        info=os.fstat(reader.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=_MAX_STATE_EVIDENCE:
            raise ValueError('invalid independent state evidence size or type')
        raw=reader.read(_MAX_STATE_EVIDENCE+1)
    if len(raw)>_MAX_STATE_EVIDENCE or not compare_digest(sha256(raw).hexdigest(),expected_digest):
        raise ValueError('independent state digest mismatch')
    try:
        proof=json.loads(raw,object_pairs_hook=_object)
    except (ValueError,RecursionError) as exc:
        raise ValueError('invalid independent state evidence JSON') from exc
    if (type(proof) is not dict or proof.keys()!=_FIELDS or proof['schema']!='aerospatial.independent-tracking-state/1'
            or proof['units']!='meters-seconds-radians' or proof['clock_domain']!='host-monotonic'):
        raise ValueError('invalid independent state evidence contract')
    for key in ('calibration','session_id','frame_id','catalog_snapshot','anchor_token'):
        if proof[key]!=proposal[key]:
            raise ValueError('survey state is stale or bound to another anchor/frame')
    if accepted.get('frame')==proposal['frame_id']:
        raise ValueError('tracking already uses this target frame')
    exposures,poses=accepted.get('exposure_ns'),accepted.get('pose_matrices')
    refs=proof['references']
    if (not isinstance(exposures,list) or not isinstance(poses,list) or len(exposures)!=len(poses)
            or not isinstance(refs,list) or not 2<=len(refs)<=len(exposures)<=5
            or len(set(exposures))!=len(exposures)):
        raise ValueError('independent held-out exposures and accepted tracking batch required')
    if exposures[-1]!=proposal['anchor_exposure_ns'] or int(exposures[-1])!=estimator._anchor.exposure_ns:
        raise ValueError('independent state covers a stale camera batch')
    map_from_first=_transform(proposal['map_from_first_sensor'])
    map_from_enu=map_from_first@estimator._first_from_enu
    positions=[]
    last=-1
    for ref in refs:
        if (type(ref) is not dict or ref.keys()!={'exposure_ns','body_to_map'}
                or type(ref['exposure_ns']) is not str or ref['exposure_ns'] not in exposures
                or not _numbers(ref['body_to_map'])):
            raise ValueError('invalid independent held-out pose sample')
        stamp=int(ref['exposure_ns'])
        if stamp<=last:
            raise ValueError('independent held-out samples must be unique and ordered')
        last=stamp
        independent=_transform(ref['body_to_map'])
        # Only the final exposure has the retained independently calibrated
        # extrinsic. For other times require the batch's exact extrinsics.
        index=exposures.index(ref['exposure_ns'])
        extrinsics=accepted.get('handoff_body_from_camera')
        if type(extrinsics) is not list or len(extrinsics)!=len(poses):
            raise ValueError('independent state requires accepted per-exposure rig calibration')
        camera_to_body=_transform(extrinsics[index])
        if stamp==estimator._anchor.exposure_ns and not np.array_equal(camera_to_body,estimator._anchor.body_from_camera):
            raise ValueError('retained rig calibration contradicts accepted tracking')
        expected=map_from_first@_transform(poses[index])@np.linalg.inv(camera_to_body)
        if not _matches_pose(independent,expected):
            raise ValueError('independent held-out pose contradicts accepted trajectory')
        positions.append(independent[:3,3])
    if last!=estimator._anchor.exposure_ns or np.ptp(positions,axis=0).max()<.02:
        raise ValueError('independent state requires current and separately displaced held-out poses')
    if not _matches_pose(independent,map_from_enu@estimator._body):
        raise ValueError('independent body pose contradicts current anchor')
    fields=[proof[k] for k in ('gravity_map_m_s2','velocity_map_m_s','body_imu_bias')]
    if not all(_numbers(value) for value in fields):
        raise ValueError('independent state coordinates must be finite numeric values')
    gravity,velocity,bias=(_vector(value,n) for value,n in zip(fields,(3,3,6)))
    if (np.linalg.norm(gravity-_GRAVITY)>.04
            or np.linalg.norm(map_from_enu[:3,:3]@_GRAVITY-gravity)>.04):
        raise ValueError('independent gravity conflicts with inertial support in this target frame')
    if np.linalg.norm(velocity-map_from_enu[:3,:3]@estimator._velocity)>.15:
        raise ValueError('independent velocity contradicts current trajectory')
    if (np.linalg.norm(bias[:3]-estimator._bias[:3])>.08
            or np.linalg.norm(bias[3:]-estimator._bias[3:])>.01):
        raise ValueError('independent finite IMU biases contradict sensor calibration')
    expiry=int(proposal['expires_monotonic_ns'])
    if perf_counter_ns()>expiry:
        raise ValueError('independent tracking state expired')
    context=dict(session_id=proposal['session_id'],frame_id=proposal['frame_id'],
                 catalog_snapshot=proposal['catalog_snapshot'],independent_state_sha256=expected_digest)
    checked_tracking_context(context,proposal['frame_id'])
    trial=copy(estimator)
    trial._body=independent
    trial._velocity=velocity
    trial._bias=bias
    trial._first_from_enu=np.eye(4)
    return trial,context,expiry
