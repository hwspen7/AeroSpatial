"""Bounded, ground-truth-initialized EuRoC ASL stereo/IMU qualification.

Run with the mapping extra and PyYAML installed. No dataset is fetched by
this script. This measures short snippets, not full-length drift or live
latency. Archived exposures are used as virtual receipts.
"""
from pathlib import Path
import argparse,csv,json,time
import queue
import subprocess
import sys
import tempfile
import threading
import numpy as np, cv2, yaml
from scipy.spatial.transform import Rotation,Slerp
from aerospatial_tools.camera_replay import tracks
from aerospatial_tools.stereo_depth import rectified_depth
from aerospatial_tools.incremental_vio import IncrementalVIO,CalibratedFrame,StereoObservation

def read(root,name):
    with (root/name).open() as stream:
        return [(int(row[0]),row[1:]) for row in csv.reader(stream) if row and not row[0].startswith('#')]
def cam(root,name):
    data=yaml.safe_load((root/name/'sensor.yaml').read_text())
    if (data.get('camera_model'), data.get('distortion_model')) != ('pinhole', 'radial-tangential'):
        raise ValueError('expected EuRoC pinhole radial-tangential calibration')
    intr=data['intrinsics'];k=np.array([[intr[0],0.,intr[2]],[0.,intr[1],intr[3]],[0.,0.,1.]])
    return k,np.array(data['distortion_coefficients']),np.array(data['T_BS']['data']).reshape(4,4),tuple(data['resolution'])
def worker_batches(frames, intrinsics, baseline, pose, velocity, bias, imu_ns, imu, batch_size, cap):
    # Archives are prepared by the prerecorded producer. Timing begins when a
    # batch is handed to the running process and includes NPZ load + JSON output.
    with tempfile.TemporaryDirectory() as directory:
        folder=Path(directory)
        def arrays(batch):
            return dict(calibration='euroc-asl-rectified-v1',
                        receipt_ns=[f.receipt_ns for f in batch], exposure_ns=[f.exposure_ns for f in batch],
                        uncertainty_ns=[f.uncertainty_ns for f in batch],
                        luma=[f.image for f in batch], body_from_camera=[f.body_from_camera for f in batch],
                        right_luma=[f.stereo.right_image for f in batch],
                        right_exposure_ns=[f.stereo.exposure_ns for f in batch],
                        right_uncertainty_ns=[f.stereo.uncertainty_ns for f in batch])
        np.savez(folder/'initial.npz', **arrays(frames[:1]), intrinsics=intrinsics,
                 stereo_baseline_m=float(baseline), clock_domain='host-monotonic',
                 imu_mount='rig-body', enu_from_body0=pose, velocity0=velocity, bias0=bias)
        commands=[]
        for i in range(1,len(frames),batch_size):
            batch=frames[i:i+batch_size]
            lo=np.searchsorted(imu_ns,batch[0].exposure_ns)-16
            hi=np.searchsorted(imu_ns,batch[-1].exposure_ns)+2
            # Use the full integral bracket including the previous committed frame.
            lo=min(lo,np.searchsorted(imu_ns,frames[i-1].exposure_ns,side='right')-1)
            name=f'batch-{i}.npz'
            np.savez(folder/name,**arrays(batch),imu_ns=imu_ns[max(0,lo):hi],imu=imu[max(0,lo):hi])
            commands.append((name,[str(f.exposure_ns) for f in batch]))
        command=[sys.executable,'-m','aerospatial_tools.camera_stream',str(folder/'initial.npz'),str(folder),
                 '--ready-event','--opencv-threads','1']
        if cap is not None:
            command.extend(['--max-service-ms',str(int(cap))])
        with subprocess.Popen(command,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as child:
            pending=queue.Queue()
            def read():
                for line in child.stdout:
                    pending.put(line)
                pending.put(None)
            reader=threading.Thread(target=read,daemon=True)
            reader.start()
            try:
                ready=pending.get(timeout=30)
                if ready is None or json.loads(ready).get('status')!='ready':
                    raise ValueError('camera worker failed initialization')
                for name, expected in commands:
                    begin=time.perf_counter()
                    child.stdin.write(name+'\n')
                    child.stdin.flush()
                    line=pending.get(timeout=30)
                    elapsed_ms=(time.perf_counter()-begin)*1000
                    if line is None:
                        raise ValueError('camera worker closed before reporting the current batch')
                    result=json.loads(line)
                    if result.get('batch')!=name or result.get('status')!='accepted':
                        raise ValueError(result.get('reason','camera worker lost batch identity'))
                    if result.get('exposure_ns')!=expected or result.get('scale')!='calibrated-sparse-stereo-m':
                        raise ValueError('camera worker returned unexpected geometry provenance')
                    poses=np.asarray(result['pose_matrices'],float)
                    if poses.shape!=(len(expected),4,4) or not np.isfinite(poses).all():
                        raise ValueError('invalid camera worker pose batch')
                    yield poses,dict(n=len(poses),inliers=result['inliers'],
                                     pixel_rms=result['pixel_rms'],elapsed_ms=elapsed_ms)
            finally:
                child.stdin.close()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=5)
                reader.join(timeout=2)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('dataset',type=Path);ap.add_argument('starts',type=int,nargs='+')
    ap.add_argument('--max-rmse-m',type=float,default=.03)
    ap.add_argument('--frames',type=int,default=11)
    ap.add_argument('--stereo',choices=('dense','sparse'),default='dense')
    ap.add_argument('--batch-size',type=int,default=5)
    ap.add_argument('--max-service-ms',type=float)
    ap.add_argument('--worker',action='store_true',help='include worker archive decoding and IPC')
    a=ap.parse_args()
    if (any(i<0 for i in a.starts) or not 0<a.max_rmse_m<1 or not 2<=a.frames<=61
            or not 1<=a.batch_size<=5 or a.max_service_ms is not None and not 1<=a.max_service_ms<=60_000):
        ap.error('use nonnegative frame starts and a finite positive error limit below 1 m')
    if a.worker and a.stereo!='sparse':
        ap.error('worker benchmark requires --stereo sparse')
    root=a.dataset;cv2.setNumThreads(1)
    k,d,l,size=cam(root,'cam0');k2,d2,r,size2=cam(root,'cam1')
    if size != size2:
        raise ValueError('mismatched stereo image dimensions')
    imu_calibration=yaml.safe_load((root/'imu0/sensor.yaml').read_text())
    if not np.allclose(np.array(imu_calibration['T_BS']['data']).reshape(4,4),np.eye(4),atol=1e-6,rtol=0):
        raise ValueError('this benchmark expects the EuRoC IMU in the body frame')
    right_from_left=np.linalg.inv(r)@l
    r0,r1,left_projection,right_projection,_,_,_=cv2.stereoRectify(k,d.reshape(1,-1),k2,d2.reshape(1,-1),size,right_from_left[:3,:3].copy(),right_from_left[:3,3].copy().reshape(3,1),
                                        flags=cv2.CALIB_ZERO_DISPARITY,alpha=0)
    maps=[cv2.initUndistortRectifyMap(kk,dd,rr,pp,size,cv2.CV_32FC1)
          for kk,dd,rr,pp in [(k,d,r0,left_projection),(k2,d2,r1,right_projection)]]
    kin=[left_projection[0,0],left_projection[1,1],left_projection[0,2],left_projection[1,2]]
    baseline=-right_projection[0,3]/right_projection[0,0]
    if not .005 <= baseline <= 2:
        raise ValueError('calibrated camera baseline is invalid')
    rect=np.eye(4);rect[:3,:3]=r0.T
    ext=l@rect
    rows=[read(root,f'cam{i}/data.csv') for i in (0,1)]
    rawimu=read(root,'imu0/data.csv'); rawgt=read(root,'state_groundtruth_estimate0/data.csv')
    passed=True
    for start in a.starts:
        if any(start+a.frames>len(stream) for stream in rows):
            raise ValueError('selected window is outside the synchronized camera data')
        origin=rows[0][start][0]-2_000_000_000
        left=rows[0][start:start+a.frames]; right=rows[1][start:start+a.frames]
        stamp=np.array([s-origin for s,_ in left],np.int64)
        if [s for s,_ in left] != [s for s,_ in right]:
            raise ValueError('unsynchronized camera rows')
        gtpart=[(s-origin,v) for s,v in rawgt if 0 < s-origin <= stamp[-1]+25_000_000]
        gt_ts=np.array([s for s,_ in gtpart],np.int64)
        ground=np.array([v for _,v in gtpart],float)
        if len(gt_ts)<2 or gt_ts[0]>stamp[0] or gt_ts[-1]<stamp[-1] or np.any(np.diff(gt_ts)<=0):
            raise ValueError('missing or unordered independent ground-truth coverage')
        i0=max(0,np.searchsorted(gt_ts,stamp[0])-1)
        i1=np.searchsorted(gt_ts,stamp[-1])+1
        if np.any(np.diff(gt_ts[i0:i1])>20_000_000):
            raise ValueError('independent ground truth is not dense enough for the selected window')
        # Float conversion happens only after subtracting the integer origin.
        p=np.stack([np.interp(stamp,gt_ts,ground[:,i]) for i in range(3)],axis=1)
        quaternion=ground[:,[4,5,6,3]]
        rotations=Slerp(gt_ts.astype(float),Rotation.from_quat(quaternion))(stamp.astype(float)).as_matrix()
        first=np.eye(4);first[:3,3]=p[0];first[:3,:3]=rotations[0]
        # Ground truth initializes only the first pose, velocity and bias.
        initial=np.array([np.interp(stamp[0],gt_ts,ground[:,i]) for i in range(7,16)])
        imu=[(s-origin,v) for s,v in rawimu if stamp[0]-20_000_000 <= s-origin <= stamp[-1]+20_000_000]
        it=np.array([s for s,_ in imu],np.int64)
        data=np.array([v for _,v in imu],float)[:,[3,4,5,0,1,2]]
        # Dataset samples are instantaneous. Approximate right-end interval means
        # by trapezoid endpoints rather than passing a future sample as a mean.
        data[1:]=(data[1:]+data[:-1])*.5
        frames=[]; measurements=[]
        for i in range(len(stamp)):
            pics=[cv2.remap(cv2.imread(str(root/f'cam{cam}/data'/name[0]),cv2.IMREAD_GRAYSCALE),
                           *maps[cam],cv2.INTER_LINEAR)
                  for cam,(_,name) in enumerate((left[i],right[i]))]
            t=time.perf_counter()
            if a.stereo == 'sparse':
                pair=StereoObservation(pics[1],int(stamp[i]),200_000)
                frames.append(CalibratedFrame(int(stamp[i]),int(stamp[i]),200_000,pics[0],ext,None,pair))
            else:
                depth=rectified_depth(*pics,fx=kin[0],baseline_m=baseline)
                measurements.append(dict(depth_ms=(time.perf_counter()-t)*1000,valid_depth=int(np.isfinite(depth).sum())))
                frames.append(CalibratedFrame(int(stamp[i]),int(stamp[i]),200_000,pics[0],ext,depth))
        e=IncrementalVIO(kin,frames[0],first,initial[:3],initial[[6,7,8,3,4,5]],tracks,
                         stereo_baseline_m=baseline if a.stereo == 'sparse' else None)
        truth=np.repeat(np.eye(4)[None],len(p),axis=0);truth[:,:3,:3]=rotations;truth[:,:3,3]=p
        truth=np.linalg.inv(first@ext)@truth@ext
        poses=[np.eye(4)]; batches=[]; failure=None
        if a.worker:
            try:
                for out,diag in worker_batches(frames,kin,baseline,first,initial[:3],
                                               initial[[6,7,8,3,4,5]],it,data,a.batch_size,a.max_service_ms):
                    poses.extend(out);batches.append(diag)
            except (ValueError, BrokenPipeError, queue.Empty) as exc:
                failure=str(exc) or 'timeout waiting for camera worker'
        else:
            for i in range(1,len(frames),a.batch_size):
                then=time.perf_counter()
                try:
                    out,diag=e.advance(frames[i:i+a.batch_size],it,data)
                    poses.extend(out);batches.append(dict(n=len(out),inliers=diag.inliers,pixel_rms=diag.pixel_rms,elapsed_ms=(time.perf_counter()-then)*1000))
                except ValueError as exc:
                    failure=str(exc);break
        err=np.linalg.norm(np.array(poses)[1:,:3,3]-truth[1:len(poses),:3,3],axis=1)
        rmse=float(np.sqrt((err**2).mean())) if len(err) else None
        success=failure is None and len(err)==len(frames)-1 and rmse is not None and rmse<=a.max_rmse_m
        worst_service=max((b['elapsed_ms'] for b in batches),default=None)
        service_ok=(a.max_service_ms is None or a.stereo=='sparse' and
                    worst_service is not None and worst_service<=a.max_service_ms)
        success=success and service_ok
        passed=passed and success
        print(json.dumps(dict(passed=success, stereo=a.stereo, worker=a.worker, max_service_ms=worst_service,
                  service_limit_ms=a.max_service_ms, rmse_limit_m=a.max_rmse_m, format='EuRoC ASL',start=start,start_ns=left[0][0],
                  count=len(poses)-1,total=len(frames)-1,baseline=baseline,travel_m=float(np.linalg.norm(p[-1]-p[0])),
                  world_error_m=rmse,
                  worst_m=float(err.max()) if len(err) else None,fail=failure,batches=batches,
                  median_depth_ms=float(np.median([m['depth_ms'] for m in measurements])) if measurements else None,
                  min_depth_pixels=min((m['valid_depth'] for m in measurements),default=None)),allow_nan=False),flush=True)
    return 0 if passed else 1


if __name__=='__main__':
    raise SystemExit(main())
