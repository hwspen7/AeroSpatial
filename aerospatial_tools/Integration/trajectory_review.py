"""Compare two independently aligned metric trajectories without fitting them."""
import argparse
from hashlib import sha256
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


def _ordered_matches(times, truth, tolerance):
    """Linear-time maximum-cardinality monotonic matching under a fixed radius.

    Match the earliest feasible remaining pair. If an optimum uses either
    endpoint later, exchanging with this pair preserves its remaining order.
    This prioritizes honest coverage over minimum total timestamp skew.
    """
    j=0
    for time in times:
        while j<len(truth) and truth[j]<time-tolerance:
            j+=1
        if j<len(truth) and truth[j]<=time+tolerance:
            yield j
            j+=1
        else:
            yield None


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
    for time, point, duration, chosen in zip(times, points, latency, _ordered_matches(times, truth, max_skew_ns)):
        if chosen is None:
            misses.append(str(time))
            continue
        skew = truth[chosen]-time
        distance = math.dist(point, ground[chosen])
        row = dict(time=str(time), reference_time=str(truth[chosen]), skew_ns=skew,
                   error_m=distance, latency_ms=duration)
        if first is None and distance > divergence_m:
            first = row
        paired.append(row)
        errors.append(distance)
    ordered = sorted(errors)
    return dict(schema='aerospatial.trajectory-review/1', frame_id=ef, metric=True,
                matching_policy='max-coverage-ordered', max_skew_ns=max_skew_ns,
                divergence_m=divergence_m, estimate_samples=len(times), reference_samples=len(truth),
                matched=len(paired), unmatched_times=misses, unmatched_reference=len(truth)-len(paired),
                coverage=len(paired)/len(times), first_divergence=first,
                rmse_m=math.sqrt(math.fsum(e*e for e in errors)/len(errors)) if errors else None,
                p95_m=ordered[math.ceil(.95*len(ordered))-1] if ordered else None,
                pairs=paired)


def _read_bytes(path):
    with path.open('rb') as stream:
        limit = 64 * 1024**2
        content = stream.read(limit+1)
    if len(content)>limit:
        raise ValueError('trajectory document exceeds 64 MiB limit')
    return content


def _read(path):
    return json.loads(_read_bytes(path))


def _map_document(scene):
    if (not isinstance(scene,dict) or type(scene.get('schema')) is not int or scene['schema']!=1
            or scene.get('frame')!='first-sensor-meters' or scene.get('synthetic') is True
            or not isinstance(scene.get('points'),list) or not scene['points']
            or not isinstance(scene.get('trajectory'),list) or not 1<=len(scene['trajectory'])<=10_000):
        raise ValueError('an exported metric map is required')
    return scene


_HOST_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z')
_HOST_UNITS = {'m': 1., 'cm': .01, 'mm': .001}


def _host_map_scene(scene, frame_id):
    """Check the declared metric rigid map; preserve the caller's exact bytes."""
    c = scene.get('coordinates')
    if (not isinstance(c, dict)
            or set(c) != {'source_frame', 'target_frame', 'unit', 'rotation', 'translation_m'}
            or any(type(c[x]) is not str or not _HOST_ID.fullmatch(c[x])
                   for x in ('source_frame', 'target_frame'))
            or c['source_frame'] == c['target_frame']
            or c['target_frame'] != frame_id
            or type(c['unit']) is not str or c['unit'] not in _HOST_UNITS):
        raise ValueError('unknown unit or invalid host frame declaration')
    r, t, scale = c['rotation'], c['translation_m'], _HOST_UNITS[c['unit']]
    eps = 1e-6
    def vec(value, bound=1e7):
        return isinstance(value, list) and len(value) == 3 and all(_number(x, bound) for x in value)
    def dot(a, b):
        return sum(x*y for x, y in zip(a, b))
    if (not vec(t) or not isinstance(r, list) or len(r) != 3
            or any(not vec(row, 1+eps) for row in r)):
        raise ValueError('invalid host rigid transform')
    if any(abs(dot(a, b)-(i==j)) > eps for i, a in enumerate(r) for j, b in enumerate(r)):
        raise ValueError('host rotation must be orthonormal')
    a, b = r[:2]
    cross = [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]
    if abs(dot(cross,r[2])-1) > eps:
        raise ValueError('host transform must preserve handedness')
    def convert(row):
        if not isinstance(row,dict) or not vec(row.get('xyz')):
            raise ValueError('invalid host coordinate')
        xyz = [offset+dot(basis,row['xyz'])*scale for offset,basis in zip(t,r)]
        if not vec(xyz):
            raise ValueError('converted host coordinates exceed capacity')
        return dict(row, xyz=xyz)
    normalized = _map_document(dict(scene, frame='first-sensor-meters'))
    if len(normalized['points']) > 100_000:
        raise ValueError('host landmark capacity exceeded')
    return dict(normalized, points=[convert(row) for row in normalized['points']],
                trajectory=[convert(row) for row in normalized['trajectory']])


def review_map(scene_path, reference, *, frame_id, max_skew_ns=0, divergence_m=.1):
    """Bind a review of an exported trajectory to the exact map bytes.

    The caller must independently place the reference in the map frame.
    The digest proves which local export is selected, not the validity of
    the external registration or any reference geometry.
    """
    content=_read_bytes(Path(scene_path))
    parsed=json.loads(content)
    scene=(_host_map_scene(parsed,frame_id) if isinstance(parsed,dict) and parsed.get('frame')=='host-coordinates'
           else _map_document(parsed))
    result=review(dict(metric=True,shared_frame_id=frame_id,trajectory=scene['trajectory']),reference,
                  max_skew_ns=max_skew_ns,divergence_m=divergence_m)
    result['map_export_sha256']=sha256(content).hexdigest()
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('estimate',type=Path)
    parser.add_argument('reference',type=Path)
    parser.add_argument('--map-frame-id',help='first input is an exported map; reference is already in this frame')
    parser.add_argument('--registration',type=Path,help='verify independent surveyed spatial and clock calibration')
    parser.add_argument('--max-skew-ns',type=int)
    parser.add_argument('--divergence-m',type=float,default=.1)
    args=parser.parse_args()
    try:
        if args.registration is not None:
            if args.map_frame_id is not None:
                raise ValueError('registered review takes the frame identity from the calibration manifest')
            from aerospatial_tools.reference_alignment import review_registered_export
            result=review_registered_export(args.estimate,args.reference,args.registration,
                max_skew_ns=args.max_skew_ns,divergence_m=args.divergence_m)
        else:
            reference=_read(args.reference)
            options=dict(max_skew_ns=0 if args.max_skew_ns is None else args.max_skew_ns,
                         divergence_m=args.divergence_m)
            if args.map_frame_id is None:
                result=review(_read(args.estimate),reference,**options)
            else:
                result=review_map(args.estimate,reference,frame_id=args.map_frame_id,**options)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result,allow_nan=False,indent=2))


if __name__=='__main__':
    main()
