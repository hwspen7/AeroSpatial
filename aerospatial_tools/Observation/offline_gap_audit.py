"""Generate an auditable time-indexed inventory of tested recorded map gaps."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path

def audit(proposals, poses, timeline, graph, placement):
    if len({x["source_sha256"] for x in (proposals,poses,timeline,graph)})!=1:
        raise ValueError("source identity mismatch")
    pts=timeline["presentation_seconds"]
    parts=poses["components"]
    if not pts or not all(math.isfinite(x) for x in pts) or any(b<=a for a,b in zip(pts,pts[1:])):
        raise ValueError("invalid presentation timeline")
    intervals=[]
    for check in proposals["checks"]:
        a,b=check["target_component"],check["source_component"]
        if type(a) is not int or type(b) is not int or not 0<=a<b<len(parts):
            raise ValueError("invalid bridge component index")
        start,end=parts[a]["last_frame"],parts[b]["first_frame"]
        if not 0<=start<end<len(pts):
            raise ValueError("invalid bridge image interval")
        intervals.append({"before_pts_s":pts[start],"after_pts_s":pts[end],
                          "accepted":bool(check["accepted"]),"matches":check["matches"],
                          "reason":check["reason"],"heldout_p95_px":check.get("heldout_p95_px")})
    return {"scope":"tested candidate intervals only",
            "connected_component_count":graph["combined_components"],
            "provisional_placements":placement["placed_components"],
            "tested":len(intervals),"accepted":sum(x["accepted"] for x in intervals),
            "reasons":dict(Counter(x["reason"] for x in intervals)),"intervals":intervals,
            "independent_accuracy_claim":0}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("recording",type=Path); p.add_argument("output",type=Path)
    a=p.parse_args()
    names=("relative-intermediate-bridges.json","relative-multiview-map-observations.json",
           "video-timeline.json","relative-multisampling-intermediate.json","relative-map-telemetry-placement.json")
    r=audit(*(json.loads((a.recording/n).read_text()) for n in names))
    with a.output.open("x") as dst:json.dump(r,dst,indent=2,allow_nan=False)
    print(json.dumps({k:v for k,v in r.items() if k!="intervals"}))
if __name__=="__main__":main()
