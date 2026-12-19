"""Adapt historical capture metadata to the rigid body calibration convention."""

from typing import Any


RIGID_BODY_MOUNT = "rig-body"


def rigid_body_mount(value: Any) -> str:
    # A rigid sensor frame is intrinsic, not an aircraft or phone identity.
    # Compatibility is handled at capture intake; the estimator never sees the alias.
    if not isinstance(value, str) and getattr(value, "shape", None) != ():
        raise ValueError("rigid-body IMU mount must be a scalar label")
    mount = str(value)
    if mount == "aircraft-body":
        return RIGID_BODY_MOUNT
    if mount != RIGID_BODY_MOUNT:
        raise ValueError("requires a rigid-body IMU mount (legacy aircraft-body alias supported)")
    return mount
