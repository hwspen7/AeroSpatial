"""Cold-start initialization and independent trajectory accuracy scoring."""
from math import atan2, sqrt

import numpy as np
from scipy.spatial.transform import Rotation, Slerp

from aerospatial_tools.feature_window import GRAVITY

LIMITS=dict(position_rmse_m=.25,attitude_rmse_deg=5.,relative_position_p95_m=.15,
            relative_attitude_p95_deg=4.,coverage=1.)
STARTUP_NS=400_000_000
RELATIVE_NS=1_000_000_000
PAIR_TOLERANCE_NS=25_000_000


def initialize(stamps, readings, first_exposure_ns):
    """Initialize using only a bounded stationary inertial startup window."""
    stamps=np.asarray(stamps)
    readings=np.asarray(readings,dtype=float)
    if (stamps.ndim!=1 or stamps.dtype.kind not in 'iu' or readings.shape!=(len(stamps),6)
            or np.any(stamps[1:]<=stamps[:-1]) or not np.isfinite(readings).all()):
        raise ValueError('invalid inertial startup samples')
    when=first_exposure_ns+STARTUP_NS
    window=readings[(stamps>=first_exposure_ns)&(stamps<=when)]
    times=stamps[(stamps>=first_exposure_ns)&(stamps<=when)]
    if (len(times)<60 or int(times[0])>first_exposure_ns+10_000_000
            or int(times[-1])<when-10_000_000 or np.max(np.diff(times))>10_000_000):
        raise ValueError('incomplete stationary inertial startup window')
    mean=window.mean(axis=0)
    if (abs(np.linalg.norm(mean[:3])-np.linalg.norm(GRAVITY))>.5
            or np.linalg.norm(mean[3:])>.04
            or np.max(np.linalg.norm(window[:,:3]-mean[:3],axis=1))>.6
            or np.max(np.linalg.norm(window[:,3:]-mean[3:],axis=1))>.05):
        raise ValueError('inertial startup must be stationary; refusing to guess velocity or gravity')
    alignment=_align(mean[:3],-GRAVITY)
    pose=np.eye(4)
    pose[:3,:3]=alignment
    return pose,np.zeros(3),np.r_[np.zeros(3),mean[3:]]


def _align(source,target):
    source=source/np.linalg.norm(source)
    target=target/np.linalg.norm(target)
    cross=np.cross(source,target)
    magnitude=np.linalg.norm(cross)
    dot=np.clip(source@target,-1.,1.)
    if magnitude>1e-12:
        return Rotation.from_rotvec(cross*(atan2(magnitude,dot)/magnitude)).as_matrix()
    if dot>0:
        return np.eye(3)
    axis=np.eye(3)[np.argmin(np.abs(source))]
    axis-=source*(source@axis)
    return Rotation.from_rotvec(np.pi*axis/np.linalg.norm(axis)).as_matrix()


def initialize_moving(imu_times, readings, exposures, local_from_body):
    """Fit velocity and gravity from a bounded metric visual/IMU prefix."""
    it,et=(np.asarray(value,dtype=np.int64) for value in (imu_times,exposures))
    measurements=np.asarray(readings,dtype=float)
    poses=np.asarray(local_from_body,dtype=float)
    if (et.ndim!=1 or it.ndim!=1 or not 12<=len(et)<=41 or len(it)<100
            or measurements.shape!=(len(it),6) or not np.isfinite(measurements).all()
            or np.any(np.diff(et)<=0) or np.any(np.diff(it)<=0)
            or poses.shape!=(len(et),4,4) or not it[0]<=et[0]<et[-1]<=it[-1]
            or not 550_000_000<=et[-1]-et[0]<=2_000_000_000):
        raise ValueError('moving cold-start fit requires a bounded complete stereo and IMU prefix')
    _rigid(poses)
    origin=et[0]
    integration_ns=np.union1d(et,it[(it>=et[0])&(it<=et[-1])])-origin
    if np.max(np.diff(integration_ns))>10_000_000:
        raise ValueError('moving cold-start fit cannot bridge an inertial gap')
    source_dt=it-origin
    view_dt=(et-origin).astype(float)
    dt=integration_ns.astype(float)
    attitudes=Slerp(view_dt,Rotation.from_matrix(poses[:,:3,:3]))(dt)
    inputs=np.column_stack([np.interp(dt,source_dt,channel) for channel in measurements[:,:3].T])
    specific=attitudes.apply(inputs)
    elapsed=dt/1e9
    h=np.diff(elapsed)[:,None]
    velocity_delta=np.vstack([np.zeros((1,3)),np.cumsum((specific[1:]+specific[:-1])*h*.5,axis=0)])
    displacement=np.vstack([np.zeros((1,3)),np.cumsum((velocity_delta[1:]+velocity_delta[:-1])*h*.5,axis=0)])
    measured_displacement=poses[:,:3,3]-poses[0,:3,3]
    observations=measured_displacement-displacement[np.searchsorted(integration_ns,et-origin)]
    view_seconds=view_dt/1e9
    system=np.column_stack((view_seconds,.5*view_seconds**2))
    design=system[2::2]
    if np.linalg.cond(design)>30:
        raise ValueError('moving cold-start fit is not well conditioned')
    velocity,gravity=np.linalg.lstsq(design,observations[2::2],rcond=None)[0]
    magnitude=np.linalg.norm(gravity)
    if (np.max(np.linalg.norm(system@np.stack([velocity,gravity])-observations,axis=1))>.10
            or abs(magnitude-np.linalg.norm(GRAVITY))>.7 or np.linalg.norm(velocity)>4.0):
        raise ValueError('moving cold-start fit did not satisfy gravity, velocity or held-out metric residual bounds')
    rotation=_align(gravity,GRAVITY)
    pose=np.eye(4)
    pose[:3,:3]=rotation@poses[0,:3,:3]
    return pose,rotation@velocity,np.zeros(6)


def _rigid(poses):
    rotations=poses[:,:3,:3]
    if (not np.isfinite(poses).all() or not np.allclose(poses[:,3,:],[0,0,0,1],atol=1e-7,rtol=0)
            or not np.allclose(rotations @ rotations.swapaxes(1,2),np.eye(3),atol=1e-6,rtol=0)
            or not np.allclose(np.linalg.det(rotations),1,atol=1e-6,rtol=0)):
        raise ValueError('invalid rigid pose in independent trajectory scoring')


def _heading_delta(estimate, reference):
    # Select the first camera axis with useful horizontal support for BOTH
    # rotations. This fixes a one-point yaw gauge without fitting the route.
    for axis in (2,0,1):
        a,b=estimate[:2,axis],reference[:2,axis]
        if np.linalg.norm(a)>.25 and np.linalg.norm(b)>.25:
            return atan2(b[1],b[0])-atan2(a[1],a[0])
    raise ValueError('cannot define initial horizontal heading gauge')


def _p95(values):
    # Nearest rank; never average away the order-statistic bound.
    return float(np.sort(values)[(95*len(values)+99)//100-1]) if len(values) else None


def score_trajectory(stamps, estimate, reference, expected_frames):
    """Post-hoc score with only the translation and yaw gauge fixed at first paired row."""
    stamps=np.asarray(stamps)
    estimate=np.asarray(estimate)
    reference=np.asarray(reference)
    count=len(stamps)
    if (type(expected_frames) is not int or not 0<=count<=expected_frames or expected_frames<2
            or stamps.shape!=(count,) or stamps.dtype.kind not in 'iu'
            or np.any(stamps<=0) or np.any(stamps[1:]<=stamps[:-1])):
        raise ValueError('invalid trajectory timestamp frontier')
    if estimate.shape!=(count,4,4) or reference.shape!=estimate.shape:
        raise ValueError('invalid trajectory shape')
    _rigid(estimate)
    paired=np.isfinite(reference).all(axis=(1,2))
    _rigid(reference[paired])
    n=int(paired.sum())
    metrics=dict(position_rmse_m=None,attitude_rmse_deg=None,relative_position_p95_m=None,
                 relative_attitude_p95_deg=None)
    relative_count=0
    if n:
        first=int(np.flatnonzero(paired)[0])
        turn=_heading_delta(estimate[first,:3,:3],reference[first,:3,:3])
        gauge=np.eye(4)
        gauge[:3,:3]=Rotation.from_rotvec([0,0,turn]).as_matrix()
        gauge[:3,3]=reference[first,:3,3]-gauge[:3,:3]@estimate[first,:3,3]
        adjusted=(gauge@estimate)[paired]
        truth=reference[paired]
        times=stamps[paired].astype(np.int64)
        errors=adjusted[:,:3,3]-truth[:,:3,3]
        angle=Rotation.from_matrix(adjusted[:,:3,:3].swapaxes(1,2)@truth[:,:3,:3]).magnitude()
        metrics.update(position_rmse_m=sqrt(np.mean(np.sum(errors**2,axis=1))),
                       attitude_rmse_deg=sqrt(np.mean(np.degrees(angle)**2)))
        relative_times=times-times[0]
        starts=np.flatnonzero(relative_times<=relative_times[-1]-RELATIVE_NS)
        endpoints=np.searchsorted(relative_times,relative_times[starts]+RELATIVE_NS)
        good=np.abs(relative_times[endpoints]-relative_times[starts]-RELATIVE_NS)<=PAIR_TOLERANCE_NS
        i,j=starts[good],endpoints[good]
        relative_count=len(i)
        if relative_count:
            forecast=np.linalg.inv(adjusted[i])@adjusted[j]
            actual=np.linalg.inv(truth[i])@truth[j]
            relative=np.linalg.inv(actual)@forecast
            metrics.update(relative_position_p95_m=_p95(np.linalg.norm(relative[:,:3,3],axis=1)),
                           relative_attitude_p95_deg=_p95(np.degrees(
                               Rotation.from_matrix(relative[:,:3,:3]).magnitude())))
    checks=dict(coverage=n==expected_frames,
                position=metrics['position_rmse_m'] is not None and metrics['position_rmse_m']<=LIMITS['position_rmse_m'],
                attitude=metrics['attitude_rmse_deg'] is not None and metrics['attitude_rmse_deg']<=LIMITS['attitude_rmse_deg'],
                relative_position=metrics['relative_position_p95_m'] is not None and metrics['relative_position_p95_m']<=LIMITS['relative_position_p95_m'],
                relative_attitude=metrics['relative_attitude_p95_deg'] is not None and metrics['relative_attitude_p95_deg']<=LIMITS['relative_attitude_p95_deg'])
    return dict(passed=all(checks.values()),checks=checks,**metrics,expected_frames=expected_frames,estimated_frames=count,
                covered_frames=n,coverage=n/expected_frames,relative_pair_count=relative_count,limits=LIMITS)
