"""Incremental calibrated image/IMU ingestion, independent of device SDKs."""
from dataclasses import dataclass
from numbers import Real
from time import perf_counter_ns

import numpy as np

from aerospatial_tools.feature_window import (InconsistentWindowFit, REPROJECTION_LIMIT_PX,
                                              inertial_samples, solve)
from aerospatial_tools.stereo_depth import feature_depth
from aerospatial_tools.tracking_status import VisualTrackingLost
from aerospatial_tools.visual_inertial import _transform, _vector


@dataclass(frozen=True)
class StereoObservation:
    right_image: np.ndarray
    exposure_ns: int
    uncertainty_ns: int


@dataclass(frozen=True)
class CalibratedFrame:
    receipt_ns: int
    exposure_ns: int
    uncertainty_ns: int
    image: np.ndarray
    body_from_camera: np.ndarray
    depth_m: np.ndarray | None
    stereo: StereoObservation | None = None


def _spread_tracks(uv, valid, width, height, limit):
    ids = np.flatnonzero(valid)
    if len(ids) <= limit:
        return ids
    pts = uv[ids]
    cols = np.minimum(5, (6*pts[:,0]/width).astype(int))
    rows = np.minimum(3, (4*pts[:,1]/height).astype(int))
    cells = [[] for _ in range(24)]
    for i, cell in zip(ids, rows*6+cols):
        cells[cell].append(i)
    # Preserve detector priority within each cell, but distribute the budget
    # across the image before taking more from a dense tile.
    ordered = [group[level] for level in range(max(map(len,cells))) for group in cells if level < len(group)]
    return np.array(ordered[:limit], dtype=int)


def _cross_exposure_stereo_mask(uv, depths, intrinsics):
    """Reject discordant depths using independently triangulated later views."""
    from aerospatial_tools.Mapping.metric_slam import _register

    rays_xy = (uv - intrinsics[2:]) / intrinsics[:2]
    rays = np.concatenate((rays_xy, np.ones((*uv.shape[:2], 1))), axis=-1)
    xyz = rays * depths[..., None]
    good = np.isfinite(depths[0]) & (depths[0] > 0)
    supported = False
    for xy, target, z in zip(uv[1:], xyz[1:], depths[1:]):
        overlap = good & np.isfinite(z) & (z > 0)
        if np.count_nonzero(overlap) < 12:
            continue
        try:
            rotation, translation, inliers, _ = _register(xyz[0, overlap], target[overlap], .03)
        except ValueError:
            continue
        if np.count_nonzero(inliers) < 12:
            continue
        projected = xyz[0] @ rotation.T + translation
        forward = projected[:, 2] > .001
        pixels = projected[:, :2] / np.maximum(projected[:, 2, None], .001)
        pixels = pixels * intrinsics[:2] + intrinsics[2:]
        good &= forward & (np.linalg.norm(pixels - xy, axis=1) <= REPROJECTION_LIMIT_PX)
        good[np.flatnonzero(overlap)[~inliers]] = False
        supported = True
    if not supported or np.count_nonzero(good) < 12:
        raise VisualTrackingLost('insufficient cross-exposure stereo consensus')
    return good


class IncrementalVIO:
    """Single-producer, bounded estimator. Call on a worker, not a UI thread.

    Only the last committed anchor is retained. Each caller-supplied batch
    contains one to five new frames plus IMU coverage for the entire window.
    Failure leaves the prior estimate active, so the batch can be retried.
    """

    def __init__(self, intrinsics, first, body, velocity, bias, track_features, *, stereo_baseline_m=None, max_features=None):
        self._k = _vector(intrinsics, 4).copy()
        if min(self._k[:2]) < 1:
            raise ValueError('invalid intrinsics')
        if stereo_baseline_m is not None and (
                not isinstance(stereo_baseline_m, Real) or isinstance(stereo_baseline_m, (bool, np.bool_))
                or not .005 <= stereo_baseline_m <= 2):
            raise ValueError('invalid sparse stereo baseline')
        self._baseline = stereo_baseline_m
        if max_features is None:
            max_features = 64 if stereo_baseline_m is not None else 256
        if type(max_features) is not int or not 16 <= max_features <= 256:
            raise ValueError('feature budget must be between 16 and 256')
        self._max_features = max_features
        self._anchor = self._retain(self._validate_frame(first))
        self._body = _transform(body).copy()
        self._velocity = _vector(velocity, 3).copy()
        self._bias = _vector(bias, 6).copy()
        self._first_from_enu = np.linalg.inv(self._body @ self._anchor.body_from_camera)
        self._track = track_features

    def _validate_frame(self, frame):
        times = (frame.receipt_ns, frame.exposure_ns, frame.uncertainty_ns)
        if any(isinstance(x, (bool, np.bool_)) or not isinstance(x, (int, np.integer)) for x in times):
            raise ValueError('frame clocks require integer nanoseconds')
        receipt, exposure, error = map(int, times)
        image = np.asarray(frame.image)
        if (not 0 < exposure <= receipt < 2**63 or not 0 <= error <= 2_000_000
                or image.ndim != 2 or image.dtype != np.uint8
                or not 16 <= image.shape[0] <= 2160 or not 16 <= image.shape[1] <= 4096):
            raise ValueError('invalid calibrated frame clock or image')
        stereo, depth = None, None
        if self._baseline is None:
            depth = np.asarray(frame.depth_m)
            if frame.stereo is not None or depth.shape != image.shape or depth.dtype.kind != 'f':
                raise ValueError('expected an aligned depth frame')
        else:
            raw = frame.stereo
            if not isinstance(raw, StereoObservation) or frame.depth_m is not None:
                raise ValueError('expected one calibrated stereo pair, not both depth sources')
            rt, ru = raw.exposure_ns, raw.uncertainty_ns
            if any(isinstance(x, (bool, np.bool_)) or not isinstance(x, (int, np.integer)) for x in (rt, ru)):
                raise ValueError('stereo clocks require integer nanoseconds')
            rt, ru = int(rt), int(ru)
            right = np.asarray(raw.right_image)
            if (not 0 < rt <= receipt or not 0 <= ru <= 2_000_000
                    or abs(rt-exposure) + error + ru > 2_000_000
                    or right.shape != image.shape or right.dtype != np.uint8):
                raise ValueError('stereo pair shape or timing is not calibrated')
            stereo = StereoObservation(right, rt, ru)
        return CalibratedFrame(receipt, exposure, error, image, _transform(frame.body_from_camera), depth, stereo)

    @staticmethod
    def _retain(frame):
        depth = frame.depth_m.copy() if frame.depth_m is not None else None
        stereo = (StereoObservation(frame.stereo.right_image.copy(), frame.stereo.exposure_ns,
                                    frame.stereo.uncertainty_ns) if frame.stereo is not None else None)
        return CalibratedFrame(frame.receipt_ns, frame.exposure_ns, frame.uncertainty_ns,
                               frame.image.copy(), frame.body_from_camera.copy(), depth, stereo)

    def advance(self, frames, imu_ns, imu, *, max_compute_ns=None, deadline_ns=None):
        """Return first-camera metric poses for new frames and solve diagnostics."""
        if max_compute_ns is not None and (type(max_compute_ns) is not int or not 0 < max_compute_ns <= 60_000_000_000):
            raise ValueError('invalid compute time budget')
        if deadline_ns is not None and (type(deadline_ns) is not int or deadline_ns < 0):
            raise ValueError('invalid service deadline')
        started = perf_counter_ns()
        if deadline_ns is not None and started > deadline_ns:
            raise ValueError('pose batch exceeded service deadline before estimation')
        if not 1 <= len(frames) <= 5:
            raise ValueError('one to five new frames required')
        batch = [self._anchor, *(self._validate_frame(f) for f in frames)]
        for left, right in zip(batch, batch[1:]):
            if (right.image.shape != left.image.shape or right.receipt_ns <= left.receipt_ns
                    or right.exposure_ns - left.exposure_ns <= left.uncertainty_ns + right.uncertainty_ns):
                raise ValueError('frame shape, ordering or clock uncertainty changed')
        imu_ns, imu = inertial_samples([f.exposure_ns for f in batch], imu_ns, imu)
        # The tracking extension is not allowed to rewrite an accepted anchor,
        # even if it mutates its inputs before returning an invalid result.
        def metric_tracks(detector):
            anchors=[f.image.copy() for f in batch]
            uv=np.asarray(detector(anchors),dtype=float)
            if uv.ndim!=3 or uv.shape[0]!=len(batch) or uv.shape[-1]!=2 or not np.isfinite(uv).all():
                raise ValueError('invalid pixel tracks')
            if uv.shape[1]>256:
                raise ValueError('too many pixel tracks')
            h,w=batch[0].image.shape
            x,y=np.rint(uv[0]).T
            inside=(x>=0)&(x<w)&(y>=0)&(y<h)
            uv=uv[:,inside]
            x,y=x[inside].astype(int),y[inside].astype(int)
            anchor=batch[0]
            if anchor.stereo is None:
                z=anchor.depth_m[y,x]
            else:
                z=feature_depth(anchor.image,anchor.stereo.right_image,uv[0],
                                fx=self._k[0],baseline_m=self._baseline)
            usable=_spread_tracks(uv[0],(z>=.05)&(z<=100.),w,h,self._max_features)
            return uv[:,usable],z[usable]

        ext = np.array([f.body_from_camera for f in batch])
        times = [f.exposure_ns for f in batch]
        uncertainty = [f.uncertainty_ns for f in batch]

        def solve_tracks(detector):
            uv, z = metric_tracks(detector)
            if len(z) < 12:
                raise VisualTrackingLost('insufficient metric feature support')
            return solve(times, uv, z, self._k, ext, imu_ns, imu,
                         self._body, self._velocity, self._bias, uncertainty_ns=uncertainty)

        from aerospatial_tools.camera_replay import spatial_reserve_tracks, tracks

        def require_reserve_budget():
            if max_compute_ns is None and deadline_ns is None:
                return
            now = perf_counter_ns()
            if max_compute_ns is not None and now - started >= max_compute_ns:
                raise ValueError('pose batch exceeded compute budget before stereo reserve') from None
            if deadline_ns is not None and now >= deadline_ns:
                raise ValueError('pose batch exceeded service deadline before stereo reserve') from None

        reserve_tracks = None

        def spatial_tracks(images):
            nonlocal reserve_tracks
            if reserve_tracks is None:
                reserve_tracks = spatial_reserve_tracks(images)
            return reserve_tracks

        def corroborated_tracks(images):
            uv = spatial_tracks(images)
            depths = []
            for frame, pixels in zip(batch, uv):
                require_reserve_budget()
                depths.append(feature_depth(frame.image, frame.stereo.right_image, pixels,
                                            fx=self._k[0], baseline_m=self._baseline))
            return uv[:, _cross_exposure_stereo_mask(uv, np.stack(depths), self._k)]

        can_reserve = self._baseline is not None and self._track is tracks
        try:
            try:
                result = solve_tracks(self._track)
            except VisualTrackingLost:
                # Never replace a host-provided tracker or weaken the solver.
                if not can_reserve:
                    raise
                require_reserve_budget()
                result = solve_tracks(spatial_tracks)
        except (InconsistentWindowFit, VisualTrackingLost) as rejected:
            if not can_reserve:
                raise
            require_reserve_budget()
            try:
                result = solve_tracks(corroborated_tracks)
            except VisualTrackingLost as support_error:
                raise rejected from support_error
        poses = (self._first_from_enu @ result.bodies @ ext)[1:]
        if (not np.isfinite(poses).all() or not np.isfinite(result.velocities).all()
                or not np.isfinite(result.bias).all() or not np.isfinite(result.pixel_rms)):
            raise ValueError('non-finite estimated state')
        anchor = self._retain(batch[-1])
        body, velocity, bias = (result.bodies[-1].copy(), result.velocities[-1].copy(), result.bias.copy())
        completed = perf_counter_ns()
        if max_compute_ns is not None and completed - started > max_compute_ns:
            raise ValueError('pose batch exceeded compute budget')
        if deadline_ns is not None and completed > deadline_ns:
            raise ValueError('pose batch exceeded service deadline')
        self._body, self._velocity, self._bias, self._anchor = body, velocity, bias, anchor
        return poses, result
