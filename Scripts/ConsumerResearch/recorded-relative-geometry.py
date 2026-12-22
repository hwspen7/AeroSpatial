"""Reproduce recorded nominal image pair observations without live-clock claims."""
import argparse, hashlib, json, math
from pathlib import Path
from collections import Counter
import cv2
import numpy as np
from aerospatial_tools.VisualFrontend.aerial_frontend import estimate_aerial_pair

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--stride",type=int,required=True)
    p.add_argument("--width",type=int,required=True)
    a=p.parse_args()
    if a.stride<=0 or a.width<=0: raise ValueError("invalid sampling")
    d=a.directory
    timeline=json.loads((d/"video-timeline.json").read_text()); pts=timeline["presentation_seconds"]
    assoc=json.loads((d/"combined-source-associations.json").read_text())
    if hashlib.file_digest((d/"video.mp4").open("rb"),"sha256").hexdigest()!=timeline["source_sha256"]:
        raise ValueError("video identity changed")
    start=min(pts[x["container_clock_candidate_video_frame_index"]] for x in assoc["associations"])
    end=max(pts[x["container_clock_candidate_video_frame_index"]] for x in assoc["associations"])
    cap=cv2.VideoCapture(str(d/"video.mp4")); previous=None; out=[]; i=0; k=None
    try:
        while True:
            ok,image=cap.read()
            if not ok: break
            idx=i; i+=1
            if idx>=len(pts): raise ValueError("decode count exceeds native timeline")
            if not start<=pts[idx]<=end or idx%a.stride: continue
            h=round(image.shape[0]*a.width/image.shape[1]); w=a.width
            if k is None:
                f=math.hypot(w,h)/(2*math.tan(math.radians(42)))
                k=np.array([[f,0,(w-1)/2],[0,f,(h-1)/2],[0,0,1.]])
            gray=cv2.cvtColor(cv2.resize(image,(w,h),interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2GRAY)
            if previous is not None:
                old,old_i=previous
                r=estimate_aerial_pair(old,gray,k,1_000_000_000+round(pts[old_i]*1e9),1_000_000_000+round(pts[idx]*1e9))
                out.append({"first_frame":old_i,"second_frame":idx,"first_pts_s":pts[old_i],"second_pts_s":pts[idx],
                            "status":r.status,"reason":r.reason,"nominal_relative_rotation":None if r.rotation is None else r.rotation.tolist(),
                            "translation_unit_direction":r.translation_direction,"scale_provenance":r.scale_provenance,
                            "inliers":r.inliers,"median_reprojection_px":r.median_reprojection_px})
                if len(out)%40==0: print("pairs",len(out),"states",dict(Counter(x["status"] for x in out)),flush=True)
            previous=(gray,idx)
    finally: cap.release()
    if i!=len(pts) or not out: raise ValueError("incomplete native timeline")
    result={"scope":"unscaled nominal image-geometry diagnostic; no metric accuracy claim",
            "source_sha256":timeline["source_sha256"],"nominal_fov_source":"https://www.dji.com/mavic-air-2/specs",
            "nominal_intrinsics":k.tolist(),"rows":out,"counts":dict(Counter(x["status"] for x in out)),
            "stride":a.stride,"width":a.width,"independent_truth":0}
    with a.output.open("x") as f: json.dump(result,f,allow_nan=False)
    print(json.dumps({"pairs":len(out),"counts":result["counts"]}))

if __name__=="__main__": main()
