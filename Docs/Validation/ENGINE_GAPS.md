# AeroSpatial Engine • P0–P2 acceptance register

This table covers all 18 engine workstreams and all eight findings from the
application review. Two further findings came from running the new iOS tests and
reviewing the Swift scenario build. The baseline is `cfd38a4`. Read the checks for the current
commit in GitHub Actions. A row describes the implemented scope and its
remaining boundary. No physical tests are inferred from software tests.

| ID | Priority | Gap | Implemented change and check | Remaining boundary |
|---|---|---|---|---|
| E01 | P0 | Independent runtime | C++17 Engine with no Apple, DJI or Python dependency. Run aerospatial-engine | Fixed-size numeric observations. Encoded media uses the native bus |
| E02 | P0 | Lifecycle | Ordered startup, reverse teardown, failed-start rollback, restart. test_engine | Trusted hooks must return and clean up partial initialization |
| E03 | P0 | Multithread scheduling | Persistent workers, bounded parallel stages, explicit busy response. test_engine and TSAN | No hard real-time guarantees or forced interruption |
| E04 | P0 | Compute graph | Named DAG, per-stream route compilation, fan-in, rejection of missing parents, cycles and invalid routes. test_engine | Parents refer to the same event. Temporal joins need a stateful module |
| E05 | P0 | Device abstraction | Push and pull Device callbacks with stream, clock and type checks. engine_sensor_fusion | Hardware SDKs remain host-owned. No generic physical driver certification |
| E06 | P0 | Resources | Shared governor for graph payloads, bus, queues and pools. test_engine and test_resource_governor | Driver, allocator and plugin-private overhead excluded |
| E07 | P0 | Plugin registration | Versioned in-process Module hooks, names, accelerator probes and rollback. test_engine | Trusted, linked plugins only. No untrusted binary loading |
| E08 | P0 | Common data and time | Typed samples, per-source sequence, mapped and receipt timestamps, uncertainty and jump bounds. test_engine, test_clock_quality | Physical clock relationships and exposure timing require calibration |
| E09 | P1 | CPU, GPU and NPU | Core ML policies for CPU, CPU/GPU, CPU/Neural Engine or automatic. Native accelerator probes reject unavailable plugins | Device selection, latency, power and accuracy unmeasured. No portable CUDA backend |
| E10 | P1 | Online fusion | IMU propagation and position corrections through native ESKF, outlier and gap tests, 110-event demo | Needs a real calibrated IMU, ENU reference and sensor clock alignment. No inferred DJI IMU |
| E11 | P1 | Coordinates and scene | Pose propagation, camera extrinsics, existing timed frame graph and metric scene. engine_sensor_fusion, geometry tests | Physical intrinsics, extrinsics and datum alignment pending |
| E12 | P1 | AI runtime | Opt-in Vision classifier, trusted Core ML adapter, one retained frame, thermal and age limits, perception bus, CPU ONNX tests | Physical video, custom model accuracy and Apple execution device pending |
| E13 | P1 | Cross-platform SDK | Installable C++ headers and library, C ABI 1.2, Swift and Python directional graph clients. CueEngineTests and test_cue_engine | Swift and Python expose the cue graph, not the full C++ graph authoring API |
| E14 | P1 | Profiler | Per-node and end-to-end counts, p95/p99 bounds, breaches, loss counters and memory high water. test_engine | Requires sustained device CPU, RSS, thermal and power profiling |
| E15 | P2 | SLAM and reconstruction | Incremental RGB-D or tracked 3D landmarks, robust registration, sparse map and PLY export. test_metric_map_p1 | No monocular scale recovery, dense mesh, global loop optimization or real flight accuracy claim |
| E16 | P2 | Spatial memory | Transactional SQLite landmarks and poses, calibration check, observation counts, revisits and read-only export. test_metric_map_p1 | Long-term changes and repeated natural scenes need field data |
| E17 | P2 | Spatial interaction | Native 3D listener transform and explicit iOS HRTF headphone beacon. test_engine and cue bindings | App uses horizontal bearing until compatible altitude references exist. Device listening tests pending |
| E18 | P2 | Developer editor | Offline orbit, timeline, layer controls, annotation editing, JSON round trip. Studio/check.py | Edits a map copy. Does not edit runtime code or rewrite source observations |
| A01 | P0 | Monitor skipped in DJI mode | Evaluate health, sync and stale telemetry before actuation guards. IntegrationTests | Verify RF loss and callback stalls on physical device |
| A02 | P0 | Recursive recorder stop | Disable admission before final write, bypass terminal write on failure and await durable flush before restart. Persistent rejection and simulated recording tests | Full storage, process kill and OS recovery drill pending |
| A03 | P0 | Stale direction after disconnection | Clear caches, reset calibration, silence cues and revalidate freshness at use. IntegrationTests | Physical heading accuracy and drift pending |
| A04 | P0 | Artificially fresh timestamps | Stamp at SDK entry and project Core Location measurement time onto host uptime. ObservationPolicyTests | Host receipt is an estimate, not exposure time |
| A05 | P1 | Bench verification | Session, firmware, model, time and physical review checks. ObservationPolicyTests | No production grant source. Independent measured firmware and physical review must come from a trusted bench harness. Standard build disabled |
| A06 | P1 | Stale gimbal and battery values | Independent receipt clocks, expiration before display, calibration and output. ObservationPolicyTests | Confirm realistic component rates on hardware |
| A07 | P1 | Main-thread pressure | Generation-scoped motion delivery, bounded DJI FIFO with overflow shutdown, serial inference. ObservationPolicyTests | Final UI and authorization remain MainActor. Instruments profiling pending |
| A08 | P1 | Missing app integration tests | Hosted XCTest target, simulator execution and SDK-linked compile workflow | Simulator cannot exercise physical DJI and AirPods callbacks |
| A09 | P0 | Generated app lost privacy keys | Preserve Info.plist, defer motion manager creation, verify generated and installed usage descriptions. IntegrationTests | Local app key and signing still required for device testing |
| A10 | P1 | Scenario CLI rejected omitted dropout | Parse the optional dropout without mandatory unwrapping. CI exercises one to four arguments, default replay and malformed input | Only deterministic simulated observations |

## Release checks

- Foundation CI runs portable Swift, native, browser, Python, sanitizer and mapping checks.
- iOS simulator compilation installs the application and runs its XCTest target.
- DJI SDK iOS integration compilation checks the CocoaPods device target with signing disabled.
- Physical sign-off is tracked in [device readiness](../Safety/DEVICE_TEST_READINESS.md).
  Bench authorization is separate from diagnostics, source code and simulated input.
