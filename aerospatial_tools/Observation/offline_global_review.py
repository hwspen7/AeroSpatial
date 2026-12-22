"""Independent track splits and geometric audits for the global research candidate."""
from collections import Counter
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from aerospatial_tools.Observation.offline_sparse_bundle import (
    observations, projection, initialize, rays, point_fit)
from aerospatial_tools.VisualFrontend.aerial_frontend import _spatial_count, MIN_CELLS, MIN_INLIERS


def tails(values):
    if not len(values) or not np.isfinite(values).all():
        return dict(count=len(values), median=None, p95=None, below_two=0)
    return dict(count=len(values), median=float(np.median(values)),
                p95=float(np.quantile(values, .95)), below_two=int((values <= 2.).sum()))


def extremes(j):
    first = np.full(j.max()+1, len(j))
    last = np.zeros_like(first)
    np.minimum.at(first, j, np.arange(len(j)))
    np.maximum.at(last, j, np.arange(len(j)))
    return first, last


def triangulated(state, i, uv, a, b):
    t = np.r_[a, b]
    ids = np.tile(np.arange(len(a)), 2)
    x = initialize(state, i[t], ids, uv[t])
    pred, depth = projection(state, i[t], x[ids])
    err = np.linalg.norm(pred-uv[t], axis=1).reshape(2, -1).max(0)
    d = rays(state, i[t], uv[t]).reshape(2, -1, 3)
    valid = ((np.sum(d[0]*d[1], axis=1) <= np.cos(np.deg2rad(1.))) &
             (depth.reshape(2, -1).min(0) > 0.) & (err <= .5))
    return x, valid


def heldout(state, rows):
    i, ids, uv = observations(rows)
    use = (ids % 3 == 0) & (np.bincount(ids)[ids] >= 3)
    if not use.any():
        return dict(eligible=0, passed=0)
    i, uv = i[use], uv[use]
    _, j = np.unique(ids[use], return_inverse=True)
    a, b = extremes(j)
    x, valid = triangulated(state, i, uv, a, b)
    middle = valid[j]
    middle[a] = middle[b] = False
    pred, depth = projection(state, i[middle], x[j[middle]])
    err = np.linalg.norm(pred-uv[middle], axis=1)
    summary = tails(err)
    worst = np.zeros(len(x))
    np.maximum.at(worst, j[middle], err)
    per_id = tails(worst[valid])
    result = dict(total=len(x), eligible=int(valid.sum()), interior=summary,
                  per_track_max=per_id, nonpositive_depth=int((depth <= 0).sum()))
    result['passed'] = int(valid.sum() >= 8 and np.all(depth > 0)
                           and per_id['p95'] is not None and per_id['p95'] <= 2.)
    return result


def graph_count(n, links):
    u, v = zip(*links) if links else ([], [])
    graph = coo_matrix((np.ones(len(u)), (u, v)), shape=(n, n))
    return int(connected_components(graph, directed=False, return_labels=False))


def local_checks(state, rows, shape, loops):
    """Bounded diagnostic. Overlapping triplets never substitute for the full-span test."""
    i, ids, uv = observations(rows)
    order = np.argsort(ids, kind='stable')
    a, m, b = order[:-2], order[1:-1], order[2:]
    same = (ids[a] == ids[b]) & (i[a]+2 == i[b])
    a, m, b = a[same], m[same], b[same]
    if not len(m):
        raise ValueError('no multiview observations')
    x, valid = triangulated(state, i, uv, a, b)
    pred, z = projection(state, i[m], x)
    err = np.linalg.norm(pred-uv[m], axis=1)
    test = ids[m] % 3 == 0
    edges, covered, rows_out = [], set(), []
    for k in range(1, len(rows)-1):
        local = valid & (i[m] == k)
        train = local & ~test
        held = local & test
        support = train & (err <= 2.) & (z > 0.)
        cells = min(_spatial_count(uv[v[support]], shape) for v in (a,m,b)) if support.any() else 0
        stats = tails(err[held])
        if local.sum() < MIN_INLIERS or train.sum() < 12 or held.sum() < 8:
            reason = 'track-count'
        elif support.sum() < max(12, .8*train.sum()):
            reason = 'training-consensus'
        elif cells < MIN_CELLS:
            reason = 'spatial-coverage'
        elif stats['p95'] is None or stats['p95'] > 2 or np.any(z[held] <= 0):
            reason = 'holdout'
        else:
            reason = 'accepted'
            edges.extend([(k-1, k), (k, k+1)])
            covered.update([k-1, k, k+1])
        rows_out.append(dict(index=k, reason=reason, candidates=int(local.sum()), cells=cells,
                             train=int(train.sum()), inliers=int(support.sum()), heldout=stats))
    counts = Counter(row['reason'] for row in rows_out)
    graph = edges+[(r['a'],r['b']) for r in loops if r['reason']=='accepted']
    return dict(tested=len(rows_out), passed=counts['accepted'], reasons=dict(counts),
                views_covered=len(covered), components=graph_count(len(rows), graph),
                heldout=tails(err[valid & test]), checks=rows_out)


def cloud(state, data):
    """Publish only training features. Test tracks never enter the cloud."""
    i, ids, uv = observations(data['rows'])
    keep = (ids % 3 != 0) & (np.bincount(ids)[ids] >= 3)
    i, uv = i[keep], uv[keep]
    labels, j = np.unique(ids[keep], return_inverse=True)
    x = point_fit(state, i, j, uv, initialize(state, i, j, uv))
    pred, z = projection(state, i, x[j])
    e = np.linalg.norm(pred-uv, axis=1)
    good = (e <= 2) & (z > 0)
    count = np.bincount(j, weights=good)
    ok = (count >= 3) & (count >= .8*np.bincount(j))
    first, last = extremes(j)
    d = rays(state, i, uv)
    ok &= (np.sum(d[first]*d[last], axis=1) < np.cos(np.deg2rad(1.)))
    ok &= good[first] & good[last]
    ok &= np.bincount(j, weights=(z<=0)) == 0
    if not np.any(ok):
        raise ValueError('no supported structure')
    mask = good & ok[j]
    support = np.bincount(i[mask], minlength=len(state.centers))
    overlap = np.zeros(len(state.centers)-1, int)
    idx = np.argsort(j[mask], kind='stable')
    f, p = i[mask][idx], j[mask][idx]
    pair = (np.diff(f) == 1) & (np.diff(p) == 0)
    np.add.at(overlap, f[:-1][pair], 1)
    return dict(points=x[ok], rgb=data['colors'][labels[ok]], track_ids=labels[ok],
                first=i[first[ok]], last=i[last[ok]], support=support, overlap=overlap,
                observations=int(mask.sum()), raw_tracks=len(labels))


def related_position(state, train, positions):
    delta = state.centers[~train] - positions[~train]
    if not len(delta) or not np.isfinite(delta).all():
        raise ValueError('missing position holdout')
    horizontal = float(np.quantile(np.linalg.norm(delta[:, :2], axis=1), .95))
    vertical = float(np.quantile(abs(delta[:, 2]), .95))
    return dict(horizontal_p95_m=horizontal, vertical_p95_m=vertical, count=len(delta),
                passed=int(horizontal <= 1.5 and vertical <= .5), independent=0)


def rotation_check(state, rows, k, shape):
    """Rotation-only test at low-parallax transitions. No translation is inferred."""
    x, y = rows[k:k+2]
    ids, l, r = np.intersect1d(x[:, 0], y[:, 0], return_indices=True)
    xy, uv = x[l, 1:], y[r, 1:]
    train = ids % 3 != 0
    row = dict(index=int(k), matches=len(ids), accepted=False, translation_observed=0)
    if len(ids) < MIN_INLIERS or train.sum() < 12 or (~train).sum() < 8:
        return row
    a = rays(state, np.full(len(ids), k), xy)@state.rotations[k].T
    b = rays(state, np.full(len(ids), k+1), uv)@state.rotations[k+1].T
    weights = train.astype(float)
    for _ in range(6):
        u, _, vt = np.linalg.svd((b*weights[:, None]).T@a)
        rot = u@np.diag([1., 1., np.linalg.det(u@vt)])@vt
        v = a@rot.T
        if np.any(v[:, 2] <= 0):
            return row
        d = v[:, :2]/v[:, 2:]
        f, k1, k2 = state.lens
        radius = np.sum(d*d, axis=1, keepdims=True)
        pred = state.principal + f*d*(1+radius*(k1+k2*radius))
        e = np.linalg.norm(pred-uv, axis=1)
        weights = train/np.maximum(1., e/2)
    mask = train & (e <= 2)
    p95 = float(np.quantile(e[~train], .95))
    cells = min(_spatial_count(v[mask], shape) for v in (xy, uv)) if mask.any() else 0
    passed = mask.sum() >= max(12, .8*train.sum()) and cells >= MIN_CELLS and p95 <= 2
    return dict(row, accepted=bool(passed), p95_px=p95, rotation=rot.tolist(),
                training_inliers=int(mask.sum()), heldout_count=int((~train).sum()))


def adaptive_checks(state, rows, shape, times):
    """Select validation spans strictly using training observations."""
    i, ids, uv = observations(rows)
    order = np.argsort(ids, kind='stable')
    best = {}
    for half in range(1, 5):
        a, m, b = order[:-2*half], order[half:-half], order[2*half:]
        same = ((ids[a] == ids[b]) & (i[a]+2*half == i[b])
                & (times[i[b]]-times[i[a]] <= 2.))
        a, m, b = a[same], m[same], b[same]
        if not len(a):
            continue
        x, valid = triangulated(state, i, uv, a, b)
        pred, depth = projection(state, i[m], x)
        error = np.linalg.norm(pred-uv[m], axis=1)
        eligible = valid & (ids[m] % 3 != 0)
        order2 = np.argsort(i[m])
        cuts = np.searchsorted(i[m][order2], np.arange(len(rows)+1))
        for index in range(1, len(rows)-1):
            pos = order2[cuts[index]:cuts[index+1]]
            train = pos[eligible[pos]]
            good = train[(error[train] <= 2) & (depth[train] > 0)]
            if len(good) < max(MIN_INLIERS, .8*len(train)):
                continue
            if min(_spatial_count(uv[t[good]], shape) for t in (a,m,b)) < MIN_CELLS:
                continue
            if index in best and best[index][0] >= len(good):
                continue
            held = pos[valid[pos] & (ids[m[pos]] % 3 == 0)]
            best[index] = (len(good), half, error[held], depth[held])
    checks = []
    for k, (n, half, e, z) in sorted(best.items()):
        h = tails(e)
        ok = len(e) >= 8 and h['p95'] is not None and h['p95'] <= 2 and np.all(z>0)
        checks.append(dict(index=k, half_span=half, train_inliers=n, accepted=bool(ok), heldout=h))
    return dict(possible=len(rows)-2, proposed=len(checks), passed=sum(x['accepted'] for x in checks),
                checks=checks)
