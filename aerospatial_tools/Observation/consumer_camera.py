"""Embeddable processor for decoded monocular frames and fused telemetry."""
from dataclasses import dataclass
import math

import numpy as np

from aerospatial_tools.visual_geometry import _camera_matrix, estimate_relative_motion
from aerospatial_tools.visual_inertial import _transform
from .callback_alignment import OffsetReport, OffsetTracker
from .consumer_fusion import MAX_AGE_NS, SECOND, ConsumerFusion, ConsumerPose, Telemetry, _clock, _real, _wrap
from .moving_mount import MovingMount


@dataclass(frozen=True)
class PassiveFrameResult:
    receipt_ns: int
    fusion: ConsumerPose
    visual: str
    alignment: OffsetReport
    visual_heading: float | None = None
    translation_direction: tuple | None = None
    scale_provenance: str = "telemetry-only"
    hardware_exposure_verified: bool = False


class PassiveCameraEngine:
    """One bounded visual pair, bounded callback histories, and no actuators.

    Supply undistorted decoded frames and a declared local-world camera anchor.
    An external tracking reset can set a new independently calibrated anchor.
    A video receipt is never written as a hardware exposure timestamp.
    """

    def __init__(self, intrinsics, fusion, mount, world_from_camera):
        if not isinstance(fusion, ConsumerFusion) or not isinstance(mount, MovingMount):
            raise ValueError("fusion and mount observation models required")
        self.intrinsics = _camera_matrix(intrinsics).copy()
        self.mount = mount
        self.fusion = fusion
        self.timing = OffsetTracker()
        self.enroll_visual_anchor(world_from_camera)
        self._heading = None

    def enroll_visual_anchor(self, world_from_camera):
        self._world_camera = _transform(world_from_camera).copy()
        self._anchored = True
        self._frame = None

    def disconnect(self, epoch, now_ns):
        self.fusion.disconnect(epoch, now_ns)
        self.mount.reset(epoch)
        self.timing.reset()
        self._heading = self._frame = None
        self._anchored = False

    def telemetry(self, value, now_ns):
        receipt = self.fusion.observe(value, now_ns)
        if (isinstance(value, Telemetry) and "heading" in receipt.used
                and _real(value.heading_rad)):
            t, angle = value.receipt_ns, value.heading_rad
            if self._heading and 0 < t-self._heading[0] <= MAX_AGE_NS:
                old_t, old_angle = self._heading
                self.timing.push("telemetry", t, _wrap(angle-old_angle)*SECOND/(t-old_t))
            self._heading = (t, angle)
        return receipt

    def frame(self, image, receipt_ns):
        if not _clock(receipt_ns):
            raise ValueError("invalid host callback clock")
        pose = self.fusion.snapshot(receipt_ns)
        alignment = self.timing.estimate(receipt_ns)
        image = np.asarray(image)
        previous = self._frame
        if previous and receipt_ns <= previous[0]:
            return PassiveFrameResult(receipt_ns, pose, "stale", alignment)
        if (image.dtype != np.uint8 or image.ndim not in (2, 3) or
                (image.ndim == 3 and image.shape[2] not in (3, 4))
                or min(image.shape[:2]) < 16 or math.prod(image.shape[:2]) > 4096*2160):
            return PassiveFrameResult(receipt_ns, pose, "invalid", alignment)
        self._frame = receipt_ns, image.copy()
        if previous is None:
            return PassiveFrameResult(receipt_ns, pose, "initial", alignment)
        started, before = previous
        if receipt_ns-started > MAX_AGE_NS or before.shape != image.shape:
            self._anchored = False
            return PassiveFrameResult(receipt_ns, pose, "lost", alignment)
        relative = estimate_relative_motion(before, image, self.intrinsics)
        if relative is None:
            self._anchored = False
            return PassiveFrameResult(receipt_ns, pose, "lost", alignment)
        direction = tuple(float(x) for x in relative.translation_direction)
        world_before = self._world_camera.copy()
        self._world_camera[:3,:3] = world_before[:3,:3] @ relative.rotation.T

        # Compare angular change on the common world vertical, removing
        # measured mount rotation whenever a fresh bracket is available.
        m = self.fusion.model
        heading_delay, heading_delay_sigma = m.heading_delay or (m.delay_s, m.delay_sigma_s)
        delay = round(heading_delay*SECOND)
        previous_offset = alignment.offset_ns or 0
        source_now = receipt_ns-delay-previous_offset
        source_before = started-delay-previous_offset
        body_before = self.mount.solve(world_before, source_before, receipt_ns)
        body_now = self.mount.solve(self._world_camera, source_now, receipt_ns)
        if body_before.reason != "accepted" or body_now.reason != "accepted":
            return PassiveFrameResult(receipt_ns, pose, "mount-"+(body_before.reason
                                      if body_before.reason != "accepted" else body_now.reason),
                                      alignment, translation_direction=direction)
        rate = _wrap(body_now.heading_rad-body_before.heading_rad)*SECOND/(receipt_ns-started)
        self.timing.push("video", receipt_ns, rate)
        alignment = self.timing.estimate(receipt_ns)
        if not self._anchored or alignment.state != "inferred":
            return PassiveFrameResult(receipt_ns, pose, "relative-only", alignment, translation_direction=direction)
        inferred_ns = receipt_ns-delay-alignment.offset_ns
        body = self.mount.solve(self._world_camera, inferred_ns, receipt_ns)
        if body.reason != "accepted":
            return PassiveFrameResult(receipt_ns, pose, "mount-"+body.reason, alignment,
                                      translation_direction=direction)
        # Projection of timing error into heading uses the measured motion.
        uncertainty = math.hypot(body.sigma_rad, rate*alignment.sigma_ns/SECOND, rate*heading_delay_sigma)
        result = self.fusion.observe_visual_heading(body.heading_rad, uncertainty, inferred_ns, receipt_ns)
        return PassiveFrameResult(receipt_ns, result.pose, result.reason, alignment,
                                  result.pose.heading_rad if result.used else None, direction)
