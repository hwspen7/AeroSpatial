"""Operator-enrolled host snapshots; no request supplies a filesystem path."""
import json
import os
from pathlib import Path
import re
import stat
import time

if __package__:
    from .diagnostic_history import DiagnosticHistory
else:
    from diagnostic_history import DiagnosticHistory

SCHEMA = "aerospatial.host-diagnostics/1"
COUNTERS = ("decoded_frames", "callback_failures", "thermal_level")
REQUIRED = {"schema", "generation", "sequence", "observed_unix_ms", "connected", *COUNTERS}
MAX_BYTES = 4 << 20
MAX_INT = 2**53 - 1
SOURCE = re.compile(r"[a-z][a-z0-9-]{0,31}\Z")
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


def map_scene(scene):
    if (type(scene) is not dict or set(scene) != {"schema", "frame", "points", "trajectory"}
            or not integer(scene["schema"], 1, 1) or scene["frame"] != "first-sensor-meters"):
        raise ValueError("invalid scene schema")
    points, poses = scene["points"], scene["trajectory"]
    if type(points) is not list or not 1 <= len(points) <= 100_000 or type(poses) is not list or not 1 <= len(poses) <= 10_000:
        raise ValueError("invalid scene limits")

    def vector(value):
        return (type(value) is list and len(value) == 3
                and all(type(x) in (int, float) and -1e7 <= x <= 1e7 for x in value))

    def stamp(value):
        if type(value) is not str or not STAMP.fullmatch(value):
            raise ValueError("invalid scene timestamp")
        return int(value)

    clean_points, clean_poses, ids = [], [], set()
    for p in points:
        if (type(p) is not dict or set(p) - {"xyz", "first", "last", "hits", "id", "label"}
                or not {"xyz", "first", "last", "hits", "id"} <= set(p)
                or not vector(p["xyz"]) or not integer(p["hits"], 1)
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
                or not vector(p["xyz"]) or stamp(p["time"]) <= previous
                or type(p["rms"]) not in (int, float) or not 0 <= p["rms"] <= 1e7
                or not all(integer(p[k]) for k in ("inliers", "rejected", "added"))):
            raise ValueError("invalid scene pose")
        previous = stamp(p["time"])
        clean_poses.append(p)
    return dict(schema=1, frame="first-sensor-meters", points=clean_points, trajectory=clean_poses)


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
    def __init__(self, sources=()):
        rows = [(name, Path(path)) for name, path in sources]
        if (len(rows) > 16 or len(set(name for name, _ in rows)) != len(rows)
                or not all(SOURCE.fullmatch(name) for name, _ in rows)
                or len(set(path.resolve() for _, path in rows)) != len(rows)):
            raise ValueError("invalid or duplicate host source enrollment")
        self.paths = dict(rows)
        self.frontiers = {}
        self.timelines = {name: DiagnosticHistory() for name in self.paths}

    def get(self, source, stale_after):
        path = self.paths.get(source)
        if path is None:
            return None, None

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
        elapsed = time.time_ns() // 1_000_000 - stamp
        if elapsed < 0:
            return result("invalid")
        generation, seq = record["generation"], record["sequence"]
        # Store only the per-source frontier and a compact content fingerprint.
        from hashlib import sha256
        fingerprint = sha256(data).digest()
        old = self.frontiers.get(source)
        if old is not None and (
            (generation, seq) < old[:2]
            or ((generation, seq) == old[:2] and fingerprint != old[3])
            or ((generation, seq) > old[:2] and stamp <= old[2])
        ):
            return result("replayed")
        if old is not None and generation == old[0] and seq > old[1] and stamp - old[2] < 5:
            return result("rate-limited")
        if elapsed > 1000 * stale_after:
            return result("stale")
        self.frontiers[source] = generation, seq, stamp, fingerprint
        connected = record["connected"]
        return result("current" if connected else "disconnected", scene if connected else None,
                      identity={"stream": generation, "sequence": seq},
                      **{key: record[key] for key in COUNTERS})

    def snapshot(self, stale_after):
        return [dict(self.get(source, stale_after)[0], history=self.timelines[source].snapshot())
                for source in self.paths]
