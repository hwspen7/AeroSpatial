"""Pure tracking transitions; persistence and estimator changes are external."""
from dataclasses import dataclass


@dataclass(frozen=True)
class TrackingState:
    phase: str = "initializing"
    boundary: int | None = None
    reason: str | None = None

    def lost(self, boundary, reason):
        return TrackingState("lost", boundary, reason)

    def accepted(self):
        return TrackingState("tracking")

    def report(self, reason=None):
        default = self.reason if self.phase == "lost" else (
            "pose_available" if self.phase == "tracking" else "awaiting_frames")
        result = dict(state=self.phase, reason=reason or default)
        if self.boundary is not None:
            result["loss_boundary_ns"] = str(self.boundary)
        return result
