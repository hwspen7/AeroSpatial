"""Private isolated worker: decode stereo, estimate metric poses, and durably commit."""
from contextlib import contextmanager
from errno import ENOMEM
import json
import mmap
import os
from pathlib import Path
import resource
import re
import runpy
import sqlite3
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns, sleep
from zipfile import ZipFile

from aerospatial_tools.minimum_device_workload import (
    ADDRESS_SPACE_BYTES, FIXTURE_PAIRS, FIXTURE_WATTS, IMU_PERIOD_NS,
    NATIVE_PAIRS, PERIOD_NS, PackageTelemetry, installed_memory, prefetched_frames,
)

STEREO_WIDTH, STEREO_HEIGHT = 752, 480


def constrain():
    allowed = sorted(os.sched_getaffinity(0))[:2]
    if not allowed:
        raise RuntimeError("no CPU affinity authority")
    os.sched_setaffinity(0, allowed)
    if set(allowed) != os.sched_getaffinity(0):
        raise RuntimeError("requested CPU restrictions did not take effect")
    soft, hard = resource.getrlimit(resource.RLIMIT_AS)
    caps = [ADDRESS_SPACE_BYTES, *(x for x in (soft, hard) if x != resource.RLIM_INFINITY)]
    cap = min(caps)
    resource.setrlimit(resource.RLIMIT_AS, (cap, cap))
    if resource.getrlimit(resource.RLIMIT_AS) != (cap, cap):
        raise RuntimeError("requested address-space restrictions did not take effect")
    # Map without touching data: a successful map would prove the configured
    # hard cap was not actually applied. This never physically allocates 2 GiB.
    try:
        with mmap.mmap(-1, cap + mmap.PAGESIZE):
            pass
    except (OSError, MemoryError) as error:
        if isinstance(error, OSError) and error.errno != ENOMEM:
            raise
    else:
        raise RuntimeError("kernel allowed allocation above the hard address-space cap")
    return allowed, cap


def check_hardware():
    info = Path("/proc/cpuinfo").read_text(encoding="ascii")
    models = {value.strip() for line in info.splitlines() if line.startswith("model name")
              for key, _, value in (line.partition(":"),)}
    if not models or not all(re.search(r"\bIntel\(R\) Core\(TM\) i3-12100(?:\s|$)", model)
                             for model in models):
        raise ValueError("native reference requires the published Intel Core i3-12100 CPU")
    if any("hypervisor" in line.split() for line in info.splitlines() if line.startswith("flags")):
        raise ValueError("native hardware measurement refuses virtualized CPU evidence")
    if os.path.exists("/sys/hypervisor/type"):
        raise ValueError("native hardware measurement refuses a virtualized host")
    with Path("/sys/firmware/dmi/tables/DMI").open("rb") as table:
        memory_bytes = installed_memory(table.read(2**20+1))
    if memory_bytes < ADDRESS_SPACE_BYTES * 2:
        raise ValueError("native reference requires 4 GiB of installed memory")
    topology = Path("/sys/devices/system/cpu")
    cores = {(cpu/"topology/physical_package_id").read_text().strip() + ":" +
             (cpu/"topology/core_id").read_text().strip()
             for cpu in topology.glob("cpu[0-9]*")
             if (cpu/"topology/core_id").exists()}
    if len(cores) < 4:
        raise ValueError("native reference requires four physical cores")
    return sorted(models), memory_bytes


def simulated_input():
    """Pinned generator; only sensor inputs and power/thermal channels are simulated."""
    import cv2
    import numpy as np
    from aerospatial_tools.incremental_vio import CalibratedFrame, StereoObservation

    origin = 2_000_000_000
    ext = np.eye(4)
    calib = [440.0, 440.0, STEREO_WIDTH/2, STEREO_HEIGHT/2]
    picture = np.random.default_rng(159).integers(
        0, 256, (STEREO_HEIGHT, STEREO_WIDTH), dtype=np.uint8)
    picture = cv2.GaussianBlur(picture, (3, 3), 0)
    encoded = tuple(cv2.imencode(".png", image)[1]
                    for image in (picture, np.roll(picture, -16, axis=1)))
    def frame(index):
        ts = origin + index * PERIOD_NS
        left, right = (cv2.imdecode(image, cv2.IMREAD_GRAYSCALE) for image in encoded)
        if any(x is None or x.shape != (STEREO_HEIGHT, STEREO_WIDTH) for x in (left, right)):
            raise ValueError("invalid paired grayscale input")
        return CalibratedFrame(ts, ts, 100_000, left, ext, None,
                               StereoObservation(right, ts, 100_000))
    stamps = np.arange(origin, origin+(FIXTURE_PAIRS+1)*PERIOD_NS+IMU_PERIOD_NS,
                       IMU_PERIOD_NS, dtype=np.int64)
    readings = np.zeros((len(stamps), 6))
    readings[:, 2] = 9.80665
    return frame, calib, .12, ext, np.zeros(3), np.zeros(6), stamps, readings


@contextmanager
def recorded_input(path):
    """Pin before reading and use only original EuRoC sensor rows, never truth."""
    import numpy as np
    gate = runpy.run_path(str(Path.cwd()/"Scripts/Validation/qualify-sequence-truth.py"))
    with path.open("rb") as stream:
        contract = gate["verify_archive"](stream)
        if contract != gate["LEGACY"]:
            raise ValueError("minimum-device native workload requires the exact pinned V1_01_easy archive")
        with ZipFile(stream) as archive:
            left, right = (gate["rows"](archive, f"cam{i}/data.csv", limit=20_000) for i in (0, 1))
            source, names, _ = gate["stereo_frontier"](left, right)
            origin = int(source[0])-2_000_000_000
            exposures = source-origin
            imu_rows = gate["rows"](archive, "imu0/data.csv")
            stamps = np.array([stamp-origin for stamp, _ in imu_rows], dtype=np.int64)
            readings = np.array([row for _, row in imu_rows], float)[:,[3,4,5,0,1,2]]
            intrinsics, ext, maps, baseline, size = gate["calibrate"](archive)
            if size != (STEREO_WIDTH, STEREO_HEIGHT) or len(exposures) <= NATIVE_PAIRS:
                raise ValueError("recorded workload dimensions or duration differ from contract")
            decode = gate["frame_reader"](archive, exposures, names, ext, maps, size)
            try:
                body, velocity, bias = gate["initialize"](stamps, readings, int(exposures[0]))
            except ValueError:
                prefix = gate["visual_prefix"](decode, exposures, intrinsics, baseline, ext)
                body, velocity, bias = gate["initialize_moving"](stamps, readings, exposures[:len(prefix)], prefix)
            readings[1:] = (readings[1:] + readings[:-1]) * .5
            yield decode, intrinsics, baseline, body, velocity, bias, stamps, readings


def run_workload(inputs, expected, cpu, native):
    import cv2
    import numpy as np
    from aerospatial_tools.camera_replay import tracks
    from aerospatial_tools.incremental_vio import IncrementalVIO
    from aerospatial_tools.tracking_status import VisualTrackingLost
    from aerospatial_tools.Performance.minimum_device_store import DurablePoseStore

    cv2.setNumThreads(1)
    cv2.setRNGSeed(159)
    frame, intrinsics, baseline, body, velocity, bias, imu_ns, imu = inputs
    anchor = frame(0)
    worker = IncrementalVIO(intrinsics, anchor, body, velocity, bias, tracks, stereo_baseline_m=baseline)
    completion = [None] * expected
    diagnostics = os.environ.get("AEROSPATIAL_MINIMUM_DEVICE_TIMINGS") == "1"
    timing_rows = [None] * expected if diagnostics else None
    decode_rows = [None] * expected if diagnostics else None
    estimator_rows = [None] * expected if diagnostics else None
    transactions = [] if diagnostics else None

    def observed_frame(index):
        decoding = perf_counter_ns()
        value = frame(index)
        decode_rows[index-1] = (decoding, perf_counter_ns())
        return value

    if diagnostics:
        from aerospatial_tools.Performance.minimum_device_timing import runtime_counters, timing_summary

    with TemporaryDirectory(prefix="minimum-device-") as directory:
        target = Path(directory) / "poses.sqlite"
        def committed(index, durable):
            completion[index] = durable-start
            if diagnostics:
                timing_rows[index] = (start+index*PERIOD_NS, *decode_rows[index],
                                      *estimator_rows[index], durable)

        def observe_transaction(count, started, durable):
            transactions.append((count, durable-started))

        with DurablePoseStore(target, committed,
                              observe_transaction=observe_transaction if diagnostics else None) as writer:
            sensor = PackageTelemetry(Path("/sys"), cpu) if native else None
            before = runtime_counters() if diagnostics else None
            start = perf_counter_ns()
            with prefetched_frames(observed_frame if diagnostics else frame, expected, start) as frames:
                for index, incoming in enumerate(frames):
                    lo = max(0, np.searchsorted(imu_ns, anchor.exposure_ns, side="right")-1)
                    hi = np.searchsorted(imu_ns, incoming.exposure_ns, side="left")+1
                    estimating = perf_counter_ns() if diagnostics else None
                    try:
                        poses, _ = worker.advance([incoming], imu_ns[lo:hi], imu[lo:hi])
                    except VisualTrackingLost:
                        pass
                    else:
                        estimated = perf_counter_ns() if diagnostics else None
                        matrix = np.asarray(poses[0], dtype="<f8")
                        if matrix.shape != (4,4) or not np.isfinite(matrix).all():
                            raise ValueError("invalid metric pose")
                        if diagnostics:
                            estimator_rows[index] = (estimating, estimated)
                        # Use the original slot clock; delayed poses cannot extend
                        # the coalescing window. Leave half a period for the commit.
                        cutoff = start + index*PERIOD_NS + 3*PERIOD_NS//2
                        writer.submit((index, incoming.exposure_ns, matrix.tobytes()),
                                      coalesce_until_ns=cutoff)
                        anchor = incoming
                    if sensor is not None:
                        sensor.update()
            writer.flush()
            wait = start + expected * PERIOD_NS - perf_counter_ns()
            if wait > 0:
                sleep(wait/1e9)
            if sensor is not None:
                sensor.update()
            interval = perf_counter_ns()-start
            after = runtime_counters() if diagnostics else None
        db = sqlite3.connect(target.as_uri()+"?mode=ro", uri=True)
        try:
            durable_rows, minimum_matrix_bytes = db.execute(
                "SELECT count(*), min(length(matrix)) FROM pose").fetchone()
            if minimum_matrix_bytes != 128 or durable_rows != sum(x is not None for x in completion):
                raise ValueError("durable pose store is missing or malformed")
        finally:
            db.close()
    if sensor is not None and sensor.total_energy <= 0:
        raise ValueError("package RAPL reported no energy use during the workload")
    energy = sensor.total_energy if sensor is not None else FIXTURE_WATTS * interval // 1000
    result = dict(completion_ns=completion, durable_rows=durable_rows,
                peak_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,
                energy_uj=energy, throttle_events=sensor.total_events if sensor is not None else 0,
                telemetry_interval_ns=interval)
    if diagnostics:
        report = timing_summary(timing_rows, before, after)
        report["sqlite_transactions"] = dict(count=len(transactions),
            rows=sum(count for count, _ in transactions),
            max_ns=max((duration for _, duration in transactions), default=0))
        result["timing_diagnostics"] = report
    return result


def main():
    native = len(sys.argv) == 2
    model, physical_memory = check_hardware() if native else (None, None)
    cpus, memory_cap = constrain()
    if native:
        with recorded_input(Path(sys.argv[1])) as inputs:
            trace = run_workload(inputs, NATIVE_PAIRS, cpus[0], True)
    else:
        trace = run_workload(simulated_input(), FIXTURE_PAIRS, cpus[0], False)
    trace["evidence"] = dict(
        cpu_affinity=cpus, address_space_cap_bytes=memory_cap,
        os_limits="linux-affinity-and-rlimit-as",
        power_source="kernel-package-rapl" if native else "simulated-telemetry",
        thermal_source="kernel-package-throttle-counter" if native else "simulated-telemetry",
        allocation_above_cap_refused=True,
        container_pid=os.getpid() if not native else None,
        container_namespaces=(
            {name: os.readlink(f"/proc/self/ns/{name}") for name in ("pid", "user", "mnt", "ipc", "uts")}
            if not native else None),
        processor=model, physical_memory_bytes=physical_memory, camera_hz=20, imu_hz=200,
        stereo_size=[STEREO_WIDTH, STEREO_HEIGHT], committed_pairs=trace["durable_rows"],
        archive="pinned-euroc-vicon-room-easy" if native else None,
        archive_sha256="a920fe5b5e69a6ad19b32f1cfaf90ac2f59d45dfd1ca18cc9722e07684ba45fa" if native else None,
    )
    print(json.dumps(trace, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
