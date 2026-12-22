"""Passive metric camera displacement from calibrated tracks and surveyed height.

The caller certifies that the tracked scene is the named, static horizontal
plane. Agreement between two views cannot independently identify its datum.
"""

from dataclasses import dataclass, field
import math
from time import monotonic

import numpy as np


_MIN_TRACKS = 24
_MAX_TRACKS = 4096
_MIN_CONSENSUS = 0.75
_MIN_NORMALIZED_SPAN = 0.30
_MAX_AXIS_TILT = math.radians(30.0)
_MAX_RAY_TILT = math.radians(45.0)
_MAX_ATTITUDE_ERROR = math.radians(0.1)
_MIN_PARALLAX_PX = 3.0
_PIXEL_ERROR_PX = 1.0
_MAX_SIGMA_HEIGHT_FRACTION = 0.05
_SIGMA_MULTIPLIER = 3.0
_MAX_HEIGHT_SKEW_S = 0.020
_MAX_PAIR_INTERVAL_S = 1.0
_ROUNDOFF = math.sqrt(np.finfo(np.float64).eps)


@dataclass(frozen=True)
class GroundHeight:
    """Time-aligned camera-center height above the certified horizontal plane."""

    meters: float
    sigma_m: float
    timestamp_s: float
    datum: str
    plane_certified: bool = field(default=False, kw_only=True)


@dataclass(frozen=True)
class GroundScaleResult:
    """Nonmetric results deliberately have no displacement or error in meters."""

    status: str
    reason: str
    translation_m: tuple[float, float, float] | None = None
    inlier_indices: tuple[int, ...] = ()
    support_fraction: float = 0.0
    parallax_px: float | None = None
    residual_px: float | None = None
    translation_error_bound_m: tuple[float, float] | None = None


def _finite_scalar(value):
    if not isinstance(value, (int, float, np.integer, np.floating)) or isinstance(value, (bool, np.bool_)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _real_matrix(value, shape):
    if isinstance(value, np.ndarray):
        if value.shape != shape:
            raise ValueError("wrong geometry matrix shape")
    elif isinstance(value, (list, tuple)):
        if (len(value) != shape[0] or any(
            not isinstance(row, (list, tuple, np.ndarray)) or len(row) != shape[1]
            or (isinstance(row, np.ndarray) and row.ndim != 1)
            or (isinstance(row, (list, tuple)) and any(not _finite_scalar(x) for x in row))
            for row in value
        )):
            raise ValueError("wrong geometry matrix shape")
    else:
        raise TypeError("geometry matrices must be arrays or sequences")
    raw = np.asarray(value)
    if raw.shape != shape or raw.dtype.kind not in "fiu":
        raise ValueError("geometry matrix is not real numeric")
    with np.errstate(over="raise", invalid="raise"):
        return raw.astype(np.float64, copy=False)


def _rotation(value):
    matrix = _real_matrix(value, (3, 3))
    if (not np.isfinite(matrix).all()
            or np.abs(matrix).max() > 1.0 + _ROUNDOFF):
        return None
    if not np.allclose(matrix.T @ matrix, np.eye(3), rtol=0, atol=_ROUNDOFF):
        return None
    if not math.isclose(np.linalg.det(matrix), 1.0, rel_tol=0, abs_tol=_ROUNDOFF):
        return None
    return matrix


def _coverage(coordinates):
    return (np.all(np.ptp(coordinates[:, :2], axis=0) >= _MIN_NORMALIZED_SPAN)
            and len(np.unique(coordinates[:, :2] > 0., axis=0)) == 4)


def _ground_offsets(rays, heights):
    return -heights * rays[:, :2] / rays[:, 2, None]


def _horizontal_envelope(unit_rays, height, angle_error):
    ray_tilt = np.arctan2(np.linalg.norm(unit_rays[:, :2], axis=1), -unit_rays[:, 2])
    # The ground-plane map has maximal angular derivative sec(tilt)^2.
    # Use the farther endpoint of the allowed angular perturbation.
    max_tilt = ray_tilt + angle_error
    height_error = _SIGMA_MULTIPLIER * height.sigma_m
    return ((height.meters + height_error) * angle_error / np.cos(max_tilt)**2
            + height_error * np.tan(ray_tilt))


def estimate_ground_scale(
    first_uv, second_uv, K, first_rotation, second_rotation, first_height, second_height,
    *, first_time_s, second_time_s, deadline_s=None, attitude_error_rad=None,
) -> GroundScaleResult:
    """Estimate second camera center minus first, expressed in local ENU.

    UV coordinates must be tracked rectified image pixels; K is their shared
    pinhole matrix. Each proper rotation maps optical camera axes into the
    same local East/North/Up axes. The caller must supply a conservative
    per-frame optical attitude error bound (including mount/timing error).
    Camera and height timestamps share one time domain. A deadline, if
    supplied, uses the local process monotonic clock.
    """
    def result(status, reason, **metrics):
        if deadline_s is not None and _finite_scalar(deadline_s) and monotonic() >= deadline_s:
            return GroundScaleResult("timeout", "deadline_expired")
        return GroundScaleResult(status, reason, **metrics)

    if deadline_s is not None and not _finite_scalar(deadline_s):
        return result("invalid", "invalid_deadline")
    if deadline_s is not None and monotonic() >= deadline_s:
        return result("timeout", "deadline_expired")
    if not (all(_finite_scalar(t) for t in (first_time_s, second_time_s))
            and 0 <= first_time_s < second_time_s):
        return result("invalid", "invalid_frame_times")
    if second_time_s - first_time_s > _MAX_PAIR_INTERVAL_S:
        return result("relative", "frame_gap_exceeded")

    try:
        if max(len(first_uv), len(second_uv)) > _MAX_TRACKS:
            return result("resource_limit", "track_budget_exceeded")
        a, b = (_real_matrix(uv, (len(uv), 2)) for uv in (first_uv, second_uv))
        if (a.ndim != 2 or a.shape[1] != 2 or b.shape != a.shape
                or not all(np.isfinite(uv).all() for uv in (a, b))):
            return result("invalid", "invalid_visual_tracks")
        if len(a) < _MIN_TRACKS:
            return result("relative", "insufficient_ground_tracks")
    except (TypeError, ValueError, OverflowError, FloatingPointError):
        return result("invalid", "invalid_input_shape")
    except MemoryError:
        return result("resource_limit", "geometry_allocation_failed")

    try:
        matrix = _real_matrix(K, (3, 3))
    except (TypeError, ValueError, OverflowError, FloatingPointError):
        return result("invalid", "invalid_camera_calibration")
    except MemoryError:
        return result("resource_limit", "geometry_allocation_failed")
    if (not np.isfinite(matrix).all()
            or not np.array_equal(matrix[2], [0., 0., 1.])
            or matrix[1, 0] != 0. or min(matrix[0, 0], matrix[1, 1]) <= 0.):
        return result("invalid", "invalid_camera_calibration")
    try:
        rotations = (_rotation(first_rotation), _rotation(second_rotation))
    except (TypeError, ValueError, OverflowError, FloatingPointError):
        return result("invalid", "invalid_camera_rotation")
    except MemoryError:
        return result("resource_limit", "geometry_allocation_failed")
    if any(r is None for r in rotations):
        return result("invalid", "invalid_camera_rotation")
    if any(-r[2, 2] < math.cos(_MAX_AXIS_TILT) for r in rotations):
        return result("relative", "camera_not_downward")
    if (not _finite_scalar(attitude_error_rad)
            or not 0 <= attitude_error_rad <= _MAX_ATTITUDE_ERROR):
        return result("relative", "unbounded_attitude")

    heights = (first_height, second_height)
    if any(h is None for h in heights):
        return result("relative", "missing_ground_reference")
    if any(not isinstance(h, GroundHeight) for h in heights):
        return result("invalid", "invalid_ground_height")
    for h, timestamp in zip(heights, (first_time_s, second_time_s)):
        if (not all(_finite_scalar(x) for x in (h.meters, h.sigma_m, h.timestamp_s))
                or h.meters <= 0 or h.sigma_m < 0 or h.timestamp_s < 0):
            return result("invalid", "invalid_ground_height")
        if h.plane_certified is not True or not isinstance(h.datum, str) or not h.datum.strip():
            return result("relative", "uncertified_ground_reference")
        if abs(h.timestamp_s - timestamp) > _MAX_HEIGHT_SKEW_S:
            return result("relative", "stale_ground_reference")
        if h.sigma_m > (_MAX_SIGMA_HEIGHT_FRACTION / _SIGMA_MULTIPLIER) * h.meters:
            return result("relative", "uncertain_ground_height")
    if first_height.datum != second_height.datum:
        return result("relative", "ground_datums_disagree")

    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            inverse = np.linalg.inv(matrix)
            angle_error = float(np.linalg.norm(inverse[:2, :2], ord=2)) * _PIXEL_ERROR_PX
            angle_error += attitude_error_rad
            # With a larger angular error no ray can be certified.
            if angle_error >= _MAX_RAY_TILT:
                return result("relative", "unbounded_pixel_angle")
            normalized = tuple(np.column_stack((uv, np.ones(len(uv)))) @ inverse.T for uv in (a, b))
            rays = tuple(camera @ rot.T for camera, rot in zip(normalized, rotations))
            rays = tuple(ray / np.linalg.norm(ray, axis=1)[:, None] for ray in rays)
            safe = np.logical_and.reduce(tuple(
                -ray[:, 2] >= math.cos(_MAX_RAY_TILT - angle_error) for ray in rays
            ))
            # Neither a repeated observation nor a duplicated match adds support.
            for uv in (a, b):
                _, inverse_ids, counts = np.unique(uv, axis=0, return_inverse=True, return_counts=True)
                safe &= counts[np.asarray(inverse_ids).ravel()] == 1
            if np.count_nonzero(safe) < _MIN_TRACKS:
                return result("relative", "insufficient_ground_tracks")

            rays = tuple(ray[safe] for ray in rays)
            normalized = tuple(camera[safe] for camera in normalized)
            if not all(_coverage(camera) for camera in normalized):
                return result("relative", "concentrated_ground_support")

            if deadline_s is not None and monotonic() >= deadline_s:
                return result("timeout", "deadline_expired")
            offsets = tuple(_ground_offsets(ray, h.meters) for ray, h in zip(rays, heights))
            candidates = offsets[0] - offsets[1]
            envelope = sum(_horizontal_envelope(ray, h, angle_error)
                           for ray, h in zip(rays, heights))
            # Displacement direction is estimated from robust, per-track
            # plane intersections, then checked before and after refitting.
            center = np.median(candidates, axis=0)
            provisional = np.linalg.norm(candidates - center, axis=1) <= envelope
            if np.count_nonzero(provisional) < _MIN_TRACKS:
                return result("relative", "inconsistent_ground_plane",
                              support_fraction=float(np.mean(provisional)))
            center = np.median(candidates[provisional], axis=0)
            errors = np.linalg.norm(candidates - center, axis=1)
            inliers = errors <= envelope
            fraction = float(np.count_nonzero(inliers) / len(a))
            if fraction < _MIN_CONSENSUS:
                return result("relative", "inconsistent_ground_plane", support_fraction=fraction)
            if not all(_coverage(camera[inliers]) for camera in normalized):
                return result("relative", "concentrated_ground_support", support_fraction=fraction)
            focus = min(float(matrix[0, 0]), float(matrix[1, 1]))
            angular_chord = np.linalg.norm(rays[0] - rays[1], axis=1)
            parallax = float(np.median(angular_chord[inliers]) * focus)
            horizontal_error = float(np.max(envelope[inliers] + errors[inliers]))
            residual = float(np.median(errors[inliers]) * focus /
                             max(first_height.meters, second_height.meters))
            metrics = dict(inlier_indices=tuple(np.flatnonzero(safe)[inliers].tolist()),
                           support_fraction=fraction, parallax_px=parallax, residual_px=residual)
            if parallax <= max(_MIN_PARALLAX_PX, 2.0 * focus * angle_error):
                return result("insufficient_parallax", "rotation_compensated_motion_below_noise",
                              **metrics)
            if np.linalg.norm(center) <= horizontal_error:
                return result("insufficient_parallax", "horizontal_motion_below_error_bound",
                              **metrics)
            vertical_error = _SIGMA_MULTIPLIER * (first_height.sigma_m + second_height.sigma_m)
            return result("metric", "certified_ground_motion",
                          translation_m=(float(center[0]), float(center[1]),
                                         float(second_height.meters - first_height.meters)),
                          translation_error_bound_m=(horizontal_error, float(vertical_error)),
                          **metrics)
    except (FloatingPointError, np.linalg.LinAlgError, OverflowError):
        return result("invalid", "nonfinite_geometry")
    except MemoryError:
        return result("resource_limit", "geometry_allocation_failed")
