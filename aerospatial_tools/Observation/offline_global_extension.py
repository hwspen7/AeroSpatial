"""Seek a longer baseline for previously unplaced original points."""
from collections import Counter, defaultdict
from hashlib import file_digest
import json
from pathlib import Path

import cv2
import numpy as np

from aerospatial_tools.Observation.offline_sparse_bundle import State, projection
from aerospatial_tools.Observation.offline_global_review import triangulated
from aerospatial_tools.Observation.offline_global_map import validate_restoration, write_points, write_json
from aerospatial_tools.Observation.offline_global_tracks import read
from aerospatial_tools.VisualFrontend.aerial_frontend import _inside


def follow(a, b, xy, init):
    opts = dict(flags=cv2.OPTFLOW_USE_INITIAL_FLOW)
    v, ok, _ = cv2.calcOpticalFlowPyrLK(a, b, xy, init.copy(), **opts)
    if v is None or ok is None:
        return np.empty(0, int), xy[:0]
    ids = np.flatnonzero((ok.ravel() > 0) & _inside(v, b.shape))
    if not len(ids):
        return ids, xy[:0]
    back, ok, _ = cv2.calcOpticalFlowPyrLK(b, a, v[ids], xy[ids].copy(), **opts)
    if back is None or ok is None:
        return ids[:0], xy[:0]
    ids = ids[(ok.ravel()>0) & (np.linalg.norm(xy[ids]-back,axis=1) < .7)]
    return ids, v[ids]


def grow(images, state, k, tracks, sign):
    active = np.arange(len(tracks))
    idx = -1 if sign == 1 else 0
    i = tracks[0][idx][0]
    for _ in range(7):
        j = i+sign
        if not len(active) or j not in images:
            break
        xy = np.array([tracks[n][idx][1] for n in active], np.float32)
        h = k@state.rotations[j]@state.rotations[i].T@np.linalg.inv(k)
        initial = cv2.perspectiveTransform(xy[:, None], h)[:, 0]
        take, pts = follow(images[i],images[j],xy,initial)
        active = active[take]
        for n, p in zip(active, pts):
            if sign == 1:
                tracks[n].append((j,p))
            else:
                tracks[n].insert(0,(j,p))
        i = j


def review(state, tracks, first, last):
    n = np.array(list(map(len,tracks)))
    a = np.cumsum(n)-n
    b = a+n-1
    i = np.array([idx for t in tracks for idx,_ in t])
    uv = np.array([xy for t in tracks for _,xy in t],float)
    j = np.repeat(np.arange(len(n)),n)
    x, valid = triangulated(state,i,uv,a,b)
    pred, depth = projection(state,i,x[j])
    both = (i[a]<first) & (i[b]>last)
    worst = np.zeros(len(n))
    np.maximum.at(worst,j,np.linalg.norm(pred-uv,axis=1))
    behind = np.bincount(j, weights=(depth<=0))>0
    result = []
    for l in range(len(n)):
        if not both[l]:
            reason = 'missing-sided-support'
        elif not valid[l] or behind[l]:
            reason = 'endpoint-geometry'
        elif not worst[l] <= 2:
            reason = 'interior-transfer'
        else:
            result.append(dict(reason='extended',xyz=x[l].tolist(),max_px=float(worst[l]),
                               start=int(i[a[l]]),end=int(i[b[l]]),views=int(n[l])))
            continue
        result.append(dict(reason=reason))
    return result


def run(d, restored, folder):
    source = json.loads(restored.read_text())
    k = np.asarray(read(d,'relative-geometry-original-resolution')['nominal_intrinsics'])
    validate_restoration(read(d,'relative-multiview-map-observations'),source,k)
    summary = read(folder,'summary')
    with (d/'video.mp4').open('rb') as stream:
        if file_digest(stream,'sha256').hexdigest() != summary['source_sha256'] or (
                summary['source_sha256'] != source['source_sha256']):
            raise ValueError('different recording')
    poses = read(folder,'cameras')['poses']
    index = {r['frame']: i for i,r in enumerate(poses)}
    lens = summary['lens']
    s = State(np.array([p['rotation_world_to_camera'] for p in poses]),
              np.array([p['center'] for p in poses]),
              np.array([lens['focal_px'],lens['k1'],lens['k2']]),k[:2,2])
    k[0,0] = k[1,1] = s.lens[0]
    records = read(folder,'legacy-disposition')
    pending = {(r['component'],r['landmark']): [] for r in records if r['reason'] != 'provisional'}
    for c, part in enumerate(source['components']):
        for pose in part['poses']:
            for p, uv in zip(pose['landmark_ids'],pose['pixels']):
                if (c,p) in pending:
                    pending[c,p].append((index[pose['frame']],uv))
    jobs = defaultdict(list)
    for key,t in pending.items():
        if len(t) < 2:
            raise ValueError('original measurements missing')
        jobs[t[0][0],t[-1][0]].append(key)
    by_end = defaultdict(list)
    for lo,hi in jobs:
        by_end[min(hi+7,len(poses)-1)].append((lo,hi))
    images, checks = {}, []
    cap = cv2.VideoCapture(str(d/'video.mp4'))
    cv2.setNumThreads(4)
    try:
        for f in range(max(index)+1):
            if not cap.grab():
                raise ValueError('incomplete video')
            if f not in index:
                continue
            n = index[f]
            ok,img = cap.retrieve()
            if not ok:
                raise ValueError('decode failure')
            images[n] = cv2.cvtColor(img,cv2.COLOR_BGR2GRAY)
            for lo,hi in by_end[n]:
                keys = jobs[lo,hi]
                tracks = [pending[k] for k in keys]
                for sign in (-1,1):
                    grow(images,s,k,tracks,sign)
                for (c,p), row in zip(keys,review(s,tracks,lo,hi)):
                    checks.append(dict(row,component=c,landmark=p))
            images = {u:im for u,im in images.items() if u>=n-14-max((y-x for x,y in jobs),default=0)}
    finally:
        cap.release()
    if len(checks) != len(pending):
        raise ValueError('incomplete review')
    good = [r for r in checks if r['reason']=='extended']
    pts = np.array([r['xyz'] for r in good]).reshape(-1,3)
    original = {r['component'] for r in records if r['reason']=='provisional'}
    gained = sorted({r['component'] for r in good}-original)
    report = dict(checked=len(checks),counts=dict(Counter(r['reason'] for r in checks)),
                  additional_components=gained,independent_validation=0,checks=checks)
    write_json(folder/'extension.json',report)
    write_points(folder/'extended-provisional.ply',pts,np.tile([244,183,85],(len(pts),1)))
    return {k:v for k,v in report.items() if k!='checks'}


if __name__=='__main__':
    import sys
    print(run(*map(Path,sys.argv[1:])))
