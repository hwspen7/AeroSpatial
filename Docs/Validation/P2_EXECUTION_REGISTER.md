# Ordered remediation register

Baseline: development commit `cbc4ed1`. ID order is the project owner's
execution order. A passing test must name its scope; simulator results are
not evidence that a physical device or damaged volume passed.

| ID | State | Evidence and remaining work |
|---|---|---|
| P0-01 to P0-05 | Existing software regressions | [Individual contracts and commands](P0_P1_RECHECK.md); rerun the full suite on every change. |
| P1-01 to P1-19 | Existing software regressions | [Individual contracts and commands](P0_P1_RECHECK.md); keep replay evidence separate from live hardware. |
| P2-06 | Preview, migration and intact-backup restoration implemented; CI required | Source: camera_sessions, camera_retention and camera_transfer. Use `python -m unittest ToolkitTests.DeveloperContracts.test_p2_camera_retention ToolkitTests.Storage.test_p2_camera_transfer -v` (11 tests). Results verify non-destructive preview, exact snapshot, wrong-key refusal, no overwrite, resume parity and simulated damaged-primary recovery from an intact encrypted copy. Approved automated deletion is disabled; maintain a separately verified backup/key. A truly unreadable device with no verified copy is not software-recoverable. |
| P2-01 | Host adapter and three policy contracts implemented; CI and app-specific hardware sources open | [Timing contracts](P2_FOUNDATIONS.md). `ctest -R native_temporal_join` covers nearest, linear IMU, causal position, real bus admission, overflow, retry and continuity. The installed `installed_engine` consumer validates the native SDK handoff independently. Real device-specific clock mappings and Swift app producer hookup are not proved by these software tests. |
| P2-02 | Native host registry and offline graphical authoring implemented; CI required | ABI 1.4 typed host callbacks, no dynamic loading. `installed_graph_c` verifies custom execution, ordered parent inputs and wrong-frame rejection. `native_graph_config` covers deadline, re-entry and retained callback context. `python Studio/graph_check.py` exercises real drag/drop, cycle rejection, and V1 export. Cross-language callback binding and distributed binary compatibility remain P2-07. |
| P2-03 | Cooperative host RSS paths implemented; CI and accelerator coverage remain open | `test_process_memory_budget` pressures real process pages and checks camera staging/commit, map transaction rollback and worker rejection, real MJPEG decode and real CPU ONNX retries. This complements native logical payload charges. Device driver allocations, real VRAM/NPU use, mobile inference and process-tree hard limits remain unverified. |
| P2-04 | CPU/physical-CUDA geometry scheduling implemented; NPU and hardware qualification open | `test_geometry_dispatch` checks real CPU mesh parity, workspace admission, refusal to promote CUDA simulation and strict qualification exit. `Scripts/qualification-backend.py` measures parity/latency on an available device. Actual CUDA results, NPU assignment, temperature and power are not established by cloud CPU tests. |
| P2-05 | Camera worker candidate lookup and re-verification implemented; accepted tracking handoff remains open | `python -m unittest ToolkitTests.Storage.test_submap_handoff -v` checks real RGB-D ORB and SQLite, expiry, ambiguity, changed input/catalog, and continuity after catalog loss. No automatic reset or checkpoint publication. Still open: independent pose/velocity/bias bootstrap in the map frame, accepted live handoff, and online map merging. |
| P2-07 | C/Python/Swift registration and IMU interpolation implemented; released platform matrix open | `installed_graph_c`, `test_p2_graph_sdk` and `NativeTypedGraphTests` exercise real binaries and large integer timestamps. `Scripts/qualify-sdk-abi.py` checks exact artifact hashes and feature negotiation; installed Linux development ABI 1.4 and 1.5 exercised, old C consumer ran against both. Released Windows/macOS/Linux artifacts are not qualified by that host check. |
| P2-08 | Local camera diagnostics, exact-export trajectory linkage and offline graph authoring implemented; per-node profiling open | `Studio/live_check.py` uses actual camera worker output and Chromium; direct Studio and graph browser regressions remain separate. Independent reference alignment and target-device logging are not proven by UI linkage. |
| H-01 | Test kit ready; awaiting physical acceptance | `Scripts/device-acceptance.py --require-reconnect --log`, `Fixtures/h01-reconnect-template.json` and [bench steps](../Safety/DEVICE_TEST_READINESS.md#h-01-stationary-video-and-telemetry-reconnection). Three ordered real reconnects and an independent raw trace are still needed; the checker does not attest hardware. |
| H-02 | Test kit ready; awaiting physical acceptance | `Scripts/qualification-field-track.py` and `Fixtures/h02-track-template.json` specify independent already surveyed truth, calibrated clock uncertainty, coverage and position gates; a real synchronized private trace remains required. |
| H-03 | Awaiting physical acceptance | Real NVIDIA/Apple accelerators. |
| H-04 | Awaiting physical acceptance | AirPods drift, reconnect and listening. |
| H-05 | Awaiting physical acceptance | Independent civilian device validation; no actuating hardware test assumed. |
| H-06 | Awaiting physical acceptance | iPhone runtime, heat, endurance, storage and interruptions. |

P2-06 acceptance output before publishing: full Python suite `Ran 268 tests ... OK`; Linux CTest `100% tests passed out of 41`; independent software audit `50 passed / 0 failed`. GitHub Foundation and iOS reports are separate acceptance evidence.

Use `git log --grep='P2-06:'` to locate the acceptance commit. The subsequent
items remain marked open until their own tests and evidence exist.
