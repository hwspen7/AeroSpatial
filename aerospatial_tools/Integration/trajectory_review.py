"""Compare two independently aligned metric trajectories without fitting them."""
import argparse
from bisect import bisect_left
import json
import math
from pathlib import Path
import re


def _number(value, limit):
    return type(value) in (float, int) and -limit <= value <= limit and math.isfinite(value)


def _trajectory(document):
    if not isinstance(document, dict) or document.get('metric') is not True:
        raise ValueError('metric trajectory required')
    frame_id = document.get('shared_frame_id')
    if not isinstance(frame_id, str) or not frame_id.strip() or len(frame_id) > 128:
        raise ValueError('explicit shared_frame_id required, not a generic first-camera label')
    rows = document.get('trajectory')
    if not isinstance(rows, list) or not 1 <= len(rows) <= 200_000:
        raise ValueError('trajectory length outside report limits')
    stamps, points, timings = [], [], []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('trajectory row must be an object')
        stamp = row.get('time')
        xyz = row.get('xyz')
        latency = row.get('latency_ms')
        if (not isinstance(stamp, str) or re.fullmatch(r'[1-9][0-9]{0,18}', stamp) is None
                or int(stamp) >= 2**63 or stamps and int(stamp) <= stamps[-1]
                or not isinstance(xyz, list) or len(xyz) != 3 or not all(_number(x, 1e7) for x in xyz)
                or latency is not None and (not _number(latency, 60_000) or latency < 0)):
            raise ValueError('invalid timestamp, metric coordinates or latency')
        stamps.append(int(stamp))
        points.append(xyz)
        timings.append(latency)
    return frame_id, stamps, points, timings


def review(estimate, reference, *, max_skew_ns=0, divergence_m=.1):
    """Match distinct samples in order; an unmatched row stays explicit."""
    if type(max_skew_ns) is not int or not 0 <= max_skew_ns <= 100_000_000:
        raise ValueError('invalid timestamp tolerance')
    if not _number(divergence_m, 100_000) or divergence_m <= 0:
        raise ValueError('invalid divergence threshold')
    ef, times, points, latency = _trajectory(estimate)
    rf, truth, ground, _ = _trajectory(reference)
    if ef != rf:
        raise ValueError('trajectories must already share a physical frame')
    paired, errors, misses, first = [], [], [], None
    last = -1
    for time, point, duration in zip(times, points, latency):
        i = bisect_left(truth, time, lo=last+1)
        options = [j for j in (i-1, i) if last < j < len(truth)]
        if not options:
            misses.append(str(time))
            continue
        chosen = min(options, key=lambda j: (abs(truth[j]-time), j))
        skew = truth[chosen]-time
        if abs(skew) > max_skew_ns:
            misses.append(str(time))
            continue
        distance = math.dist(point, ground[chosen])
        row = dict(time=str(time), reference_time=str(truth[chosen]), skew_ns=skew,
                   error_m=distance, latency_ms=duration)
        if first is None and distance > divergence_m:
            first = row
        paired.append(row)
        errors.append(distance)
        last = chosen
    ordered = sorted(errors)
    return dict(schema='aerospatial.trajectory-review/1', frame_id=ef, metric=True,
                max_skew_ns=max_skew_ns, divergence_m=divergence_m, estimate_samples=len(times), reference_samples=len(truth),
                matched=len(paired), unmatched_times=misses, unmatched_reference=len(truth)-len(paired),
                coverage=len(paired)/len(times), first_divergence=first,
                rmse_m=math.sqrt(math.fsum(e*e for e in errors)/len(errors)) if errors else None,
                p95_m=ordered[math.ceil(.95*len(ordered))-1] if ordered else None,
                pairs=paired)


def _read(path):
    with path.open('rb') as stream:
        limit = 64 * 1024**2
        content = stream.read(limit+1)
    if len(content)>limit:
        raise ValueError('trajectory document exceeds 64 MiB limit')
    return json.loads(content)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('estimate',type=Path)
    parser.add_argument('reference',type=Path)
    parser.add_argument('--max-skew-ns',type=int,default=0)
    parser.add_argument('--divergence-m',type=float,default=.1)
    args=parser.parse_args()
    try:
        result=review(_read(args.estimate),_read(args.reference),
                      max_skew_ns=args.max_skew_ns,divergence_m=args.divergence_m)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result,allow_nan=False,indent=2))


if __name__=='__main__':
    main()
