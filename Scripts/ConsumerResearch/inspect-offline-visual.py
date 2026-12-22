"""Measure existing aerial feature-tracking behavior on a recorded video."""
import argparse
import hashlib
import json
from pathlib import Path
import time

import cv2
import numpy as np

from aerospatial_tools.VisualFrontend.aerial_frontend import _flow, _admissible_image, MIN_PARALLAX_PX


def track_recording(video, timeline):
    with video.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != timeline["source_sha256"]:
        raise ValueError("video identity mismatch")
    capture = cv2.VideoCapture(str(video))
    previous = None
    pairs = []
    count = 0
    started = time.perf_counter()
    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            if not _admissible_image(gray):
                raise ValueError("inadmissible image")
            if previous is not None:
                a, b, candidates = _flow(previous, gray)
                motion = float(np.median(np.linalg.norm(b-a, axis=1))) if len(a) else None
                pairs.append({"first_frame": count-1, "second_frame": count,
                              "candidates": candidates, "verified_tracks": len(a),
                              "median_pixel_motion": motion})
            previous = gray
            count += 1
    finally:
        capture.release()
    if count != len(timeline["presentation_seconds"]) or not pairs:
        raise ValueError("video front-end count disagrees with independent native decode")
    motions = [p["median_pixel_motion"] for p in pairs if p["median_pixel_motion"] is not None]
    total = sum(p["candidates"] for p in pairs)
    verified = sum(p["verified_tracks"] for p in pairs)
    return {"summary": {
        "scope": "existing-visual-frontend-track-observation-only", "source_sha256": digest,
        "pair_count": len(pairs), "decoded_frames": count,
        "total_candidate_tracks": total, "total_verified_tracks": verified,
        "verified_fraction": verified/total if total else None,
        "median_pair_pixel_motion": float(np.median(motions)) if motions else None,
        "p95_pair_pixel_motion": float(np.quantile(motions,.95)) if motions else None,
        "existing_min_parallax_px": MIN_PARALLAX_PX,
        "pairs_with_raw_image_motion_below_existing_min_parallax": sum(m < MIN_PARALLAX_PX for m in motions),
        "wall_seconds": time.perf_counter()-started, "metric_map": 0, "validated_fusion": 0
    }, "pairs": pairs}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("video", type=Path)
    p.add_argument("timeline", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    result = track_recording(args.video, json.loads(args.timeline.read_text()))
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(json.dumps(result["summary"], indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
