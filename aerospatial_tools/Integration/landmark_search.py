"""Conservative descriptor matching for read-only RGB-D pose recovery."""
import argparse
from contextlib import closing
import json
import math
from pathlib import Path
import sqlite3
from zipfile import BadZipFile
from zlib import error as CompressionError
import numpy as np


MAX_QUERY = 768
MAX_REFERENCE = 8192


def rgbd_features(gray, depth_m, intrinsics):
    """Extract depth-valid ORB observations; skip keypoints outside either array."""
    if (type(gray) is not np.ndarray or gray.ndim != 2 or gray.dtype != np.uint8
            or not 1 <= gray.shape[0] <= 2160 or not 1 <= gray.shape[1] <= 4096
            or type(depth_m) is not np.ndarray or depth_m.shape != gray.shape or depth_m.dtype.kind != 'f'):
        raise ValueError('aligned grayscale and metric depth required')
    return _map_features(gray, intrinsics, lambda pixels:
                         depth_m[pixels[:,1].round().astype(int),pixels[:,0].round().astype(int)])


def stereo_map_features(gray, right, intrinsics, baseline_m):
    """Use existing ambiguity-rejecting sparse stereo at actual ORB pixels."""
    from aerospatial_tools.stereo_depth import feature_depth
    def depths(pixels):
        return np.concatenate([feature_depth(gray, right, block, fx=float(intrinsics[0]),
                                             baseline_m=baseline_m)
                               for block in np.array_split(pixels, (len(pixels)+255)//256)])
    return _map_features(gray, intrinsics, depths)


def _map_features(gray, intrinsics, depths):
    import cv2

    k = np.asarray(intrinsics)
    if k.shape != (4,) or k.dtype.kind not in 'iuf' or not np.isfinite(k).all():
        raise ValueError('invalid pinhole calibration')
    fx, fy, cx, cy = map(float,k)
    if min(fx,fy) <= 0:
        raise ValueError('invalid pinhole calibration')
    keys, features = cv2.ORB_create(nfeatures=MAX_QUERY).detectAndCompute(gray, None)
    if features is None:
        raise ValueError('no descriptors')
    indices, pixels = [], []
    h,w=gray.shape
    for i, key in enumerate(keys):
        x,y=key.pt
        if math.isfinite(x) and math.isfinite(y) and 0 <= round(x) < w and 0 <= round(y) < h:
            indices.append(i)
            pixels.append((x,y))
    if not indices:
        return np.empty((0,3),dtype=float), np.empty((0,32),dtype=np.uint8)
    pixels=np.asarray(pixels,dtype=float)
    z=depths(pixels)
    valid=(z >= .05) & (z <= 100)
    z=z[valid]
    xy=(pixels[valid]-[cx,cy])*z[:,None]/[fx,fy]
    points=np.column_stack((xy,z))
    return points, features[np.asarray(indices,dtype=int)[valid]]


def unique_matching(query, reference, *, symmetric_aliases=False):
    """Mutual best, with independent margin from each runner-up and no bit ties."""
    import cv2
    if len(query)<2 or len(reference)<2:
        return [],0
    matcher=cv2.BFMatcher(cv2.NORM_HAMMING)

    def distinct(a,b):
        accepted={}
        strong_aliases=0
        for candidates in matcher.knnMatch(a,b,k=2):
            if len(candidates)!=2:
                continue
            first, second=candidates
            if first.distance<=40 and second.distance-first.distance>=6 and 4*first.distance<3*second.distance:
                accepted[first.queryIdx]=first.trainIdx
            elif first.distance<=16 and second.distance-first.distance<6:
                strong_aliases+=1
        return accepted,strong_aliases

    forward,aliases=distinct(query,reference)
    backward,reverse_aliases=distinct(reference,query)
    return ([(i,j) for i,j in sorted(forward.items()) if backward.get(j)==i],
            max(aliases,reverse_aliases) if symmetric_aliases else aliases)


def _revision(db):
    return db.total_changes,db.execute('PRAGMA data_version').fetchone()[0]


class NoFeatureMatch(ValueError):
    """A valid reference and query did not support a trustworthy pose."""


class AmbiguousFeatures(ValueError):
    """Strong repeated descriptors could hide another pose in this window."""


def prepare_query(time_ns, points, descriptors, tolerance):
    if (type(time_ns) is not int or not 0 < time_ns < 2**63
            or type(tolerance) not in (float,int) or not .0001 <= tolerance <= 2):
        raise ValueError('invalid feature relocalization observation')
    desc = np.asarray(descriptors)
    xyz = np.asarray(points)
    if (desc.dtype!=np.uint8 or desc.ndim!=2 or desc.shape[1]!=32 or not 8<=len(desc)<=MAX_QUERY
            or xyz.dtype.kind not in 'iuf' or xyz.shape!=(len(desc),3)
            or not np.isfinite(xyz).all() or np.abs(xyz.astype(float)).max()>100000):
        raise ValueError('invalid depth-valid features')
    return np.ascontiguousarray(xyz,dtype=float),np.ascontiguousarray(desc)



def solve_features(time_ns, xyz, desc, world, database, tolerance):
    from aerospatial_tools.metric_slam import Registration, _register
    pairs,aliases=unique_matching(np.ascontiguousarray(desc),database)
    # An exact or near-exact duplicated visual pattern is not simply a
    # negative match if it could obscure an alternative candidate.
    if aliases>=max(8,math.ceil(.25*len(desc))) and aliases>=len(pairs):
        raise AmbiguousFeatures('insufficient unambiguous support: strongly repeated descriptors')
    if len(pairs)<max(8,math.ceil(.10*len(desc))):
        raise NoFeatureMatch('insufficient unambiguous descriptor matches')
    q,r=np.asarray(pairs).T
    try:
        rotation,position,mask,rms=_register(xyz[q],world[r],min(tolerance,.08))
    except ValueError as exc:
        raise NoFeatureMatch(str(exc)) from exc
    inliers=int(mask.sum())
    if inliers < max(8,math.ceil(.70*len(pairs)),math.ceil(.10*len(desc))):
        raise NoFeatureMatch('insufficient feature relocalization consensus')
    # Ensure the inlier geometry spans two metric axes, rather than one
    # tiny patch fitting a plausible but effectively unobservable pose.
    for cloud in (xyz[q][mask],world[r][mask]):
        extent=np.linalg.svd(cloud-cloud.mean(axis=0),compute_uv=False)/math.sqrt(inliers)
        if extent[1]<.04:
            raise NoFeatureMatch('feature relocalization has insufficient spatial support')
    return Registration(time_ns,rotation,position,inliers,len(desc)-inliers,0,rms)


def recover_features(db, time_ns, points, descriptors, *, calibration, bounds=None, tolerance=.08):
    """Validate and match one calibrated observation against a read snapshot."""
    if db.in_transaction or type(calibration) is not str or not 1 <= len(calibration) <= 128:
        raise ValueError('invalid feature relocalization observation')
    xyz,desc=prepare_query(time_ns,points,descriptors,tolerance)
    condition, params = '', ()
    if bounds is not None:
        area=np.asarray(bounds)
        if (area.dtype.kind not in 'iuf' or area.shape!=(2,3) or not np.isfinite(area).all()
                or np.abs(area.astype(float)).max()>1e7 or not (area[0]<area[1]).all()):
            raise ValueError('invalid world-frame search bounds')
        condition=' AND x BETWEEN ? AND ? AND y BETWEEN ? AND ? AND z BETWEEN ? AND ?'
        params=tuple(map(float,area.T.ravel()))
    db.execute('BEGIN')
    try:
        revision=_revision(db)
        row=db.execute('SELECT calibration FROM metric_info WHERE id=1').fetchone()
        if row is None or row[0]!=calibration:
            raise ValueError('relocalization calibration mismatch')
        table='confirmed_points' if db.execute("SELECT 1 FROM visual_review LIMIT 1").fetchone() else 'metric_points'
        reference=db.execute("SELECT x,y,z,CASE WHEN typeof(descriptor)='blob' AND length(descriptor)=32 "
                             f"THEN descriptor END FROM {table} "
                                  'WHERE descriptor IS NOT NULL AND hits>=2'+condition
                                  +' ORDER BY id LIMIT ?',(*params,MAX_REFERENCE+1)).fetchall()
    finally:
        db.rollback()
    if len(reference)>MAX_REFERENCE:
        raise ValueError('relocalization search exceeds reference capacity; provide trusted bounds')
    if any(type(row[3]) is not bytes or len(row[3])!=32 for row in reference):
        raise ValueError('invalid stored relocalization descriptor')
    if len(reference)<8:
        raise ValueError('insufficient verified reference landmarks')
    world=np.asarray([row[:3] for row in reference],dtype=float)
    if not np.isfinite(world).all() or np.abs(world).max()>1e7:
        raise ValueError('invalid stored relocalization geometry')
    database=np.frombuffer(b''.join(row[3] for row in reference),dtype=np.uint8).reshape(-1,32)
    result=solve_features(time_ns,xyz,desc,world,database,tolerance)
    if _revision(db)!=revision:
        raise ValueError('map changed during relocalization; retry')
    return result


def main():
    from aerospatial_tools.camera_stream import _archive
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('map',type=Path,help='existing metric map database, opened read-only')
    parser.add_argument('frame',type=Path,help='NPZ containing luma, depth_m and intrinsics')
    parser.add_argument('--calibration',required=True)
    parser.add_argument('--time-ns',type=int,required=True)
    parser.add_argument('--tolerance-m',type=float,default=.08)
    parser.add_argument('--bounds',type=float,nargs=6,metavar=('X0','Y0','Z0','X1','Y1','Z1'))
    args=parser.parse_args()
    try:
        if not args.map.is_file():
            raise ValueError('metric map file does not exist')
        with _archive(args.frame,({'luma','depth_m','intrinsics'},)) as data:
            points,desc=rgbd_features(data['luma'],data['depth_m'],data['intrinsics'])
        uri=args.map.resolve().as_uri()+'?mode=ro'
        with closing(sqlite3.connect(uri,uri=True)) as db:
            candidate=recover_features(db,args.time_ns,points,desc,calibration=args.calibration,
                                       tolerance=args.tolerance_m,
                                       bounds=np.asarray(args.bounds).reshape(2,3) if args.bounds else None)
    except (ValueError, OSError, EOFError, sqlite3.Error, BadZipFile, CompressionError) as exc:
        parser.error(str(exc))
    print(json.dumps(dict(schema='aerospatial.metric-relocalization/1',mode='read-only-recovery-candidate',
                          calibration=args.calibration,time_ns=str(candidate.timestamp_ns),
                          frame='first-sensor-meters',position_m=candidate.position.tolist(),
                          rotation=candidate.rotation.tolist(),inliers=candidate.inliers,
                          unmatched_or_rejected=candidate.rejected,rms_m=candidate.rms_m),allow_nan=False))


if __name__=='__main__':
    main()
