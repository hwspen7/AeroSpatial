"""Measure durable mapping phases using analytic and recorded optical motion."""
import argparse
from hashlib import sha256
import json
import os
import platform
import re
from pathlib import Path
import runpy
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from zipfile import BadZipFile, ZipFile

import numpy as np

from aerospatial_tools.metric_slam import MetricMap
from aerospatial_tools.online_map_merge import merge_sessions
from aerospatial_tools.submap_alignment import _snapshot
from aerospatial_tools.submap_catalog import SubmapCatalog
from aerospatial_tools.VisualQualification.long_route import _route
from .large_map_scale import MAX_MAP_ERROR_M, MAX_MERGE_NS, MAX_RSS, digest, peak_rss

MAX_REOPEN_NS = 1_000_000_000
MAX_COMMIT_NS = MAX_REOPEN_NS
MAX_COMMIT_TAIL_NS = 150_000_000
WORKER_TIMEOUT_SECONDS = 90
POINTS_PER_STATION = 32
ARCHIVE_SHA256 = "0cf5d44baf7aac5d6d705dfb6c5abdd097139bc95aa252dc0c00c66d479ebfc2"
EXPECTED_RECORDED_FRAMES = 1710
CALIBRATION = "known-camera-metric"
NAMES = ("source", "target")


def recorded_route(path):
    """Read the pinned optical motion, not fused pose estimates or images."""
    methods = runpy.run_path(str(Path(__file__).resolve().parents[2] /
                                 "Scripts/Validation/qualify-sequence-truth.py"))
    path = Path(path)
    if path.is_symlink():
        raise ValueError("require the original recorded archive")
    try:
        with path.open("rb") as stream:
            source = methods["verify_archive"](stream)
            if source.digest != ARCHIVE_SHA256:
                raise ValueError("recorded route requires the pinned Medium archive")
            with ZipFile(stream) as archive:
                rows = methods["rows"]
                times, _, _ = methods["stereo_frontier"](
                    rows(archive, "cam0/data.csv"), rows(archive, "cam1/data.csv"),
                    allowed_right_only=source.right_only)
                calibration = methods["calibrate"](archive)
                poses = methods["references"](archive, times, calibration[1], source)
    except (BadZipFile, KeyError) as exc:
        raise ValueError("invalid recorded route archive") from exc
    if len(times) != EXPECTED_RECORDED_FRAMES or not np.isfinite(poses).all():
        raise ValueError("recorded motion requires the complete independent optical frontier")
    return times, poses


def _analytic_route():
    points = _route()
    poses = np.repeat(np.eye(4)[None], len(points), axis=0)
    poses[:, :3, 3] = points
    return (np.arange(len(points), dtype=np.int64) + 1) * 1_000_000_000, poses


def _recorded_cell(poses):
    # The optical path's enclosing box and the 1 m landmark station cube
    # bound the diameter in any rigid output frame, independently of the map.
    diameter = np.linalg.norm(np.ptp(poses[:, :3, 3], axis=0)) + np.sqrt(3.)
    edge = max(3., float(np.ceil(diameter)))
    if edge > 100.:
        raise ValueError("indoor optical route exceeds the catalog cell envelope")
    return edge


def _load(root):
    with np.load(root / "motion.npz", allow_pickle=False) as npz:
        time, pose, stride, cell = (npz[k] for k in ("time", "pose", "stride", "cell"))
    if (time.ndim != 1 or time.dtype.kind != "i" or not 161 <= len(time) <= EXPECTED_RECORDED_FRAMES
            or np.any(time <= 0) or np.any(time[1:] <= time[:-1])
            or pose.shape != (len(time), 4, 4) or not np.isfinite(pose).all()
            or (int(stride), len(time)) not in ((2, 161), (10, EXPECTED_RECORDED_FRAMES))
            or float(cell) != (100. if int(stride) == 2 else _recorded_cell(pose))):
        raise ValueError("invalid derived route motion")
    return time.tolist(), pose, int(stride), float(cell)


def _landmarks(poses, stride):
    """Build independent, noise-free known world points and stable identities."""
    rng = np.random.default_rng(6619)
    return np.asarray([pose[:3, 3] + rng.uniform((.25,.25,4.), (1.25,1.25,5.),
                      (POINTS_PER_STATION, 3)) for pose in poses[::stride]])


def _stations(index, stride, stations):
    center = index // stride
    return range(max(0, center - 1), min(stations, center + 2))


def _sessions(count, stride):
    mid = count // 2
    overlap = ((count + 20 * stride - 1) // (20 * stride)) * stride
    return range(0, mid + overlap), range(mid - overlap, count)


def _local(points, pose):
    return (points - pose[:3, 3]) @ pose[:3, :3]


def _word(point_id):
    return sha256(point_id.encode("ascii")).digest()


def _visible(first, last, stride, world):
    left = _stations(first, stride, len(world)).start
    right = _stations(last, stride, len(world)).stop
    return {f"point-{station}-{i}": point for station in range(left, right)
            for i, point in enumerate(world[station])}


def _durable_digest(path):
    # A WAL commit can change durable state without rewriting the main file.
    # The shared-memory index contains transient coordination, not commits.
    path = Path(path)
    wal = path.with_name(path.name + "-wal")
    return digest(path), digest(wal) if wal.exists() else None


def _refuse(path, operation, kind, message):
    before = _durable_digest(path)
    try:
        operation()
    except kind as exc:
        if message not in str(exc):
            raise
    else:
        raise ValueError("long-route fault was accepted")
    if before != _durable_digest(path):
        raise ValueError("rejected long-route operation changed durable bytes")


def _observe(mapping, time, pose, expected):
    local = np.asarray(tuple(expected.values()))
    coords = dict(zip(expected, _local(local, pose)))
    words = {k: _word(k) for k in expected}
    t = perf_counter_ns()
    mapping.observe(time, coords, descriptors=words)
    return perf_counter_ns() - t


def _incremental(root):
    times, poses, stride, cell = _load(root)
    world = _landmarks(poses, stride)
    delays, refusals = [], []
    start = perf_counter_ns()
    for name, frames in zip(NAMES, _sessions(len(times), stride)):
        path = root / f"{name}.sqlite"
        max_points = len(_visible(frames.start, frames.stop - 1, stride, world))
        # Qualify the production SDK's durable map writer, including reopen.
        # FULL synchronous WAL acknowledges each observation only after commit.
        options = dict(max_points=max_points, max_frames=len(frames) + 1, max_rss_bytes=MAX_RSS,
                       durable_wal=True)
        midpoint = frames.start + len(frames) // 2
        for part in (range(frames.start, midpoint), range(midpoint, frames.stop)):
            with MetricMap(path, CALIBRATION, **options) as mapping:
                journal = mapping.db.execute("PRAGMA journal_mode").fetchone()[0]
                synchronous = mapping.db.execute("PRAGMA synchronous").fetchone()[0]
                if journal != "wal" or synchronous != 2:
                    raise ValueError("durable route requires FULL synchronous WAL")
                for i in part:
                    visible = _visible(i, i, stride, world)
                    delays.append(_observe(mapping, times[i], poses[i], visible))
                if name == "source" and part.start == frames.start:
                    sample = dict(zip(visible, _local(np.asarray(tuple(visible.values())), poses[i])))
                    _refuse(path, lambda: mapping.observe(times[i], sample), ValueError, "out of order")
                    bad = dict(sample)
                    bad[next(iter(bad))] = (np.nan, 1., 1.)
                    _refuse(path, lambda: mapping.observe(times[i + 1], bad), ValueError, "invalid metric")
                    refusals += ["stale", "nonfinite"]
                    closed, old_sample = mapping, sample
            if name == "source" and part.start == frames.start:
                _refuse(path, lambda: closed.observe(times[i+1], old_sample), sqlite3.ProgrammingError,
                        "closed database")
                refusals.append("disconnected")
        if name == "source":
            with MetricMap(path, CALIBRATION, **options) as mapping:
                full = _visible(i, i, stride, world)
                over = dict(zip(full, _local(np.asarray(tuple(full.values())), poses[i])))
                over["unexpected-capacity"] = (0., 0., 8.)
                _refuse(path, lambda: mapping.observe(times[i+1], over), ValueError, "landmark capacity")
                refusals.append("capacity")
    with SubmapCatalog(root / "catalog.sqlite") as catalog:
        for name in NAMES:
            catalog.add(root / f"{name}.sqlite", session_id=name, frame_id=f"camera-{name}",
                        calibration=CALIBRATION, cell_m=cell)
    elapsed = perf_counter_ns() - start
    delays.sort()
    p99 = delays[(99 * len(delays) + 99) // 100 - 1]
    return dict(elapsed_ns=elapsed, commit_max_ns=delays[-1], commit_p99_ns=p99,
                journal_mode=journal, synchronous=synchronous,
                committed_observations=len(delays), refusals=refusals,
                passed=p99 <= MAX_COMMIT_TAIL_NS and delays[-1] <= MAX_COMMIT_NS)


def _merge(root):
    _, poses, stride, _ = _load(root)
    a, b = _sessions(len(poses), stride)
    src, dst = poses[a.start], poses[b.start]
    catalog = root / "catalog.sqlite"
    proof_file = root / "registration.json"
    with SubmapCatalog(catalog, require_existing=True) as store:
        sa = _snapshot(store.db, "source")[2]
        sb = _snapshot(store.db, "target")[2]
        rng = np.random.default_rng(9221)
        controls = rng.uniform(-1., 1., (24, 3))
        # Held-out controls have no map point identity or observations.
        proof = dict(schema="aerospatial.independent-map-registration/1", units="meters",
                     source_frame="camera-source", target_frame="camera-target",
                     source_snapshot=sa, target_snapshot=sb,
                     references=[dict(id=f"control-{i}", role="fit" if i < 12 else "holdout",
                                      source=_local(x, src).tolist(), target=_local(x, dst).tolist())
                                 for i, x in enumerate(controls)])
        proof_file.write_text(json.dumps(proof, allow_nan=False), encoding="utf-8")
        options = dict(expected_source_snapshot=sa, expected_target_snapshot=sb,
                       registration_sha256=digest(proof_file))

        def merge(**extras):
            return merge_sessions(store, *NAMES, proof_file, **(options | extras))

        _refuse(catalog, lambda: merge(deadline_ns=perf_counter_ns()), TimeoutError, "deadline")
        _refuse(catalog, lambda: merge(registration_sha256="0"*64), ValueError, "digest mismatch")
        _refuse(catalog, lambda: merge(expected_source_snapshot="0"*64), ValueError, "exact requested snapshots")
        _refuse(catalog, lambda: merge(maximum_landmarks=24), ValueError, "landmark capacity")
        start = perf_counter_ns()
        result = merge(deadline_ns=start + MAX_MERGE_NS)
        elapsed = perf_counter_ns() - start
    return dict(elapsed_ns=elapsed, added_landmarks=result["new_landmarks"],
                common_landmarks=result["common_landmarks"], snapshot=result["target_snapshot"],
                refusals=["timeout", "corrupt-registration", "stale-snapshot", "capacity"],
                passed=elapsed <= MAX_MERGE_NS)


def _verify_map(path, expected_times, expected_pose, selected):
    from contextlib import closing
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as connection:
        connection.execute("BEGIN")
        if connection.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise ValueError("damaged reopened metric map")
        rows = connection.execute("SELECT time_ns,x,y,z,rotation FROM metric_poses ORDER BY time_ns").fetchall()
        if [row[0] for row in rows] != expected_times:
            raise ValueError("reopened trajectory exposure frontier changed")
        observed = np.asarray([row[1:4] for row in rows])
        expected = _local(expected_pose[selected, :3, 3], expected_pose[selected.start])
        error = float(np.max(np.linalg.norm(expected - observed, axis=1)))
        if not np.isfinite(error) or error > MAX_MAP_ERROR_M:
            raise ValueError("reopened trajectory position differs from analytic geometry")
    matrices = [row[4] for row in rows]
    if any(type(matrix) is not bytes or len(matrix) != 72 for matrix in matrices):
        raise ValueError("invalid reopened trajectory rotation")
    observed_axes = np.asarray([np.frombuffer(matrix, dtype="<f8").reshape(3, 3)
                                for matrix in matrices])
    expected_axes = expected_pose[selected.start, :3, :3].T @ expected_pose[selected, :3, :3]
    # Measure the endpoint error of each one-metre basis vector.
    axis_error = float(np.max(np.linalg.norm(expected_axes - observed_axes, axis=1)))
    if not np.isfinite(axis_error) or axis_error > MAX_MAP_ERROR_M:
        raise ValueError("reopened trajectory orientation differs from analytic geometry")
    return error, axis_error


def _reopen(root):
    times, poses, stride, _ = _load(root)
    source, target = _sessions(len(poses), stride)
    world = _landmarks(poses, stride)
    expect_a = {_word(k): _local(point, poses[source.start])
                for k, point in _visible(source.start, source.stop - 1, stride, world).items()}
    union = _visible(source.start, target.stop - 1, stride, world)
    expect_b = {_word(k): _local(point, poses[target.start]) for k, point in union.items()}
    start = perf_counter_ns()
    errors = [_verify_map(root / f"{name}.sqlite", times[frames.start:frames.stop], poses, frames)
              for name, frames in zip(NAMES, (source, target))]
    position_error, axis_error = map(max, zip(*errors))
    with SubmapCatalog(root / "catalog.sqlite", read_only=True, require_existing=True) as store:
        _, _, source_hash, source_cloud, source_words = _snapshot(store.db, "source")
        _, _, target_hash, target_cloud, target_words = _snapshot(store.db, "target")
        integrity = store.db.execute("PRAGMA integrity_check").fetchone()
        lineage = store.db.execute("SELECT source_digest,merged_digest FROM map_merge").fetchall()
        if integrity != ("ok",) or lineage != [(bytes.fromhex(source_hash), bytes.fromhex(target_hash))]:
            raise ValueError("merged catalog did not preserve source lineage")
    elapsed = perf_counter_ns() - start

    def measure(cloud, words, expected):
        words = list(map(bytes, words))
        if set(words) != expected.keys() or len(words) != len(set(words)):
            raise ValueError("durable geometry lost or duplicated landmark identities")
        return float(np.max(np.linalg.norm(cloud - np.asarray([expected[w] for w in words]), axis=1)))

    error = max(measure(source_cloud, source_words, expect_a), measure(target_cloud, target_words, expect_b))
    return dict(elapsed_ns=elapsed, verified_frames=len(poses), verified_landmarks=len(target_cloud),
                missing_landmarks=0, snapshot=target_hash, max_map_error_m=error,
                max_position_error_m=position_error, max_one_m_axis_error_m=axis_error,
                passed=error <= MAX_MAP_ERROR_M and elapsed <= MAX_REOPEN_NS)


_PHASES = {"incremental": _incremental, "merge": _merge, "reopen": _reopen}


def _worker(phase, root):
    report = _PHASES[phase](root)
    if platform.system() == "Linux":
        # getrusage may carry a higher parent's resident high-water into an
        # exec. VmHWM is tied to the fresh address space of this phase worker.
        with open("/proc/self/status", "rb") as stream:
            record = re.search(rb"(?m)^VmHWM:\s+([0-9]+) kB$", stream.read(64 * 1024))
        if record is None or int(record[1]) <= 0:
            raise ValueError("kernel worker memory high-water unavailable")
        memory, counter = int(record[1]) * 1024, "linux-vm-hwm"
    else:
        memory, counter = peak_rss(), "platform-process-high-water"
    report.update(pid=os.getpid(), peak_rss_bytes=memory, peak_rss_counter=counter,
                  passed=report["passed"] and memory <= MAX_RSS)
    return report


def _phase(phase, root):
    process = subprocess.run(
        [sys.executable, "-c", "import json,sys; from pathlib import Path;"
         "from aerospatial_tools.MapQualification.long_route_scale import _worker;"
         "print(json.dumps(_worker(sys.argv[1], Path(sys.argv[2])), sort_keys=True, allow_nan=False))",
         phase, str(root)], capture_output=True, text=True, check=False, timeout=WORKER_TIMEOUT_SECONDS,
        env=dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1"))
    if process.returncode:
        raise ValueError(f"{phase} worker failed: {process.stderr[-2000:].strip()}")
    report = json.loads(process.stdout)
    if report.get("passed") is not True:
        raise ValueError(f"{phase} exceeds the frozen route limits: {report}")
    return report


def _prepare(root, archive):
    # Decoding and optical reference intake are distinct from mapping
    # measurements. Avoid loading CV/scientific reference readers in the
    # parent that launches fresh phase workers.
    if archive is None:
        times, poses = _analytic_route()
        stride, cell = 2, 100.
        source = dict(kind="analytic-motion-analytic-geometry", hardware_attested=False)
    else:
        times, poses = recorded_route(archive)
        stride, cell = 10, _recorded_cell(poses)
        source = dict(kind="recorded-optical-motion-analytic-geometry", hardware_attested=False,
                      dataset="EuRoC MAV Vicon Room 1 02 medium", archive_sha256=ARCHIVE_SHA256,
                      rights="In Copyright - Non-Commercial Use Permitted")
    source.update(frames=len(times), catalog_cell_m=cell,
                  distance_m=float(np.linalg.norm(np.diff(poses[:, :3, 3], axis=0), axis=1).sum()))
    np.savez(root / "motion.npz", time=times, pose=poses, stride=stride, cell=cell)
    return source


def run_route(archive=None):
    with TemporaryDirectory(prefix="aerospatial-long-map-") as workspace:
        root = Path(workspace)
        maker = subprocess.run(
            [sys.executable, "-c", "import json,sys; from pathlib import Path;"
             "from aerospatial_tools.MapQualification.long_route_scale import _prepare;"
             "print(json.dumps(_prepare(Path(sys.argv[1]), "
             "Path(sys.argv[2]) if len(sys.argv)>2 else None), allow_nan=False))",
             str(root)] + ([str(archive)] if archive is not None else []),
            capture_output=True, text=True, check=False, timeout=WORKER_TIMEOUT_SECONDS,
            env=dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1"))
        if maker.returncode:
            raise ValueError(f"route preparation failed: {maker.stderr[-2000:].strip()}")
        source = json.loads(maker.stdout)
        phases = {phase: _phase(phase, root) for phase in _PHASES}
    if phases["merge"]["snapshot"] != phases["reopen"]["snapshot"]:
        raise ValueError("reopened catalog did not retain the acknowledged merge")
    return dict(passed=True, source=source, phases=phases,
                limits=dict(peak_rss_bytes=MAX_RSS, commit_p99_ns=MAX_COMMIT_TAIL_NS,
                            commit_max_ns=MAX_COMMIT_NS, reopen_ns=MAX_REOPEN_NS,
                            merge_ns=MAX_MERGE_NS, map_error_m=MAX_MAP_ERROR_M))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recorded-archive", type=Path,
                        help="publisher-pinned EuRoC Medium; includes a second analytic comparison")
    options = parser.parse_args(argv)
    try:
        result = dict(passed=True, analytic=run_route())
        if options.recorded_archive is not None:
            result["recorded"] = run_route(options.recorded_archive)
    except (ValueError, OSError, ImportError, subprocess.TimeoutExpired) as exc:
        result = dict(passed=False, reason=str(exc))
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
