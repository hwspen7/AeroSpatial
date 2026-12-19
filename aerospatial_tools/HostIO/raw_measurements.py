"""Opt-in, device-neutral calibrated observations in a host's local ENU frame."""

from dataclasses import dataclass
import math

import numpy as np

from aerospatial_tools.Observation.consumer_fusion import MAX_AGE_NS, SECOND, _clock, _real, _vector, _wrap

_DRY_AIR_J_PER_KG_K = 287.05
_STANDARD_GRAVITY_MPS_S = 9.80665


def _positive(values):
    return all(_real(v) and v > 0 and _real(v*v) and v*v > 0 for v in values)


@dataclass(frozen=True)
class DelayModel:
    """Callback transport delay and timing uncertainty; motion rate is SI per second."""

    delay_s: float
    sigma_s: float
    motion_rate_sigma: float

    def __post_init__(self):
        if (not all(_real(v) and 0 <= v <= MAX_AGE_NS / SECOND for v in (self.delay_s, self.sigma_s))
                or not _real(self.motion_rate_sigma) or self.motion_rate_sigma < 0
                or not _real(self.motion_rate_sigma*self.motion_rate_sigma)):
            raise ValueError("invalid physical measurement delay")


@dataclass(frozen=True)
class GnssModel:
    """Joint ENU covariance ordered E/N/U position then E/N/U velocity."""

    covariance: tuple
    position_delay: DelayModel
    velocity_delay: DelayModel

    def __post_init__(self):
        if not all(isinstance(v, DelayModel) for v in (self.position_delay, self.velocity_delay)):
            raise ValueError("missing GNSS product delay calibration")
        try:
            if not isinstance(self.covariance, (list, tuple, np.ndarray)) or len(self.covariance) != 6:
                raise ValueError("GNSS covariance must have exactly six rows")
            cov = np.stack([_vector(row, 6) for row in self.covariance])
            if cov.shape != (6, 6) or not np.array_equal(cov, cov.T):
                raise ValueError("GNSS covariance must be symmetric and six-dimensional")
            factor = np.linalg.cholesky(cov)
            if not np.isfinite(factor).all():
                raise ValueError("GNSS covariance factor must be finite")
        except (TypeError, OverflowError, np.linalg.LinAlgError) as exc:
            raise ValueError("invalid positive definite GNSS covariance") from exc
        object.__setattr__(self, "covariance", tuple(tuple(map(float, row)) for row in cov))


@dataclass(frozen=True)
class BarometerModel:
    """Local isothermal calibration in pascals, kelvins and ENU height metres."""

    reference_pressure_pa: float
    reference_enu_height_m: float
    mean_temperature_k: float
    sigma_pressure_pa: float
    sigma_reference_pressure_pa: float
    sigma_temperature_k: float
    sigma_datum_m: float
    delay: DelayModel

    def __post_init__(self):
        if (not _positive((self.reference_pressure_pa, self.mean_temperature_k,
                          self.sigma_pressure_pa, self.sigma_reference_pressure_pa,
                          self.sigma_temperature_k, self.sigma_datum_m))
                or not _real(self.reference_enu_height_m) or not isinstance(self.delay, DelayModel)):
            raise ValueError("invalid pressure and vertical datum calibration")

    def height_terms(self, pressure_pa):
        if not _real(pressure_pa) or pressure_pa <= 0:
            raise ValueError("invalid absolute pressure")
        gain = _DRY_AIR_J_PER_KG_K / _STANDARD_GRAVITY_MPS_S
        factor = gain * self.mean_temperature_k
        pressure_ratio_log = math.log(self.reference_pressure_pa) - math.log(pressure_pa)
        height = self.reference_enu_height_m + factor * pressure_ratio_log
        sample_sigma = factor * (self.sigma_pressure_pa / pressure_pa)
        shared = (factor * (self.sigma_reference_pressure_pa / self.reference_pressure_pa),
                  gain * pressure_ratio_log * self.sigma_temperature_k, self.sigma_datum_m)
        if (not _real(height) or not _positive((sample_sigma,))
                or not all(_real(a*a) for a in shared)):
            raise ValueError("nonfinite pressure correction")
        return height, sample_sigma**2, shared


@dataclass(frozen=True)
class MagnetometerModel:
    """Calibrated and tilt-compensated magnetic bearing with site declination."""

    east_declination_rad: float
    sigma_declination_rad: float
    sigma_bearing_rad: float
    delay: DelayModel

    def __post_init__(self):
        if (not _real(self.east_declination_rad) or abs(self.east_declination_rad) > math.pi
                or not _positive((self.sigma_declination_rad, self.sigma_bearing_rad))
                or max(self.sigma_declination_rad, self.sigma_bearing_rad) > math.pi
                or not isinstance(self.delay, DelayModel)):
            raise ValueError("invalid magnetic heading calibration")

    def yaw_terms(self, magnetic_bearing_rad):
        if not _real(magnetic_bearing_rad) or abs(magnetic_bearing_rad) > math.tau:
            raise ValueError("invalid tilt-compensated magnetic bearing")
        return (_wrap(math.pi/2 - (magnetic_bearing_rad + self.east_declination_rad)),
                self.sigma_bearing_rad**2, -self.sigma_declination_rad)


@dataclass(frozen=True)
class RawObservationModel:
    """Only configured, physically calibrated sensors are admitted."""

    gnss: GnssModel | None = None
    barometer: BarometerModel | None = None
    magnetometer: MagnetometerModel | None = None
    fused_inputs_independent: bool = False

    def __post_init__(self):
        models = ((self.gnss, GnssModel), (self.barometer, BarometerModel),
                  (self.magnetometer, MagnetometerModel))
        if (not any(model is not None for model, _ in models)
                or any(model is not None and not isinstance(model, kind) for model, kind in models)
                or type(self.fused_inputs_independent) is not bool):
            raise ValueError("invalid or empty physical observation model")


@dataclass(frozen=True)
class GnssFix:
    """Host-calibrated rig origin ENU position and velocity from one receiver."""

    epoch: int
    sequence: int
    receipt_ns: int
    position_m: tuple | None = None
    velocity_mps: tuple | None = None
    position_ns: int | None = None
    velocity_ns: int | None = None


@dataclass(frozen=True)
class PressureObservation:
    epoch: int
    sequence: int
    receipt_ns: int
    pressure_pa: float
    measurement_ns: int | None = None


@dataclass(frozen=True)
class MagneticHeading:
    epoch: int
    sequence: int
    receipt_ns: int
    bearing_rad: float
    measurement_ns: int | None = None


class StaleMeasurement(ValueError):
    pass


def measurement_kind(sample):
    return {GnssFix: "gnss", PressureObservation: "barometer", MagneticHeading: "magnetometer"}.get(type(sample))


def _actual_time(value, receipt_ns, model, at_ns):
    if value is None:
        value = receipt_ns - round(model.delay_s * SECOND)
    elif not _clock(value) or value > receipt_ns:
        raise ValueError("invalid source measurement clock")
    if value <= 0 or at_ns - value > MAX_AGE_NS:
        raise StaleMeasurement("expired physical measurement")
    return value


def raw_measurement_system(sample, kind, model, at_ns, x, p, yaw_walk_variance):
    """Build one block of finite values, Jacobian and covariance at one estimate time."""
    blocks = []
    if kind == "gnss":
        if sample.position_m is not None:
            blocks.append(("gnss-position", (0, 1, 2), _vector(sample.position_m, 3),
                           sample.position_ns, model.position_delay))
        elif sample.position_ns is not None:
            raise ValueError("GNSS position time without a position")
        if sample.velocity_mps is not None:
            blocks.append(("gnss-velocity", (3, 4, 5), _vector(sample.velocity_mps, 3),
                           sample.velocity_ns, model.velocity_delay))
        elif sample.velocity_ns is not None:
            raise ValueError("GNSS velocity time without a velocity")
        if not blocks:
            raise ValueError("empty GNSS fix")
        axes = [j for _, block, _, _, _ in blocks for j in block]
        r = np.asarray(model.covariance)[np.ix_(axes, axes)].copy()
        shared = np.zeros((len(axes), 4))
    else:
        if kind == "barometer":
            value, variance, pressure_shared = model.height_terms(sample.pressure_pa)
            name, axis = "barometric-altitude", 2
            shared = np.array([[*pressure_shared, 0.]])
        else:
            value, variance, declination_shared = model.yaw_terms(sample.bearing_rad)
            name, axis = "magnetic-heading", 6
            shared = np.array([[0., 0., 0., declination_shared]])
        blocks.append((name, (axis,), np.array([value]), sample.measurement_ns, model.delay))
        axes = [axis]
        r = np.array([[variance]])

    h = np.eye(7)[axes]
    values, times = [], []
    begin = 0
    for name, group, value, timestamp, delay in blocks:
        sample_time = _actual_time(timestamp, sample.receipt_ns, delay, at_ns)
        lag = (at_ns-sample_time)/SECOND
        selection = slice(begin, begin+len(group))
        if group[0] < 3:
            motion_axes = [a + 3 for a in group]
            h[np.arange(begin, begin+len(group)), motion_axes] = -lag
            motion = x[motion_axes]
            r[selection, selection] += (delay.sigma_s**2 *
                                         (np.outer(motion, motion) + p[np.ix_(motion_axes, motion_axes)]))
            r[selection, selection] += np.eye(len(group)) * (
                lag + (delay.motion_rate_sigma * lag * delay.sigma_s)**2)
        else:
            rate_walk = yaw_walk_variance if group[0] == 6 else 1.
            r[selection, selection] += np.eye(len(group)) * (
                lag*rate_walk + delay.motion_rate_sigma**2 * (lag**2 + delay.sigma_s**2))
        values.extend(value)
        times.append((name, sample_time))
        begin += len(group)
    return np.array(values), h, r, shared, tuple(times)
