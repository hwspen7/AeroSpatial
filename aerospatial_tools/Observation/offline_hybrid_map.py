"""Combine complementary recorded local map graphs through exact seed identities.

Pair-local components are bridges only; only multiview landmarks are exported.
A shared seed is an exact coordinate identity, not a new geometric measurement.
All other edges must already have passed a separate-image reprojection check.
"""
from __future__ import annotations
import argparse,json
from pathlib import Path
import numpy as np
from aerospatial_tools.Observation.offline_fragment_registration import graph_components
from aerospatial_tools.Observation.offline_recorded_fusion import _rotation


def seed_tie(multiview,patch,view,pair_component):
    n=view["point_count"];offset=view["point_offset"]
    original=np.asarray(patch["points"],float)
    seed=np.asarray(multiview["landmarks"][:n],float)
    if original.shape!=(n,3) or not np.array_equal(seed,original):
        raise ValueError("multiview seed is not identical to the original pair")
    r=_rotation(view["camera_to_component_rotation"])
    t=np.asarray(view["camera_origin"],float);s=float(view["component_units_per_camera_unit"])
    if not np.isfinite(s) or s<=0 or not np.isfinite(t).all():raise ValueError("invalid shared seed transform")
    actual=np.asarray(pair_component["points"][offset:offset+n],float)
    predicted=s*original@r.T+t
    # Exact source content plus floating-point roundoff only.
    if actual.shape!=predicted.shape or not np.allclose(actual,predicted,rtol=1e-12,atol=1e-10):
        raise ValueError("pair component does not contain the shared transformed seed")
    return {"accepted":True,"reason":"verified-exact-shared-seed-coordinate-identity","scale":s,
            "rotation":r.tolist(),"translation":t.tolist(),"matches":n,"heldout_p95_px":0.}


def build(multiview,pairmap,patches,mv_checks,pair_checks):
    if len({x["source_sha256"] for x in (multiview,pairmap,patches,mv_checks,pair_checks)})!=1:
        raise ValueError("source identities disagree")
    mv=multiview["components"];pm=pairmap["components"];n=len(mv)
    if mv_checks["original_components"]!=n or pair_checks["original_components"]!=len(pm):
        raise ValueError("component identity mismatch")
    patch_index={(p["first_frame"],p["second_frame"]):p for p in patches["patches"]}
    views={}
    for j,c in enumerate(pm):
        for v in c["views"]:
            key=v["first_frame"],v["second_frame"]
            if key in views:raise ValueError("ambiguous seed identity")
            views[key]=(j,v)
    checks=[];ties=0
    for i,m in enumerate(mv):
        poses=m["poses"];key=(poses[0]["frame"],poses[1]["frame"])
        if key not in views or key not in patch_index:
            raise ValueError("missing validated source seed")
        j,v=views[key]
        link=seed_tie(m,patch_index[key],v,pm[j])
        checks.append({"target_component":n+j,"source_component":i,**link});ties+=1
    def admitted(items,offset,count):
        for e in items:
            if not e.get("accepted"):continue
            a,b=e["target_component"],e["source_component"]
            if not (0<=a<count and 0<=b<count and a!=b):raise ValueError("invalid edge identity")
            if not 0<=e["heldout_p95_px"]<=2.:raise ValueError("unverified geometric edge")
            checks.append(e|{"target_component":a+offset,"source_component":b+offset})
    admitted(mv_checks["checks"],0,n)
    admitted(pair_checks["checks"],n,len(pm))
    # Pair-only nodes carry no exported points, avoiding double counts of
    # source geometry reconstructed by both paths.
    nodes=[{"points":m["landmarks"]} for m in mv]+[{"points":[]} for _ in pm]
    groups,forest=graph_components(nodes,checks)
    out=[]
    for g in groups:
        ids=[i for i in g["source_components"] if i<n]
        if ids:
            out.append({"source_multiview_components":ids,"points":g["points"],"coordinate_frame":g["coordinate_frame"]})
    return {"scope":"combined unscaled relative map; exact seed ties and checked geometry only",
            "source_sha256":multiview["source_sha256"],"original_multiview_components":n,
            "pair_bridge_components":len(pm),"exact_seed_ties":ties,
            "forest_links":forest,"combined_components":len(out),
            "largest_combined_component":max((len(g["source_multiview_components"]) for g in out),default=0),
            "points":sum(len(g["points"]) for g in out),"components":out,
            "global_relative_connectivity":int(len(out)==1),"metric_map":0}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("recording",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--multiview-checks",default="relative-multiview-registered-anchored.json")
    a=p.parse_args()
    if Path(a.multiview_checks).name!=a.multiview_checks:raise ValueError("check source must be local")
    names=("relative-multiview-map-observations.json","relative-local-map-with-views.json",
           "relative-3d-patches-with-correspondences.json",a.multiview_checks,
           "relative-fragment-map-graph.json")
    r=build(*(json.loads((a.recording/n).read_text()) for n in names))
    with a.output.open("x") as f:json.dump(r,f,allow_nan=False)
    print(json.dumps({k:v for k,v in r.items() if k!="components"}))
if __name__=="__main__":main()
