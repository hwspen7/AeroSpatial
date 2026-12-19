"""Fixed-resource native benchmark against an independently built pinned source."""

import io
import json
import math
from pathlib import Path, PurePosixPath
import os
import platform
import statistics
import subprocess
import tarfile
import tempfile


BASE = "7e1c86670652ae451160eccad84fa3cef25c3c5a"
SAMPLES = 50_000
ROUNDS = 5
ADDRESS_SPACE = 512 << 20
MAX_RSS = 64 << 20
MIN_THROUGHPUT = 20_000
MAX_TAIL_NS = 250_000
TAIL_NOISE_NS = 2_500
RELATIVE_THROUGHPUT = 0.80
RELATIVE_TAIL = 1.50
WORKLOADS = {"queue": (1024, 1024), "bus-fast": (8192, 8200),
             "bus-indexed": (8192, 8200), "bus-fanout": (1048576, 1049600)}
FIELDS = {"throughput_ops_s", "p95_ns", "p99_ns", "samples", "peak_rss_bytes",
          "payload_peak_bytes", "cpu_count", "address_space_bytes"}
NEGATIVE_REQUIRED = {"absolute-throughput", "absolute-p95", "absolute-p99",
                     "relative-throughput", "relative-p95", "relative-p99"}


def _run(command, *, cwd=None, timeout=15):
    result = subprocess.run(command, cwd=cwd, timeout=timeout, capture_output=True, text=True)
    if result.returncode:
        raise ValueError(f"{command[0]} exited {result.returncode}: {result.stderr.strip()[-3000:]}")
    return result.stdout


def measure(binary, workload, *, negative=False, cpu=None):
    if cpu is None:
        cpu = min(os.sched_getaffinity(0))
    command = [str(binary), str(cpu), workload]
    if negative:
        command.append("--negative-control")
    return _validate(workload, json.loads(_run(command)))


def _validate(workload, row):
    if not isinstance(row, dict) or set(row) != FIELDS:
        raise ValueError("benchmark receipt does not contain the complete metric set")
    if any(type(row[key]) is not int or row[key] < 1 for key in FIELDS - {"throughput_ops_s"}):
        raise ValueError("invalid native sample counters")
    throughput = row["throughput_ops_s"]
    if (type(throughput) not in (int, float) or not math.isfinite(throughput)
            or throughput <= 0 or row["p99_ns"] < row["p95_ns"]):
        raise ValueError("invalid native throughput or tail latency")
    minimum_peak, maximum_peak = WORKLOADS[workload]
    if (row["samples"] != SAMPLES or row["cpu_count"] != 1 or row["address_space_bytes"] != ADDRESS_SPACE
            or row["peak_rss_bytes"] > MAX_RSS
            or not minimum_peak <= row["payload_peak_bytes"] <= maximum_peak):
        raise ValueError("native resource card or payload accounting violated")
    return row


def _absolute(rows, prefix=""):
    failed = []
    if statistics.median(row["throughput_ops_s"] for row in rows) < MIN_THROUGHPUT:
        failed.append(prefix + "absolute-throughput")
    for name in ("p95", "p99"):
        if statistics.median(row[name + "_ns"] for row in rows) > MAX_TAIL_NS:
            failed.append(prefix + "absolute-" + name)
    return failed


def score(workload, baseline, candidate):
    if len(baseline) != ROUNDS or len(candidate) != ROUNDS:
        raise ValueError("matched five-round card required")
    for row in (*baseline, *candidate):
        _validate(workload, row)
    pairs = tuple(zip(baseline, candidate))
    ratio = statistics.median(new["throughput_ops_s"] / old["throughput_ops_s"] for old, new in pairs)
    failures = _absolute(baseline, "baseline-") + _absolute(candidate)
    if ratio < RELATIVE_THROUGHPUT:
        failures.append("relative-throughput")
    tail = {}
    for name in ("p95", "p99"):
        field = name + "_ns"
        # Ratio to the paired tail allowance, including the near-zero noise floor.
        tail[name] = statistics.median(
            new[field] / max(old[field] * RELATIVE_TAIL, old[field] + TAIL_NOISE_NS) for old, new in pairs)
        if tail[name] > 1:
            failures.append("relative-" + name)
    return dict(failures=failures, candidate_throughput_ratio=ratio, candidate_tail_budget_ratio=tail)


def _baseline_source(checkout, baseline):
    result = subprocess.run(["git", "archive", "--format=tar", BASE, "Kernel"], cwd=checkout,
                            check=True, timeout=30, capture_output=True)
    with tarfile.open(fileobj=io.BytesIO(result.stdout), mode="r:") as archive:
        for member in archive:
            path = PurePosixPath(member.name)
            if not path.parts or path.parts[0] != "Kernel" or ".." in path.parts:
                raise ValueError("unexpected path in pinned native archive")
            dest = baseline.joinpath(*path.parts)
            if member.isdir():
                dest.mkdir(parents=True, exist_ok=True)
            elif member.isfile():
                dest.parent.mkdir(parents=True, exist_ok=True)
                content = archive.extractfile(member)
                if content is None:
                    raise ValueError("unreadable pinned native source")
                with dest.open("xb") as file:
                    file.write(content.read())
            else:
                raise ValueError("unexpected archive member type")


def _build(harness, native_root, out):
    _run(["cmake", "-S", str(harness), "-B", str(out), "-DCMAKE_BUILD_TYPE=Release",
          "-DBUILD_TESTING=OFF", f"-DAEROSPATIAL_KERNEL={native_root}"], timeout=60)
    _run(["cmake", "--build", str(out), "--target", "aerospatial-regression-harness", "--parallel", "2"],
         timeout=240)
    return out / "aerospatial-regression-harness"


def _compare(baseline, candidate, cpu):
    results = {}
    for workload in WORKLOADS:
        raw = {"baseline": [], "candidate": []}
        scaled = []
        for index in range(ROUNDS):
            lanes = (("baseline", baseline), ("candidate", candidate))
            if index % 2:
                lanes = lanes[::-1]
            for lane, binary in lanes:
                raw[lane].append(measure(binary, workload, cpu=cpu))
        # Keep negative trials distinct from the normal matched runs.
        for _ in range(ROUNDS):
            scaled.append(measure(candidate, workload, negative=True, cpu=cpu))
        normal = score(workload, raw["baseline"], raw["candidate"])
        control = score(workload, raw["baseline"], scaled)
        results[workload] = dict(**raw, negative_control=scaled, comparison=normal,
                                 negative_rejections=control["failures"],
                                 negative_detected=NEGATIVE_REQUIRED.issubset(control["failures"]))
    return results


def qualify(checkout):
    if platform.system() != "Linux" or not hasattr(os, "sched_getaffinity"):
        raise ValueError("the fixed-resource benchmark card requires Linux affinity and RLIMIT_AS")
    checkout = Path(checkout).resolve()
    cpu = min(os.sched_getaffinity(0))
    harness = checkout / "Quality" / "Performance"
    with tempfile.TemporaryDirectory(prefix="native-benchmark-regression-") as path:
        scratch = Path(path)
        pristine = scratch / "pinned"
        _baseline_source(checkout, pristine)
        baseline = _build(harness, pristine / "Kernel", scratch / "baseline-build")
        candidate = _build(harness, checkout / "Kernel", scratch / "candidate-build")
        controls = {
            label: json.loads(_run([str(binary), str(cpu), "address-space-control"]))
            for label, binary in (("baseline", baseline), ("candidate", candidate))
        }
        expected_control = dict(allocation_denied=True, cpu_count=1, address_space_bytes=ADDRESS_SPACE)
        if any(report != expected_control for report in controls.values()):
            raise ValueError("hard-limit resource-exhaustion control was not observed")
        results = _compare(baseline, candidate, cpu)
        cache = (scratch / "candidate-build" / "CMakeCache.txt").read_text()
        compiler = next(line.split("=", 1)[1] for line in cache.splitlines()
                        if line.startswith("CMAKE_CXX_COMPILER:") and "=" in line)
        version = _run([compiler, "--version"]).splitlines()[0]
    return dict(passed=all(not row["comparison"]["failures"] and row["negative_detected"]
                           for row in results.values()),
                baseline_revision=BASE, compiler=version, machine=platform.machine(),
                os_release=platform.release(), cpu=cpu, cpu_count=1, rounds=ROUNDS,
                address_space_bytes=ADDRESS_SPACE, max_rss_bytes=MAX_RSS,
                limits=dict(min_throughput_ops_s=MIN_THROUGHPUT, max_tail_ns=MAX_TAIL_NS,
                            relative_throughput=RELATIVE_THROUGHPUT, relative_tail=RELATIVE_TAIL,
                            tail_noise_ns=TAIL_NOISE_NS),
                address_space_control=controls, workloads=results)
