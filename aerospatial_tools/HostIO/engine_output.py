"""Bounded embeddable pose output for the passive consumer engine."""
from collections import deque
from dataclasses import dataclass
from threading import Lock
from time import monotonic_ns
import json
import math

import numpy as np

from aerospatial_tools.bus_events import MAX_LINE
from aerospatial_tools.Observation.consumer_camera import PassiveCameraEngine
from aerospatial_tools.Observation.consumer_fusion import CAPACITY, MAX_AGE_NS, _clock

_COMPONENTS = ("east_m", "north_m", "up_m", "east_mps", "north_mps", "up_mps", "heading_rad")
_SIZE = len(_COMPONENTS)
_CLOCK_DOMAINS = ("host-monotonic", "replay-projected-host")
_SUPPRESSED = frozenset(("stale", "disconnected", "timeout", "invalid", "resource-limit"))
_METRICS = {
    "candidate_tracks", "inliers", "inlier_fraction", "occupied_cells", "tracking_fraction",
    "median_parallax_px", "median_reprojection_px", "shutter_residual_px",
}
_RATIO = frozenset(("inlier_fraction", "tracking_fraction"))
_COUNTS = frozenset(("candidate_tracks", "inliers", "occupied_cells"))
_RAW_SOURCES = {
    "gnss": {"gnss-position": "position_ns", "gnss-velocity": "velocity_ns"},
    "barometer": {"barometric-altitude": "measurement_ns"},
    "magnetometer": {"magnetic-heading": "measurement_ns"},
}


def _ident(value, limit=128):
    return type(value) is str and 0 < len(value) <= limit and value.isprintable()


def _number(value):
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False


def _ns(value, *, zero=False):
    if (type(value) is not str or not 1 <= len(value) <= 19 or
            not value.isascii() or not value.isdigit() or (len(value) > 1 and value[0] == "0")):
        raise ValueError("invalid canonical clock or ordinal")
    n = int(value)
    if not int(not zero) <= n < 2**63:
        raise ValueError("clock or ordinal exceeds its signed domain")
    return n


def _unique(pairs):
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError("duplicate pose output field")
    return out


def _nonfinite(_):
    raise ValueError("invalid nonfinite number")


def _object(item, fields, label):
    if type(item) is not dict or item.keys() != fields:
        raise ValueError(f"invalid {label} fields")


def _vector(values, n):
    if type(values) not in (tuple, list) or len(values) != n or not all(map(_number, values)):
        raise ValueError("invalid finite vector")


def _covariance(values):
    if type(values) not in (list, tuple) or len(values) != _SIZE:
        raise ValueError("invalid observation covariance dimension")
    for row in values:
        _vector(row, _SIZE)
    p = np.asarray(values, dtype=float)
    scale = float(np.max(np.abs(p)))
    if scale == 0:
        raise ValueError("singular observation covariance")
    p = p / scale
    if np.max(np.abs(p - p.T)) > 2 * _SIZE * np.finfo(float).eps:
        raise ValueError("asymmetric observation covariance")
    try:
        np.linalg.cholesky((p + p.T) * .5)
    except np.linalg.LinAlgError as error:
        raise ValueError("nonpositive observation covariance") from error


def _validate(record):
    _object(record, {"format", "frame_id", "clock", "epoch", "sequence", "estimate_ns", "arrival_ns",
                     "publication_ns", "latency_ns", "hardware_exposure_ns", "telemetry",
                     "tracking", "pose", "raw_observations"}, "pose output")
    if (record["format"] != "aerospatial.passive-pose" or record["clock"] not in _CLOCK_DOMAINS
            or not _ident(record["frame_id"]) or record["hardware_exposure_ns"] is not None):
        raise ValueError("invalid frame or timestamp provenance")
    for label in ("epoch", "sequence"):
        _ns(record[label], zero=True)
    arrival = _ns(record["arrival_ns"])
    publication = _ns(record["publication_ns"])
    if publication - arrival != _ns(record["latency_ns"], zero=True):
        raise ValueError("inconsistent output latency")
    tracking = record["tracking"]
    _object(tracking, {"state", "reason", "fusion_quality", "quality"}, "tracking")
    if (not _ident(tracking["state"]) or not _ident(tracking["reason"]) or
            tracking["fusion_quality"] not in (None, "degraded", "bounded")):
        raise ValueError("invalid tracking state")
    quality = tracking["quality"]
    if type(quality) is not dict or quality.keys() - _METRICS:
        raise ValueError("invalid tracking metric")
    for name, value in quality.items():
        if value is None:
            continue
        if (not _number(value) or value < 0 or (name in _COUNTS and type(value) is not int) or
                (name in _RATIO and value > 1)):
            raise ValueError("invalid tracking metric")
    if ("inliers" in quality and quality["inliers"] is not None and
            quality.get("candidate_tracks") is not None and quality["inliers"] > quality["candidate_tracks"]):
        raise ValueError("inliers exceed candidate support")
    pose = record["pose"]
    if tracking["state"] in _SUPPRESSED:
        if pose is not None or record["estimate_ns"] is not None or tracking["fusion_quality"] is not None:
            raise ValueError("unusable state must not publish a pose")
    else:
        if _ns(record["estimate_ns"]) != arrival or tracking["fusion_quality"] is None:
            raise ValueError("invalid estimate receipt time")
        _object(pose, {"position_m", "velocity_mps", "heading_rad", "covariance_order", "covariance"}, "pose")
        _vector(pose["position_m"], 3)
        _vector(pose["velocity_mps"], 3)
        if (not _number(pose["heading_rad"]) or abs(pose["heading_rad"]) > math.pi or
                tuple(pose["covariance_order"]) != _COMPONENTS):
            raise ValueError("invalid orientation or covariance units")
        _covariance(pose["covariance"])
    t = record["telemetry"]
    if t is not None:
        _observation_clock(t, {"horizontal", "altitude", "heading", "velocity"}, arrival, publication)
    raw = record["raw_observations"]
    if type(raw) is not dict or raw.keys() - _RAW_SOURCES.keys():
        raise ValueError("invalid raw output source identity")
    for source, stamp in raw.items():
        _observation_clock(stamp, _RAW_SOURCES[source].keys(), arrival, publication)


def _observation_clock(t, channels, arrival, publication):
    _object(t, {"arrival_ns", "effective_ns", "sequence", "freshness", "time_basis"}, "observation")
    t_arrival = _ns(t["arrival_ns"])
    _ns(t["sequence"], zero=True)
    if t_arrival > publication:
        raise ValueError("invalid observation clock relationship")
    expected = "unavailable" if t_arrival > arrival else "stale" if arrival - t_arrival > MAX_AGE_NS else "fresh"
    if t["freshness"] != expected:
        raise ValueError("invalid observation receipt freshness")
    times, bases = t["effective_ns"], t["time_basis"]
    if (type(times) is not dict or not times or times.keys() - channels or
            any(_ns(stamp) > t_arrival for stamp in times.values()) or type(bases) is not dict or
            bases.keys() != times.keys() or
            any(basis not in ("modeled-on-host-clock", "host-mapped-sensor-time") for basis in bases.values())):
        raise ValueError("invalid observation measurement times")


def _canonical(record):
    packet = json.dumps(record, ensure_ascii=True, allow_nan=False,
                        separators=(",", ":"), sort_keys=True).encode("ascii")
    if len(packet) > MAX_LINE:
        raise ValueError("pose output exceeds the bus record budget")
    return packet


@dataclass(frozen=True, init=False)
class PoseOutput:
    """An immutable, validated JSON pose or diagnostic event."""

    _data: bytes

    def __init__(self, record):
        _validate(record)
        object.__setattr__(self, "_data", _canonical(record))

    def record(self):
        return json.loads(self._data)

    def to_bytes(self):
        return self._data

    @classmethod
    def from_bytes(cls, payload):
        if type(payload) is not bytes or not 0 < len(payload) <= MAX_LINE:
            raise ValueError("invalid pose output length")
        try:
            return cls(json.loads(payload.decode("ascii"), object_pairs_hook=_unique, parse_constant=_nonfinite))
        except (UnicodeError, RecursionError, TypeError, OverflowError) as error:
            raise ValueError("malformed pose output") from error


class PassiveOutputSession:
    """Single-producer pull stream. All supplied clocks share one host domain.

    The engine is operated through this session, with mount observations
    enrolled by the caller. Overflow refuses the frame or disconnect before
    invoking the engine; the reader drains records without blocking.
    """

    def __init__(self, engine, *, frame_id, clock=monotonic_ns, capacity=CAPACITY,
                 clock_domain="host-monotonic"):
        if (not isinstance(engine, PassiveCameraEngine) or not _ident(frame_id) or
                clock_domain not in _CLOCK_DOMAINS or not callable(clock) or type(capacity) is not int or not 1 <= capacity <= CAPACITY):
            raise ValueError("invalid passive output configuration")
        self._engine = engine
        self._frame_id = frame_id
        self._clock = clock
        self._clock_domain = clock_domain
        self._capacity = capacity
        self._queue = deque()
        self._queue_lock = Lock()
        self._sequence = 0
        self._publication = None
        self._telemetry = None
        self._raw = {}

    def drain(self):
        with self._queue_lock:
            items = tuple(self._queue)
            self._queue.clear()
            return items

    @staticmethod
    def _observation_receipt(value, accepted, fields=None):
        return dict(arrival_ns=str(value.receipt_ns), sequence=str(value.sequence),
                    effective_ns={k: str(v) for k, v in accepted.channel_time_ns},
                    time_basis={k: "host-mapped-sensor-time"
                                if fields and getattr(value, fields[k], None) is not None
                                else "modeled-on-host-clock" for k, _ in accepted.channel_time_ns})

    def telemetry(self, value, now_ns):
        accepted = self._engine.telemetry(value, now_ns)
        if accepted.used:
            self._telemetry = self._observation_receipt(value, accepted)
        return accepted

    def raw_observation(self, value, now_ns, *, deadline_ns=None):
        """Pass optional generic inputs through the same estimator and output clock."""
        from aerospatial_tools.HostIO.raw_measurements import measurement_kind
        accepted = self._engine.fusion.observe_raw(value, now_ns, deadline_ns=deadline_ns)
        if accepted.used:
            kind = measurement_kind(value)
            self._raw[kind] = self._observation_receipt(value, accepted, _RAW_SOURCES[kind])
        return accepted

    def _now(self, arrival_ns):
        now = self._clock()
        if (not _clock(arrival_ns) or not _clock(now) or now < arrival_ns or
                (self._publication is not None and now < self._publication)):
            raise ValueError("invalid publication clock")
        return now

    def _preflight(self, arrival_ns):
        with self._queue_lock:
            if len(self._queue) >= self._capacity or self._sequence >= 2**63:
                raise BufferError("pose output backpressure")
        self._now(arrival_ns)

    def _commit(self, arrival_ns, state, reason, quality, pose):
        now = self._now(arrival_ns)
        def at_frame(source):
            if source is not None:
                stamp = int(source["arrival_ns"])
                if stamp <= arrival_ns:
                    freshness = "stale" if arrival_ns - stamp > MAX_AGE_NS else "fresh"
                    return dict(source, freshness=freshness)
            return None
        telemetry = at_frame(self._telemetry)
        raw = {kind: event for kind, source in self._raw.items() if (event := at_frame(source)) is not None}
        record = dict(format="aerospatial.passive-pose", frame_id=self._frame_id,
                      clock=self._clock_domain, epoch=str(self._engine.fusion.source_epoch),
                      sequence=str(self._sequence), arrival_ns=str(arrival_ns), publication_ns=str(now),
                      latency_ns=str(now - arrival_ns), hardware_exposure_ns=None,
                      estimate_ns=None if pose is None else str(pose.time_ns), telemetry=telemetry, raw_observations=raw,
                      tracking=dict(state=state, reason=reason, quality=quality,
                                    fusion_quality=None if pose is None else pose.quality),
                      pose=None if pose is None else dict(position_m=pose.position_m,
                          velocity_mps=pose.velocity_mps, heading_rad=pose.heading_rad,
                          covariance_order=_COMPONENTS, covariance=pose.covariance))
        event = PoseOutput(record)
        self._sequence += 1
        self._publication = now
        with self._queue_lock:
            self._queue.append(event)
        return event

    def frame_with_result(self, image, arrival_ns, **kwargs):
        """Process one frame exactly once, returning the legacy and opt-in views."""
        self._preflight(arrival_ns)
        result = self._engine.frame(image, arrival_ns, **kwargs)
        visual = result.visual_quality or {}
        reason = visual.get("reason", result.visual) if result.visual == visual.get("status") else result.visual
        metrics = {name: visual[name] for name in _METRICS if name in visual}
        pose = None if result.visual in _SUPPRESSED else result.fusion
        return result, self._commit(arrival_ns, result.visual, reason, metrics, pose)

    def frame(self, image, arrival_ns, **kwargs):
        return self.frame_with_result(image, arrival_ns, **kwargs)[1]

    def disconnect(self, epoch, arrival_ns):
        self._preflight(arrival_ns)
        self._engine.disconnect(epoch, arrival_ns)
        self._telemetry = None
        self._raw.clear()
        return self._commit(arrival_ns, "disconnected", "source-epoch-changed", {}, None)
