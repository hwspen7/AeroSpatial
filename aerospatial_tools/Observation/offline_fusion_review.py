"""Recorded-source internal comparison; independent survey truth is not implied."""
from __future__ import annotations
import argparse,json,statistics
from pathlib import Path
import numpy as np
from aerospatial_tools.Observation.offline_recorded_fusion import collapse_samples,interpolate,solve_hypothesis,timestamp,run as replay
from aerospatial_tools.Observation.offline_clock_review import run as clock_review


def compare_positions(candidates,times,positions):
    results=[]
    for row in candidates:
        ref=interpolate(times,positions,row["reported_time_s"])
        if ref is None:continue
        raw=np.asarray(row["recorded_consensus_position"],float)[:2]
        fitted=np.asarray(row["visual_refined_position"],float)[:2]
        target=ref[:2]
        results.append({"video_frame":row["video_frame"],
                        "baseline_error_m":float(np.linalg.norm(raw-target)),
                        "candidate_error_m":float(np.linalg.norm(fitted-target))})
    if not results:return {"count":0,"improved":0,"baseline_median_m":None,"candidate_median_m":None,"pairs":[]}
    a=[x["baseline_error_m"] for x in results];b=[x["candidate_error_m"] for x in results]
    return {"count":len(results),"improved":sum(y<x for x,y in zip(a,b)),
            "baseline_median_m":statistics.median(a),"candidate_median_m":statistics.median(b),
            "baseline_mean_m":statistics.mean(a),"candidate_mean_m":statistics.mean(b),"pairs":results}


def run(directory,visual_name):
    data=replay(directory,visual_name)
    visual=json.loads((directory/visual_name).read_text())
    clock=clock_review(directory,visual_name)
    if clock["same_recording_relative_clock_supported"]!=1:
        return {"reason":"relative-clock-review-unresolved","internal_comparison":0,"independent_improvement":0,"clock":clock}
    shift=clock["selected_training_shift_s"]
    start=timestamp(json.loads((directory/"manifest.json").read_text())["video_creation_utc"])
    samples={}
    for label in ("txt","dat"):
        rows=[(r["recorded_time_s"],[*r[label+"_horizontal_m"],r["consensus_position_m"][2]],r["txt_frame_index"])
              for r in data["source_associations"]]
        samples[label]=collapse_samples(rows)[:2]
    modes=[]
    for used,held in (("txt","dat"),("dat","txt")):
        t,p=samples[used];rt,rp=samples[held]
        hypothesis=solve_hypothesis(visual["rows"],t,p,start,shift)
        estimate=compare_positions(hypothesis["visual_refined_rows"],rt,rp)
        modes.append({"estimated_from":used,"comparison_source":held,"direction_segments":hypothesis["segments_admitted"],**estimate})
    return {"scope":"related-controller-record leave-one-source-out diagnostic, not independent truth",
            "clock_shift_s":shift,"modes":modes,"internal_comparison":int(any(x["count"]>0 for x in modes)),
            "independent_improvement":0, "clock":clock}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("recording",type=Path);p.add_argument("visual");p.add_argument("output",type=Path)
    a=p.parse_args()
    if Path(a.visual).name!=a.visual:raise ValueError("visual source must be local")
    result=run(a.recording,a.visual)
    with a.output.open("x") as f:json.dump(result,f,allow_nan=False)
    print(json.dumps({k:v if k!="modes" else [{x:y for x,y in r.items() if x!="pairs"} for r in v]
                      for k,v in result.items() if k!="clock"}))

if __name__=="__main__":main()
