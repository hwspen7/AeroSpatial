"""Recorded-only timing diagnostics using camera rotation and reported gimbal yaw.

A relative clock agreement estimate is not a measured exposure calibration.
The entire feasible offset range is evaluated on identical source support.
"""
from __future__ import annotations
import argparse
import json
import math
from pathlib import Path

import numpy as np

from aerospatial_tools.Observation.offline_recorded_fusion import timestamp,interpolate,reported_yaw_samples
from aerospatial_tools.Observation.callback_alignment import WINDOW,MIN_SAMPLES
from aerospatial_tools.Observation.consumer_fusion import SECOND


def review_profile(shifts,train,holdout):
    x=np.asarray(shifts,float);a=np.asarray(train,float);b=np.asarray(holdout,float)
    if x.shape!=a.shape or x.shape!=b.shape or len(x)<3 or not np.isfinite(np.r_[x,a,b]).all():
        raise ValueError("invalid timing profile")
    if np.any(np.diff(x)<=0):raise ValueError("nonincreasing timing profile")
    i=int(np.argmin(a)); j=int(np.argmin(b));step=float(np.max(np.diff(x)))
    boundary=i in (0,len(x)-1) or j in (0,len(x)-1)
    agree=bool(abs(x[i]-x[j])<=step+1e-12)
    # A flat loss profile has no useful evidence of a unique time offset.
    flat=bool(np.ptp(a)<=1e-12 or np.ptp(b)<=1e-12)
    supported=bool(not boundary and agree and not flat)
    return {"selected_training_shift_s":float(x[i]),"diagnostic_holdout_min_shift_s":float(x[j]),
            "selection_grid_s":step,"same_recording_relative_clock_supported":int(supported),
            "reason":"consistent-interior-minima" if supported else ("search-boundary" if boundary else ("flat-profile" if flat else "split-disagreement")),
            "selected_training_error_deg":float(a[i]),"selected_holdout_error_deg":float(b[i]),
            "independent_exposure_calibration":0}


def run(directory,visual_name):
    def read(n):return json.loads((directory/n).read_text())
    txt=read("txt-decoded.json");visual=read(visual_name);assoc=read("combined-source-associations.json")
    manifest=read("manifest.json");timeline=read("video-timeline.json")
    if timeline["source_sha256"]!=visual["source_sha256"]:raise ValueError("video identity mismatch")
    start=timestamp(manifest["video_creation_utc"])
    times,values=reported_yaw_samples(txt['frames'])
    if len(times)<2:
        return {"reason":"insufficient-gimbal-timing-observations","train_pairs":0,"holdout_pairs":0,
                "same_recording_relative_clock_supported":0,"independent_exposure_calibration":0}
    cadence=float(np.median(np.diff(times)))
    limits=assoc.get("clock_search_bounds_s", assoc.get("camera_counter_disagreement_s"))
    if limits is None or not all(math.isfinite(float(limits[k])) for k in ("min","max")) or float(limits["min"])>float(limits["max"]):
        raise ValueError("invalid clock search bounds")
    # Include the independent container-clock hypothesis (offset zero) as
    # well as the camera-counter envelope. Do not truncate a documented
    # alternative timing origin solely because the counter is nonzero.
    lower=min(0.,float(limits["min"]));upper=max(0.,float(limits["max"]))
    if lower == upper:
        return {"reason":"no-clock-search-span","train_pairs":0,"holdout_pairs":0,
                "same_recording_relative_clock_supported":0,"independent_exposure_calibration":0}
    shifts=np.linspace(lower,upper,max(3,min(128,math.ceil((upper-lower)/cadence)+1)))
    train=[];hold=[]
    for r in visual["rows"]:
        if r["nominal_relative_rotation"] is None:continue
        a,b=r["first_pts_s"],r["second_pts_s"]
        window_s=WINDOW/SECOND
        if int(a//window_s)!=int(b//window_s):continue
        rotation=np.asarray(r["nominal_relative_rotation"],float)
        angle=math.degrees(math.acos(float(np.clip((np.trace(rotation)-1)/2,-1,1))))
        predicted=[]
        for shift in shifts:
            left=interpolate(times,values,start+a+shift)
            right=interpolate(times,values,start+b+shift)
            if left is None or right is None:break
            predicted.append(abs(math.degrees(float(right-left))))
        if len(predicted)!=len(shifts):continue
        errors=np.abs(np.asarray(predicted)-angle)
        (train if int(a//window_s)%2==0 else hold).append(errors)
    if min(len(train),len(hold))<MIN_SAMPLES:
        return {"reason":"insufficient-common-observations","train_pairs":len(train),"holdout_pairs":len(hold),
                "same_recording_relative_clock_supported":0,"independent_exposure_calibration":0}
    tr=np.median(np.stack(train),axis=0); ho=np.median(np.stack(hold),axis=0)
    return review_profile(shifts,tr,ho)|{"train_pairs":len(train),"holdout_pairs":len(hold),
           "source_time_cadence_s":cadence,"shift_profile":[{"offset_s":float(s),"training_median_deg":float(t),"holdout_median_deg":float(h)} for s,t,h in zip(shifts,tr,ho)]}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("recording",type=Path);p.add_argument("visual");p.add_argument("output",type=Path)
    a=p.parse_args()
    if Path(a.visual).name!=a.visual:raise ValueError("visual must be local")
    result=run(a.recording,a.visual)
    with a.output.open("x") as f:json.dump(result,f,allow_nan=False)
    print(json.dumps({k:v for k,v in result.items() if k!="shift_profile"}))

if __name__=="__main__":main()
