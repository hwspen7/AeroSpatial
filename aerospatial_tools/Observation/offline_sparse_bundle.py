"""Offline Schur bundle solver with soft position priors and a shared radial lens."""
from dataclasses import dataclass
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import spsolve
from scipy.spatial.transform import Rotation


@dataclass
class State:
    rotations: np.ndarray
    centers: np.ndarray
    lens: np.ndarray  # focal length, k1, k2
    principal: np.ndarray


def observations(rows):
    raw = np.vstack(rows)
    return np.repeat(np.arange(len(rows)), list(map(len, rows))), raw[:, 0].astype(int), raw[:, 1:]


def rays(state, i, uv):
    f, k1, k2 = state.lens
    src = (uv-state.principal)/f
    t = src
    for _ in range(8):
        r = np.sum(t*t, axis=1, keepdims=True)
        t = src / np.maximum(.2, 1 + (k1+k2*r)*r)
    d = np.einsum('ni,nij->nj', np.c_[t, np.ones(len(i))], state.rotations[i])
    return d / np.linalg.norm(d, axis=1)[:, None]


def add_by_id(ids, arr):
    out = np.zeros((ids.max()+1, *arr.shape[1:]))
    np.add.at(out, ids, arr)
    return out


def initialize(state, i, j, uv, *, allow_seed=False):
    d = rays(state, i, uv)
    a = np.eye(3)-d[:, :, None]*d[:, None, :]
    c = state.centers[i]
    h = add_by_id(j, a)
    b = add_by_id(j, (a@c[:, :, None])[:, :, 0])
    x = np.linalg.solve(h + 1e-10*np.eye(3), b[:, :, None])[:, :, 0]
    if not allow_seed:
        return x
    depth = np.sum((x[j]-c)*d, axis=1)
    # Give a weak or reversed starting ray a finite linearization point.
    # This seed is never exported without triangulation and depth tests.
    avg = add_by_id(j, depth)/np.bincount(j)
    weak = (avg < 1.) | (avg > 150.)
    seed = add_by_id(j, c + 18*d)/np.bincount(j)[:, None]
    x[weak] = seed[weak]
    return x


def projection(state, i, xyz, derivatives=False):
    y = (state.rotations[i]@(xyz-state.centers[i])[:, :, None])[:, :, 0]
    z = y[:, 2]
    u = y[:, :2]/np.maximum(z[:, None], 1e-6)
    f, k1, k2 = state.lens
    r2 = (u*u).sum(1)
    radial = 1 + r2*(k1+k2*r2)
    result = state.principal + f*radial[:, None]*u
    if not derivatives:
        return result, z
    dr = (2*k1+4*k2*r2)[:, None, None]
    du = radial[:, None, None]*np.eye(2) + dr*u[:, :, None]*u[:, None, :]
    du *= (f/np.maximum(z, 1e-6))[:, None, None]
    jac = np.concatenate([du, -du@u[:, :, None]], axis=2)
    jx = jac@state.rotations[i]
    jr = np.cross(y[:, None, :], jac)
    jl = u[:, :, None]*np.stack([radial, f*r2, f*r2*r2], axis=1)[:, None, :]
    return result, z, np.concatenate([jr, -jx, jl], axis=2), jx


def block_matrix(jac, cols, n):
    return sparse.csr_matrix((jac.ravel(), np.repeat(cols, 2, axis=0).ravel(),
                              np.arange(2*len(cols)+1)*cols.shape[1]), shape=(2*len(cols), n))


def solve(state, x, i, j, uv, prior, train, *, iterations=18, lens=True,
          pixel_scale=2., trace=False):
    """Left-multiplicative camera increments. Schur-eliminate all 3D landmarks."""
    R0, C0, f0 = prior
    if (not np.isfinite(R0).all() or not np.isfinite(C0).all() or not np.isfinite(f0)
            or f0 <= 0 or not np.isfinite(pixel_scale) or pixel_scale <= 0
            or not np.isfinite(state.lens).all() or not np.isfinite(state.centers).all()
            or not np.allclose(np.linalg.det(state.rotations), 1.)
            or not np.allclose(state.rotations@state.rotations.transpose(0,2,1), np.eye(3))):
        raise ValueError('invalid cameras')
    n = len(C0)
    if (n < 3 or len(i) != len(j) or len(uv) != len(i) or not len(i)
            or i.min() < 0 or i.max() >= n or j.min() < 0 or j.max() >= len(x)
            or len(np.unique(j)) != len(x) or not np.isfinite(uv).all()
            or np.count_nonzero(train)<3 or not np.isfinite(x).all()
            or np.any(np.bincount(j) < 2)):
        raise ValueError('invalid global bundle')
    cidx = np.c_[6*i[:, None]+np.arange(6), np.tile(6*n+np.arange(3), (len(i), 1))]
    pidx = 3*j[:, None]+np.arange(3)
    size = 6*n+3
    target = np.array([f0, 0., 0.])
    # Numerical regularizers only. No claim of sensor covariance.
    reg = np.tile([15., 15., 7., 5., 5., 9.], (n, 1))
    reg[~train, 3:] = 0.
    weight = np.r_[reg.ravel(), 1/(.12*f0), 10., 20.]
    def priors(s):
        err = Rotation.from_matrix(s.rotations@R0.transpose(0,2,1)).as_rotvec()
        return weight*np.r_[np.c_[err, s.centers-C0].ravel(), s.lens-target]

    def loss(s, pts):
        pred, z = projection(s, i, pts[j])
        if np.any(z <= 0.) or not np.isfinite(pred).all():
            return np.inf
        d = ((pred-uv)**2).sum(1)
        return np.sum(2*pixel_scale**2*(np.sqrt(1+d/pixel_scale**2)-1)) + np.sum(priors(s)**2)

    cost = loss(state, x)
    if not np.isfinite(cost):
        raise ValueError('invalid starting depths')
    history = [float(cost)]
    damping = .001
    for it in range(iterations):
        pred, _, jc, jp = projection(state, i, x[j], True)
        if not lens:
            jc[:, :, 6:] = 0
        delta = pred-uv
        w = (1+(delta*delta).sum(1)/pixel_scale**2)**(-.25)
        residual = (delta*w[:, None]).ravel()
        A = block_matrix(jc*w[:, None, None], cidx, size)
        B = block_matrix(jp*w[:, None, None], pidx, 3*len(x))
        h = A.T@A + sparse.diags(weight**2)
        m = (A.T@B).tocsr()
        q = add_by_id(j, (jp.transpose(0,2,1)@jp)*w[:, None, None]**2)
        a = A.T@residual + weight*priors(state)
        b = B.T@residual
        for trial in range(10):
            qinv = np.linalg.inv(q + np.eye(3)*(damping*np.maximum(q.diagonal(axis1=1,axis2=2), 1e-8))[:, None, :])
            inv = sparse.bsr_matrix((qinv, np.arange(len(q)), np.arange(len(q)+1)),
                                    shape=(3*len(q), 3*len(q))).tocsr()
            z = m@inv
            hred = h + sparse.diags(damping*np.maximum(h.diagonal(), 1e-8)) - z@m.T
            dc = spsolve(hred.tocsc(), z@b-a)
            dp = -(inv@(b+m.T@dc)).reshape(-1, 3)
            move = dc[:-3].reshape(n, 6)
            next_lens = state.lens + dc[-3:] if lens else state.lens
            candidate = State(Rotation.from_rotvec(move[:, :3]).as_matrix()@state.rotations,
                              state.centers+move[:, 3:], next_lens, state.principal)
            valid = (.75*f0 <= next_lens[0] <= 1.25*f0 and abs(next_lens[1]) <= .25
                     and abs(next_lens[2]) <= .15)
            score = loss(candidate, x+dp) if valid else np.inf
            if score < cost:
                state, x, cost = candidate, x+dp, score
                history.append(float(cost))
                damping = max(1e-9, damping/3)
                break
            damping *= 8
        else:
            break
        if trace:
            print('bundle', it, round(cost/len(i), 4), state.lens, flush=True)
        if history[-2]-cost < 1e-7*history[-2]:
            break
    return state, x, history


def point_fit(state, i, j, uv, x, steps=6):
    """Robust structure-only refinement. No camera update or test-dependent fit."""
    for _ in range(steps):
        pred, depth, _, jac = projection(state, i, x[j], True)
        e = pred-uv
        weight = (1/(1+np.sum(e*e, axis=1)/4))*(depth>0)
        linear = weight[:, None, None]*jac.transpose(0,2,1)
        h = add_by_id(j, linear@jac)
        b = add_by_id(j, linear@e[:, :, None])
        dx = np.linalg.solve(h + 1e-7*np.eye(3), b)[:, :, 0]
        x = x-dx
    return x


def training_set(state, rows, stride, minimum, *, polish=False):
    i, j, uv = observations(rows)
    take = (np.bincount(j)[j] >= minimum) & (j % 3 != 0) & (j % stride == 0)
    if not take.any():
        raise ValueError('no eligible training tracks')
    i, j, uv = i[take], j[take], uv[take]
    ids, j = np.unique(j, return_inverse=True)
    x = initialize(state, i, j, uv, allow_seed=True)
    if polish:
        x = point_fit(state, i, j, uv, x)
    pred, depth = projection(state, i, x[j])
    good = np.bincount(j, weights=(depth<.5).astype(float)) == 0
    if polish:
        good &= np.bincount(j, weights=(np.linalg.norm(pred-uv,axis=1)<=2)) >= .8*np.bincount(j)
    keep = good[j]
    return i[keep], np.unique(j[keep], return_inverse=True)[1], uv[keep], x[good]


def combine(batches):
    cameras, points, pixels, xyz = [], [], [], []
    offset = 0
    for i, j, uv, x in batches:
        cameras.append(i)
        points.append(j+offset)
        offset += len(x)
        pixels.append(uv)
        xyz.append(x)
    return tuple(np.concatenate(a) for a in (cameras, points, pixels, xyz))
