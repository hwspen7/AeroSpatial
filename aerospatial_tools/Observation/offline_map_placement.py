"""Provisional telemetry-anchored placement of verified relative visual components.

Common coordinates are hypotheses in recorded local ENU and relative height.
DJI's stated hover envelope is a diagnostic screening bound, not independent
ground truth or a dynamic sensor noise model. No unsupported component is
forced into the common frame.
"""
from __future__ import annotations
import argparse,json
from pathlib import Path
import numpy as np
from aerospatial_tools.Observation.offline_fragment_registration import fit_similarity
from aerospatial_tools.Observation.offline_recorded_fusion import interpolate,timestamp
from aerospatial_tools.Observation.offline_multisampling_map import component_views

HORIZONTAL_SCREEN_M=1.5
VERTICAL_SCREEN_M=.5
MIN_VIEWS=6


def place_component(camera_centers,logged_positions):
    a=np.asarray(camera_centers,float);b=np.asarray(logged_positions,float)
    if a.shape!=b.shape or a.ndim!=2 or a.shape[1]!=3 or not np.isfinite(a).all() or not np.isfinite(b).all():
        raise ValueError("invalid center correspondences")
    if len(a)<MIN_VIEWS:return {"accepted":False,"reason":"insufficient-distinct-views","views":len(a)}
    hold=np.arange(len(a))%3==0;train=~hold
    if np.max(np.linalg.norm(b[train,:2]-b[train,:2].mean(0),axis=1))<HORIZONTAL_SCREEN_M:
        return {"accepted":False,"reason":"insufficient-recorded-motion-scale","views":len(a)}
    try:s,r,t=fit_similarity(a[train],b[train])
    except ValueError:return {"accepted":False,"reason":"degenerate-position-fit","views":len(a)}
    pred=s*a[hold]@r.T+t
    delta=pred-b[hold]
    horizontal=float(np.quantile(np.linalg.norm(delta[:,:2],axis=1),.95))
    vertical=float(np.quantile(np.abs(delta[:,2]),.95))
    supported=bool(horizontal<=HORIZONTAL_SCREEN_M and vertical<=VERTICAL_SCREEN_M)
    return {"accepted":supported,"reason":"related-source-holdout-placement" if supported else "related-source-holdout-rejection",
            "views":len(a),"holdout_views":int(hold.sum()),"horizontal_p95_m":horizontal,"vertical_p95_m":vertical,
            "scale":s,"rotation":r.tolist(),"translation":t.tolist(),"independent_reference":0}


def run(d, *, graph=None):
    def read(n):return json.loads((d/n).read_text())
    if graph is None:
        graph=read("relative-multisampling-map-transforms.json")
    mv=read("relative-multiview-map-observations.json")
    dm=read("relative-multiview-native-dense.json")
    def pairs(mapname,patchname,visualname):
        m=read(mapname);p=read(patchname);v=read(visualname)
        if len({graph["source_sha256"],m["source_sha256"],p["source_sha256"],v["source_sha256"]})!=1:
            raise ValueError("map input identity mismatch")
        pi={(x["first_frame"],x["second_frame"]):x for x in p["patches"]}
        gi={(x["first_frame"],x["second_frame"]):x for x in v["rows"]}
        return [component_views(x,pi,gi) for x in m["components"]]
    pv=pairs("relative-local-map-with-views.json","relative-3d-patches-with-correspondences.json","relative-geometry-original-resolution.json")
    dv=pairs("relative-local-map-native-dense.json","relative-3d-patches-native-dense.json","relative-geometry-native-dense.json")
    nodes=mv["components"]+pv+dv+dm["components"]
    clock=read("clock-review-native-dense.json")
    if clock["same_recording_relative_clock_supported"]!=1:raise ValueError("recorded relative clock unsupported")
    shift=clock["selected_training_shift_s"]
    timeline=read("video-timeline.json");pts=timeline["presentation_seconds"]
    track=read("recorded-fusion-native-dense.json")["recorded_trajectory"]
    times=np.array([x["reported_time_s"] for x in track]);pos=np.array([x["position_m"] for x in track])
    start=timestamp(read("manifest.json")["video_creation_utc"])
    if len({graph["source_sha256"],mv["source_sha256"],dm["source_sha256"],timeline["source_sha256"]})!=1:
        raise ValueError("source identity mismatch")
    placements=[];common=[];separate=[]
    for i,g in enumerate(graph["components"]):
        observed={}
        for t in g["component_transforms"]:
            s=t["scale"];r=np.asarray(t["rotation"]);z=np.asarray(t["translation"])
            for pose in nodes[t["component"]]["poses"]:
                c=-np.asarray(pose["rotation"]).T@np.asarray(pose["translation"])
                observed.setdefault(pose["frame"],[]).append(s*r@c+z)
        left=[];right=[]
        for f in sorted(observed):
            q=interpolate(times,pos,start+pts[f]+shift)
            if q is None:continue
            left.append(np.median(np.stack(observed[f]),axis=0));right.append(q)
        if not left:result={"accepted":False,"reason":"no-supported-reported-time","views":0}
        else:result=place_component(left,right)
        placements.append({"component":i,"point_count":len(g["points"]),**result})
        if result["accepted"]:
            cloud=result["scale"]*np.asarray(g["points"])@np.asarray(result["rotation"]).T+np.asarray(result["translation"])
            common.append({"source_component":i,"points":cloud.tolist(),"quality":"related-telemetry-anchored-hypothesis"})
        else:separate.append(i)
    return {"scope":"provisional common recorded ENU placement, independent metric qualification absent",
            "clock_shift_s":shift,"placements":placements,"placed_components":len(common),
            "placed_points":sum(len(c["points"]) for c in common),"unplaced_components":separate,
            "common_coordinate_hypotheses":common,"independent_reference":0,"metric_map":0}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("recording",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args();r=run(a.recording)
    with a.output.open("x") as f:json.dump(r,f,allow_nan=False)
    print(json.dumps({k:v for k,v in r.items() if k not in ("placements","common_coordinate_hypotheses","unplaced_components")}|{
        "unplaced_count":len(r["unplaced_components"])}))

if __name__=="__main__":main()
