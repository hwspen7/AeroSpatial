"""Replay the complete pinned publisher EuRoC image stream as passive H.264."""

import argparse
from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
import json
import math
from pathlib import Path
import runpy
import subprocess
import tempfile
from threading import Timer
from zipfile import BadZipFile, ZipFile

import cv2
import numpy as np

from aerospatial_tools.VisualQualification.aerial_replay import (
    COMPRESSION_MATRIX, FPS, ReplayError, _distribution, _run, receipt_schedule,
)

ARCHIVE_SHA256 = "a920fe5b5e69a6ad19b32f1cfaf90ac2f59d45dfd1ca18cc9722e07684ba45fa"
SOURCE_URL = "https://doi.org/10.3929/ethz-b-000690084"
RIGHTS = "In Copyright – Non-Commercial Use Permitted"
EXPECTED_FRAMES = 2912
PROCESS_DEADLINE_S = 600
MAX_COMPRESSED_BYTES = 16 * 1024 * 1024


@contextmanager
def _ffmpeg(stage, args, *, stdin=False):
    """Kill the FFmpeg child on timeout, even during blocked pipe I/O."""
    with tempfile.TemporaryFile() as errors:
        try:
            child = subprocess.Popen(
                ["ffmpeg", "-nostdin", "-v", "error", *args],
                stdin=subprocess.PIPE if stdin else subprocess.DEVNULL,
                stdout=subprocess.DEVNULL if stdin else subprocess.PIPE,
                stderr=errors,
            )
        except OSError as error:
            raise ReplayError(f"{stage}: {error}") from error
        timer = Timer(PROCESS_DEADLINE_S, child.kill)
        timer.daemon = True
        timer.start()
        cause = None
        try:
            yield child.stdin if stdin else child.stdout
        except BrokenPipeError as error:
            cause = error
        except BaseException:
            child.kill()
            raise
        finally:
            pipe = child.stdin if stdin else child.stdout
            try:
                pipe.close()
            except BrokenPipeError as error:
                cause = error
            code = child.wait()
            timer.cancel()
        if code != 0 or cause is not None:
            errors.seek(0)
            message = errors.read(1024).decode(errors="replace").strip()
            raise ReplayError(f"{stage}: ffmpeg exited {code}: {message}") from cause


def _encode(archive, paths, calibration, size, target):
    width, height = size
    profile = COMPRESSION_MATRIX[0]
    with _ffmpeg("encoder", [
        "-f", "rawvideo", "-pixel_format", "gray", "-video_size", f"{width}x{height}",
        "-framerate", str(FPS), "-i", "pipe:0", "-c:v", "libx264", "-threads", "1",
        "-preset", "veryfast", "-pix_fmt", "yuv420p", "-b:v", f"{profile.bitrate_kbps}k",
        "-maxrate", f"{profile.bitrate_kbps}k", "-bufsize", f"{profile.bitrate_kbps * 2}k",
        "-g", str(profile.gop), "-keyint_min", str(profile.gop), "-sc_threshold", "0",
        "-bf", "2", "-fs", str(MAX_COMPRESSED_BYTES), str(target),
    ], stdin=True) as output:
        for path in paths:
            member = archive.getinfo(path)
            if not 0 < member.file_size <= 1024 * 1024:
                raise ReplayError("source: out-of-budget published image")
            frame = cv2.imdecode(np.frombuffer(archive.read(member), np.uint8), cv2.IMREAD_GRAYSCALE)
            if frame is None or frame.shape != (height, width):
                raise ReplayError("source: malformed published camera image")
            output.write(cv2.remap(frame, *calibration, cv2.INTER_LINEAR).tobytes())


def _probe(target, expected):
    payload = _run("decoder probe", [
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_frames", "-show_streams",
        "-show_entries", "stream=codec_name,time_base:frame=key_frame,pkt_size,best_effort_timestamp",
        "-of", "json", str(target),
    ])
    try:
        probe = json.loads(payload)
        frames, stream = probe["frames"], probe["streams"][0]
        keyframes = [i for i, frame in enumerate(frames) if frame["key_frame"]]
        stream_pts = [int(frame["best_effort_timestamp"]) for frame in frames]
        packet_bytes = sum(int(frame["pkt_size"]) for frame in frames)
        time_num, time_den = map(int, stream["time_base"].split("/"))
    except (IndexError, KeyError, TypeError, ValueError) as error:
        raise ReplayError("decoder probe: malformed H.264 metadata") from error
    profile = COMPRESSION_MATRIX[0]
    if (
        stream["codec_name"] != "h264" or len(frames) != expected or packet_bytes <= 0
        or time_num <= 0 or time_den <= 0 or stream_pts[0] != 0
        or any((b - a) * time_num * FPS != time_den for a, b in zip(stream_pts, stream_pts[1:]))
        or keyframes != list(range(0, expected, profile.gop))
    ):
        raise ReplayError("decoder probe: published frontier was not faithfully transcoded")
    return {
        "codec": "h264", "target_bitrate_bps": profile.bitrate_kbps * 1000,
        "measured_bitrate_bps": round(packet_bytes * 8 * FPS / expected),
        "keyframe_interval_frames": profile.gop, "keyframes": len(keyframes),
        "bitstream_sha256": sha256(target.read_bytes()).hexdigest(),
        "container_presentation_timestamps": "constant rate for codec packing; original acquisition frontier retained separately",
    }


def _decoded(stream, size):
    width, height = size
    frame_bytes = width * height
    while payload := stream.read(frame_bytes):
        if len(payload) != frame_bytes:
            raise ReplayError("decoder: truncated decoded frame")
        yield np.frombuffer(payload, np.uint8).reshape(height, width)


def process_decoded(frames, acquisition_ns, intrinsics, tracker):
    """Apply production tracking before opening the independent pose reference."""
    receipts = receipt_schedule(acquisition_ns)
    outcomes, rejections, feature_rates, inlier_rates = [], Counter(), [], []
    previous = None
    count = 0
    for num, frame in enumerate(frames):
        if num >= len(receipts):
            raise ReplayError("decoder: frame count exceeds published frontier")
        if num:
            result = tracker(previous, frame, intrinsics, int(receipts[num - 1]), int(receipts[num]))
            feature_rates.append(result.tracking_fraction)
            inlier_rates.append(result.inlier_fraction)
            if result.status == "relative":
                rotation, direction = np.asarray(result.rotation), np.asarray(result.translation_direction)
                if (
                    rotation.shape != (3, 3) or direction.shape != (3,)
                    or not np.isfinite(rotation).all() or not np.isfinite(direction).all()
                    or not np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-5)
                    or not np.isclose(np.linalg.det(rotation), 1.0, atol=1e-5)
                    or not np.isclose(np.linalg.norm(direction), 1.0, atol=1e-5)
                ):
                    raise ReplayError("tracking: invalid relative pose")
                outcomes.append((rotation.copy(), direction.copy()))
            else:
                if not isinstance(result.reason, str) or not result.reason.strip():
                    raise ReplayError("tracking: degraded outcome lacks reason")
                rejections[f"{result.status}:{result.reason}"] += 1
                outcomes.append(None)
        previous = frame
        count += 1
    if count != len(receipts):
        raise ReplayError(f"decoder: frame count {count} differs from the {len(receipts)} published frames")
    if not all(0 <= value <= 1 for value in feature_rates + inlier_rates):
        raise ReplayError("tracking: invalid reported quality")
    digest = sha256()
    for outcome in outcomes:
        digest.update(b"N" if outcome is None else b"Y" + np.concatenate(
            (outcome[0].ravel(), outcome[1])).astype("<f8").tobytes())
    return {
        "decoded_frames": count, "attempted_pairs": count - 1,
        "accepted_pairs": sum(answer is not None for answer in outcomes),
        "tracking_success_rate": sum(answer is not None for answer in outcomes) / len(outcomes),
        "feature_tracking_success_rate": _distribution(feature_rates),
        "inlier_fraction": _distribution(inlier_rates),
        "rejections": dict(sorted(rejections.items())), "outcomes": outcomes,
        "estimate_sha256_before_reference_access": digest.hexdigest(),
    }


def score_references(outcomes, poses):
    """Score accepted pairs only when both calibrated reference poses exist."""
    if poses.shape != (len(outcomes) + 1, 4, 4):
        raise ReplayError("reference: expected one optional pose per published image")
    present = np.isfinite(poses).all(axis=(1, 2))
    pair_missing = ~(present[:-1] & present[1:])
    angles, positions, baselines = [], [], []
    unavailable_accepted, unobservable_reference_baseline = 0, 0
    for index, outcome in enumerate(outcomes):
        if outcome is None:
            continue
        if pair_missing[index]:
            unavailable_accepted += 1
            continue
        before, after = poses[index:index + 2]
        world_to_camera = after[:3, :3].T
        expected_rotation = world_to_camera @ before[:3, :3]
        rotation, direction = outcome
        error = rotation @ expected_rotation.T
        angles.append(math.degrees(math.acos(np.clip((np.trace(error) - 1) / 2, -1, 1))))
        expected_delta = world_to_camera @ (before[:3, 3] - after[:3, 3])
        baseline = np.linalg.norm(expected_delta)
        if baseline <= np.finfo(float).eps:
            unobservable_reference_baseline += 1
            continue
        baselines.append(baseline)
        positions.append(float(np.linalg.norm(direction - expected_delta / baseline)))
    return {
        "reference_frames": int(present.sum()),
        "missing_reference_frame_indices": np.flatnonzero(~present).tolist(),
        "independent_reference_complete": bool(present.all()),
        "reference_pairs_missing": int(pair_missing.sum()),
        "reference_pairs_scored": len(angles),
        "accepted_pairs_missing_reference": unavailable_accepted,
        "pairs_without_reference_translation_baseline": unobservable_reference_baseline,
        "translation_pairs_scored": len(positions),
        "attitude_error_deg": _distribution(angles),
        "relative_position_error_unit_baseline": _distribution(positions),
        "publisher_reference_baseline_m": _distribution(baselines),
    }


def replay(archive_path, tracker=None):
    if archive_path.is_symlink():
        raise ReplayError("source: use the exact publisher ZIP, not a symlink")
    if tracker is None:
        from aerospatial_tools.VisualFrontend.aerial_frontend import estimate_aerial_pair
        tracker = estimate_aerial_pair
    source_parser = Path(__file__).resolve().parents[2] / "Scripts/Validation/qualify-sequence-truth.py"
    methods = runpy.run_path(str(source_parser))
    cv2.setNumThreads(1)
    with archive_path.open("rb") as verified, tempfile.TemporaryDirectory(prefix="public-aerial-") as work:
        contract = methods["verify_archive"](verified)
        if contract.digest != ARCHIVE_SHA256:
            raise ReplayError("source: use the pinned full EuRoC Vicon Room 1 01 archive")
        with ZipFile(verified) as archive:
            timeline = methods["rows"](archive, "cam0/data.csv")
            if len(timeline) != EXPECTED_FRAMES or any(files != [f"{ts}.png"] for ts, files in timeline):
                raise ReplayError("source: incomplete or malformed published camera frontier")
            stamps = np.asarray([stamp for stamp, _ in timeline], dtype=np.int64)
            receipt_input = stamps - stamps[0]
            paths = [f"mav0/cam0/data/{file[0]}" for _, file in timeline]
            camera, camera_to_body, calibration, _, size = methods["calibrate"](archive)
            fx, fy, cx, cy = camera
            intrinsics = np.array([[fx, 0., cx], [0., fy, cy], [0., 0., 1.]])
            compressed = Path(work) / "left.mp4"
            _encode(archive, paths, calibration[0], size, compressed)
            if not 0 < compressed.stat().st_size <= MAX_COMPRESSED_BYTES:
                raise ReplayError("encoder: invalid or excessive encoded file size")
            transport = _probe(compressed, len(stamps))
            with _ffmpeg("decoder", [
                "-threads", "1", "-i", str(compressed), "-f", "rawvideo", "-threads", "1",
                "-pix_fmt", "gray", "pipe:1",
            ]) as decoded:
                tracking = process_decoded(_decoded(decoded, size), receipt_input, intrinsics, tracker)
            poses = methods["references"](archive, stamps, camera_to_body, contract)
            scores = score_references(tracking.pop("outcomes"), poses)
    return {
        "replay_integrity": True, "hardware_attested": False,
        "source": contract.label, "publisher_url": SOURCE_URL, "rights": RIGHTS,
        "input_archive_sha256": ARCHIVE_SHA256, "source_frames": len(stamps),
        "source_timestamp_first_ns": str(stamps[0]), "source_timestamp_last_ns": str(stamps[-1]),
        "source_timestamp_frontier_sha256": sha256(stamps.astype("<i8").tobytes()).hexdigest(),
        "reference_source": "publisher Vicon/IMU smoother; unopened by tracker",
        "position_reference": "camera-relative translation chord on unit baseline; no metric scale",
        "image_source": "left camera rectified with publisher calibration",
        "host_receipt": "synthetic 80 ms bounded ±12 ms jitter on publisher exposure frontier",
        **transport, **tracking, **scores,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="pinned original EuRoC Vicon Room 1 01 ZIP")
    args = parser.parse_args(argv)
    try:
        evidence = replay(args.archive)
    except (ReplayError, OSError, BadZipFile, ValueError, ImportError, cv2.error) as error:
        evidence = {"replay_integrity": False, "failure": str(error)}
    print(json.dumps(evidence, allow_nan=False, sort_keys=True))
    return 0 if evidence["replay_integrity"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
