"""Fixed minimum-device qualification: bounded fixture or native recorded capture."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
import platform
import signal
import shutil
import subprocess
import struct
import sys
from time import perf_counter_ns, sleep

PERIOD_NS = 50_000_000
MAX_POSE_LATENCY_NS = 3 * PERIOD_NS
IMU_PERIOD_NS = PERIOD_NS // 10
FIXTURE_PAIRS = 120
NATIVE_PAIRS = 1200
ADDRESS_SPACE_BYTES = 2 * 1024**3
RSS_BYTES = ADDRESS_SPACE_BYTES // 2
FIXTURE_WATTS = 25
MAX_PACKAGE_WATTS = 60


def _integer(value, label, *, minimum=0):
    if type(value) is not int or not minimum <= value < (1 << 63):
        raise ValueError(f"invalid {label}")
    return value


def evaluate(trace, *, expected):
    """Score complete per-emission observations, not caller-supplied percentiles."""
    if expected not in (FIXTURE_PAIRS, NATIVE_PAIRS):
        raise ValueError("unknown workload size")
    points = trace["completion_ns"]
    if not isinstance(points, list) or len(points) != expected:
        raise ValueError("observation trace disconnected or incomplete")
    latencies = []
    dropped = 0
    previous = -1
    for i, completed in enumerate(points):
        if completed is None:
            dropped += 1
            continue
        _integer(completed, "completion timestamp", minimum=i * PERIOD_NS)
        if completed <= previous:
            raise ValueError("completion timestamps regress")
        previous = completed
        elapsed = completed - i * PERIOD_NS
        latencies.append(elapsed)
        dropped += elapsed > MAX_POSE_LATENCY_NS
    if not latencies or _integer(trace["durable_rows"], "durable row count") != len(latencies):
        raise ValueError("committed poses do not match the timing trace")
    sorted_latencies = sorted(latencies)
    p95, p99 = (sorted_latencies[math.ceil(rank * len(latencies) / 100)-1]
                for rank in (95, 99))
    rss = _integer(trace["peak_rss_bytes"], "peak RSS", minimum=1)
    energy = _integer(trace["energy_uj"], "package energy")
    events = _integer(trace["throttle_events"], "thermal event count")
    telemetry_ns = _integer(trace.get("telemetry_interval_ns", expected * PERIOD_NS),
                            "telemetry duration", minimum=expected * PERIOD_NS)
    if telemetry_ns > expected * PERIOD_NS + 3 * PERIOD_NS:
        raise ValueError("package telemetry sampling interval exceeded workload bound")
    power = energy * 1000 / telemetry_ns
    fps = (expected - dropped) * 1_000_000_000 / (expected * PERIOD_NS)
    checks = dict(p95=p95 <= 2 * PERIOD_NS, p99=p99 <= MAX_POSE_LATENCY_NS,
                  fps=fps >= 19.8, drops=100 * dropped <= expected,
                  rss=rss <= RSS_BYTES, power=power <= MAX_PACKAGE_WATTS, thermal=events == 0)
    return dict(passed=all(checks.values()), checks=checks, expected_pairs=expected,
                p95_ms=p95/1e6, p99_ms=p99/1e6, effective_fps=fps, peak_rss_bytes=rss,
                average_package_watts=power, thermal_throttle_events=events, dropped_frames=dropped)


def installed_memory(table):
    """Sum populated SMBIOS type-17 structures with valid bounded lengths."""
    offset, total = 0, 0
    if not 4 <= len(table) <= 2**20:
        raise ValueError("invalid SMBIOS table size")
    while offset + 4 <= len(table):
        kind, length = table[offset:offset+2]
        end = offset+length
        if length < 4 or end > len(table):
            raise ValueError("malformed SMBIOS record")
        next_strings = table.find(b"\0\0", end)
        if next_strings < 0:
            raise ValueError("SMBIOS record has no string terminator")
        if kind == 127:
            if total == 0:
                raise ValueError("SMBIOS has no identified installed memory")
            return total
        if kind == 17:
            if length < 14:
                raise ValueError("invalid SMBIOS memory device")
            size, = struct.unpack_from("<H", table, offset+12)
            if size == 0xffff:
                raise ValueError("SMBIOS memory size is unknown")
            if size == 0x7fff:
                if length < 32:
                    raise ValueError("invalid SMBIOS extended memory size")
                size, = struct.unpack_from("<I", table, offset+28)
                if not 0 < size < 2**31:
                    raise ValueError("invalid SMBIOS extended memory size")
                total += size * 1024**2
            elif size & 0x8000:
                total += (size & 0x7fff) * 1024
            else:
                total += size * 1024**2
        offset = next_strings+2
    raise ValueError("SMBIOS missing end-of-table marker")


class PackageTelemetry:
    """Read the real Intel package RAPL energy and thermal-throttle counters."""
    def __init__(self, root, cpu, *, read_text=None):
        self._read_text = read_text or (lambda path: path.read_text(encoding="ascii"))
        powercap = root / "class/powercap"
        path = powercap / f"intel-rapl:{self._package(root, cpu)}"
        if not self._read_text(path/"name").strip().startswith("package-"):
            raise ValueError("kernel RAPL source is not a package counter")
        self.energy_path = path/"energy_uj"
        self.counter_path = root / f"devices/system/cpu/cpu{cpu}/thermal_throttle/package_throttle_count"
        self.modulus = self._read(path/"max_energy_range_uj")
        if not 0 < self.modulus:
            raise ValueError("invalid RAPL energy range")
        self.last_energy, self.last_count = self._sample()
        self.total_energy = 0
        self.total_events = 0

    def _read(self, path):
        text = self._read_text(path).strip()
        if not (text.isascii() and text.isdecimal() and len(text) <= 19):
            raise ValueError(f"invalid kernel counter {path.name}")
        return _integer(int(text), path.name)

    def _package(self, root, cpu):
        return self._read(root / f"devices/system/cpu/cpu{cpu}/topology/physical_package_id")

    def _sample(self):
        energy, count = (self._read(f) for f in (self.energy_path, self.counter_path))
        if energy >= self.modulus:
            raise ValueError("RAPL energy outside hardware counter range")
        return energy, count

    def update(self):
        energy, count = self._sample()
        if count < self.last_count:
            raise ValueError("hardware throttle counter regressed")
        self.total_energy += (energy-self.last_energy) % self.modulus
        self.total_events += count-self.last_count
        self.last_energy, self.last_count = energy, count


@contextmanager
def prefetched_frames(decode, expected, start):
    """Decode at producer ingress cadence with one pending frame, never earlier."""
    def at_ingress(index):
        wait = start + (index-1)*PERIOD_NS - perf_counter_ns()
        if wait > 0:
            sleep(wait/1e9)
        return decode(index)

    def observations(executor):
        pending = executor.submit(at_ingress, 1)
        for index in range(1, expected+1):
            incoming = pending.result()
            if index < expected:
                pending = executor.submit(at_ingress, index+1)
            yield incoming

    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="stereo-ingress") as executor:
        yield observations(executor)


def run_child(command, *, timeout, env=None):
    """Never return an incomplete receipt; kill a timed-out worker group and reap it."""
    with subprocess.Popen(command, start_new_session=os.name == "posix", env=env, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
        try:
            stdout, stderr = child.communicate(timeout=timeout)
        except subprocess.TimeoutExpired as error:
            try:
                if os.name == "posix":
                    os.killpg(child.pid, signal.SIGKILL)
                else:
                    child.kill()
            except ProcessLookupError:
                pass
            child.communicate()
            raise TimeoutError("minimum-device measurement timed out") from error
        if child.returncode:
            raise RuntimeError(f"measurement worker exited {child.returncode}: {stderr[-1200:].strip()}")
        return json.loads(stdout)


def configure(parser):
    parser.add_argument("--native", action="store_true", help="Require matching hardware, real metrics and recorded input")
    parser.add_argument("--recorded-archive", type=Path, help="Original V1_01_easy.zip archive")


def qualify(args):
    source = "native-recorded" if args.native else "resource-confined-fixture"
    result = dict(passed=False, source=source, hardware_attested=False)
    try:
        if platform.system() != "Linux" or platform.machine().lower() not in ("x86_64", "amd64"):
            raise ValueError("minimum-device workload requires Linux x86_64 with enforceable CPU affinity and RLIMIT_AS")
        command = [sys.executable, "-m", "aerospatial_tools.minimum_device_worker"]
        if args.native:
            command += [str(args.recorded_archive.resolve(strict=True))]
        else:
            launcher = shutil.which("unshare")
            if launcher is None:
                raise OSError("fixture requires Linux util-linux unshare")
            # PID, mount, user, IPC, and UTS isolation plus verified resource caps.
            command = [launcher, "--user", "--map-current-user", "--pid", "--fork",
                       "--kill-child=SIGKILL", "--mount", "--ipc", "--uts",
                       "--mount-proc", *command]
        env = dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
        trace = run_child(command, timeout=150 if args.native else 22, env=env)
        expected = NATIVE_PAIRS if args.native else FIXTURE_PAIRS
        evidence = trace["evidence"]
        if (evidence["allocation_above_cap_refused"] is not True or
            not 1 <= len(evidence["cpu_affinity"]) <= 2 or
            not 0 < evidence["address_space_cap_bytes"] <= ADDRESS_SPACE_BYTES or
            (not args.native and (
                evidence["container_pid"] != 1 or
                any(evidence["container_namespaces"][name] == os.readlink(f"/proc/self/ns/{name}")
                    for name in ("pid", "user", "mnt", "ipc", "uts"))))):
            raise ValueError("minimum-device worker isolation was not enforced")
        result.update(evaluate(trace, expected=expected))
        result.update(trace["evidence"])
        if env.get("AEROSPATIAL_MINIMUM_DEVICE_TIMINGS") == "1" and "timing_diagnostics" in trace:
            print("minimum-workload diagnostics " + json.dumps(trace["timing_diagnostics"], sort_keys=True),
                  file=sys.stderr)
        # Automatic physical measurement is not a third-party signed attestation.
        result["native_hardware_qualified"] = bool(args.native and result["passed"])
    except (OSError, RuntimeError, ValueError, KeyError) as error:
        result["error"] = str(error)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["passed"] else 1

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    configure(parser)
    args = parser.parse_args(argv)
    if args.native != (args.recorded_archive is not None):
        parser.error("--native requires --recorded-archive; fixture does not accept archive inputs")
    return qualify(args)
