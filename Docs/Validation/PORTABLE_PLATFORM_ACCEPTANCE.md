# portable platform acceptance matrix — portable software and device integration

A module is portable-complete only after implementation, negative tests and
cross-platform CI. A product feature is complete only after the relevant
hardware, real-world dataset and integration gates pass.

| Platform capability | Portable implementation / tests | Still needed for product acceptance |
| --- | --- | --- |
| 19. Public developer SDK | Versioned CMake export, independent consumer, Python ABI negotiation and Swift manifests | Public distribution and cross-version binary matrix |
| 20. Algorithm lifecycle manager | Existing subprocess worker plus deploy/stop/quarantine lifecycle with SHA-256 recheck and explicit reset | iOS inference quarantine and recovery implemented. Restart under device load, code-signing and OS sandbox |
| 21. Model catalog | SHA-256 content check, constrained backend selection, Swift declaration tests | Core ML/Metal/ONNX model loading with measured memory and actual performance |
| 22. Reproducible experiments | Dataset hash pinning, seeded errors, percentile and bootstrap CI, immutable report | Labeled real-device datasets and cross-GPU reproducibility campaigns |
| 23. Simulation and HIL | Deterministic replay faults, delay, duplicate, drop and source clock integrity | Physical hardware-in-the-loop and controller/firmware simulator |
| 24. Privacy and data retention | AES-GCM, offline grants, derived-record retention, new iOS session protection and backup exclusion | iOS app-wide authorization, OS keychain integration, enforced live retention policy |
| 25. Developer diagnostics | Existing pipeline spans and metrics plus reproducible quality CLI | iOS live dashboard, thermal/power instrumentation, remote telemetry controls |
| 26. Interoperability | Strict ROS2 PoseStamped payload mapping and local reliable ROS 2 middleware integration test | Multi-host discovery, field transport and lossy-network QoS |
| 27. Shared spatial frames | Time-bounded Swift frame-graph revisions, uncertainty and clock-domain gates | Measured head/phone/camera/body extrinsics and physical accuracy |
| 28. Evidence-based spatial memory | SQLite indexes, provenance and uncertainty-bound queries | Real-time camera localization, persistence integration and change-detection evaluation |
| 29. Predictive human interaction | Native bounded yaw/pitch look-preview, Swift facade and outlier tests | Physical headset behavioral study, human factors and target relevance validation |
| 30. Adaptive heterogeneous compute | Native hysteretic optional-quality governor with 30Hz recovery tests | Actual CPU/GPU/ANE scheduling, Core ML profiling and iPhone thermal/battery evaluation |

## Mandatory safety boundary

No platform module grants flight or gimbal authorization. The existing bench-only
command gate and physical controller remain unchanged. No raw DJI IMU, true
camera capture timestamps, verified external calibration or actual hardware
capability is fabricated by this release.

## Evidence provenance

The portable tests are Linux C++/Swift and Python plus GitHub CI where
executed. Do not mark hardware gates passed until device-side logs, firmware
version, exact iOS/SDK version, observed p95/p99 latency and repeatable
physical results are attached.

The app recorder exposes an explicit retention preview and confirmation.
A count applies only to finished, recognized sessions; current recording,
the latest shareable recording and unfinished folders are protected. Preview
does not write to the filesystem. The confirmation identifies the exact list
and chosen backup folder. The default is a private local backup and does not
free device storage. An owner-selected folder on a separate volume may free
local storage, but receives complete recordings including potentially private
location data. Never use an untrusted shared folder.

A verified backup is durably committed before any original is renamed.
The verifier regenerates the JSONL from the copied CRC journal and checks
byte equality with the complete export. Unsupported durability, access
failure, disk exhaustion, corruption or a changed preview stop the
transaction. A crash can leave a hidden staging or retired directory;
the app does not auto-delete it. Published backups remain available, and
the recording panel can restore the newest verified backup without consuming
it. Reselect an external folder after restarting the app.

Run `audit-gate app-retention` for isolated Swift fixtures covering the
preview, active-session protection, backup permission and disk-full errors,
interruption/retry, corruption, and restore. These are software fixtures.
