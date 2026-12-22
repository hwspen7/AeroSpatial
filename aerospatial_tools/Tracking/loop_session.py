"""Embedded passive appearance retrieval with a durable metric pose and map frontier."""
from __future__ import annotations

from dataclasses import dataclass

from aerospatial_tools.Tracking.global_loop import GlobalLoopMap, LoopFrame, LoopProof, LoopVerification
from aerospatial_tools.Mapping.pose_graph import RelativeEdge
from aerospatial_tools.VisualFrontend.place_recognition import PlaceFrame, PlaceRecognizer, PlaceResult


@dataclass(frozen=True)
class LoopObservation:
    scene: dict
    place: PlaceResult
    closure_status: str
    closure_reason: str


class LoopMappingSession:
    """Combine an application host's calibrated image and independent metric input.

    The caller owns the odometry source, clock and metric calibration.
    Monocular matches remain diagnostic. Valid metric odometry can commit
    even when optional appearance evidence cannot support a loop. A verified
    loop is a second atomic generation and never edits the odometry archive.
    Use one host writer per session. On reopen, the durable graph and proof
    ledger remain authoritative; the online appearance index starts empty.
    """

    def __init__(self, path, calibration_id, source_id, *, max_frames=1000, max_landmarks=20000,
                 durable_wal=False):
        if (type(source_id) is not str or not 0 < len(source_id) <= 128
                or not source_id.isprintable()):
            raise ValueError("invalid appearance evidence source identity")
        self.source_id = source_id
        self.map = GlobalLoopMap(path, calibration_id, max_frames=max_frames, max_landmarks=max_landmarks,
                                 durable_wal=durable_wal)
        try:
            self.places = PlaceRecognizer(epoch=self.map.snapshot()["epoch"])
        except Exception:
            self.map.close()
            raise

    def close(self):
        self.map.close()

    def snapshot(self):
        return self.map.snapshot()

    def reconnect(self, epoch, *, expected_revision, deadline_ns=None):
        scene = self.map.reconnect(epoch, expected_revision=expected_revision, deadline_ns=deadline_ns)
        self.places.reset(epoch)
        return scene

    def revoke(self, trace_id, contradiction, *, epoch, expected_revision, deadline_ns=None):
        return self.map.revoke(trace_id, contradiction, epoch=epoch,
                               expected_revision=expected_revision, deadline_ns=deadline_ns)

    def observe(self, image, metric, odometry=None, *, expected_revision,
                now_ns=None, deadline_ns=None, include_scene=True):
        if (not isinstance(image, PlaceFrame) or not isinstance(metric, LoopFrame)
                or image.frame_id != metric.frame_id or image.receipt_ns != metric.receipt_ns
                or image.calibration_id != self.map.calibration_id):
            raise ValueError("appearance and metric inputs do not identify the same observation")
        transaction = self.places.prepare(image, now_ns=now_ns, deadline_ns=deadline_ns)
        result = transaction.result
        if result.status == "timeout":
            raise TimeoutError("place observation deadline exceeded before metric admission")
        if result.status in ("invalid", "stale", "disconnected", "resource-limit"):
            raise ValueError(f"place admission refused: {result.reason}")
        scene = self.map.append(metric, odometry, epoch=image.epoch, expected_revision=expected_revision,
                                deadline_ns=deadline_ns, include_scene=include_scene)
        # No expensive image operation remains after the frame is committed.
        # A timeout or failed pose generation above never populates the index.
        enrolled = self.places.commit(transaction)
        evidence = result.evidence
        if evidence is None:
            return LoopObservation(scene, result, "none", result.reason)
        if not enrolled:
            return LoopObservation(scene, result, "refused", "appearance-index-commit-refused")
        if evidence.model != "rigid":
            return LoopObservation(scene, result, "projective-only", "no-independent-metric-geometry")
        if (evidence.second_frame != image.frame_id or evidence.epoch != image.epoch
                or evidence.calibration_id != image.calibration_id or image.depth_m is None):
            return LoopObservation(scene, result, "refused", "evidence-frontier-mismatch")
        edge = RelativeEdge(evidence.first_frame, evidence.second_frame, evidence.translation_first_m,
                            evidence.rotation_first_to_second, evidence.position_std_m, evidence.angle_std_rad)
        verification = LoopVerification(
            evidence.first_image_sha256, evidence.second_image_sha256, evidence.associations_sha256,
            evidence.model, evidence.fit_matches, evidence.fit_inliers, evidence.holdout_matches,
            evidence.holdout_inliers, evidence.reprojection_p95_px)
        proof = LoopProof(edge, image.calibration_id, evidence.trace_id, self.source_id, image.receipt_ns,
                          evidence.geometric_inliers, evidence.geometric_inlier_ratio,
                          evidence.capture_time_uncertainty_ms, verification=verification)
        try:
            updated = self.map.accept(proof, epoch=image.epoch, expected_revision=scene["revision"],
                                      deadline_ns=deadline_ns, include_scene=include_scene)
        except TimeoutError:
            return LoopObservation(scene, result, "timeout", "metric-generation-deadline")
        except ValueError as exc:
            return LoopObservation(scene, result, "refused", str(exc))
        return LoopObservation(updated, result, "accepted", evidence.trace_id)
