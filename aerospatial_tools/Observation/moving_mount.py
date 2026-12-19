"""Calibrated passive camera extrinsics, from observed mount angles only."""
from bisect import bisect_left
from collections import deque
from dataclasses import dataclass
import math

import numpy as np
from scipy.spatial.transform import Rotation, Slerp

from .callback_alignment import PERIOD
from .consumer_fusion import CAPACITY, MAX_AGE_NS, SECOND, _clock, _real, _vector
from aerospatial_tools.visual_inertial import _transform

MAX_BRACKET_NS = 4 * PERIOD


@dataclass(frozen=True)
class ExtrinsicPose:
    reason: str
    world_from_body: np.ndarray | None = None
    heading_rad: float | None = None
    sigma_rad: float | None = None


class MovingMount:
    """Compose body-from-mount, measured relative rotation, and mount-from-camera."""

    def __init__(self, *, epoch, body_from_mount, mount_from_camera, fixed=False,
                 delay_s=0.05, delay_sigma_s=0.05, angle_sigma_rad=math.radians(1),
                 maximum_sigma_rad=math.radians(2)):
        if (type(epoch) is not int or epoch < 0 or type(fixed) is not bool
                or not all(_real(x) and 0 <= x <= MAX_AGE_NS/SECOND for x in (delay_s, delay_sigma_s))
                or not all(_real(x) and 0 < x <= math.pi for x in (angle_sigma_rad, maximum_sigma_rad))):
            raise ValueError("invalid mount observation model")
        self._body_from_mount = _transform(body_from_mount).copy()
        self._mount_from_camera = _transform(mount_from_camera).copy()
        self._epoch = epoch
        self._fixed = fixed
        self._delay = round(delay_s*SECOND)
        self._delay_sigma = delay_sigma_s
        self._angle_sigma = angle_sigma_rad
        self._maximum_sigma = maximum_sigma_rad
        self._rows = deque(maxlen=CAPACITY)

    def reset(self, epoch):
        if type(epoch) is not int or epoch <= self._epoch:
            raise ValueError("new mount epoch required")
        self._epoch = epoch
        self._rows.clear()

    def push(self, epoch, receipt_ns, angles_rad):
        if (type(epoch) is not int or epoch != self._epoch or self._fixed
                or not _clock(receipt_ns) or receipt_ns <= self._delay
                or (self._rows and receipt_ns <= self._rows[-1][0])):
            return False
        try:
            angles = _vector(angles_rad, 3)
            if np.any(np.abs(angles) > math.pi):
                return False
            rotation = Rotation.from_euler("xyz", angles)
        except (TypeError, ValueError, OverflowError):
            return False
        self._rows.append((receipt_ns, rotation))
        return True

    def solve(self, world_from_camera, time_ns, now_ns):
        try:
            camera = _transform(world_from_camera)
        except (ValueError, TypeError, OverflowError):
            return ExtrinsicPose("invalid-pose")
        if not _clock(time_ns) or not _clock(now_ns) or time_ns > now_ns:
            return ExtrinsicPose("invalid-clock")
        if now_ns-time_ns > MAX_AGE_NS:
            return ExtrinsicPose("stale")
        relative = np.eye(4)
        sigma = self._angle_sigma
        if not self._fixed:
            samples = [(r-self._delay, q) for r, q in self._rows if r <= now_ns]
            index = bisect_left([t for t, _ in samples], time_ns)
            if not 0 < index < len(samples):
                return ExtrinsicPose("missing")
            first, before = samples[index-1]
            last, after = samples[index]
            if last-first > MAX_BRACKET_NS or now_ns-(first+self._delay) > MAX_AGE_NS:
                return ExtrinsicPose("stale")
            fraction = (time_ns-first)/(last-first)
            pair = Rotation.from_quat(np.vstack([before.as_quat(), after.as_quat()]))
            relative[:3,:3] = Slerp((0.0, 1.0), pair)(fraction).as_matrix()
            angular_speed = (before.inv()*after).magnitude()*SECOND/(last-first)
            sigma = math.hypot(self._angle_sigma, angular_speed*self._delay_sigma)
            if sigma > self._maximum_sigma:
                return ExtrinsicPose("uncertain")
        body_from_camera = self._body_from_mount @ relative @ self._mount_from_camera
        body = camera @ np.linalg.inv(body_from_camera)
        heading = math.atan2(body[1,0], body[0,0])
        body.setflags(write=False)
        return ExtrinsicPose("accepted", body, heading, sigma)
