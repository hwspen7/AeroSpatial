"""Bounded observation history with optional owner-declared map clock binding."""
from collections import deque
from dataclasses import dataclass
import json
import os
import re
import stat
import time

# Retain at most 64 seconds of distinct observations at the live view's
# existing four-poll-per-second nominal cadence. Duplicates do not consume slots.
HISTORY_LIMIT = 256
_ACCEPTED = {"current", "disconnected", "simulation"}
_STATES = _ACCEPTED | {"unavailable", "waiting", "partial", "invalid", "stale",
                       "replayed", "rotation-required", "rate-limited"}
_COUNTERS = ("decoded_frames", "callback_failures", "thermal_level")
_STREAM = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\Z")
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")
_TICK = re.compile(r"[1-9][0-9]{0,18}\Z")
_MAX_JS = (1 << 53) - 1


def _tick(value):
    if type(value) is not str or _TICK.fullmatch(value) is None or int(value) >= 1 << 63:
        raise ValueError("invalid clock timestamp")
    return int(value)


@dataclass(frozen=True)
class ClockBinding:
    stream: str
    digest: str
    anchors: tuple

    def __post_init__(self):
        (a, x), (b, y) = self.anchors
        if (type(self.stream) is not str or _STREAM.fullmatch(self.stream) is None
                or type(self.digest) is not str or _DIGEST.fullmatch(self.digest) is None
                or any(type(v) is not int for v in (a, b, x, y))
                or not 0 < a < b < 1 << 63 or not 0 < x < y < 1 << 63):
            raise ValueError("clock binding requires two increasing pairs and a map digest")

    def map_time(self, stream, uptime):
        if stream != self.stream:
            return None
        try:
            value = _tick(uptime)
        except ValueError:
            return None
        (a, x), (b, y) = self.anchors
        if not a <= value <= b:
            return None
        return x + ((value - a) * (y - x) + (b - a)//2) // (b - a)


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate clock binding field")
    return result


def read_clock_binding(path):
    """Fail closed on mutable, oversized, malformed or non-owner clock configuration."""
    if path is None:
        return None
    try:
        advertised = os.stat(path, follow_symlinks=False)
        if not stat.S_ISREG(advertised.st_mode):
            return None
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
        with os.fdopen(fd, "rb") as source:
            actual = os.fstat(source.fileno())
            identity = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_mode)
            if (identity(advertised) != identity(actual) or actual.st_nlink != 1
                    or not 0 < actual.st_size <= 1024
                    or os.name == "posix" and (actual.st_uid != os.geteuid() or actual.st_mode & 0o077)):
                return None
            data = source.read(1025)
            if len(data) != actual.st_size or identity(os.stat(path, follow_symlinks=False)) != identity(actual):
                return None
        result = json.loads(data, object_pairs_hook=_unique)
        if type(result) is not dict or set(result) != {"stream", "map_sha256", "anchors"}:
            return None
        points = result["anchors"]
        if (type(points) is not list or len(points) != 2
                or any(type(pair) is not list or len(pair) != 2 for pair in points)):
            return None
        return ClockBinding(result["stream"], result["map_sha256"],
                            tuple(tuple(_tick(x) for x in pair) for pair in points))
    except (OSError, ValueError, RecursionError):
        return None


class DiagnosticHistory:
    """Keep only allowlisted counters and a map-relative association, never raw log fields."""

    def __init__(self):
        self._entries = deque(maxlen=HISTORY_LIMIT)
        self._frontier = None
        self._binding = None

    def observe(self, public, raw, *, clock=None):
        self._binding = clock
        state = public.get("state")
        state = state if type(state) is str and state in _STATES else "invalid"
        fields = {"state": state}
        key = (state,)
        if state in _ACCEPTED and isinstance(raw, dict):
            candidate = raw.get("stream"), raw.get("sequence")
            # An accepted repeated packet can follow a stale/invalid transition.
            # Record recovery, but don't give a poll-specific event a fake position.
            key += candidate
            for item in _COUNTERS:
                value = public.get(item)
                maximum = 3 if item == "thermal_level" else _MAX_JS
                if type(value) is int and 0 <= value <= maximum:
                    fields[item] = value
            mapped = clock.map_time(raw.get("stream"), raw.get("device_uptime_ns")) if clock else None
            if mapped is not None:
                fields["map"] = {"sha256": clock.digest, "time": str(mapped)}
        if key != self._frontier:
            self._frontier = key
            self._entries.append((time.monotonic_ns(), fields, clock))

    def snapshot(self):
        now = time.monotonic_ns()
        result = []
        for started, public, clock in self._entries:
            row = {key: value for key, value in public.items() if key != "map"}
            row["age_ms"] = min(_MAX_JS, max(0, (now - started)//1_000_000))
            if "map" in public and self._binding == clock:
                row["map"] = dict(public["map"])
            result.append(row)
        return result
