"""Bounded passive correction of sparse undistorted rolling-shutter observations."""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from itertools import islice
import math

import numpy as np
from scipy.spatial.transform import Rotation, Slerp

from .consumer_fusion import CAPACITY, SECOND, _clock, _real, _vector

MAX_TRACKS = 5000


@dataclass(frozen=True)
class RollingShutterCalibration:
    """Measured mode and camera-motion envelope.

    The common-clock timing error includes readout calibration and image
    coordinate timing uncertainty. Orientation error bounds the continuous
    Slerp approximation, including unobserved motion between samples. It
    must be certified independently; a sample fit residual is insufficient.
    The image row must retain its calibrated scanline time after undistortion
    or the resulting row-time displacement must be included in timing error.
    """

    width: int
    height: int
    readout_ns: int
    timing_error_ns: int
    max_bracket_ns: int
    max_age_ns: int
    angular_speed_bound_rad_s: float
    orientation_error_rad: float
    bottom_to_top: bool = False


@dataclass(frozen=True)
class OrientationSample:
    """Camera-to-world rotation at a mapped observation time, never a video timestamp."""

    time_ns: int
    receipt_ns: int
    epoch: int
    world_from_camera_xyzw: tuple[float, float, float, float]


@dataclass(frozen=True)
class RollingShutterResult:
    status: str
    points_px: np.ndarray | None = None
    residual_bound_px: float | None = None


def _image_points(value):
    if not isinstance(value, (tuple, list, np.ndarray)):
        return "invalid", None
    try:
        if len(value) > MAX_TRACKS:
            return "capacity", None
        points = np.asarray(value)
        if (points.ndim != 2 or points.shape[1] != 2 or not len(points)
                or points.dtype.kind not in "iuf"):
            return "invalid", None
        points = points.astype(float, copy=True)
        if not np.isfinite(points).all():
            return "invalid", None
    except (ValueError, TypeError, OverflowError):
        return "invalid", None
    points.setflags(write=False)
    return None, points


def _model_valid(c):
    return (isinstance(c, RollingShutterCalibration)
            and type(c.width) is int and c.width > 0
            and type(c.height) is int and c.height > 1
            and _clock(c.readout_ns) and _clock(c.max_bracket_ns) and _clock(c.max_age_ns)
            and type(c.timing_error_ns) is int and 0 <= c.timing_error_ns < 2**63
            and type(c.bottom_to_top) is bool
            and _real(c.angular_speed_bound_rad_s) and c.angular_speed_bound_rad_s >= 0
            and _real(c.orientation_error_rad) and 0 <= c.orientation_error_rad <= math.pi)


def _known_orientations(value, *, epoch, now_ns, frame_center_ns):
    times, orientations = [], []
    try:
        rows = tuple(islice(value, CAPACITY + 1))
        if len(rows) > CAPACITY:
            return "capacity", [], []
        previous = 0
        for row in rows:
            if not isinstance(row, OrientationSample) or type(row.epoch) is not int or row.epoch < 0:
                return "invalid", [], []
            if row.epoch != epoch:
                return "disconnected", [], []
            if (not _clock(row.time_ns) or not _clock(row.receipt_ns)
                    or not previous < row.time_ns <= row.receipt_ns):
                return "invalid", [], []
            previous = row.time_ns
            q = _vector(row.world_from_camera_xyzw, 4)
            magnitude = np.max(np.abs(q))
            if magnitude == 0.:
                return "invalid", [], []
            # A quaternion encodes the same rotation at any nonzero scale.
            q = q / magnitude
            if row.receipt_ns <= now_ns:
                times.append(row.time_ns - frame_center_ns)
                orientations.append(q)
    except (TypeError, ValueError, OverflowError):
        return "invalid", [], []
    return None, times, orientations


def correct_rolling_shutter(points_px, *, intrinsics, frame_center_ns, now_ns, epoch,
                            calibration, orientation_samples, translation_bound_m_s,
                            min_depth_m, max_residual_px):
    """Refer sparse rays to mid-readout; never convert callback arrival to exposure.

    Coordinates use the calibrated scan raster with an undistorted pinhole
    projection. Translation is bounded, not estimated: min_depth_m is a
    lower bound on static-surface distance along each observed unit ray,
    not inferred from telemetry altitude. Translation speed bounds camera
    center motion (including a lever arm). Dynamic objects require rejection
    by the host's separate front-end geometry checks.
    """
    status, points = _image_points(points_px)
    if status:
        return RollingShutterResult(status)
    c = calibration

    def unchanged(reason, bound=None):
        return RollingShutterResult(reason, points, bound)

    if (not _model_valid(c) or not _clock(frame_center_ns) or not _clock(now_ns)
            or frame_center_ns > now_ns or type(epoch) is not int or epoch < 0
            or not _real(min_depth_m) or min_depth_m <= 0
            or not _real(translation_bound_m_s) or translation_bound_m_s < 0
            or not _real(max_residual_px) or max_residual_px <= 0):
        return unchanged("invalid")

    try:
        k = np.asarray(intrinsics)
        if (k.shape != (3, 3) or k.dtype.kind not in "iuf" or not np.isfinite(k).all()
                or tuple(k[2]) != (0, 0, 1) or k[1, 0] != 0 or k[0, 0] <= 0 or k[1, 1] <= 0
                or (points < 0).any() or (points[:, 0] > c.width-1).any()
                or (points[:, 1] > c.height-1).any()):
            return unchanged("invalid")
        k = k.astype(float)
    except (ValueError, TypeError, OverflowError):
        return unchanged("invalid")

    status, times, orientations = _known_orientations(
        orientation_samples, epoch=epoch, now_ns=now_ns, frame_center_ns=frame_center_ns,
    )
    if status:
        return unchanged(status)
    if now_ns - frame_center_ns > c.max_age_ns:
        return unchanged("stale")
    # Integer outward rounding keeps half a nanosecond from disappearing at
    # odd readout lengths. Offsets are relative to avoid absolute float clocks.
    radius = (c.readout_ns + 1) // 2 + c.timing_error_ns
    lo, hi = bisect_right(times, -radius) - 1, bisect_left(times, radius)
    if lo < 0 or hi == len(times):
        return unchanged("missing")
    supported_times = times[lo:hi+1]
    gaps = np.diff(np.array(supported_times, dtype=np.int64))
    if (now_ns - frame_center_ns - supported_times[0] > c.max_age_ns
            or (gaps > c.max_bracket_ns).any()):
        return unchanged("stale")

    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            rotations = Rotation.from_quat(orientations[lo:hi+1])
            rate_angles = (rotations[:-1].inv()*rotations[1:]).magnitude()
            if np.any(rate_angles > c.angular_speed_bound_rad_s * (gaps / SECOND)
                      + 2*c.orientation_error_rad):
                return unchanged("invalid")
            interpolate = Slerp(supported_times, rotations)
            line_offsets = c.readout_ns * (points[:, 1] / (c.height-1) - 0.5)
            if c.bottom_to_top:
                line_offsets = -line_offsets
            pixels = np.column_stack((points, np.ones(len(points))))
            rays = np.linalg.solve(k, pixels.T).T
            norms = np.linalg.norm(rays, axis=1)
            if not np.isfinite(norms).all():
                return unchanged("invalid")
            rays /= norms[:, None]
            corrected = (interpolate([0]).inv()*interpolate(line_offsets)).apply(rays)

            angle_error = 2*(c.orientation_error_rad + c.angular_speed_bound_rad_s *
                             (c.timing_error_ns / SECOND))
            displacement = translation_bound_m_s * (
                np.abs(line_offsets)/SECOND + 2*(c.timing_error_ns/SECOND)
            )
            delta = angle_error + displacement/min_depth_m
            z = corrected[:, 2]
            if not np.isfinite(delta).all() or np.any(z <= delta):
                return unchanged("over-budget", math.inf)
            bound = float(np.max(np.linalg.norm(k[:2, :2], ord=2) *
                          (1 + np.linalg.norm(corrected[:, :2], axis=1)/z) * delta / (z-delta)))
            if not math.isfinite(bound) or bound > max_residual_px:
                return unchanged("over-budget", bound)
            output = (corrected @ k.T)[:, :2] / z[:, None]
            if not np.isfinite(output).all():
                return unchanged("invalid")
    except (ValueError, np.linalg.LinAlgError, FloatingPointError, OverflowError):
        return unchanged("invalid")
    output.setflags(write=False)
    return RollingShutterResult("corrected", output, bound)
