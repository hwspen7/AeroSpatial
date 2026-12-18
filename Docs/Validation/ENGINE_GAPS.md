# AeroSpatial Engine • engine, estimation and developer platform acceptance register

See the [engine regression register](ENGINE_REGRESSION_REGISTER.md) for the later 24 findings and their tests.

The [portable platform foundations](PORTABLE_PLATFORM_FOUNDATIONS.md) records typed joins, backend selection, segment recovery and offline trajectory diagnostics.

This table covers all 18 engine workstreams and all eight findings from the
application review. Two further findings came from running the new iOS tests and
reviewing the Swift scenario build. The baseline is `cfd38a4`. Read the checks for the current
commit in GitHub Actions. A row describes the implemented scope and its
remaining boundary. No physical tests are inferred from software tests.

| Group | Gap | Implemented change and check | Remaining boundary |
|---|---|---|---|---|
| Core runtime | Independent runtime | C++17 Engine with no Apple, DJI or Python dependency. Run aerospatial-engine | Fixed-size numeric observations. Encoded media uses the native bus |
| Core runtime | Lifecycle | Ordered startup, reverse teardown, failed-start rollback, restart. test_engine | Trusted hooks must return and clean up partial initialization |
| Core runtime | Multithread scheduling | Persistent workers, bounded parallel stages, explicit busy response. test_engine and TSAN | No hard real-time guarantees or forced interruption |
| Core runtime | Compute graph | Named DAG, per-stream route compilation, fan-in, rejection of missing parents, cycles and invalid routes. test_engine | Parents refer to the same event. Temporal joins need a stateful module |
| Core runtime | Device abstraction | Push and pull Device callbacks with stream, clock and type checks. engine_sensor_fusion | Hardware SDKs remain host-owned. No generic physical driver certification |
| Core runtime | Resources | Shared governor for graph payloads, bus, queues and pools. test_engine and test_resource_governor | Driver, allocator and plugin-private overhead excluded |
| Core runtime | Plugin registration | Versioned in-process Module hooks, names, accelerator probes and rollback. test_engine | Trusted, linked plugins only. No untrusted binary loading |
| Core runtime | Common data and time | Typed samples, per-source sequence, mapped and receipt timestamps, uncertainty and jump bounds. test_engine, test_clock_quality | Physical clock relationships and exposure timing require calibration |
| Spatial computation | CPU, GPU and NPU | Core ML policies for CPU, CPU/GPU, CPU/Neural Engine or automatic. Native accelerator probes reject unavailable plugins | CUDA XYZ transform and depth projection support CPU parity tests and a synchronized benchmark. Actual GPU and Neural Engine speed, placement and energy remain unmeasured |
| Spatial computation | Online fusion | Native ESKF plus calibrated visual pose updates, extrinsic lever arm and delayed replay. VisualInertialTests | Needs a real calibrated IMU, ENU reference and sensor clock alignment. No inferred DJI IMU |
| Spatial computation | Coordinates and scene | Pose propagation, camera extrinsics, existing timed frame graph and metric scene. engine_sensor_fusion, geometry tests | Physical intrinsics, extrinsics and datum alignment pending |
| Spatial computation | AI runtime | Opt-in Vision classifier, trusted Core ML adapter, one retained frame, thermal and age limits, three-failure quarantine and explicit reset, perception bus, CPU ONNX tests | Physical video, custom model accuracy and Apple execution device pending |
| Spatial computation | Cross-platform SDK | Relocatable CMake package, external C++ consumer, C ABI 1.2 checks, Swift and Python cue clients, local ROS 2 reliable pose test | Swift and Python expose the cue graph, not the full C++ graph authoring API |
| Spatial computation | Profiler | Per-node and end-to-end counts, p95/p99 bounds, breaches, loss counters and memory high water. test_engine | Session CPU, process peak RSS, thermal distribution and sample gaps are exported and checked. Sustained real traces and power pending |
| Integration and tooling | SLAM and reconstruction | RGB-D registration, bounded global 6-DoF loop refinement, voxel fusion and indexed PLY mesh. test_metric_map and test_surface | Feature and IMU replay needs independent calibration. No automatic monocular scale, guaranteed watertight surfaces or field accuracy claim |
| Integration and tooling | Spatial memory | Transactional SQLite landmarks and poses, calibration check, camera-frame tracks, atomic pose and point refinement, read-only export. RefinementTests | Long-term changes and repeated natural scenes need field data |
| Integration and tooling | Spatial interaction | Native 3D listener transform and explicit iOS HRTF headphone beacon. test_engine and cue bindings | Optional elevation uses time-limited, stationary listener height relative to takeoff. Head must stay level. Listening tests pending |
| Integration and tooling | Developer editor | Offline orbit, timeline, layer controls, annotation editing, JSON round trip. Studio/check.py | Edits a map copy. Does not edit runtime code or rewrite source observations |
| Core runtime | Monitor skipped in DJI mode | Evaluate health, sync and stale telemetry before actuation guards. IntegrationTests | Verify RF loss and callback stalls on physical device |
| Core runtime | Recursive recorder stop | Disable admission before final write, bypass terminal write on failure and await durable flush before restart. Protected new session directories excluded from backup. Persistent rejection and simulated recording tests | Full storage, process kill and OS recovery drill pending |
| Core runtime | Stale direction after disconnection | Clear caches, reset calibration, silence cues and revalidate freshness at use. IntegrationTests | Physical heading accuracy and drift pending |
| Core runtime | Artificially fresh timestamps | Stamp at SDK entry and project Core Location measurement time onto host uptime. ObservationPolicyTests | Host receipt is an estimate, not exposure time |
| Spatial computation | Bench verification | Session, firmware, model, time and physical review checks. SHA-256 log comparison and independent callback/readback checks. BenchReviewTests | No production grant source. Independent measured firmware and physical review must come from a trusted bench harness. Standard build disabled |
| Spatial computation | Stale gimbal and battery values | Independent receipt clocks, expiration before display, calibration and output. ObservationPolicyTests | Confirm realistic component rates on hardware |
| Spatial computation | Main-thread pressure | Generation-scoped motion delivery, bounded DJI FIFO with overflow shutdown, serial inference. ObservationPolicyTests | Final UI and authorization remain MainActor. Instruments profiling pending |
| Spatial computation | Missing app integration tests | Hosted XCTest target, simulator execution and SDK-linked compile workflow | Includes session profiling, privacy and height checks. Physical DJI and AirPods callbacks pending |
| Core runtime | Generated app lost privacy keys | Preserve Info.plist, defer motion manager creation, verify generated and installed usage descriptions. IntegrationTests | Local app key and signing still required for device testing |
| Spatial computation | Scenario CLI rejected omitted dropout | Parse the optional dropout without mandatory unwrapping. CI exercises one to four arguments, default replay and malformed input | Only deterministic simulated observations |

## Release checks

- Foundation CI runs portable Swift, native, browser, Python, sanitizer and mapping checks.
- iOS simulator compilation installs the application and runs its XCTest target.
- DJI SDK iOS integration compilation checks the CocoaPods device target with signing disabled.
- Physical sign-off is tracked in [device readiness](../Safety/DEVICE_TEST_READINESS.md).
  Bench authorization is separate from diagnostics, source code and simulated input.

## Evidence added after the initial register

| Area | Reproducible software check | Device evidence still required |
|---|---|---|
| Compute | CUDA simulator parity, explicit CPU and CUDA benchmark modes | Physical GPU parity and throughput, instrumented Core ML placement and power |
| Geometry | Synthetic loop drift, sparse solver, failed-write rollback, sensor offset and delayed replay, depth discontinuities and PLY round trip | Rig calibration, reference trajectory, actual depth coverage, accuracy and drift |
| Device | Hosted XCTest profile and listener calibration, offline profile coverage, digest and pitch readback rejection | Sustained paired streams, decoded imagery, review of observed pitch, AirPods listening and instrumented thermal run |

See [engine usage](../Development/ENGINE.md) for the measured inputs and [device checks](../Safety/DEVICE_TEST_READINESS.md)
for evidence collection. Software checks do not grant physical control.
