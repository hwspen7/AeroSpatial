"""Causal, passive fusion of local geometry and flight-controller estimates."""
from dataclasses import dataclass
from itertools import islice
import copy
import math
from numbers import Real
from time import perf_counter_ns

import numpy as np

SECOND = 1_000_000_000
MAX_AGE_NS = SECOND // 2
CAPACITY = 160
INNOVATION_SIGMA = 3


def _real(value):
    try:
        return isinstance(value, Real) and not isinstance(value, (bool, np.bool_)) and math.isfinite(value)
    except OverflowError:
        return False


def _vector(value, count):
    if not isinstance(value, (tuple, list, np.ndarray)) or len(value) != count or not all(map(_real, value)):
        raise ValueError("invalid finite measurement vector")
    return np.asarray(value, dtype=float)


def _clock(value):
    return type(value) is int and 0 < value < 2**63


def _wrap(angle):
    return math.remainder(angle, 2 * math.pi)


@dataclass(frozen=True)
class ObservationModel:
    horizontal_m: float = 3
    altitude_m: float = 4
    velocity_mps: float = 1
    heading_rad: float = math.radians(10)
    delay_s: float = 0.1
    delay_sigma_s: float = 0.05
    horizontal_delay: tuple[float, float] | None = None
    altitude_delay: tuple[float, float] | None = None
    heading_delay: tuple[float, float] | None = None
    velocity_delay: tuple[float, float] | None = None

    def __post_init__(self):
        v = (self.horizontal_m, self.altitude_m, self.velocity_mps, self.heading_rad)
        if not all(_real(x) and x > 0 and _real(x*x) and x*x > 0 for x in v):
            raise ValueError("invalid telemetry noise model")
        if not all(_real(x) and 0 <= x <= 0.5 for x in (self.delay_s, self.delay_sigma_s)):
            raise ValueError("invalid telemetry delay model")
        for group in ("horizontal", "altitude", "heading", "velocity"):
            item = getattr(self, group+"_delay")
            if item is not None:
                if (not isinstance(item, (tuple,list)) or len(item) != 2
                        or not all(_real(x) and 0 <= x <= MAX_AGE_NS/SECOND for x in item)):
                    raise ValueError("invalid per-channel telemetry delay model")
                object.__setattr__(self, group+"_delay", tuple(item))

    def channel_times(self, group, receipt_ns, default_effective_ns):
        override = getattr(self, group+"_delay")
        if override is None:
            return default_effective_ns, self.delay_sigma_s
        delay, sigma = override
        return receipt_ns-round(delay*SECOND), sigma


@dataclass(frozen=True)
class Telemetry:
    """One source estimate on the host arrival clock. Position is local ENU."""
    epoch: int
    sequence: int
    receipt_ns: int
    horizontal_m: tuple[float, float] | None = None
    altitude_m: float | None = None
    heading_rad: float | None = None
    velocity_mps: tuple[float, float, float] | None = None


@dataclass(frozen=True)
class ConsumerPose:
    time_ns: int
    position_m: tuple
    velocity_mps: tuple
    heading_rad: float
    covariance: tuple
    quality: str


@dataclass(frozen=True)
class ObservationResult:
    reason: str
    pose: ConsumerPose
    used: tuple = ()
    effective_ns: int | None = None
    channel_time_ns: tuple = ()


class ConsumerFusion:
    """One source; the host enrolls the source epoch and local metric frame."""

    def __init__(self, time_ns, *, epoch, position_m=(0, 0, 0), velocity_mps=(0, 0, 0),
                 heading_rad=0.0, model=None, raw_model=None):
        if not _clock(time_ns) or type(epoch) is not int or epoch < 0 or not _real(heading_rad):
            raise ValueError("invalid estimate clock or orientation")
        self.model = ObservationModel() if model is None else model
        if raw_model is not None:
            from aerospatial_tools.HostIO.raw_measurements import RawObservationModel
            if not isinstance(raw_model, RawObservationModel):
                raise ValueError("expected calibrated physical observation model")
        self._raw_model = raw_model
        self._raw_order = {}
        self._calibration_cross = None if raw_model is None else np.zeros((7, 4))
        if not isinstance(self.model, ObservationModel):
            raise ValueError("expected telemetry observation model")
        self._x = np.r_[_vector(position_m, 3), _vector(velocity_mps, 3), _wrap(heading_rad)]
        m = self.model
        self._p = np.diag(np.square([m.horizontal_m, m.horizontal_m, m.altitude_m,
                                     m.velocity_mps, m.velocity_mps, m.velocity_mps, m.heading_rad]))
        self._time = time_ns
        self._epoch = epoch
        self._sequence = -1
        self._receipt = None
        self._last_good_receipt = None
        self._last_visual_ns = None

    @property
    def source_epoch(self):
        """Return the active observation epoch for passive sensor admission."""
        return self._epoch

    @property
    def raw_model(self):
        """The enrolled raw calibration; start a new estimator to replace it."""
        return self._raw_model

    def _predict(self, at_ns):
        if not _clock(at_ns) or at_ns < self._time:
            raise ValueError("estimate clock regressed")
        dt = (at_ns - self._time) / SECOND
        transition = np.eye(7)
        transition[:3, 3:6] = dt * np.eye(3)
        with np.errstate(over="ignore", invalid="ignore"):
            x = transition @ self._x
            p = transition @ self._p @ transition.T
            p += dt * np.diag([1, 1, 1, 1, 1, 1, math.radians(10)**2])
        if not np.isfinite(x).all() or not np.isfinite(p).all():
            raise ValueError("nonfinite prediction")
        return x, p

    def _predict_calibration_cross(self, at_ns):
        if self._calibration_cross is None:
            return None
        cross = self._calibration_cross.copy()
        cross[:3] += (at_ns - self._time)/SECOND * cross[3:6]
        return cross

    def _pose(self, at_ns, x, p):
        bounded = self._last_good_receipt is not None and at_ns - self._last_good_receipt <= MAX_AGE_NS
        return ConsumerPose(at_ns, tuple(map(float, x[:3])), tuple(map(float, x[3:6])),
                            float(x[6]), tuple(tuple(map(float, row)) for row in p),
                            "bounded" if bounded else "degraded")

    def snapshot(self, at_ns):
        return self._pose(at_ns, *self._predict(at_ns))

    def disconnect(self, epoch, at_ns):
        if type(epoch) is not int or epoch <= self._epoch:
            raise ValueError("new observation epoch required")
        self._x, self._p = self._predict(at_ns)
        self._calibration_cross = self._predict_calibration_cross(at_ns)
        self._time, self._epoch, self._sequence = at_ns, epoch, -1
        self._receipt = self._last_good_receipt = self._last_visual_ns = None
        self._raw_order = {}

    def observe_visual_heading(self, heading_rad, sigma_rad, time_ns, at_ns):
        """Apply one geometrically measured orientation; never invent metric translation."""
        pose = self.snapshot(at_ns)
        if (not _real(heading_rad) or not _real(sigma_rad) or not 0 < sigma_rad <= math.pi
                or not _clock(time_ns) or not 0 <= at_ns-time_ns <= MAX_AGE_NS):
            return ObservationResult("invalid-visual-observation", pose)
        if self._last_visual_ns is not None and time_ns <= self._last_visual_ns:
            return ObservationResult("duplicate-visual-observation", pose)
        x, p = self._predict(at_ns)
        residual = _wrap(heading_rad - x[6])
        variance = sigma_rad**2 + (at_ns-time_ns)/SECOND*math.radians(10)**2
        innovation = p[6,6] + variance
        if not math.isfinite(innovation) or abs(residual) > INNOVATION_SIGMA*math.sqrt(innovation):
            return ObservationResult("visual-innovation", pose)
        gain = p[:,6] / innovation
        x = x + gain*residual
        x[6] = _wrap(float(x[6]))
        correction = np.eye(7)
        correction[:,6] -= gain
        p = correction@p@correction.T + np.outer(gain, gain)*variance
        cross = self._predict_calibration_cross(at_ns)
        if cross is not None:
            self._calibration_cross = correction @ cross
        self._time, self._x, self._p, self._last_visual_ns = at_ns, x, (p+p.T)/2, time_ns
        return ObservationResult("accepted", self._pose(at_ns, x, self._p), ("visual-heading",), time_ns)

    def observe_many(self, observations, at_ns):
        samples = tuple(islice(observations, CAPACITY + 1))
        if len(samples) > CAPACITY:
            return "capacity"
        candidate = copy.copy(self)
        output = tuple(candidate.observe(s, at_ns) for s in samples)
        self.__dict__.update(candidate.__dict__)
        return output

    @staticmethod
    def _raw_deadline(deadline_ns):
        if deadline_ns is not None and (type(deadline_ns) is not int or deadline_ns <= 0):
            raise ValueError("invalid physical observation deadline")
        return deadline_ns is not None and perf_counter_ns() >= deadline_ns

    def observe_raw_many(self, observations, at_ns, *, deadline_ns=None):
        """Apply a bounded transaction; on timeout every pending update is discarded."""
        if type(observations) not in (list, tuple):
            raise ValueError("physical observation batch must be finite")
        if len(observations) > CAPACITY:
            return "capacity"
        if self._raw_deadline(deadline_ns):
            return "timeout"
        candidate = copy.copy(self)
        output = []
        for sample in observations:
            receipt = candidate.observe_raw(sample, at_ns, deadline_ns=deadline_ns)
            if receipt.reason == "timeout":
                return "timeout"
            output.append(receipt)
        if self._raw_deadline(deadline_ns):
            return "timeout"
        self.__dict__.update(candidate.__dict__)
        return tuple(output)

    def observe_raw(self, sample, at_ns, *, deadline_ns=None):
        """Fuse calibrated physical sensors without inventing a device timestamp."""
        from aerospatial_tools.HostIO.raw_measurements import StaleMeasurement, measurement_kind, raw_measurement_system

        pose = self.snapshot(at_ns)
        if self._raw_deadline(deadline_ns):
            return ObservationResult("timeout", pose)
        kind = measurement_kind(sample)
        if (kind is None or type(sample.epoch) is not int or type(sample.sequence) is not int
                or not 0 <= sample.sequence < 2**63 or not _clock(sample.receipt_ns) or sample.receipt_ns > at_ns):
            return ObservationResult("invalid", pose)
        if sample.epoch != self._epoch:
            return ObservationResult("wrong-epoch", pose)
        model = getattr(self._raw_model, kind, None)
        if model is None:
            return ObservationResult("raw-disabled", pose)
        if at_ns - sample.receipt_ns > MAX_AGE_NS:
            return ObservationResult("stale", pose)
        last = self._raw_order.get(kind)
        if last and (sample.sequence <= last[0] or sample.receipt_ns < last[1]):
            return ObservationResult("duplicate-or-reordered", pose)

        try:
            x, p = self._predict(at_ns)
            cross = self._predict_calibration_cross(at_ns)
            previous_times = {} if last is None else last[2]
            with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
                z, h, r, shared, times = raw_measurement_system(sample, kind, model, at_ns, x, p,
                                                         self.model.heading_rad**2)
                if any(timestamp <= previous_times.get(name, 0) for name, timestamp in times):
                    return ObservationResult("duplicate-or-reordered", pose)
                residual = z - h @ x
                if kind == "magnetometer":
                    residual[0] = _wrap(float(residual[0]))
                # A consider filter correlates the pose with stationary
                # calibration uncertainty without re-estimating the calibration
                # or treating it as new independent noise on every sample.
                nuisance_identity = np.eye(cross.shape[1])
                joint = np.block([[p, cross], [cross.T, nuisance_identity]])
                jacobian = np.hstack((h, shared))
                innovation = jacobian @ joint @ jacobian.T + r
                if not np.isfinite(innovation).all() or not np.isfinite(residual).all():
                    return ObservationResult("invalid", pose)
                if np.any(np.abs(residual) > INNOVATION_SIGMA * np.sqrt(np.diag(innovation))):
                    return ObservationResult("innovation", pose)
                np.linalg.cholesky(innovation)
                gain = np.linalg.solve(innovation, jacobian @ joint[:, :7]).T
                x = x + gain @ residual
                x[6] = _wrap(float(x[6]))
                correction = np.eye(joint.shape[0])
                correction[:7] -= gain @ jacobian
                posterior = correction @ joint @ correction.T
                p = posterior[:7, :7] + gain @ r @ gain.T
                cross = posterior[:7, 7:].copy()
                p = (p + p.T) / 2
            if not (np.isfinite(x).all() and np.isfinite(p).all() and np.isfinite(cross).all()):
                return ObservationResult("invalid", pose)
            np.linalg.cholesky(p)
        except StaleMeasurement:
            return ObservationResult("stale", pose)
        except (ValueError, TypeError, OverflowError, np.linalg.LinAlgError):
            return ObservationResult("invalid", pose)
        if self._raw_deadline(deadline_ns):
            return ObservationResult("timeout", pose)
        self._x, self._p, self._time = x, p, at_ns
        self._calibration_cross = cross
        new_times = previous_times | dict(times)
        self._raw_order = self._raw_order | {kind: (sample.sequence, sample.receipt_ns, new_times)}
        self._last_good_receipt = max(sample.receipt_ns, self._last_good_receipt or 0)
        return ObservationResult("accepted", self._pose(at_ns, x, p), tuple(n for n, _ in times),
                                 min(t for _, t in times), times)

    def observe(self, sample, at_ns):
        pose = self.snapshot(at_ns)
        if (not isinstance(sample, Telemetry) or type(sample.epoch) is not int
                or type(sample.sequence) is not int or sample.sequence < 0
                or not _clock(sample.receipt_ns) or sample.receipt_ns > at_ns):
            return ObservationResult("invalid", pose)
        if sample.epoch != self._epoch:
            return ObservationResult("wrong-epoch", pose)
        if self.raw_model is not None and not self.raw_model.fused_inputs_independent:
            return ObservationResult("fused-source-not-independent", pose)
        m = self.model
        effective_ns = sample.receipt_ns - round(m.delay_s * SECOND)
        if at_ns - sample.receipt_ns > MAX_AGE_NS:
            return ObservationResult("stale", pose)
        if sample.sequence <= self._sequence or (self._receipt is not None and sample.receipt_ns < self._receipt):
            return ObservationResult("duplicate-or-reordered", pose)
        try:
            groups = []
            if sample.horizontal_m is not None:
                groups.append(("horizontal", (0, 1), _vector(sample.horizontal_m, 2), m.horizontal_m))
            if sample.altitude_m is not None:
                groups.append(("altitude", (2,), _vector((sample.altitude_m,), 1), m.altitude_m))
            if sample.heading_rad is not None:
                if not _real(sample.heading_rad):
                    raise ValueError("invalid heading")
                groups.append(("heading", (6,), np.array([_wrap(sample.heading_rad)]), m.heading_rad))
            if sample.velocity_mps is not None:
                groups.append(("velocity", (3, 4, 5), _vector(sample.velocity_mps, 3), m.velocity_mps))
        except (ValueError, TypeError, OverflowError):
            return ObservationResult("invalid", pose)
        if not groups:
            return ObservationResult("empty", pose)

        x, p = self._predict(at_ns)
        cross = self._predict_calibration_cross(at_ns)
        used = []
        channel_times = []
        stale_groups = 0
        for group, axes, z, sigma in groups:
            channel_time, delay_sigma = m.channel_times(group, sample.receipt_ns, effective_ns)
            if channel_time <= 0 or at_ns-channel_time > MAX_AGE_NS:
                stale_groups += 1
                continue
            lag = (at_ns - channel_time) / SECOND
            h = np.eye(7)[list(axes)]
            rdiag = []
            for j, a in enumerate(axes):
                if a < 3:
                    h[j, a + 3] = -lag
                    rdiag.append(sigma**2 + (x[a + 3] * delay_sigma)**2 + lag)
                else:
                    rdiag.append(sigma**2 + lag * (m.heading_rad**2 if a == 6 else 1))
            r = np.diag(rdiag)
            residual = z - h @ x
            if group == "heading":
                residual[0] = _wrap(float(residual[0]))
            innovation = h @ p @ h.T + r
            if not np.isfinite(innovation).all() or not np.isfinite(residual).all():
                return ObservationResult("invalid", pose)
            if np.any(np.abs(residual) > INNOVATION_SIGMA * np.sqrt(np.diag(innovation))):
                continue
            try:
                k = np.linalg.solve(innovation, h @ p).T
            except np.linalg.LinAlgError:
                return ObservationResult("invalid", pose)
            x = x + k @ residual
            x[6] = _wrap(float(x[6]))
            correction = np.eye(7) - k @ h
            if cross is not None:
                cross = correction @ cross
            p = correction @ p @ correction.T + k @ r @ k.T
            p = (p + p.T) / 2
            if not np.isfinite(x).all() or not np.isfinite(p).all():
                return ObservationResult("invalid", pose)
            used.append(group)
            channel_times.append((group, channel_time))
        if stale_groups == len(groups):
            return ObservationResult("stale", pose)
        self._sequence, self._receipt = sample.sequence, sample.receipt_ns
        if not used:
            return ObservationResult("innovation", pose)
        self._x, self._p, self._time = x, p, at_ns
        self._calibration_cross = cross
        self._last_good_receipt = max(sample.receipt_ns, self._last_good_receipt or 0)
        return ObservationResult("accepted", self._pose(at_ns, x, p), tuple(used),
                                 min(t for _,t in channel_times), tuple(channel_times))
