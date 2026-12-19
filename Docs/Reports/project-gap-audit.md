# AeroSpatial project gap audit

**Historical audit snapshot:** [52e717e][base] on `refactor/organized-source-layout`. The audit did not change code, configuration, tests, or status. It assessed readiness for third-party integration of civilian spatial sensing and mapping, including independent sensors, trusted poses and maps, deployment, diagnostics, and maintenance. Device scope was passive observation and export only.

## Severity criteria

- **Delivery blocker:** a demonstrated obstacle to supported delivery, installation, or integration; loss of critical persistence under normal operation; or missing license or release authorization.
- **High:** a workaround exists but core functionality, trust, privacy, recovery, or a deployment promise is materially affected.
- **Moderate:** a known constraint or alternative primarily affects operations, boundary coverage, or development cost.
- **Low:** localized friction without direct impact on correctness, integration, governance, or delivery.

**How to read the evidence:** Source line numbers refer to the historical snapshot. Hosted logs supplement local checks and establish only the scope they actually tested. The proposed `audit-gate` commands were not present at the audit baseline. A green suite does not replace a missing assertion. Shell variables refer to external work directories, actual evidence, or approved release URLs. A dimension scores 1 only when it has no demonstrated open gap; unknowns are not treated as proven defects.

## Observed test evidence

- The same-commit [Foundation run][foundation-run] passed 16/16 jobs. [C++ and Python][foundation] included 461 strict Python tests in 103.893 seconds without skips. [Spatial tests][spatial] included cross-session alignment. [Studio][studio] ran six browser diagnostics. The [iPhone simulator][ios] passed 19 tests and the [DJI build][dji] linked. [SDK packaging][assets] passed on three platforms as `local-unpublished-assets`. None of this establishes device or public distribution acceptance.
- Local layout and descriptive naming checks exited 0 with zero naming matches. The clean cloud environment initially lacked CMake and Swift; the full script exited 127 at CMake. A temporary native Release build subsequently passed 4/4. With mapping dependencies installed, time alignment, fusion, aligned maps, and online recovery passed 34/34 in 10.532 seconds. Portable recovery and device fixtures passed 12/12, focused SDK 19/19, and Studio logs and integration 6/6. Dependency-free Python counts only reproduced the quickstart discrepancy.
- Both SDK binary generations were inspected across three archives. An external Linux C client dynamically linked and ran; Windows imports and exports and the macOS floor came directly from binary inspection, not runner versions. Both anonymous release lookups returned 404; the [actual release POST][publish] returned 403 and the download matrix skipped. Privileged drafts and rules were not inspected.
- Missing device input produced stdout 0 and exit 1. Signature and software fixtures verified validator behavior, not physical measurements. No device commands were issued.

## Historical gap register

| Gap | Dimension | Finding | Snapshot references | Severity | Type | Closure criterion | Acceptance command |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Merge source refresh isolation | Mapping | Refreshing a superseded source changes its digest and invalidates otherwise healthy catalog queries. | `aerospatial_tools/Reconstruction/submap_refresh.py:54–75,100–108`; `aerospatial_tools/Integration/submap_catalog.py:113–141,232–244` | Delivery blocker | Code | Reject refreshes of retired sources or write a separate immutable revision; verify reopening and unrelated map queries. | `python -m unittest ToolkitTests.Storage.test_online_relocalization_and_merge` |
| Generic clock domains | Device independence | The C API, graph, and join accept only three demo clock domains. | `Kernel/include/aerospatial_runtime.h:75–98`; `Kernel/Runtime/clock_quality.cpp:31–37,65–69`; `Kernel/Engine/graph_config.cpp:44–49`; `Kernel/Engine/temporal_join.cpp:80–90,334–341` | Delivery blocker | Code | Support host registration and independent alignment of four domains while preserving legacy aliases and ABI. | `audit-gate host-clock-domains` |
| Third-party host example | SDK and embeddability | Public examples omit a headless third-party sensor-to-map pipeline. | `Examples/Consumer/main.cpp:13–64`; `Examples/Consumer/graph_c.c:20–51`; `Examples/ros2_loopback.py:12–39`; `.github/workflows/core-tests.yml:70–80` | Delivery blocker | Verification | Run an installed-only host with fixed sensor input and exercise pose, map, diagnostics, disconnect, failure, release, and reopen. | `audit-gate external-host` |
| macOS deployment floor | Platform compatibility | The Swift package advertises macOS 13, but both audited binaries report minos 26.0.0. | `Package.swift:6`; `.github/workflows/sdk-release-assets.yml:52–61,93–112`; `minos 26.0.0` | Delivery blocker | Code | Rebuild and pin both bundles at the supported floor; inspect minos and load them on that floor. | `xcrun vtool -show-build "$SDK_DYLIB"`; `audit-gate minimum-macos-loader` |
| Public release permission | Release and distribution | GitHub rejected the release write with HTTP 403 and anonymous users see 404 on both tags. | `.github/workflows/sdk-publication.yml:41–83`; [Release log][publish] | Delivery blocker | External dependency | Publish corrected pinned prereleases at the intended commits and pass the public matrix on all three platforms. | `curl -fsS "$OLD_RELEASE_API" && curl -fsS "$NEW_RELEASE_API"` |
| Missing project license in redistributed SDK | Licensing and third-party dependencies | All six SDK archives omit the project's MIT license; Linux contains only toolchain notices. | `LICENSE:12–13`; `Kernel/CMakeLists.txt:111–135`; `.github/workflows/sdk-release-assets.yml:113–118` | Delivery blocker | Code | Package and verify the exact license bytes and hashes from each source revision before signing. | `audit-gate sdk-license-notice` |
| Reconnect clock generations | Time alignment | A restarted sequence or source clock is rejected against the old high-water mark. | `Kernel/Engine/temporal_join.cpp:103–125,229–235`; `NativeTests/Engine/test_temporal_join.cpp:243–264` | High | Code | Atomically change source generation, remap the clock, and reject delayed old-generation packets. | `ctest --test-dir build-native -R '^native_temporal_join$' --output-on-failure` |
| Live exposure provenance | Time alignment | An ordinary NPZ can be accepted without exposure proof, and provenance need not distinguish replay from live. | `aerospatial_tools/Reconstruction/camera_stream.py:100–127,469–503,532–535`; `aerospatial_tools/Transport/capture_sync.py:74–91`; `App/Devices/DJIEncodedVideoReceiver.swift:18–23` | High | Code | Reject unproven live timestamps and explicitly mark replay, source, uncertainty, and time semantics. | `python -m unittest ToolkitTests.Spatial.test_incremental_camera` |
| Inertial timestamp evidence | Time alignment | IMU archives omit clock ID, calibration revision, and uncertainty, unlike camera frames. | `aerospatial_tools/Reconstruction/camera_stream.py:27–33,477–490`; `aerospatial_tools/Reconstruction/feature_window.py:92–107,115–121` | High | Code | Validate those fields before committing state; reject bad revisions and excess uncertainty, and verify drift against fixed truth. | `audit-gate imu-clock-contract` |
| Inconsistent timestamp domain for one source | Time alignment | Compact head-pose encoding defaults to host clock while JSON uses the headset clock. | `Core/Events/SpatialBus+Streams.swift:11–17`; `Core/Storage/CompactHeadCodec.swift:35–41`; `Core/Events/SpatialBus.swift:63–70`; `Tests/Storage/CompactHeadTests.swift:14–19` | High | Code | Share one explicit contract and assert matching domain, nanoseconds, and quality flags for both encodings and provenance types. | `swift test --filter CompactHeadTests` |
| Cold start against public ground truth | Pose fusion and trajectory | The benchmark initializes from truth, uses at most 61 frames, and checks only position RMSE. | `Scripts/qualification-euroc.py:99–110,145–157,197–212` | High | Verification | Pin full sequences and test cold initialization, position, orientation, relative drift, coverage, and loss-of-tracking fallback. | `audit-gate sequence-truth` |
| Sensor combination contract | Pose fusion and trajectory | Metric live paths require depth or calibrated stereo and inertial input; monocular replay is nonmetric and no unified matrix exists. | `aerospatial_tools/Reconstruction/camera_stream.py:72–89,100–127,477–490`; `aerospatial_tools/Reconstruction/camera_replay.py:230–246` | High | Design | Publish and test the supported sensor combinations, failure reasons, and units; reject false metric output from scaleless modes. | `audit-gate sensor-mode-matrix` |
| Tracking loss and online recovery | Pose fusion and trajectory | Malformed input and lost tracking share a rejection result; continuation depends on recently committed batches. | `aerospatial_tools/Reconstruction/camera_stream.py:405–466,491–515`; [Spatial estimation][spatial] | High | Design | Expose distinct states and calibrated reacquisition, block valid-pose publication while lost, and test recovery, bad candidates, and reopen. | `audit-gate tracking-recovery` |
| Rollback after map commit | Mapping | A successful merge overwrites the target; a failed-transaction rollback cannot restore the earlier content. | `aerospatial_tools/Geometry/online_map_merge.py:192–207`; [Spatial estimation][spatial] | High | Code | Keep verifiable revisions and dependency-checked rollback; restore the original digest and sources across two reopens and reject stale rollback. | `python -m unittest ToolkitTests.Storage.test_online_relocalization_and_merge` |
| Scene-scale baseline | Mapping | Small synthetic mapping runs do not prove real collection capacity, latency, or peak memory. | `Scripts/qualification-map.py:10–53`; `aerospatial_tools/Integration/submap_catalog.py:27–32` | High | Verification | Use pinned recorded data at the declared catalog limit to test incremental use, reopen, merge, RSS, latency, and map accuracy. | `audit-gate large-map` |
| Cross-calibration map interoperability | Mapping | Catalogs accept different calibrations but retrieval, alignment, and merge require the same ID. | `aerospatial_tools/Integration/submap_catalog.py:199–246`; `aerospatial_tools/Integration/submap_alignment.py:114–134`; `aerospatial_tools/Geometry/online_map_merge.py:142–147`; `alignment requires distinct frames under the same calibration` | High | Design | Require independent calibration compatibility and frame evidence, measure held-out points, and refuse incompatible or ambiguous candidates without changing the map. | `audit-gate cross-rig-map` |
| Device modules in portable core | Device independence | The headless Swift core still ships demo-specific capabilities, discovery, headset policy, scenarios, and iPhone formats. | `Package.swift:7–19` | High | Code | Split core, passive adapters, and demo code; keep compatibility shims and prove an external host links only the core. | `audit-gate core-only-package` |
| Distributed language contract matrix | SDK and embeddability | The release pipeline omits new C and Swift consumers built against the extracted shared SDK. | `.github/workflows/sdk-publication.yml:111–151`; `Scripts/Validation/qualify-sdk-release.py:193–225`; `Examples/Consumer/CMakeLists.txt:5–12`; `Core/Interop/NativeTypedGraph.swift:1` | High | Verification | Run old and new C, Python, and Swift against public extracted packages on supported configurations and record load paths and hashes. | `audit-gate distributed-language-matrix` |
| Unified cross-process hard budget | Resources and performance | In-process reservations, RSS samples, and declared buffers cannot enforce memory across a process tree. | `Docs/Development/RESOURCE_ADMISSION.md:3–19,59–68`; `Kernel/include/aerospatial_runtime.h:64–73`; [Foundation log][foundation] | High | Code | Enforce an authoritative host cap for concurrent decode, inference, and mapping; reject strict mode without such authority. | `audit-gate multi-process-quotas` |
| Strict NPU allocation | Resources and performance | QNN can probe and reject but exposes no independently verified allocation authority. | `aerospatial_tools/Memory/npu_memory_authority.py:90–116,119–128`; `allocation_authority=false`; `provider_loaded=false` | High | External dependency | Require a driver cap covering workspaces and shared allocations, verify the effective limit, and keep the no-authority exit 2. | `python -m aerospatial_tools.npu_memory_authority --maximum-bytes 67108864`; `allocation_authority=true` |
| Low-end performance envelope | Resources and performance | Separate throughput and peak metrics do not prove latency, frame drops, memory, power, or thermals on the minimum system. | `.github/workflows/core-tests.yml:87–94,208–225`; `Docs/DeviceAcceptance/iphone-endurance.md:28–42`; `Docs/Development/DEVELOPMENT_TRACKS.md:7–22` | High | Verification | Pin a real minimum device and workload; report p95/p99, frame rate, RSS, power, throttling, and drops against fixed limits. | `audit-gate minimum-device-workload` |
| Physical power-loss recovery | Reliability and data safety | Process kills and CRC tests do not establish commit durability after power loss and remount. | `Core/Storage/SegmentJournal.swift:31–36,48–69`; `ToolkitTests/Spatial/test_camera_checkpoint.py:86–105,127–134`; [Spatial estimation][spatial] | High | Physical device | Use disposable storage, controlled power cuts, and an independent commit record to verify the acknowledged state after restart. | `audit-gate power-loss-restart` |
| App session retention | Reliability and data safety | iOS segment limits apply per session and the offline tool does not manage historical app sessions. | `App/Services/SessionRecorder.swift:51–66`; `Core/Storage/SegmentJournal.swift:16–23,43–50`; `aerospatial_tools/Reconstruction/camera_retention.py:35–63,193–238`; `Docs/Validation/PORTABLE_PLATFORM_ACCEPTANCE.md:14` | High | Code | Integrate configurable retention and recovery; require backup and explicit deletion confirmation, including pressure, active-session, and restart tests. | `audit-gate app-retention` |
| Sharing unrecognized fields | Privacy and civilian compliance | Name-based redaction and unchecked custom kind/source identifiers are not a safe export boundary. | `aerospatial_tools/Data/privacy.py:15–26,49–65`; `Core/Storage/SessionPrivacyExport.swift:10–15,64–69`; `SECURITY.md:15–17` | High | Code | Require an allowlist or safe remapping and reject unknown values; test both bindings and keep the originals unchanged. | `audit-gate safe-export-schema` |
| Host privacy authorization and keys | Privacy and civilian compliance | App file protection and backup exclusions do not provide host authorization, key lifecycle, or auditable egress approval. | `App/Services/SessionRecorder.swift:51–66`; `App/ViewModels/AppModel+Recording.swift:78–98`; `Docs/Validation/PORTABLE_PLATFORM_ACCEPTANCE.md:14` | High | Design | Define responsibilities and exercise unauthorized access, export, backup, key rotation, and recovery. | `audit-gate host-data-policy` |
| Conflicting video governance documentation | Privacy and civilian compliance | Documentation says no live video ingestion, although the optional DJI app receives video callbacks. | `Docs/Safety/DATA_GOVERNANCE.md:3–10`; `App/Devices/DJIEncodedVideoReceiver.swift:1–24`; [DJI build][dji] | High | Design | Publish and test an inventory of live inputs, storage, logging, sharing, and authorization mapped to actual entry points. | `audit-gate governance-inventory` |
| Studio host diagnostics | Studio | A single local file and private event format do not support multiple independent host sources. | `Studio/serve.py:185–195,215–229,252–266`; `Studio/device_diagnostics.py:5–8,16–37`; `Studio/index.h`; [Studio log][studio] | High | Code | Define a stable contract and test two sources, isolation, reconnect, limits, and redaction with an independent host. | `audit-gate studio-external-source` |
| Clean Windows dependencies | Platform compatibility | Audited DLLs import VC runtime libraries, but the build runner has developer tools and public docs omit deployment prerequisites. | `.github/workflows/sdk-release-assets.yml:55,109–123`; `MSVCP140.dll`; `VCRUNTIME140_1.dll` | High | Verification | Declare and verify the runtime or use a validated static runtime; load the ABI and run a sample in a clean non-developer environment. | `audit-gate clean-windows-loader` |
| Release signing and trust root | Release and distribution | Manifest and archive hashes alone do not establish publisher or provenance. | `Scripts/Validation/qualify-sdk-release.py:193–225`; `.github/workflows/sdk-release-assets.yml:124–147` | High | Code | Sign every archive, pin identity and source, retrieve independent trust, and reject tampering, unknown identity, and missing signatures. | `audit-gate signed-release` |
| Install, upgrade, and rollback | Release and distribution | Prefix install and extraction tests omit in-place upgrade, rollback, and removal for third-party apps. | `Kernel/CMakeLists.txt:107–135`; `.github/workflows/sdk-release-assets.yml:109–147`; `Examples/Consumer/CMakeLists.txt:1–28` | High | Verification | Document and exercise parallel installs, atomic switching, corrupted upgrade refusal, rollback, removal, and user-data retention on all three platforms. | `audit-gate clean-install-upgrade-rollback` |
| Physical video and telemetry reconnect | Physical and field validation | SDK compilation and replay do not prove video and passive telemetry recovery on actual hardware. | `Docs/DeviceAcceptance/video-reconnect.md:1–19`; `aerospatial_tools/Devices/device_profiles.json`; [DJI build][dji] | High | Physical device | Record three witnessed bench reconnects and check fresh keyframes, latency, and stale-packet rejection. | `aerospatial-device-kit gate video-reconnect --input "$STAGE" --trust-store "$TRUST"` |
| Independent field trajectory | Physical and field validation | Public data and a reference format do not replace synchronized measurements from target hardware and an independent instrument. | `Scripts/qualification-euroc.py:145–157,197–212`; `Docs/DeviceAcceptance/field-track.md:1–19` | High | Physical device | Collect calibrated trajectories and held-out points and test coverage, control points, and RMSE using signed observations. | `aerospatial-device-kit gate field-track --input "$STAGE" --trust-store "$TRUST"` |
| Physical acceleration and VRAM pressure | Physical and field validation | CPU and CUDA software tests omit execution placement, thermals, power, and allocation pressure on physical NVIDIA and Apple systems. | `.github/workflows/core-tests.yml:103–110`; `Docs/DeviceAcceptance/accelerator.md:15–73`; [Foundation log][foundation] | High | Physical device | Run matched CPU and accelerated loads; collect signed native evidence, power and thermals, and authoritative VRAM pressure where applicable. | `aerospatial-device-kit gate accelerator --input "$STAGE" --trust-store "$TRUST"` |
| Physical iPhone endurance | Physical and field validation | Simulator durability does not prove hour-long operation with independent clock anchors, resource pressure, or real recovery. | `App/Services/EnduranceObservation.swift:49,107`; `Docs/DeviceAcceptance/iphone-endurance.md:13–47`; [iPhone simulator][ios] | High | Physical device | Record endurance on a signed physical iPhone and verify storage denial, foreground return, and restart recovery. | `aerospatial-device-kit gate iphone-endurance --input "$STAGE" --trust-store "$TRUST"` |
| Focused suites passing with skips | Test quality | Some focused commands exit 0 after skipping mandatory tests; a missing-SDK sample skipped 8 of 11. | `Scripts/Validation/run-regression-suite.py:45–56`; `.github/workflows/core-tests.yml:77–78,286–298` | High | Verification | Use strict expected counts and zero skips; missing SDK or dependencies must exit nonzero. | `audit-gate focused-test-enforcement` |
| Incorrect quickstart dependencies | Documentation and developer experience | The documented no-dependency full suite actually needs mapping, privacy, and inference dependencies. | `README.md:224–243`; `.github/workflows/core-tests.yml:95–111`; `Ran 354 tests` | High | Code | Separate the dependency-free demo from full locked setup; verify both on clean systems. | `audit-gate documented-quickstart` |
| Windows check-script temporary files | Documentation and developer experience | A predictable path is overwritten and removed, risking existing files and concurrent checks. | `Scripts/Run-Checks.ps1:21–27`; `aerospatial_tools/Simulation/simulation.py:24` | High | Code | Use a per-invocation temporary directory and test two parallel runs with an untouched pre-existing sentinel. | `audit-gate windows-checks-isolation` |
| Dependency and asset provenance inventory | Licensing and third-party dependencies | No reviewable per-platform inventory distinguishes SDK components, runtime notices, supplier SDKs, model licenses, and data redistribution scope. | `pyproject.toml:14–18`; `aerospatial_tools/Algorithms/model_catalog.py:22–43`; `Fixtures/models.json:1–10`; `Scripts/qualification-euroc.py:1–8`; `Podfile:1–10` | High | Verification | Record versions, sources, distributions, and reviewed license boundaries for all supported platforms. | `audit-gate software-and-data-manifest` |
| Python import identity | Code quality and maintainability | Flat and grouped paths can create duplicate types or fail on missing relative imports. | `aerospatial_tools/__init__.py:11–16`; `aerospatial_tools/Transport/bus_events.py:14`; `Scripts/check-layout.py:89–97` | High | Code | Keep one canonical module identity and legacy re-exports; prove matching classes and exceptions in an installed wheel. | `audit-gate installed-import-identity` |
| Bounded reordering | Time alignment | Single-source input must be strictly monotonic despite interleaving across streams. | `Kernel/Engine/temporal_join.h`; `Kernel/Engine/temporal_join.cpp:116–125`; `NativeTests/Engine/test_temporal_join.cpp:266–281` | Moderate | Design | Define a bounded per-source reorder window and watermark; verify in-window equivalence and separate late and duplicate counts. | `audit-gate temporal-reordering` |
| Shared library export boundary | SDK and embeddability | Automatic Windows exports expose thousands of names, mostly outside the public C prefix. | `Kernel/CMakeLists.txt:114–126`; `objdump -p` | Moderate | Code | Pin approved C exports on Windows and macOS and run the legacy header consumer. | `audit-gate sdk-export-allowlist` |
| Inference deadline before staging | Resources and performance | Child watchdogs do not cover parent-side load, staging, or serialization. | `aerospatial_tools/Perception/accelerator_scheduler.py:316–356` | Moderate | Code | Apply the wall deadline to preparation, I/O, execution, and cleanup and verify resource recovery under slow inputs. | `audit-gate scheduler-wall-deadline` |
| Regional compliance responsibilities | Privacy and civilian compliance | There is no auditable host-declared rule selection for collection, storage, or sharing. | `SECURITY.md:1–17`; `Docs/Safety/DATA_GOVERNANCE.md:3–19` | Moderate | Design | Provide host-defined policy hooks and explicit responsibility; test two policies, unknown-region refusal, and audit events. | `audit-gate regional-policy` |
| Studio diagnostic history | Studio | Latest-only rendering hides transient callback failures and thermal changes. | `Studio/device_diagnostics.py:65–69`; `Studio/index.h`; `Studio/serve.py:80–117` | Moderate | Code | Keep a bounded timeline and exercise changes, stale or invalid records, and recovery in the real browser. | `audit-gate studio-diagnostic-history` |
| Studio stalls after repeated sessions | Studio | The replay set reaches capacity and starts marking new sessions as replays. | `Studio/device_diagnostics.py:48–65`; `Studio/serve.py:185–229`; `current`; `replayed` | Moderate | Code | Rotate bounded per-source generations, accept the 515th new session, and still reject old replays. | `audit-gate studio-session-rotation` |
| Host coordinates in Studio imports | Studio | The browser accepts fixed internal coordinates and limits without a validated host site transform. | `Studio/index.h`; `aerospatial_tools/Integration/scene_export.py:9–23`; [Studio log][studio] | Moderate | Code | Validate a declared frame, units, and transform while preserving report binding; render correct external scenes and reject invalid inputs. | `audit-gate studio-host-coordinate-import` |
| Architecture support contract | Platform compatibility | Bundles exist only for Linux x86_64, Windows x86_64, and macOS arm64; there is no unified binary versus source support matrix. | `.github/workflows/sdk-release-assets.yml:50–61`; [SDK assets][assets] | Moderate | Design | Declare supported OS, architecture, accelerator, and binding tuples; validate each downloadable target and reject unsupported combinations. | `audit-gate supported-targets` |
| Physical headset orientation and recovery | Physical and field validation | No actual pairing, independent angle measurements, or blind-listening data have been collected. | `Docs/DeviceAcceptance/airpods.md:1–19`; [iPhone simulator][ios] | Moderate | Physical device | Use a paired device and independent reference; verify angle, blind listening, reconnect, and stale data thresholds. | `aerospatial-device-kit gate airpods --input "$STAGE" --trust-store "$TRUST"` |
| Passive fixed camera | Physical and field validation | Only software gates exist, with no independent measurements of a physical stationary camera. | `Docs/DeviceAcceptance/passive-camera.md:1–19`; `ToolkitTests/Storage/test_passive_device_evidence.py` | Moderate | Physical device | Use a passive camera and external inclinometer; verify sustained samples, angle accuracy, and no outputs. | `aerospatial-device-kit gate passive-camera --input "$STAGE" --trust-store "$TRUST"` |
| Real network operation | Physical and field validation | The ROS sample exchanges synthetic poses locally, not across separate hosts under faults. | `Examples/ros2_loopback.py:1,12–39`; `.github/workflows/core-tests.yml:415–430`; [ROS log][ros] | Moderate | Verification | Use pinned recordings on isolated network hosts and observe loss, delay shifts, disconnect, reconnect, and rejection of stale live data. | `audit-gate external-network` |
| Performance smoke tests without enforcement | Test quality | The native benchmark prints throughput but does not fail on a regression. | `Kernel/Tools/work_benchmark.cpp:23–39`; `.github/workflows/core-tests.yml:65–94`; [Foundation log][foundation] | Moderate | Verification | Test repeatable throughput and tail latency with absolute, relative, and slowdown criteria under a fixed resource tier. | `audit-gate benchmark-regression` |
| Broken editable install path | Documentation and developer experience | The development guide references a removed Toolkit directory and the documented command fails. | `Docs/Development/DEVELOPMENT.md:17`; `pyproject.toml:1–9,24–29`; `pip install -e Toolkit`; `not a valid editable requirement` | Moderate | Code | Use the real project root and verify both CLI help commands from outside clean installed environments. | `audit-gate documented-editable-install` |
| Incomplete Windows check entry point | Documentation and developer experience | The documented script omits the shared SDK and permits required tests to be skipped. | `README.md:253`; `Scripts/Run-Checks.ps1:5,15–18`; `Scripts/run-checks.sh:21–40`; [Foundation log][foundation] | Moderate | Code | Require SDK and dependencies, run the same strict test entry point, and fail when prerequisites are absent. | `pwsh -File Scripts/Run-Checks.ps1` |
| Release tooling Python floor | Documentation and developer experience | Python 3.10 is advertised but release scripts use 3.11-only file_digest. | `README.md:224`; `pyproject.toml:9`; `Scripts/Validation/qualify-sdk-release.py:77`; `Scripts/Validation/publish-sdk-release.py:190–193`; `.github/workflows/sdk-release-assets.yml:81–83` | Moderate | Code | Use compatible streaming hashing or declare and enforce a different floor; test supported and unsupported interpreters. | `audit-gate documented-python-support` |
| Reproducible build dependencies | Licensing and third-party dependencies | Lower bounds and movable dependency or Action tags let builds silently drift. | `pyproject.toml:14–18`; `.github/workflows/core-tests.yml:101–102,398–402`; `.github/workflows/sdk-publication.yml:50–74` | Moderate | Code | Lock platform/runtime/CI dependencies, pin Actions used with write access, and validate resolved provenance. | `audit-gate dependency-reproducibility` |
| Camera service responsibility boundaries | Code quality and maintainability | One function combines protocol, resource admission, estimation state, and persistence. | `aerospatial_tools/Reconstruction/camera_stream.py:275–520`; `Docs/Development/DEVELOPMENT.md:19–27` | Moderate | Code | Separate bounded dispatch, pure transitions, and atomic commit without changing behavior; validate the registered complexity and regression gates. | `audit-gate camera-service-boundaries` |

## Counts

The 56 original gaps exclude duplicate evidence and coupling locations.

**Severity:** 6 delivery blockers, 33 high, 17 moderate, and 0 low.

**Type:** 28 code, 11 verification, 7 physical-device, 2 external dependency, and 8 design.

## Historical result by dimension

| Dimension | 0 or 1 | Gaps |
| --- | --- | --- |
| Time alignment | 0 | 5 |
| Pose fusion and trajectory | 0 | 3 |
| Mapping | 0 | 4 |
| Device independence | 0 | 2 |
| SDK and embeddability | 0 | 3 |
| Resources and performance | 0 | 4 |
| Reliability and data safety | 0 | 2 |
| Privacy and civilian compliance | 0 | 4 |
| Studio | 0 | 4 |
| Platform compatibility | 0 | 3 |
| Release and distribution | 0 | 3 |
| Physical and field validation | 0 | 7 |
| Test quality | 0 | 2 |
| Documentation and developer experience | 0 | 5 |
| Licensing and third-party dependencies | 0 | 3 |
| Code quality and maintainability | 0 | 2 |

## Demo application coupling inventory

Each entry is an independently movable boundary, potentially spanning several source locations. The nine entries exclude the adapters themselves, generic safety comments, and genuinely reusable data types.

| Boundary | Code evidence | Separation |
| --- | --- | --- |
| Clock domains and defaults | `Kernel/include/aerospatial_runtime.h:75–98`; `Kernel/Runtime/clock_quality.cpp:19–34,64–71`; `Kernel/Engine/engine.cpp:316`; `Kernel/Engine/graph_config.cpp:43–47`; `Kernel/Engine/temporal_join.cpp:75–85,333–340`; `Kernel/Engine/cue_state.h`; `Core/Events/SpatialBus.swift:4–9,63–70`; `aerospatial_tools/Transport/bus_events.py:21–24`; `Studio/graph.h`; `Kernel/Engine/cue_state.hpp:23–36`; `Studio/graph.html:73–78` | Keep generic clock registration in the engine and map device clock aliases at the adapter boundary. |
| Device profiles and nominal capabilities | `Core/Algorithms/Models.swift:44–91`; `Core/Devices/AircraftProfile.swift:4–20`; `Core/Devices/DeviceCapabilities.swift:3–39`; `Core/Devices/DeviceDiscovery.swift:26–45`; `Core/Devices/ObservationPolicy.swift:18–59` | Move device discovery, capability presets, and approval policy into passive adapters; the engine consumes observations and generic capabilities. |
| Fixed demo bus topology | `Core/Events/SpatialEvent.swift:3–10`; `Core/Events/SpatialBus.swift:17–35`; `aerospatial_tools/Transport/bus_events.py:16–24,71–73` | Let the core wrapper accept host topics, queue settings, and backpressure policy; keep the demo graph as a preset. |
| Head pose and telemetry bridge | `Core/Events/SpatialBus+Streams.swift:11–26`; `Core/Events/SpatialIngressPublisher.swift:14–48`; `Core/Timing/Synchronization.swift:4–106`; `Core/Safety/SensorHealth.swift:87–93`; `Core/Storage/CompactHeadCodec.swift:35–46` | Move convenience encodings, health metrics, and device-specific timing into observation adapters; keep explicit source timestamps. |
| Callback fragment ingress | `Core/Video/VideoPacketPublisher.swift:3–8,100–101,135–136,152–155`; `Core/Video/VideoIngress.swift:4–49` | Keep a generic H.264 assembler, with adapter-provided fragments, receive clock, and reset. |
| Demo computations and safety boundaries | `Core/Tracking/HeadTracking.swift:59–122`; `Core/Tracking/PassiveAdvisor.swift:35–64`; `Core/Tracking/HeadRelativeAwareness.swift:26–62`; `Core/Algorithms/AdaptivePerception.swift:23–44`; `Core/Safety/CommandGate.swift:35–79`; `Core/Safety/SafetySupervisor.swift:5–24` | Move device policies and demo cues to an optional module. Keep generic pose, frame transforms, and health status in the core, without device control. |
| Demo execution entry points | `Package.swift:7–19`; `Core/Storage/ScenarioRunner.swift:24–107`; `Kernel/Tools/engine_demo.cpp:17–30`; `Kernel/CMakeLists.txt:107–114,136–138` | Make demo generators and command-line tools depend on the core instead of compiling scenarios into its public target. |
| Device diagnostics and archival policy | `Core/Storage/EnduranceResourceTrace.swift:33,65`; `Core/Storage/StudioDeviceDiagnostic.swift:4–10`; `Core/Storage/SessionPrivacyExport.swift:10–12`; `aerospatial_tools/Data/audit.py:7–10` | Accept named schemas in generic logs and audits; configure phone and device-specific fields separately. |
| Replay inertial mounting priors | `aerospatial_tools/Reconstruction/camera_replay.py:243–251`; `aerospatial_tools/Reconstruction/camera_stream.py:105–108` | Use generic rigid calibration; convert legacy device mount aliases only in adapters. |

## Recommended closure order

1. **Fix delivery blockers in parallel:** protect merge lineage, register generic clocks, and rebuild licensed SDKs for the declared operating-system floor. Do not release the historical staging artifacts.
2. **Verify a clean third-party host:** run input, pose, mapping, recovery, and diagnostic paths after clock and catalog fixes. Complete the binding, export, clean-host, signing, and upgrade matrices using corrected artifacts.
3. **Publish and verify:** have an authorized maintainer publish the exact approved bundles and independently verify their public bytes and actual load behavior.
4. **Finish core boundaries and governance:** correct time semantics, reordering, tracking, and cross-calibration after clock and map regressions pass. Stabilize persistence before retention, privacy, and regional policy; stabilize inputs and isolation before Studio and developer tests.
5. **Collect physical and scale evidence:** use fixed gates, independent witnesses, and clean public packages for minimum hardware, remote networking, full public sequences, field truth, physical devices, and controlled power loss. Maintain strict NPU refusal unless allocation authority exists.
6. **Lock dependencies and rerun public entry points:** verify clean installs, release checks, and all focused suites with zero skips; retain build measurements.

## Not evaluated in the historical audit

- Full original EuRoC sequences and other recorded corpora. Obtain and verify origin and digests, then run the fixed trajectory protocol. Script thresholds were reviewed.
- Actual firmware, independent witnesses, signed device captures, physical power loss, low-end systems, and long-running multi-host networking. These require authorized devices and independent instruments and records.
- Physical loading on the minimum macOS release and Windows without developer tools. Binary metadata was inspected; exact system images or devices are needed.
- License compatibility, supplier agreements, and current vulnerability advisories. This report establishes repository, package, and documentation facts, not third-party legal authorization.
- Administrative defaults, private drafts, and branch protection. Restricted API access returned 403; the publisher failure does not establish any particular rule.
- Unusual media and filesystem boundaries, the local PowerShell entry point, undeclared platforms, and enterprise concurrency. These require appropriate fault fixtures, Windows images, and load tests.
- Line or branch coverage percentages and mutation scores. This audit uses item-specific gates, assertions, targeted runs, and negative controls; simulator-only physical items are labeled separately.

[base]: https://github.com/hwspen7/AeroSpatial/commit/52e717ed3bb185b37225a8ac37bd1339ee6593ba
[foundation-run]: https://github.com/hwspen7/AeroSpatial/actions/runs/50403937383
[foundation]: https://github.com/hwspen7/AeroSpatial/actions/runs/50403937383/job/155513173340
[spatial]: https://github.com/hwspen7/AeroSpatial/actions/runs/50403937383/job/155513173409
[studio]: https://github.com/hwspen7/AeroSpatial/actions/runs/50403937383/job/155513173569
[ros]: https://github.com/hwspen7/AeroSpatial/actions/runs/50403937383/job/155513173338
[ios]: https://github.com/hwspen7/AeroSpatial/actions/runs/50403937333/job/155513172527
[dji]: https://github.com/hwspen7/AeroSpatial/actions/runs/50403937287/job/155513172521
[assets]: https://github.com/hwspen7/AeroSpatial/actions/runs/50403937313
[publish]: https://github.com/hwspen7/AeroSpatial/actions/runs/50403169663/job/155510902219

## Final re-audit

The exact tested software revision was [e0882bb](https://github.com/hwspen7/AeroSpatial/commit/e0882bb191cb6997482fa6042c66e5cc37d4f11d).
See [acceptance commands and outputs](../../status.md#exact-developer-tooling-and-repository-audit-receipts).
Foundation passed 17/17 and the iPhone simulator passed 23/23. Strict Python passed
664/664 without skips on Linux, macOS, and Windows. Of the 56 original gaps, 44 were 1 and 12 were 0.

### Sixteen dimensions

| Dimension | State 1 | State 0 | Original items still open |
| --- | ---: | ---: | --- |
| Mapping | 4 | 0 | — |
| Device independence | 2 | 0 | — |
| SDK and embeddability | 2 | 1 | Distributed language contract matrix |
| Platform compatibility | 3 | 0 | — |
| Release and distribution | 1 | 2 | Public release permission, Release signing and trust root |
| Licensing and third-party dependencies | 3 | 0 | — |
| Time alignment | 5 | 0 | — |
| Pose fusion and trajectory | 3 | 0 | — |
| Resources and performance | 2 | 2 | Strict NPU allocation, Low-end performance envelope |
| Reliability and data safety | 1 | 1 | Physical power-loss recovery |
| Privacy and civilian compliance | 4 | 0 | — |
| Studio | 4 | 0 | — |
| Physical and field validation | 1 | 6 | Physical video and telemetry reconnect, Independent field trajectory, Physical acceleration and VRAM pressure, Physical iPhone endurance, Physical headset orientation and recovery, Passive fixed camera |
| Test quality | 2 | 0 | — |
| Documentation and developer experience | 5 | 0 | — |
| Code quality and maintainability | 2 | 0 | — |

### Original items, one by one

| Gap | 0 or 1 | Evidence |
| --- | :---: | --- |
| Merge source refresh isolation | 1 | Original merge and reopen regression passed: retired-source refresh was refused and unrelated maps remained queryable. |
| Generic clock domains | 1 | host-clock-domains 4/4: four independent domains align and legacy ABI remains compatible. |
| Third-party host example | 1 | external-host ran from an installation: two maps, three failure rejections, five releases, and a clean reopen. |
| macOS deployment floor | 1 | Approved floor: Apple Silicon macOS 27.0. A hosted physical 27.0.1 environment loaded both ABI generations; both Mach-O binaries report minos 27.0. |
| Public release permission | 0 | Both anonymous tag lookups returned HTTP 404. Publication has not completed. |
| Missing project license in redistributed SDK | 1 | sdk-license-notice verified all six original MIT texts and their SHA-256 digests. |
| Reconnect clock generations | 1 | Native temporal join accepted the new generation and refused stale packets; dedicated fixture repeated 100 times. |
| Live exposure provenance | 1 | Incremental camera 12/12: live input requires evidence; replay is explicitly labeled. |
| Inertial timestamp evidence | 1 | imu-clock-contract rejects incorrect calibrations, clock domains, and uncertainty before commit. |
| Inconsistent timestamp domain for one source | 1 | CompactHeadTests 2/2: both encodings agree on time domain, nanoseconds, and quality. |
| Cold start against public ground truth | 1 | sequence-truth: independent TUM-VIE data 429/429; tracking-loss negative control and three error groups passed. |
| Sensor combination contract | 1 | sensor-mode-matrix 8/8: six combinations; nonmetric results have no meter units. |
| Tracking loss and online recovery | 1 | tracking-recovery 8/8: rejects lost tracking and corrupt evidence, reacquires, and reopens. |
| Rollback after map commit | 1 | Original merge regression 13/13: reopened with original digest and source; rejected stale and dependency-conflicting rollback. |
| Scene-scale baseline | 1 | large-map: 16 sessions and 16,384 landmarks; recorded-run peak RSS 96,817,152 bytes. |
| Cross-calibration map interoperability | 1 | cross-rig-map 5/5: maximum held-out error 4 mm against a 20 mm cap. |
| Device modules in portable core | 1 | core-only-package: independent Swift host linked only the core. |
| Distributed language contract matrix | 0 | Local artifact matrix passed. Both public tags returned HTTP 404; the public matrix did not run. |
| Unified cross-process hard budget | 1 | multi-process-quotas: authoritative Linux and Windows caps; strict macOS request rejected without authority. |
| Strict NPU allocation | 0 | Driver allocation authority unavailable; probe exited 2. |
| Low-end performance envelope | 0 | All three fixed-fixture runs delivered 120/120 on time. p99: 27.074, 27.048, and 22.887 ms versus 150 ms. Physical i3 power and throttling evidence is pending. |
| Physical power-loss recovery | 0 | Controlled power, independent instrumentation, and witness evidence are missing. Process termination is not a power cut. |
| App session retention | 1 | app-retention verifies backup before deletion, pressure, active sessions, and restart controls. |
| Sharing unrecognized fields | 1 | safe-export-schema: Swift and Python rejected unknown fields without modifying originals. |
| Host privacy authorization and keys | 1 | host-data-policy: unauthorized reads, writes, sharing, and backup refused; rotation and recovery verified. |
| Conflicting video governance documentation | 1 | governance-inventory maps actual capture, logging, persistence, and sharing to authorization. |
| Studio host diagnostics | 1 | studio-external-source: actual Chromium tested two-source isolation and fault recovery. |
| Clean Windows dependencies | 1 | clean-windows-loader: both ABI generations loaded on Windows Server Core build 26100 without developer tools or VC Redistributable. |
| Release signing and trust root | 0 | Missing signatures were refused; signed distribution bundles for both generations have not been supplied. |
| Install, upgrade, and rollback | 1 | clean-install-upgrade-rollback: all three platforms covered migration, corrupt-upgrade refusal, rollback, and user-file retention. |
| Physical video and telemetry reconnect | 0 | No signed stationary capture with three physical reconnects. |
| Independent field trajectory | 0 | No synchronized trajectory or held-out points from target hardware and independent optical or RTK equipment. |
| Physical acceleration and VRAM pressure | 0 | No physical NVIDIA/Apple placement, power, thermal, or authoritative VRAM pressure evidence. |
| Physical iPhone endurance | 0 | Simulator results are separate; the physical endurance and recovery bundle is missing. |
| Focused suites passing with skips | 1 | Focused count gate 9/9; missing SDK, dependencies, and empty suites all returned nonzero. |
| Incorrect quickstart dependencies | 1 | Linux no-dependency demo produced 64 records and the locked Python suite passed 664/664; documented macOS POSIX and Windows PowerShell paths were also rerun. |
| Windows check-script temporary files | 1 | Two parallel Windows runs used separate temporary directories and preserved the existing sentinel SHA-256. |
| Dependency and asset provenance inventory | 1 | software-and-data-manifest: 39 components, 13 repository assets, and five external inputs; both generations verified on three platforms. |
| Python import identity | 1 | Installed-wheel identity check 1/1 each on Linux, macOS, and Windows; old and new imports resolve to the same types and exceptions offline. |
| Bounded reordering | 1 | temporal-reordering tests in-window ordering, out-of-window dropping, and separate duplicate counts. |
| Shared library export boundary | 1 | sdk-export-allowlist: 136 legacy and 142 current exports matched; the old client runs against both. |
| Inference deadline before staging | 1 | scheduler-wall-deadline verifies parent-side preparation, child stop, cleanup, resource recovery, and quota preservation. |
| Regional compliance responsibilities | 1 | regional-policy: two host policies, unknown-region rejection, and an auditable refusal. |
| Studio diagnostic history | 1 | studio-diagnostic-history: actual browser timeline, expiry, out-of-order inputs, and recovery. |
| Studio stalls after repeated sessions | 1 | studio-session-rotation: admits the 515th new session and refuses old replays. |
| Host coordinates in Studio imports | 1 | studio-host-coordinate-import: external transforms checked against reference truth plus nine negative classes. |
| Architecture support contract | 1 | supported-targets: 3 targets and 6 archives; undeclared targets rejected. |
| Physical headset orientation and recovery | 0 | No paired AirPods run with independent angle measurements, reconnect recovery, and blind listening. |
| Passive fixed camera | 0 | No stationary, unpowered camera evidence and independent angle witness. |
| Real network operation | 1 | external-network: separate non-loopback virtual stacks, 8/8 replay deliveries, 2 stale rejections, 6 timeouts, and zero replays labeled live. Independent physical clocks were not tested. |
| Performance smoke tests without enforcement | 1 | benchmark-regression: 5 rounds by 4 workloads; independent native baseline and absolute, relative, and slowdown checks. |
| Broken editable install path | 1 | Both CLI help commands ran outside the checkout in clean virtual environments on all three operating systems. |
| Incomplete Windows check entry point | 1 | Documented PowerShell entry passed C++ 44/44 and Python 664/664 with no skips; missing shared SDK or NumPy failed. |
| Release tooling Python floor | 1 | documented-python-support: real archive checks on CPython 3.10 and platform runs on 3.11; 3.9 exited 2. |
| Reproducible build dependencies | 1 | Three platforms passed hash-locked installs, builds, and dependency receipts; write-enabled workflow Actions are pinned to commits. |
| Camera service responsibility boundaries | 1 | Original command passed 44/44 with no skips; dispatch, transitions, atomic commit, corruption, and timeout rollback exercised. |

### Additional findings from the re-audit

| Gap | 0 or 1 | Evidence |
| --- | :---: | --- |
| Focused runner absent from provenance manifest | 1 | The old candidate reported `workflow input declarations differ`. Rebuilt locked provenance from the actual configuration; exact SDK checks and full regression passed. |
| Independent link unavailable in network trial | 1 | All 20 original deliveries timed out. Preserved separate stacks and a real virtual link, corrected the observer relay route, and passed loss, delay, interruption, corruption, and stale-data checks with the same recording. |
| Test directory exceeded the file cap | 1 | The hosted gate found 13 files against a limit of 12. After moving the relevant tests to Networking, clean-checkout layout and naming passed. |
| Windows test reader blocked cleanup | 1 | Two WinError 32 failures came from an open SQLite test read connection. Explicit closure preserved the original assertions; Windows passed 664/664. |
| Synchronous disk writes blocked measurement | 1 | Failed trials with synchronous frame commits, a dedicated block-backed runner, and bounded independent commits were retained. Ordered FULL WAL writes with acknowledgment after commit met the original threshold in [all three trials](https://github.com/hwspen7/AeroSpatial/actions/runs/50440420417/job/155635101610). Physical i3 qualification remains open in the original register. |

### Remaining owner or bench actions

- **GitHub SDK publication:** Run **SDK release assets** from the approved development branch with `sign_bundles`. Attach the archives, manifests, and matching Sigstore bundles from the same run to the two approved public prereleases. Do not substitute unsigned artifacts. After publication, run `python Scripts/Distribution/resume-sdk-public-matrix.py target-support-receipt.json`.
- **Minimum target:** Run `audit-gate minimum-device-workload --native --recorded-archive V1_01_easy.zip` on a physical Linux Intel Core i3-12100 with the required block device and pinned EuRoC archive. Keep the original power and thermal records and three trials.
- **Strict NPU:** Use a QNN device with an independently readable hard cap and driver measurement authorization; run `python -m aerospatial_tools.npu_memory_authority --maximum-bytes 67108864`.
- **Physical power loss:** Use a disposable test disk, an independent commit recorder, and controlled power. Follow `Docs/DeviceAcceptance/power-loss-restart.md` and run `audit-gate power-loss-restart --report report.json --instrument instrument.json --commit "$REV" --review witness-review.json --trust-store trusted-witnesses.json`.
- **Video reconnect:** Use a supported stationary camera and passive telemetry chain. Record three physical interruptions and run `aerospatial-device-kit gate video-reconnect --input "$STAGE" --trust-store "$TRUST"`.
- **Independent trajectory:** Capture synchronized measurements and held-out points with target sensors and an independent optical tracker or RTK. Run `aerospatial-device-kit gate field-track --input "$STAGE" --trust-store "$TRUST"`.
- **Physical acceleration:** Record CPU and accelerated execution, power and thermals, and authorized VRAM caps on a physical NVIDIA GPU and Apple Silicon host. Run `aerospatial-device-kit gate accelerator --input "$STAGE" --trust-store "$TRUST"`.
- **iPhone endurance:** Use a physical iPhone with a signed build and independent clock. Record sustained operation, storage denial, background return, and restart per the runbook, then run `aerospatial-device-kit gate iphone-endurance --input "$STAGE" --trust-store "$TRUST"`.
- **AirPods:** Pair the headset and use an independent angle instrument. Record reconnect and blind listening, then run `aerospatial-device-kit gate airpods --input "$STAGE" --trust-store "$TRUST"`.
- **Passive fixed camera:** Use a stationary camera with no powered output and an independent angle reference. Run `aerospatial-device-kit gate passive-camera --input "$STAGE" --trust-store "$TRUST"`.
