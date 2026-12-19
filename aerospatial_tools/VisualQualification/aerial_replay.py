"""Deterministic passive camera qualification with independent scene poses."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import tempfile
from collections import Counter
from dataclasses import dataclass

import cv2
import numpy as np


WIDTH = 640
HEIGHT = 360
FPS = 20
SCENARIOS = {
    "compression": 0.75,
    "weak-texture": 0.25,
    "rapid-motion": 0.50,
    "lighting-change": 0.75,
    "moving-objects": 0.75,
}


class ReplayError(RuntimeError):
    """A failed qualification stage independent of geometric gate outcomes."""


@dataclass(frozen=True)
class Compression:
    bitrate_kbps: int
    gop: int


COMPRESSION_MATRIX = tuple(
    Compression(rate, interval)
    for rate in (150, 600) for interval in (5, 20)
)


@dataclass(frozen=True)
class Scene:
    name: str
    frames: np.ndarray
    timestamps_ns: np.ndarray
    positions: np.ndarray
    orientations: np.ndarray
    intrinsics: np.ndarray


def receipt_schedule(acquisition_ns):
    """Generate deterministic, monotonic consumer-style delivery stamps."""
    acquisition_ns = np.asarray(acquisition_ns)
    if (
        acquisition_ns.ndim != 1 or len(acquisition_ns) < 2
        or acquisition_ns.dtype.kind not in "iu"
        or np.any(acquisition_ns < 0)
        or np.any(acquisition_ns > np.iinfo(np.int64).max - 92_000_000)
    ):
        raise ReplayError("timing: invalid acquisition schedule")
    acquisition_ns = acquisition_ns.astype(np.int64, copy=False)
    if np.any(np.diff(acquisition_ns) <= 0):
        raise ReplayError("timing: acquisition stamps must increase")
    indices = np.arange(len(acquisition_ns), dtype=np.int64)
    jitter_ns = ((indices * 31 + (indices % 7) * 13) % 25 - 12) * 1_000_000
    result = acquisition_ns + 80_000_000 + jitter_ns
    if np.any(np.diff(result) <= 0):
        raise ReplayError("timing: injected receipt stamps must increase")
    return result


def _rotation(roll, pitch, yaw):
    a, b, c = np.cos([roll, pitch, yaw])
    x, y, z = np.sin([roll, pitch, yaw])
    return np.array([[c, -z, 0], [z, c, 0], [0, 0, 1]]) @ np.array(
        [[b, 0, y], [0, 1, 0], [-y, 0, b]]
    ) @ np.array([[1, 0, 0], [0, a, -x], [0, x, a]])


def _texture(seed):
    rng = np.random.default_rng(seed)
    size = 768
    return np.clip(sum(
        gain * cv2.resize(rng.uniform(-1, 1, (cells, cells)).astype(np.float32),
                          (size, size), interpolation=cv2.INTER_CUBIC)
        for cells, gain in ((24, 28), (90, 40), (175, 29))
    ) + 128, 20, 235).astype(np.uint8)


def build_scene(name, count=31):
    """Draw acquisition frames by intersecting calibrated rays with the terrain.

    Ground, elevated structures, and the foreground object have fixed or
    independently animated world surfaces. The tracker sees only raster frames
    and receipt times, never the generating poses or per-surface geometry.
    """
    if name not in SCENARIOS or type(count) is not int or not 2 <= count <= 61:
        raise ReplayError("fixture: unsupported sequence or frame budget")
    camera = np.array([[420., 0., (WIDTH - 1) / 2], [0., 420., (HEIGHT - 1) / 2], [0., 0., 1.]])
    xs, ys = np.meshgrid((np.arange(WIDTH) - camera[0, 2]) / camera[0, 0],
                         (np.arange(HEIGHT) - camera[1, 2]) / camera[1, 1])
    rays = np.stack((xs, ys, np.ones_like(xs)), axis=-1).astype(np.float32)
    texture = [_texture(seed) for seed in (2089, 4181, 6449, 7457)]
    images, positions, rotations = [], [], []
    for index in range(count):
        fast = name == "rapid-motion"
        center = np.array([(0.255 if fast else 0.155) * index,
                           0.55 * np.sin(index * 0.18),
                           0.22 * np.sin(index * 0.14)])
        pose = _rotation(
            (0.07 if fast else 0.028) * np.sin(index * 0.36),
            (0.09 if fast else 0.036) * np.sin(index * 0.42),
            (0.09 if fast else 0.025) * np.sin(index * 0.41),
        )
        world = rays @ pose.astype(np.float32).T

        def plane(level, world_x=0.0, world_y=0.0):
            distance = (level - center[2]) / world[..., 2]
            return (world[..., 0] * distance + center[0] - world_x,
                    world[..., 1] * distance + center[1] - world_y)

        def sample(image, coords):
            x, y = coords
            return cv2.remap(image, (x * 52.0 + 384.0).astype(np.float32),
                             (y * 52.0 + 384.0).astype(np.float32),
                             cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)

        ground = plane(8.0)
        frame = sample(texture[0], ground)
        for level, layer, offset in ((6.3, 1, 0.7), (4.7, 2, 0.0)):
            x, y = plane(level)
            ix, iy = np.mod(x + offset, 2.6), np.mod(y + offset, 2.4)
            roof = (ix < 1.52) & (iy < 1.40)
            pixels = sample(texture[layer], (x, y))
            frame[roof] = pixels[roof]
        if name == "weak-texture":
            # Most of the footprint is feature poor, with several localized
            # depth-varying texture islands moving through the field of view.
            x, y = ground
            islands = (np.mod(x, 5.2) < 1.36) & (np.mod(y, 3.6) < 1.10)
            frame = np.where(islands, frame, 124 + 5 * np.sin(x / 3.0)).astype(np.uint8)
        if name == "lighting-change":
            # Vary exposure smoothly and step the lamp gain discontinuously.
            gain = 1 + 0.23 * np.sin(index * 0.48) + (0.16 if index % 12 >= 6 else -0.10)
            shadow = np.where(ground[0] + ground[1] * 0.61 < 2.0, 21, 0)
            frame = np.clip(frame * gain - shadow, 0, 255).astype(np.uint8)
        if name == "moving-objects":
            x, y = plane(4.0, 3.9 - index * 0.12, 0.8 * np.sin(index * 0.22))
            moving = (np.abs(x) < 1.03) & (np.abs(y) < 0.56)
            pixels = sample(texture[3], (x, y))
            frame[moving] = np.clip(pixels[moving].astype(np.int16) + 24, 0, 255)
        images.append(frame)
        positions.append(center)
        rotations.append(pose)
    return Scene(name, np.stack(images), np.arange(count, dtype=np.int64) * (1_000_000_000 // FPS),
                 np.stack(positions), np.stack(rotations), camera)


def _run(stage, argv, payload=None):
    try:
        return subprocess.run(argv, input=payload, capture_output=True, timeout=30, check=True).stdout
    except (OSError, subprocess.SubprocessError) as error:
        message = getattr(error, "stderr", None)
        description = message.decode(errors="replace").strip()[-512:] if message else str(error)
        raise ReplayError(f"{stage}: {description}") from error


def encode_decode(frames, settings, *, ffmpeg="ffmpeg", ffprobe="ffprobe"):
    """Transcode real H.264, verify codec, frame count and keyframe cadence."""
    if (
        not isinstance(frames, np.ndarray) or frames.ndim != 3
        or frames.shape[1:] != (HEIGHT, WIDTH) or frames.dtype != np.uint8
        or not 2 <= len(frames) <= 61 or settings not in COMPRESSION_MATRIX
    ):
        raise ReplayError("encoder: invalid or out-of-budget frame sequence")
    with tempfile.TemporaryDirectory(prefix="aerial-replay-") as directory:
        video = Path(directory) / "encoded.mp4"
        _run("encoder", [
            ffmpeg, "-nostdin", "-v", "error", "-f", "rawvideo", "-pixel_format", "gray",
            "-video_size", f"{WIDTH}x{HEIGHT}", "-framerate", str(FPS), "-i", "pipe:0",
            "-c:v", "libx264", "-threads", "1", "-preset", "veryfast", "-pix_fmt", "yuv420p",
            "-b:v", f"{settings.bitrate_kbps}k", "-maxrate", f"{settings.bitrate_kbps}k",
            "-bufsize", f"{settings.bitrate_kbps * 2}k", "-g", str(settings.gop),
            "-keyint_min", str(settings.gop), "-sc_threshold", "0", "-bf", "2", str(video),
        ], frames.tobytes())
        probe_payload = _run("decoder probe", [
            ffprobe, "-v", "error", "-select_streams", "v:0", "-show_frames", "-show_streams",
            "-show_entries", "stream=codec_name:frame=key_frame,pkt_size", "-of", "json", str(video),
        ])
        try:
            probe = json.loads(probe_payload)
            codec = probe["streams"][0]["codec_name"]
            video_frames = probe["frames"]
            keyframes = [i for i, entry in enumerate(video_frames) if entry["key_frame"]]
            payload_bytes = sum(int(entry["pkt_size"]) for entry in video_frames)
        except (KeyError, IndexError, TypeError, ValueError) as error:
            raise ReplayError("decoder probe: malformed metadata") from error
        if (
            codec != "h264" or len(video_frames) != len(frames) or payload_bytes <= 0
            or keyframes != list(range(0, len(frames), settings.gop))
        ):
            raise ReplayError("decoder probe: unexpected codec, frame count or keyframes")
        decoded = _run("decoder", [
            ffmpeg, "-nostdin", "-v", "error", "-threads", "1", "-i", str(video),
            "-f", "rawvideo", "-pix_fmt", "gray", "-threads", "1", "pipe:1",
        ])
        if len(decoded) != frames.size:
            raise ReplayError("decoder: missing or extra frame bytes")
        return np.frombuffer(decoded, dtype=np.uint8).reshape(frames.shape), {
            "codec": codec,
            "target_bitrate_bps": settings.bitrate_kbps * 1000,
            "measured_bitrate_bps": round(8 * payload_bytes * FPS / len(frames)),
            "keyframe_interval_frames": settings.gop,
            "keyframe_indices": keyframes,
            "bitstream_sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
        }


def _distribution(values):
    if not values:
        return {"median": None, "p95": None, "rmse": None}
    return {"median": float(np.median(values)), "p95": float(np.percentile(values, 95)),
            "rmse": float(np.sqrt(np.mean(np.square(values))))}


def measure_scene(scene, frames, tracker):
    """Measure pair continuity, pose errors and quality without reference feedback."""
    if (
        not isinstance(frames, np.ndarray) or frames.dtype != np.uint8
        or frames.shape != scene.frames.shape
    ):
        raise ReplayError("decoder: missing, malformed or extra frames")
    stamps = receipt_schedule(scene.timestamps_ns)
    attitude, position, tracks, inliers, occupancy, fractions, feature_rates = ([] for _ in range(7))
    rejections = Counter()
    for index, image in enumerate(frames[1:], start=1):
        try:
            answer = tracker(frames[index - 1], image, scene.intrinsics,
                             int(stamps[index - 1]), int(stamps[index]))
            quality = (int(answer.candidate_tracks), int(answer.inliers),
                       int(answer.occupied_cells), float(answer.inlier_fraction), float(answer.tracking_fraction))
            if min(quality) < 0 or quality[1] > quality[0] or not all(0 <= value <= 1 for value in quality[3:]):
                raise ValueError("invalid quality metrics")
            tracks.append(quality[0])
            inliers.append(quality[1])
            occupancy.append(quality[2])
            fractions.append(quality[3])
            feature_rates.append(quality[4])
            if answer.status != "relative":
                if not isinstance(answer.reason, str) or not answer.reason.strip():
                    raise ValueError("rejection lacks reason")
                rejections[answer.reason] += 1
                continue
            rotation = np.asarray(answer.rotation)
            direction = np.asarray(answer.translation_direction)
            if (
                rotation.shape != (3, 3) or direction.shape != (3,)
                or not np.isfinite(rotation).all() or not np.isfinite(direction).all()
                or not np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-5)
                or not np.isclose(np.linalg.det(rotation), 1.0, atol=1e-5)
                or not np.isclose(np.linalg.norm(direction), 1.0, atol=1e-5)
            ):
                raise ValueError("invalid relative transform")
        except (AttributeError, ValueError, TypeError, OverflowError, RuntimeError, cv2.error) as error:
            raise ReplayError(f"tracking: pair {index - 1}/{index}: {error}") from error
        current_from_world = scene.orientations[index].T
        true_rotation = current_from_world @ scene.orientations[index - 1]
        true_direction = current_from_world @ (scene.positions[index - 1] - scene.positions[index])
        true_baseline = np.linalg.norm(true_direction)
        if not np.isfinite(true_baseline) or true_baseline <= 0:
            raise ReplayError("fixture: invalid independent reference baseline")
        error = rotation @ true_rotation.T
        attitude.append(math.degrees(math.acos(np.clip((np.trace(error) - 1) / 2, -1, 1))))
        position.append(float(np.linalg.norm(direction - true_direction / true_baseline)))
    accepted_fraction = len(attitude) / (len(frames) - 1)
    attitude_limits = _distribution(attitude)
    position_limits = _distribution(position)
    delay = stamps - scene.timestamps_ns
    checks = {
        "tracking_success": accepted_fraction >= SCENARIOS[scene.name],
        "attitude": bool(attitude) and attitude_limits["median"] <= 3.0 and attitude_limits["p95"] <= 6.0,
        "position": bool(position) and position_limits["median"] <= 0.52 and position_limits["p95"] <= 1.0,
    }
    return {
        "scenario": scene.name,
        "frames": len(frames),
        "accepted_pairs": len(attitude),
        "expected_pairs": len(frames) - 1,
        "tracking_success_rate": accepted_fraction,
        "minimum_tracking_success_rate": SCENARIOS[scene.name],
        "receipt_delay_ns_min": int(np.min(delay)),
        "receipt_delay_ns_max": int(np.max(delay)),
        "attitude_error_deg": attitude_limits,
        "relative_position_error_unit_baseline": position_limits,
        "position_reference": "camera-relative translation chord on unit baseline; no metric scale",
        "rejections": dict(sorted(rejections.items())),
        "track_quality": {
            "candidate_tracks": _distribution(tracks), "inlier_tracks": _distribution(inliers),
            "occupied_cells": _distribution(occupancy), "inlier_fraction": _distribution(fractions),
            "feature_tracking_success_rate": _distribution(feature_rates),
        },
        "checks": checks,
        "passed": all(checks.values()),
    }


def qualification(tracker=None):
    """Replay each difficult sequence raw and compressed, and the full codec matrix."""
    if tracker is None:
        from aerospatial_tools.VisualFrontend.aerial_frontend import estimate_aerial_pair
        tracker = estimate_aerial_pair
    cases = []
    for name in SCENARIOS:
        scene = build_scene(name)
        raw_case = measure_scene(scene, scene.frames, tracker)
        cases.append({"stream": "raw", **raw_case})
        for settings in (COMPRESSION_MATRIX if name == "compression" else (COMPRESSION_MATRIX[0],)):
            frames, evidence = encode_decode(scene.frames, settings)
            encoded_case = measure_scene(scene, frames, tracker)
            deltas = {}
            for key in ("attitude_error_deg", "relative_position_error_unit_baseline"):
                old, new = raw_case[key]["median"], encoded_case[key]["median"]
                deltas[key + "_median"] = new - old if old is not None and new is not None else None
            deltas["pair_tracking_success_rate"] = (encoded_case["tracking_success_rate"]
                                                      - raw_case["tracking_success_rate"])
            deltas["feature_tracking_success_rate_median"] = (
                encoded_case["track_quality"]["feature_tracking_success_rate"]["median"]
                - raw_case["track_quality"]["feature_tracking_success_rate"]["median"]
            )
            cases.append({"stream": "h264", **evidence, **encoded_case,
                          "delta_from_raw": deltas})
    return {
        "reference": "deterministic ray-projected passive camera scenes; independent analytic poses",
        "toolchain": {"opencv": cv2.__version__, "numpy": np.__version__,
                      "ffmpeg": _run("encoder", ["ffmpeg", "-version"]).decode().splitlines()[0]},
        "hardware_attested": False,
        "cases": cases, "passed": all(case["passed"] for case in cases),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    try:
        report = qualification()
    except ReplayError as error:
        report = {"passed": False, "failure": str(error)}
    print(json.dumps(report, sort_keys=True, allow_nan=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
