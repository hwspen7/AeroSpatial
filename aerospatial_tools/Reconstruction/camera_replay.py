"""Replay a protected ASLUMA01 clip with an independent calibrated sensor sidecar."""
import argparse
import json
from pathlib import Path
import struct
import numpy as np
from scipy.spatial.transform import Rotation

from aerospatial_tools.feature_window import clock
from aerospatial_tools.incremental_vio import CalibratedFrame, IncrementalVIO
from aerospatial_tools.stereo_depth import rectified_depth
from aerospatial_tools.visual_inertial import _vector
from aerospatial_tools.dense_mesh import reconstruct


def read_clip(path):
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
            shape,previous = (h,w),stamp
            frames.append((stamp,np.frombuffer(payload,np.uint8).reshape(shape)))
    if len(frames) < 2:
        raise ValueError('two or more images required')
    return frames


def tracks(images):
    import cv2
    first = cv2.goodFeaturesToTrack(images[0],192,.02,6)
    if first is None or len(first) < 12:
        raise ValueError('insufficient texture')
    points = [first]
    mask = np.ones(len(first),bool)
    for left,right in zip(images,images[1:]):
        p = points[-1]
        q,ok,_ = cv2.calcOpticalFlowPyrLK(left,right,p,None)
        if q is None or ok is None:
            raise ValueError('lost forward tracks')
        back,valid,_ = cv2.calcOpticalFlowPyrLK(right,left,q,None)
        if back is None or valid is None:
            raise ValueError('lost backward tracks')
        x,y = q[:,0].T
        mask &= ((ok.ravel()>0) & (valid.ravel()>0) & (np.linalg.norm((p-back)[:,0],axis=1)<.7)
                 & (x>=0) & (y>=0) & (x<right.shape[1]) & (y<right.shape[0]))
        points.append(q)
    if mask.sum() < 12:
        raise ValueError('lost tracks')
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


def replay(clip, sidecar):
    frames = read_clip(clip)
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
    if 'depth_m' not in sidecar and not stereo:
        edges = [relative(tracks(images[i:i+2]),k) for i in range(len(images)-1)]
        return dict(product='relative-camera-edges',metric=False,calibration=str(version),
                    receipt_ns=list(map(str,receipts)),edges=edges),None
    t = clock(sidecar['exposure_ns'],4096)
    if str(sidecar['clock_domain']) != 'host-monotonic' or len(t) != len(images) or np.any(t > receipts):
        raise ValueError('exposure must be mapped into the receipt clock and precede delivery')
    ext, errors = np.asarray(sidecar['body_from_camera']), np.asarray(sidecar['uncertainty_ns'])
    if (ext.shape != (len(t), 4, 4) or errors.shape != t.shape
            or errors.dtype.kind not in 'iu' or np.any(errors < 0)
            or np.any(errors > 2_000_000) or np.any(errors[:-1].astype(np.int64) + errors[1:].astype(np.int64) >= np.diff(t))
            or str(sidecar['imu_mount']) != 'aircraft-body'):
        raise ValueError('per-frame calibration and aircraft IMU required')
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
    step = max(2,int(np.ceil(np.sqrt(images[0].size/80000))))
    mesh = reconstruct(scene,zip(map(int,t),depth),k,step=step)
    return scene,mesh


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('clip','sidecar','output'):
        parser.add_argument(name,type=Path)
    args = parser.parse_args()
    with np.load(args.sidecar,allow_pickle=False) as data:
        scene,mesh = replay(args.clip,data)
    payload = json.dumps(scene,allow_nan=False,indent=2)
    args.output.mkdir(exist_ok=False)
    if mesh is not None:
        mesh.save(args.output/'surface.ply')
    (args.output/'trajectory.json').write_text(payload,encoding='utf-8')


if __name__ == '__main__':
    main()
