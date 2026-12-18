"""Incremental calibrated image/IMU ingestion, independent of device SDKs."""
from dataclasses import dataclass

import numpy as np

from aerospatial_tools.feature_window import solve
from aerospatial_tools.visual_inertial import _transform, _vector


@dataclass(frozen=True)
class CalibratedFrame:
    receipt_ns: int
    exposure_ns: int
    uncertainty_ns: int
    image: np.ndarray
    body_from_camera: np.ndarray
    depth_m: np.ndarray


class IncrementalVIO:
    """Single-producer, bounded estimator. Call on a worker, not a UI thread.

    Only the last committed anchor is retained. Each caller-supplied batch
    contains one to five new frames plus IMU coverage for the entire window.
    Failure leaves the prior estimate active, so the batch can be retried.
    """

    def __init__(self, intrinsics, first, body, velocity, bias, track_features):
        self._k = _vector(intrinsics, 4).copy()
        if min(self._k[:2]) < 1:
            raise ValueError('invalid intrinsics')
        self._anchor = self._retain(self._validate_frame(first))
        self._body = _transform(body).copy()
        self._velocity = _vector(velocity, 3).copy()
        self._bias = _vector(bias, 6).copy()
        self._first_from_enu = np.linalg.inv(self._body @ self._anchor.body_from_camera)
        self._track = track_features

    @staticmethod
    def _validate_frame(frame):
        times = (frame.receipt_ns, frame.exposure_ns, frame.uncertainty_ns)
        if any(isinstance(x, (bool, np.bool_)) or not isinstance(x, (int, np.integer)) for x in times):
            raise ValueError('frame clocks require integer nanoseconds')
        receipt, exposure, error = map(int, times)
        image, depth = np.asarray(frame.image), np.asarray(frame.depth_m)
        if (not 0 < exposure <= receipt < 2**63 or not 0 <= error <= 2_000_000
                or image.ndim != 2 or image.dtype != np.uint8
                or not 16 <= image.shape[0] <= 2160 or not 16 <= image.shape[1] <= 4096
                or depth.shape != image.shape or depth.dtype.kind != 'f'):
            raise ValueError('invalid calibrated frame clock, image or depth')
        return CalibratedFrame(receipt, exposure, error, image, _transform(frame.body_from_camera), depth)

    @staticmethod
    def _retain(frame):
        return CalibratedFrame(frame.receipt_ns, frame.exposure_ns, frame.uncertainty_ns,
                               frame.image.copy(), frame.body_from_camera.copy(), frame.depth_m.copy())

    def advance(self, frames, imu_ns, imu):
        """Return first-camera metric poses for new frames and solve diagnostics."""
        if not 1 <= len(frames) <= 5:
            raise ValueError('one to five new frames required')
        batch = [self._anchor, *(self._validate_frame(f) for f in frames)]
        for left, right in zip(batch, batch[1:]):
            if (right.image.shape != left.image.shape or right.receipt_ns <= left.receipt_ns
                    or right.exposure_ns - left.exposure_ns <= left.uncertainty_ns + right.uncertainty_ns):
                raise ValueError('frame shape, ordering or clock uncertainty changed')
        uv = np.asarray(self._track([f.image for f in batch]), dtype=float)
        if uv.ndim != 3 or uv.shape[0] != len(batch) or uv.shape[-1] != 2 or not np.isfinite(uv).all():
            raise ValueError('invalid pixel tracks')
        h, w = batch[0].image.shape
        x, y = np.rint(uv[0]).T
        inside = (x >= 0) & (x < w) & (y >= 0) & (y < h)
        uv = uv[:, inside]
        x, y = x[inside].astype(int), y[inside].astype(int)
        z = batch[0].depth_m[y, x]
        usable = (z >= .05) & (z <= 100.)
        ext = np.array([f.body_from_camera for f in batch])
        result = solve([f.exposure_ns for f in batch], uv[:, usable], z[usable], self._k, ext,
                       imu_ns, imu, self._body, self._velocity, self._bias,
                       uncertainty_ns=[f.uncertainty_ns for f in batch])
        poses = (self._first_from_enu @ result.bodies @ ext)[1:]
        if (not np.isfinite(poses).all() or not np.isfinite(result.velocities).all()
                or not np.isfinite(result.bias).all() or not np.isfinite(result.pixel_rms)):
            raise ValueError('non-finite estimated state')
        anchor = self._retain(batch[-1])
        self._body, self._velocity, self._bias = (result.bodies[-1].copy(),
                                                 result.velocities[-1].copy(), result.bias.copy())
        self._anchor = anchor
        return poses, result
