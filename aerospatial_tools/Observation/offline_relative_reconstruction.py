"""Offline, pair-local 3D geometry on nominal recorded camera intrinsics.

A unit translation baseline is arbitrary scale. Patches stay separate rather
than inventing global continuity or a surveyed metric map.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from hashlib import sha256

import cv2
import numpy as np

from aerospatial_tools.Mapping.visual_geometry import triangulate_observations
from aerospatial_tools.VisualFrontend.aerial_frontend import _flow, _descriptors, _inside, MAX_FEATURES
from aerospatial_tools.Observation.offline_recorded_fusion import _rotation, _vector, unit


def carry_tracks(a,b,seed_pixels):
    if not len(seed_pixels):
        return np.empty((0,2)),np.empty((0,2))
    p=np.asarray(seed_pixels,dtype=np.float32).reshape(-1,1,2)[:MAX_FEATURES]
    q,ok,_=cv2.calcOpticalFlowPyrLK(a,b,p,None)
    if q is None or ok is None:return np.empty((0,2)),np.empty((0,2))
    good=(ok.ravel()>0)&_inside(q[:,0],a.shape)
    p,q=p[good],q[good]
    if not len(p):return np.empty((0,2)),np.empty((0,2))
    back,valid,_=cv2.calcOpticalFlowPyrLK(b,a,q,None)
    if back is None or valid is None:return np.empty((0,2)),np.empty((0,2))
    keep=(valid.ravel()>0)&(np.linalg.norm((p-back)[:,0],axis=1)<.7)
    return p[keep,0].astype(float),q[keep,0].astype(float)


def reconstruct_pair(a,b,k,rotation,direction,seed_pixels=()):
    r=_rotation(rotation)
    t=unit(_vector(direction,(3,)))
    if t is None: raise ValueError("invalid zero baseline")
    first_projection=k@np.c_[np.eye(3),np.zeros(3)]
    second_projection=k@np.c_[r,t]
    carried_u,carried_v=carry_tracks(a,b,seed_pixels)
    for name,method in (("flow",_flow),("descriptors",_descriptors)):
        u,v,_=method(a,b)
        if len(carried_u):
            if len(u):
                dis=np.sum(np.square(u[:,None,:]-carried_u[None,:,:]),axis=2)
                distinct=np.min(dis,axis=1)>1.0
                u,v=u[distinct],v[distinct]
            u=np.concatenate((carried_u,u))[:MAX_FEATURES]
            v=np.concatenate((carried_v,v))[:MAX_FEATURES]
        if not len(u): continue
        xyz,indices=triangulate_observations(u,v,first_projection,second_projection)
        if len(xyz):
            # A unit baseline is explicitly not a metric scale.
            return {"tracker":name,"points":xyz.tolist(),"first_pixels":u[list(indices)].tolist(),"second_pixels":v[list(indices)].tolist(),"accepted":len(indices),"candidate_tracks":len(u)}
    return {"tracker":"none","points":[],"first_pixels":[],"second_pixels":[],"accepted":0,"candidate_tracks":0}


def run(directory,visual_name,*,carry=False):
    visual=json.loads((directory/visual_name).read_text())
    timeline=json.loads((directory/"video-timeline.json").read_text())
    video=directory/"video.mp4"
    digest=sha256()
    with video.open("rb") as src:
        for block in iter(lambda:src.read(2**20),b""): digest.update(block)
    if digest.hexdigest()!=visual["source_sha256"] or digest.hexdigest()!=timeline["source_sha256"]:
        raise ValueError("video source identity mismatch")
    k=np.asarray(visual["nominal_intrinsics"],float)
    width=int(visual.get("width",round(k[0,2]*2+1)))
    height=round(k[1,2]*2+1)
    rows=[r for r in visual["rows"] if r["status"]=="relative"]
    needed={r["first_frame"] for r in rows}
    ends={r["second_frame"]:r for r in rows}
    cap=cv2.VideoCapture(str(video)); frames={}; i=0; patches=[]; previous_patch=None
    try:
        while True:
            ok,image=cap.read()
            if not ok:break
            idx=i;i+=1
            if idx not in needed and idx not in ends: continue
            gray=cv2.cvtColor(cv2.resize(image,(width,height),interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2GRAY)
            if idx in ends:
                r=ends[idx]; first=frames.pop(r["first_frame"],None)
                if first is None: raise ValueError("missing first image")
                seeds=previous_patch["second_pixels"] if carry and previous_patch is not None and previous_patch["second_frame"]==r["first_frame"] else ()
                cloud=reconstruct_pair(first,gray,k,r["nominal_relative_rotation"],r["translation_unit_direction"],seeds)
                patches.append({"first_frame":r["first_frame"],"second_frame":idx,
                                "coordinate_frame":"first-camera-unit-baseline",**cloud})
                previous_patch=patches[-1]
                if len(patches)%40==0: print("patches",len(patches),"points",sum(x["accepted"] for x in patches),flush=True)
            if idx in needed: frames[idx]=gray
    finally:cap.release()
    if i!=len(timeline["presentation_seconds"]) or len(patches)!=len(rows):
        raise ValueError("incomplete original video")
    return {"scope":"unscaled independent pair-local reconstruction hypothesis",
            "source_sha256":digest.hexdigest(),"patches":patches,
            "patch_count":len(patches),"nonempty_patches":sum(x["accepted"]>0 for x in patches),
            "points":sum(x["accepted"] for x in patches),
            "global_merge":0,"metric_map":0,"calibrated_intrinsics":0}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("recording",type=Path); p.add_argument("visual");p.add_argument("output",type=Path);p.add_argument("--carry",action="store_true")
    a=p.parse_args()
    if Path(a.visual).name!=a.visual:raise ValueError("visual input must be a local name")
    r=run(a.recording,a.visual,carry=a.carry)
    with a.output.open("x") as f:json.dump(r,f,allow_nan=False)
    print(json.dumps({k:v for k,v in r.items() if k!="patches"}))

if __name__=="__main__":main()
