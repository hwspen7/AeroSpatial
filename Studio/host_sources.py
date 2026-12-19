"""Operator-enrolled host snapshots; no request supplies a filesystem path."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
from threading import RLock
import time

if __package__:
    from .diagnostic_history import DiagnosticHistory
    from .Sources.host_frontier import FrontierFile
else:
    from diagnostic_history import DiagnosticHistory
    from Sources.host_frontier import FrontierFile

SCHEMA = "aerospatial.host-diagnostics/1"
COUNTERS = ("decoded_frames", "callback_failures", "thermal_level")
REQUIRED = {"schema", "generation", "sequence", "observed_unix_ms", "connected", *COUNTERS}
MAX_BYTES = 4 << 20
MAX_INT = 2**53 - 1
SOURCE = re.compile(r"[a-z][a-z0-9-]{0,31}\Z")
HOST_FRAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z")
UNITS = {"m": 1, "cm": .01, "mm": .001}
EPSILON = 1e-6

STAMP = re.compile(r"[1-9][0-9]{0,18}\Z")


def integer(value, minimum=0, maximum=MAX_INT):
    return type(value) is int and minimum <= value <= maximum


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate field")
        result[key] = value
    return result


def vector(value, bound=1e7):
    return (type(value) is list and len(value) == 3
            and all(type(x) in (int, float) and -bound <= x <= bound for x in value))


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def host_transform(declaration):
    if (type(declaration) is not dict
            or set(declaration) != {"source_frame", "target_frame", "unit", "rotation", "translation_m"}
            or not all(type(declaration[k]) is str and HOST_FRAME.fullmatch(declaration[k])
                       for k in ("source_frame", "target_frame"))
            or declaration["source_frame"] == declaration["target_frame"]
            or type(declaration["unit"]) is not str or declaration["unit"] not in UNITS):
        raise ValueError("invalid host coordinate declaration")
    rotation, translation = declaration["rotation"], declaration["translation_m"]
    if (not vector(translation) or type(rotation) is not list or len(rotation) != 3
            or not all(vector(row, 1 + EPSILON) for row in rotation)):
        raise ValueError("invalid host rigid transform")
    for i, a in enumerate(rotation):
        for j, b in enumerate(rotation):
            if abs(dot(a, b) - (i == j)) > EPSILON:
                raise ValueError("host rotation must be orthonormal")
    a, b, c = rotation
    cross = [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]
    if abs(dot(cross, c) - 1) > EPSILON:
        raise ValueError("host rotation must preserve handedness")
    scale = UNITS[declaration["unit"]]
    return lambda xyz: [origin + dot(row, xyz)*scale for row, origin in zip(rotation, translation)], scale


def map_scene(scene):
    fields = {"schema", "frame", "points", "trajectory"}
    if (type(scene) is not dict or not fields <= set(scene) or not integer(scene["schema"], 1, 1)
            or scene["frame"] not in ("first-sensor-meters", "host-coordinates")):
        raise ValueError("invalid scene schema")
    host = scene["frame"] == "host-coordinates"
    if set(scene) != (fields | {"coordinates"} if host else fields):
        raise ValueError("invalid scene schema")
    position, scale = host_transform(scene["coordinates"]) if host else (lambda xyz: xyz, 1)
    points, poses = scene["points"], scene["trajectory"]
    if type(points) is not list or not 1 <= len(points) <= 100_000 or type(poses) is not list or not 1 <= len(poses) <= 10_000:
        raise ValueError("invalid scene limits")

    def valid_position(xyz):
        return vector(xyz) and vector(position(xyz))

    def stamp(value):
        if type(value) is not str or not STAMP.fullmatch(value):
            raise ValueError("invalid scene timestamp")
        return int(value)

    clean_points, clean_poses, ids = [], [], set()
    for p in points:
        if (type(p) is not dict or set(p) - {"xyz", "first", "last", "hits", "id", "label"}
                or not {"xyz", "first", "last", "hits", "id"} <= set(p)
                or not valid_position(p["xyz"]) or not integer(p["hits"], 1)
                or stamp(p["last"]) < stamp(p["first"])
                or type(p["id"]) is not str or not 1 <= len(p["id"]) <= 128 or p["id"] in ids):
            raise ValueError("invalid scene landmark")
        ids.add(p["id"])
        # IDs and labels can contain host private identifiers. Replace/omit.
        clean_points.append(dict(xyz=p["xyz"], first=p["first"], last=p["last"],
                                 hits=p["hits"], id=str(len(clean_points) + 1)))
    previous = 0
    for p in poses:
        if (type(p) is not dict or set(p) != {"xyz", "time", "rms", "inliers", "rejected", "added"}
                or not valid_position(p["xyz"]) or stamp(p["time"]) <= previous
                or type(p["rms"]) not in (int, float) or not 0 <= p["rms"] <= 1e7 / scale
                or not all(integer(p[k]) for k in ("inliers", "rejected", "added"))):
            raise ValueError("invalid scene pose")
        previous = stamp(p["time"])
        clean_poses.append(p)
    result = dict(schema=1, frame=scene["frame"], points=clean_points, trajectory=clean_poses)
    if host:
        # Send the checked public declaration and source coordinates once; the same
        # importer used for local files normalizes the display/exported view.
        result["coordinates"] = scene["coordinates"]
    return result


def read(path):
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or (os.name == "posix" and
            (before.st_uid != os.geteuid() or before.st_mode & 0o077)):
        raise PermissionError("snapshot must be private")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(fd, "rb") as stream:
        checked = os.fstat(stream.fileno())
        if ((before.st_dev, before.st_ino) != (checked.st_dev, checked.st_ino)
                or checked.st_nlink != 1 or not stat.S_ISREG(checked.st_mode)
                or (os.name == "posix" and (checked.st_uid != os.geteuid() or checked.st_mode & 0o077))):
            raise PermissionError("snapshot replaced during open")
        if not 1 <= checked.st_size <= MAX_BYTES:
            raise ValueError("snapshot capacity")
        data = stream.read(MAX_BYTES + 1)
        after = os.fstat(stream.fileno())
        if len(data) != checked.st_size or after.st_mtime_ns != checked.st_mtime_ns:
            raise ValueError("snapshot changed during read")
    return data


class HostSources:
    @staticmethod
    def initialize_frontier(source, snapshot, state):
        snapshot = Path(snapshot)
        frontier = FrontierFile(state, source, snapshot)
        if not SOURCE.fullmatch(source) or frontier.parent / frontier.name == snapshot.resolve():
            raise ValueError("invalid durable host frontier enrollment")
        with frontier.locked() as fd:
            frontier.write(fd, None, initialize=True)

    def __init__(self, sources=(), *, frontier_paths=()):
        rows = [(name, Path(path)) for name, path in sources]
        snapshots = {path.resolve() for _, path in rows}
        if (len(rows) > 16 or len(set(name for name, _ in rows)) != len(rows)
                or not all(SOURCE.fullmatch(name) for name, _ in rows)
                or len(snapshots) != len(rows)):
            raise ValueError("invalid or duplicate host source enrollment")
        self.paths = dict(rows)
        self.durable = {}
        used = set(snapshots)
        for source, state in frontier_paths:
            if source not in self.paths or source in self.durable:
                raise ValueError("invalid or duplicate durable frontier enrollment")
            frontier = FrontierFile(state, source, self.paths[source])
            canonical = frontier.parent / frontier.name
            if canonical in used:
                raise ValueError("durable state files must be separate")
            used.add(canonical)
            self.durable[source] = frontier
        self.frontiers = {}
        self.locks = {name: RLock() for name in self.paths}
        self.timelines = {name: DiagnosticHistory() for name in self.paths}

    def get(self, source, stale_after):
        path = self.paths.get(source)
        if path is None:
            return None, None
        with self.locks[source]:
            return self._get(source, path, stale_after)

    def _get(self, source, path, stale_after):
        def result(state, scene=None, *, identity=None, **info):
            summary = dict(source=source, state=state, map_available=scene is not None, **info)
            self.timelines[source].observe(summary, identity)
            return summary, scene

        try:
            data = read(path)
            record = json.loads(data, object_pairs_hook=unique)
            if (type(record) is not dict or not REQUIRED <= set(record) <= REQUIRED | {"map"}
                    or record["schema"] != SCHEMA or type(record["connected"]) is not bool
                    or not all(integer(record[k], 1) for k in ("generation", "sequence", "observed_unix_ms"))
                    or not all(integer(record[k]) for k in COUNTERS)
                    or record["thermal_level"] > 3):
                return result("invalid")
            scene = map_scene(record["map"]) if "map" in record else None
        except OSError:
            return result("unavailable")
        except (ValueError, RecursionError):
            return result("invalid")
        stamp = record["observed_unix_ms"]
        if stamp > time.time_ns() // 1_000_000:
            return result("invalid")
        generation, seq = record["generation"], record["sequence"]
        # Both comparison and durable publication happen under the same source lock.
        observation = generation, seq, stamp, sha256(data).digest()
        def evaluate(old):
            if old is not None and (
                (generation, seq) < old[:2]
                or ((generation, seq) == old[:2] and observation[3] != old[3])
                or ((generation, seq) > old[:2] and stamp <= old[2])
            ):
                return "replayed"
            if old is not None and generation == old[0] and seq > old[1] and stamp - old[2] < 5:
                return "rate-limited"
            elapsed = time.time_ns() // 1_000_000 - stamp
            if elapsed < 0:
                return "invalid"
            if elapsed > 1000 * stale_after:
                return "stale"
            return None

        durable = self.durable.get(source)
        try:
            if durable is None:
                state = evaluate(self.frontiers.get(source))
                if state is None:
                    self.frontiers[source] = observation
            else:
                with durable.locked() as fd:
                    old = durable.read(fd)
                    state = evaluate(old)
                    if state is None and observation != old:
                        durable.write(fd, observation)
        except (OSError, ValueError, RecursionError):
            return result("unavailable")
        if state is not None:
            return result(state)
        connected = record["connected"]
        return result("current" if connected else "disconnected", scene if connected else None,
                      identity={"stream": generation, "sequence": seq},
                      **{key: record[key] for key in COUNTERS})

    def snapshot(self, stale_after):
        return [dict(self.get(source, stale_after)[0], history=self.timelines[source].snapshot())
                for source in self.paths]
