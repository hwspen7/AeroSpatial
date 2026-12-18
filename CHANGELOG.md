## 2026-11-09 — Reliability and lifecycle hardening

- Enforced aggregate native payload budget including leased events.
- Added cached publisher handles, explicit close semantics and safe subscriber creation.
- Added metadata-only normalized multimodal alignment with uncertainty constraints.
- Improved streaming quality audit and configurable performance benchmarks.
- Flattened app source directories and added a structured engineering risk register.

## Multimodal transport foundation

- Added a C++17 per-stream bounded publish/subscribe bus with explicit backpressure,
  source clock domains, quality flags, independent subscriber cursors and missed-event accounting.
- Added shared payload leases for zero-copy native fan-out with bounded outstanding
  leases and defensive validation at the C ABI boundary.
- Added typed Swift ingress for accepted head motion and aircraft telemetry,
  plus extension interfaces for encoded video and perception metadata.
- Added streaming Python metadata audit, reproducible fixtures, native concurrency
  tests, Linux sanitizer acceptance and a standalone transport microbenchmark.
- Preserved the existing command authorization layer. This bus is not a flight
  control system or live video decoding pipeline.

# Changelog

## Current foundation upgrade

- Flattened package layout to purpose-named top-level modules; removed language-named folders and version-suffixed fixture filenames.
- Replaced linear sensor synchronizer scans and array front-removals with a capacity-bounded timestamp ring.
- Added monotonic clock-offset estimation with drift bounds and outlier rejection.
- Added load-aware governor for non-safety-critical visualization and analytics.
- Added allocation-free native C++ bulk WGS84 and low-pass primitives with a Swift facade.
- Added Python event-aware telemetry reduction, online streaming statistics, and offline performance command.
- Added new native, Swift and Python correctness tests and microbenchmark tools.
- Preserved conservative command interlocks and DJI hardware-bench-only boundaries.

# Changelog

## 0.3.0 — Reliability, geometry and extensibility (2026-11-09)

- Added WGS84 ellipsoidal ECEF/ENU conversions, quaternion interpolation/inversion/composition and a calibrated, bounded spatial frame graph across native C++, portable Swift and Python reference tests.
- Introduced a monotonic sensor health monitor and generation-scoped single-in-flight gimbal command gate with timeout, stale-data suppression and explicit re-arm recovery.
- Connected health monitoring and command gating to the iOS application simulation/experimental bench logic, including link-down event delivery and diagnostics UI.
- Hardened event contracts and the on-device session recorder with bounded fields/notes, monotonic write checks and cross-language parsing rules.
- Added reproducible Swift virtual-time end-to-end control scenarios and Python seeded fault injection, semantic audits, declarative quality gates and explicit extension rules.
- Added opt-in privacy-reduced JSONL export and SHA-256 file-integrity manifests with clear non-authentication limitations.
- Added typed local perception-evidence metadata storage with normalized camera-image boxes and session-frame provenance, without claiming video detection or object geolocation.
- Strengthened battery-alert hysteresis, simulator timestamp handling and portable CI and development documentation.
- No change to the production policy: physical drone camera actuation stays disabled in the standard build; flight control is absent and iOS/DJI hardware remains unverified.

## 0.2.0 — Foundation expansion (2026-11-09)

- Added independently compiled C++17 geometry, quaternion rotation, stereo pan and α–β filtering primitives with a stable C ABI and CMake/CTest.
- Integrated native C++ operations with the portable Swift package and expanded XCTest coverage.
- Implemented freshness- and compass-quality-gated head-relative horizontal awareness, conservative capability contracts and passive advisory logic.
- Added deterministic seekable `ReplayCursor`, sequenced v1 JSONL records and Swift integrity diagnostics.
- Built Python offline validators, synthetic scenario generation, session reports and C++ geodesy parity tests.
- Added private, local SQLite spatial observation memory and idempotent camera-marker ingestion.
- Refactored application model and dashboard into smaller Swift files and added diagnostic cards and recorded camera marks.
- Disabled live DJI pitch output in standard builds; only a propeller-off developer build can opt in for bench validation.
- Added multi-language CI and a manual macOS iOS-simulator compilation workflow, extensive contracts and testing documents.

## 0.1.0 — Initial foundation

- Portable Swift geometry, time synchronization, pitch mapping, JSONL replay, SwiftUI simulator and experimental DJI adapter source.

## Reliability, transport and storage hardening

- Add fault-injected subscriber lifecycle tests and fix stale active-subscription bookkeeping.
- Introduce native portable motion records with CRC and version checks across C++, Swift and Python.
- Add bounded segmented journals with rotation, crash-tail repair and retention refusal.
- Add strict bus diagnostic format migration and explicit loss provenance counters.
- Add clock uncertainty envelopes, validated encoded-video ingress and evidence-only frame association.
- Add multi-producer soak, latency histogram, performance gate and extended CI verification.

## Spatial estimation and geometry

- Added native SE(3) pose operations, left-adjoint covariance composition and 15-error-state inertial filtering.
- Added Swift typed pose/estimator interfaces, fixed-lag delayed-position fusion, metric visual geometry and robust optimization references.
- Added synthetic-ground-truth PnP, triangulation, checkerboard calibration, pose graph, bundle and statistical covariance tests.
- Added optional reproducible `spatial-demo` command and CI spatial-estimation job.
- Retained explicit limits for unverified Mavic Air 2 raw IMU availability and actual video/clock calibration.

## Portable developer and spatial interfaces (2026-11-09)

- Added allocation-free native optional-compute quality adaptation and head-look preview with Swift C ABI facade.
- Added Swift model manifests and time-scoped extrinsic calibration lookup with explicit clock and uncertainty rules.
- Added Python digest-verified model catalog, pinned-seed experiment harness, confidence interval metrics and regression comparison.
- Added offline fault replay, two-phase derived-data retention, provenance-indexed SQLite observations and strict ROS2 pose serialization.
- Added developer CLI and negative tests without enabling live flight or unverified hardware behavior.

- Added trusted optional-worker lifecycle supervision with explicit quarantine and operator reset.

## C++ runtime and video strengthening

- Added native H.264 access-unit assembler with AVCC output, SPS/PPS and IDR resynchronization.
- Added bounded, prioritized/deadline-aware C++ observation queue and concurrency tests.
- Integrated native queue with DJI video ingress, CoreMedia samples, VideoToolbox decoding and diagnostics.
- Added monotonic control cadence with bounded outstanding ticks and measured actor delivery.
- Added real encoded H.264 randomized fragmentation regression and retained all actuation interlocks.
