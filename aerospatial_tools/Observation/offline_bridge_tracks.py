"""Try passive recorded-image bridge tracks through bounded intermediate views."""
from pathlib import Path
from hashlib import file_digest
from collections import Counter
import argparse
import json
import cv2
import numpy as np

from aerospatial_tools.Observation.offline_relative_reconstruction import carry_tracks
from aerospatial_tools.Observation.offline_relative_map import mutual_pixel_matches
from aerospatial_tools.Observation.offline_multiview_registration import register_distinct_views
from aerospatial_tools.VisualFrontend.aerial_frontend import MIN_INLIERS
from aerospatial_tools.Observation.callback_alignment import WINDOW
from aerospatial_tools.Observation.consumer_fusion import SECOND


def follow_tracks(images, source):
    points=np.asarray(source,float)
    ids=np.arange(len(points))
    for a,b in zip(images,images[1:]):
        if not len(points):break
        u,v=carry_tracks(a,b,points)
        assignment=mutual_pixel_matches(u,points)
        ids=np.asarray([ids[j] for i,j in assignment],dtype=int)
        points=np.asarray([v[i] for i,j in assignment],dtype=float).reshape(-1,2)
    return ids,points


def chained_matches(images, source, target):
    ids,points=follow_tracks(images,source)
    return [(int(ids[i]),j) for i,j in mutual_pixel_matches(points,target)]


def unambiguous_union(*sets):
    left={};right={}
    for matches in sets:
        for a,b in matches:
            left.setdefault(a,set()).add(b)
            right.setdefault(b,set()).add(a)
    return sorted((a,next(iter(bs))) for a,bs in left.items()
                  if len(bs)==1 and len(right[next(iter(bs))])==1)


def bidirectional_matches(images,source,target):
    middle=len(images)//2
    a,x=follow_tracks(images[:middle+1],source)
    b,y=follow_tracks(images[middle:][::-1],target)
    midpoint=[(int(a[i]),int(b[j])) for i,j in mutual_pixel_matches(x,y)]
    forward=chained_matches(images,source,target)
    reverse=[(j,i) for i,j in chained_matches(images[::-1],target,source)]
    return unambiguous_union(forward,reverse,midpoint)


def run(d, *, bidirectional=False):
    read=lambda n:json.loads((d/n).read_text())
    maps=read("relative-multiview-map-observations.json")
    graph=read("relative-multisampling-map-transforms.json")
    geometry=read("relative-geometry-original-resolution.json")
    timeline=read("video-timeline.json")
    with (d/"video.mp4").open("rb") as f:digest=file_digest(f,"sha256").hexdigest()
    if any(x["source_sha256"]!=digest for x in (maps,graph,geometry,timeline)):
        raise ValueError("source video mismatch")
    pts=timeline["presentation_seconds"]
    parts=maps["components"]
    groups={i:j for j,g in enumerate(graph["components"]) for i in g["source_multiview_components"]}
    jobs=[]
    for i,a in enumerate(parts):
        for j in range(i+1,min(len(parts),i+4)):
            if groups[i]==groups[j]:continue
            pa,pb=a["poses"][-1],parts[j]["poses"][0]
            lo,hi=pa["frame"],pb["frame"]
            if lo>=hi or pts[hi]-pts[lo]>WINDOW/SECOND:continue
            frames=list(range(lo,hi,6))+[hi]
            if len(frames)<3:continue
            jobs.append((i,j,pa,pb,frames))
    jobs.sort(key=lambda x:(x[-1][-1],x[-1][0]))
    last={f:i for i,job in enumerate(jobs) for f in job[-1]}
    k=np.asarray(geometry["nominal_intrinsics"],float)
    width=geometry["width"];height=round(2*k[1,2]+1)
    cap=cv2.VideoCapture(str(d/"video.mp4"))
    imgs={};idx=0;j=0;checks=[]
    try:
        while j<len(jobs):
            ok,img=cap.read()
            if not ok:break
            f=idx;idx+=1
            if f not in last:continue
            imgs[f]=cv2.cvtColor(cv2.resize(img,(width,height),interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2GRAY)
            while j<len(jobs) and jobs[j][-1][-1]==f:
                a,b,pa,pb,frames=jobs[j]
                seq=[imgs[n] for n in frames]
                matcher=bidirectional_matches if bidirectional else chained_matches
                matches=matcher(seq,pa["pixels"],pb["pixels"])
                if len(matches)<MIN_INLIERS:
                    result={"accepted":False,"reason":"insufficient-chained-track-identities","matches":len(matches)}
                else:
                    result=register_distinct_views(parts[a],parts[b],pa,pb,seq[0],seq[-1],k,track_matches=matches)
                checks.append({"target_component":a,"source_component":b,"intermediate_images":len(frames)-2,**result})
                j+=1
                imgs={n:v for n,v in imgs.items() if last[n]>=j}
    finally:cap.release()
    if j!=len(jobs):raise ValueError("incomplete bridge image decode")
    return {"source_sha256":digest,"original_components":len(parts),"checks":checks,
            "matcher":"bidirectional" if bidirectional else "forward","bridge_candidates":len(jobs),"accepted":sum(x["accepted"] for x in checks),
            "reasons":dict(Counter(x["reason"] for x in checks)),"metric_map":0}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("recording",type=Path);p.add_argument("output",type=Path)
    p.add_argument('--bidirectional',action='store_true')
    a=p.parse_args();result=run(a.recording,bidirectional=a.bidirectional)
    with a.output.open("x") as out:json.dump(result,out,allow_nan=False)
    print(json.dumps({k:v for k,v in result.items() if k!="checks"}))
if __name__=="__main__":main()
