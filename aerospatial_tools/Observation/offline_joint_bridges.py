"""Register frozen local maps using the same fresh tracks in both reconstructions."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import file_digest
import json
from pathlib import Path

import cv2
import numpy as np

from aerospatial_tools.Observation.callback_alignment import WINDOW
from aerospatial_tools.Observation.consumer_fusion import SECOND
from aerospatial_tools.Observation.offline_bridge_tracks import follow_tracks
from aerospatial_tools.Observation.offline_fragment_registration import fit_similarity, refine_similarity_pixels
from aerospatial_tools.Observation.offline_multiview_registration import camera_view
from aerospatial_tools.Observation.offline_relative_map import (
    MAX_HOLDOUT_REPROJECTION_PX as LIMIT, project, mutual_pixel_matches, optimize_scale_on_training,
)
from aerospatial_tools.VisualFrontend.aerial_frontend import (
    MIN_CELLS, MIN_INLIERS, MIN_PARALLAX_PX, _seeds, _inside, _spatial_count,
)

LOCAL_ERROR = .5
STEP = 6


def camera(pose, xyz):
    return xyz @ np.asarray(pose["rotation"]).T + pose["translation"]


def triangulate(k, poses, measurements):
    """Local eligibility only. No candidate cross-map transform is used here."""
    matrices = [k @ np.column_stack((p["rotation"], p["translation"])) for p in poses]
    h = cv2.triangulatePoints(*matrices, *(v.T.copy() for v in measurements))
    valid = np.isfinite(h).all(axis=0) & (np.abs(h[3]) > 1e-10)
    x = np.divide(h[:3], h[3], out=np.zeros_like(h[:3]), where=valid).T
    rays = []
    for p, uv in zip(poses, measurements):
        y = camera(p, x)
        valid &= np.linalg.norm(project(k, y) - uv, axis=1) <= LOCAL_ERROR
        ray = y @ np.asarray(p["rotation"])
        rays.append(ray / np.maximum(1e-12, np.linalg.norm(ray, axis=1)[:, None]))
    valid &= np.sum(rays[0] * rays[1], axis=1) <= np.cos(np.deg2rad(1.))
    return x, valid


def advance(a, b, seeds):
    """Return original row indices directly. Never recover IDs by pixel rounding."""
    q, ok, _ = cv2.calcOpticalFlowPyrLK(a, b, seeds, None)
    if q is None or ok is None:
        return np.empty(0, int), seeds[:0]
    ids = np.flatnonzero((ok.ravel() > 0) & _inside(q, b.shape))
    if not len(ids):
        return ids, seeds[:0]
    back, ok, _ = cv2.calcOpticalFlowPyrLK(b, a, q[ids], None)
    if back is None or ok is None:
        return ids[:0], seeds[:0]
    keep = (ok.ravel() > 0) & (np.linalg.norm(back - seeds[ids], axis=1) < .7)
    return ids[keep], q[ids[keep]]


def path(start, end):
    if start == end:
        return [start]
    count = (abs(end - start) + STEP - 1) // STEP
    return np.rint(np.linspace(start, end, count + 1)).astype(int).tolist()


def routes(frames):
    # The inner images can be interleaved across sampling rates.
    ordered = sorted(set(frames))
    center = (frames[1] + frames[2]) // 2
    for direction in (-1, 1):
        f = center
        chain = [f]
        for g in sorted(ordered, reverse=direction < 0):
            if (g - f) * direction > 0:
                chain.extend(path(f, g)[1:])
                f = g
        yield chain


def track(images, frames):
    chains = list(routes(frames))
    center = chains[0][0]
    seeds = _seeds(images[center]).reshape(-1, 2)
    tracks = {center: seeds}
    for chain in chains:
        for a, b in zip(chain, chain[1:]):
            if len(tracks[a]) < MIN_INLIERS:
                return None, len(seeds), len(tracks[a])
            idx, points = advance(images[a], images[b], tracks[a])
            tracks = {f: v[idx] for f, v in tracks.items() if f in frames or f == center}
            tracks[b] = points
    return [tracks[f].astype(float) for f in frames], len(seeds), len(tracks[center])


def fit(k, poses, uv, a, b, train, shared):
    """Map b into a. Both directions of an identity have the same partition."""
    p, q, r, s = poses
    sv, tv = camera_view(s), camera_view(p)
    if shared:
        # Fit on training only, with a hard camera tie and positive scale.
        rot = np.asarray(q["rotation"]).T @ np.asarray(r["rotation"])
        ca, cb = (np.asarray(camera_view(v)["camera_origin"]) for v in (q, r))
        ratios = camera(q, a[train])[:, 2] / camera(r, b[train])[:, 2]
        def model(scale):
            return scale, rot, ca - scale * (rot @ cb)
        def loss(scale):
            e = errors(k, poses, [v[train] for v in uv], a[train], b[train], model(scale))
            return np.mean(np.where(e <= LIMIT, .5 * e**2, LIMIT * (e - .5 * LIMIT)))
        return model(optimize_scale_on_training(ratios, loss))

    x, y = b[train], a[train]
    # The local depths can be noisy. Optimize in pixels before imposing the
    # final training consensus, not on the initial 3D least squares estimate.
    base = fit_similarity(x, y)
    return refine_similarity_pixels(base, x, y, uv[3][train], uv[0][train], sv, tv, k)


def errors(k, poses, uv, a, b, model):
    scale, rot, t = model
    left = scale * b @ rot.T + t
    right = (a - t) @ rot / scale
    return np.maximum.reduce([
        np.linalg.norm(project(k, camera(p, x)) - v, axis=1)
        for p, v, x in zip(poses, uv, (left, left, right, right))
    ])


def check(k, poses, uv, shape):
    def reject(reason):
        return dict(info, accepted=False, reason=reason)

    info = {"matches": 0}
    if uv is None or len(uv[0]) < MIN_INLIERS:
        return reject("insufficient-complete-tracks")
    if any(v.shape != uv[0].shape or not np.isfinite(v).all() for v in uv):
        return reject("invalid-measurement")
    if len({p["frame"] for p in poses}) < 3:
        return reject("insufficient-independent-views")
    a, good_a = triangulate(k, poses[:2], uv[:2])
    b, good_b = triangulate(k, poses[2:], uv[2:])
    valid = good_a & good_b
    count = int(valid.sum())
    info.update(matches=count, left_local=int(good_a.sum()), right_local=int(good_b.sum()))
    if count < MIN_INLIERS:
        return reject("insufficient-joint-triangulation")
    uv = [v[valid] for v in uv]
    a, b = a[valid], b[valid]
    train = np.arange(count) % 3 != 0
    shared = poses[1]["frame"] == poses[2]["frame"]
    try:
        model = fit(k, poses, uv, a, b, train, shared)
    except (ValueError, cv2.error, np.linalg.LinAlgError):
        return reject("degenerate-training-fit")
    scale, rot, t = model
    if not np.isfinite(scale) or scale <= 0 or not np.isfinite(t).all():
        return reject("invalid-similarity")
    e = errors(k, poses, uv, a, b, model)
    support = train & (e <= LIMIT)
    info.update(training_inliers=int(support.sum()), training_count=int(train.sum()))
    if support.sum() < max(12, np.ceil(.8 * train.sum())):
        return reject("insufficient-training-consensus")
    cells = min(_spatial_count(v[support], shape) for v in uv)
    info["occupied_cells"] = cells
    if cells < MIN_CELLS:
        return reject("insufficient-spatial-support")
    for i, j in ((0, 1), (2, 3)):
        rr = np.asarray(poses[j]["rotation"]) @ np.asarray(poses[i]["rotation"]).T
        rays = np.column_stack((uv[i][support], np.ones(support.sum()))) @ np.linalg.inv(k).T
        parallax = np.linalg.norm(project(k, rays @ rr.T) - uv[j][support], axis=1)
        if not np.isfinite(parallax).all() or np.median(parallax) < MIN_PARALLAX_PX:
            return reject("unobservable-scale")
    held = e[~train]
    if len(held) < 8 or not np.isfinite(held).all():
        return reject("invalid-heldout-projection")
    p95 = float(np.quantile(held, .95))
    info.update(heldout_count=len(held), heldout_p95_px=p95)
    if p95 > LIMIT:
        return reject("cross-projection-heldout-rejection")
    return dict(info, accepted=True, reason="checked-joint-track", scale=float(scale),
                rotation=rot.tolist(), translation=t.tolist())


def candidates(parts, graph, pts):
    membership = {i: j for j, g in enumerate(graph["components"])
                  for i in g["source_multiview_components"]}
    if set(membership) != set(range(len(parts))) or sum(
            len(g["source_multiview_components"]) for g in graph["components"]) != len(parts):
        raise ValueError("invalid component partition")
    jobs = []
    for i, part in enumerate(parts):
        for j in range(i + 1, min(i + 4, len(parts))):
            if membership[i] == membership[j]:
                continue
            poses = part["poses"][-2:] + parts[j]["poses"][:2]
            frames = [p["frame"] for p in poses]
            left, lo, hi, right = frames
            if not 0 <= left < lo <= hi < right < len(pts):
                continue
            if pts[hi] - pts[lo] > WINDOW / SECOND:
                continue
            required = set().union(*routes(frames))
            required.update(range(lo, hi, STEP))
            jobs.append((i, j, poses, frames, required))
    return sorted(jobs, key=lambda x: x[3][-1])


def alternate_candidates(parts, dense, offset, graph, *, start=0):
    # Prefer overlapping spans, then a gap within one tracking step.
    owner = {t["component"]: i for i, g in enumerate(graph["components"])
             for t in g["component_transforms"]}
    jobs = []
    for j, other in enumerate(dense):
        options = [(start + i, part) for i, part in enumerate(parts)
                   if part["first_frame"] <= other["last_frame"] + STEP
                   and other["first_frame"] <= part["last_frame"] + STEP]
        if j and 0 <= other["first_frame"] - dense[j-1]["last_frame"] <= STEP:
            options.append((offset + j - 1, dense[j-1]))
        for i, part in options:
            if i in owner and owner[i] == owner.get(offset + j):
                continue
            choices = []
            for a, b in zip(part["poses"], part["poses"][1:]):
                for c, d in zip(other["poses"], other["poses"][1:]):
                    gap = max(0, a["frame"] - d["frame"], c["frame"] - b["frame"])
                    if gap > STEP:
                        continue
                    if len({p["frame"] for p in (a, b, c, d)}) < 3:
                        continue
                    for x, y in ((a, b), (b, a)):
                        for z, w in ((c, d), (d, c)):
                            delta = abs(y["frame"] - z["frame"])
                            choices.append((gap, delta, -abs(x["frame"] - w["frame"]), [x, y, z, w]))
            if choices:
                poses = min(choices, key=lambda x: x[:3])[3]
                frames = [p["frame"] for p in poses]
                required = set().union(*routes(frames))
                jobs.append((i, offset + j, poses, frames, required))
    return jobs


def pair_candidates(read, geometry, dg, graph, previous):
    from aerospatial_tools.Observation.offline_multisampling_map import component_views

    def views(map_name, patch_name, visual):
        local = read(map_name)
        patches = read(patch_name)
        if any(x["source_sha256"] != graph["source_sha256"] for x in (local, patches)):
            raise ValueError("pair source mismatch")
        def index(rows):
            return {(x["first_frame"], x["second_frame"]): x for x in rows}
        pi, gi = index(patches["patches"]), index(visual["rows"])
        result = []
        for part in local["components"]:
            poses = component_views(part, pi, gi)["poses"]
            result.append(dict(first_frame=poses[0]["frame"], last_frame=poses[-1]["frame"],
                               poses=poses))
        return result

    left = views("relative-local-map-with-views.json",
                 "relative-3d-patches-with-correspondences.json", geometry)
    right = views("relative-local-map-native-dense.json",
                  "relative-3d-patches-native-dense.json", dg)
    n = graph["original_multiview_components"]
    if len(left) != graph["original_pair_components"] or len(right) != graph["dense_pair_components"]:
        raise ValueError("pair node count mismatch")
    seen = {tuple(sorted(job[3])) for job in previous}
    jobs = []
    for i, j, poses, frames, needed in alternate_candidates(left, right, n+len(left), graph, start=n):
        signature = tuple(sorted(frames))
        if signature in seen:
            continue
        seen.add(signature)
        jobs.append((i, j, poses, frames, needed))
    return jobs


def run(d, *, diagnose=False, alternate=False):
    def read(name):
        return json.loads((d / name).read_text())
    maps = read("relative-multiview-map-observations.json")
    graph = read("relative-multisampling-map-transforms.json")
    geometry = read("relative-geometry-original-resolution.json")
    timeline = read("video-timeline.json")
    with (d / "video.mp4").open("rb") as f:
        digest = file_digest(f, "sha256").hexdigest()
    if any(x["source_sha256"] != digest for x in (maps, graph, geometry, timeline)):
        raise ValueError("source video mismatch")
    pts = timeline["presentation_seconds"]
    if not pts or not np.isfinite(pts).all() or not (np.diff(pts) > 0).all():
        raise ValueError("invalid video timeline")
    parts = maps["components"]
    jobs = candidates(parts, graph, pts)
    offset = len(parts) + graph["original_pair_components"] + graph["dense_pair_components"]
    if alternate:
        dense = read("relative-multiview-native-dense.json")
        dg = read("relative-geometry-native-dense.json")
        if (dense["source_sha256"] != digest or dg["source_sha256"] != digest
                or len(dense["components"]) != graph["dense_multiview_components"]
                or not np.allclose(dg["nominal_intrinsics"], geometry["nominal_intrinsics"])):
            raise ValueError("alternate map identity mismatch")
        jobs += alternate_candidates(parts, dense["components"], offset, graph)
        jobs += pair_candidates(read, geometry, dg, graph, jobs)
        if any(min(job[3]) < 0 or max(job[3]) >= len(pts) for job in jobs):
            raise ValueError("pose frame outside video")
        jobs = [job for job in jobs if abs(pts[job[3][1]] - pts[job[3][2]]) <= WINDOW / SECOND]
        jobs.sort(key=lambda job: max(job[3]))
    last = {f: idx for idx, job in enumerate(jobs) for f in job[-1]}
    k = np.asarray(geometry["nominal_intrinsics"], float)
    size = geometry["width"], round(2 * k[1, 2] + 1)
    cap = cv2.VideoCapture(str(d / "video.mp4"))
    images, checks = {}, []
    try:
        for frame in range(max(last, default=-1) + 1):
            ok, image = cap.read()
            if not ok:
                raise ValueError("incomplete bridge decode")
            if frame not in last:
                continue
            images[frame] = cv2.cvtColor(cv2.resize(image, size, interpolation=cv2.INTER_AREA),
                                         cv2.COLOR_BGR2GRAY)
            while len(checks) < len(jobs) and max(jobs[len(checks)][3]) == frame:
                i, j, poses, frames, _ = jobs[len(checks)]
                _, lo, hi, _ = frames
                uv, seeds, survived = track(images, frames)
                result = check(k, poses, uv, size[::-1])
                if diagnose and hi > lo and j < len(parts):
                    seq = [images[n] for n in range(lo, hi, STEP)] + [images[hi]]
                    for key, seq0, a, b in (("forward", seq, poses[1], poses[2]),
                                            ("reverse", seq[::-1], poses[2], poses[1])):
                        ids, q = follow_tracks(seq0, a["pixels"])
                        result[key] = {"survived": len(ids),
                                       "snapped": len(mutual_pixel_matches(q, b["pixels"]))}
                checks.append(dict(result, target_component=i, source_component=j, frames=frames,
                                   alternate=j >= len(parts), shared_frame=lo == hi, seeds=seeds, complete_tracks=survived))
                images = {n: v for n, v in images.items() if last[n] >= len(checks)}
    finally:
        cap.release()
    if len(checks) != len(jobs):
        raise ValueError("incomplete candidates")
    return dict(source_sha256=digest, original_components=len(parts), checks=checks,
                bridge_candidates=len(checks), accepted=sum(x["accepted"] for x in checks),
                reasons=dict(Counter(x["reason"] for x in checks)), metric_map=0,
                dense_offset=offset, independent_reference=0, matcher="joint-image-tracks")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--diagnose", action="store_true")
    parser.add_argument("--alternate", action="store_true")
    args = parser.parse_args()
    result = run(args.recording, diagnose=args.diagnose, alternate=args.alternate)
    with args.output.open("x") as stream:
        json.dump(result, stream, allow_nan=False)
    print(json.dumps({k: v for k, v in result.items() if k != "checks"}))


if __name__ == "__main__":
    main()
