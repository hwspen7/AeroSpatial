#!/usr/bin/env python3
"""Preflight independent optical reference for a pinned public stereo/IMU recording."""
import argparse
from bisect import bisect_left
import csv
from hashlib import sha256
from io import TextIOWrapper
import json
import math
import os
from pathlib import Path, PurePosixPath
import stat
import tarfile


ARCHIVE='dataset-room6_512_16'
ARCHIVE_BYTES=1_598_576_640
ARCHIVE_SHA256='3183e404e1d24bb8cea29ab6e4e69a69a5f88a68dac6c2ab7f67b6ac86d62827'
MAX_REFERENCE_GAP_NS=20_000_000
MAX_IMU_GAP_NS=50_000_000
MAX_TIMESTAMP=(1<<63)-1


def verify_bytes(stream):
    before=os.fstat(stream.fileno())
    if not stat.S_ISREG(before.st_mode) or before.st_size!=ARCHIVE_BYTES:
        raise ValueError('expected the exact pinned official TAR size')
    fingerprint=sha256()
    for block in iter(lambda:stream.read(1024*1024),b''):
        fingerprint.update(block)
    after=os.fstat(stream.fileno())
    if fingerprint.hexdigest()!=ARCHIVE_SHA256 or _identity(before)!=_identity(after):
        raise ValueError('official TAR does not match the frozen SHA-256')
    stream.seek(0)
    return _identity(after)


def _identity(info):
    return info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns


def _members(archive,root):
    files={}
    inert_aliases={f'dso/cam{i}/images':f'../../mav0/cam{i}/data' for i in (0,1)}
    for member in archive:
        if len(files)>=20_000:
            raise ValueError('too many TAR entries')
        name=PurePosixPath(member.name)
        if (not name.parts or name.parts[0]!=root or '..' in name.parts or '\\' in member.name
                or ':' in member.name):
            raise ValueError('unexpected path or nonregular TAR member')
        key='/'.join(name.parts[1:])
        # Publisher exposes the DSO layout through inert image aliases; never
        # extract, dereference or use them for image or metadata admission.
        expected_alias=member.issym() and inert_aliases.get(key)==member.linkname
        if not (member.isdir() or member.isfile() or expected_alias):
            raise ValueError('unexpected path or nonregular TAR member')
        if key in files:
            raise ValueError('duplicate TAR member')
        files[key]=member
    return files


def _table(archive,files,name,columns,limit):
    member=files[name]
    if not member.isfile() or not 0<member.size<=8*1024*1024:
        raise ValueError('invalid timestamp table size or type')
    rows=[]
    with TextIOWrapper(archive.extractfile(member),encoding='ascii',newline='') as stream:
        for row in csv.reader(stream):
            if not row or row[0].startswith('#'):
                continue
            if len(row)!=columns or len(rows)>=limit or len(row[0])>19 or not row[0].isdigit():
                raise ValueError('invalid source timestamp table row')
            stamp=int(row[0])
            if not 0<stamp<=MAX_TIMESTAMP or rows and rows[-1][0]>=stamp:
                raise ValueError('source timestamp table is not strictly ordered')
            rows.append((stamp,row[1:]))
    if len(rows)<2:
        raise ValueError('insufficient timestamp coverage')
    return rows


def _numbers(rows, *, pose=False):
    for _,values in rows:
        numbers=[float(value) for value in values]
        if not all(math.isfinite(x) for x in numbers):
            raise ValueError('nonfinite inertial or independent pose observation')
        if pose and abs(sum(x*x for x in numbers[3:])-1)>1e-6:
            raise ValueError('invalid independent rotation quaternion')


def _brackets(frames,samples,maximum_gap):
    covered=head=tail=oversized=0
    for stamp in frames:
        i=bisect_left(samples,stamp)
        if i<len(samples) and samples[i]==stamp:
            covered+=1
        elif i==0:
            head+=1
        elif i==len(samples):
            tail+=1
        elif samples[i]-samples[i-1]>maximum_gap:
            oversized+=1
        else:
            covered+=1
    return covered,head,tail,oversized


def inventory(archive,root):
    """Report corpus sufficiency, never an estimated trajectory or accuracy pass."""
    files=_members(archive,root)
    paths=[_table(archive,files,f'mav0/cam{i}/data.csv',2,10_000) for i in (0,1)]
    frames=[timestamp for timestamp,_ in paths[0]]
    if frames!=[timestamp for timestamp,_ in paths[1]]:
        raise ValueError('published stereo frame timestamps disagree')
    for i,rows in enumerate(paths):
        for stamp,(filename,) in rows:
            image=files.get(f'mav0/cam{i}/data/{filename}')
            if (filename!=str(stamp)+'.png' or image is None or not image.isfile()
                    or not 0<image.size<=2*1024*1024):
                raise ValueError('published stereo image list disagrees with archive bytes')
    refs=_table(archive,files,'dso/gt_imu.csv',8,200_000)
    _numbers(refs,pose=True)
    mocap_equivalent=None
    if 'mav0/mocap0/data.csv' in files:
        raw=_table(archive,files,'mav0/mocap0/data.csv',8,200_000)
        _numbers(raw,pose=True)
        mocap_equivalent=raw==refs
    imu=_table(archive,files,'mav0/imu0/data.csv',7,200_000)
    _numbers(imu)
    calibration=files['dso/camchain.yaml']
    if not calibration.isfile() or not 0<calibration.size<=65536:
        raise ValueError('invalid geometric camera/IMU calibration member')
    with archive.extractfile(calibration) as calibration_file:
        calibration_digest=sha256(calibration_file.read()).hexdigest()
    reference_stamps=[ts for ts,_ in refs]
    imu_stamps=[ts for ts,_ in imu]
    covered,head,tail,oversized=_brackets(frames,reference_stamps,MAX_REFERENCE_GAP_NS)
    imu_covered,*_=_brackets(frames,imu_stamps,MAX_IMU_GAP_NS)
    return dict(stereo_frames=len(frames),independent_reference_rows=len(refs),imu_rows=len(imu),
                first_camera_ns=str(frames[0]),last_camera_ns=str(frames[-1]),
                first_reference_ns=str(reference_stamps[0]),last_reference_ns=str(reference_stamps[-1]),
                independently_bracketed_frames=covered,missing_reference_head=head,missing_reference_tail=tail,
                oversized_reference_brackets=oversized,max_reference_bracket_ns=MAX_REFERENCE_GAP_NS,
                imu_bracketed_frames=imu_covered,complete_independent_reference=covered==len(frames),
                mocap_and_imu_pose_export_match=mocap_equivalent,camera_calibration_sha256=calibration_digest,
                passed=covered==len(frames) and imu_covered==len(frames),trajectory_qualified=False)


def run(path):
    if path.is_symlink():
        raise ValueError('supply the official TAR rather than a symlink')
    with path.open('rb') as stream:
        identity=verify_bytes(stream)
        with tarfile.open(fileobj=stream,mode='r:') as archive:
            results=inventory(archive,ARCHIVE)
        if identity!=_identity(os.fstat(stream.fileno())):
            raise ValueError('official TAR changed while being inventoried')
    return results|dict(dataset=ARCHIVE,archive_sha256=ARCHIVE_SHA256)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive',type=Path)
    args=parser.parse_args()
    try:
        result=run(args.archive)
    except (OSError,ValueError,KeyError,UnicodeError,csv.Error,tarfile.TarError) as exc:
        parser.exit(1,f'Public corpus intake refused: {exc}\n')
    print(json.dumps(result,sort_keys=True))
    return 0 if result['passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
