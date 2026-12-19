"""Held-out relevance scoring for an actual passive appearance replay."""

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import runpy
from zipfile import ZipFile

import cv2
import numpy as np

SECONDS_NS = 1_000_000_000
IMAGE_TOLERANCE_NS = 25_000_000
MIN_REVISIT_NS = 20 * SECONDS_NS
PUBLISHER = "https://doi.org/10.3929/ethz-b-000690084"


def sample_frontier(stamps):
    """Keep original acquisition indices; never fill a missing sampling cell."""
    stamps = np.asarray(stamps)
    if stamps.ndim != 1 or not len(stamps) or not np.issubdtype(stamps.dtype, np.integer):
        raise ValueError("expected integer acquisition frontier")
    if np.any(stamps[1:] <= stamps[:-1]):
        raise ValueError("acquisition times must increase")
    cells = range(int(stamps[0]), int(stamps[-1]) + IMAGE_TOLERANCE_NS + 1, SECONDS_NS)
    sample = []
    for cell in cells:
        pos = int(np.searchsorted(stamps, cell))
        choices = [i for i in (pos - 1, pos) if 0 <= i < len(stamps)]
        i = min(choices, key=lambda j: (abs(int(stamps[j]) - cell), j))
        if abs(int(stamps[i]) - cell) <= IMAGE_TOLERANCE_NS:
            sample.append(i)
    return np.asarray(sample, np.int64)


def observation_frontier(stamps, selected, *, splice=False):
    """Carry the original source index separately from simulated receipt."""
    separation = int(stamps[-1]) - int(stamps[0]) + MIN_REVISIT_NS
    observations = [(int(i), sequence, int(stamps[i]), False) for sequence, i in enumerate(selected)]
    if splice:
        observations.extend((int(i), sequence, int(stamps[i]) + separation, True)
                            for sequence, i in enumerate(selected, start=len(observations)))
    return observations


def score_references(stamps, poses, decisions):
    """Label accepted and withheld pairs with an independently opened reference."""
    if len(stamps) != len(poses) or poses.shape[1:] != (4, 4):
        raise ValueError("reference frontier mismatch")
    if any(b <= a for a, b in zip(stamps, stamps[1:])):
        raise ValueError("reference timestamps must increase")
    available = np.isfinite(poses).all(axis=(1, 2))

    def category(old, q):
        if not 0 <= old < q or stamps[q] - stamps[old] < MIN_REVISIT_NS:
            return "temporal_ineligible"
        if not available[old] or not available[q]:
            return "missing_reference"
        first, second = poses[[old, q]]
        d = float(np.linalg.norm(first[:3, 3] - second[:3, 3]))
        r = first[:3, :3].T @ second[:3, :3]
        angle = math.degrees(math.acos(float(np.clip((np.trace(r) - 1.) / 2., -1., 1.))))
        if d <= .25 and angle <= 10.:
            return "true"
        if d > .50 or angle > 20.:
            return "false"
        return "indeterminate"

    c, eligible_positive, negative_only, false_on_negative_only = Counter(), 0, 0, 0
    seen = set()
    for decision in decisions:
        q, old = decision["query"], decision["old"]
        if not isinstance(q, int) or not 0 <= q < len(stamps) or q in seen:
            raise ValueError("invalid or duplicate query")
        seen.add(q)
        labels = {category(i, q) for i in range(q)}
        if "true" in labels:
            eligible_positive += 1
        known_negative_only = "false" in labels and not (
            {"true", "indeterminate", "missing_reference"} & labels)
        if known_negative_only:
            negative_only += 1
        if old is not None:
            if not isinstance(old, int) or not 0 <= old < q or not decision["trace"]:
                raise ValueError("invalid accepted revisit reference")
            verdict = category(old, q)
            c[verdict] += 1
            if known_negative_only and verdict == "false":
                false_on_negative_only += 1
    divide = lambda a, b: a / b if b else None
    return {
        "queries_scored": len(seen),
        "reference_eligible_positive_queries": eligible_positive,
        "negative_only_queries": negative_only,
        "reference_sample_count": int(available.sum()),
        "accepted_true": c["true"], "accepted_false": c["false"],
        "accepted_indeterminate": c["indeterminate"],
        "accepted_missing_reference": c["missing_reference"],
        "accepted_temporal_ineligible": c["temporal_ineligible"],
        "recall": divide(c["true"], eligible_positive),
        "false_share_of_labelled_acceptances": divide(c["false"], c["true"] + c["false"]),
        "false_positive_rate_negative_only_queries": divide(false_on_negative_only, negative_only),
    }


def replay(path, *, splice=False):
    """Run the installed matcher against sealed imagery before reading labels."""
    from aerospatial_tools.VisualFrontend.place_recognition import PlaceFrame, PlaceRecognizer

    methods = runpy.run_path(str(Path(__file__).resolve().parents[2] /
                             "Scripts/Validation/qualify-sequence-truth.py"))
    cv2.setNumThreads(1)
    cv2.setRNGSeed(0)
    matcher = PlaceRecognizer(epoch=0, minimum_separation_ns=MIN_REVISIT_NS)
    decisions, outcomes, index = [], Counter(), {}
    path = Path(path)
    if path.is_symlink():
        raise ValueError("use the exact publisher archive rather than a symlink")
    with path.open("rb") as zipped:
        contract = methods["verify_archive"](zipped)
        with ZipFile(zipped) as archive:
            rows = methods["rows"]
            stamps, names, _ = methods["stereo_frontier"](
                rows(archive, "cam0/data.csv"), rows(archive, "cam1/data.csv"),
                allowed_right_only=contract.right_only)
            selected = sample_frontier(stamps)
            intrinsics, extrinsics, maps, _, size = methods["calibrate"](archive)
            fx, fy, cx, cy = intrinsics
            k = np.array([[fx, 0., cx], [0., fy, cy], [0., 0., 1.]])
            frontier = observation_frontier(stamps, selected, splice=splice)
            for order, (source, seq, stamp, repeated) in enumerate(frontier):
                source_id = f"{source}:{stamp}"
                member = archive.getinfo(f"mav0/cam0/data/{names[source][0]}")
                if not 0 < member.file_size <= 1024 * 1024:
                    raise ValueError("published image exceeds bounded decode")
                image = cv2.imdecode(np.frombuffer(archive.read(member), np.uint8),
                                     cv2.IMREAD_GRAYSCALE)
                if image is None or image.shape != (size[1], size[0]):
                    raise ValueError("invalid published camera frame")
                image = cv2.remap(image, *maps[0], cv2.INTER_LINEAR)
                if repeated:
                    image = cv2.convertScaleAbs(image, alpha=.66, beta=41.)
                result = matcher.observe(PlaceFrame(source_id, seq, 0, stamp,
                                                    contract.digest, image, k))
                outcomes[f"{result.status}:{result.reason}"] += 1
                e = result.evidence
                decisions.append(dict(query=order, old=index[e.first_frame] if e else None,
                                      trace=e.trace_id if e else None, source_index=source,
                                      source_exposure_ns=int(stamps[source]), keyframe_sequence=seq,
                                      model=e.model if e else None, disposition=result.reason))
                index[source_id] = order
            payload = json.dumps(decisions, sort_keys=True, separators=(",", ":")).encode()
            decisions_digest = hashlib.sha256(payload).hexdigest()
            reference = methods["references"](archive, stamps, extrinsics, contract)
            sources, _, receipts, _ = zip(*frontier)
            evidence = score_references(receipts, reference[list(sources)], decisions)
    return {**evidence,
            "source": contract.label, "source_sha256": contract.digest, "publisher": PUBLISHER,
            "rights": "In Copyright - Non-Commercial Use Permitted", "hardware_attested": False,
            "published_frames": len(stamps), "published_reference_frames": int(np.isfinite(reference).all(axis=(1, 2)).sum()),
            "sampled_frames": len(selected), "processed_observations": len(frontier),
            "recorded_splice": splice, "sampled_exposure_ids": stamps[selected].tolist(),
            "decisions": decisions, "decisions_sha256_before_reference": decisions_digest,
            "outcomes": dict(sorted(outcomes.items())),
            "diagnostic_passed": evidence["accepted_false"] == 0 and evidence["accepted_true"] > 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("publisher_zip")
    parser.add_argument("--recorded-splice", action="store_true",
                        help="simulate a second illumination-shifted visit from the original recording")
    args = parser.parse_args()
    result = replay(args.publisher_zip, splice=args.recorded_splice)
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return 0 if result["diagnostic_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
