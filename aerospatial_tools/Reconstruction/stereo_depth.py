"""Calibrated rectified binocular depth; no metric inference from one image."""
import numpy as np


def rectified_depth(left, right, *, fx, baseline_m):
    """Return float32 left-camera depth in meters, NaN for unsupported pixels.

    Images must be rectified to matching principal points and focal lengths.
    The right camera center is baseline_m along the left camera's +X axis.
    Timing and physical rig calibration have to be verified by the caller.
    """
    import cv2

    if (left.ndim != 2 or left.dtype != np.uint8 or right.shape != left.shape
            or right.dtype != left.dtype or left.shape[0] < 16 or left.shape[1] < 64
            or not np.isfinite([fx, baseline_m]).all() or fx < 1
            or not .005 <= baseline_m <= 2):
        raise ValueError('invalid rectified stereo calibration or image pair')
    h, w = left.shape
    span = min(128, ((w // 3) // 16) * 16)
    matcher = cv2.StereoSGBM_create(minDisparity=0, numDisparities=span, blockSize=5,
                                   P1=8*25, P2=32*25, uniquenessRatio=10,
                                   speckleWindowSize=50, speckleRange=2)
    d = matcher.compute(np.ascontiguousarray(left), np.ascontiguousarray(right)).astype(np.float32) / 16
    reverse = matcher.compute(np.ascontiguousarray(right[:, ::-1]),
                              np.ascontiguousarray(left[:, ::-1])).astype(np.float32)[:, ::-1] / 16
    y, x = np.indices((h, w))
    xr = np.rint(x-d).astype(int)
    back = reverse[y, np.clip(xr, 0, w-1)]
    good = ((xr >= 0) & (xr < w) & (d >= 1) & (back >= 1) & (np.abs(d-back) <= 1))
    z = np.full((h, w), np.nan, dtype=np.float32)
    z[good] = fx * baseline_m / d[good]
    z[(z < .05) | (z > 100)] = np.nan
    return z
