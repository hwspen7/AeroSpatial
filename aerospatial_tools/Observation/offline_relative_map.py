"""Join pair-local unit-scale geometry using shared-image correspondence proof.

Each component is an independent, uncalibrated local reconstruction. Components
are never joined on a failed or absent shared-image holdout check.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from hashlib import sha256
import numpy as np
from aerospatial_tools.Observation.offline_recorded_fusion import _rotation,_vector,unit
from aerospatial_tools.VisualFrontend.aerial_frontend import MIN_INLIERS,REPROJECTION_PX

# Use the existing triangulation envelope (2 px) for cross-view holdout proof.
MAX_HOLDOUT_REPROJECTION_PX=2.0


def mutual_pixel_matches(a,b):
    a=np.asarray(a,float);b=np.asarray(b,float)
    if not len(a) or not len(b):return []
    d=np.sum(np.square(a[:,None,:]-b[None,:,:]),axis=2)
    j=np.argmin(d,axis=1); i=np.argmin(d,axis=0)
    return [(x,int(y)) for x,y in enumerate(j) if i[y]==x and d[x,y]<=REPROJECTION_PX**2]


def project(k,p):
    q=p@k.T
    out=np.full((len(p),2),np.inf)
    good=(q[:,2]>0)&np.isfinite(q).all(axis=1)
    out[good]=q[good,:2]/q[good,2,None]
    return out


def pose(r):
    rotation=_rotation(r["nominal_relative_rotation"])
    direction=unit(_vector(r["translation_unit_direction"],(3,)))
    if direction is None:raise ValueError("zero baseline")
    return rotation,direction


def optimize_scale_on_training(ratios,objective):
    # All candidate scales come from the range of the training depth ratios.
    # Select on reprojection loss of training only, never on holdout errors.
    r=np.asarray(ratios,float)
    if not len(r) or not np.isfinite(r).all() or np.any(r<=0):
        raise ValueError("invalid training ratios")
    initial=float(np.median(r))
    lo,hi=float(np.min(np.log(r))),float(np.max(np.log(r)))
    if hi<=lo:return initial
    best=initial; best_loss=objective(initial)
    # Golden-section bounded scalar minimization; fixed iteration budget.
    ratio=(5**.5-1)/2
    c=hi-ratio*(hi-lo); d=lo+ratio*(hi-lo)
    for _ in range(32):
        fc,fd=objective(float(np.exp(c))),objective(float(np.exp(d)))
        for x,loss in ((c,fc),(d,fd)):
            if loss<best_loss:best,best_loss=float(np.exp(x)),loss
        if fc<fd:hi,d=d,c;c=hi-ratio*(hi-lo)
        else:lo,c=c,d;d=lo+ratio*(hi-lo)
    return best


def scale_link(a,b,ra,rb,k,*,optimize=False):
    if a["second_frame"]!=b["first_frame"]:
        return {"accepted":False,"reason":"no-shared-image","matches":0}
    matches=mutual_pixel_matches(a["second_pixels"],b["first_pixels"])
    if len(matches)<MIN_INLIERS:
        return {"accepted":False,"reason":"insufficient-shared-image-matches","matches":len(matches)}
    ia,ib=np.asarray(matches).T
    xa=np.asarray(a["points"],float)[ia]
    xb=np.asarray(b["points"],float)[ib]
    r0,t0=pose(ra);r1,t1=pose(rb)
    a_shared=xa@r0.T+t0
    good=(a_shared[:,2]>0)&(xb[:,2]>0)
    if not good.all():raise ValueError("invalid positive depth evidence")
    ratio=a_shared[:,2]/xb[:,2]
    scale=float(np.median(ratio[::2]))
    if optimize:
        pa=np.asarray(a["first_pixels"])[ia][::2]; pb=np.asarray(b["second_pixels"])[ib][::2]
        def loss(s):
            ea=np.linalg.norm(project(k,(s*xb[::2]-t0)@r0)-pa,axis=1)
            eb=np.linalg.norm(project(k,(a_shared[::2]/s)@r1.T+t1)-pb,axis=1)
            e=np.r_[ea,eb]; delta=MAX_HOLDOUT_REPROJECTION_PX
            return float(np.mean(np.where(e<=delta,.5*e*e,delta*(e-.5*delta))))
        scale=optimize_scale_on_training(ratio[::2],loss)
    if not np.isfinite(scale) or scale<=0:raise ValueError("invalid relative scale")
    xa_from_b=(scale*xb-t0)@r0
    b_next_from_a=(a_shared/scale)@r1.T+t1
    e0=np.linalg.norm(project(k,xa_from_b)-np.array(a["first_pixels"])[ia],axis=1)
    e1=np.linalg.norm(project(k,b_next_from_a)-np.array(b["second_pixels"])[ib],axis=1)
    holdout=np.maximum(e0,e1)[1::2]
    if not np.isfinite(holdout).all():
        return {"accepted":False,"reason":"holdout-behind-camera","matches":len(matches)}
    p95=float(np.quantile(holdout,.95))
    accept=bool(p95<=MAX_HOLDOUT_REPROJECTION_PX)
    return {"accepted":accept,"reason":"verified-local-reprojection" if accept else "shared-image-holdout-reprojection",
            "matches":len(matches),"holdout":len(holdout),"holdout_p95_px":p95,"relative_scale":scale}


def merge_patches(patches,geometry,k,*,optimize=False):
    index={(r["first_frame"],r["second_frame"]):r for r in geometry}
    components=[];links=[]
    previous=None; rot=np.eye(3); origin=np.zeros(3); scale=1.; current=None
    for a in patches:
        if not a["accepted"]:
            previous=None;current=None;continue
        key=(a["first_frame"],a["second_frame"]); ra=index[key]
        if previous is not None:
            pa,pr=previous
            link=scale_link(pa,a,pr,ra,k,optimize=optimize)
            links.append({"first_pair":[pa["first_frame"],pa["second_frame"]],"next_pair":list(key),**link})
        else:link={"accepted":False}
        if link["accepted"]:
            rp,tp=pose(previous[1])
            origin=origin+scale*(rot@(-rp.T@tp))
            rot=rot@rp.T
            scale=scale*link["relative_scale"]
            if not np.isfinite(scale) or scale<=0:raise ValueError("invalid component scale")
        else:
            rot=np.eye(3);origin=np.zeros(3);scale=1.
            current={"first_frame":a["first_frame"],"last_frame":a["second_frame"],"patch_count":0,
                     "points":[],"views":[],"coordinate_frame":"component-first-camera-arbitrary-baseline"}
            components.append(current)
        points=np.asarray(a["points"],float)
        transformed=(scale*points)@rot.T+origin
        if not np.isfinite(transformed).all():raise ValueError("invalid transformed geometry")
        current["views"].append({"first_frame":a["first_frame"],"second_frame":a["second_frame"],
                                 "point_offset":len(current["points"]),"point_count":len(points),
                                 "camera_to_component_rotation":rot.tolist(),"camera_origin":origin.tolist(),
                                 "component_units_per_camera_unit":scale})
        current["points"].extend(transformed.tolist())
        current["last_frame"]=a["second_frame"];current["patch_count"]+=1
        previous=(a,ra)
    return components,links


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("patches",type=Path);p.add_argument("visual",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--optimize-scale",action="store_true")
    a=p.parse_args()
    patches=json.loads(a.patches.read_text()); visual=json.loads(a.visual.read_text())
    if patches["source_sha256"]!=visual["source_sha256"]:raise ValueError("source identity mismatch")
    parts,links=merge_patches(patches["patches"],visual["rows"],np.array(visual["nominal_intrinsics"]),optimize=a.optimize_scale)
    result={"scope":"unscaled local 3D components; no global or metric accuracy claim",
            "source_sha256":patches["source_sha256"],"components":parts,"link_checks":links,
            "component_count":len(parts),"merged_components":sum(x["patch_count"]>1 for x in parts),
            "links_accepted":sum(x["accepted"] for x in links),"points":sum(len(x["points"]) for x in parts),
            "metric_map":0,"independent_reference":0}
    with a.output.open("x") as f:json.dump(result,f,allow_nan=False)
    print(json.dumps({k:v for k,v in result.items() if k not in ("components","link_checks")}))

if __name__=="__main__": main()
