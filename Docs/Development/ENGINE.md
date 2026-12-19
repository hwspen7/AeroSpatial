# Run AeroSpatial Engine

From the repository root, with a C++17 compiler and CMake installed, run

```sh
cmake -S Kernel -B build-native -DCMAKE_BUILD_TYPE=Release -DAEROSPATIAL_SHARED_SDK=ON
cmake --build build-native --parallel 4 --config Release
ctest --test-dir build-native --output-on-failure -C Release
./build-native/aerospatial-engine
cmake --install build-native --prefix build-native/install --config Release
```

On multi-configuration generators the executable is in the Release subdirectory.
The synthetic demo in `Kernel/Tools/engine_demo.cpp` runs 100 IMU events and ten
absolute ENU position fixes. It reports camera position and a latency bucket.
Use `Kernel/Engine/engine.hpp` and `modules.hpp` with the static library to build
a graph. Each Module callback sees an immutable source, ordered parents and
one output. The fusion descriptor binds independent state on each registration.
Custom stateful modules should supply bind and stage mutable state through
Transaction. Its noexcept finish method commits or discards a candidate.
Hooks must be bounded, thread-safe, non-reentrant and able to release partially
initialized state. The host owns physical drivers and must stop producers before
destroying the engine. The graph has no actuator API.

The maximum is 64 devices, 64 nodes and 32 workers. Each sample has up to
16 finite doubles. Register raw imagery with the multimodal bus separately.
For mixed graphs set each root's `streams` to its input IDs. Descendants inherit
the intersection. Independent nodes at the same level may run concurrently.
All input timestamps are nanoseconds. Supply a measured mapping into a common
clock, its uncertainty, and the original source timestamp. A device stream has
strictly increasing sequence and time. Separate devices can share a clock.

A busy call does not enter the graph. An admitted failure suppresses current
output. The committed sequence, clock and filter remain retryable. Use
latest for the current route, latestAt for an age bound and lastSuccess for
a node's historical result during the run. stamp.mapped_ns is measurement time
and estimate_ns is state time. Local ENU translation uses meters with each
component bounded to 10 million meters. Pose rotations are unit wxyz.

Result::deadline prevents publication and retires the worker group. Threads
hold their state until the last callback returns. No restart is allowed during
retirement. Plugins must own all captures, keep device reads nonblocking and
avoid external effects in process. In-process code cannot forcibly terminate
a hung callback or reverse a side effect outside the transaction. Run untrusted
or potentially unbounded services in a separate process.
The optional external governor is retained by the engine. Its counters cover
payload permits only. Independent allocator and plugin memory must be profiled.

## SDK clients

The Swift `NativeCueEngine` and the Python client use the C ABI for a shared
direction algorithm. Inputs are yaw clockwise from north, pitch up and roll
in degrees, plus listener-relative east, north and up in meters. Run a step
from a worker, not from the app UI. On Linux, for example,

```python
from aerospatial_tools.cue_engine import CueEngine
with CueEngine("build-native/libaerospatial_sdk.so") as engine:
    print(engine.step(1, 1000, 1010, 1, [0, 0, 0], [1, 0, 1]))
```

The expected azimuth is 90 degrees and elevation is 45 degrees.
Use the local .dylib on macOS or .dll on Windows.

## Local mapping and Studio

Install the mapping dependencies using the [locked environment](../../README.md#full-strict-regression).
Use a fresh database per coordinate frame, calibration and monotonic time base.

```python
from aerospatial_tools.metric_slam import MetricMap
with MetricMap("example.sqlite3", "synthetic-v1") as scene:
    points = {"a": [0, 0, 1], "b": [1, 0, 1], "c": [0, 1, 1], "d": [1, 1, 2]}
    scene.observe(1, points)
    print(scene.observe(2, {k: [x-.1, y, z] for k, (x, y, z) in points.items()}))
```

For aligned, undistorted images call `scene.rgbd(t_ns, gray_uint8, depth_m, (fx,fy,cx,cy))`.
Pixels with invalid depth are ignored. At least four consistent landmark
correspondences are required for tracking. The first sensor frame anchors
the map. When tracking is lost the transaction aborts. Reacquire known points
or start a separate map. A monocular video frame cannot supply metric depth.

```sh
python -m aerospatial_tools.scene_export example.sqlite3 scene.json
python -m aerospatial_tools.scene_export example.sqlite3 scene.ply --ply
```

Open `Studio/index.html` locally and choose **Open map**. Select a point,
edit its label and save a copy. The viewer starts with a synthetic example.
The exported map includes trajectory and landmark locations. Keep it private.

## iPhone reference application

The system image classifier is disabled by default. With a connected DJI feed,
enable **Classify video locally**. A single worker samples up to four frames
per second. Results are tagged as estimated time and low confidence, and
are published only on the perception stream. For a trusted custom classifier,
load a verified `CoreMLModelRunner` off the main thread and call
`LivePerception.install`. Compute policies express allowed hardware. The OS
decides placement. Neither simulator compilation nor a selected policy proves
Neural Engine use. For the one-shot headphone cue, align the head and phone
and obtain fresh locations. The app deliberately avoids mixing height datums.
Consult [the acceptance register](../Validation/ENGINE_GAPS.md) before hardware use.

## Reconstruct a calibrated sequence

The [acceptance register](../Validation/ENGINE_GAPS.md) tracks physical evidence separately.
Use one stationary-start rig with fixed camera-to-body extrinsics. Depth is optical-axis
Z in meters, registered to undistorted grayscale pixels. A moving gimbal changes
the extrinsics. These examples require an independently measured transform and
clock relationship. Do not feed uncalibrated aircraft video or phone IMU as substitutes.

With the mapping extras and native SDK built, use this sequence inside your sensor reader.
The example variable names refer to measured inputs. Camera timestamps are integer ns.
The first IMU reading after initialization must be later than the first camera time
plus the signed camera-to-IMU clock offset.

```python
from aerospatial_tools.metric_slam import MetricMap
from aerospatial_tools.visual_inertial import VisualInertial

with MetricMap("rig.db", rig_id, max_frames=500, loop_interval=25) as m:
    m.rgbd(first_ns, gray, depth_m, intrinsics)
    with VisualInertial(sdk_path, m, calibration=rig_id,
            enu_from_body=initial_pose_4x4, body_from_camera=extrinsics_4x4,
            initial_std=initial_std, noise=imu_noise, camera_offset_ns=offset_ns,
            position_std_m=sigma_m, maximum_nis=gate) as fusion:
        for event in synchronized_events:
            if event.kind == "imu":
                fusion.imu(event.ns, event.specific_force_mps2, event.gyro_rad_s)
            elif event.kind == "rgbd":
                m.rgbd(event.ns, event.gray, event.depth_m, intrinsics)
                fusion.correct(event.ns)
        estimate = fusion.snapshot()
    report = m.optimize()
```

- Supply standard deviations in position, velocity, attitude, accelerometer bias
  and gyro bias order. Noise contains accelerometer and gyro deviations, both
  bias walks and maximum IMU step in seconds. See Kernel/include/aerospatial_estimation.h.
- Supply increasing camera times within 256 retained checkpoints. A bracketed
  observation splits the interval using constant body force and rate. Pass
  time_error_ns and the current body_from_camera to correct for changing mounts.
  Both attitude and position must pass innovation checks. Once review begins
  the default export reads only confirmed poses and rebuilt landmarks. The raw
  visual product is available via read_scene(db, visual_only=True).
- A positive loop_interval schedules isolated snapshot refinement. Use an
  importable main module with the usual Python main guard for a spawned worker
  on disk maps with SQLite serialization. Embedded, older and memory-only
  clients use a single worker thread. flush, last_refinement and context exit
  wait for publication. Failures preserve the original frame. A stale solution
  is discarded. Global refinement changes the independent visual product only.
  Rebuild a separate map to re-evaluate a different fusion history.
- The graph is capped at 1,000 frames. A long covisibility edge can improve
  the solve without incrementing loops. See the [regression and camera replay guide](../Validation/ENGINE_REGRESSION_REGISTER.md)
  for the separate feature-level estimator, calibration inputs and tests.
- Save corresponding depth arrays as `depth/<timestamp_ns>.npy`, one per pose.
  Generate the mesh after refinement to avoid baking earlier drift into the surface.
  Example values below are illustrative. Match the actual rig calibration.

```sh
python -m aerospatial_tools.dense_mesh rig.db depth surface.ply --calibration rig-01 --intrinsics 610 620 320 240 --step 2 --voxel .025 --max-jump .12
python -m aerospatial_tools.geometry_bench --backend cpu --repeats 100
```

The mesh averages samples inside metric voxels, keeps indexed triangles from the
sensor grid, and rejects missing depth, depth jumps, duplicate and collapsed faces.
It may contain holes and is not guaranteed watertight. Use a larger step if a frame
exceeds 1,048,576 samples. Defaults cap the output at 500,000 vertices and 1,000,000 faces.

## CUDA geometry

On a machine with a matching NVIDIA driver and CUDA toolkit, install
the `Scripts/Dependencies/cuda.lock` profile in the [locked setup](../../README.md#full-strict-regression). Select `--backend cuda` explicitly
for the mesh command. CUDA accelerates backprojection and rigid XYZ batches.
Voxel aggregation, registration, meshing and graph optimization use the CPU.
The following commands require physical CUDA execution and reject simulation.

```sh
AEROSPATIAL_TEST_CUDA=1 python -m aerospatial_tools.Validation.audit_gate strict-tests --expected-count 1 ToolkitTests.Spatial.test_surface.CudaParity
python -m aerospatial_tools.geometry_bench --backend cuda --repeats 100
```

The benchmark includes transfers and synchronization and omits first-call compilation.
CI separately checks kernel indexing, invalid depths and parity using the Numba simulator.

## Use the installed SDK from a separate project

See the [standalone headless RGB-D and IMU host](../ReleaseEngineering/EXTERNAL_HOST.md)
for installed SDK and wheel integration, map export, and source failure handling.

The native package uses SDK version 1.6.0 independently of the Python
distribution version. CMake clients can use `find_package(AeroSpatial 1.2 CONFIG REQUIRED)`
and link `AeroSpatial::Engine` (static C++ interface) or `AeroSpatial::SDK`
(optional shared library for C callers). C++ consumers must use a compatible
compiler and runtime. Python clients negotiate the descriptor before use and
require major 1, minor >= 2, a compatible structure size and the features used.

ABI 1.4 adds `AS_NATIVE_FEATURE_HOST_GRAPH_MODULES` and
`as_graph_open_host_v1`. C hosts can register explicitly authorized,
stateless functions with ordered typed inputs and fixed typed output.
Registry memory may be released after open; a non-null context needs
thread-safe retain/release hooks, and the release can occur on a retired
worker after a timeout. Synchronous callbacks must not reenter the graph or
hold borrowed buffers. The native engine validates all output values and
does not publish rejected or incomplete results. A manifest selects
registered names only, never a library, script or callable loaded from disk.

Python `Graph.from_host` and Swift `NativeTypedGraph(hostModules:)`
use the same native registry. Callbacks receive copied values in declared
parent order; exceptions, nonfinite values and wrong-sized results are refused.
Hosts must not capture their owning graph or wait on it from a callback.
Timeout rejects the result; it does not stop code already running. Drain
owned work before ending the host process.

ABI 1.5 adds `AS_NATIVE_FEATURE_IMU_BRACKET` and `as_imu_bracket_v1`.
Python `IMUBracket.evaluate` and Swift `NativeTypedGraph.interpolateIMU`
call that same native bracket policy. The two inputs must be adjacent
measurements of the same calibrated IMU stream and typed frame with the
same reference clock. The whole target window must be closed by an
event-time watermark. Timing uncertainty must leave the target inside
both endpoints and under the declared skew budget; no extrapolation occurs.
The six output values are derived channels, never a synthetic measurement
or source timestamp. Older SDKs retain their existing entry points.

ABI 1.6 adds `AS_NATIVE_FEATURE_GRAPH_PROFILE` and the read-only
`as_graph_profile_v1` node query. Python `Graph.profile` and Swift
`NativeTypedGraph.profile` expose native attempt latency snapshots. These are
worker effort counters, with histogram upper bounds, not accepted-output or
sensor latency counts. Profiles do not run a node, clear an output, or change
the graph's state.

`Studio/graph.html` edits V1 manifests locally: add modules, drag to join
outputs to inputs (or choose them with selects), disconnect and export.
File contents are not executed. Structural preview rejects malformed or
cyclic graphs and preserves ordered parents. The configured native host
still checks registered names, routes and typed contracts before startup.

```sh
cmake --install build-native --prefix "$PWD/sdk" --config Release
cmake -S Examples/Consumer -B build-consumer -DCMAKE_PREFIX_PATH="$PWD/sdk"
cmake --build build-consumer --config Release
ctest --test-dir build-consumer -C Release --output-on-failure
```

For binary artifact qualification, pass each actual installed library and its
expected minor to `PYTHONPATH=. python Scripts/qualify-sdk-abi.py --artifact 6
<installed-library>`. Repeat `--artifact` for older binaries on the same host.
The report records OS/architecture, artifact SHA-256, executed features, and
explicit negotiation failures on old binaries. A current CI build is not a
released artifact. Local Linux x86-64 comparisons used installed development
1.4 and 1.5 shared libraries; the already-built 1.4 C consumer ran against
both. There were no published version tags to turn this run into a
released-binary compatibility claim. Run the same checks on each actual
Windows/macOS/Linux distribution before making that claim.

With ROS 2 Jazzy sourced, run the isolated two-node integration check in a
dedicated local domain. It publishes a synthetic pose and checks delivery to a
reliable, volatile subscriber. No aircraft or external endpoints are needed.

```sh
ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST ROS_DOMAIN_ID=71 PYTHONPATH=. python3 Examples/ros2_loopback.py
```

On iOS, three consecutive inference failures pause classification until the user
explicitly resets the classifier or a verified replacement is installed.
Transport failures and stale results are counted separately. Newly created
recording directories request complete file protection and exclusion from backup.
Locking the device can interrupt recording. Verify device recovery behavior
before depending on it. No existing recordings are deleted or migrated.

The graph ABI is additive: require ABI major 1 and
`AS_NATIVE_FEATURE_TYPED_GRAPH` before using `aerospatial_graph.h` with a
dynamically loaded SDK. Its built-in relay registry is also available to
Python and Swift. Older ABI 1.2 entry points require no source changes.

### Host-owned clock domains

Clock-domain identifiers are opaque source identities, not conversion
algorithms. The legacy AirPods, iPhone, and aircraft aliases remain enabled
in every registry. Hosts can register additional nonzero 32-bit identifiers,
up to 64 domains total (the graph source-table bound, including the three
built-in aliases). Duplicate identifiers, overflow, or a domain outside the
host's allowlist are errors. A graph manifest cannot authorize its own clocks.
The join has its existing separate limit of 16 ports.

For C++ graphs, add IDs with `ClockDomains::add` and pass the registry to
`parseGraph`, `serializeGraph`, `startGraph`, or a direct `Engine`
constructor. Use the same registry to construct the `TemporalJoin`.
Configure the registry before startup; later changes do not enroll ports in
an existing graph or join.

For C clients, check the ABI major and `AS_NATIVE_FEATURE_HOST_CLOCK_DOMAINS`
in `as_native_abi_info` before using the new exports. Supply the host's
**additional** IDs to `as_graph_open_with_clock_domains_v1`,
`as_graph_open_host_with_clock_domains_v1`, or
`as_imu_bracket_with_clock_domains_v1`; the built-in aliases need not be
passed. A standalone quality handle uses `as_clock_quality_register` before
observation. The original graph and bracket entry points retain their
built-in-only behavior. Registration does not estimate offsets or drift:
each producer must supply independently calibrated source-to-reference
mapping and uncertainty, and receipt time must share the reference clock.

#### Reconnect a calibrated observation source

A transport interruption with no device restart still uses
`discardBuffered()`: buffered joins are invalidated, but source sequence and
clock high-water marks remain intact. If a device restarts its sequence or
source clock, the host must perform an explicit source generation change.
The join does not infer a restart from a low timestamp or new packets.

1. Stop the old producer and keep the generation that was assigned when
   acquiring its observations. Discard or deliver in-flight work tagged with
   that original generation; never retag it with the current generation.
2. Calibrate the replacement clock against the same reference clock and
   choose a trusted mapped cutover at or beyond its closed watermark and
   the last admitted timestamp for that source.
3. Call `restartSource(stream, domain, oldGeneration, reference, cutover)`.
   Failure leaves the join unchanged. Success returns the next generation,
   closes the reference timeline through the cutover, discards queued joins,
   and clears only that source's native-clock and sequence history.
4. Send subsequent observations with `pushInGeneration` and the generation
   captured by the new producer. A sample whose event-time uncertainty
   still overlaps the cutover is late. Untagged and old-generation work from
   the restarted source is rejected before it reaches the queues; unrelated
   streams keep their sequence histories.

When using `TemporalBusIngress`, construct the new adapter with a fresh
transport topic and the new calibrated mapper before starting the new
producer. Reconnected subscriptions start at the live tail and ignore prior
retention. An old adapter remains bound to its original generation, including
when its callback or pending sample completes after the restart. This API
uses the installed C++ temporal join; existing C ABI layout and calls do not
change.
