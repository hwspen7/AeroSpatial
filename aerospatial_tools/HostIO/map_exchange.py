"""Strict portable metric map export from one committed reconstruction revision."""
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import stat
import tempfile
from time import monotonic_ns

import numpy as np
from scipy.spatial.transform import Rotation

from aerospatial_tools.Tracking.global_loop import GlobalLoopMap
from aerospatial_tools.visual_inertial import _transform

MAX_MAP_FRAMES = 1000
MAX_MAP_LANDMARKS = 20000
MAX_MAP_BYTES = (MAX_MAP_FRAMES + MAX_MAP_LANDMARKS) * 2048 + 4096


def _fields(value, fields):
    if type(value) is not dict or value.keys() != fields:
        raise ValueError("invalid metric map fields")


def _identity(value, limit=128):
    if type(value) is not str or not 0 < len(value) <= limit or not value.isprintable():
        raise ValueError("invalid metric map identity")


def _decimal(value):
    if (type(value) is not str or not 1 <= len(value) <= 19 or
            not value.isascii() or not value.isdigit() or value != str(int(value)) or int(value) >= 2**63):
        raise ValueError("invalid metric map generation")


def _finite(value):
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False


def _vector(value):
    if type(value) not in (tuple, list) or len(value) != 3 or not all(_finite(x) for x in value):
        raise ValueError("invalid metric map vector")
    return value


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate metric map field")
    return result


def _nonfinite(_):
    raise ValueError("nonfinite metric map number")


def _canonical(record):
    return json.dumps(record, sort_keys=True, ensure_ascii=True,
                      separators=(",", ":"), allow_nan=False).encode("ascii")


def _matrix(value):
    try:
        rows = value.tolist() if isinstance(value, np.ndarray) else value
        if (type(rows) not in (tuple, list) or len(rows) != 4 or
                any(type(row) not in (tuple, list) or len(row) != 4 or
                    not all(_finite(x) for x in row) for row in rows)):
            raise ValueError("invalid rigid map matrix elements")
        return _transform(rows)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError("invalid rigid map-to-site transform") from exc


def _deadline(deadline_ns):
    if deadline_ns is not None:
        if type(deadline_ns) is not int or not 0 <= deadline_ns < 2**63:
            raise ValueError("invalid metric map deadline")
        if monotonic_ns() >= deadline_ns:
            raise TimeoutError("metric map export deadline exceeded")


def _survey(value, coordinates):
    _fields(value, {"site", "map_frame_id", "site_from_map", "training_controls",
                    "holdout_controls", "training_rmse_m", "training_max_m",
                    "holdout_rmse_m", "holdout_max_m", "tolerance_m"})
    meta = value["site"]
    _fields(meta, {"frame_id", "horizontal_datum", "axes", "unit", "origin"})
    if (value["map_frame_id"] != coordinates["source_frame_id"]
            or meta["frame_id"] != coordinates["frame_id"]
            or meta["horizontal_datum"] != "WGS84" or meta["unit"] != "m"
            or tuple(meta["axes"]) != ("east", "north", "up")
            or not np.array_equal(_matrix(value["site_from_map"]), _matrix(coordinates["site_from_map"]))):
        raise ValueError("map survey alignment identifies a different frame or transform")
    origin = meta["origin"]
    _fields(origin, {"latitude_deg", "longitude_deg", "ellipsoidal_height_m", "reported_height_m",
                     "vertical_datum", "vertical_reference", "geoid_undulation_m"})
    for name in ("latitude_deg", "longitude_deg", "ellipsoidal_height_m", "reported_height_m"):
        if not _finite(origin[name]):
            raise ValueError("invalid map survey origin")
    if abs(origin["latitude_deg"]) > 90 or abs(origin["longitude_deg"]) > 180:
        raise ValueError("invalid map survey origin")
    from aerospatial_tools.HostIO.site_geodesy import GeodeticPoint, _MAX_CONTROLS, _SURVEY_ERROR_LIMIT_M
    point = GeodeticPoint(origin["latitude_deg"], origin["longitude_deg"], origin["reported_height_m"],
                          vertical_datum=origin["vertical_datum"], vertical_reference=origin["vertical_reference"],
                          geoid_undulation_m=origin["geoid_undulation_m"])
    if not math.isclose(point.ellipsoidal_height_m, origin["ellipsoidal_height_m"], rel_tol=0.,
                        abs_tol=math.ulp(point.ellipsoidal_height_m)):
        raise ValueError("inconsistent survey height datum")
    if origin["vertical_reference"] is not None:
        _identity(origin["vertical_reference"])
    if origin["geoid_undulation_m"] is not None and not _finite(origin["geoid_undulation_m"]):
        raise ValueError("invalid map geoid metadata")
    tolerance = value["tolerance_m"]
    if not _finite(tolerance) or not 0 < tolerance <= _SURVEY_ERROR_LIMIT_M:
        raise ValueError("invalid map survey tolerance")
    for group, minimum in (("training", 3), ("holdout", 3)):
        count = value[group + "_controls"]
        rmse, error = value[group + "_rmse_m"], value[group + "_max_m"]
        if (type(count) is not int or not minimum <= count < 2**63 or
                not _finite(rmse) or not _finite(error) or not 0 <= rmse <= error <= tolerance):
            raise ValueError("invalid map alignment residual")
    if value["training_controls"] + value["holdout_controls"] > _MAX_CONTROLS:
        raise ValueError("map survey control budget exceeded")


def _validate(record):
    _fields(record, {"format", "calibration_id", "revision", "epoch", "coordinates", "trajectory", "landmarks"})
    if record["format"] != "aerospatial.metric-map":
        raise ValueError("unknown metric map format")
    _identity(record["calibration_id"])
    _decimal(record["revision"])
    _decimal(record["epoch"])
    coords = record["coordinates"]
    _fields(coords, {"kind", "unit", "axes", "frame_id", "source_frame_id", "site_from_map", "survey"})
    _identity(coords["frame_id"])
    if coords["unit"] != "m":
        raise ValueError("invalid metric map coordinate unit")
    if coords["kind"] == "site-enu":
        if tuple(coords["axes"]) != ("east", "north", "up"):
            raise ValueError("invalid map axes")
        _identity(coords["source_frame_id"])
        _matrix(coords["site_from_map"])
        if coords["survey"] is not None:
            _survey(coords["survey"], coords)
    elif (coords["kind"] != "local-cartesian" or tuple(coords["axes"]) != ("x", "y", "z")
          or any(coords[k] is not None for k in ("source_frame_id", "site_from_map", "survey"))):
        raise ValueError("invalid map frame provenance")
    trajectory, points = record["trajectory"], record["landmarks"]
    if (type(trajectory) is not dict or type(points) is not dict or
            len(trajectory) > MAX_MAP_FRAMES or len(points) > MAX_MAP_LANDMARKS or (points and not trajectory)):
        raise ValueError("metric map entry budget exceeded")
    for name, pose in trajectory.items():
        _identity(name, 64)
        _fields(pose, {"position_m", "rotation_vector_rad"})
        _vector(pose["position_m"])
        if math.hypot(*_vector(pose["rotation_vector_rad"])) > math.tau:
            raise ValueError("noncanonical map rotation")
    for name, point in points.items():
        _identity(name)
        _vector(point)


def map_snapshot_record(map_store, *, frame_id=None, source_frame_id=None, origin_enu_m=None,
                        site_from_map=None, alignment=None, deadline_ns=None):
    """Project one real snapshot; a transform alone is not surveyed evidence.

    For local maps `frame_id` is required. Surveyed alignment supplies both
    identities and its own calibration receipt. A bare rigid map-to-site
    transform uses explicit identities and does not claim geodetic datum or
    independently measured residuals.
    """
    _deadline(deadline_ns)
    if not isinstance(map_store, GlobalLoopMap):
        raise ValueError("expected a durable metric map")
    if sum(x is not None for x in (origin_enu_m, site_from_map, alignment)) > 1:
        raise ValueError("choose one metric map alignment")
    survey = None
    if alignment is not None:
        from aerospatial_tools.HostIO.site_geodesy import SiteAlignment
        if not isinstance(alignment, SiteAlignment):
            raise ValueError("expected a validated site alignment")
        survey = alignment.metadata()
        if ((frame_id is not None and frame_id != alignment.site.frame_id)
                or (source_frame_id is not None and source_frame_id != alignment.map_frame_id)):
            raise ValueError("site alignment cannot be relabelled")
        frame_id, source_frame_id = alignment.site.frame_id, alignment.map_frame_id
        site_from_map = alignment.site_from_map
    _identity(frame_id)
    if origin_enu_m is not None:
        site_from_map = np.eye(4)
        site_from_map[:3, 3] = _vector(origin_enu_m)
    if site_from_map is not None:
        _identity(source_frame_id)
        transform = _matrix(site_from_map)
        r = Rotation.from_matrix(transform[:3, :3])
        offset = transform[:3, 3]
        coords = dict(kind="site-enu", unit="m", axes=["east", "north", "up"],
                      frame_id=frame_id, source_frame_id=source_frame_id,
                      site_from_map=transform.tolist(), survey=survey)
    else:
        if source_frame_id is not None:
            raise ValueError("source frame needs a supplied alignment")
        r = None
        coords = dict(kind="local-cartesian", unit="m", axes=["x", "y", "z"],
                      frame_id=frame_id, source_frame_id=None, site_from_map=None, survey=None)
    snapshot = map_store.snapshot()
    _deadline(deadline_ns)
    poses, points = {}, {}
    for key, (t, orientation) in snapshot["trajectory"].items():
        _deadline(deadline_ns)
        if r is not None:
            t = transform[:3, :3] @ t + offset
            orientation = (r * Rotation.from_rotvec(orientation)).as_rotvec()
        poses[key] = dict(position_m=list(map(float, t)), rotation_vector_rad=list(map(float, orientation)))
    for key, xyz in snapshot["landmarks"].items():
        _deadline(deadline_ns)
        points[key] = list(map(float, xyz if r is None else transform[:3, :3] @ xyz + offset))
    record = dict(format="aerospatial.metric-map", calibration_id=map_store.calibration_id,
                  revision=str(snapshot["revision"]), epoch=str(snapshot["epoch"]),
                  coordinates=coords, trajectory=poses, landmarks=points)
    _validate(record)
    return json.loads(_canonical(record))


def export_metric_map(map_store, path, *, frame_id=None, source_frame_id=None,
                      origin_enu_m=None, site_from_map=None, alignment=None, deadline_ns=None):
    """Atomically publish a new validated map file without overwriting anything."""
    record = map_snapshot_record(map_store, frame_id=frame_id, source_frame_id=source_frame_id,
                                 origin_enu_m=origin_enu_m, site_from_map=site_from_map,
                                 alignment=alignment, deadline_ns=deadline_ns)
    encoded = _canonical({"payload": record, "sha256": sha256(_canonical(record)).hexdigest()}) + b"\n"
    if len(encoded) > MAX_MAP_BYTES:
        raise ValueError("metric map byte budget exceeded")
    path = Path(path)
    _deadline(deadline_ns)
    with tempfile.NamedTemporaryFile(mode="wb", dir=path.parent, delete=False) as f:
        name = Path(f.name)
        try:
            f.write(encoded)
            f.flush()
            os.fsync(f.fileno())
            f.close()
            _deadline(deadline_ns)
            os.link(name, path)
        finally:
            if not f.closed:
                f.close()
            name.unlink(missing_ok=True)
    return record


def load_metric_map(path, *, deadline_ns=None):
    """Read and validate bounded JSON, generation metadata and corruption digest."""
    path = Path(path)
    _deadline(deadline_ns)
    if path.is_symlink():
        raise ValueError("symlink is not a metric map")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(fd, "rb") as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_MAP_BYTES:
            raise ValueError("invalid metric map file or byte budget")
        data = source.read(MAX_MAP_BYTES + 1)
    _deadline(deadline_ns)
    if not 0 < len(data) <= MAX_MAP_BYTES:
        raise ValueError("invalid metric map byte budget")
    try:
        outer = json.loads(data.decode("ascii"), object_pairs_hook=_unique, parse_constant=_nonfinite)
        _fields(outer, {"payload", "sha256"})
        record = outer["payload"]
        if outer["sha256"] != sha256(_canonical(record)).hexdigest():
            raise ValueError("corrupt metric map payload")
        _validate(record)
    except (UnicodeError, RecursionError, TypeError, OverflowError) as error:
        raise ValueError("malformed metric map") from error
    _deadline(deadline_ns)
    return record
