"""Relative time inference for independent passive callback streams."""
from collections import deque
from dataclasses import dataclass
import math

import numpy as np

from .consumer_fusion import CAPACITY, MAX_AGE_NS, SECOND, _clock, _real

PERIOD = SECOND // 20
WINDOW = 40 * PERIOD
RESOLUTION = PERIOD // 5
MAX_OFFSET = 4 * PERIOD
MIN_SAMPLES = 20
NOISE = 0.05
CHI_SQUARE = 3.84


@dataclass(frozen=True)
class OffsetReport:
    state: str
    reason: str
    offset_ns: int | None = None
    sigma_ns: int | None = None
    trend: str = "unknown"
    provenance: str = "inferred-relative-callback-offset"


class OffsetTracker:
    """Fits a lag between time series, not an absolute hardware exposure clock."""

    def __init__(self):
        self.reset()

    def reset(self):
        self._rows = {key: deque(maxlen=CAPACITY) for key in ("telemetry", "video")}
        self._last = None
        self._trend = deque(maxlen=CAPACITY)
        self._centers = deque(maxlen=CAPACITY)
        self._cached = None

    def push(self, stream, time_ns, rate_rad_per_s):
        if stream not in self._rows or not _clock(time_ns) or not _real(rate_rad_per_s):
            return False
        stream_rows = self._rows[stream]
        if stream_rows and time_ns <= stream_rows[-1][0]:
            return False
        stream_rows.append((time_ns, float(rate_rad_per_s)))
        self._cached = None
        return True

    def estimate(self, now_ns):
        if not _clock(now_ns):
            raise ValueError("positive monotonic nanosecond clock required")
        if self._cached and self._cached[0] == now_ns:
            return self._cached[1]
        report = self._fit(now_ns)
        self._cached = (now_ns, report)
        return report

    def _fit(self, now_ns):
        data = [[row for row in self._rows[stream] if now_ns-WINDOW-MAX_OFFSET <= row[0] <= now_ns]
                for stream in ("telemetry", "video")]
        if any(not rows for rows in data):
            return OffsetReport("degraded", "insufficient")
        if any(now_ns-rows[-1][0] > MAX_AGE_NS for rows in data):
            self._last = None
            self._trend.clear()
            self._centers.clear()
            return OffsetReport("degraded", "stale")
        tele, video = data
        video = [(t, r) for t, r in video if
                 max(now_ns-WINDOW, tele[0][0]+MAX_OFFSET) <= t <= tele[-1][0]-MAX_OFFSET]
        if len(video) < MIN_SAMPLES:
            return OffsetReport("degraded", "insufficient")
        anchor = tele[0][0]
        tt = np.asarray([(t-anchor)/SECOND for t, _ in tele])
        vt = np.asarray([(t-anchor)/SECOND for t, _ in video])
        y = np.asarray([r for _, r in video])
        z = np.asarray([r for _, r in tele])
        if np.max(np.abs(y)) > np.sqrt(np.finfo(float).max)/len(y) or np.max(np.abs(z)) > np.sqrt(np.finfo(float).max)/len(z):
            return OffsetReport("degraded", "nonfinite")
        y = y - y.mean()
        if np.sqrt(np.mean(y*y)) <= NOISE:
            return OffsetReport("degraded", "unexcited")
        offsets = np.arange(-MAX_OFFSET, MAX_OFFSET + RESOLUTION, RESOLUTION, dtype=np.int64)
        # Only interpolate between contiguous samples. Secondary drops remain
        # in the history; all lag candidates must see the same valid rows.
        at = vt[None, :] - offsets[:, None] / SECOND
        right = np.searchsorted(tt, at, side="left").clip(1, len(tt)-1)
        valid = np.all(tt[right]-tt[right-1] <= MAX_AGE_NS/SECOND, axis=0)
        if np.count_nonzero(valid) < MIN_SAMPLES:
            return OffsetReport("degraded", "insufficient")
        at = at[:, valid]
        y = y[valid]
        y -= y.mean()
        predicted = np.interp(at, tt, z)
        predicted -= predicted.mean(axis=1, keepdims=True)
        slopes = np.interp(at, tt, np.gradient(z, tt))
        variance = NOISE**2 + (slopes*RESOLUTION/SECOND)**2
        residual = (predicted - y[None, :])**2 / variance
        objectives = residual.sum(axis=1)
        best = int(np.argmin(objectives))
        current = int(offsets[best])
        outer = np.abs(offsets-current) >= 2*RESOLUTION
        if np.min(objectives[outer])-objectives[best] <= CHI_SQUARE:
            return OffsetReport("degraded", "ambiguous")
        if best in (0, len(offsets)-1):
            return OffsetReport("degraded", "search-boundary")
        recent = [offset for when, offset in self._trend if when >= now_ns-WINDOW]
        if self._last is not None and any(abs(current-prior) >= PERIOD
                                          for prior in (self._last, *recent)):
            self._last = None
            self._trend.clear()
            self._centers.clear()
            return OffsetReport("degraded", "discontinuity")
        weights = slopes[best]**2 / variance[best]
        information = float(np.sum(weights))
        if information <= 0 or not math.isfinite(information):
            return OffsetReport("degraded", "uncertain")
        sigma = max(RESOLUTION//2, math.ceil(SECOND/math.sqrt(information)))
        if math.sqrt(CHI_SQUARE)*sigma > PERIOD/2:
            return OffsetReport("degraded", "uncertain")
        center = anchor + round(SECOND*float(np.dot(vt[valid], weights)/information))
        self._last = current
        self._trend.append((now_ns, current))
        self._centers.append((now_ns, center, current))
        while self._trend and self._trend[0][0] < now_ns-WINDOW:
            self._trend.popleft()
            self._centers.popleft()
        first = self._trend[0]
        trend = ("drifting" if now_ns-first[0] >= WINDOW//2 and abs(current-first[1]) >= RESOLUTION
                 else "stable")
        if trend == "drifting":
            _, older_center, older_lag = self._centers[0]
            separation = center-older_center
            if separation >= WINDOW//2:
                horizon = max(0, now_ns-center)
                current += round((current-older_lag)*horizon/separation)
                sigma = math.ceil(math.hypot(sigma, RESOLUTION*horizon/separation))
                if abs(current) > MAX_OFFSET or math.sqrt(CHI_SQUARE)*sigma > PERIOD/2:
                    return OffsetReport("degraded", "uncertain")
        return OffsetReport("inferred", "accepted", current, sigma, trend)
