"""Register unscaled multiview components through a shared source image.

Registration correspondences are identified in the common image, then validated
against different images in both components. A shared sight ray alone never
authorizes a scale transform.
"""
from __future__ import annotations
import argparse,json
from hashlib import file_digest
import cv2
from pathlib import Path
import numpy as np
from aerospatial_tools.Observation.offline_fragment_registration import alignment,graph_components,from_component,image_matches
from aerospatial_tools.Observation.offline_relative_map import mutual_pixel_matches,project,optimize_scale_on_training,MAX_HOLDOUT_REPROJECTION_PX
from aerospatial_tools.VisualFrontend.aerial_frontend import MIN_INLIERS


def camera_view(pose):
    r=np.asarray(pose["rotation"],float);t=np.asarray(pose["translation"],float)
    return {"camera_to_component_rotation":r.T.tolist(),"camera_origin":(-r.T@t).tolist(),
            "component_units_per_camera_unit":1.}


def indexed(pose):
    return dict(zip(pose["landmark_ids"],pose["pixels"]))


def select_views(part,common,ids):
    choices=[]
    for pose in part["poses"]:
        if pose["frame"]==common:continue
        key=indexed(pose)
        choices.append((len(set(ids)&key.keys()),pose["frame"],pose,key))
    return sorted(choices,key=lambda x:(-x[0],x[1]))


def anchored_alignment(x,y,source_pixels,target_pixels,shared_source,shared_target,sv,tv,k):
    # The exact common source image provides a hard orientation and center tie;
    # only the unknown relative monocular baseline scale is fitted on training.
    source_view=camera_view(shared_source);target_view=camera_view(shared_target)
    rot=np.asarray(target_view["camera_to_component_rotation"])@np.asarray(source_view["camera_to_component_rotation"]).T
    ca=np.asarray(source_view["camera_origin"]);cb=np.asarray(target_view["camera_origin"])
    cs=from_component(x,source_view);ct=from_component(y,target_view)
    if np.any(cs[:,2]<=0) or np.any(ct[:,2]<=0):
        return {"accepted":False,"reason":"shared-camera-negative-depth","matches":len(x)}
    train=np.arange(len(x))%3!=0;held=~train
    ratio=ct[:,2]/cs[:,2]
    def transform(scale):
        return cb-scale*rot@ca
    def errors(scale,mask):
        t=transform(scale)
        a=((y[mask]-t)@rot)/scale
        b=scale*x[mask]@rot.T+t
        e0=np.linalg.norm(project(k,from_component(a,sv))-source_pixels[mask],axis=1)
        e1=np.linalg.norm(project(k,from_component(b,tv))-target_pixels[mask],axis=1)
        return np.maximum(e0,e1)
    def loss(s):
        err=errors(s,train);d=MAX_HOLDOUT_REPROJECTION_PX
        if not np.isfinite(err).all():return np.inf
        return float(np.mean(np.where(err<=d,.5*err*err,d*(err-.5*d))))
    scale=optimize_scale_on_training(ratio[train],loss)
    e=errors(scale,train);h=errors(scale,held)
    if len(h)<8 or not np.isfinite(h).all():return {"accepted":False,"reason":"anchored-holdout-invalid","matches":len(x)}
    p95=float(np.quantile(h,.95))
    accepted=bool(p95<=MAX_HOLDOUT_REPROJECTION_PX and np.count_nonzero(e<=MAX_HOLDOUT_REPROJECTION_PX)>=max(12,int(np.ceil(.80*len(e)))))
    return {"accepted":accepted,"reason":"shared-camera-anchored-holdout" if accepted else "anchored-heldout-rejection",
            "matches":len(x),"heldout_count":len(h),"heldout_p95_px":p95,"scale":scale,
            "rotation":rot.tolist(),"translation":transform(scale).tolist()}


def register_pair(a,b,k):
    by_a={p["frame"]:p for p in a["poses"]};by_b={p["frame"]:p for p in b["poses"]}
    shared=sorted(by_a.keys()&by_b.keys())
    if not shared:return {"accepted":False,"reason":"no-common-source-image","matches":0}
    # Select by shared pixel support only, never by held-out geometric error.
    candidates=[]
    for frame in shared:
        pa,pb=by_a[frame],by_b[frame]
        pairs=mutual_pixel_matches(pa["pixels"],pb["pixels"])
        candidates.append((len(pairs),frame,pa,pb,pairs))
    _,frame,pa,pb,pairs=max(candidates,key=lambda x:(x[0],-x[1]))
    ids=[(pa["landmark_ids"][i],pb["landmark_ids"][j]) for i,j in pairs]
    if len(ids)<MIN_INLIERS:return {"accepted":False,"reason":"insufficient-common-image-landmarks","matches":len(ids)}
    views_a=select_views(a,frame,[x for x,_ in ids]);views_b=select_views(b,frame,[y for _,y in ids])
    choices=[]
    for _,_,va,ka in views_a:
        for _,_,vb,kb in views_b:
            if va["frame"]==vb["frame"]:continue
            selected=[(x,y) for x,y in ids if x in ka and y in kb]
            choices.append((len(selected),va["frame"],vb["frame"],va,vb,ka,kb,selected))
    if not choices:return {"accepted":False,"reason":"no-independent-view-support","matches":0}
    n,_,_,va,vb,ka,kb,selected=max(choices,key=lambda x:(x[0],-x[1],-x[2]))
    if n<MIN_INLIERS:return {"accepted":False,"reason":"insufficient-other-image-landmarks","matches":n}
    x=np.asarray([b["landmarks"][j] for _,j in selected])
    y=np.asarray([a["landmarks"][i] for i,_ in selected])
    src=np.asarray([kb[j] for _,j in selected]);tgt=np.asarray([ka[i] for i,_ in selected])
    result=anchored_alignment(x,y,src,tgt,pb,pa,camera_view(vb),camera_view(va),k)
    if not result["accepted"]:
        # Retain the previous unconstrained registration as a separately
        # checked fallback, never overwrite its rejection evidence.
        unconstrained=alignment(x,y,src,tgt,camera_view(vb),camera_view(va),k)
        unconstrained["anchored_check"]=result
        result=unconstrained
    return result|{"common_frame":frame,"target_holdout_image":va["frame"],"source_holdout_image":vb["frame"]}


def register_distinct_views(a,b,pa,pb,img_a,img_b,k,*,track_matches=None):
    matches,method=image_matches(img_a,img_b,np.asarray(pa["pixels"]),np.asarray(pb["pixels"])) if track_matches is None else (track_matches,"intermediate-image-track")
    ids=[(pa["landmark_ids"][i],pb["landmark_ids"][j]) for i,j in matches]
    if len(ids)<MIN_INLIERS:return {"accepted":False,"reason":"insufficient-cross-view-identity","matches":len(ids),"method":method}
    choices=[]
    for _,_,va,ka in select_views(a,pa["frame"],[x for x,_ in ids]):
        for _,_,vb,kb in select_views(b,pb["frame"],[y for _,y in ids]):
            if va["frame"]==vb["frame"]:continue
            selected=[(x,y) for x,y in ids if x in ka and y in kb]
            choices.append((len(selected),va["frame"],vb["frame"],va,vb,ka,kb,selected))
    if not choices:return {"accepted":False,"reason":"no-distinct-check-views","matches":0,"method":method}
    n,_,_,va,vb,ka,kb,selected=max(choices,key=lambda x:(x[0],-x[1],-x[2]))
    if n<MIN_INLIERS:return {"accepted":False,"reason":"insufficient-distinct-check-landmarks","matches":n,"method":method}
    x=np.asarray([b["landmarks"][j] for _,j in selected]);y=np.asarray([a["landmarks"][i] for i,_ in selected])
    src=np.asarray([kb[j] for _,j in selected]);tgt=np.asarray([ka[i] for i,_ in selected])
    result=alignment(x,y,src,tgt,camera_view(vb),camera_view(va),k)
    return result|{"method":method,"target_identification_image":pa["frame"],"source_identification_image":pb["frame"],
                   "target_check_image":va["frame"],"source_check_image":vb["frame"]}


def distinct_view_checks(directory,parts,visual,existing_groups):
    membership={j:i for i,g in enumerate(existing_groups) for j in g["source_multiview_components"]}
    candidates=[]
    for i in range(len(parts)-1):
        for j in range(i+1,min(i+4,len(parts))):
            if membership.get(i)==membership.get(j):continue
            pa,pb=parts[i]["poses"][-1],parts[j]["poses"][0]
            if pa["frame"]>=pb["frame"]:continue
            candidates.append((i,j,pa,pb))
    candidates.sort(key=lambda r:(r[3]["frame"],r[2]["frame"]))
    needed={v["frame"] for _,_,a,b in candidates for v in (a,b)}
    last_use={v["frame"]:i for i,(_,_,a,b) in enumerate(candidates) for v in (a,b)}
    k=np.asarray(visual["nominal_intrinsics"]);w=visual["width"];h=round(k[1,2]*2+1)
    with (directory/"video.mp4").open("rb") as f:
        if file_digest(f,"sha256").hexdigest()!=visual["source_sha256"]:raise ValueError("video mismatch")
    cap=cv2.VideoCapture(str(directory/"video.mp4"));frames={};i=0;n=0;checks=[]
    try:
        while True:
            ok,image=cap.read()
            if not ok:break
            idx=i;i+=1
            if idx in needed:frames[idx]=cv2.cvtColor(cv2.resize(image,(w,h),interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2GRAY)
            while n<len(candidates) and all(v["frame"] in frames for v in candidates[n][2:]):
                a,b,pa,pb=candidates[n]
                result=register_distinct_views(parts[a],parts[b],pa,pb,frames[pa["frame"]],frames[pb["frame"]],k)
                checks.append({"target_component":a,"source_component":b,**result})
                n+=1;frames={j:f for j,f in frames.items() if last_use[j]>=n}
                if n%40==0:print("distinct_view_checks",n,"accepted",sum(x["accepted"] for x in checks),flush=True)
    finally:cap.release()
    if len(checks)!=len(candidates):raise ValueError("incomplete distinct image comparisons")
    return checks


def run(directory,*,distinct=False,multiview_name='relative-multiview-map-observations.json',visual_name='relative-geometry-original-resolution.json'):
    source=json.loads((directory/multiview_name).read_text())
    visual=json.loads((directory/visual_name).read_text())
    if source["source_sha256"]!=visual["source_sha256"]:raise ValueError("source mismatch")
    k=np.asarray(visual["nominal_intrinsics"],float)
    parts=source["components"];checks=[]
    for i in range(len(parts)-1):
        for j in range(i+1,min(i+4,len(parts))):
            a,b=parts[i],parts[j]
            if b["first_frame"]>a["last_frame"]:continue
            result=register_pair(a,b,k)
            checks.append({"target_component":i,"source_component":j,**result})
    if distinct:
        hybrid=json.loads((directory/"relative-hybrid-map.json").read_text())
        if hybrid["source_sha256"]!=source["source_sha256"]:raise ValueError("hybrid source mismatch")
        checks.extend(distinct_view_checks(directory,parts,visual,hybrid["components"]))
    clouds=[{"points":x["landmarks"]} for x in parts]
    groups,forest=graph_components(clouds,checks)
    return {"scope":"arbitrary-scale multiview component registration using different-image holdout",
            "source_sha256":source["source_sha256"],"original_components":len(parts),
            "result_components":len(groups),"cross_component_links":sum(x["accepted"] for x in checks),
            "forest_links":forest,"checks":checks,"components":groups,
            "points":sum(len(g["points"]) for g in groups),
            "global_relative_connectivity":int(len(groups)==1),"metric_map":0}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("recording",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--distinct",action="store_true");p.add_argument("--multiview",default="relative-multiview-map-observations.json");p.add_argument("--visual",default="relative-geometry-original-resolution.json")
    a=p.parse_args()
    if any(Path(n).name!=n for n in (a.multiview,a.visual)):raise ValueError("input names must be local")
    r=run(a.recording,distinct=a.distinct,multiview_name=a.multiview,visual_name=a.visual)
    with a.output.open("x") as f:json.dump(r,f,allow_nan=False)
    print(json.dumps({k:v for k,v in r.items() if k not in ("components","checks")}))

if __name__=="__main__":main()
