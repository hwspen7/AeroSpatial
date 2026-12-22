"""One-command, non-destructive replay of the recorded map closure stage."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import tempfile

import numpy as np

from aerospatial_tools.Observation.offline_joint_bridges import run as bridges
from aerospatial_tools.Observation.offline_multisampling_map import run as rebuild
from aerospatial_tools.Observation.offline_map_placement import run as place
from aerospatial_tools.Observation.offline_map_export import run as export
from aerospatial_tools.VisualFrontend.aerial_frontend import MIN_INLIERS


def membership(graph):
    return {i: j for j, group in enumerate(graph["components"])
            for i in group["source_multiview_components"]}


def summarize(before, after, prior, placement, evidence, legacy):
    if len({obj["source_sha256"] for obj in (before, after, evidence, legacy)}) != 1:
        raise ValueError("recording identity mismatch")
    old, new = membership(before), membership(after)
    if (set(old) != set(new) or len(new) != after["original_multiview_components"]
            or sum(len(c["source_multiview_components"]) for c in after["components"]) != len(new)
            or after["points"] != before["points"]
            or any(len({new[i] for i in g["source_multiview_components"]}) != 1
                   for g in before["components"])):
        raise ValueError("partition or point conservation failure")

    def placed(g, report):
        return {i for j in report["placements"] if j["accepted"]
                for i in g["components"][j["component"]]["source_multiview_components"]}

    def key(x):
        return x["target_component"], x["source_component"]

    old_checks = {key(x): x for x in legacy["checks"]}
    failed = [x for x in evidence["checks"]
              if key(x) in old_checks and
              old_checks[key(x)]["reason"] == "insufficient-chained-track-identities"]
    survived = [min(x["forward"]["survived"], x["reverse"]["survived"]) for x in failed]
    groups = {}
    for label, predicate in (
            ("original_intervals", lambda x: key(x) in old_checks),
            ("common_frame", lambda x: not x["alternate"] and x["shared_frame"]),
            ("alternate_sampling", lambda x: x["alternate"])):
        rows = [x for x in evidence["checks"] if predicate(x)]
        groups[label] = dict(tested=len(rows), passed=sum(x["accepted"] for x in rows),
                             reasons=dict(Counter(x["reason"] for x in rows)))
    if groups["original_intervals"]["tested"] != len(old_checks):
        raise ValueError("previous interval coverage incomplete")
    return dict(before=before["combined_components"], after=after["combined_components"],
                net_joins=before["combined_components"] - after["combined_components"],
                points=after["points"], previous_placed_points=prior["placed_points"],
                provisional_points=placement["placed_points"],
                provisional_groups=placement["placed_components"],
                lost_provisional_source_ids=sorted(placed(before, prior) - placed(after, placement)),
                initial_sparse_failures=len(failed),
                both_directions_sufficient=sum(x >= MIN_INLIERS for x in survived),
                previous_median_matches=float(np.median([old_checks[key(x)]["matches"]
                                                         for x in failed])) if failed else None,
                tested=evidence["bridge_candidates"], passed=evidence["accepted"],
                breakdown=groups, reasons=evidence["reasons"],
                global_relative_connectivity=after["global_relative_connectivity"],
                metric_map=0, independent_accuracy_claim=0)


def open_boundaries(graph, parts, evidence, pts):
    """Count chronological crossings separately from graph components."""
    owner = membership(graph)
    checks = {(x["target_component"], x["source_component"]): x
              for x in evidence["checks"] if not x["alternate"]}
    rows = []
    for i, part in enumerate(parts[:-1]):
        if owner[i] == owner[i+1]:
            continue
        lo, hi = part["last_frame"], parts[i+1]["first_frame"]
        x = checks.get((i, i+1))
        if x is None:
            from aerospatial_tools.Observation.callback_alignment import WINDOW
            from aerospatial_tools.Observation.consumer_fusion import SECOND
            reason = "outside-window" if pts[hi]-pts[lo] > WINDOW / SECOND else "not-tested"
            x = {"reason": reason}
        if x.get("accepted"):
            raise ValueError("admitted link missing from graph")
        rows.append(dict(x, left=i, right=i+1, left_group=owner[i], right_group=owner[i+1],
                         start_frame=lo, end_frame=hi, start_s=pts[lo], end_s=pts[hi],
                         common_image=lo == hi))
    return rows


def publish(d, out, evidence):
    if out.exists() or out.is_symlink():
        raise FileExistsError(out)
    def read(name):
        return json.loads((d / name).read_text())
    before = read("relative-multisampling-map-transforms.json")
    prior = read("relative-map-telemetry-placement.json")
    legacy = read("relative-bidirectional-bridges.json")
    graph = rebuild(d, dense_checks_name="relative-dense-bridge-graph.json",
                    dense_multiview=True, joint=evidence)
    placement = place(d, graph=graph)
    summary = summarize(before, graph, prior, placement, evidence, legacy)
    boundaries = open_boundaries(graph, read("relative-multiview-map-observations.json")["components"],
                                 evidence, read("video-timeline.json")["presentation_seconds"])
    summary.update(open_adjacent_boundaries=len(boundaries),
                   shared_image_boundaries=sum(x["common_image"] for x in boundaries),
                   boundary_reasons=dict(Counter(x["reason"] for x in boundaries)))
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        root = Path(tmp) / "maps"
        root.mkdir(mode=0o700)
        for name, data in (("summary", summary), ("map", graph), ("placement", placement),
                           ("bridges", evidence), ("open-boundaries", boundaries)):
            (root / (name + ".json")).write_text(json.dumps(data, allow_nan=False))
        counts = export(graph, placement, root / "ply")
        if counts["placed_points"] + counts["unplaced_points"] != summary["points"]:
            raise ValueError("export point count mismatch")
        from aerospatial_tools.Observation.offline_map_viewer import render
        (root / "map-review.html").write_text(render(summary, graph, placement), encoding="utf-8")
        if out.exists() or out.is_symlink():
            raise FileExistsError(out)
        os.rename(root, out)
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("recording", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    if args.output.exists() or args.output.is_symlink():
        raise FileExistsError(args.output)
    evidence = bridges(args.recording, diagnose=True, alternate=True)
    print(json.dumps(publish(args.recording, args.output, evidence), indent=2))


if __name__ == "__main__":
    main()
