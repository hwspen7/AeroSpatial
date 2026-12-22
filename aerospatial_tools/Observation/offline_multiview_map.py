"""Passive recorded-image multi-view local reconstruction with landmark resection.

Uses nominal intrinsics and arbitrary monocular scale. It maintains common 3D
landmark identities over successive images, admits camera resection only after
held-out image reprojection, and starts a new local component on loss.
"""
from __future__ import annotations
import argparse,json
from pathlib import Path
from hashlib import file_digest
import cv2
import numpy as np

from aerospatial_tools.Mapping.visual_geometry import solve_camera_pose,triangulate_observations
from aerospatial_tools.VisualFrontend.aerial_frontend import _flow,MAX_FEATURES,MIN_INLIERS
from aerospatial_tools.Observation.offline_relative_reconstruction import carry_tracks
from aerospatial_tools.Observation.offline_relative_map import mutual_pixel_matches,project,MAX_HOLDOUT_REPROJECTION_PX
from aerospatial_tools.Observation.offline_recorded_fusion import _rotation,unit

from aerospatial_tools.Observation.consumer_fusion import MAX_AGE_NS,SECOND

RECOVERY_WINDOW_S=2*MAX_AGE_NS/SECOND

MAX_COMPONENT_POINTS=100000  # Existing local scene read capacity.


def checked_resection(xyz,pixels,k):
    xyz=np.asarray(xyz,float);pixels=np.asarray(pixels,float)
    if len(xyz)<MIN_INLIERS or len(xyz)!=len(pixels):return None
    test=np.arange(len(xyz))%3==0;train=~test
    result=solve_camera_pose(xyz[train],pixels[train],k,minimum_inliers=12,
                             reprojection_threshold=MAX_HOLDOUT_REPROJECTION_PX)
    if result is None:return None
    cam=xyz@result.rotation.T+result.translation
    err=np.linalg.norm(project(k,cam)-pixels,axis=1)
    held=err[test]
    if len(held)<8 or not np.isfinite(held).all():return None
    p95=float(np.quantile(held,.95))
    if p95>MAX_HOLDOUT_REPROJECTION_PX:return None
    keep=err<=MAX_HOLDOUT_REPROJECTION_PX
    if np.count_nonzero(keep)<MIN_INLIERS:return None
    return result.rotation,result.translation,keep,p95


def seed_component(row,patch):
    if row["status"]!="relative" or patch is None or patch["accepted"]<MIN_INLIERS:return None
    r=_rotation(row["nominal_relative_rotation"]);t=unit(np.asarray(row["translation_unit_direction"],float))
    if t is None:return None
    points=np.asarray(patch["points"],float)
    return {"first_frame":row["first_frame"],"last_frame":row["second_frame"],
            "coordinate_frame":"component-first-camera-arbitrary-unit","landmarks":points.tolist(),
            "poses":[{"frame":row["first_frame"],"rotation":np.eye(3).tolist(),"translation":[0.,0.,0.],"method":"unit-baseline-seed","landmark_ids":list(range(len(points))),"pixels":list(patch["first_pixels"])},
                     {"frame":row["second_frame"],"rotation":r.tolist(),"translation":t.tolist(),"method":"unit-baseline-seed","landmark_ids":list(range(len(points))),"pixels":list(patch["second_pixels"])}],
            "_ids":np.arange(len(points)),"_pixels":np.asarray(patch["second_pixels"],float),"_r":r,"_t":t}


def descriptor_relocalization(old_image,new_image,pixels):
    orb=cv2.ORB_create(nfeatures=MAX_FEATURES)
    keypoints=[cv2.KeyPoint(float(x),float(y),31.,-1.,0.,0,i) for i,(x,y) in enumerate(pixels)]
    a,da=orb.compute(old_image,keypoints)
    b,db=orb.detectAndCompute(new_image,None)
    if da is None or db is None or min(len(da),len(db))<2:return np.array([],int),np.empty((0,2))
    matcher=cv2.BFMatcher(cv2.NORM_HAMMING)
    def ratio(x,y):
        return {pair[0].queryIdx:pair[0].trainIdx for pair in matcher.knnMatch(x,y,k=2)
                if len(pair)==2 and pair[0].distance<.72*pair[1].distance}
    ab,ba=ratio(da,db),ratio(db,da)
    pairs=[(a[i].class_id,b[j].pt) for i,j in ab.items() if ba.get(j)==i]
    return np.array([i for i,_ in pairs],int),np.array([q for _,q in pairs],float).reshape(-1,2)


def extend(component,old_image,new_image,frame,k):
    u,v=carry_tracks(old_image,new_image,component["_pixels"])
    matches=mutual_pixel_matches(u,component["_pixels"])
    method="heldout-landmark-resection"
    result=None
    if len(matches)>=MIN_INLIERS:
        j,i=np.asarray(matches).T
        ids=component["_ids"][i];xyz=np.asarray(component["landmarks"],float)[ids];uv=v[j]
        result=checked_resection(xyz,uv,k)
    if result is None:
        i,uv=descriptor_relocalization(old_image,new_image,component["_pixels"])
        if len(i)<MIN_INLIERS:return False
        ids=component["_ids"][i];xyz=np.asarray(component["landmarks"],float)[ids]
        result=checked_resection(xyz,uv,k)
        method="heldout-descriptor-relocalization"
    if result is None:return False
    r,t,keep,p95=result
    ids,uv=ids[keep],uv[keep]
    # Add fresh two-view points in the already linked local coordinate system.
    a,b,_=_flow(old_image,new_image)
    if len(a) and len(uv)<MAX_FEATURES and len(component["landmarks"])<MAX_COMPONENT_POINTS:
        nearest=np.min(np.sum(np.square(b[:,None,:]-uv[None,:,:]),axis=2),axis=1)
        good=nearest>1.
        a,b=a[good],b[good]
        if len(a):
            first_projection=k@np.c_[component["_r"],component["_t"]];second_projection=k@np.c_[r,t]
            points,indices=triangulate_observations(a,b,first_projection,second_projection)
            limit=min(MAX_FEATURES-len(ids),MAX_COMPONENT_POINTS-len(component["landmarks"]),len(points))
            start=len(component["landmarks"])
            component["landmarks"].extend(points[:limit].tolist())
            # Keep the measured source pixel as well as the destination.
            # The active tracker still advances with destination pixels only.
            inserted=np.arange(start,start+limit)
            chosen=np.asarray(indices,dtype=int)[:limit]
            previous=component["poses"][-1]
            previous["landmark_ids"].extend(inserted.tolist())
            previous["pixels"].extend(a[chosen].tolist())
            ids=np.r_[ids,inserted]
            uv=np.vstack((uv,b[chosen]))
    component["_ids"]=ids;component["_pixels"]=uv;component["_r"]=r;component["_t"]=t
    component["last_frame"]=frame
    component["poses"].append({"frame":frame,"rotation":r.tolist(),"translation":t.tolist(),
                               "method":method,"holdout_p95_px":p95,"tracked_landmarks":int(np.count_nonzero(keep)),"landmark_ids":ids.tolist(),"pixels":uv.tolist()})
    return True


def clean(component):
    return {k:v for k,v in component.items() if not k.startswith("_")}


def within_recovery_window(previous_pts,current_pts):
    return 0<current_pts-previous_pts<RECOVERY_WINDOW_S


def run(directory,*,recover=False,visual_name='relative-geometry-original-resolution.json',patch_name='relative-3d-patches-with-correspondences.json'):
    visual=json.loads((directory/visual_name).read_text())
    data=json.loads((directory/patch_name).read_text())
    timeline=json.loads((directory/"video-timeline.json").read_text())
    with (directory/"video.mp4").open("rb") as f:digest=file_digest(f,"sha256").hexdigest()
    if len({digest,visual["source_sha256"],data["source_sha256"],timeline["source_sha256"]})!=1:
        raise ValueError("mismatched source")
    k=np.asarray(visual["nominal_intrinsics"]);w=visual["width"];h=round(k[1,2]*2+1)
    patch_index={(r["first_frame"],r["second_frame"]):r for r in data["patches"]}
    edges={r["second_frame"]:r for r in visual["rows"]}
    needed={i for r in visual["rows"] for i in (r["first_frame"],r["second_frame"])}
    capture=cv2.VideoCapture(str(directory/"video.mp4"));i=0;previous=None;current=None;parts=[];attempts=0;accepted=0;anchor=None;pending=[];recovered_gaps=0
    try:
        while True:
            ok,img=capture.read()
            if not ok:break
            idx=i;i+=1
            if idx not in needed:continue
            gray=cv2.cvtColor(cv2.resize(img,(w,h),interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2GRAY)
            if previous is not None and idx in edges:
                row=edges[idx]
                if row["first_frame"]!=previous[0]:raise ValueError("missing previous source image")
                succeeded=False
                if current is not None:
                    attempts+=1
                    old=anchor if recover else previous
                    succeeded=extend(current,old[1],gray,idx,k)
                    if succeeded:
                        accepted+=1
                        if pending:
                            recovered_gaps+=1
                            parts.extend(clean(x) for x in pending)
                            pending=[]
                        anchor=(idx,gray)
                if not succeeded:
                    seed=seed_component(row,patch_index.get((row["first_frame"],idx)))
                    if recover and current is not None and within_recovery_window(timeline["presentation_seconds"][anchor[0]],timeline["presentation_seconds"][idx]):
                        if seed is not None:pending.append(seed)
                    else:
                        if current is not None:parts.append(clean(current))
                        parts.extend(clean(x) for x in pending); pending=[]
                        current=seed
                        anchor=(idx,gray) if current is not None else None
            previous=(idx,gray)
            if attempts and attempts%40==0:print("resection_attempts",attempts,"accepted",accepted,flush=True)
    finally:capture.release()
    if current is not None:parts.append(clean(current))
    parts.extend(clean(x) for x in pending)
    parts.sort(key=lambda c:c["first_frame"])
    if i!=len(timeline["presentation_seconds"]):raise ValueError("incomplete native decode")
    return {"scope":"multi-view unscaled passive local reconstruction","source_sha256":digest,
            "components":parts,"component_count":len(parts),"resection_attempts":attempts,"resection_accepted":accepted,
            "recovered_gaps":recovered_gaps,"unique_pose_frames":len({x["frame"] for p in parts for x in p["poses"]}),"landmarks":sum(len(p["landmarks"]) for p in parts),"poses":sum(len(p["poses"]) for p in parts),
            "largest_component_poses":max((len(p["poses"]) for p in parts),default=0),
            "global_relative_connectivity":int(len(parts)==1 and len(parts[0]["poses"])==len(needed)) if parts else 0,
            "metric_map":0,"independent_reference":0}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("recording",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--recover",action="store_true");p.add_argument("--visual",default="relative-geometry-original-resolution.json");p.add_argument("--patches",default="relative-3d-patches-with-correspondences.json");a=p.parse_args()
    if any(Path(n).name!=n for n in (a.visual,a.patches)):raise ValueError("input names must be local")
    r=run(a.recording,recover=a.recover,visual_name=a.visual,patch_name=a.patches)
    with a.output.open("x") as f:json.dump(r,f,allow_nan=False)
    print(json.dumps({k:v for k,v in r.items() if k!="components"}))

if __name__=="__main__":main()
