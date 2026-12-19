"""Optional minimum-workload diagnostics; never control its verdict."""
from pathlib import Path


def runtime_counters():
    """Read counters outside the exposure-to-durability interval."""
    proc = Path("/proc")
    readings = dict(cpu_some_us=None, cpu_full_us=None, io_some_us=None,
                    io_full_us=None, worker_runqueue_ns=None,
                    cgroup_throttled_us=None, cgroup_throttles=None)
    for resource in ("cpu", "io"):
        try:
            lines = (proc / "pressure" / resource).read_text(encoding="ascii").splitlines()
            for line in lines:
                scope, *fields = line.split()
                if scope in ("some", "full"):
                    counter = next(f for f in fields if f.startswith("total="))
                    readings[f"{resource}_{scope}_us"] = int(counter.split("=", 1)[1])
        except (OSError, ValueError, StopIteration):
            pass
    try:
        readings["worker_runqueue_ns"] = int((proc / "self/schedstat").read_text(encoding="ascii").split()[1])
    except (OSError, ValueError, IndexError):
        pass
    # Resolve the unified cgroup rather than ascribe parent/root readings
    # to the worker merely because the qualified leaf is not visible.
    try:
        rows = (proc / "self/cgroup").read_text(encoding="ascii").splitlines()
        groups = [line[3:] for line in rows if line.startswith("0::/")]
        if len(groups) == 1 and ".." not in Path(groups[0]).parts:
            root = Path("/sys/fs/cgroup")
            location = (root / groups[0].lstrip("/")).resolve(strict=True)
            if location.is_relative_to(root.resolve(strict=True)):
                counters = dict(line.split() for line in (location / "cpu.stat").read_text(encoding="ascii").splitlines())
                readings["cgroup_throttled_us"] = int(counters["throttled_usec"])
                readings["cgroup_throttles"] = int(counters["nr_throttled"])
    except (OSError, ValueError, KeyError, RuntimeError):
        pass
    return readings


def timing_summary(rows, before, after):
    spans = {}
    worst = None
    n = 0
    for index, row in enumerate(rows):
        if row is None or len(row) != 6 or any(type(t) is not int for t in row):
            continue
        if not all(a <= b for a, b in zip(row, row[1:])):
            continue
        issued, decoding, ready, estimating, estimated, durable = row
        measurements = dict(ingress_wait_ns=decoding-issued, decode_ns=ready-decoding,
                            estimate_wait_ns=estimating-ready, estimate_ns=estimated-estimating,
                            commit_ns=durable-estimated, end_to_end_ns=durable-issued)
        for name, elapsed in measurements.items():
            if name not in spans or elapsed > spans[name]["ns"]:
                spans[name] = dict(frame=index, ns=elapsed)
        if worst is None or measurements["end_to_end_ns"] > worst["end_to_end_ns"]:
            worst = dict(frame=index, **measurements)
        n += 1
    deltas = {}
    for name in sorted(before.keys() | after.keys()):
        a, b = before.get(name), after.get(name)
        deltas[name] = b-a if type(a) is int and type(b) is int and 0 <= a <= b else None
    return dict(observed_frames=n, worst_end_to_end=worst, stage_maxima=spans,
                counter_delta=deltas)
