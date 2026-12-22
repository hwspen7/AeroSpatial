"""Cross-fragment registration of passive, arbitrary-scale recorded 3D patches.

Only image-identified landmarks and training/holdout reprojection evidence
can join a fragment. No absolute georeferencing or metric accuracy claim.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from hashlib import sha256,file_digest
import cv2
import numpy as np
from aerospatial_tools.Observation.offline_relative_reconstruction import carry_tracks
from aerospatial_tools.Observation.offline_relative_map import mutual_pixel_matches,project,MAX_HOLDOUT_REPROJECTION_PX
from aerospatial_tools.VisualFrontend.aerial_frontend import MIN_INLIERS


def fit_similarity(source,target):
    x=np.asarray(source,float);y=np.asarray(target,float)
    if x.shape!=y.shape or x.ndim!=2 or x.shape[1]!=3 or len(x)<3 or not np.isfinite(x).all() or not np.isfinite(y).all():
        raise ValueError("invalid similarity inputs")
    xc=x-x.mean(0);yc=y-y.mean(0)
    if min(np.linalg.matrix_rank(xc),np.linalg.matrix_rank(yc))<2:raise ValueError("degenerate similarity")
    u,s,v=np.linalg.svd(yc.T@xc)
    signs=np.array([1.,1.,np.linalg.det(u@v)])
    r=u@np.diag(signs)@v
    scale=float(s@signs/np.sum(xc*xc))
    if not np.isfinite(scale) or scale<=0:raise ValueError("invalid positive scale")
    return scale,r,y.mean(0)-scale*(r@x.mean(0))


def image_matches(a,b,u,v):
    p,q=carry_tracks(a,b,u)
    if len(q):
        # The carried seed coordinates are exact source pixel identities.
        ids=mutual_pixel_matches(p,u)
        by_p={i:j for i,j in ids}
        m=[(by_p[i],j) for i,j in mutual_pixel_matches(q,v) if i in by_p]
        if len(m)>=MIN_INLIERS:return m,"carried-image-flow"
    orb=cv2.ORB_create()
    def descriptors(img,pixels):
        kp=[cv2.KeyPoint(float(x),float(y),31.,-1.,0.,0,i) for i,(x,y) in enumerate(pixels)]
        return orb.compute(img,kp)
    ka,da=descriptors(a,u);kb,db=descriptors(b,v)
    if da is None or db is None or min(len(da),len(db))<2:return [],"insufficient-appearance"
    bf=cv2.BFMatcher(cv2.NORM_HAMMING)
    def ratio(x,y):
        return {r[0].queryIdx:r[0].trainIdx for r in bf.knnMatch(x,y,k=2) if len(r)==2 and r[0].distance<.72*r[1].distance}
    ab,ba=ratio(da,db),ratio(db,da)
    m=[(ka[i].class_id,kb[j].class_id) for i,j in ab.items() if ba.get(j)==i]
    return m,"reciprocal-appearance"


def from_component(points,view):
    return ((points-np.asarray(view["camera_origin"]))@np.asarray(view["camera_to_component_rotation"])) / view["component_units_per_camera_unit"]


def refine_similarity_pixels(model,source,target,source_pixels,target_pixels,sv,tv,k):
    # Seven-parameter local optimization of training-only pixel residuals.
    # Robust loss and the holdout gate use the same existing 2 px envelope.
    scale,r,t=model
    rv=cv2.Rodrigues(r)[0].ravel()
    x=np.r_[np.log(scale),rv,t]
    def unpack(z):
        if abs(z[0])>50:raise ValueError("invalid log-scale")
        return float(np.exp(z[0])),cv2.Rodrigues(z[1:4])[0],z[4:]
    def residual(z):
        s,R,T=unpack(z)
        y=s*source@R.T+T
        a=((target-T)@R)/s
        e=np.r_[(project(k,from_component(a,sv))-source_pixels).ravel(),
                (project(k,from_component(y,tv))-target_pixels).ravel()]
        return e
    def loss(e):
        if not np.isfinite(e).all():return np.inf
        a=np.abs(e);d=MAX_HOLDOUT_REPROJECTION_PX
        return float(np.sum(np.where(a<=d,.5*a*a,d*(a-.5*d))))
    base=residual(x);score=loss(base)
    if not np.isfinite(score):return model
    damping=1e-3
    for _ in range(24):
        J=[]
        for j in range(len(x)):
            step=1e-6*max(1.,abs(x[j]));z=x.copy();z[j]+=step
            e=residual(z)
            if not np.isfinite(e).all():return unpack(x)
            J.append((e-base)/step)
        J=np.stack(J,axis=1)
        weight=np.minimum(1.,MAX_HOLDOUT_REPROJECTION_PX/np.maximum(np.abs(base),1e-12))
        A=J.T@(J*weight[:,None]);b=J.T@(weight*base)
        try:delta=np.linalg.solve(A+damping*np.diag(np.maximum(np.diag(A),1.)),-b)
        except np.linalg.LinAlgError:break
        z=x+delta
        try:e=residual(z);v=loss(e)
        except (ValueError,cv2.error):v=np.inf
        if v<score:
            x=z;base=e;score=v;damping=max(damping/3,1e-12)
            if np.linalg.norm(delta)<1e-8:break
        else:damping*=10
    return unpack(x)


def alignment(source,target,source_pixels,target_pixels,sv,tv,k):
    x=np.asarray(source,float);y=np.asarray(target,float)
    if len(x)<MIN_INLIERS:return {"accepted":False,"reason":"insufficient-3d-image-correspondences","matches":len(x)}
    held=np.arange(len(x))%3==0
    train=np.flatnonzero(~held);test=np.flatnonzero(held)
    def errors(model,indices):
        s,r,t=model
        a=x[indices];b=y[indices]
        b_from_a=s*(a@r.T)+t
        a_from_b=((b-t)@r)/s
        ea=np.linalg.norm(project(k,from_component(a_from_b,sv))-source_pixels[indices],axis=1)
        eb=np.linalg.norm(project(k,from_component(b_from_a,tv))-target_pixels[indices],axis=1)
        return np.maximum(ea,eb)
    rng=np.random.default_rng(42)
    best=None
    for ids in [train]+[rng.choice(train,3,replace=False) for _ in range(64)]:
        try:model=fit_similarity(x[ids],y[ids])
        except ValueError:continue
        err=errors(model,train);mask=err<=MAX_HOLDOUT_REPROJECTION_PX
        count=int(mask.sum())
        if count<3:continue
        key=(-count,float(np.median(err[mask])))
        if best is None or key<best[0]:best=(key,model,mask)
    if best is None:return {"accepted":False,"reason":"no-training-consensus","matches":len(x)}
    mask=best[2]
    if np.count_nonzero(mask)<max(12,int(np.ceil(.8*len(train)))):
        return {"accepted":False,"reason":"insufficient-training-consensus","matches":len(x)}
    try:model=fit_similarity(x[train[mask]],y[train[mask]])
    except ValueError:return {"accepted":False,"reason":"degenerate-training-refit","matches":len(x)}
    # Refine on training only; choose by training reprojection support.
    optimized=refine_similarity_pixels(model,x[train],y[train],source_pixels[train],target_pixels[train],sv,tv,k)
    old=errors(model,train);new=errors(optimized,train)
    if np.count_nonzero(new<=MAX_HOLDOUT_REPROJECTION_PX)>=np.count_nonzero(old<=MAX_HOLDOUT_REPROJECTION_PX) and np.median(new)<np.median(old):
        model=optimized
    train_err=errors(model,train);held_err=errors(model,test)
    if not np.isfinite(held_err).all():return {"accepted":False,"reason":"heldout-behind-camera","matches":len(x)}
    p95=float(np.quantile(held_err,.95))
    accepted=bool(p95<=MAX_HOLDOUT_REPROJECTION_PX and np.count_nonzero(train_err<=MAX_HOLDOUT_REPROJECTION_PX)>=max(12,int(np.ceil(.80*len(train)))))
    s,r,t=model
    return {"accepted":accepted,"reason":"heldout-cross-fragment-reprojection" if accepted else "cross-fragment-heldout-rejection",
            "matches":len(x),"heldout_count":len(test),"heldout_p95_px":p95,
            "scale":s,"rotation":r.tolist(),"translation":t.tolist()}


def graph_components(parts,checks):
    parent=list(range(len(parts))); adj=[[] for _ in parts]
    def root(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]];i=parent[i]
        return i
    chosen=sorted((x for x in checks if x["accepted"]),key=lambda x:(x["heldout_p95_px"],-x["matches"],x["target_component"],x["source_component"]))
    forest=0
    for link in chosen:
        a,b=link["target_component"],link["source_component"]
        if root(a)==root(b):continue
        parent[root(b)]=root(a)
        scale=link["scale"];r=np.asarray(link["rotation"]);t=np.asarray(link["translation"])
        adj[a].append((b,scale,r,t))
        adj[b].append((a,1./scale,r.T,-r.T@t/scale))
        forest+=1
    groups=[];visited=set()
    for i in range(len(parts)):
        if i in visited:continue
        group={"source_components":[],"component_transforms":[],"points":[],"coordinate_frame":"arbitrary-local-root"}
        stack=[(i,1.,np.eye(3),np.zeros(3))]
        while stack:
            j,s,r,t=stack.pop()
            if j in visited:continue
            visited.add(j);group["source_components"].append(j)
            group["component_transforms"].append({"component":j,"scale":s,"rotation":r.tolist(),"translation":t.tolist()})
            z=s*np.asarray(parts[j]["points"],float).reshape(-1,3)@r.T+t
            if not np.isfinite(z).all():raise ValueError("invalid component transform")
            group["points"].extend(z.tolist())
            for child,s2,r2,t2 in adj[j]:
                if child not in visited:stack.append((child,s*s2,r@r2,t+s*r@t2))
        groups.append(group)
    return groups,forest


def run(directory,local_name,patch_name,visual_name,*,neighbor_span=1):
    def read(n):return json.loads((directory/n).read_text())
    local=read(local_name);patches=read(patch_name);visual=read(visual_name)
    if len({local["source_sha256"],patches["source_sha256"],visual["source_sha256"]})!=1:raise ValueError("source mismatch")
    with (directory/"video.mp4").open("rb") as f:
        if file_digest(f,"sha256").hexdigest()!=local["source_sha256"]:raise ValueError("video changed")
    k=np.asarray(visual["nominal_intrinsics"])
    width=int(visual["width"]);height=round(k[1,2]*2+1)
    parts=local["components"];index={(x["first_frame"],x["second_frame"]):x for x in patches["patches"]}
    candidates=[]
    for i in range(len(parts)-1):
        for j in range(i+1,min(len(parts),i+neighbor_span+1)):
            av,bv=parts[i]["views"][-1],parts[j]["views"][0]
            candidates.append((i,j,av,bv))
    candidates.sort(key=lambda x:(x[3]["first_frame"],x[2]["first_frame"]))
    needed={v["first_frame"] for _,_,a,b in candidates for v in (a,b)}
    last_use={v["first_frame"]:i for i,(_,_,a,b) in enumerate(candidates) for v in (a,b)}
    cap=cv2.VideoCapture(str(directory/"video.mp4"));frames={};checks=[];i=0;next_pair=0
    try:
        while True:
            ok,img=cap.read()
            if not ok:break
            idx=i;i+=1
            if idx in needed:
                frames[idx]=cv2.cvtColor(cv2.resize(img,(width,height),interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2GRAY)
            while next_pair<len(candidates) and all(v["first_frame"] in frames for v in candidates[next_pair][2:]):
                n,m,av,bv=candidates[next_pair]; ap=index[av["first_frame"],av["second_frame"]];bp=index[bv["first_frame"],bv["second_frame"]]
                u=np.array(ap["first_pixels"]);v=np.array(bp["first_pixels"])
                matches,method=image_matches(frames[av["first_frame"]],frames[bv["first_frame"]],u,v)
                if len(matches)<MIN_INLIERS:
                    result={"accepted":False,"reason":"insufficient-cross-fragment-image-matches","matches":len(matches)}
                else:
                    ia,ib=np.array(matches).T
                    x=np.asarray(parts[m]["points"])[bv["point_offset"]+ib]
                    y=np.asarray(parts[n]["points"])[av["point_offset"]+ia]
                    result=alignment(x,y,v[ib],u[ia],bv,av,k)
                checks.append({"target_component":n,"source_component":m,"method":method,**result})
                next_pair+=1
                frames={j:f for j,f in frames.items() if last_use[j]>=next_pair}
                if len(checks)%30==0:print("fragment_links",len(checks),"accepted",sum(x["accepted"] for x in checks),flush=True)
    finally:cap.release()
    if len(checks)!=len(candidates):raise ValueError("incomplete image comparison")
    groups,forest=graph_components(parts,checks)
    return {"scope":"cross-fragment arbitrary-scale visual map; no metric claim","source_sha256":local["source_sha256"],
            "original_components":len(parts),"result_components":len(groups),"cross_fragment_links":sum(x["accepted"] for x in checks),"forest_links":forest,
            "checks":checks,"components":groups,"points":sum(len(g["points"]) for g in groups),
            "global_relative_connectivity":int(len(groups)==1),"metric_map":0}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("recording",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--neighbor-span",type=int,default=1)
    p.add_argument("--local",default="relative-local-map-with-views.json")
    p.add_argument("--patches",default="relative-3d-patches-with-correspondences.json")
    p.add_argument("--visual",default="relative-geometry-original-resolution.json")
    a=p.parse_args()
    if not 1<=a.neighbor_span<=3:raise ValueError("unsupported neighbor span")
    if any(Path(n).name!=n for n in (a.local,a.patches,a.visual)):raise ValueError("input names must be local")
    result=run(a.recording,a.local,a.patches,a.visual,neighbor_span=a.neighbor_span)
    with a.output.open("x") as f:json.dump(result,f,allow_nan=False)
    print(json.dumps({k:v for k,v in result.items() if k not in ("components","checks")}))

if __name__=="__main__":main()
