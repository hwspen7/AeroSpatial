"""Calibrated rectified binocular depth; no metric inference from one image."""
import numpy as np


def _unique_patch_match(left, right, rounded, span, cv2):
    """Check photometric alternatives independently of the regularized SGBM map."""
    h, w = left.shape
    radius = 2
    chosen = np.full((h, w), np.inf, dtype=np.float32)
    alternate = np.full_like(chosen, np.inf)
    for shift in range(span):
        # Ignore incomplete patches on both sensors.
        x0, x1 = shift + radius, w - radius
        if x0 >= x1:
            break
        cost = cv2.boxFilter(cv2.absdiff(left[:, shift:], right[:, :w-shift]), cv2.CV_32F,
                             (2*radius+1, 2*radius+1), normalize=True)
        region = (slice(radius, h-radius), slice(x0, x1))
        candidate = cost[radius:h-radius, radius:w-radius-shift]
        d = rounded[region]
        np.copyto(chosen[region], candidate, where=d == shift)
        np.minimum(alternate[region], candidate, out=alternate[region], where=np.abs(d-shift) > 1)
    return np.isfinite(chosen) & (alternate > chosen + np.maximum(1.5, .10*chosen))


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
    if good.any():
        good &= _unique_patch_match(left, right, np.rint(d).astype(np.int16), span, cv2)
    z = np.full((h, w), np.nan, dtype=np.float32)
    z[good] = fx * baseline_m / d[good]
    z[(z < .05) | (z > 100)] = np.nan
    return z


def feature_depth(left, right, pixels, *, fx, baseline_m, max_disparity=96):
    """Sparse, uniquely matched depth for rectified feature centers, not a mesh.

    Return one depth per requested pixel; unsupported points are NaN.
    A zero disparity match or ambiguous alternative never supplies scale.
    """
    points = np.asarray(pixels, dtype=float)
    if (left.ndim != 2 or left.dtype != np.uint8 or right.shape != left.shape
            or right.dtype != left.dtype or not 16 <= left.shape[0] <= 2160
            or not 64 <= left.shape[1] <= 4096 or points.ndim != 2
            or points.shape[1] != 2 or len(points) > 256 or not np.isfinite(points).all()
            or not np.isfinite([fx, baseline_m]).all() or fx < 1 or not .005 <= baseline_m <= 2
            or type(max_disparity) is not int or not 4 <= max_disparity <= 128):
        raise ValueError('invalid sparse stereo input or calibration')
    height, width = left.shape
    radius = 3
    delta = np.arange(-radius, radius+1)
    dy, dx = np.meshgrid(delta, delta, indexing='ij')
    dx, dy = dx.ravel(), dy.ravel()
    d = np.arange(min(max_disparity+1, width-2*radius))
    side = 2*radius+1
    output = np.full(len(points), np.nan)
    safe = ((points[:, 0] >= radius) & (points[:, 0] < width-radius-.5)
            & (points[:, 1] >= radius) & (points[:, 1] < height-radius-.5))
    ids = np.flatnonzero(safe)
    if not len(ids):
        return output
    x, y = np.rint(points[ids]).astype(int).T

    def match(source, other, center, row_y, direction):
        patches = source[row_y[:, None]+dy, center[:, None]+dx].astype(np.float32)
        patches -= patches.mean(axis=1, keepdims=True)
        centers = center[:, None] + direction*d[None, :]
        valid = (centers >= radius) & (centers < width-radius)
        # Clamp only for gathering; out-of-bounds alternatives never compete.
        sample_x = np.clip(centers, radius, width-radius-1)
        # Gather complete windows using their top-left indices. Each candidate
        # keeps the same row-major samples and float32 reductions as the
        # direct per-pixel gather, without two additional index tensors.
        tile = np.lib.stride_tricks.sliding_window_view(other, (side, side))
        candidates = tile[row_y[:, None]-radius, sample_x-radius].reshape(len(center),len(d),-1).astype(np.float32)
        candidates -= candidates.mean(axis=2, keepdims=True)
        np.subtract(candidates, patches[:, None, :], out=candidates)
        np.abs(candidates, out=candidates)
        costs = candidates.mean(axis=2)
        costs[~valid] = np.inf
        index = costs.argmin(axis=1)
        row = np.arange(len(center))
        best = costs[row, index]
        near = np.abs(d[None,:]-index[:, None]) <= 1
        alternative = np.min(np.where(near, np.inf, costs), axis=1)
        usable = ((index > 0) & (index < len(d)-1) & (best <= 22)
                  & (patches.std(axis=1) >= 4)
                  & (alternative > best + np.maximum(1.5, .10*best)))
        prev = costs[row, np.maximum(0, index-1)]
        following = costs[row, np.minimum(len(d)-1,index+1)]
        sub = index.astype(float)
        curved = usable & np.isfinite(prev) & np.isfinite(following)
        curvature = prev[curved] + following[curved] - 2*best[curved]
        strong = curvature > 1e-6
        idx = np.flatnonzero(curved)[strong]
        sub[idx] += np.clip(.5*(prev[idx]-following[idx])/curvature[strong], -.5, .5)
        return index, sub, usable

    discrete, disparity, good = match(left, right, x, y, -1)
    depth = fx*baseline_m/np.maximum(disparity, 1e-6)
    # A reverse candidate cannot rescue a rejected forward or out-of-range
    # measurement. Compact only those already-proven rows, preserving their
    # order when assigning the same independent consistency checks.
    review = good & (depth >= .05) & (depth <= 100)
    if not review.any():
        return output
    rows, disparity, discrete = ids[review], disparity[review], discrete[review]
    centers = np.clip(x[review]-discrete, radius, width-radius-1)
    reverse_idx, reverse, back = match(right, left, centers, y[review], 1)
    trustworthy = back & (discrete == reverse_idx) & (np.abs(disparity-reverse) <= 1)
    output[rows[trustworthy]] = depth[review][trustworthy]
    return output
