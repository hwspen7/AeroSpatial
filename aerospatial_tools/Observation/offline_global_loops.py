"""Revisit verification. Image links constrain the camera graph via shared points."""
import cv2
import numpy as np

from aerospatial_tools.Observation.offline_global_tracks import reciprocal
from aerospatial_tools.Observation.offline_sparse_bundle import initialize, projection, rays
from aerospatial_tools.VisualFrontend.aerial_frontend import _spatial_count, MIN_CELLS, MIN_INLIERS


def pair_geometry(state, a, b, x, y):
    i = np.repeat([a, b], len(x))
    j = np.tile(np.arange(len(x)), 2)
    uv = np.vstack((x, y))
    xyz = initialize(state, i, j, uv)
    pred, depth = projection(state, i, xyz[j])
    errors = np.linalg.norm(pred-uv, axis=1).reshape(2, -1).max(0)
    directions = rays(state, i, uv).reshape(2, -1, 3)
    angle = np.sum(directions[0]*directions[1], axis=1)
    valid = (depth.reshape(2, -1).min(0) > 0) & (angle <= np.cos(np.deg2rad(1.)))
    return xyz, errors, valid


def epipolar(x, y, F):
    def distance(a, b, f):
        line = np.c_[a, np.ones(len(a))]@f.T
        return np.abs(np.sum(line[:, :2]*b, axis=1)+line[:, 2])/np.maximum(
            1e-12, np.linalg.norm(line[:, :2], axis=1))
    return np.maximum(distance(x, y, F), distance(y, x, F.T))


def proposals(state, data):
    features, times = data['features'], data['times']
    candidates = set()
    for i in range(0, len(times), 4):
        score = (np.linalg.norm(state.centers-state.centers[i], axis=1) +
                 10*np.linalg.norm(state.rotations[:, 2]-state.rotations[i, 2], axis=1))
        score[np.abs(times-times[i]) <= 2.] = np.inf
        for _ in range(3):
            j = int(score.argmin())
            if not np.isfinite(score[j]):
                break
            score[max(0,j-12):j+13] = np.inf
            candidates.add(tuple(sorted((i, j))))
    evidence, links = [], []
    used = set()
    for a, b in sorted(candidates, key=lambda p: (p[0]-p[1], p)):
        row = dict(a=a, b=b, reason='insufficient-appearance')
        evidence.append(row)
        if a in used or b in used:
            row['reason'] = 'already-proposed-view'
            continue
        l, r = reciprocal(features[a][1], features[b][1]).T
        row['matches'] = len(l)
        if len(l) < MIN_INLIERS:
            continue
        x, y = features[a][0][l], features[b][0][r]
        train = np.arange(len(l)) % 3 != 0
        F, _ = cv2.findFundamentalMat(x[train], y[train], cv2.USAC_MAGSAC, 2., .999, 1000)
        row['reason'] = 'epipolar-training'
        if F is None or F.shape != (3, 3) or not np.isfinite(F).all() or np.linalg.matrix_rank(F) < 2:
            continue
        e = epipolar(x, y, F)
        keep = (e <= 2.) & train
        row['support'] = int(keep.sum())
        if keep.sum() < max(MIN_INLIERS, .8*train.sum()):
            continue
        if min(_spatial_count(v[keep], data['shape']) for v in (x,y)) < MIN_CELLS:
            row['reason'] = 'spatial-coverage'
            continue
        row['epipolar_p95'] = float(np.quantile(e[~train], .95))
        row['heldout_count'] = int((~train).sum())
        row['reason'] = 'epipolar-holdout'
        if not row['epipolar_p95'] <= 2.:
            continue
        xyz, err, valid = pair_geometry(state, a, b, x, y)
        row['reason'] = 'unverified-transfer'
        row['transfer_p95'] = float(np.quantile(err[~train], .95))
        if (not valid[~train].all() or row['transfer_p95'] > 2.
                or np.sum(keep & valid & (err <= 2)) < max(MIN_INLIERS, .8*train.sum())):
            continue
        links.append((row, x, y, keep & valid & (err <= 2)))
        row['reason'] = 'provisional'
        used.update([a, b])
    return links, evidence


def loop_observations(state, links):
    for row, x, y, mask in links:
        a, b = row['a'], row['b']
        xyz, _, _ = pair_geometry(state, a, b, x[mask], y[mask])
        yield np.repeat([a, b], len(xyz)), np.tile(np.arange(len(xyz)), 2), np.vstack([x[mask], y[mask]]), xyz


def verify(state, links):
    passed = True
    for row, x, y, _ in links:
        _, err, valid = pair_geometry(state, row['a'], row['b'], x, y)
        test = np.arange(len(x)) % 3 == 0
        row['final_p95'] = float(np.quantile(err[test], .95))
        support = (~test) & valid & (err <= 2)
        if (not valid[test].all() or row['final_p95'] > 2.
                or support.sum() < max(MIN_INLIERS, .8*(~test).sum())):
            passed = False
    for row, *_ in links:
        row['reason'] = 'accepted' if passed else 'batch-rollback'
    return passed
