"""Embeddable processor for decoded monocular frames and fused telemetry."""
from dataclasses import dataclass
import math
from time import perf_counter_ns

import numpy as np

from aerospatial_tools.visual_geometry import _camera_matrix
from aerospatial_tools.VisualFrontend.aerial_frontend import (
    AerialPair, GroundConstraint, ReadoutConstraint, estimate_aerial_pair,
)
from aerospatial_tools.VisualFrontend.place_recognition import PlaceFrame, PlaceRecognizer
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
    visual_translation_m: tuple | None = None
    translation_error_bound_m: tuple | None = None
    visual_quality: dict | None = None
    place: dict | None = None


def _quality(relative):
    return {name: getattr(relative, name) for name in
            ("status", "reason", "candidate_tracks", "inliers", "inlier_fraction", "occupied_cells",
             "tracking_fraction", "median_parallax_px", "median_reprojection_px", "tracker",
             "shutter_state", "shutter_residual_px", "metric_reason", "scale_provenance")}


class PassiveCameraEngine:
    """One bounded visual pair, bounded callback histories, and no actuators.

    Supply undistorted decoded frames and a declared local-world camera anchor.
    An external tracking reset can set a new independently calibrated anchor.
    A video receipt is never written as a hardware exposure timestamp.
    """

    def __init__(self, intrinsics, fusion, mount, world_from_camera, *,
                 documented_global_shutter=False, place_calibration_id=None,
                 place_keyframe_interval_ns=SECOND):
        if type(documented_global_shutter) is not bool:
            raise ValueError("explicit shutter declaration required")
        if not isinstance(fusion, ConsumerFusion) or not isinstance(mount, MovingMount):
            raise ValueError("fusion and mount observation models required")
        self.intrinsics = _camera_matrix(intrinsics).copy()
        self.mount = mount
        self.fusion = fusion
        self.timing = OffsetTracker()
        self.documented_global_shutter = documented_global_shutter
        if (place_calibration_id is not None and
                (type(place_calibration_id) is not str or not place_calibration_id or
                 len(place_calibration_id) > 64 or not place_calibration_id.isprintable())):
            raise ValueError("invalid place calibration identity")
        if type(place_keyframe_interval_ns) is not int or place_keyframe_interval_ns <= 0:
            raise ValueError("invalid place keyframe interval")
        self._place = (None if place_calibration_id is None
                       else PlaceRecognizer(epoch=fusion.source_epoch))
        self._place_calibration_id = place_calibration_id
        self._place_interval = place_keyframe_interval_ns
        self._place_clock = None
        self._place_sequence = 0
        self._last_frame_pose = None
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
        self._last_frame_pose = None
        self._anchored = False
        if self._place is not None:
            self._place.reset(epoch)
            self._place_clock = None
            self._place_sequence = 0

    def _place_frame(self, image, receipt_ns, epoch, deadline_ns):
        if self._place is None or (self._place_clock is not None and
                                  receipt_ns-self._place_clock < self._place_interval):
            return None
        frame = PlaceFrame(frame_id=f"{epoch}:{receipt_ns}", sequence=self._place_sequence,
                           epoch=epoch, receipt_ns=receipt_ns,
                           calibration_id=self._place_calibration_id,
                           image=image, intrinsics=self.intrinsics)
        result = self._place.observe(frame, now_ns=receipt_ns, deadline_ns=deadline_ns)
        if result.status != "timeout":
            self._place_clock = receipt_ns
            self._place_sequence += 1
        proof = result.evidence
        output = {"status": result.status, "reason": result.reason,
                  "trace_id": None if proof is None else proof.trace_id}
        if proof is not None:
            output.update(first_frame=proof.first_frame, second_frame=proof.second_frame,
                          first_digest=proof.first_digest, second_digest=proof.second_digest,
                          model=proof.model, geometric_inliers=proof.geometric_inliers,
                          holdout_inliers=proof.holdout_inliers,
                          reprojection_p95_px=proof.reprojection_p95_px)
        return output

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

    def frame(self, image, receipt_ns, *, readout=None, ground=None, deadline_ns=None):
        if not _clock(receipt_ns):
            raise ValueError("invalid host callback clock")
        previous = self._frame
        if previous and receipt_ns <= previous[0]:
            return PassiveFrameResult(receipt_ns, self._last_frame_pose, "stale",
                                      self.timing.estimate(previous[0]))
        pose = self.fusion.snapshot(receipt_ns)
        alignment = self.timing.estimate(receipt_ns)
        def failure(relative):
            return PassiveFrameResult(receipt_ns, pose, relative.status, alignment,
                                      visual_quality=_quality(relative))
        if deadline_ns is not None:
            if type(deadline_ns) is not int:
                return failure(AerialPair("invalid", "invalid-deadline"))
            if perf_counter_ns() >= deadline_ns:
                return failure(AerialPair("timeout", "deadline-before-observation"))
        epoch = self.fusion.source_epoch
        if readout is not None:
            if not isinstance(readout, ReadoutConstraint) or type(readout.epoch) is not int:
                return failure(AerialPair("invalid", "invalid-readout"))
            if readout.epoch != epoch:
                return failure(AerialPair("disconnected", "readout-epoch-changed",
                                         shutter_state="disconnected"))
            if self.documented_global_shutter:
                return failure(AerialPair("invalid", "conflicting-shutter-declarations"))
        if ground is not None and not isinstance(ground, GroundConstraint):
            return failure(AerialPair("invalid", "invalid-ground-observation"))
        try:
            image = np.asarray(image)
        except (ValueError, TypeError):
            return failure(AerialPair("invalid", "invalid-decoded-image"))
        if (image.dtype != np.uint8 or image.ndim not in (2, 3) or
                (image.ndim == 3 and image.shape[2] not in (3, 4)) or min(image.shape[:2]) < 16):
            return failure(AerialPair("invalid", "invalid-decoded-image"))
        if math.prod(image.shape[:2]) > 4096 * 2160:
            return failure(AerialPair("resource-limit", "decoded-pixel-budget"))
        stored_image = image.copy()
        if deadline_ns is not None and perf_counter_ns() >= deadline_ns:
            return failure(AerialPair("timeout", "deadline-after-image-copy"))
        if previous is None:
            self._frame = receipt_ns, stored_image, readout, ground, epoch
            self._last_frame_pose = pose
            return PassiveFrameResult(receipt_ns, pose, "initial", alignment, place=self._place_frame(
                stored_image, receipt_ns, epoch, deadline_ns))
        started, before, old_readout, old_ground, old_epoch = previous
        # A missing prior/present height forbids metric scale for this
        # pair, but must not stall optical tracking or re-enrollment.
        both_have_ground = old_ground is not None and ground is not None
        relative = estimate_aerial_pair(
            before, stored_image, self.intrinsics, started, receipt_ns,
            first_epoch=old_epoch, second_epoch=epoch, deadline_ns=deadline_ns,
            first_readout=old_readout, second_readout=readout,
            first_ground=old_ground if both_have_ground else None,
            second_ground=ground if both_have_ground else None, documented_global_shutter=self.documented_global_shutter)
        if relative.status in ("timeout", "invalid", "resource-limit"):
            return failure(relative)
        self._frame = receipt_ns, stored_image, readout, ground, epoch
        self._last_frame_pose = pose
        quality = _quality(relative)
        state = dict(translation_direction=relative.translation_direction,
                     visual_translation_m=relative.translation_m,
                     scale_provenance=relative.scale_provenance if relative.translation_m is not None else "telemetry-only",
                     translation_error_bound_m=relative.metric_error_bound_m,visual_quality=quality,
                     place=self._place_frame(stored_image, receipt_ns, epoch, deadline_ns))
        if relative.rotation is None:
            self._anchored = False
            return PassiveFrameResult(receipt_ns, pose, relative.status, alignment, **state)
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
                                      alignment, **state)
        rate = _wrap(body_now.heading_rad-body_before.heading_rad)*SECOND/(receipt_ns-started)
        self.timing.push("video", receipt_ns, rate)
        alignment = self.timing.estimate(receipt_ns)
        if not self._anchored or alignment.state != "inferred":
            return PassiveFrameResult(receipt_ns, pose, "relative-only", alignment, **state)
        inferred_ns = receipt_ns-delay-alignment.offset_ns
        body = self.mount.solve(self._world_camera, inferred_ns, receipt_ns)
        if body.reason != "accepted":
            return PassiveFrameResult(receipt_ns, pose, "mount-"+body.reason, alignment, **state)
        # Projection of timing error into heading uses the measured motion.
        uncertainty = math.hypot(body.sigma_rad, rate*alignment.sigma_ns/SECOND, rate*heading_delay_sigma)
        result = self.fusion.observe_visual_heading(body.heading_rad, uncertainty, inferred_ns, receipt_ns)
        self._last_frame_pose=result.pose
        return PassiveFrameResult(receipt_ns, result.pose, result.reason, alignment,
                                  result.pose.heading_rad if result.used else None, **state)
