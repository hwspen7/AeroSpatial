"""Bounded RGB-D and inertial bundle adjustment in an ENU frame.

The anchor pose fixes gauge. Landmarks are back-projected from calibrated
anchor depth. Subsequent measurements enter as pixels, never as pose priors.
IMU samples are right-end interval averages on a common clock.
"""
from dataclasses import dataclass
import numpy as np
from scipy.optimize import least_squares
from scipy.sparse import lil_matrix
from scipy.spatial.transform import Rotation
from aerospatial_tools.visual_inertial import _transform, _vector

GRAVITY = np.array([0., 0., -9.80665])


@dataclass(frozen=True)
class Window:
    bodies: np.ndarray
    velocities: np.ndarray
    bias: np.ndarray
    pixel_rms: float
    inliers: int


def clock(values, maximum):
    t = np.asarray(values)
    if (t.ndim != 1 or t.dtype.kind not in 'iu' or not 2 <= len(t) <= maximum
            or t.min() <= 0 or int(t.max()) >= 2**63 or np.any(t[1:] <= t[:-1])):
        raise ValueError('ordered integer nanoseconds required')
    return t.astype(np.int64)


def preintegrate(stamps, imu, start, end, bias):
    """Bias-linearized local orientation, velocity and position increments."""
    if stamps[0] > start or stamps[-1] < end or end-start > 500_000_000:
        raise ValueError('missing inertial coverage')
    left = np.maximum(stamps[:-1], start)
    dt = (np.minimum(stamps[1:], end)-left)
    used = np.flatnonzero(dt > 0)
    if len(used) > 512 or np.any(np.diff(stamps)[used] > 50_000_000):
        raise ValueError('inertial gap or excessive sample rate')

    def integrate(b):
        p, v, r = np.zeros(3), np.zeros(3), Rotation.identity()
        for i in used:
            h = float(dt[i])*1e-9
            sample = imu[i+1]-b
            w = sample[3:]*h
            a = (r*Rotation.from_rotvec(w*.5)).apply(sample[:3])
            p += h*v + (.5*h*h)*a
            v += h*a
            r = r*Rotation.from_rotvec(w)
        return np.r_[p,v,r.as_rotvec()]

    base = integrate(bias)
    jac = np.column_stack([(integrate(bias+d)-base)*1e5 for d in np.eye(6)*1e-5])
    return base, jac, (end-start)*1e-9


def _jacobian_structure(edges, points):
    # Row layout follows residual(): bias prior; one inertial block per
    # interval; one pixel block per non-anchor camera. A pixel depends only
    # on that camera's position and rotation, not velocity or another pose.
    state_size = 9*edges
    graph = lil_matrix((6+state_size+2*points*edges, state_size+6), dtype=bool)
    graph[:6, state_size:] = True
    for i in range(edges):
        imu = slice(6+9*i, 6+9*(i+1))
        graph[imu, 9*max(0, i-1):9*(i+1)] = True
        graph[imu, state_size:] = True
        px = slice(6+state_size+2*points*i, 6+state_size+2*points*(i+1))
        graph[px, 9*i:9*i+6] = True
    return graph.tocsr()


def solve(times, tracks, depths, k, extrinsics, imu_ns, imu, anchor, velocity, bias,
          *, uncertainty_ns):
    """Jointly estimate poses, velocities and shared six-axis bias for 2–6 views."""
    t, stamps = clock(times,6), clock(imu_ns,200000)
    uv = np.asarray(tracks,float)
    z = np.asarray(depths,float)
    sigma = np.asarray(uncertainty_ns)
    readings = np.asarray(imu,float)
    fx,fy,cx,cy = _vector(k,4)
    if (z.ndim != 1 or not 12 <= len(z) <= 256 or uv.shape != (len(t),len(z),2)
            or readings.shape != (len(stamps),6) or len(extrinsics) != len(t)
            or sigma.shape != t.shape or sigma.dtype.kind not in 'iu' or np.any(sigma < 0)
            or np.any(sigma > 2_000_000) or np.any(sigma[:-1]+sigma[1:] >= np.diff(t))
            or min(fx,fy) < 1 or not np.isfinite(uv).all() or not np.isfinite(readings).all()
            or not np.all((z >= .05) & (z <= 100))):
        raise ValueError('invalid calibration, timing, depth or measurements')
    if any(np.linalg.svd(frame-frame.mean(axis=0),compute_uv=False)[-1] < 3 for frame in uv):
        raise ValueError('degenerate feature layout')
    ext = np.array([_transform(e) for e in extrinsics])
    origin, v0, prior = _transform(anchor), _vector(velocity,3), _vector(bias,6)
    cam = origin @ ext[0]
    local = np.column_stack(((uv[0]-[cx,cy])/[fx,fy],np.ones(len(z))))*z[:,None]
    world = local @ cam[:3,:3].T + cam[:3,3]
    increments = [preintegrate(stamps,readings,a,b,prior) for a,b in zip(t,t[1:])]
    p, r, v = origin[:3,3], Rotation.from_matrix(origin[:3,:3]), v0
    guess = []
    for inc,_,h in increments:
        p = p + h*v + .5*h*h*GRAVITY + r.apply(inc[:3])
        v = v + h*GRAVITY + r.apply(inc[3:6])
        r = r*Rotation.from_rotvec(inc[6:])
        guess.extend(np.r_[p,r.as_rotvec(),v])

    def unpack(x):
        poses = np.repeat(origin[None],len(t),axis=0)
        states = x[:-6].reshape(-1,9)
        poses[1:,:3,3] = states[:,:3]
        poses[1:,:3,:3] = Rotation.from_rotvec(states[:,3:6]).as_matrix()
        return poses, np.vstack((v0, states[:,6:])), x[-6:]

    def pixels(poses):
        cameras = poses[1:] @ ext[1:]
        observed = (world[None]-cameras[:,None,:3,3]) @ cameras[:,:3,:3]
        return observed[:,:,:2]/np.maximum(observed[:,:,2:],.001)*[fx,fy]+[cx,cy]-uv[1:]

    def residual(x):
        poses,vel,b = unpack(x)
        errors = [(b-prior)/[.2,.2,.2,.03,.03,.03]]
        for i,(delta,jac,h) in enumerate(increments):
            change = delta+jac @ (b-prior)
            r = poses[i,:3,:3]
            dp = poses[i+1,:3,3]-poses[i,:3,3]-vel[i]*h-.5*h*h*GRAVITY
            dv = vel[i+1]-vel[i]-h*GRAVITY
            dr = Rotation.from_matrix(r.T @ poses[i+1,:3,:3])
            angle = (Rotation.from_rotvec(-change[6:])*dr).as_rotvec()
            errors.extend(((r.T@dp-change[:3])/.008,(r.T@dv-change[3:6])/.04,angle/.012))
        errors.append(pixels(poses).ravel())
        return np.concatenate(errors)

    # Use the bounded dependency graph to avoid recomputing unrelated pixel
    # and inertial residuals for every parameter perturbation.
    structure = dict(jac_sparsity=_jacobian_structure(len(increments),len(z)),
                     tr_options={'atol':1e-9,'btol':1e-9}) if len(increments)>2 else {}
    result = least_squares(residual, np.r_[guess,prior], loss='soft_l1', max_nfev=50, x_scale='jac',
                           **structure)
    bodies, velocities, bias = unpack(result.x)
    dist = np.linalg.norm(pixels(bodies),axis=2)
    mask = np.all(dist <= 3,axis=0)
    if (not result.success or mask.sum() < max(12,.7*len(z)) or
            np.max(np.abs(result.fun[:6+9*len(increments)])) > 8 or
            np.linalg.norm(bias[:3]) > 2 or np.linalg.norm(bias[3:]) > .3):
        raise ValueError('unreliable inertial or visual residuals')
    return Window(bodies, velocities, bias, float(np.sqrt(np.mean(dist[:,mask]**2))),int(mask.sum()))
