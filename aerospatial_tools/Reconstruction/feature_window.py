"""Bounded RGB-D and inertial bundle adjustment in an ENU frame.

The anchor pose fixes gauge. Landmarks are back-projected from calibrated
anchor depth. Subsequent measurements enter as pixels, never as pose priors.
IMU samples are right-end interval averages on a common clock.
"""
from dataclasses import dataclass
from aerospatial_tools.tracking_status import VisualTrackingLost
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
from aerospatial_tools.visual_inertial import _transform, _vector

GRAVITY = np.array([0., 0., -9.80665])
REPROJECTION_LIMIT_PX = 3.


class InconsistentWindowFit(ValueError):
    """A valid batch was evaluated, but the joint fit was not admissible."""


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


def inertial_samples(times, imu_ns, imu):
    """Validate the entire interval before deciding if images establish loss."""
    stamps = clock(imu_ns, 200000)
    readings = np.asarray(imu, dtype=float)
    if readings.shape != (len(stamps), 6) or not np.isfinite(readings).all():
        raise ValueError('invalid inertial measurements')
    for start, end in zip(times, times[1:]):
        _covered_samples(stamps, int(start), int(end))
    return stamps, readings


def _covered_samples(stamps, start, end):
    if stamps[0] > start or stamps[-1] < end or not 0 < end-start <= 500_000_000:
        raise ValueError('missing inertial coverage')
    dt = np.minimum(stamps[1:], end)-np.maximum(stamps[:-1], start)
    used = np.flatnonzero(dt > 0)
    if len(used) > 512 or np.any(np.diff(stamps)[used] > 50_000_000):
        raise ValueError('inertial gap or excessive sample rate')
    return dt, used


def preintegrate(stamps, imu, start, end, bias):
    """Bias-linearized local orientation, velocity and position increments."""
    from aerospatial_tools.Mapping.native_mapping import imu_preintegrate_native
    native_out = imu_preintegrate_native(stamps, imu, int(start), int(end), bias)
    if native_out is not None:
        return native_out
    dt, used = _covered_samples(stamps, start, end)

    # Evaluate the nominal bias and six perturbations together. This keeps
    # the same midpoint rule and right-end samples while amortizing rotations.
    h = dt[used].astype(float)*1e-9
    biases = np.vstack((bias, bias + np.eye(6)*1e-5))
    values = imu[used+1][None, :, :] - biases[:, None, :]
    spins = values[:, :, 3:] * h[None, :, None]
    full = Rotation.from_rotvec(spins.reshape(-1,3)).as_quat().reshape(7,-1,4)
    half = Rotation.from_rotvec(spins.reshape(-1,3)*.5).as_quat().reshape(7,-1,4)

    def compose(a, b):
        ax, ay, az, aw = a.T
        bx, by, bz, bw = b.T
        return np.column_stack((aw*bx+ax*bw+ay*bz-az*by,
                                aw*by-ax*bz+ay*bw+az*bx,
                                aw*bz+ax*by-ay*bx+az*bw,
                                aw*bw-ax*bx-ay*by-az*bz))

    q = np.tile([0.,0.,0.,1.], (7,1))
    midpoint = np.empty_like(full)
    for i in range(len(h)):
        midpoint[:,i] = compose(q, half[:,i])
        q = compose(q, full[:,i])
    acc = Rotation.from_quat(midpoint.reshape(-1,4)).apply(values[:,:,:3].reshape(-1,3)).reshape(7,-1,3)
    step_v = acc*h[None,:,None]
    starting_v = np.cumsum(step_v,axis=1)-step_v
    p = np.sum((starting_v+.5*step_v)*h[None,:,None],axis=1)
    estimates = np.column_stack((p,step_v.sum(axis=1),Rotation.from_quat(q).as_rotvec()))
    base = estimates[0]
    jac = (estimates[1:]-base).T*1e5
    return base, jac, (end-start)*1e-9


def _skew(v):
    x,y,z = np.moveaxis(v,-1,0)
    zero = np.zeros_like(x)
    return np.stack((zero,-z,y,z,zero,-x,-y,x,zero),axis=-1).reshape(*np.shape(x),3,3)


def _right_jacobian(w):
    angle = np.linalg.norm(w)
    k = _skew(w)
    if angle < 1e-4:
        n = angle*angle
        a, b = .5-n/24., 1./6.-n/120.
    else:
        a, b = (1-np.cos(angle))/angle**2, (angle-np.sin(angle))/angle**3
    return np.eye(3)-a*k+b*(k@k)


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
        raise VisualTrackingLost('degenerate feature layout')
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

    def camera_coordinates(poses):
        cameras = poses[1:] @ ext[1:]
        return (world[None]-cameras[:,None,:3,3]) @ cameras[:,:3,:3]

    def pixels(poses):
        observed = camera_coordinates(poses)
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

    def derivative(x):
        poses,vel,b = unpack(x)
        n = len(increments)
        out = np.zeros((6+9*n+2*n*len(z), len(x)))
        out[:6,-6:] = np.diag(1/np.array([.2,.2,.2,.03,.03,.03]))
        chart = [None, *(_right_jacobian(w) for w in x[:-6].reshape(-1,9)[:,3:6])]
        for i,(delta,jac,h) in enumerate(increments):
            change = delta+jac @ (b-prior)
            r = poses[i,:3,:3].T
            dp = r@(poses[i+1,:3,3]-poses[i,:3,3]-vel[i]*h-.5*h*h*GRAVITY)
            dv = r@(vel[i+1]-vel[i]-h*GRAVITY)
            relative = r @ poses[i+1,:3,:3]
            angle = (Rotation.from_rotvec(-change[6:])*Rotation.from_matrix(relative)).as_rotvec()
            log_right = np.linalg.inv(_right_jacobian(angle))
            rp = slice(6+9*i, 9+9*i)
            rv = slice(9+9*i, 12+9*i)
            rr = slice(12+9*i, 15+9*i)
            c = 9*i
            out[rp,c:c+3] = r/.008
            out[rv,c+6:c+9] = r/.04
            out[rr,c+3:c+6] = log_right @ chart[i+1]/.012
            if i:
                old = c-9
                out[rp,old:old+3] = -r/.008
                out[rp,old+3:old+6] = _skew(dp) @ chart[i]/.008
                out[rp,old+6:old+9] = -h*r/.008
                out[rv,old+3:old+6] = _skew(dv) @ chart[i]/.04
                out[rv,old+6:old+9] = -r/.04
                out[rr,old+3:old+6] = -log_right @ relative.T @ chart[i]/.012
            out[rp,-6:] = -jac[:3]/.008
            out[rv,-6:] = -jac[3:6]/.04
            out[rr,-6:] = -log_right @ relative.T @ _right_jacobian(-change[6:]) @ jac[6:]/.012
        observed = camera_coordinates(poses)
        for i,cam_xyz in enumerate(observed):
            r = poses[i+1,:3,:3].T
            ext_t = ext[i+1,:3,:3].T
            body_xyz = (world-poses[i+1,:3,3]) @ r.T
            xyz_rot = ext_t @ _skew(body_xyz) @ chart[i+1]
            denom = np.maximum(cam_xyz[:,2],.001)
            projection = np.zeros((len(z),2,3))
            projection[:,0,0] = fx/denom
            projection[:,1,1] = fy/denom
            projection[:,:,2] = np.where((cam_xyz[:,2]>.001)[:,None],
                                         -cam_xyz[:,:2]*[fx,fy]/denom[:,None]**2,0)
            block = slice(6+9*n+2*len(z)*i, 6+9*n+2*len(z)*(i+1))
            out[block,9*i:9*i+3] = (projection @ (-ext_t @ r)).reshape(-1,3)
            out[block,9*i+3:9*i+6] = (projection @ xyz_rot).reshape(-1,3)
        return out

    result = least_squares(residual, np.r_[guess,prior], loss='soft_l1', max_nfev=50,
                           x_scale='jac', jac=derivative)
    bodies, velocities, bias = unpack(result.x)
    dist = np.linalg.norm(pixels(bodies),axis=2)
    mask = np.all((dist <= REPROJECTION_LIMIT_PX) & (camera_coordinates(bodies)[:,:,2]>.001),axis=0)
    if (not result.success or np.max(np.abs(result.fun[:6+9*len(increments)])) > 8 or
            np.linalg.norm(bias[:3]) > 2 or np.linalg.norm(bias[3:]) > .3):
        raise InconsistentWindowFit('unreliable inertial or visual residuals')
    if mask.sum() < max(12,.7*len(z)):
        raise VisualTrackingLost('unreliable inertial or visual residuals')
    return Window(bodies, velocities, bias, float(np.sqrt(np.mean(dist[:,mask]**2))),int(mask.sum()))
