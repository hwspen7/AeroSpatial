"""Visual estimator loss, separate from malformed or unadmitted observations."""


class VisualTrackingLost(ValueError):
    """Admitted images do not support the currently anchored visual estimate."""
