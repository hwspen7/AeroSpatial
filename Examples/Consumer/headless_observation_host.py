#!/usr/bin/env python3
"""External passive RGB-D/IMU replay host. It requires the installed SDK and wheel."""
from argparse import ArgumentParser
from contextlib import ExitStack
from hashlib import sha256
from io import BytesIO
import json
from math import prod
from pathlib import Path
import re
from sqlite3 import DatabaseError
from tempfile import TemporaryDirectory
import sys
from zipfile import BadZipFile, ZIP_STORED, ZipFile

import numpy as np

from aerospatial_tools.metric_slam import MetricMap
from aerospatial_tools.scene_export import export_scene
from aerospatial_tools.visual_inertial import VisualInertial

MAX_INPUT = 32 * 1024**2
MAX_CAMERAS = 32
MAX_IMUS = 8192
FRAME_KEYS = {"exposure_ns", "uncertainty_ns", "luma", "depth_m"}
INPUT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,47}\Z")


def require(condition, text):
    if not condition:
        raise ValueError(text)


def unique_json_fields(items):
    result = {}
    for key, value in items:
        require(key not in result, "duplicate JSON field")
        result[key] = value
    return result


def finite_vector(value, size):
    result = np.asarray(value, dtype=float)
    require(result.shape == (size,) and np.isfinite(result).all(), "nonfinite or invalid vector")
    return result


def bounded_input(path, n):
    with path.open("rb") as source:
        raw = source.read(n + 1)
    require(0 < len(raw) <= n, "input size outside replay bounds")
    return raw


def read_config(path):
    doc = json.loads(bounded_input(path, 64 * 1024), object_pairs_hook=unique_json_fields)
    require(isinstance(doc, dict) and set(doc) == {"source", "camera_offset_ns", "calibration",
            "intrinsics", "enu_from_body", "body_from_camera", "sessions"}, "invalid host plan")
    require(isinstance(doc["source"], str) and 1 <= len(doc["source"]) <= 100
            and isinstance(doc["calibration"], str) and 1 <= len(doc["calibration"]) <= 100
            and type(doc["camera_offset_ns"]) is int and abs(doc["camera_offset_ns"]) <= 25_000_000,
            "invalid source, calibration or clock offset")
    finite_vector(doc["intrinsics"], 4)
    for key in ("enu_from_body", "body_from_camera"):
        transform = np.asarray(doc[key], dtype=float)
        require(transform.shape == (4, 4) and np.isfinite(transform).all(), "invalid calibration matrix")
    require(isinstance(doc["sessions"], list) and 1 <= len(doc["sessions"]) <= 6, "invalid session list")
    names = set()
    for session in doc["sessions"]:
        require(isinstance(session, dict) and set(session) == {"name", "camera", "imu"},
                "invalid session declaration")
        name = session["name"]
        require(isinstance(name, str) and INPUT_NAME.fullmatch(name) and name not in names,
                "invalid or repeated session name")
        names.add(name)
    return doc


def path_from(base, value):
    require(isinstance(value, str) and "\\" not in value, "invalid input path")
    supplied = Path(value)
    require(not supplied.is_absolute() and ".." not in supplied.parts,
            "capture input must stay inside the plan directory")
    real = (base / supplied).resolve(strict=True)
    require(real.is_file() and real.is_relative_to(base), "capture input escapes plan directory")
    return real


def camera_frames(path):
    data = bounded_input(path, MAX_INPUT)
    with ZipFile(BytesIO(data)) as archives:
        items = archives.infolist()
        require(len(items) == len(FRAME_KEYS) and {item.filename for item in items}
                == {key + ".npy" for key in FRAME_KEYS}
                and all(item.compress_type == ZIP_STORED and not item.flag_bits & 1 for item in items)
                and sum(item.file_size for item in items) <= MAX_INPUT,
                "expected a bounded uncompressed RGB-D capture")
        for member in items:
            # Bound ndarray allocation by its actual payload before NumPy reads it.
            with archives.open(member) as stream:
                version = np.lib.format.read_magic(stream)
                parser = {(1, 0): np.lib.format.read_array_header_1_0,
                          (2, 0): np.lib.format.read_array_header_2_0}.get(version)
                require(parser is not None, "unsupported capture array header")
                shape, _, dtype = parser(stream, max_header_size=4096)
                require(1 <= len(shape) <= 3 and all(0 < n <= 512 for n in shape)
                        and dtype.kind in "iuf" and dtype.itemsize <= 8
                        and prod(shape) * dtype.itemsize == member.file_size - stream.tell(),
                        "capture array does not match its bounded payload")
    with np.load(BytesIO(data), allow_pickle=False, max_header_size=4096) as camera:
        times, errors, gray, depth = (camera[k] for k in ("exposure_ns", "uncertainty_ns", "luma", "depth_m"))
        require(times.ndim == 1 and times.dtype.kind in "iu" and 2 <= times.size <= MAX_CAMERAS
                and errors.dtype.kind in "iu" and errors.shape == times.shape
                and gray.ndim == 3 and gray.dtype == np.uint8 and depth.shape == gray.shape
                and gray.shape[0] == times.size and depth.dtype == np.float32
                and 32 <= gray.shape[1] <= 512 and 32 <= gray.shape[2] <= 512,
                "invalid RGB-D capture dimensions or encoding")
        stamps = list(map(int, times))
        require(0 < stamps[0] and stamps[-1] < 2**63
                and all(a < b for a, b in zip(stamps, stamps[1:])), "invalid exposure timestamps")
        uncertainty = list(map(int, errors))
        require(all(0 <= value <= 2_000_000 for value in uncertainty),
                "exposure uncertainty exceeds the native gate")
    return zip(stamps, uncertainty, gray, depth)


def imu_samples(file):
    prior = 0
    for _ in range(MAX_IMUS):
        line = file.readline(1025)
        if not line:
            return
        require(len(line) <= 1024 and line.endswith(b"\n"), "incomplete or oversized IMU frame")
        event = json.loads(line, object_pairs_hook=unique_json_fields)
        require(isinstance(event, dict) and set(event) == {"time_ns", "specific_force", "gyro"},
                "invalid IMU frame fields")
        time = event["time_ns"]
        require(isinstance(time, str) and re.fullmatch(r"[1-9][0-9]{0,18}", time)
                and prior < int(time) < 2**63, "invalid IMU timestamps")
        prior = int(time)
        yield prior, finite_vector(event["specific_force"], 3), finite_vector(event["gyro"], 3)
    require(not file.read(1), "IMU replay limit exceeded")


def json_file(path, value):
    with path.open("x", encoding="utf-8") as output:
        output.write(json.dumps(value, sort_keys=True, allow_nan=False) + "\n")


def capture_session(session, config, input_root, library, output, generation):
    session_dir = output / session["name"]
    session_dir.mkdir()
    result = {"name": session["name"], "generation": generation, "status": "failed",
              "closed": False, "native_released": False, "native_predictions": 0}
    fusion = None
    poses = []
    with (session_dir / "diagnostics.jsonl").open("x", encoding="utf-8") as diagnostics:
        def event(kind, **fields):
            diagnostics.write(json.dumps(dict(event=kind, generation=generation, **fields),
                                         sort_keys=True, allow_nan=False) + "\n")
            diagnostics.flush()
        event("host-start", reconnect=generation > 1)
        try:
            camera = camera_frames(path_from(input_root, session["camera"]))
            event("camera-connected")
            imu_path = path_from(input_root, session["imu"])
            require(imu_path != path_from(input_root, session["camera"]), "sensor sources must be independent")
            with ExitStack() as ownership:
                imu_file = ownership.enter_context(imu_path.open("rb"))
                imu = imu_samples(imu_file)
                event("imu-connected")
                database = session_dir / "local-map.sqlite3"
                mapping = ownership.enter_context(MetricMap(
                    database, config["calibration"], max_points=4096, max_frames=MAX_CAMERAS))
                first, _, gray, depth = next(camera)
                mapping.rgbd(first, gray, depth, config["intrinsics"])
                offset = config["camera_offset_ns"]
                fusion = ownership.enter_context(VisualInertial(
                    library, mapping, calibration=config["calibration"],
                    enu_from_body=config["enu_from_body"], body_from_camera=config["body_from_camera"],
                    initial_std=[1, .1, .01, .001, .001], noise=[.1, .01, .001, .001, .05],
                    camera_offset_ns=offset, position_std_m=.02, rotation_std_rad=.1, maximum_nis=20))
                last_imu = first + offset
                for exposure, uncertainty, gray, depth in camera:
                    while last_imu < exposure + offset:
                        sample = next(imu, None)
                        if sample is None:
                            event("imu-eof", restored=False)
                            raise ValueError("IMU disconnected before camera bracketing")
                        last_imu, force, rotation = sample
                        fusion.imu(last_imu, force, rotation)
                    mapping.rgbd(exposure, gray, depth, config["intrinsics"])
                    fusion.correct(exposure, time_error_ns=uncertainty)
                    estimate = fusion.snapshot()
                    require(estimate.healthy, "native estimate unhealthy")
                    result["native_predictions"] = estimate.predicted
                    poses.append({"camera_exposure_ns": str(exposure), "state_ns": str(estimate.time_ns),
                                  "position_enu_m": estimate.position_enu,
                                  "quaternion_wxyz": estimate.quaternion_wxyz})
                    event("fusion-confirmed", exposure_ns=str(exposure),
                          predictions=estimate.predicted, corrections=estimate.corrected,
                          exposure_uncertainty_ns=uncertainty)
                event("camera-eof")
                trailing_imu = sum(1 for _ in imu)
                event("imu-eof", unused_samples=trailing_imu)
                checked_scene = mapping.scene()
                require(checked_scene["product"] == "fusion-confirmed"
                        and len(checked_scene["trajectory"]) == len(poses) + 1,
                        "map trajectory is not the exact confirmed set")
            # Expose either the full accepted pair or no result directory. The
            # failed generation's diagnostic journal remains available.
            with TemporaryDirectory(dir=session_dir, prefix=".staging-") as staging:
                prepared = Path(staging)
                export_scene(database, prepared / "scene.json")
                json_file(prepared / "poses.json", poses)
                prepared.rename(session_dir / "accepted")
            result["status"] = "complete"
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, DatabaseError, BadZipFile) as exc:
            event("rejected", message=str(exc)[:240], type=type(exc).__name__)
        finally:
            if fusion is not None:
                try:
                    fusion.snapshot()
                except RuntimeError as exc:
                    result["native_released"] = str(exc) == "filter closed"
                if not result["native_released"]:
                    fusion.close()
                    result["status"] = "failed"
            result["closed"] = True
            event("closed", native_released=result["native_released"])
    return result


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        library = args.sdk.resolve(strict=True)
        fingerprint = sha256()
        with library.open("rb") as native:
            for chunk in iter(lambda: native.read(1024*1024), b""):
                fingerprint.update(chunk)
        sdk_sha = fingerprint.hexdigest()
        cfg = read_config(args.plan)
        base = args.plan.resolve().parent
        args.output.mkdir()
        rows = [capture_session(sess, cfg, base, library, args.output, index)
                for index, sess in enumerate(cfg["sessions"], 1)]
        json_file(args.output / "summary.json",
                  {"source": cfg["source"], "sdk_sha256": sdk_sha, "sessions": rows})
        return int(any(row["status"] != "complete" for row in rows))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"host refused input: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
