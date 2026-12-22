"""Recorded-only multi-source observation and experimental local trajectory output.

No online callbacks, flight control, certified calibration, or independent truth.
The two logged positions originate from related DJI controller estimates. Their
midpoint is a descriptive consensus, not an independent precision gain.
Visual directions may refine a recorded-position hypothesis only when a
separately held-out part of the same recorded segment supports its alignment.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
import math
from pathlib import Path

import numpy as np

from aerospatial_tools.HostIO.site_geodesy import GeodeticPoint, LocalSite
from aerospatial_tools.Observation.consumer_fusion import MAX_AGE_NS, SECOND

MAX_INTERPOLATION_GAP_S = MAX_AGE_NS / SECOND
# A diagnostic direction agreement requirement, reusing the existing 10-degree
# heading envelope conservatively; not an independent accuracy acceptance gate.
DIRECTION_CHECK_DEG = 10.0


def timestamp(s):
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError("recorded timestamp lacks a zone")
    return t.timestamp()



def reported_yaw_samples(frames):
    """Keep only finite, timezone-qualified recorded gimbal observations."""
    groups = {}
    for row in frames:
        try:
            stamp = timestamp(row['custom']['date_time'])
            yaw = math.radians(float(row['gimbal']['yaw']))
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        if math.isfinite(stamp) and stamp > 1e9 and math.isfinite(yaw):
            groups.setdefault(stamp, []).append(yaw)
    times = np.array(sorted(groups))
    values = np.unwrap(np.array([np.angle(np.mean(np.exp(1j*np.asarray(groups[t])))) for t in times])) if len(times) else np.array([])
    return times, values

def _vector(value, shape):
    v = np.asarray(value, dtype=float)
    if v.shape != shape or not np.isfinite(v).all():
        raise ValueError("invalid finite vector")
    return v


def _rotation(value):
    r = _vector(value, (3, 3))
    if not np.allclose(r.T @ r, np.eye(3), atol=1e-6) or not np.isclose(np.linalg.det(r), 1., atol=1e-6):
        raise ValueError("invalid proper rotation")
    return r


def collapse_samples(samples):
    """Combine duplicate reported times once, preserving every source ID."""
    groups = {}
    for t, position, source in samples:
        if not math.isfinite(t):
            raise ValueError("invalid reported time")
        groups.setdefault(t, []).append((_vector(position, (3,)), source))
    if len(groups) < 2:
        raise ValueError("insufficient unique source times")
    times = np.array(sorted(groups))
    positions = np.stack([np.median(np.stack([p for p, _ in groups[t]]), axis=0) for t in times])
    return times, positions, [[s for _, s in groups[t]] for t in times]


def interpolate(times, positions, t):
    if not math.isfinite(t):
        return None
    i = int(np.searchsorted(times, t))
    if i < len(times) and times[i] == t:
        return positions[i].copy()
    if i == 0 or i == len(times):
        return None
    gap = times[i] - times[i-1]
    if not 0 < gap <= MAX_INTERPOLATION_GAP_S:
        return None
    alpha = (t-times[i-1])/gap
    return (1-alpha)*positions[i-1]+alpha*positions[i]


def unit(v):
    n = float(np.linalg.norm(v))
    return None if not math.isfinite(n) or n <= 1e-9 else v/n


def direction_fit(local, measured, movement_lengths=None):
    """Fit on even indices and check on odd indices; never score training as holdout."""
    a, b = np.asarray(local, dtype=float), np.asarray(measured, dtype=float)
    if a.shape != b.shape or a.ndim != 2 or a.shape[1] != 3 or len(a) < 6:
        return None
    if not np.isfinite(a).all() or not np.isfinite(b).all():
        return None
    u = a[::2]; v = b[::2]
    if min(np.linalg.matrix_rank(u), np.linalg.matrix_rank(v)) < 2:
        return None
    if movement_lengths is None:
        weights = np.ones(len(a))
    else:
        lengths = np.asarray(movement_lengths, dtype=float)
        if lengths.shape != (len(a),) or not np.isfinite(lengths).all() or np.any(lengths <= 0):
            raise ValueError("invalid positive displacement lengths")
        # Small source displacements are more vulnerable to endpoint position
        # perturbations. Inverse first-order angular variance is proportional
        # to squared displacement for equal endpoint variance.
        weights = np.square(lengths / max(lengths))
    left, _, right = np.linalg.svd((v * weights[::2, None]).T @ u)
    sign = np.linalg.det(left @ right)
    r = left @ np.diag([1.,1.,sign]) @ right
    error = np.degrees(np.arccos(np.clip(np.sum((a[1::2] @ r.T)*b[1::2],axis=1), -1.,1.)))
    return r, error.tolist()


def segments(rows):
    """A planar, lost, or rotation-only pair breaks the translation segment."""
    current=[]; basis=np.eye(3); prior=None
    for row in rows:
        if row.get("status") != "relative":
            if current: yield current
            current=[]; basis=np.eye(3); prior=None
            continue
        if prior is not None and row["first_frame"] != prior:
            if current: yield current
            current=[]; basis=np.eye(3)
        r=_rotation(row["nominal_relative_rotation"])
        d=unit(_vector(row["translation_unit_direction"],(3,)))
        if d is None: raise ValueError("zero translation direction")
        local=basis @ (-r.T @ d)
        current.append((row, local))
        basis=basis@r.T
        prior=row["second_frame"]
    if current: yield current


def solve_hypothesis(rows, times, positions, start, shift, *, allowed_frames=None):
    track=[]; checks=[]
    for seq in segments(rows):
        candidates=[]
        for row,d in seq:
            if allowed_frames is not None and row["second_frame"] not in allowed_frames:continue
            a=interpolate(times,positions,start+row["first_pts_s"]+shift)
            b=interpolate(times,positions,start+row["second_pts_s"]+shift)
            observed=None if a is None or b is None else unit(b-a)
            if observed is not None: candidates.append((row,d,a,b,observed))
        fit=direction_fit([c[1] for c in candidates],[c[4] for c in candidates],
                          [float(np.linalg.norm(c[3]-c[2])) for c in candidates])
        if fit is None:
            checks.append({"pairs":len(seq),"reason":"insufficient-direction-support","admitted":False})
            continue
        r,errors=fit
        admit=bool(errors and max(errors)<=DIRECTION_CHECK_DEG)
        checks.append({"pairs":len(seq),"fit_pairs":len(candidates),"holdout_errors_deg":errors,
                       "admitted":admit,"reason":"heldout-consistency" if admit else "heldout-direction-disagreement"})
        if not admit: continue
        # Only the held-out samples are exported as visual-refined candidates.
        # Scale is inherited from the recorded displacement; no metric-map claim.
        for row,d,a,b,observed in candidates[1::2]:
            world=r@d
            distance=float(np.dot(b-a,world))
            if distance<=0: continue
            estimate=a+distance*world
            track.append({"video_frame":row["second_frame"],"reported_time_s":start+row["second_pts_s"]+shift,
                          "recorded_consensus_position":b.tolist(),"visual_refined_position":estimate.tolist(),
                          "scale_provenance":"recorded-telemetry-projection",
                          "qualification":"same-recording-holdout-consistency-only"})
    return {"clock_shift_s":shift,"segment_checks":checks,"visual_refined_rows":track,
            "visual_refined_count":len(track),"segments_admitted":sum(c["admitted"] for c in checks)}


def estimate_clock_shift(rows,times,positions,start,minimum,maximum):
    if not (math.isfinite(minimum) and math.isfinite(maximum) and minimum<=maximum):
        raise ValueError("invalid measured shift interval")
    cadence=float(np.median(np.diff(times)))
    if not math.isfinite(cadence) or cadence<=0:raise ValueError("invalid source cadence")
    shifts=np.linspace(minimum,maximum,max(2,min(128,math.ceil((maximum-minimum)/cadence)+1)))
    trials=[]
    # Compare only the common support across every shift. Train on alternating
    # edges and choose a clock offset solely on its training direction loss.
    common=[]
    for seq in segments(rows):
        comparable=[]
        for row,d in seq:
            values=[]
            for shift in shifts:
                a=interpolate(times,positions,start+row["first_pts_s"]+shift)
                b=interpolate(times,positions,start+row["second_pts_s"]+shift)
                u=None if a is None or b is None else unit(b-a)
                if u is None:break
                values.append((u,float(np.linalg.norm(b-a))))
            if len(values)==len(shifts):comparable.append((d,values,row["second_frame"]))
        if len(comparable)>=6:common.append(comparable)
    if not common:return None
    for j,shift in enumerate(shifts):
        training_errors=[]
        for seq in common:
            a=np.array([x[0] for x in seq])
            b=np.array([x[1][j][0] for x in seq])
            lengths=[x[1][j][1] for x in seq]
            fit=direction_fit(a,b,lengths)
            if fit is None:break
            rot,_unused_holdout=fit
            error=np.degrees(np.arccos(np.clip(np.sum((a[::2]@rot.T)*b[::2],axis=1),-1.,1.)))
            training_errors.extend(error.tolist())
        else:
            if training_errors:trials.append({"shift_s":float(shift),"training_median_deg":float(np.median(training_errors)),
                                             "training_count":len(training_errors)})
    if not trials:return None
    selected=min(trials,key=lambda x:(x["training_median_deg"],x["shift_s"]))
    return {"selected":selected,"trials":trials,"common_segments":len(common),"cadence_s":cadence,
            "common_second_frames":[x[2] for seq in common for x in seq],
            "scope":"same-recording training-selected offset hypothesis, not independent exposure calibration"}


def _read(directory, name):
    return json.loads((directory/name).read_text())


def run(directory, visual_name="relative-pose-observations.json"):
    assoc=_read(directory,"combined-source-associations.json")
    for name,digest in assoc["source_identity"].items():
        if name not in {"txt-decoded.json","source-records.jsonl","video-timeline.json","offline-intake-complete.json"}:
            raise ValueError("unexpected source identity")
        if sha256((directory/name).read_bytes()).hexdigest()!=digest:
            raise ValueError("source changed: "+name)
    if set(assoc["source_identity"])!={"txt-decoded.json","source-records.jsonl","video-timeline.json","offline-intake-complete.json"}:
        raise ValueError("incomplete source identity")
    txt=_read(directory,"txt-decoded.json")
    if txt.get("decrypted")!=1: raise ValueError("TXT record not decoded")
    dat={r["source_row"]:r for r in _read(directory,"offline-intake-complete.json")["observations"]}
    timeline=_read(directory,"video-timeline.json")
    visual=_read(directory,visual_name)
    if visual["source_sha256"]!=timeline["source_sha256"]:
        raise ValueError("visual and recorded video identity mismatch")
    identities=assoc["associations"]
    if not identities: raise ValueError("no source associations")
    start=timestamp(_read(directory,"manifest.json")["video_creation_utc"])
    first=txt["frames"][identities[0]["txt_frame_index"]]["osd"]
    site=LocalSite(GeodeticPoint(first["latitude"],first["longitude"],0.),"offline-recorded-enu")
    source_samples=[]; original=[]
    for link in identities:
        i=link["txt_frame_index"]; f=txt["frames"][i]; o=f["osd"]; d=dat[link["dat_source_row"]]
        t=timestamp(f["custom"]["date_time"])
        a=np.array(site.horizontal_enu(o["latitude"],o["longitude"]))
        b=np.array(site.horizontal_enu(d["reported_latitude_deg"],d["reported_longitude_deg"]))
        consensus=(a+b)/2.
        pos=np.r_[consensus,float(o["height"])]
        original.append({"txt_frame_index":i,"dat_source_row":d["source_row"],"recorded_time_s":t,
                         "txt_horizontal_m":a.tolist(),"dat_horizontal_m":b.tolist(),
                         "consensus_position_m":pos.tolist(),"horizontal_source_disagreement_m":float(np.linalg.norm(a-b)),
                         "gimbal":f["gimbal"],"camera":f["camera"],
                         "vertical_provenance":"TXT reported local relative height; datum not independently checked"})
        source_samples.append((t,pos,i))
    times,positions,source_ids=collapse_samples(source_samples)
    track=[{"reported_time_s":float(t),"position_m":x.tolist(),"source_txt_frames":s,
            "quality":"related-source-consensus-unvalidated"} for t,x,s in zip(times,positions,source_ids)]
    video=[]
    for i,t in enumerate(timeline["presentation_seconds"]):
        x=interpolate(times,positions,start+t)
        video.append({"frame_index":i,"presentation_time_s":t,"position_m":None if x is None else x.tolist(),
                      "reason":"outside-recorded-support-or-timing-gap" if x is None else "container-clock-candidate"})
    hypotheses=[solve_hypothesis(visual["rows"],times,positions,start,shift) for shift in
                (0.,float(assoc["camera_counter_disagreement_s"]["median"]))]
    limits=assoc["camera_counter_disagreement_s"]
    offset_fit=estimate_clock_shift(visual["rows"],times,positions,start,float(limits["min"]),float(limits["max"]))
    if offset_fit is not None:
        hypotheses.append(solve_hypothesis(visual["rows"],times,positions,start,offset_fit["selected"]["shift_s"],
                                          allowed_frames=set(offset_fit["common_second_frames"])))
    return {"scope":"offline recorded multi-source trajectory hypotheses; not independent metric qualification",
            "coordinate_frame":"local horizontal ENU plus reported relative height",
            "recorded_trajectory":track,"source_associations":original,"video_frame_candidates":video,
            "visual_hypotheses":hypotheses,"clock_offset_fit":offset_fit,"source_visual_rows":visual["rows"],
            "source_identity":assoc["source_identity"]|{visual_name:sha256((directory/visual_name).read_bytes()).hexdigest()},"source_txt_frames":len(original),
            "unique_reported_times":len(track),"video_candidates":sum(x["position_m"] is not None for x in video),
            "independent_reference":0,"verified_exposure_alignment":0,"validated_metric_fusion":0,
            "metric_map":0}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("recording",type=Path); p.add_argument("output",type=Path)
    p.add_argument("--visual",default="relative-pose-observations.json")
    args=p.parse_args()
    if Path(args.visual).name != args.visual: raise ValueError("visual source must be a local file name")
    report=run(args.recording,args.visual)
    with args.output.open("x") as out: json.dump(report,out,allow_nan=False)
    print(json.dumps({k:report[k] for k in ("source_txt_frames","unique_reported_times","video_candidates",
          "independent_reference","verified_exposure_alignment","validated_metric_fusion","metric_map")}|{
          "visual_hypotheses":[{"shift":x["clock_shift_s"],"admitted":x["segments_admitted"],"refined":x["visual_refined_count"]} for x in report["visual_hypotheses"]]}))


if __name__=="__main__": main()
