"""Replay a protected ASLUMA01 clip with an independent calibrated sensor sidecar."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import numpy as np
from scipy.spatial.transform import Rotation

from aerospatial_tools.feature_window import clock
from aerospatial_tools.Observation.capture_mount import RIGID_BODY_MOUNT, rigid_body_mount
from aerospatial_tools.incremental_vio import CalibratedFrame, IncrementalVIO
from aerospatial_tools.stereo_depth import rectified_depth
from aerospatial_tools.visual_inertial import _vector
from aerospatial_tools.dense_mesh import reconstruct
from aerospatial_tools.Validation.sensor_modes import (SensorModeError, infer_input_mode,
                                                        match_mode, require_mode)


def read_clip(path, *, digest=None):
    """Parse without guessing alignment, dropping frames or accepting partial tails."""
    previous = total = 0
    shape = None
    frames = []
    with Path(path).open('rb') as stream:
        while header := stream.read(32):
            if len(header) != 32 or header[:8] != b'ASLUMA01':
                raise ValueError('invalid or truncated camera record')
            stamp,w,h = struct.unpack('<QQQ',header[8:])
            total += 32+w*h
            if (not previous < stamp < 2**63 or not 16 <= w <= 4096 or not 16 <= h <= 2160
                    or total > 256*1024**2 or len(frames) >= 4096 or shape not in (None,(h,w))):
                raise ValueError('camera clock, size, format or capacity mismatch')
            payload = stream.read(w*h)
            if len(payload) != w*h:
                raise ValueError('truncated luma plane')
            if digest is not None:
                digest.update(header)
                digest.update(payload)
            shape,previous = (h,w),stamp
            frames.append((stamp,np.frombuffer(payload,np.uint8).reshape(shape)))
    if len(frames) < 2:
        raise ValueError('two or more images required')
    return frames


def _normalize_exposure(image, reference):
    """Monotone 8-bit histogram transport; it cannot create local texture."""
    current=np.bincount(image.ravel(),minlength=256).cumsum()/image.size
    target=np.bincount(reference.ravel(),minlength=256).cumsum()/reference.size
    lut=np.interp(current,target,np.arange(256)).round().astype(np.uint8)
    return lut[image]


def tracks(images):
    """Try raw bidirectional LK first, then compensate photometric loss only."""
    from aerospatial_tools.tracking_status import VisualTrackingLost
    try:
        return _track_brightness_constant(images)
    except VisualTrackingLost:
        anchor=images[0]
        # Keep anchor pixel coordinates *and intensities* unchanged. The
        # caller still uses the original images for calibrated stereo depth.
        compensated=[anchor,*(_normalize_exposure(image,anchor) for image in images[1:])]
        return _track_brightness_constant(compensated)


def spatial_reserve_tracks(images):
    """Allocate spare corners evenly over the established feature-spread grid."""
    import cv2
    anchor=images[0]
    seeds=[]
    for rows,x in _grid_slices(anchor.shape):
        region=anchor[rows,x]
        if not region.size:
            continue
        found=cv2.goodFeaturesToTrack(region,256//24,.02,6)
        if found is not None:
            found+=np.array([x.start,rows.start],dtype=np.float32)
            seeds.append(found)
    points=np.concatenate(seeds) if seeds else np.empty((0,1,2),dtype=np.float32)
    return _track_brightness_constant(images,first=points)


def _grid_slices(shape):
    height,width=shape
    for row in range(4):
        for col in range(6):
            yield slice(row*height//4,(row+1)*height//4),slice(col*width//6,(col+1)*width//6)


def _track_brightness_constant(images, *, first=None):
    import cv2
    from aerospatial_tools.tracking_status import VisualTrackingLost
    if first is None:
        first = cv2.goodFeaturesToTrack(images[0],192,.02,6)
    if first is None or len(first) < 12:
        raise VisualTrackingLost('insufficient texture')
    points = [first]
    mask = np.ones(len(first),bool)
    for left,right in zip(images,images[1:]):
        p = points[-1]
        q,ok,_ = cv2.calcOpticalFlowPyrLK(left,right,p,None)
        if q is None or ok is None:
            raise VisualTrackingLost('lost forward tracks')
        back,valid,_ = cv2.calcOpticalFlowPyrLK(right,left,q,None)
        if back is None or valid is None:
            raise VisualTrackingLost('lost backward tracks')
        x,y = q[:,0].T
        mask &= ((ok.ravel()>0) & (valid.ravel()>0) & (np.linalg.norm((p-back)[:,0],axis=1)<.7)
                 & (x>=0) & (y>=0) & (x<right.shape[1]) & (y<right.shape[0]))
        points.append(q)
    if mask.sum() < 12:
        raise VisualTrackingLost('lost tracks')
    return np.array(points)[:,mask,0,:].astype(float)


def relative(uv,k):
    """A unit direction only when parallax supports it. No unscaled translation sum."""
    import cv2
    fx,fy,cx,cy = k
    a,b = [(p-[cx,cy])/[fx,fy] for p in uv]
    rays = [np.column_stack((p,np.ones(len(p)))) for p in (a,b)]
    if any(np.linalg.matrix_rank(p)<3 for p in rays):
        raise ValueError('degenerate bearings')
    rot,_ = Rotation.align_vectors(rays[1],rays[0])
    fit = rot.apply(rays[0])
    angular = np.linalg.norm(fit[:,:2]/fit[:,2:] - b,axis=1)
    if np.quantile(angular,.8) < 2/min(fx,fy):
        return dict(rotation=rot.as_matrix().tolist(),direction=None,low_parallax=True)
    e,_ = cv2.findEssentialMat(a,b,np.eye(3),method=cv2.RANSAC,threshold=1.5/min(fx,fy))
    if e is None or e.shape != (3,3):
        raise ValueError('ambiguous relative motion')
    n,r,t,_ = cv2.recoverPose(e,a,b,np.eye(3))
    if n < max(12,len(a)*.7):
        raise ValueError('insufficient parallax or inconsistent tracks')
    return dict(rotation=r.tolist(),direction=t.ravel().tolist(),low_parallax=False)


_CLOCK_ID=re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}\Z')
_CAPTURE_PROOF_MAX=1024*1024
_CLOCK_LIMIT=2**63
_PPM=1_000_000
_CLOCK_MAX_ERROR=2_000_000


def _decimal_stamp(value):
    if not isinstance(value,str) or re.fullmatch(r'[1-9][0-9]{0,18}',value) is None:
        raise ValueError('capture clock requires a positive canonical decimal timestamp')
    result=int(value)
    if result>=_CLOCK_LIMIT:
        raise ValueError('capture clock timestamp exceeds signed nanosecond range')
    return result


def _clock_point(value):
    if not isinstance(value,dict):
        raise ValueError('capture clock point must be an object')
    sigma=value.get('uncertainty_ns')
    if type(sigma) is not int or not 0<sigma<=_CLOCK_MAX_ERROR:
        raise ValueError('invalid independent clock-point uncertainty')
    return _decimal_stamp(value.get('source_ns')),_decimal_stamp(value.get('host_ns')),sigma


def _ceil_div(n,d):
    return (n+d-1)//d


def _validate_capture_clock(proof,*,clip_digest,receipts,exposures,errors,calibration,
                            schema='aerospatial.camera-capture-clock/1',digest_field='clip_sha256'):
    if (not isinstance(proof,dict) or proof.get('schema')!=schema
            or proof.get('clock_domain')!='host-monotonic' or proof.get('source_kind')!='measured-exposure'):
        raise ValueError('expected independently supplied measured exposure clock evidence, not receipt time')
    if proof.get(digest_field)!=clip_digest:
        raise ValueError('capture clock '+('clip' if digest_field=='clip_sha256' else 'archive')+' digest mismatch')
    source=proof.get('source_clock')
    capture=proof.get('capture_id')
    generation=proof.get('generation')
    drift=proof.get('drift_bound_ppm')
    if (not all(type(s) is str and _CLOCK_ID.fullmatch(s) for s in (source,capture))
            or source in ('host','host-monotonic','host-receipt')
            or type(generation) is not int or not 1<=generation<_CLOCK_LIMIT
            or proof.get('calibration')!=calibration
            or type(drift) is not int or not 0<=drift<=500):
        raise ValueError('invalid capture identity, calibration or declared drift bound')
    endpoints=proof.get('timing_anchors')
    if not isinstance(endpoints,list) or len(endpoints)!=2:
        raise ValueError('capture clock requires exactly two independent bracketing anchors')
    low,high=map(_clock_point,endpoints)
    span=high[0]-low[0]
    host_span=high[1]-low[1]
    if (not 0<span<=180_000_000_000 or not 0<host_span or
            abs(host_span-span)*_PPM>500*span):
        raise ValueError('nonmonotonic clock anchors or excessive rate drift')

    def mapped(raw):
        if not low[0]<=raw<=high[0]:
            raise ValueError('capture clock extrapolation is not allowed')
        offset=raw-low[0]
        q,r=divmod(offset*host_span,span)
        center=low[1]+q+int(2*r>=span)
        # Anchors give endpoint uncertainty; the declared residual drift can
        # accumulate only up to the nearest anchor. One ns accounts for rounding.
        uncertainty=max(low[2],high[2])+_ceil_div(min(offset,span-offset)*drift,_PPM)+1
        return center,uncertainty

    holdout=proof.get('holdout')
    if not isinstance(holdout,list) or not 1<=len(holdout)<=64:
        raise ValueError('capture clock requires separate held-out timing observations')
    previous=low[0]
    last_host=low[1]
    maximum_holdout_error=0
    for raw,observed,sigma in map(_clock_point,holdout):
        if not previous<raw<high[0] or not last_host<observed<high[1]:
            raise ValueError('held-out timing observations are not strictly within the anchors')
        center,minimum=mapped(raw)
        residual=abs(observed-center)
        maximum_holdout_error=max(maximum_holdout_error,residual)
        if residual>minimum+sigma:
            raise ValueError('held-out clock observation contradicts the declared accuracy')
        previous,last_host=raw,observed

    rows=proof.get('frames')
    if not isinstance(rows,list) or len(rows)!=len(receipts):
        raise ValueError('predicted exposures must cover every receipt exactly once')
    previous=sequence=upper_bound=0
    raw_exposures=[]
    for row,r,t,error in zip(rows,receipts,exposures,errors):
        if (not isinstance(row,dict) or row.get('source_clock')!=source or row.get('capture_id')!=capture
                or type(row.get('generation')) is not int or row['generation']!=generation):
            raise ValueError('capture clock source or continuity generation changed')
        raw=_decimal_stamp(row.get('source_ns'))
        incoming=_decimal_stamp(row.get('receipt_ns'))
        next_sequence=row.get('sequence')
        if (not previous<raw or incoming!=int(r) or type(next_sequence) is not int
                or not 0<next_sequence<_CLOCK_LIMIT or (sequence and next_sequence!=sequence+1)):
            raise ValueError('capture clock frame, receipt or continuity sequence disagrees')
        center,minimum=mapped(raw)
        observed_error=int(error)
        if int(t)!=center:
            raise ValueError('sidecar exposure differs from independently mapped exposure')
        if not minimum<=observed_error<=_CLOCK_MAX_ERROR:
            raise ValueError('sidecar understates the calibrated clock uncertainty')
        lower=center-observed_error
        upper=center+observed_error
        if not upper_bound<lower or upper>int(r):
            raise ValueError('exposure interval overlaps a prior capture or extends beyond receipt')
        previous,sequence,upper_bound=raw,next_sequence,upper
        raw_exposures.append(raw)
    metadata=dict(validation='bound-to-independent-clock-input',hardware_attested=False,
                  capture_id=capture,generation=generation,source_clock=source)
    metadata[digest_field]=clip_digest
    if digest_field!='clip_sha256':
        metadata['maximum_holdout_error_ns']=maximum_holdout_error
    return metadata,raw_exposures


def _read_capture_clock(path):
    with path.open('rb') as file:
        raw=file.read(_CAPTURE_PROOF_MAX+1)
    if len(raw)>_CAPTURE_PROOF_MAX:
        raise ValueError('capture clock evidence exceeds one MiB')
    value=json.loads(raw)
    if not isinstance(value,dict):
        raise ValueError('capture clock evidence must be a JSON object')
    return value



def replay(clip, sidecar, *, capture_clock=None, sensor_mode=None):
    contract = None if sensor_mode is None else require_mode(sensor_mode,'replay')
    digest=sha256() if capture_clock is not None else None
    frames = read_clip(clip,digest=digest)
    receipts,images = zip(*frames)
    if not np.array_equal(clock(sidecar['receipt_ns'],4096),receipts):
        raise ValueError('capture and sidecar disagree')
    version = np.asarray(sidecar['calibration'])
    if version.shape or version.dtype.kind != 'U' or not str(version).strip():
        raise ValueError('missing calibration version')
    k = _vector(sidecar['intrinsics'],4)
    if min(k[:2]) < 1 or not np.array_equal(sidecar['resolution_wh'],images[0].shape[::-1]):
        raise ValueError('invalid or mismatched calibration')
    stereo_fields = {'right_luma', 'right_exposure_ns', 'right_uncertainty_ns', 'stereo_baseline_m'}
    stereo = stereo_fields.intersection(sidecar.keys())
    if stereo and (stereo != stereo_fields or 'depth_m' in sidecar):
        raise ValueError('provide exactly one complete depth source')
    monocular = 'depth_m' not in sidecar and not stereo
    if sensor_mode is not None:
        match_mode(sensor_mode,infer_input_mode(sidecar.keys()))
    elif not monocular:
        require_mode(infer_input_mode(sidecar.keys()),'replay')
    if monocular:
        if capture_clock is not None:
            raise ValueError('clock-bound metric replay requires aligned depth or calibrated stereo')
        edges = [relative(tracks(images[i:i+2]),k) for i in range(len(images)-1)]
        scene=dict(product='relative-camera-edges',metric=False,calibration=str(version),
                   receipt_ns=list(map(str,receipts)),edges=edges)
        if contract is not None:
            scene.update(sensor_mode=sensor_mode,position_unit=contract['position_unit'])
        elif {'imu_ns','imu'}.intersection(sidecar.keys()):
            scene['legacy_ignored_imu']=True
        return scene,None
    t = clock(sidecar['exposure_ns'],4096)
    if str(sidecar['clock_domain']) != 'host-monotonic' or len(t) != len(images) or np.any(t > receipts):
        raise ValueError('exposure must be mapped into the receipt clock and precede delivery')
    ext, errors = np.asarray(sidecar['body_from_camera']), np.asarray(sidecar['uncertainty_ns'])
    if (ext.shape != (len(t), 4, 4) or errors.shape != t.shape
            or errors.dtype.kind not in 'iu' or np.any(errors < 0)
            or np.any(errors > 2_000_000) or np.any(errors[:-1].astype(np.int64) + errors[1:].astype(np.int64) >= np.diff(t))
            or rigid_body_mount(sidecar['imu_mount']) != RIGID_BODY_MOUNT):
        raise ValueError('per-frame calibration and a rigid-body IMU required')
    clock_metadata=source_exposures=None
    if capture_clock is not None:
        clock_metadata,source_exposures=_validate_capture_clock(
            capture_clock,clip_digest=digest.hexdigest(),receipts=receipts,exposures=t,errors=errors,
            calibration=str(version))
    if stereo:
        right_t = clock(sidecar['right_exposure_ns'], 4096)
        right_error = np.asarray(sidecar['right_uncertainty_ns'])
        if (len(right_t) != len(t) or right_error.shape != t.shape
                or right_error.dtype.kind not in 'iu' or np.any(right_error < 0)
                or np.any(right_error > 2_000_000)
                or np.any(np.abs(right_t-t) > 2_000_000 - errors.astype(np.int64) - right_error.astype(np.int64))):
            raise ValueError('stereo exposures are not synchronized')
        baseline = np.asarray(sidecar['stereo_baseline_m'])
        if baseline.shape or baseline.dtype.kind != 'f':
            raise ValueError('stereo baseline must be a scalar in meters')
        right = np.asarray(sidecar['right_luma'])
        if (right.shape != (len(t), *images[0].shape) or right.dtype != np.uint8
                or right.size > 64 * 1024**2):
            raise ValueError('incompatible or oversized right stereo images')
        depth = np.array([rectified_depth(l, r, fx=k[0], baseline_m=float(baseline))
                          for l, r in zip(images, right)])
        scale = 'calibrated-stereo-baseline-m'
    else:
        depth = np.asarray(sidecar['depth_m'])
        scale = 'aligned-depth-m'
    if depth.shape != (len(t), *images[0].shape) or depth.dtype.kind != 'f':
        raise ValueError('aligned depth required')
    def frame(i):
        return CalibratedFrame(receipts[i], t[i], errors[i], images[i], ext[i], depth[i])

    stream = IncrementalVIO(k, frame(0), sidecar['enu_from_body0'], sidecar['velocity0'],
                            sidecar['bias0'], tracks)
    imu_ns, imu = sidecar['imu_ns'], sidecar['imu']
    poses, windows = [np.eye(4)], []
    for i in range(0, len(t)-1, 5):
        new, result = stream.advance([frame(j) for j in range(i+1, min(i+6, len(t)))], imu_ns, imu)
        poses.extend(new)
        windows.append(dict(inliers=result.inliers, pixel_rms=result.pixel_rms, bias=result.bias.tolist()))
    trajectory = [dict(time=str(stamp),receipt_ns=str(receipt),xyz=m[:3,3].tolist(),
                       rotation=m[:3,:3].ravel().tolist()) for stamp,receipt,m in zip(t,receipts,poses)]
    scene = dict(schema=1,frame='first-sensor-meters',metric=True,product='feature-inertial',
                 scale=scale,calibration=str(version),trajectory=trajectory,windows=windows)
    if contract is not None:
        scene.update(sensor_mode=sensor_mode,position_unit=contract['position_unit'])
    if clock_metadata is not None:
        scene['clock_provenance']=clock_metadata
        for row,raw,error in zip(trajectory,source_exposures,errors):
            row.update(source_exposure_ns=str(raw),exposure_uncertainty_ns=int(error))
    step = max(2,int(np.ceil(np.sqrt(images[0].size/80000))))
    mesh = reconstruct(scene,zip(map(int,t),depth),k,step=step)
    return scene,mesh


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('clip','sidecar','output'):
        parser.add_argument(name,type=Path)
    parser.add_argument('--capture-clock',type=Path,help='independently measured and clip-bound exposure proof')
    parser.add_argument('--sensor-mode',help='require an exact camera/IMU combination from sensor-modes')
    args = parser.parse_args()
    try:
        if args.sensor_mode is not None:
            require_mode(args.sensor_mode,'replay')
        with np.load(args.sidecar,allow_pickle=False) as data:
            evidence=None if args.capture_clock is None else _read_capture_clock(args.capture_clock)
            scene,mesh = replay(args.clip,data,capture_clock=evidence,sensor_mode=args.sensor_mode)
    except SensorModeError as exc:
        parser.exit(1,f'camera replay: {exc}\n')
    payload = json.dumps(scene,allow_nan=False,indent=2)
    args.output.mkdir(exist_ok=False)
    if mesh is not None:
        mesh.save(args.output/'surface.ply')
    (args.output/'trajectory.json').write_text(payload,encoding='utf-8')


if __name__ == '__main__':
    main()
