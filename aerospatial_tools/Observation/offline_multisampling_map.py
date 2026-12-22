"""Combine original and alternate temporal sampling maps via source-image ties.

The alternate path is a bridge graph, with no duplicate landmark publication.
Every new cross-sampling connection must pass different-image reprojection.
"""
from __future__ import annotations
import argparse,json
from pathlib import Path
from collections import defaultdict
import numpy as np
from aerospatial_tools.Observation.offline_fragment_registration import graph_components
from aerospatial_tools.Observation.offline_multiview_registration import register_pair
from aerospatial_tools.Observation.offline_hybrid_map import seed_tie
from aerospatial_tools.Observation.offline_relative_map import MAX_HOLDOUT_REPROJECTION_PX
from aerospatial_tools.Observation.offline_recorded_fusion import _rotation,unit


def component_views(map_component,patch_index,geometry_index):
    poses={}
    for v in map_component["views"]:
        key=v["first_frame"],v["second_frame"];patch=patch_index[key];row=geometry_index[key]
        r0=np.asarray(v["camera_to_component_rotation"]).T
        t0=-r0@np.asarray(v["camera_origin"])
        r1=_rotation(row["nominal_relative_rotation"])
        delta=unit(np.asarray(row["translation_unit_direction"],float))
        if delta is None:raise ValueError("invalid relative baseline")
        t1=r1@t0+v["component_units_per_camera_unit"]*delta
        ids=list(range(v["point_offset"],v["point_offset"]+v["point_count"]))
        for frame,r,t,pixels in ((v["first_frame"],r0,t0,patch["first_pixels"]),(v["second_frame"],r1@r0,t1,patch["second_pixels"])):
            if len(ids)!=len(pixels):raise ValueError("source observation length mismatch")
            if frame not in poses:
                poses[frame]={"frame":frame,"rotation":r.tolist(),"translation":t.tolist(),
                              "landmark_ids":[],"pixels":[]}
            p=poses[frame]
            if not np.allclose(p["rotation"],r,rtol=1e-9,atol=1e-8) or not np.allclose(p["translation"],t,rtol=1e-9,atol=1e-8):
                raise ValueError("inconsistent shared camera pose")
            p["landmark_ids"].extend(ids);p["pixels"].extend(pixels)
    return {"landmarks":map_component["points"],"poses":[poses[k] for k in sorted(poses)]}


def admitted(entries,offset,count):
    for x in entries:
        if not x.get("accepted"):continue
        a,b=x["target_component"],x["source_component"]
        if not (0<=a<count and 0<=b<count and a!=b and 0<=x["heldout_p95_px"]<=MAX_HOLDOUT_REPROJECTION_PX):
            raise ValueError("invalid previously admitted link")
        yield x|{"target_component":a+offset,"source_component":b+offset}


def verified_joint_links(entries, original, dense, offset, pair_nodes=()):
    from aerospatial_tools.VisualFrontend.aerial_frontend import MIN_CELLS, MIN_INLIERS
    def frames(i):
        if type(i) is not int:
            raise ValueError("invalid node")
        if 0 <= i < len(original):
            part = original[i]
        elif len(original) <= i < len(original) + len(pair_nodes):
            part = pair_nodes[i-len(original)]
        elif offset <= i < offset + len(dense):
            part = dense[i-offset]
        else:
            raise ValueError("unexpected node")
        return {p["frame"] for p in part["poses"]}

    for x in entries:
        if not x["accepted"]:
            continue
        a, b = x["target_component"], x["source_component"]
        p, q, r, s = x["frames"]
        rot = np.asarray(x["rotation"], float)
        t = np.asarray(x["translation"], float)
        if (a == b or not {p, q} <= frames(a) or not {r, s} <= frames(b)
                or p == q or r == s or p == s or p == r or q == s
                or x["matches"] < MIN_INLIERS or x["occupied_cells"] < MIN_CELLS
                or x["heldout_count"] < 8 or x["heldout_count"] != (x["matches"] + 2)//3
                or x["training_count"] + x["heldout_count"] != x["matches"]
                or not max(12, np.ceil(.80*x["training_count"])) <= x["training_inliers"] <= x["training_count"]
                or not 0 <= x["heldout_p95_px"] <= MAX_HOLDOUT_REPROJECTION_PX
                or not 0 < x["scale"] < np.inf or rot.shape != (3, 3) or t.shape != (3,)
                or not np.isfinite(t).all() or not np.allclose(rot.T @ rot, np.eye(3))
                or not np.isclose(np.linalg.det(rot), 1)):
            raise ValueError("invalid joint bridge")
        yield x


def run(d,*,dense_checks_name=None,dense_multiview=False,extra_checks=None,joint=None):
    def read(n):return json.loads((d/n).read_text())
    mv=read("relative-multiview-map-observations.json")
    pm=read("relative-local-map-with-views.json")
    pp=read("relative-3d-patches-with-correspondences.json")
    pg=read("relative-geometry-original-resolution.json")
    dense=read("relative-local-map-native-dense.json")
    dp=read("relative-3d-patches-native-dense.json")
    dg=read("relative-geometry-native-dense.json")
    mc=read("relative-multiview-registered-distinct.json")
    pc=read("relative-fragment-map-graph.json")
    if len({x["source_sha256"] for x in (mv,pm,pp,pg,dense,dp,dg,mc,pc)})!=1:raise ValueError("mismatched recording")
    k=np.asarray(pg["nominal_intrinsics"])
    if not np.allclose(k,dg["nominal_intrinsics"]):raise ValueError("different nominal camera model")
    m=mv["components"];p=pm["components"];q=dense["components"];n=len(m);offset=n+len(p)
    pindex={(x["first_frame"],x["second_frame"]):x for x in pp["patches"]}
    gindex={(x["first_frame"],x["second_frame"]):x for x in pg["rows"]}
    dindex={(x["first_frame"],x["second_frame"]):x for x in dp["patches"]}
    dgindex={(x["first_frame"],x["second_frame"]):x for x in dg["rows"]}
    pv=[component_views(x,pindex,gindex) for x in p]
    dv=[component_views(x,dindex,dgindex) for x in q]
    views={(v["first_frame"],v["second_frame"]):(j,v) for j,c in enumerate(p) for v in c["views"]}
    checks=[]
    for i,c in enumerate(m):
        k0=(c["poses"][0]["frame"],c["poses"][1]["frame"]);j,v=views[k0]
        checks.append({"target_component":n+j,"source_component":i,**seed_tie(c,pindex[k0],v,p[j])})
    checks.extend(admitted(mc["checks"],0,n));checks.extend(admitted(pc["checks"],n,len(p)))
    frame_index=defaultdict(set)
    for i,c in enumerate(dv):
        for v in c["poses"]:frame_index[v["frame"]].add(i)
    cross=[]
    for i,c in enumerate(m+pv):
        common=set().union(*(frame_index[v["frame"]] for v in c["poses"]))
        for j in sorted(common):
            r=register_pair(c,dv[j],k)
            cross.append({"target_component":i,"source_component":offset+j,**r})
            if len(cross)%100==0:print("cross_sampling_checks",len(cross),"accepted",sum(x["accepted"] for x in cross),flush=True)
    checks.extend(cross)
    if extra_checks is not None:
        ex=read(extra_checks)
        if ex["source_sha256"]!=mv["source_sha256"] or ex["original_components"]!=n:
            raise ValueError("extra bridge identity mismatch")
        checks.extend(admitted(ex["checks"],0,n))
    if dense_checks_name is not None:
        dc=read(dense_checks_name)
        if dc["source_sha256"]!=dense["source_sha256"] or dc["original_components"]!=len(q):
            raise ValueError("dense bridge graph identity mismatch")
        checks.extend(admitted(dc["checks"],offset,len(q)))
    dense_mv_count=0; dense_mv_cross=[]
    if dense_multiview:
        dm=read("relative-multiview-native-dense.json")
        dmc=read("relative-multiview-native-dense-registered.json")
        if dm["source_sha256"]!=mv["source_sha256"] or dmc["source_sha256"]!=mv["source_sha256"]:raise ValueError("dense multiview identity mismatch")
        dparts=dm["components"];dense_mv_count=len(dparts);doffset=offset+len(q)
        if dmc["original_components"]!=dense_mv_count:raise ValueError("dense multiview graph mismatch")
        dviews={(v["first_frame"],v["second_frame"]):(j,v) for j,c in enumerate(q) for v in c["views"]}
        for j,c in enumerate(dparts):
            key=(c["poses"][0]["frame"],c["poses"][1]["frame"]);i,v=dviews[key]
            checks.append({"target_component":offset+i,"source_component":doffset+j,**seed_tie(c,dindex[key],v,q[i])})
        checks.extend(admitted(dmc["checks"],doffset,dense_mv_count))
        idx=defaultdict(set)
        for j,c in enumerate(dparts):
            for v in c["poses"]:idx[v["frame"]].add(j)
        for i,c in enumerate(m):
            common=set().union(*(idx[v["frame"]] for v in c["poses"]))
            for j in sorted(common):
                r=register_pair(c,dparts[j],k)
                dense_mv_cross.append({"target_component":i,"source_component":doffset+j,**r})
        checks.extend(dense_mv_cross)
    if joint is not None:
        if (not dense_multiview or joint["source_sha256"] != mv["source_sha256"]
                or joint["original_components"] != n or joint["dense_offset"] != doffset):
            raise ValueError("joint bridge identity mismatch")
        checks.extend(verified_joint_links(joint["checks"], m, dparts, doffset, pv + dv))
    nodes=[{"points":x["landmarks"]} for x in m]+[{"points":[]} for _ in range(len(p)+len(q)+dense_mv_count)]
    groups,edges=graph_components(nodes,checks)
    out=[{"source_multiview_components":[i for i in g["source_components"] if i<n],"points":g["points"],
          "coordinate_frame":g["coordinate_frame"],"component_transforms":g["component_transforms"]} for g in groups if any(i<n for i in g["source_components"])]
    return {"scope":"unscaled multiple-temporal-sampling map graph","source_sha256":mv["source_sha256"],
            "original_multiview_components":n,"alternate_bridge_components":len(q),"cross_sampling_checks":len(cross),
            "cross_sampling_links":sum(x["accepted"] for x in cross),"dense_multiview_components":dense_mv_count,"original_pair_components":len(p),"dense_pair_components":len(q),"dense_multiview_cross_links":sum(x["accepted"] for x in dense_mv_cross),"forest_links":edges,
            "combined_components":len(out),"points":sum(len(g["points"]) for g in out),
            "cross_sampling_evidence":cross,"dense_multiview_cross_evidence":dense_mv_cross,"components":out,
            "global_relative_connectivity":int(len(out)==1),"metric_map":0}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("recording",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--extra-checks");p.add_argument("--dense-checks");p.add_argument("--dense-multiview",action="store_true");a=p.parse_args()
    if a.dense_checks is not None and Path(a.dense_checks).name!=a.dense_checks:raise ValueError("input must be local")
    r=run(a.recording,dense_checks_name=a.dense_checks,dense_multiview=a.dense_multiview,extra_checks=a.extra_checks)
    with a.output.open("x") as f:json.dump(r,f,allow_nan=False)
    print(json.dumps({k:v for k,v in r.items() if k not in ("components","cross_sampling_evidence","dense_multiview_cross_evidence")}))
if __name__=="__main__":main()
