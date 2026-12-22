#!/usr/bin/env python3
"""Cold-start passive stereo/IMU qualification against pinned full public sequences."""
import argparse
from copy import copy
import csv
from dataclasses import dataclass, replace
from hashlib import sha256
from io import TextIOWrapper
import json
from pathlib import Path
import stat
import sys
from zipfile import BadZipFile, ZipFile

import cv2
import numpy as np
from scipy.spatial.transform import Rotation, Slerp

from aerospatial_tools.camera_replay import spatial_reserve_tracks, tracks
from aerospatial_tools.incremental_vio import CalibratedFrame, IncrementalVIO, StereoObservation
from aerospatial_tools.stereo_depth import feature_depth
from aerospatial_tools.tracking_status import VisualTrackingLost
from aerospatial_tools.Validation.sequence_truth import initialize, initialize_moving, score_trajectory

@dataclass(frozen=True)
class SourceContract:
    label: str
    archive_bytes: int
    digest: str
    optical_reference: bool
    right_only: tuple[int, ...] = ()


LEGACY = SourceContract('Vicon Room 1 01 easy', 1_149_702_102,
    'a920fe5b5e69a6ad19b32f1cfaf90ac2f59d45dfd1ca18cc9722e07684ba45fa', False)
COMPLETE = SourceContract('Vicon Room 1 02 medium', 668_079_368,
    '0cf5d44baf7aac5d6d705dfb6c5abdd097139bc95aa252dc0c00c66d479ebfc2', True,
    (1403715609412143104,))
SOURCES = {contract.archive_bytes: contract for contract in (LEGACY, COMPLETE)}
PREFIX='mav0/'
REFERENCE_GAP_NS=20_000_000


def verify_archive(stream):
    before=Path(stream.name).stat()
    contract=SOURCES.get(before.st_size)
    if not stat.S_ISREG(before.st_mode) or contract is None:
        raise ValueError('expected the exact pinned full public sequence archive size')
    h=sha256()
    for block in iter(lambda:stream.read(1024*1024),b''):
        h.update(block)
    after=Path(stream.name).stat()
    if h.hexdigest()!=contract.digest or (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):
        raise ValueError('public sequence archive digest mismatch')
    stream.seek(0)
    return contract


def stereo_frontier(left,right,*,allowed_right_only=()):
    """Every original primary exposure must have its exact stereo partner."""
    for camera in (left,right):
        if any(names!=[str(ts)+'.png'] for ts,names in camera):
            raise ValueError('invalid published stereo image paths')
    left_stamps=np.array([ts for ts,_ in left],np.int64)
    right_names={ts:names[0] for ts,names in right}
    if len(set(left_stamps))!=len(left) or len(right_names)!=len(right):
        raise ValueError('duplicate published stereo exposures')
    if any(ts not in right_names for ts,_ in left):
        raise ValueError('published stereo input lacks an exact primary partner')
    extras=tuple(sorted(right_names.keys()-set(left_stamps)))
    if extras!=allowed_right_only or any(ts<=left[-1][0] for ts in extras):
        raise ValueError('unexpected unmatched right exposure in public sequence')
    return left_stamps,[(name[0],right_names[ts]) for ts,name in left],extras


def optical_camera_transform(body_from_marker,body_from_camera):
    """Only repair decimal rounding of the publisher's fixed calibrated axes."""
    marker=np.asarray(body_from_marker,dtype=float).copy()
    if (marker.shape!=(4,4) or not np.isfinite(marker).all()
            or not np.array_equal(marker[3],[0,0,0,1])):
        raise ValueError('invalid optical marker extrinsic')
    u,_,vt=np.linalg.svd(marker[:3,:3])
    closest=u@vt
    if (np.linalg.det(closest)<0 or np.linalg.norm(closest-marker[:3,:3],ord='fro')>2e-5):
        raise ValueError('published optical extrinsic is not a proper rotation')
    marker[:3,:3]=closest
    return np.linalg.inv(marker)@body_from_camera


def rows(archive,name, *, limit=200_000):
    info=archive.getinfo(PREFIX+name)
    if info.file_size>64*1024*1024:
        raise ValueError('public sequence CSV exceeds bounded reader')
    result=[]
    with archive.open(info) as stream:
        for row in csv.reader(TextIOWrapper(stream,encoding='ascii')):
            if not row or row[0].startswith('#'):
                continue
            if len(result)==limit:
                raise ValueError('public sequence CSV row limit exceeded')
            timestamp=int(row[0])
            if not 0<timestamp<=np.iinfo(np.int64).max or result and timestamp<=result[-1][0]:
                raise ValueError('public sequence timestamps are not strictly increasing')
            result.append((timestamp,row[1:]))
    if not result:
        raise ValueError('public sequence CSV is empty')
    return result


def sensor(archive,name):
    import yaml
    info=archive.getinfo(PREFIX+name+'/sensor.yaml')
    if not 0<info.file_size<=65536:
        raise ValueError('public sensor calibration exceeds size limit')
    return yaml.safe_load(archive.read(info))


def calibrate(archive):
    camera=[]
    for index in (0,1):
        raw=sensor(archive,f'cam{index}')
        if (raw.get('camera_model'),raw.get('distortion_model'))!=('pinhole','radial-tangential'):
            raise ValueError('unsupported public stereo calibration')
        fx,fy,cx,cy=raw['intrinsics']
        k=np.array([[fx,0.,cx],[0.,fy,cy],[0.,0.,1.]])
        camera.append((k,np.array(raw['distortion_coefficients']),np.array(raw['T_BS']['data']).reshape(4,4),
                       tuple(raw['resolution'])))
    k,d,left,size=camera[0]
    k2,d2,right,size2=camera[1]
    if size!=size2 or not np.allclose(np.array(sensor(archive,'imu0')['T_BS']['data']).reshape(4,4),
                                     np.eye(4),atol=1e-6,rtol=0):
        raise ValueError('public sequence rigid body calibration differs')
    baseline_matrix=np.linalg.inv(right)@left
    lrect,rrect,lk,rk,*_=cv2.stereoRectify(k,d.reshape(1,-1),k2,d2.reshape(1,-1),size,baseline_matrix[:3,:3].copy(),
               baseline_matrix[:3,3].copy().reshape(3,1),flags=cv2.CALIB_ZERO_DISPARITY,alpha=0)
    maps=[cv2.initUndistortRectifyMap(ik,idist,rot,projection,size,cv2.CV_32FC1)
          for ik,idist,rot,projection in [(k,d,lrect,lk),(k2,d2,rrect,rk)]]
    baseline=-rk[0,3]/rk[0,0]
    if not .005<=baseline<=2:
        raise ValueError('invalid public stereo baseline')
    rect=np.eye(4)
    rect[:3,:3]=lrect.T
    return [lk[0,0],lk[1,1],lk[0,2],lk[1,2]],left@rect,maps,baseline,size


def frame_reader(archive,exposures,names,extrinsics,maps,size):
    def get(index):
        exposure=int(exposures[index])
        images=[]
        for camera,filename in enumerate(names[index]):
            info=archive.getinfo(f'{PREFIX}cam{camera}/data/{filename}')
            if not 0<info.file_size<=1024*1024:
                raise ValueError('bounded public stereo image limit exceeded')
            raw=cv2.imdecode(np.frombuffer(archive.read(info),np.uint8),cv2.IMREAD_GRAYSCALE)
            if raw is None or raw.shape!=(size[1],size[0]):
                raise ValueError('invalid public stereo image')
            images.append(cv2.remap(raw,*maps[camera],cv2.INTER_LINEAR))
        return CalibratedFrame(exposure,exposure,200_000,images[0],extrinsics,None,
                               StereoObservation(images[1],exposure,200_000))
    return get


def startup_metric_correspondences(prior,current,fx,baseline):
    """Reuse the production stereo reserve without lowering bootstrap support."""
    for detector in (tracks,spatial_reserve_tracks):
        try:
            path=detector([prior.image,current.image])
        except VisualTrackingLost:
            continue
        if path.ndim!=3 or path.shape[0]!=2 or path.shape[1]<24:
            continue
        depth=feature_depth(prior.image,prior.stereo.right_image,path[0],fx=fx,baseline_m=baseline)
        valid=np.isfinite(depth)&(depth>=.05)&(depth<=30)
        if int(valid.sum())>=24:
            return path[0,valid],path[1,valid],depth[valid]
    raise ValueError('moving cold-start lacks metric stereo geometry')


def startup_relative_camera(prior,current,intrinsics,baseline):
    fx,fy,cx,cy=intrinsics
    k=np.array([[fx,0.,cx],[0.,fy,cy],[0.,0.,1.]])
    previous,following,depth=startup_metric_correspondences(prior,current,fx,baseline)
    rays=np.column_stack(((previous[:,0]-cx)/fx,(previous[:,1]-cy)/fy,np.ones(len(previous))))
    good,rvec,vector,inliers=cv2.solvePnPRansac(rays*depth[:,None],following,k,None,
            iterationsCount=100,reprojectionError=1.5,confidence=.99,flags=cv2.SOLVEPNP_EPNP)
    if not good or inliers is None or len(inliers)<24 or len(inliers)<.45*len(previous):
        raise ValueError('moving cold-start cannot validate metric stereo pose')
    inds=inliers.ravel()
    good,rvec,vector=cv2.solvePnP((rays*depth[:,None])[inds],following[inds],k,None,
                 rvec,vector,useExtrinsicGuess=True,flags=cv2.SOLVEPNP_ITERATIVE)
    if not good or np.linalg.norm(rvec)>.25 or np.linalg.norm(vector)>.35:
        raise ValueError('moving cold-start stereo geometry regressed between nearby frames')
    new_from_previous=np.eye(4)
    new_from_previous[:3,:3]=cv2.Rodrigues(rvec)[0]
    new_from_previous[:3,3]=vector.ravel()
    return new_from_previous


def visual_prefix(get, exposures, intrinsics, baseline, extrinsics):
    """Measure every bootstrap pose, retaining no more than two prior frames."""
    camera_from_body=np.linalg.inv(extrinsics)
    first_from_camera=[np.eye(4)]
    recent=[(0,get(0))]
    stop=np.searchsorted(exposures,exposures[0]+1_500_000_000,side='right')
    if not 12<=stop<=41:
        raise ValueError('moving cold-start lacks a bounded calibrated stereo prefix')
    for i in range(1,stop):
        current=get(i)
        rejection=None
        for j,prior in reversed(recent):
            # Two neighboring camera cells with bounded 20 Hz replay jitter;
            # a failed previous stereo anchor cannot falsify an exposure.
            if current.exposure_ns-prior.exposure_ns>120_000_000:
                continue
            try:
                current_from_prior=startup_relative_camera(prior,current,intrinsics,baseline)
            except ValueError as exc:
                rejection=exc
                continue
            first_from_camera.append(first_from_camera[j]@np.linalg.inv(current_from_prior))
            break
        else:
            raise ValueError(f'moving cold-start frame {i} has no bounded metric pose: {rejection}')
        recent.append((i,current))
        recent=recent[-2:]
    return np.array(first_from_camera)@camera_from_body


def negative_control(estimator,new,stamps,imu):
    """One rejected blank-frame trial and exact retry vs an unmodified copy."""
    control=copy(estimator)
    old=estimator._anchor
    old_pose=estimator._body.copy()
    old_velocity=estimator._velocity.copy()
    old_bias=estimator._bias.copy()
    blank=replace(new[0],image=np.zeros_like(new[0].image))
    try:
        estimator.advance([blank,*new[1:]],stamps,imu)
    except ValueError as exc:
        reason=str(exc)
    else:
        raise ValueError('blank tracking loss unexpectedly accepted')
    unchanged=(estimator._anchor is old and np.array_equal(estimator._body,old_pose)
               and np.array_equal(estimator._velocity,old_velocity) and np.array_equal(estimator._bias,old_bias))
    observed,_=estimator.advance(new,stamps,imu)
    expected,_=control.advance(new,stamps,imu)
    exact=np.array_equal(observed,expected)
    if not unchanged or not exact:
        raise ValueError('failed loss trial did not roll back to the exact healthy result')
    return observed,dict(passed=True,reason=reason,state_unchanged=unchanged,retry_exact=exact)


def estimate_with_anchor_recovery(attempt):
    """Select a single estimate before the independent reference is opened."""
    primary = attempt(preserve_metric_anchor=False)
    frontier, accepted = primary[:2]
    if len(accepted) == len(frontier) or primary[4] is not None or not primary[6]['passed']:
        return primary
    alternate = attempt(preserve_metric_anchor=True)
    alternate_frontier, alternate_accepted = alternate[:2]
    if (alternate[4] is None and alternate[6]['passed']
            and np.array_equal(frontier, alternate_frontier)
            and len(alternate_accepted) > len(accepted)
            and np.isin(accepted, alternate_accepted, assume_unique=True).all()):
        return alternate
    return primary


def estimate(archive,contract=LEGACY):
    """This function reads calibrated passive sensor data only; no reference argument."""
    left,right=(rows(archive,f'cam{i}/data.csv',limit=20_000) for i in (0,1))
    source_stamps,names,extras=stereo_frontier(left,right,allowed_right_only=contract.right_only)
    origin=int(source_stamps[0])-2_000_000_000
    exposures=source_stamps-origin
    imu_rows=rows(archive,'imu0/data.csv')
    imu_stamps=np.array([s-origin for s,_ in imu_rows],np.int64)
    if any(stamp<=imu_rows[-1][0] for stamp in extras):
        raise ValueError('unmatched publisher right exposure overlaps the inertial frontier')
    imu=np.array([v for _,v in imu_rows],float)[:,[3,4,5,0,1,2]]
    calibration=calibrate(archive)
    ext=calibration[1]
    get=frame_reader(archive,exposures,names,ext,calibration[2],calibration[4])
    def attempt(*, preserve_metric_anchor):
        cv2.setRNGSeed(0)
        result = estimate_calibrated(source_stamps, exposures, imu_stamps, imu, calibration, get,
                                     preserve_metric_anchor=preserve_metric_anchor)
        result[7]['metric_anchor_replay_used'] = preserve_metric_anchor
        return result
    return estimate_with_anchor_recovery(attempt)


def supported_batch_stops(begin, total, get, intrinsics, baseline):
    """Prefer the complete batch, but only commit a reusable metric anchor."""
    choices=[]
    for stop in range(min(begin+5,total),begin,-1):
        if stop<total:
            anchor,following=get(stop-1),get(stop)
            if following.exposure_ns-anchor.exposure_ns>120_000_000:
                continue
            try:
                startup_metric_correspondences(anchor,following,intrinsics[0],baseline)
            except ValueError:
                continue
        choices.append(stop)
    return choices


def estimate_calibrated(source_stamps,exposures,imu_stamps,imu,calibration,get,*,preserve_metric_anchor=False):
    ext=calibration[1]
    poses=[]
    accepted_indices=[]
    failures=[]
    startup_failure=None
    recovery=dict(passed=False,reason='no public frame successfully reached the loss control')
    startup=dict(mode='stationary inertial',failure=None)
    try:
        try:
            pose,vel,bias=initialize(imu_stamps,imu,int(exposures[0]))
        except ValueError as exc:
            startup=dict(mode='metric stereo/inertial motion',stationary_failure=str(exc))
            startup_poses=visual_prefix(get,exposures,calibration[0],calibration[3],ext)
            pose,vel,bias=initialize_moving(imu_stamps,imu,exposures[:len(startup_poses)],startup_poses)
        startup['accepted']=True
        first=get(0)
        worker=IncrementalVIO(calibration[0],first,pose,vel,bias,tracks,stereo_baseline_m=calibration[3])
        local_from_first=pose@ext
        poses.append(local_from_first)
        accepted_indices.append(0)
        preintegrate=imu.copy()
        preintegrate[1:]=(imu[1:]+imu[:-1])*.5

        def advance(stop,frames,*,control=False):
            nonlocal worker
            lo=max(0,np.searchsorted(imu_stamps, worker._anchor.exposure_ns,side='right')-1)
            hi=np.searchsorted(imu_stamps, exposures[stop-1],side='left')+1
            if control:
                trial=copy(worker)
                outcome=negative_control(trial,frames,imu_stamps[lo:hi],preintegrate[lo:hi])
                worker=trial
                return outcome
            return worker.advance(frames,imu_stamps[lo:hi],preintegrate[lo:hi])[0],None

        begin=1
        while begin<len(exposures):
            stop=min(begin+5,len(exposures))
            if preserve_metric_anchor:
                cache={}
                def cached(index):
                    if index not in cache:
                        cache[index]=get(index)
                    return cache[index]
                choices=supported_batch_stops(begin,len(exposures),cached,calibration[0],calibration[3])
                rejection=None
                for endpoint in choices:
                    frames=[cached(i) for i in range(begin,endpoint)]
                    try:
                        if int(exposures[endpoint-1])-worker._anchor.exposure_ns>2_000_000_000:
                            raise ValueError('gap exceeds bounded inertial anchor')
                        observed,probe=advance(endpoint,frames,control=not recovery['passed'])
                    except ValueError as exc:
                        rejection=exc
                        continue
                    if probe is not None:
                        recovery=probe
                    poses.extend(local_from_first@observed)
                    accepted_indices.extend(range(begin,endpoint))
                    begin=endpoint
                    break
                else:
                    # Expose every unavailable frame; never interpolate a pose.
                    failures.append((begin,str(rejection or 'no independently supported batch endpoint')))
                    begin+=1
                continue
            frames=[get(i) for i in range(begin,stop)]
            # Subsequent samples may reacquire the unchanged last anchor. Do
            # not fill missing poses, use reference, or extrapolate unsupported
            # gaps. A grouped failure first subdivides into single exposures.
            try:
                if int(exposures[stop-1])-worker._anchor.exposure_ns>2_000_000_000:
                    raise ValueError('gap exceeds bounded inertial anchor')
                observed,probe=advance(stop,frames,control=not recovery['passed'])
                if probe is not None:
                    recovery=probe
                poses.extend(local_from_first@observed)
                accepted_indices.extend(range(begin,stop))
                begin=stop
                continue
            except ValueError:
                pass
            for index,frame in enumerate(frames,begin):
                try:
                    if int(exposures[index])-worker._anchor.exposure_ns>2_000_000_000:
                        raise ValueError('gap exceeds bounded inertial anchor')
                    observed,probe=advance(index+1,[frame],control=not recovery['passed'])
                    if probe is not None:
                        recovery=probe
                    poses.append(local_from_first@observed[0])
                    accepted_indices.append(index)
                except ValueError as exc:
                    failures.append((index,str(exc)))
            begin=stop
    except (KeyError,ValueError,cv2.error) as exc:
        startup_failure=str(exc)
    return (source_stamps,source_stamps[accepted_indices],np.asarray(poses,dtype='<f8').reshape((-1,4,4)),
            ext,startup_failure,failures,recovery,startup)


def references(archive, exposures, extrinsics, contract=LEGACY):
    """Called only after estimate has returned; rows without bracket remain missing."""
    reference_name='vicon0' if contract.optical_reference else 'state_groundtruth_estimate0'
    if contract.optical_reference:
        marker=sensor(archive,reference_name)
        if marker.get('sensor_type')!='pose':
            raise ValueError('independent optical marker calibration is missing')
        extrinsics=optical_camera_transform(np.array(marker['T_BS']['data']).reshape(4,4),extrinsics)
    truth=rows(archive,reference_name+'/data.csv')
    stamps=np.array([s for s,_ in truth],np.int64)
    values=np.array([v[:7] for _,v in truth],float)
    if not np.isfinite(values).all():
        raise ValueError('non-finite independent references')
    centers=np.searchsorted(stamps,exposures)
    all_in=centers<len(stamps)
    available=np.flatnonzero(all_in)
    exact=available[stamps[centers[available]]==exposures[available]]
    interior=np.flatnonzero(all_in & (centers>0))
    interpolated=interior[(stamps[centers[interior]]-stamps[centers[interior]-1])<=REFERENCE_GAP_NS]
    i=np.union1d(exact,interpolated)
    result=np.full((len(exposures),4,4),np.nan)
    if len(i):
        base=int(stamps[0])
        query=(exposures[i]-base).astype(float)
        rel=(stamps-base).astype(float)
        poses=np.repeat(np.eye(4)[None],len(i),axis=0)
        poses[:,:3,3]=np.column_stack([np.interp(query,rel,col) for col in values[:,:3].T])
        poses[:,:3,:3]=Slerp(rel,Rotation.from_quat(values[:,[4,5,6,3]]))(query).as_matrix()
        result[i]=poses@extrinsics
    return result


def run(archive_path):
    if archive_path.is_symlink():
        raise ValueError('provide the pinned original archive, not a symlink')
    cv2.setNumThreads(1)
    cv2.setRNGSeed(0)
    with archive_path.open('rb') as stream:
        contract=verify_archive(stream)
        with ZipFile(stream) as archive:
            stamps,published,estimate_poses,extrinsics,failure,losses,recovery,startup=estimate(archive,contract)
            published=published.astype('<i8')
            receipt=sha256(published.tobytes()+estimate_poses.tobytes()).hexdigest()
            truth=references(archive,stamps,extrinsics,contract)
            result=score_trajectory(published,estimate_poses,truth[np.searchsorted(stamps,published)],len(stamps))
            reference_count=int(np.isfinite(truth).all(axis=(1,2)).sum())
    return result|dict(passed=result['passed'] and recovery['passed'] and failure is None,
                       input_archive_sha256=contract.digest,sequence=contract.label,hardware_attested=False,
                       reference_source='raw-vicon' if contract.optical_reference else 'publisher-vicon-imu-smoother',
                       rejected_right_only_timestamps_ns=list(map(str,contract.right_only)),
                       gauge='post-estimation first-frame translation and yaw only, fixed metric scale',
                       estimate_sha256_before_reference_access=receipt,failure=failure,
                       first_losses=[dict(frame_index=i,reason=r) for i,r in losses[:12]],
                       lost_frames=len(stamps)-len(published),reference_frames=reference_count,loss_recovery=recovery,startup=startup)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive',type=Path,help='exact pinned official EuRoC sequence archive')
    args=parser.parse_args(argv)
    try:
        result=run(args.archive)
    except (BadZipFile,KeyError,ValueError,OSError,cv2.error) as exc:
        parser.exit(1,f'Public trajectory qualification refused: {exc}\n')
    print(json.dumps(result,sort_keys=True,allow_nan=False))
    return 0 if result['passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
