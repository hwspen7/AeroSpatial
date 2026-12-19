#!/usr/bin/env python3
"""Optional complete TUM-VIE visual/inertial capture against independent optical poses."""
import argparse
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
import shutil
import tarfile
import tempfile

import cv2
import numpy as np
from scipy.spatial.transform import Rotation, Slerp

from aerospatial_tools.incremental_vio import CalibratedFrame, StereoObservation
from aerospatial_tools.Validation.sequence_truth import score_trajectory

HERE=Path(__file__).resolve().parent
DATA={
 'mocap-desk':(749,314496488,'ac27dba69d32fed9622348507fbea0a392b58e0db41653a90a9d2e9842be560b',
       'fe69f9fc82c43a3fb3f7beac17a7177b4cc397f4c1386003020a7b7a11abcebc',
       'a2d59e41fc0fa034f4eda3909e434f97e34f7e0b4e1f98ceaf9e9b405917b713'),
 'mocap-6dof':(390,186987935,'3d5bc3ad0728fe8c46fc8fe778bdbb224867fbea84fdd272234ad9a3edf4eea5',
       'c670c9eb41a1cd1a46f6669923122d844a7213249ea527bb3563973382ec5258',
       '17344093850f843f8e51928dad601b0320c68fed30542ccf61deec7933041ed8'),
 'mocap-desk2':(429,173955992,'621daebf66d40fbdffc1a0271d45906a2b4f4bb03fd6e872cd94432cbf298640',
       'fe69f9fc82c43a3fb3f7beac17a7177b4cc397f4c1386003020a7b7a11abcebc',
       'a2d59e41fc0fa034f4eda3909e434f97e34f7e0b4e1f98ceaf9e9b405917b713'),
}
MAX_REFERENCE_GAP=20_000_000


def time_ns(token):
    try:
        value=Decimal(token)
        if not value.is_finite() or not 0<value<=Decimal('9223372036854775'):
            raise ValueError('invalid publisher timestamp')
        return int((value*1000).to_integral_value(rounding=ROUND_HALF_EVEN))
    except (InvalidOperation,TypeError) as exc:
        raise ValueError('invalid publisher timestamp') from exc


def pose(values):
    v=np.asarray(values,dtype=float)
    if v.shape!=(7,) or not np.isfinite(v).all() or abs(np.linalg.norm(v[3:])-1)>1e-5:
        raise ValueError('invalid calibrated rigid transform')
    result=np.eye(4)
    result[:3,:3]=Rotation.from_quat(v[3:]).as_matrix()
    result[:3,3]=v[:3]
    return result


def json_pose(value):
    return pose([value[key] for key in ('px','py','pz','qx','qy','qz','qw')])


def table(path,columns,maximum):
    timestamps=[]
    values=[]
    with path.open(encoding='ascii') as stream:
        for line in stream:
            if not line.strip() or line.startswith('#'):
                continue
            fields=line.split()
            if len(timestamps)==maximum or len(fields)!=columns:
                raise ValueError('invalid published sensor table')
            timestamp=time_ns(fields[0])
            if timestamps and timestamp<=timestamps[-1]:
                raise ValueError('publisher sensor timestamps regress')
            timestamps.append(timestamp)
            values.append([float(value) for value in fields[1:]])
    data=np.asarray(values,dtype=float)
    if len(timestamps)<2 or not np.isfinite(data).all():
        raise ValueError('missing or invalid published sensor measurements')
    return np.asarray(timestamps,np.int64),data


def pin_open(path,new_pin,size_limit,*,exact_size=None):
    if path.is_symlink():
        raise ValueError('provide original publisher files, not symlinks')
    f=path.open('rb')
    try:
        size=path.stat().st_size
        h=sha256()
        if not 0<size<=size_limit or exact_size is not None and size!=exact_size:
            raise ValueError('unexpected publisher file size')
        for block in iter(lambda:f.read(1024*1024),b''):
            h.update(block)
        if h.hexdigest()!=new_pin:
            raise ValueError('publisher file differs from the frozen SHA-256')
        f.seek(0)
    except (ValueError,OSError):
        f.close()
        raise
    return f


def camera_calibration(document):
    camera=[]
    for index in (0,1):
        model=document['intrinsics'][index]
        if model['camera_type']!='kb4' or document['resolution'][index]!=[1024,1024]:
            raise ValueError('unsupported publisher stereo geometry')
        i=model['intrinsics']
        k=np.array([[i['fx'],0.,i['cx']],[0.,i['fy'],i['cy']],[0.,0.,1.]])
        if not np.isfinite(k).all() or min(i['fx'],i['fy'])<=0:
            raise ValueError('invalid calibrated intrinsics')
        d=np.array([i['k1'],i['k2'],i['k3'],i['k4']]).reshape(4,1)
        camera.append((k,d,json_pose(document['T_imu_cam'][index])))
    k,d,left=camera[0]
    k2,d2,right=camera[1]
    relative=np.linalg.inv(right)@left
    size=(1024,1024)
    lrect,rrect,lk,rk,_=cv2.fisheye.stereoRectify(k,d,k2,d2,size,relative[:3,:3].copy(),
                            relative[:3,3].copy().reshape(3,1),flags=cv2.CALIB_ZERO_DISPARITY,balance=0.)
    maps=[cv2.fisheye.initUndistortRectifyMap(ik,idist,rot,proj[:3,:3],size,cv2.CV_32FC1)
          for ik,idist,rot,proj in ((k,d,lrect,lk),(k2,d2,rrect,rk))]
    baseline=-rk[0,3]/rk[0,0]
    if not .005<=baseline<=2 or not np.isfinite(lk).all():
        raise ValueError('invalid publisher stereo baseline')
    rect=np.eye(4)
    rect[:3,:3]=lrect.T
    return [lk[0,0],lk[1,1],lk[0,2],lk[1,2]],left@rect,maps,float(baseline),size


def stage_sensor_files(stream,folder,count):
    files={f'{side}_images/{i:05d}.jpg' for side in ('left','right') for i in range(count)}
    files.update({f'{side}_images/image_timestamps_{side}.txt' for side in ('left','right')})
    files.add('imu_data.txt')
    seen=set()
    for side in ('left','right'):
        (folder/f'{side}_images').mkdir()
    with tarfile.open(fileobj=stream,mode='r|gz') as archive:
        for member in archive:
            if member.name not in files:
                continue  # Optical data are not staged or passed to estimation.
            if member.name in seen or not member.isfile() or not 0<member.size<=2*1024*1024:
                raise ValueError('duplicate, unexpected or oversized official sensor file')
            seen.add(member.name)
            with archive.extractfile(member) as data,(folder/member.name).open('xb') as output:
                shutil.copyfileobj(data,output)
    if seen!=files:
        raise ValueError('incomplete publisher frame archive')
    stream.seek(0)


def reference_poses(exposures, stamps, values, body_from_marker, body_from_camera):
    centers=np.searchsorted(stamps,exposures)
    available=np.flatnonzero(centers<len(stamps))
    exact=available[stamps[centers[available]]==exposures[available]]
    inside=available[centers[available]>0]
    interpolated=inside[(stamps[centers[inside]]-stamps[centers[inside]-1])<=MAX_REFERENCE_GAP]
    selected=np.union1d(exact,interpolated)
    result=np.full((len(exposures),4,4),np.nan)
    if len(selected):
        origin=int(stamps[0])
        query=(exposures[selected]-origin).astype(float)
        reference=(stamps-origin).astype(float)
        marker=np.repeat(np.eye(4)[None],len(selected),axis=0)
        marker[:,:3,3]=np.column_stack([np.interp(query,reference,col) for col in values[:,:3].T])
        marker[:,:3,:3]=Slerp(reference,Rotation.from_quat(values[:,3:]))(query).as_matrix()
        result[selected]=marker@np.linalg.inv(body_from_marker)@body_from_camera
    return result


def run(sequence,archive_path,camera_path,marker_path):
    count,nbytes,data_pin,camera_pin,marker_pin=DATA[sequence]
    cv2.setNumThreads(1)
    cv2.setRNGSeed(0)
    with pin_open(camera_path,camera_pin,65536) as f:
        calibration=camera_calibration(json.load(f)['value0'])
    # Check marker calibration hash before estimates but do not read its values until scoring.
    with pin_open(marker_path,marker_pin,65536) as marker_file,pin_open(archive_path,data_pin,nbytes,exact_size=nbytes) as stream:
        with tempfile.TemporaryDirectory(prefix='tumvie-vision-') as scratch:
            root=Path(scratch)
            stage_sensor_files(stream,root,count)
            left,_=table(root/'left_images/image_timestamps_left.txt',1,count)
            right,_=table(root/'right_images/image_timestamps_right.txt',1,count)
            if len(left)!=count or not np.array_equal(left,right):
                raise ValueError('publisher full stereo frame lists differ')
            imu_stamps,raw=table(root/'imu_data.txt',8,30000)
            imu=raw[:,[3,4,5,0,1,2]]
            origin=int(left[0])-2_000_000_000
            exp=left-origin

            def get(index):
                images=[]
                for num,side in enumerate(('left','right')):
                    raw=cv2.imread(str(root/f'{side}_images/{index:05d}.jpg'),cv2.IMREAD_GRAYSCALE)
                    if raw is None or raw.shape!=(1024,1024):
                        raise ValueError('invalid exact publisher stereo image')
                    images.append(cv2.remap(raw,*calibration[2][num],cv2.INTER_LINEAR))
                stamp=int(exp[index])
                return CalibratedFrame(stamp,stamp,200_000,images[0],calibration[1],None,
                                       StereoObservation(images[1],stamp,200_000))

            estimator=runpy.run_path(str(HERE/'qualify-sequence-truth.py'))['estimate_calibrated']
            stamps,estimated,poses,extrinsics,failure,losses,recovery,startup=estimator(
                      left, exp,imu_stamps-origin,imu,calibration,get,preserve_metric_anchor=True)
            estimated=estimated.astype('<i8')
            seal=sha256(estimated.tobytes()+poses.tobytes()).hexdigest()
            with tarfile.open(fileobj=stream,mode='r:gz') as archive:
                member=archive.getmember('mocap_data.txt')
                if not member.isfile() or not 0<member.size<=2*1024*1024:
                    raise ValueError('invalid independent optical pose member')
                local=root/'reference.txt'
                with archive.extractfile(member) as src,local.open('xb') as sink:
                    shutil.copyfileobj(src,sink)
            ref_stamps,values=table(local,8,30000)
            if not np.allclose(np.linalg.norm(values[:,3:],axis=1),1.,rtol=0.,atol=1e-5):
                raise ValueError('invalid independent optical quaternion')
            body_from_marker=json_pose(json.load(marker_file)['value0']['T_imu_marker'])
            truth=reference_poses(stamps,ref_stamps,values,body_from_marker,extrinsics)
            result=score_trajectory(estimated,poses,truth[np.searchsorted(stamps,estimated)],len(stamps))
    return result|dict(passed=result['passed'] and recovery['passed'] and failure is None,
                       input_archive_sha256=data_pin,camera_calibration_sha256=camera_pin,
                       marker_calibration_sha256=marker_pin,sequence='TUM-VIE '+sequence,
                       hardware_attested=False,estimate_sha256_before_reference_access=seal,
                       failure=failure,first_losses=[dict(frame_index=i,reason=r) for i,r in losses[:12]],
                       reference_frames=int(np.isfinite(truth).all(axis=(1,2)).sum()),
                       startup=startup,loss_recovery=recovery)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sequence',choices=tuple(DATA))
    parser.add_argument('archive',type=Path)
    parser.add_argument('camera_calibration',type=Path)
    parser.add_argument('marker_calibration',type=Path)
    args=parser.parse_args(argv)
    try:
        result=run(args.sequence,args.archive,args.camera_calibration,args.marker_calibration)
    except (OSError,ValueError,KeyError,tarfile.TarError,cv2.error) as exc:
        parser.exit(1,f'TUM-VIE public qualification refused: {exc}\n')
    print(json.dumps(result,sort_keys=True,allow_nan=False))
    return 0 if result['passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
