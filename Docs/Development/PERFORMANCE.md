# Performance design and measurement

The mobile application has two deliberately different work classes.

- Safety and command interlocks are synchronous and never delegated to a backpressure filter. Command admission is separately fail-closed, propeller-removed bench only.
- Analytics, visualization, spatial memory, diagnostic reporting and optional sample recording may be rate-limited or downsampled to protect responsiveness and memory.

## Bounded storage and lookup

`TimestampRing` preallocates a capacity-limited array and replaces overwritten entries in constant time. It queries ordered monotonic timestamps using lower/upper-bound searches with logarithmic lookup complexity. Ring head wrap and timestamp-equality corner cases are covered by tests against an independent array-based reference.

## Native bulk operators

`as_wgs84_ecef_batch` converts N valid geodetic samples. It validates the entire array prior to writing outputs. No per-sample heap allocations are performed. Input/output buffers must not overlap; malformed coordinates return a failure status without partial writes.

`as_lowpass_batch` uses a stateful scalar low-pass operation, supports in-place buffers, and rejects invalid values before modifying the buffer. The Swift facade provides array-bound checking and type conversion. The kernels are intended for offline or background bulk processing, not inside device command completion callbacks.

## Observation delivery under pressure

`StreamGovernor` can lower nonessential UI-update frequency when measured processing cost rises, with bounded intervals and important-event override. `EventAwareSampler` retains explicit critical events and significant changes while dropping redundant steady-state measurements. No data is silently removed from the aircraft control loop.

## Benchmarks

Run from the repository root:

```bash
swift run -c release aerospatial-bench 100000
cmake -S Kernel -B build-native -DCMAKE_BUILD_TYPE=Release -DAEROSPATIAL_BUILD_BENCHMARKS=ON
cmake --build build-native --parallel
./build-native/aerospatial-bench 500000
PYTHONPATH=. python3 -m aerospatial_tools benchmark --count 100000 --iterations 5
```

Report compiler, CPU, OS, sample count, warm-up, repetitions and distribution of runtimes before comparing revisions. The examples currently report a wall-time rate, not a measured hardware latency or speedup against a matched baseline. The Foundation Linux runner additionally enforces the native smoke card:

```bash
audit-gate benchmark-regression
```

Run it from a full Git source checkout containing the pinned baseline commit,
with Linux CPU affinity, `RLIMIT_AS`, CMake and a C++ compiler. The command
builds the same native workload harness against two independent Release builds
and prints per-round throughput, p95/p99 latency, peak resident memory and
payload bytes, plus the relative verdict and real slowdown controls.
See the [fixed resource and comparison policy](../ReleaseEngineering/thresholds.md#native-performance-regression-card).
Other targets retain their existing smoke and correctness tests; this Linux
card does not qualify device-specific performance.

## Safety and accuracy caveats

Coordinate conversion assumes WGS84 geodetic positions with *ellipsoidal* heights, which must never be silently conflated with a DJI relative flight altitude. `ClockBridge` only estimates drift and offset from good paired samples. It is not a precise clock synchronization protocol and it must not expand the command gate's allowed staleness. The current SDK adapter is not flight validated.

## Minimum-device stereo and inertial workload

The [threshold record](../ReleaseEngineering/thresholds.md#minimum-device-workload)
defines the lowest CPU-only Linux desktop tier, 20 Hz stereo / 200 Hz
inertial load, and independent latency, on-time frame rate, drop count,
peak resident memory, package power, and hardware thermal criteria.
The latency frontier starts at scheduled host arrival and ends at
durable pose commit; late completions stay in the latency distribution
and also count against the real-time output rate.

On Linux x86_64, create a Python environment with the [locked Python dependencies](../../README.md#full-strict-regression), then
run the resource-confined qualification fixture from the checkout:

```sh
audit-gate minimum-device-workload
```

The command requires the util-linux `unshare` executable and permission
to create user, PID, mount, IPC and UTS namespaces. It fails if isolation
cannot be established. It verifies CPU affinity and a kernel-enforced
address-space limit, including an allocation-refusal control. It runs
the production stereo/IMU estimator on a pinned sensor generator at
workload rate and reopens the resulting durable pose database. The
power and thermal channels in this receipt are **simulated**; its
mode is `resource-confined-fixture`. It cannot set
`native_hardware_qualified`.

On the declared desktop host, use the original publisher archive
already pinned for public sequence qualification. Run with authorized
read access to SMBIOS capacity, Intel RAPL package energy, and the thermal-throttle
system counters. Sample detection or benchmark read permissions
must not be widened on an unapproved host. Missing counters,
archive corruption, the wrong host, and timing or integrity failure
cause a nonzero result.

```sh
audit-gate minimum-device-workload --native --recorded-archive "$EUROC_VICON_ROOM_EASY_ARCHIVE"
```

This path reads no ground-truth pose, uses the first 1,200 observations
after the calibrated anchor, and records real package energy and
hardware throttle events. The hardware result is machine-measured,
not an independently signed attestation. Save the exact commit, JSON
receipt, tool versions, and host identification to substantiate a
claim. The profile does not cover mobile hardware, unattended
endurance, accelerators, or wall-outlet power.

### Deadline-bounded durable grouping

The desktop fixture may put adjacent ready poses in the same FULL SQLite WAL transaction. The oldest pose uses its original scheduled slot, the wait never exceeds one input period, and the window leaves at least half a period for commit before the existing two-period latency target. Flush and close do not wait for another pose. Each pose is acknowledged only after SQLite commits; deadline, loss, memory, and hardware evidence gates are unchanged. Optional diagnostics expose transaction count and maximum SQLite transaction time separately from queued publication time.
