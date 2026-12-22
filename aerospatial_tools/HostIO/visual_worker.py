"""Private bounded transport for the installed online visual SDK component."""
from __future__ import annotations

import argparse
from importlib import import_module
from dataclasses import asdict
import json
import math
from numbers import Real
from pathlib import Path
import sqlite3
import struct
import sys
from time import perf_counter_ns

import numpy as np

from aerospatial_tools.Mapping.metric_slam import MetricMap
from aerospatial_tools.Observation.consumer_fusion import SECOND
from aerospatial_tools.Tracking.tracking_status import VisualTrackingLost

REQUEST_HEADER = struct.Struct(">4sIIIQ")
REPLY_HEADER = struct.Struct(">4sIII")
FRAME_HEADER = struct.Struct("<I")
MAGIC = b"ASVW"
MAX_PAYLOAD = 256 * 1024**2
MAX_METADATA = 32768
MAX_FRAME_COUNT = 1000
MAX_LANDMARK_COUNT = 20000
MIN_SIZE = 16


class RequestError(ValueError):
    """An operation refusal which leaves the connection usable."""

    def __init__(self, code, message):
        self.code, self.detail = code, message
        super().__init__(f"{code}: {message}")


def _json(payload, required, optional=()):
    def unique(pairs):
        result = {}
        for name, value in pairs:
            if name in result:
                raise RequestError("invalid", "duplicate metadata field")
            result[name] = value
        return result

    def nonfinite(_):
        raise RequestError("invalid", "nonfinite metadata number")

    if len(payload) > MAX_METADATA:
        raise RequestError("resource-limit", "metadata exceeds admission budget")
    try:
        value = json.loads(bytes(payload), object_pairs_hook=unique, parse_constant=nonfinite)
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise RequestError("invalid", "invalid metadata JSON") from exc
    if type(value) is not dict or not set(required) <= value.keys() <= set(required) | set(optional):
        raise RequestError("invalid", "unexpected metadata fields")
    return value


def _clock(stamp):
    return type(stamp) is int and 0 < stamp < 2**63


def _finite(value):
    return isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(value)


def _deadline(deadline_ns):
    if deadline_ns is not None and perf_counter_ns() >= deadline_ns:
        raise TimeoutError("visual operation deadline")


def _encode(result):
    return json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _rgbd_response(registration, state, count):
    return dict(state=state, frame="first-sensor-meters", receipt_ns=str(registration.timestamp_ns),
                exposure_ns=None, rotation=registration.rotation.ravel().tolist(),
                position_m=registration.position.tolist(), frontier=count,
                inliers=registration.inliers, rejected=registration.rejected,
                added=registration.added, rms_m=registration.rms_m)


class VisualSession:
    def __init__(self, database):
        self.database = Path(database)
        self.mode = self.map = self.passive = self.vio = self.last_pose = self.loop = None
        self.reopened = False
        self.count, self.last_stamp, self.last_keyframe_ns = 0, None, None

    def close(self):
        if self.map is not None:
            with self.map:
                pass
            self.map = None
        if self.loop is not None:
            self.loop.close()
            self.loop = None

    def open(self, payload):
        if self.mode is not None:
            raise RequestError("invalid", "configuration is immutable during a session")
        values = _json(payload, ("mode", "calibration", "intrinsics", "max_frames", "max_landmarks"),
                       ("model", "mount", "world_from_camera", "initial_body", "initial_velocity",
                        "initial_bias", "stereo_baseline_m", "initial_time_ns"))
        mode, rig = values["mode"], values["calibration"]
        if mode not in ("depth", "depth-imu", "stereo-imu", "passive"):
            raise RequestError("unsupported", "visual sensor mode is unavailable")
        if not isinstance(rig, str) or not 0 < len(rig) <= 64 or not rig.isprintable():
            raise RequestError("invalid", "invalid calibration identity")
        k = values["intrinsics"]
        if type(k) is not list or len(k) != 4 or not all(_finite(v) for v in k) or min(k[:2]) < 1:
            raise RequestError("invalid", "invalid pinhole calibration")
        frames, points = values["max_frames"], values["max_landmarks"]
        if (type(frames) is not int or not 1 <= frames <= MAX_FRAME_COUNT
                or type(points) is not int or not 4 <= points <= MAX_LANDMARK_COUNT):
            raise RequestError("resource-limit", "configuration exceeds map capacity")
        if mode == "passive":
            from aerospatial_tools.Observation.consumer_camera import PassiveCameraEngine
            from aerospatial_tools.Observation.consumer_fusion import ConsumerFusion, ObservationModel
            from aerospatial_tools.Observation.moving_mount import MovingMount
            if not {"model", "mount", "world_from_camera", "initial_time_ns"} <= values.keys():
                raise RequestError("invalid", "passive mode requires a fusion model and calibrated camera mount")
            model = ObservationModel(**values["model"])
            mount = MovingMount(**values["mount"])
            fx, fy, cx, cy = k
            matrix = [[fx, 0., cx], [0., fy, cy], [0., 0., 1.]]
            self.passive = PassiveCameraEngine(matrix, ConsumerFusion(values["initial_time_ns"],
                epoch=values["mount"]["epoch"], model=model), mount,
                                               values["world_from_camera"], place_calibration_id=rig)
        elif mode.endswith("-imu"):
            # Resolve production solver and its numerical backend during
            # establishment, not inside an admitted image deadline.
            for module in ("aerospatial_tools.Reconstruction.camera_replay",
                           "aerospatial_tools.Reconstruction.incremental_vio",
                           "aerospatial_tools.Reconstruction.stereo_depth",
                           "aerospatial_tools.Integration.landmark_search"):
                import_module(module)
            from aerospatial_tools.Tracking.loop_session import LoopMappingSession
            from aerospatial_tools.Mapping.visual_inertial import _transform, _vector
            imu_fields = {"initial_body", "initial_velocity", "initial_bias"}
            if not imu_fields <= values.keys():
                raise RequestError("invalid", "inertial mode requires independently initialized body, velocity and bias")
            self.initial = (_transform(values["initial_body"]), _vector(values["initial_velocity"], 3),
                            _vector(values["initial_bias"], 6))
            self.baseline = values.get("stereo_baseline_m")
            if ((mode == "stereo-imu" and (not _finite(self.baseline) or not .005 <= self.baseline <= 2))
                    or (mode == "depth-imu" and self.baseline is not None)):
                raise RequestError("invalid", "invalid or unexpected calibrated stereo baseline")
            self.loop = LoopMappingSession(self.database, rig, rig, max_frames=frames, max_landmarks=points,
                                           durable_wal=True)
            snapshot = self.loop.snapshot()
            self.graph_revision, self.graph_epoch = snapshot["revision"], snapshot["epoch"]
            self.count = len(snapshot["trajectory"])
            self.reopened = bool(self.count)
        else:
            self.map = MetricMap(self.database, rig, max_frames=frames, max_points=points, durable_wal=True)
            self.count, self.last_stamp = self.map.db.execute(
                "SELECT count(*),max(time_ns) FROM metric_poses").fetchone()
        self.mode, self.intrinsics, self.rig, self.max_frames = mode, k, rig, frames
        return dict(state="needs-independent-anchor" if self.reopened else "ready", mode=mode, frontier=self.count)

    def _frame(self, payload, optional=()):
        if len(payload) < FRAME_HEADER.size:
            raise RequestError("invalid", "incomplete frame header")
        size, = FRAME_HEADER.unpack_from(payload)
        if size > len(payload) - FRAME_HEADER.size:
            raise RequestError("invalid", "incomplete frame metadata")
        offset = FRAME_HEADER.size + size
        info = _json(memoryview(payload)[FRAME_HEADER.size:offset],
                     ("receipt_ns", "width", "height"), optional)
        stamp, w, h = info["receipt_ns"], info["width"], info["height"]
        if not _clock(stamp) or type(w) is not int or type(h) is not int or min(w, h) < MIN_SIZE:
            raise RequestError("invalid", "invalid frame time or dimensions")
        if w > 4096 or h > 2160:
            raise RequestError("resource-limit", "decoded frame shape exceeds admission budget")
        pixels = w*h
        plane = {"depth": 5, "depth-imu": 5, "stereo-imu": 2, "passive": 1}[self.mode]
        if len(payload) - offset != plane*pixels:
            raise RequestError("invalid", "invalid frame storage length")
        gray = np.frombuffer(payload, np.uint8, pixels, offset=offset).reshape(h, w)
        aux = None
        if plane == 5:
            aux = np.frombuffer(payload, "<f4", pixels, offset=offset+pixels).reshape(h, w)
            if not np.isfinite(aux).all() or (aux < 0).any():
                raise RequestError("invalid", "nonfinite or negative depth; use zero for absent depth")
        elif plane == 2:
            aux = np.frombuffer(payload, np.uint8, pixels, offset=offset+pixels).reshape(h, w)
        return stamp, gray, aux, info

    def _measure(self, payload, localize=False, deadline_ns=None):
        if self.mode == "passive":
            if localize:
                raise RequestError("unsupported", "metric relocalization needs independent metric geometry")
            stamp, gray, _, _ = self._frame(payload)
        else:
            stamp, gray, aux, info = self._frame(payload,
                ("exposure_ns", "uncertainty_ns", "body_from_camera", "right_exposure_ns",
                 "right_uncertainty_ns", "imu_ns", "imu") if self.mode.endswith("-imu") else ())
        if self.last_stamp is not None and stamp <= self.last_stamp:
            raise RequestError("stale", "receipt clock has already passed this frame")
        if self.mode == "passive":
            result = self.passive.frame(gray, stamp, deadline_ns=deadline_ns)
            if result.visual in ("invalid", "resource-limit", "timeout"):
                raise RequestError(result.visual, "passive visual measurement refused")
            self.last_stamp = stamp
            return dict(state=result.visual, receipt_ns=str(stamp), exposure_ns=None,
                        hardware_exposure_verified=False, output=asdict(result))
        if localize:
            if self.mode != "depth":
                raise RequestError("unsupported", "metric relocation query needs the aligned depth map route")
            reg = self.map.relocalize_rgbd(stamp, gray, aux, self.intrinsics, calibration=self.rig)
            _deadline(deadline_ns)
            return _rgbd_response(reg, "relocalized", self.count)
        if self.reopened:
            raise RequestError("disconnected", "inertial restart needs an independently initialized map")
        if self.count >= self.max_frames:
            raise RequestError("resource-limit", "map trajectory is full")
        if self.mode.endswith("-imu"):
            return self._inertial(stamp, gray, aux, info, deadline_ns=deadline_ns)
        started = self.count
        reg = self.map.rgbd(stamp, gray, aux, self.intrinsics, deadline_ns=deadline_ns)
        self.count, self.last_stamp = started + 1, stamp
        return _rgbd_response(reg, "tracking" if started else "initial", self.count)

    def _inertial(self, stamp, gray, aux, info, *, deadline_ns):
        from copy import copy

        from scipy.spatial.transform import Rotation

        from aerospatial_tools.Integration.landmark_search import rgbd_features
        from aerospatial_tools.Mapping.pose_graph import RelativeEdge
        from aerospatial_tools.Reconstruction.camera_replay import tracks
        from aerospatial_tools.Reconstruction.incremental_vio import CalibratedFrame, IncrementalVIO, StereoObservation
        from aerospatial_tools.Reconstruction.stereo_depth import rectified_depth
        from aerospatial_tools.Tracking.global_loop import LoopFrame
        from aerospatial_tools.VisualFrontend.place_recognition import PlaceFrame

        need = {"exposure_ns", "uncertainty_ns", "body_from_camera"}
        if self.mode == "stereo-imu":
            need |= {"right_exposure_ns", "right_uncertainty_ns"}
        if self.count:
            need |= {"imu_ns", "imu"}
        if not need <= info.keys() - {"receipt_ns", "width", "height"}:
            raise RequestError("invalid", "calibrated camera and IMU clock fields are required")
        stereo = self.mode == "stereo-imu"
        paired = StereoObservation(aux, info["right_exposure_ns"], info["right_uncertainty_ns"]) if stereo else None
        current = CalibratedFrame(stamp, info["exposure_ns"], info["uncertainty_ns"], gray, np.asarray(info["body_from_camera"]),
                                  None if stereo else aux, paired)
        if self.count:
            trial = copy(self.vio)
            estimated, evidence = trial.advance([current], np.asarray(info["imu_ns"]), np.asarray(info["imu"]),
                                                deadline_ns=deadline_ns)
            pose = estimated[0]
        else:
            trial = IncrementalVIO(self.intrinsics, current, *self.initial, tracks, stereo_baseline_m=self.baseline)
            pose, evidence = np.eye(4), None
        frame_id = str(stamp)
        keyframe = self.last_keyframe_ns is None or stamp - self.last_keyframe_ns >= SECOND
        if self.count:
            motion = np.linalg.inv(self.last_pose) @ pose
            # These are the existing registration and loop-graph default
            # observation scales, not a claimed VIO state covariance.
            edge = RelativeEdge(str(self.last_stamp), frame_id, tuple(motion[:3, 3]),
                                tuple(Rotation.from_matrix(motion[:3, :3]).as_rotvec()), .08, .025)
        else:
            edge = None
        if keyframe:
            fx, fy, cx, cy = self.intrinsics
            depth = rectified_depth(gray, aux, fx=fx, baseline_m=self.baseline) if stereo else aux
            xyz, _ = rgbd_features(gray, depth, self.intrinsics)
            if not len(xyz):
                raise RequestError("lost", "no independently scaled map observations")
            # Private frame keys do not assert a descriptor match. The production
            # place validator establishes independent metric constraints.
            positions = {f"{frame_id}:{index}": tuple(point) for index, point in enumerate(xyz)}
            place = PlaceFrame(frame_id, self.count, self.graph_epoch, stamp, self.rig, gray,
                               np.array([[fx, 0., cx], [0., fy, cy], [0., 0., 1.]]), depth,
                               current.uncertainty_ns / 1e6, .08, .025)
            observation = self.loop.observe(place, LoopFrame(frame_id, stamp, positions), edge,
                                            expected_revision=self.graph_revision, now_ns=stamp,
                                            deadline_ns=deadline_ns, include_scene=False)
            scene, closure = observation.scene, observation.closure_status
            self.last_keyframe_ns = stamp
        else:
            scene = self.loop.map.append(LoopFrame(frame_id, stamp, {}), edge, epoch=self.graph_epoch,
                                         expected_revision=self.graph_revision, deadline_ns=deadline_ns, include_scene=False)
            closure = "not-keyframe"
        self.graph_revision = scene["revision"]
        self.vio, self.last_pose = trial, pose.copy()
        self.count, self.last_stamp = self.count+1, stamp
        return dict(state="tracking" if evidence is not None else "initial", frame="first-camera-meters",
                    position_m=pose[:3, 3].tolist(), rotation=pose[:3, :3].ravel().tolist(), frontier=self.count,
                    receipt_ns=str(stamp), exposure_ns=str(current.exposure_ns), hardware_exposure_verified=False,
                    bundle_adjusted=evidence is not None, pixel_rms=None if evidence is None else evidence.pixel_rms,
                    closure=closure, map_keyframe=keyframe, map_revision=scene["revision"])

    def dispatch(self, opcode, payload, *, deadline_ns=None):
        _deadline(deadline_ns)
        if opcode == 1:
            return self.open(payload)
        if self.mode is None:
            raise RequestError("invalid", "visual configuration has not been opened")
        if opcode in (2, 4):
            try:
                return self._measure(payload, localize=opcode == 4, deadline_ns=deadline_ns)
            except VisualTrackingLost as exc:
                raise RequestError("lost", str(exc)) from exc
            except ValueError as exc:
                if isinstance(exc, RequestError):
                    raise
                reason = str(exc)
                code = ("timeout" if "deadline" in reason else
                        "resource-limit" if "capacity" in reason or "budget" in reason else
                        "lost" if any(word in reason for word in ("descriptor", "consensus", "tracking", "geometry"))
                        else "invalid")
                raise RequestError(code, reason) from exc
        if opcode in (3, 5):
            if payload:
                raise RequestError("invalid", "request must be empty")
            if self.mode == "passive":
                raise RequestError("unsupported", "passive callback pose has no calibrated visual map")
            if opcode == 3:
                return self.map.scene() if self.mode == "depth" else self.loop.snapshot()
            if self.mode != "depth":
                raise RequestError("unsupported", "inertial graph refinement is triggered by verified loop evidence")
            result = self.map.optimize()
            return dict(state="optimized" if result else "unchanged",
                        result=None if result is None else asdict(result))
        if opcode in (6, 7, 8) and self.mode == "passive":
            from aerospatial_tools.Observation.consumer_fusion import Telemetry
            if opcode == 6:
                values = _json(payload, ("epoch", "sequence", "receipt_ns"),
                               ("horizontal_m", "altitude_m", "heading_rad", "velocity_mps"))
                return asdict(self.passive.telemetry(Telemetry(**values), values["receipt_ns"]))
            if opcode == 7:
                values = _json(payload, ("epoch", "receipt_ns", "angles_rad"))
                return dict(state=self.passive.mount.push(values["epoch"], values["receipt_ns"], values["angles_rad"]))
            values = _json(payload, ("epoch", "receipt_ns"))
            self.passive.disconnect(values["epoch"], values["receipt_ns"])
            self.last_stamp = values["receipt_ns"]
            return dict(state="disconnected")
        raise RequestError("unsupported", "operation is unavailable for this mode")


def serve(session, source, sink):
    expected = 1
    while header := source.read(REQUEST_HEADER.size):
        if len(header) != REQUEST_HEADER.size:
            return 2
        magic, identifier, opcode, length, deadline_ns = REQUEST_HEADER.unpack(header)
        if magic != MAGIC or identifier != expected or length > MAX_PAYLOAD or not _clock(deadline_ns):
            return 2
        body = source.read(length)
        if len(body) != length:
            return 2
        expected += 1
        try:
            result, status = session.dispatch(opcode, body, deadline_ns=deadline_ns), 0
        except RequestError as exc:
            result, status = dict(state=exc.code, reason=exc.detail), 1
        except (ValueError, TypeError, OverflowError) as exc:
            result, status = dict(state="invalid", reason=str(exc)), 1
        except TimeoutError:
            result, status = dict(state="timeout", reason="operation deadline"), 1
        except MemoryError:
            result, status = dict(state="resource-limit", reason="allocation refused"), 1
        except sqlite3.Error:
            result, status = dict(state="storage-failed", reason="map transaction refused"), 1
        reply = _encode(result)
        if len(reply) > MAX_PAYLOAD:
            reply, status = _encode(dict(state="resource-limit", reason="response over budget")), 1
        sink.write(REPLY_HEADER.pack(MAGIC, identifier, status, len(reply)))
        sink.write(reply)
        sink.flush()
    return 0


def main():
    import cv2

    parser = argparse.ArgumentParser()
    parser.add_argument("--database", required=True, type=Path)
    options = parser.parse_args()
    if not options.database.is_absolute():
        return 2
    cv2.setNumThreads(1)
    session = VisualSession(options.database)
    try:
        return serve(session, sys.stdin.buffer, sys.stdout.buffer)
    except (BrokenPipeError, ConnectionResetError):
        return 2
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
