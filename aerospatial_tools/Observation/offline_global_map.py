"""Reconstruct a passive, telemetry-scaled research candidate from a flight archive."""
from __future__ import annotations
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import tempfile

import cv2
import numpy as np

from aerospatial_tools.Observation.offline_global_tracks import extract, load, priors, read, refine
from aerospatial_tools.Observation.offline_sparse_bundle import (
    State, solve, training_set, combine, initialize, projection, rays, point_fit)
from aerospatial_tools.Observation.offline_global_loops import proposals, loop_observations, verify
from aerospatial_tools.Observation.offline_global_review import (
    adaptive_checks, cloud, heldout, local_checks, rotation_check, related_position, extremes)


def reconstruct(data, initial, prior, train):
    """Jointly solve poses and points, then eliminate revisit tracks into the pose graph."""
    state = initial
    history = []
    for stride, minimum, scale, it, polished in [(7, 6, 10., 22, False),
                                              (4, 5, 2., 18, False),
                                              (2, 4, .7, 14, True)]:
        i, j, uv, x = training_set(state, data['rows'], stride, minimum, polish=polished)
        state, _, costs = solve(state, x, i, j, uv, prior, train,
                                iterations=it, pixel_scale=scale)
        history.append(dict(tracks=len(x), observations=len(i), costs=costs, lens=state.lens.tolist()))
        print('bundle stage', len(history), len(x), len(i), flush=True)
    links, checks = proposals(state, data)
    if links:
        local = training_set(state, data['rows'], 2, 4, polish=True)
        i, j, uv, x = combine([local, *loop_observations(state, links)])
        candidate, _, costs = solve(state, x, i, j, uv, prior, train, iterations=10, pixel_scale=.7)
        accepted = verify(candidate, links)
        history.append(dict(tracks=len(x), observations=len(i), costs=costs, loop_batch=accepted,
                            lens=candidate.lens.tolist()))
        if accepted:
            state = candidate
    for row in checks:
        row['frames'] = [int(data['frames'][row[k]]) for k in ('a', 'b')]
    return state, history, checks


def validate_restoration(old, new, k):
    """Only admit newly recorded source measurements that reproduce the old point."""
    if old['source_sha256'] != new['source_sha256'] or len(old['components']) != len(new['components']):
        raise ValueError('different reconstruction')
    count = 0
    for a, b in zip(old['components'], new['components']):
        if a['landmarks'] != b['landmarks'] or len(a['poses']) != len(b['poses']):
            raise ValueError('changed original landmarks')
        for i, (p, q) in enumerate(zip(a['poses'], b['poses'])):
            n = len(p['pixels'])
            if (any(p[key] != q[key] for key in ('frame','rotation','translation'))
                    or p['pixels'] != q['pixels'][:n] or p['landmark_ids'] != q['landmark_ids'][:n]
                    or len(q['pixels']) != len(q['landmark_ids'])
                    or len(set(q['landmark_ids'])) != len(q['landmark_ids'])):
                raise ValueError('changed original observations')
            ids = q['landmark_ids'][n:]
            if not ids:
                continue
            if i+1 >= len(a['poses']):
                raise ValueError('missing second observation')
            other = a['poses'][i+1]
            measured = dict(zip(other['landmark_ids'],other['pixels']))
            if any(j not in measured for j in ids):
                raise ValueError('invalid landmark correspondence')
            matrices = [k@np.column_stack((v['rotation'],v['translation'])) for v in (p,other)]
            x = cv2.triangulatePoints(*matrices, np.array(q['pixels'][n:],float).T.copy(),
                                      np.array([measured[j] for j in ids],float).T.copy())
            if (np.any(abs(x[3]) < 1e-10) or not np.allclose((x[:3]/x[3]).T,
                    np.asarray(a['landmarks'])[ids],rtol=1e-8,atol=1e-8)):
                raise ValueError('source pixel does not reproduce landmark')
            count += len(ids)
    return count


def transfer_original(state, data, source):
    """Retain provenance for all IDs, including points that cannot be transferred."""
    if str(data['digest']) != source['source_sha256']:
        raise ValueError('incorrect landmark archive')
    index = {int(f): k for k, f in enumerate(data['frames'])}
    disposition, measurements = [], []
    for part_id, part in enumerate(source['components']):
        n = len(part['landmarks'])
        offset = len(disposition)
        disposition.extend(dict(component=part_id, landmark=l, reason='insufficient-views')
                           for l in range(n))
        for pose in part['poses']:
            ids = pose['landmark_ids']
            if len(set(ids)) != len(ids) or len(ids) != len(pose['pixels']):
                raise ValueError('ambiguous landmark observations')
            for l, pt in zip(ids, pose['pixels']):
                if not 0 <= l < n or len(pt) != 2 or not np.isfinite(pt).all():
                    raise ValueError('invalid landmark observation')
                if pose['frame'] in index:
                    measurements.append((index[pose['frame']], offset+l, *pt))
    if not measurements:
        return disposition
    frame, point, u, v = np.asarray(sorted(measurements)).T
    frame, point = frame.astype(int), point.astype(int)
    ok = np.bincount(point)[point] >= 2
    if not ok.any():
        return disposition
    i, uv = frame[ok], np.c_[u[ok], v[ok]]
    ids, j = np.unique(point[ok], return_inverse=True)
    x = point_fit(state, i, j, uv, initialize(state, i, j, uv))
    pred, depth = projection(state, i, x[j])
    a, b = extremes(j)
    d = rays(state, i, uv)
    cos = np.sum(d[a]*d[b], axis=1)
    worst = np.zeros(len(ids))
    np.maximum.at(worst, j, np.linalg.norm(pred-uv, axis=1))
    behind = np.bincount(j, weights=(depth <= 0))
    counts = np.bincount(j)
    for n, idx in enumerate(ids):
        row = disposition[idx]
        row['views'] = int(counts[n])
        if behind[n] or not np.isfinite(x[n]).all():
            row['reason'] = 'invalid-depth'
        elif cos[n] > np.cos(np.deg2rad(1.)):
            row['reason'] = 'low-parallax'
        elif not worst[n] <= 2.:
            row['reason'] = 'reprojection'
        else:
            row.update(reason='provisional', xyz=x[n].tolist(), max_px=float(worst[n]))
    return disposition


def write_json(path, value):
    with path.open('x', encoding='utf-8') as f:
        json.dump(value, f, allow_nan=False, separators=(',', ':'))


def write_points(path, xyz, colors):
    if xyz.shape != colors.shape or not np.isfinite(xyz).all():
        raise ValueError('invalid cloud')
    with path.open('x') as f:
        f.write('ply\nformat ascii 1.0\ncomment Provisional DJI scale, independent truth unavailable\n')
        f.write(f'element vertex {len(xyz)}\n')
        f.write('property double x\nproperty double y\nproperty double z\n')
        f.write('property uchar red\nproperty uchar green\nproperty uchar blue\nend_header\n')
        for a, rgb in zip(xyz, colors):
            f.write(' '.join(map(str, [*a, *rgb]))+'\n')


def report(d, dest, data, direct, state, history, loops, train, telemetry, restored=None):
    points = cloud(state, data)
    rows = data['rows']
    source = read(d, 'relative-multiview-map-observations')
    recovered = 0
    if restored is not None:
        archive = json.loads(restored.read_text())
        recovered = validate_restoration(source, archive, data['k'])
        source = archive
    original = transfer_original(state, data, source)
    eligible = [x for x in original if x['reason'] == 'provisional']
    transferred = np.array([x['xyz'] for x in eligible]).reshape(-1,3)
    color = np.array([[48, 203, 184]]*len(eligible)).reshape(-1,3)
    write_points(dest/'legacy-provisional.ply', transferred, color)
    write_points(dest/'training-cloud.ply', points['points'], points['rgb'])
    write_json(dest/'legacy-disposition.json', original)
    write_json(dest/'revisits.json', loops)
    write_json(dest/'solver.json', history)
    position = related_position(state, train, telemetry)
    local = local_checks(state, rows, data['shape'], loops)
    adaptive = adaptive_checks(state, rows, data['shape'], data['times'])
    weak = np.flatnonzero(points['overlap'] < 25)
    rotation = [rotation_check(state, rows, k, data['shape']) for k in weak]
    write_json(dest/'visual-checks.json', dict(fixed=local.pop('checks'), adaptive=adaptive.pop('checks'),
                                              orientation=rotation))
    calibration = dict(focal_px=float(state.lens[0]), k1=float(state.lens[1]), k2=float(state.lens[2]),
                       principal_px=state.principal.tolist(), nominal_focal_px=float(data['k'][0,0]),
                       measured=0, distortion_model='isotropic focal and two radial coefficients')
    cameras = [dict(frame=int(f), pts_s=float(data['times'][n]), center=state.centers[n].tolist(),
                    rotation_world_to_camera=state.rotations[n].tolist(), dji=telemetry[n].tolist(),
                    used_position=bool(train[n]), points=int(points['support'][n]),
                    adjacent_points=int(points['overlap'][n]) if n < len(rows)-1 else None)
               for n, f in enumerate(data['frames'])]
    write_json(dest/'cameras.json', dict(coordinates='local ENU, provisional DJI scale', poses=cameras))
    full = heldout(state, rows)
    direct_test = heldout(state, direct)
    accepted = [r for r in loops if r['reason']=='accepted']
    summary = dict(scope='Offline visual and DJI position hypothesis', source_sha256=str(data['digest']),
                   frames=[int(data['frames'][0]), int(data['frames'][-1])], cameras=len(rows),
                   training_points=len(points['points']), training_observations=points['observations'],
                   raw_training_tracks=points['raw_tracks'], legacy_ids=len(original),
                   recovered_pixels=recovered,
                   legacy_disposition=dict(Counter(x['reason'] for x in original)),
                   legacy_components_represented=len(set(x['component'] for x in eligible)),
                   weak_boundaries=len(weak), unsupported_views=int((points['support']==0).sum()),
                   rotation_only_passed=sum(r['accepted'] for r in rotation),
                   lens=calibration, position_holdout=position, fixed=local, adaptive=adaptive,
                   long_tracks=full, reference_patch=direct_test,
                   revisit_candidates=len(loops), revisit_edges=len(accepted),
                   revisit_separation_s=[float(data['times'][r['b']]-data['times'][r['a']]) for r in accepted],
                   global_relative_connectivity=int(full['passed'] and local['components']==1 and not len(weak)),
                   verified_exposure_alignment=0, independent_reference=0, metric_map=0,
                   fusion_improvement=0, research_acceptance=0)
    write_json(dest/'summary.json', summary)
    return summary


def run(d, out, *, restored=None):
    if out.exists() or out.is_symlink():
        raise FileExistsError(out)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        cache = Path(temp)/'observations.npz'
        dest = Path(temp)/'candidate'
        dest.mkdir(mode=0o700)
        extract(d, cache)
        data = load(cache)
        direct = refine(d, data)
        rot, center, train, telemetry = priors(d, data)
        k = data['k']
        state = State(rot, center, np.array([k[0,0],0.,0.]), k[:2,2])
        state, history, loops = reconstruct(data, state, (rot,center,k[0,0]), train)
        result = report(d, dest, data, direct, state, history, loops, train, telemetry, restored)
        if restored is not None:
            from aerospatial_tools.Observation.offline_global_extension import run as extend
            result['extension'] = extend(d, restored, dest)
            result['total_provisional_ids'] = (result['legacy_disposition'].get('provisional',0)
                                               +result['extension']['counts'].get('extended',0))
            (dest/'summary.json').write_text(json.dumps(result,allow_nan=False,separators=(',',':')))
        from aerospatial_tools.Observation.offline_flight_view import render
        (dest/'AeroSpatial-flight.html').write_text(render(dest), encoding='utf-8')
        if out.exists() or out.is_symlink():
            raise FileExistsError(out)
        os.rename(dest, out)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--restored', type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.archive, args.output, restored=args.restored), indent=2))
