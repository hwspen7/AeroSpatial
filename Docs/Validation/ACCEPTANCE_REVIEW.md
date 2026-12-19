# Acceptance review — software versus field readiness

This is a strict evidence register. A passed unit test is **not** a flight or
mobile device acceptance. The original engine, estimation and developer platform audit and the subsequent
algorithm-platform tracks have different scopes and are recorded separately.

## Original transport, data and hardware audit

| Priority | Requirement | Portable status | Remaining gate |
| --- | --- | --- | --- |
| Core runtime | Aggregate payload cap | Tested | Profile allocator overhead on iPhone |
| Core runtime | Leased payload accounting | Tested | Long-lived lease stress on mobile |
| Core runtime | Shutdown semantics | Tested | App lifecycle integration |
| Core runtime | Cached publisher handles | Tested | iOS profiling |
| Core runtime | Allocation failure cleanup | Tested fault hooks | Full allocator-wide failure campaign |
| Core runtime | Multithread pressure and benchmarks | Tested | Sustained device soak and SLO thresholds |
| Spatial computation | Explicit source clock domains | Tested | Real device clock calibration |
| Spatial computation | Clock uncertainty propagation | Extended and tested | Establish hardware-derived bounds |
| Spatial computation | Flight command safety separation | Maintained | Hardware safety review |
| Spatial computation | Versioned event schemas | Tested | External client compatibility tests |
| Spatial computation | Initial gap audit | Tested | Capture source creation cursors in all adapters |
| Spatial computation | Loss reason provenance | Tested offline | Instrument all live ingress paths |
| Spatial computation | Workload-sensitive benchmarks | Tested | Real video and thermals |
| Spatial computation | Live video | Offline decoder tested | DJI MSDK video callback, pixel buffers and device test |
| Integration and tooling | Swift high-rate copy overhead | C++ fast path implemented | CVPixelBuffer zero-copy and Instruments |
| Integration and tooling | Persistent segments and recovery | CRC-framed app writer + verified JSONL export tested on Linux | Retention lifecycle and device recovery drill |
| Integration and tooling | Visual memory | Image-level offline matching tested | Real camera calibration and geo-relocalization |
| Integration and tooling | AirPods and DJI compatibility | Not tested | Physical iPhone, headphones, controller, aircraft |
| Integration and tooling | Shallow directory conventions | Tested by repository layout | Maintain in reviews |
| Integration and tooling | Long-duration latency and memory | Short soak and statistics tested | 24-hour device run and thermal baseline |

## Algorithm-platform tracks

| Priority | Track | Portable capability | Remaining gate |
| --- | --- | --- | --- |
| Core runtime | Typed event registration | Validated | Live producer integration |
| Core runtime | Causal pipeline tracing | Tested | Decoder/model instrumentation |
| Core runtime | Optional compute admission | Native + Swift tested | Actual iPhone scheduling latency |
| Core runtime | Deterministic replay | Tested | Curated real capture datasets |
| Spatial computation | Calibration registry | Validated immutable revisions | Actual optical and extrinsic calibration |
| Spatial computation | Multimodal time alignment | Robust affine fit, bounds tested | True capture timestamps |
| Spatial computation | Camera projection | Brown-Conrady inverse tested | Device lens parameters |
| Spatial computation | Plugin API | Manifest planning + process isolation tested | Signed trusted deployment and OS sandbox |
| Spatial computation | Quality evaluation | Diagnostics, gates and synthetic metrics | Labeled dataset confidence intervals |
| Spatial computation | Spatial memory | Image feature retrieval + RANSAC tested | Geo-referencing and repeated-scene accuracy |
| Integration and tooling | Vision inference | OpenCV decoding and feature extractor tested | Live model loader, GPU benchmarking |
| Integration and tooling | Device capability negotiation | Software policy tested | Exact firmware and MSDK feature probe |
| Integration and tooling | Privacy/access controls | Default-deny export + AES-GCM tested | App-wide enforcement, key vault, retention integration |
| Integration and tooling | Reliability monitoring | Short soak + metrics tested | 24h physical workload, statistical regression gates |

## Device acceptance never substitutes

1. Xcode signed build on supported iOS, actual AirPods head-motion events,
   permission and disconnect tests.
2. DJI Mobile SDK V4 linking and Mavic Air 2 passive telemetry for the real
   controller and firmware combination.
3. Propeller-off stationary gimbal-only bench tests, deliberate authorization,
   stop behavior, and RF/latency measurement.
4. Lens intrinsics and camera/body transform calibration from physical samples.
5. Real video ingress and recorded timestamp uncertainty measurements.

**No flight-control command path is included.** Until these gates pass, this
project is a portable algorithm library and experimental app scaffold, not a
production-ready drone-control application.
