"""Single recorded-data research pipeline from verified passive source evidence.

Standalone TXT decryption and video geometry are performed before this entry
point. The artifact transaction never overwrites prior results or publishes a
metric claim without independent qualification.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import tempfile
from hashlib import sha256

import numpy as np
from aerospatial_tools.Observation.offline_recorded_fusion import run as trajectory
from aerospatial_tools.Observation.offline_relative_reconstruction import run as reconstruct
from aerospatial_tools.Observation.offline_relative_map import merge_patches
from aerospatial_tools.Observation.offline_fragment_registration import run as register_fragments
from aerospatial_tools.Observation.offline_clock_review import run as review_clock
from aerospatial_tools.Observation.offline_fusion_review import run as compare_fusion


def verify_txt(directory):
    decoded=json.loads((directory/"txt-decoded.json").read_text())
    with (directory/"flight-record.txt").open("rb") as stream:
        digest=sha256(stream.read()).hexdigest()
    if decoded.get("decrypted") != 1 or decoded.get("source_sha256")!=digest:
        raise ValueError("decoded TXT identity mismatch")
    return digest


def write(path,data):
    with path.open("x",encoding="utf-8") as f:
        json.dump(data,f,allow_nan=False)
        f.write("\n")


def run(directory,visual_name,output,alternative_visual=None):
    if output.exists() or output.is_symlink():
        raise FileExistsError("refusing to replace an existing result directory")
    digest=verify_txt(directory)
    if Path(visual_name).name!=visual_name:raise ValueError("visual source must be local")
    visual=json.loads((directory/visual_name).read_text())
    traj=trajectory(directory,visual_name)
    alternate=None
    if alternative_visual is not None:
        if Path(alternative_visual).name!=alternative_visual:raise ValueError("alternate visual source must be local")
        alternate=trajectory(directory,alternative_visual)
    patches=reconstruct(directory,visual_name,carry=False)
    parts,checks=merge_patches(patches["patches"],visual["rows"],
                               np.asarray(visual["nominal_intrinsics"]),optimize=True)
    local_map={"scope":"unscaled local map with same-recording holdout reprojection",
               "source_sha256":visual["source_sha256"],"components":parts,"link_checks":checks,
               "metric_map":0,"independent_reference":0}
    nonempty=sum(bool(x["points"]) for x in parts)
    if not traj["recorded_trajectory"] or not nonempty:raise ValueError("no functional recorded output")
    summary={"functional_pipeline":1,"source_txt_sha256":digest,
             "source_txt_frames":traj["source_txt_frames"],"recorded_trajectory_rows":traj["unique_reported_times"],
             "video_candidates":traj["video_candidates"],"visual_relative_hypotheses":sum(r["status"]=="relative" for r in visual["rows"]),
             "visual_refined_candidate_count":sum(h["visual_refined_count"] for h in traj["visual_hypotheses"]),
             "alternative_visual_refined_candidate_count":0 if alternate is None else sum(h["visual_refined_count"] for h in alternate["visual_hypotheses"]),
             "relative_3d_points":patches["points"],"local_components":nonempty,
             "merged_components":sum(x["patch_count"]>1 for x in parts),
             "local_scale_links_passed":sum(x["accepted"] for x in checks),
             "verified_exposure_alignment":0,"validated_metric_fusion":0,"metric_map":0,
             "independent_reference":0}
    # Independently review time and relative source consistency, preserving
    # missing external truth as a separate failure gate.
    timing=review_clock(directory,visual_name)
    comparison=None
    if alternative_visual is not None:
        alternative_timing=review_clock(directory,alternative_visual)
        comparison=compare_fusion(directory,alternative_visual)
    else:
        alternative_timing=None
    summary["relative_clock_support_primary"]=timing["same_recording_relative_clock_supported"]
    summary["relative_clock_support_alternative"]=0 if alternative_timing is None else alternative_timing["same_recording_relative_clock_supported"]
    summary["related_source_comparison"]=0 if comparison is None else comparison["internal_comparison"]
    # Publish all results together, or no completed result at all.
    with tempfile.TemporaryDirectory(prefix="offline-research-",dir=output.parent) as temporary:
        tmp=Path(temporary)/"result";tmp.mkdir(mode=0o700)
        write(tmp/"trajectory.json",traj);write(tmp/"relative-patches.json",patches)
        if alternate is not None:write(tmp/"trajectory-alternative.json",alternate)
        write(tmp/"relative-map.json",local_map)
        # The same source geometry drives the checked cross-fragment forest.
        registered=register_fragments(directory,tmp/"relative-map.json",tmp/"relative-patches.json",visual_name,neighbor_span=3)
        write(tmp/"registered-relative-map.json",registered)
        summary["cross_fragment_links"]=registered["cross_fragment_links"]
        summary["registered_relative_components"]=registered["result_components"]
        summary["global_relative_connectivity"]=registered["global_relative_connectivity"]
        write(tmp/"clock-review.json",{"primary":timing,"alternative":alternative_timing})
        if comparison is not None:write(tmp/"fusion-review.json",comparison)
        write(tmp/"summary.json",summary)
        if output.exists() or output.is_symlink():raise FileExistsError("result path already exists")
        os.rename(tmp,output)
    return summary


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("recording",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--visual",default="relative-geometry-original-resolution.json")
    p.add_argument("--alternative-visual")
    a=p.parse_args()
    print(json.dumps(run(a.recording,a.visual,a.output,a.alternative_visual),allow_nan=False))


if __name__=="__main__":main()
