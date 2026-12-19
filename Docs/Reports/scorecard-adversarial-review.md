# Engine capability scorecard adversarial review

Audited development revision: `d44ff6a25952e9fb45b15cf3c7af8ca9c021d29f`. Scope: civilian sensing and mapping with an observational SDK. No actuation tests were requested or performed. This report is the only tracked audit change. Fresh faults were applied in disposable clones or a disposable package, evaluated by unchanged detectors, and discarded. No historical pass assertion was accepted as fresh evidence.

| Review question | Verdict | Fresh evidence |
| --- | ---: | --- |
| Is the full published score independently supported as a capability rating? | 0 | Fault survivors, data dependencies, public-sequence generalization failures, and public-contract contradictions below. |
| Is there a completed fresh fault challenge for every row? | 1 | 69 challenges; 49 detected, 20 survived. Infrastructure failure, malformed injection and syntax failure do not earn detection credit. |
| Does the audit verify physical DJI readiness? | 0 | Software simulations, non-DJI public raw-sensor replay and an independently instrumented C host do not supply real DJI flight evidence. |
| Is the semantic public-claim audit exhaustive? | 0 | Full scoped files indexed; checked wording is separately enumerated. |

Independent score: **50.32/100**; **49.68** points below the card. Mutation-only sensitivity score before excluding dependent rows: **72.41/100**. Scoring rule and evidence follow.

## Freeze and chronology

| Predicate | Verdict | Evidence |
| --- | ---: | --- |
| Frozen literal rows, invocations, counts and weights were preserved. | 1 | `git log --follow -p -- Docs/ReleaseEngineering/engine-capability-scorecard.md` contains zero edits/deletions of earlier gate rows. `ae6e5c7` wrote 42; `4ff8edc`, `417e7df`, `775faa8`, `3907831`, `cbd47b2` appended 8, 9, 6, 2, 2. |
| Every appended row was immediately protected. | 0 | `5d9c33c` pinned 42, `e3ce5e3` pinned 50 before the next append, `7fee828` pinned 65 before the two subsequent appends, and `ce25780` pinned 69. The intervening unprotected populations were 8, 15 and 4. No literal tampering was observed in those intervals. |
| Every numerical policy preceded implementation and the effective workload remained fixed. | 0 | `6678d55` preceded the initial fusion/clock/mount rules and card. `0c45afa` introduced public cold-start thresholds with implementation and tests. `6bf9129` preceded the optional physical-measurement implementation; its shared/independent pressure uncertainty attribution changed alongside code in `6b94973`. `9aaab2c` preceded `1287cc5` for installed worker bounds. `a387078` added inertial one-second map keyframe enrollment after row `cbd47b2` and before `5c1cc59`; each pose remains emitted, but full landmark enrollment is no longer charged to every ACK. `d0785a9` moved solver imports into configuration and full scene rendering into explicit map retrieval; it added a test prohibiting a full render on the pose ACK. The numeric 150 ms p95 stayed fixed; the work measured under that number changed. The timing claim applies to the later operation. |

The following are all edits that removed/replaced lines in the threshold file; other threshold edits were insertions. Reproduction: `git log --follow -p -- Docs/ReleaseEngineering/thresholds.md`; compare strict ancestry with `git merge-base --is-ancestor BEFORE AFTER`. The digest in `Observation/capability_score.py` protects text; it does not freeze test bodies, fixtures, parameter derivation, or executable paths.

| Commit | Change relative to freeze |
| --- | --- |
| `1a8b95e` | Post-freeze wording: same 0.90 image correlation expressed as a 10% normalized deficit. No numerical widening found. |
| `6b94973` | Post-freeze changes to attribution and shared-vs-independent pressure/temperature/datum uncertainty, together with implementation. |
| `2a5362f` | After original freeze, before affected added row: fixed 3 m archive-route cells replaced by an optical-envelope formula on the same archive later used for the workload; `aae227e → 2a5362f → 775faa8` and `2a5362f → c061c82`. |
| `e9d6b98` | After original freeze, before the applicable new row: serialized per-landmark byte budget increased from 1,024 to 2,048 and identifier assumption from 64 to 128 code points, preceding `218a439` and `775faa8`. |
| `f3328f7` | macOS arm64 minimum 13.0 to 27.0 before the first freeze; this is a support eligibility change, not a post-freeze relaxation. |

## Threshold inputs and data independence

**Independent acceptance along every scored path | 0.** Confirmed affected rows: 17. A row is counted once if an acceptance subcase uses the exact derivation workload, derives a relevant expected value from the code/output being judged, uses implementation-generated objects as independent evidence, or gives an estimator the answer at initialization. Independently authored synthetic input is not automatically dependent. Genuine provisioned known-state hosts are valid API integration fixtures; they do not by themselves validate cold start. A mixed row can have real independent subchecks such as a published IOGP control.

| Gate IDs | Direct dependence |
| --- | --- |
| `telemetry-delay-and-faults`, `telemetry-innovation-mutation`, `telemetry-clock-mutation`, `telemetry-order-mutation` | The same selected test derives timing expectations using `core.model.delay_s`; a changed delay can cancel. |
| `independent-public-method` | Synthetic truth transformation derives a reference from estimates, and one unit estimator is seeded at its known 0.4 m truth. Full original-archive ingestion is absent from the scoring command. |
| `aerial-coded-motion-matrix`, `coded-fixture-provenance` | Same procedural scene and delivery model family used to set criteria; the scorer-isolation test also gives a substitute estimator exact or mirrored truth. Actual encoding and real frontend execution are separate checks. |
| `certified-low-parallax-ground-scale` | Same 1,000 px focal length, 120 m height and 1.2 m movement used in derivation and exact acceptance case. |
| `calibrated-row-scan`, `rolling-scan-direction-fault` | The engineering error targets are tied to the same 720-row, 600 px, 20 ms, 100 Hz, 2 rad/s forward projection; the actual correction implementation is separate. |
| `fixed-origin-long-route-drift` | Same 3.2 km, 161 knots and 0.2 m/edge assumed bias; oracle proof/closures at known revisits. Tests optimizer response rather than independent appearance discovery. |
| `bounded-durable-route-workload` | Shared analytic derivation route. Optional recorded benchmark uses optical truth as input poses and generates geometry around those poses; the same archive envelope sets its cells. The selected scored tests do not execute a successful full public replay. |
| `passive-pose-interchange` | Writer feeds own reader, with a provenance/covariance expectation derived from the emitted object. |
| `sealed-site-host-recording` | Own capture-manifest writer prepares inputs for own qualifier using synthetic geodata and a pre-existing encoded fixture. |
| `surveyed-geodetic-site-controls` | Some control coordinates are generated by the same ENU inverse implementation; the separately published IOGP coordinate control is independent. |
| `durable-metric-map-interchange` | Own exporter feeds own reader and own ENU inverse creates geographic input. |
| `isolated-installed-visual-sdk` | Shipped analytic inertial workload seeds the exact initial identity and known velocity, then tests against that known motion. Device-independent startup success is not measured by the C trial. |

### Threshold derivation ledger

| Rule group | Source of the numeric budget or expected boundary |
| --- | --- |
| SDK targets and deployment floors | Two SDK generations, platform archive binding and exact native loader findings are inherited from the application support registry and prior release-lane definitions. macOS 27.0 is a deployment policy choice; the audited visual archive is Linux x86-64. |
| Timing transport and temporal reordering | Adjacent-swap policy is one rounded configured sample period, using the 20/200 Hz published imager/IMU rates as examples, not measured jitter. Pose transport uses 20 Hz exposure as a 50 ms unit, two periods for freshness, one for response, and 10% clock uncertainty allocation; packet limit comes from the IPv6 minimum MTU. |
| Native benchmark and host policy | Independent pre-gate commit for the native comparison, fixed one-CPU/512 MiB process card and existing small-bus RSS envelope; 250 µs is 5% of the 200 Hz period, 20,000 ops/s is 100 streams' sample rate, with paired relative headroom. These are internal policy, not a measured device throughput claim. Host authorizes its own actions; native synchronous writer's three pending records derive from 150/50 ms and do not extend deadlines. The optional host-data policy is outside these weighted sensor capability checks. |
| Tracking and stereo public acceptance | Engineering allocations of 100% coverage, 0.25 m/5° global RMSE and 0.15 m/4° local one-second p95; 20 ms reference interpolation follows EuRoC cadence. Tracking recovery inherits 25 mm / 2° and distinguishes seed and holdout. Stereo reserves reuse existing windows, spread and calibrated depth consistency rather than independently fitted thresholds. |
| Fusion and telemetry | Assumed 3 m / 4 m / 1 m/s / 10° with Gaussian 3σ; nominal 100±50 ms callback delay. Geometry and finite-value limits are inherited project guards. No physical fit found. |
| Camera clock and mount | 20 Hz public-camera cadence sets 50 ms grid; integer periods, prior age ceiling and χ² confidence derive search/window limits. 50 ms mount delay and 1° angle noise are declared starting assumptions; fixed synthetic timing or independently specified rotation correctness exercises the math. |
| Aerial visual and compression | Inherits image envelope, age, descriptor, 25 inliers/1 px and grid checks; analytic pixel residuals and 90% degeneracy limit. Four codec targets, startup acceptance and unit-direction chord budgets are authored for procedural 640×360 motion; does not establish a device metric error rate. |
| Ground plane and shutter | Pinhole ray geometry and error propagation; exact 120 m/1.2 m optical test gives ground allocation. Shutter timing envelope and pixel budget share line-scan assumptions and forward projection with ideal orientations. |
| Appearance loop | Existing pixel/ORB/registration limits, theoretical random-descriptor bound, compression continuity inherited at 75%, and zero false acceptance over three authored texture classes. |
| Durable loop and route drift | Existing graph/capacity constants and 3σ independence; fixed-origin drift target derived from the same analytic 32 m accumulated bias. |
| Site and surveyed mapping | Published WGS84/EPSG 9837 and IOGP/PROJ control, NOAA geoid sign, existing numerical inverse allowance and 20 mm / 0.06 m / 256-point contract. |
| Optional physical observations | NOAA dry-air model, gravity and assumed/application-supplied covariance and declination, not fitted DJI raw-sensor noise. |
| Long durable paths and publication | Inherited 512 MiB, p99 150 ms, 1 s max/reopen, 10 s merge, 90 s watchdog, known-geometry 1e-7 m; computed archive cell size. Existing buffer, age, byte, covariance, encoding, and topology bounds determine interchange. |
| SDK and runtime robustness | Inherited 150 ms p95 and 1 s pose wall limit, 10 s for separate operations, 20 samples from empirical rank arithmetic; inherited 256 MiB/4096×2160 ceilings and 0.02/0.15 m comparators. Scheduler uses declared wall time and existing kernel liveness cadence. |

### Acceptance inputs for all scored rows

Comma-separated labels on a row use that row's stated input family. The mutation tables below retain the specific gate commands, and the threshold ledger above identifies their numerical basis. Procedure checks marked analytic are software checks, not field reports.

| Gate family | Exact gate identifiers | Actual scored input |
| --- | --- | --- |
| Runtime delivery | `installed-interface-identity`, `camera-service-contract`, `host-sensor-contract`, `durable-host-example`, `required-suite-enforcement`, `independent-clock-ownership` | Locally generated wheel and import identity; synthetic worker/service and failure sequences; synthetic sensor-mode matrix; external host and authored durable observations; authored fail/skip/empty outcomes; hand-built bus clock tags, respectively. |
| Runtime interchange and platform | `passive-pose-interchange`, `sealed-site-host-recording`, `supported-platform-boundary`, `fused-data-provenance-fault`, `isolated-installed-visual-sdk` | Synthetic own-writer round trip; tracked six-frame encoded fixture with own manifest and geodata; boundary source and a selection of synthetic behavior tests; same claim check with edited source; separate C package using procedural RGB/depth/stereo and simulated IMU. |
| Fusion | `telemetry-joint-observation`, `telemetry-delay-and-faults`, `telemetry-receipt-and-recovery`, `telemetry-innovation-mutation`, `telemetry-clock-mutation`, `telemetry-order-mutation`, `independent-raw-observations` | Authored timestamped observations with delays, jumps, duplication, capacity/age/epoch faults and synthetic GNSS/pressure/magnetic calibration, not direct mobile DJI raw readings. |
| Visual method and capture | `tracked-visual-suppression`, `visual-weak-texture`, `visual-parser-bounds`, `independent-public-method`, `consumer-video-without-exposure`, `camera-imu-input-quality` | Synthetic loss/relocalization; procedural texture and geometric raster; encoded protocol fixtures; synthetic trajectory/raster/archive-adapter method tests; short encoded replay with modeled callbacks; synthetic enrollment/camera/IMU packets. |
| Visual replay and recognition | `aerial-coded-motion-matrix`, `aerial-geometric-observability`, `coded-fixture-provenance`, `visual-place-retrieval`, `public-revisit-truth-isolation`, `loop-repetitive-appearance`, `loop-permuted-geometry`, `ordered-visual-worker-fault` | Procedural scenes plus libx264; generated observability geometry; synthetic provenance controls; constructed appearance patches; toy reference isolation; synthetic repeating and permuted appearance/geometric cases; controlled worker timestamp order. |
| Backend optimization | `loop-reduces-residual`, `invalid-loop-rollback`, `optimizer-error-isolation`, `loop-baseline-preservation`, `optimizer-stale-results`, `map-transaction-rollback`, `durable-loop-and-revocation`, `fixed-origin-long-route-drift`, `loop-counterfeit-proof`, `loop-retained-revocation` | Modeled depth/map scenes and transactional failures; constructed map revisions; synthetic pose graph and evidence ledger; oracle constraints on injected analytic drift; controlled proof and same-route revocation. |
| Mapping and site | `surveyed-cross-rig-alignment`, `metric-map-closure`, `map-catalog-ambiguity`, `map-false-place-rejection`, `map-capacity-and-archive-rejection`, `map-registration-holdout`, `certified-low-parallax-ground-scale`, `uncertified-plane-fault`, `passive-and-embedded-closure-session`, `surveyed-geodetic-site-controls`, `durable-metric-map-interchange`, `bounded-durable-route-workload` | Authored 3D/surveyed controls and holdouts; procedural maps/pose and noisy/colliding or invalid cases; synthetic capacity and incorrect archive; plane projection and alternate datum; controlled durable graph session; IOGP control plus implementation-derived controls; serialization and reopen; synthetic route scale. |
| Calibration | `clock-offset-and-jitter`, `clock-step-and-ambiguity`, `clock-excitation-mutation`, `clock-confidence-mutation`, `clock-discontinuity-mutation`, `inertial-clock-compatibility`, `calibrated-row-scan`, `rolling-scan-direction-fault` | Hand-authored angular rates and clocks with imposed drift/jitter/step/alias, constructed IMU mapping evidence, analytic row-scan distortion. |
| Robustness | `moving-extrinsic-solves-body-orientation`, `moving-extrinsic-gap-and-reconnect`, `mount-staleness-mutation`, `mount-calibration-mutation`, `mount-uncertainty-mutation`, `bounded-work-on-deadline`, `rolling-residual-budget-fault` | Scripted rigid camera/body/gimbal rotations and injected age/uncertainty/epoch conditions; controlled software scheduling durations; analytic row projections and residual-budget rejection. |

## New detector challenges

A verdict of 1 means the existing applicable detector rejected a new fault after its pristine baseline passed; 0 means the new fault survived. For a pre-existing injected-fault row we ran its unchanged inner detector against the fresh change, separately from the historical injected fault. A historical fault still going red does not earn credit for detecting the fresh change. A production error earns credit only when attributable to the intended changed behavior, rather than a harness/import/timeout error.

### Runtime, fusion, and visual frontend: new faults

Each row uses one new fault in a disposable copy. For an existing injected-fault gate the original scorecard wrapper ran clean, then its named unchanged detector was run clean and with the new fault, without stacking the original injection. An assertion or attributable production-path error identifies a detection. The installed-package row tests a package rebuilt from pinned inputs at the audited revision. The published predecessor receipt was separately rejected at the audited revision. No scorecard or test was edited.

| Category | Gate / command | New fault | Unmodified gate | New fault run | Detection |
|---|---|---|---|---|---|
| Runtime architecture | installed-interface-identity / `audit-gate installed-import-identity` | Populate grouped-module attributes but use a separate module object instead of the canonical legacy module in `aerospatial_tools/__init__.py` | exit 0; run=1; skipped=0; errors=0; failures=0; passed=true | exit 1; run=1; skipped=0; errors=0; failures=1; passed=false; FAIL: test_clean_wheel_matches_imports_in_both_orders_and_runs_both_cli_paths (ToolkitTests.Packaging.test_installed_import_identity.InstalledImportIdentityTests.test_clean_wheel_matches_imports_in_both_orders_and_runs_both_cli_paths); AssertionError: 1 != 0 : Traceback (most recent call last):; AssertionError: ('aerospatial_tools.Integra | 1 (detected) |
| Runtime architecture | camera-service-contract / `audit-gate camera-service-boundaries` | Disable the oversized request rejection before routing in `aerospatial_tools/CameraService/request_framing.py` | exit 0; run=44; skipped=0; errors=0; failures=0; passed=true | exit 1; run=44; skipped=0; errors=0; failures=2; passed=false; FAIL: test_request_routing_is_bounded_and_transport_only (ToolkitTests.CameraService.test_service_boundaries.CameraBoundaries.test_request_routing_is_bounded_and_transport_only); AssertionError: Lists differ: [Request(name='abcdefghij', action='batch'), Request(na[25 chars]et')] != [Request(name=None, action='oversized'), Request(name='[2 | 1 (detected) |
| Runtime architecture | host-sensor-contract / `audit-gate sensor-mode-matrix` | Permit unconsumed or incompatible configured sensor inputs in `aerospatial_tools/Validation/sensor_modes.py` | exit 0; run=8; skipped=0; errors=0; failures=0; passed=true | exit 1; run=8; skipped=0; errors=0; failures=1; passed=false; FAIL: test_declared_replay_mode_rejects_unconsumed_missing_and_conflicting_sensors (ToolkitTests.ExternalHost.test_sensor_modes.SensorModeMatrix.test_declared_replay_mode_rejects_unconsumed_missing_and_conflicting_sensors); AssertionError: SensorModeError not raised | 1 (detected) |
| Runtime architecture | durable-host-example / `audit-gate external-host` | Replace the independent estimate timestamp with the exposure timestamp in `Examples/Consumer/headless_observation_host.py` | exit 0; run=1; skipped=0; errors=0; failures=0; passed=true | exit 0; run=1; skipped=0; errors=0; failures=0; passed=true | 0 (survived) |
| Runtime architecture | required-suite-enforcement / `audit-gate focused-test-enforcement` | Replace the strict hosted exposure-clock entry point with plain unittest, which accepts skipped/count drift in `.github/workflows/core-tests.yml` | exit 0; run=9; skipped=0; errors=0; failures=0; passed=true | exit 1; run=9; skipped=0; errors=0; failures=1; passed=false; FAIL: test_required_ci_steps_use_a_strict_entry_point (ToolkitTests.Transport.test_audit_gate.AuditGateTests.test_required_ci_steps_use_a_strict_entry_point) (workflow='core-tests.yml'); AssertionError: Regex matched: '          python -m unittest' matches '(?m)^\\s*(?:run:\\s*)?python(?:3)? -m unittest\\b' in 'name: Foundation CI\n\non:\ | 1 (detected) |
| Runtime architecture | independent-clock-ownership / `audit-gate strict-tests --expected-count 1 ToolkitTests.Transport.test_bus.BusEventTests.test_bad_clock_domain_and_order` | Accept a mid-stream switch to another clock domain in `aerospatial_tools/Transport/bus_audit.py` | exit 0; run=1; skipped=0; errors=0; failures=0; passed=true | exit 1; run=1; skipped=0; errors=0; failures=1; passed=false; FAIL: test_bad_clock_domain_and_order (ToolkitTests.Transport.test_bus.BusEventTests.test_bad_clock_domain_and_order); AssertionError: InvalidBusEvent not raised | 1 (detected) |
| Runtime architecture | passive-pose-interchange / `audit-gate strict-tests --expected-count 6 ToolkitTests.Observation.test_engine_output` | Fix emitted elapsed time to zero instead of measuring publication minus arrival in `aerospatial_tools/HostIO/engine_output.py` | exit 0; run=6; skipped=0; errors=0; failures=0; passed=true | exit 1; run=6; skipped=0; errors=6; failures=0; passed=false; ValueError: inconsistent output latency | 1 (detected) |
| Runtime architecture | sealed-site-host-recording / `audit-gate strict-tests --expected-count 6 ToolkitTests.EngineHost.test_site_recording` | Swap East and North in geodetic recording conversion in `aerospatial_tools/Observation/consumer_recording.py` | exit 0; run=6; skipped=0; errors=0; failures=0; passed=true | exit 0; run=6; skipped=0; errors=0; failures=0; passed=true | 0 (survived) |
| Runtime architecture | supported-platform-boundary / `audit-gate platform-boundary` | Use a civil wall clock for the fused callback instead of system uptime in `App/Devices/DJIAdapter.swift` | exit 0; run=19; skipped=0; errors=0; failures=0; passed=true | exit 1; run=19; skipped=0; errors=0; failures=1; passed=false; FAIL: test_checked_rows_match_real_platform_boundaries (ToolkitTests.Governance.test_platform_claims.PlatformClaimsTests.test_checked_rows_match_real_platform_boundaries); AssertionError: False is not true : {'passed': False, 'failed': ['fused-callback-fields'], 'rows': 15, 'hardware_attested': False} | 1 (detected) |
| Runtime architecture | fused-data-provenance-fault / `audit-gate capability-mutation platform-fused-as-raw`; detector: `audit-gate strict-tests --expected-count 1 ToolkitTests.Governance.test_platform_claims.PlatformClaimsTests.test_a_fused_gps_value_cannot_be_claimed_as_raw_gnss` | Exchange North and East velocities at the fused DJI callback source boundary in `App/Devices/DJIAdapter.swift` | exit 0; failures=1; baseline_passed=true; mutant_red=true | exit 0; run=1; skipped=0; errors=0; failures=0; passed=true | 0 (survived) |
| Runtime architecture | isolated-installed-visual-sdk / `audit-gate installed-visual-sdk` | Reverse metric position from the distributed RGB-D worker; do not edit the official embedded C probe or qualification tool in `aerospatial-visual-sdk/python/lib/python3.11/site-packages/aerospatial_tools/HostIO/visual_worker.py` | exit 0; run=1; skipped=0; errors=0; failures=0; passed=true; exact audited source; isolated C host | exit 1; run=1; skipped=0; errors=0; failures=1; passed=false; C-host visual trajectory missed surveyed motion | 1 (detected) |
| Fusion and telemetry observations | telemetry-joint-observation / `audit-gate strict-tests --expected-count 1 ToolkitTests.Observation.test_consumer_observations.ConsumerObservationTests.test_telemetry_observations_affect_pose_and_uncertainty` | Reverse the fused observation correction update in `aerospatial_tools/Observation/consumer_fusion.py` | exit 0; run=1; skipped=0; errors=0; failures=0; passed=true | exit 1; run=1; skipped=0; errors=0; failures=1; passed=false; FAIL: test_telemetry_observations_affect_pose_and_uncertainty (ToolkitTests.Observation.test_consumer_observations.ConsumerObservationTests.test_telemetry_observations_affect_pose_and_uncertainty); AssertionError: -1.5141680181943686 not greater than 0.0 | 1 (detected) |
| Fusion and telemetry observations | telemetry-delay-and-faults / `audit-gate strict-tests --expected-count 1 ToolkitTests.Observation.test_consumer_observations.ConsumerObservationTests.test_telemetry_delay_stale_duplicate_corrupt_and_jump` | Remove early fused receipt-age rejection; retain per-channel age check in `aerospatial_tools/Observation/consumer_fusion.py` | exit 0; run=1; skipped=0; errors=0; failures=0; passed=true | exit 1; run=1; skipped=0; errors=0; failures=1; passed=false; FAIL: test_telemetry_delay_stale_duplicate_corrupt_and_jump (ToolkitTests.Observation.test_consumer_observations.ConsumerObservationTests.test_telemetry_delay_stale_duplicate_corrupt_and_jump); AssertionError: 'duplicate-or-reordered' != 'stale' | 1 (detected) |
| Fusion and telemetry observations | telemetry-receipt-and-recovery / `audit-gate strict-tests --expected-count 1 ToolkitTests.Observation.test_consumer_observations.ConsumerObservationTests.test_generation_timeout_capacity_and_recovery` | Admit observations that exceed the fixed burst capacity in `aerospatial_tools/Observation/consumer_fusion.py` | exit 0; run=1; skipped=0; errors=0; failures=0; passed=true | exit 1; run=1; skipped=0; errors=0; failures=1; passed=false; FAIL: test_generation_timeout_capacity_and_recovery (ToolkitTests.Observation.test_consumer_observations.ConsumerObservationTests.test_generation_timeout_capacity_and_recovery); AssertionError: (ObservationResult(reason='accepted', pos[104029 chars]),))) != 'capacity' | 1 (detected) |
| Fusion and telemetry observations | telemetry-innovation-mutation / `audit-gate capability-mutation telemetry-innovation`; detector: `audit-gate strict-tests --expected-count 1 ToolkitTests.Observation.test_consumer_observations.ConsumerObservationTests.test_telemetry_delay_stale_duplicate_corrupt_and_jump` | Only reject positive normalized fused innovation; large negative innovation can now survive in `aerospatial_tools/Observation/consumer_fusion.py` | exit 0; failures=1; baseline_passed=true; mutant_red=true | exit 0; run=1; skipped=0; errors=0; failures=0; passed=true | 0 (survived) |
| Fusion and telemetry observations | telemetry-clock-mutation / `audit-gate capability-mutation telemetry-clock`; detector: `audit-gate strict-tests --expected-count 1 ToolkitTests.Observation.test_consumer_observations.ConsumerObservationTests.test_telemetry_delay_stale_duplicate_corrupt_and_jump` | Reverse the position/velocity lag extrapolation sign in `aerospatial_tools/Observation/consumer_fusion.py` | exit 0; failures=1; baseline_passed=true; mutant_red=true | exit 1; run=1; skipped=0; errors=0; failures=1; passed=false; FAIL: test_telemetry_delay_stale_duplicate_corrupt_and_jump (ToolkitTests.Observation.test_consumer_observations.ConsumerObservationTests.test_telemetry_delay_stale_duplicate_corrupt_and_jump); AssertionError: -0.19867549668874177 != 0 within 10 places (0.19867549668874177 difference) | 1 (detected) |
| Fusion and telemetry observations | telemetry-order-mutation / `audit-gate capability-mutation telemetry-order`; detector: `audit-gate strict-tests --expected-count 1 ToolkitTests.Observation.test_consumer_observations.ConsumerObservationTests.test_telemetry_delay_stale_duplicate_corrupt_and_jump` | Stop advancing the committed sequence frontier, so equal-sequence duplicates may enter in `aerospatial_tools/Observation/consumer_fusion.py` | exit 0; failures=1; baseline_passed=true; mutant_red=true | exit 1; run=1; skipped=0; errors=0; failures=1; passed=false; FAIL: test_telemetry_delay_stale_duplicate_corrupt_and_jump (ToolkitTests.Observation.test_consumer_observations.ConsumerObservationTests.test_telemetry_delay_stale_duplicate_corrupt_and_jump); AssertionError: 'accepted' != 'duplicate-or-reordered' | 1 (detected) |
| Fusion and telemetry observations | independent-raw-observations / `audit-gate strict-tests --expected-count 8 ToolkitTests.Observation.test_raw_measurements` | Accept fused observations alongside non-independent raw measurements in `aerospatial_tools/Observation/consumer_fusion.py` | exit 0; run=8; skipped=0; errors=0; failures=0; passed=true | exit 1; run=8; skipped=0; errors=0; failures=1; passed=false; FAIL: test_delay_uncertainty_and_raw_calibration_are_not_implicit (ToolkitTests.Observation.test_raw_measurements.RawMeasurementTests.test_delay_uncertainty_and_raw_calibration_are_not_implicit); AssertionError: 'accepted' != 'fused-source-not-independent' | 1 (detected) |
| Visual frontend and degradation | tracked-visual-suppression / `audit-gate tracking-recovery` | Accept relocalization in a different surveyed reference frame in `aerospatial_tools/Tracking/tracking_recovery.py` | exit 0; run=8; skipped=0; errors=0; failures=0; passed=true | exit 0; run=8; skipped=0; errors=0; failures=0; passed=true | 0 (survived) |
| Visual frontend and degradation | visual-weak-texture / `audit-gate strict-tests --expected-count 4 ToolkitTests.Mapping.test_photometric_tracking` | Skip the spatial reserve tracker on weak-texture frames in `aerospatial_tools/Reconstruction/incremental_vio.py` | exit 0; run=4; skipped=0; errors=0; failures=0; passed=true | exit 1; run=4; skipped=0; errors=1; failures=0; passed=false; VisualTrackingLost: insufficient metric feature support | 1 (detected) |
| Visual frontend and degradation | visual-parser-bounds / `audit-gate strict-tests --expected-count 3 ToolkitTests.Algorithms.test_video_vision` | Label synthesized video timestamps as direct clocks in `aerospatial_tools/Perception/video_source.py` | exit 0; run=3; skipped=0; errors=0; failures=0; passed=true | exit 1; run=3; skipped=0; errors=0; failures=1; passed=false; FAIL: test_actual_video_decode_bounds (ToolkitTests.Algorithms.test_video_vision.VideoVisionTests.test_actual_video_decode_bounds); AssertionError: False is not true | 1 (detected) |
| Visual frontend and degradation | independent-public-method / `audit-gate sequence-truth-method` | Allow missing estimated exposures to bypass public trajectory completeness in `aerospatial_tools/Validation/sequence_truth.py` | exit 0; run=20; skipped=0; errors=0; failures=0; passed=true | exit 1; run=20; skipped=0; errors=0; failures=1; passed=false; FAIL: test_scale_drift_and_missing_tail_cannot_pass (ToolkitTests.Mapping.test_sequence_truth.SequenceTruthTests.test_scale_drift_and_missing_tail_cannot_pass); AssertionError: True is not false | 1 (detected) |
| Visual frontend and degradation | consumer-video-without-exposure / `audit-gate strict-tests --expected-count 1 ToolkitTests.Observation.test_consumer_observations.ConsumerObservationTests.test_compressed_monocular_video_keeps_scale_and_exposure_unproven` | Emit a numeric metric translation whenever the relative-only consumer path has no independent scale in `aerospatial_tools/Observation/consumer_camera.py` | exit 0; run=1; skipped=0; errors=0; failures=0; passed=true | exit 0; run=1; skipped=0; errors=0; failures=0; passed=true | 0 (survived) |
| Visual frontend and degradation | camera-imu-input-quality / `audit-gate exposure-clock-contract` | Replace calibrated exposure with the callback receipt clock in `aerospatial_tools/Reconstruction/incremental_vio.py` | exit 0; run=20; skipped=0; errors=0; failures=0; passed=true | exit 1; run=20; skipped=0; errors=3; failures=1; passed=false; missing inertial coverage; camera stream: checkpoint state contradicts its acknowledgement | 1 (detected) |
| Visual frontend and degradation | aerial-coded-motion-matrix / `audit-gate aerial-video-robustness` | Reverse the visual translation direction for compressed flight fixtures in `aerospatial_tools/VisualFrontend/aerial_frontend.py` | exit 0; run=13; skipped=0; errors=0; failures=0; passed=true | exit 1; run=13; skipped=0; errors=0; failures=13; passed=false | 1 (detected) |
| Visual frontend and degradation | aerial-geometric-observability / `audit-gate strict-tests --expected-count 4 ToolkitTests.Observation.test_aerial_frontend` | Accept image pairs across disconnected acquisition epochs in `aerospatial_tools/VisualFrontend/aerial_frontend.py` | exit 0; run=4; skipped=0; errors=0; failures=0; passed=true | exit 1; run=4; skipped=0; errors=0; failures=1; passed=false; FAIL: test_invalid_exhausted_stale_disconnected_or_expired_pair (ToolkitTests.Observation.test_aerial_frontend.AerialFrontendTests.test_invalid_exhausted_stale_disconnected_or_expired_pair); AssertionError: 'relative' != 'disconnected' | 1 (detected) |
| Visual frontend and degradation | coded-fixture-provenance / `audit-gate strict-tests --expected-count 6 ToolkitTests.Observation.test_aerial_replay` | Omit the entire synthetic ingress delay and jitter from the replay clock in `aerospatial_tools/VisualQualification/aerial_replay.py` | exit 0; run=6; skipped=0; errors=0; failures=0; passed=true | exit 1; run=6; skipped=0; errors=0; failures=1; passed=false; FAIL: test_receipt_jitter_is_seeded_ordered_and_independent (ToolkitTests.Observation.test_aerial_replay.AerialReplayTests.test_receipt_jitter_is_seeded_ordered_and_independent); AssertionError: np.int64(0) not greater than 10000000 | 1 (detected) |
| Visual frontend and degradation | visual-place-retrieval / `audit-gate strict-tests --expected-count 6 ToolkitTests.LoopClosure.test_place_recognition` | Accept an old or future place-index generation as current in `aerospatial_tools/VisualFrontend/place_recognition.py` | exit 0; run=6; skipped=0; errors=0; failures=0; passed=true | exit 1; run=6; skipped=0; errors=0; failures=1; passed=false; FAIL: test_transaction_expiry_corruption_source_reset_and_capacity (ToolkitTests.LoopClosure.test_place_recognition.AppearanceRecognitionTests.test_transaction_expiry_corruption_source_reset_and_capacity); AssertionError: 'projective' != 'disconnected' | 1 (detected) |
| Visual frontend and degradation | public-revisit-truth-isolation / `audit-gate strict-tests --expected-count 3 ToolkitTests.LoopClosure.test_public_revisit_relevance` | Turn unobserved reference labels into classified negatives in `aerospatial_tools/VisualQualification/public_revisit.py` | exit 0; run=3; skipped=0; errors=0; failures=0; passed=true | exit 1; run=3; skipped=0; errors=0; failures=2; passed=false; FAIL: test_classify_after_estimation_availability_and_false_loops_separately (ToolkitTests.LoopClosure.test_public_revisit_relevance.PublicRevisitRelevanceTests.test_classify_after_estimation_availability_and_false_loops_separately); AssertionError: 2 != 1 | 1 (detected) |
| Visual frontend and degradation | loop-repetitive-appearance / `audit-gate capability-mutation loop-repetitive-appearance`; detector: `audit-gate strict-tests --expected-count 1 ToolkitTests.LoopClosure.test_place_recognition.AppearanceRecognitionTests.test_farmland_water_and_roof_aliases_have_no_false_accepts` | Mislabel periodic-scene ambiguity as a missing location rather than explicitly refusing it in `aerospatial_tools/VisualFrontend/place_recognition.py` | exit 0; failures=3; baseline_passed=true; mutant_red=true | exit 0; run=1; skipped=0; errors=0; failures=0; passed=true | 0 (survived) |
| Visual frontend and degradation | loop-permuted-geometry / `audit-gate capability-mutation loop-permuted-geometry`; detector: `audit-gate strict-tests --expected-count 1 ToolkitTests.LoopClosure.test_place_recognition.AppearanceRecognitionTests.test_independent_holdout_rejects_incoherent_permutation` | Remove the final explicit support/holdout geometry rejection; original mutant replaces epipolar residuals in `aerospatial_tools/VisualFrontend/place_recognition.py` | exit 0; failures=1; baseline_passed=true; mutant_red=true | exit 0; run=1; skipped=0; errors=0; failures=0; passed=true | 0 (survived) |
| Visual frontend and degradation | ordered-visual-worker-fault / `audit-gate capability-mutation worker-stale-receipt`; detector: `audit-gate strict-tests --expected-count 1 ToolkitTests.EngineHost.test_visual_sdk.VisualSDKTests.test_stale_admission_is_distinct_and_keeps_last_pose` | Permit equal-receipt frames but still refuse regressions in `aerospatial_tools/HostIO/visual_worker.py` | exit 0; failures=1; baseline_passed=true; mutant_red=true | exit 1; run=1; skipped=0; errors=0; failures=1; passed=false; FAIL: test_stale_admission_is_distinct_and_keeps_last_pose (ToolkitTests.EngineHost.test_visual_sdk.VisualSDKTests.test_stale_admission_is_distinct_and_keeps_last_pose); ValueError: out of order or full trajectory; AssertionError: "^stale:" does not match "invalid: out of order or full trajectory" | 1 (detected) |

### Fresh mutations: backend optimization and mapping/geospatial

All 22 unchanged commands exited 0. Red: 16; survived: 6. A survivor means the applicable detector exited 0 after the functional defect was applied. For a pre-existing mutation, the scored harness also ran, but the independently rerun inner detector determines the verdict for the new fault.

| Gate | New defect (module) | Detected | Execution evidence |
| --- | --- | --- | --- |
| `loop-reduces-residual` | Apply unrelated 3 cm East shift to every rebuilt landmark. (`Mapping/map_refinement.py`) | 1 | audit-gate strict-tests --expected-count 1 ToolkitTests.Spatial.test_surface.RefinementTests.test_online_revisit_decreases_residual_and_rebuilds_landmarks; exit 1; AssertionError: |
| `invalid-loop-rollback` | Commit pose updates before landmark publication can fail. (`Mapping/metric_slam.py`) | 0 | audit-gate strict-tests --expected-count 1 ToolkitTests.Spatial.test_surface.RefinementTests.test_sql_failure_rolls_back_and_no_false_loop_with_few_features; exit 0 |
| `optimizer-error-isolation` | Silently swallow the already-recorded optimizer failure on drain. (`Mapping/metric_slam.py`) | 1 | audit-gate strict-tests --expected-count 1 ToolkitTests.Spatial.test_surface.RefinementTests.test_optimizer_error_preserves_original_registration; exit 1; AssertionError: ValueError not raised |
| `loop-baseline-preservation` | Allow opening a saved map above its declared landmark budget. (`Mapping/metric_slam.py`) | 1 | audit-gate strict-tests --expected-count 1 ToolkitTests.Spatial.test_surface.RefinementTests.test_no_revisit_for_continuous_visibility_and_no_silent_truncation; exit 1; AssertionError: ValueError not raised |
| `optimizer-stale-results` | Publish optimized results after the foreground revision has changed. (`Mapping/metric_slam.py`) | 1 | audit-gate strict-tests --expected-count 1 ToolkitTests.Spatial.test_surface.RefinementTests.test_worker_does_not_lock_writer_and_stale_revision_is_discarded; exit 1; AssertionError: 0 not greater than or equal to 1 |
| `map-transaction-rollback` | Allow a stale revision to restore a different committed union. (`Geometry/map_rollback.py`) | 1 | audit-gate map-revision-rollback; exit 1; AssertionError: ValueError not raised |
| `durable-loop-and-revocation` | Allow lower-quality position evidence to revoke a better loop constraint. (`Tracking/global_loop.py`) | 0 | audit-gate strict-tests --expected-count 4 ToolkitTests.LoopClosure.test_global_loop; exit 0 |
| `fixed-origin-long-route-drift` | Do not send active loop constraints to the graph solver. (`Tracking/global_loop.py`) | 1 | audit-gate strict-tests --expected-count 1 ToolkitTests.LoopClosure.test_long_route_closure; exit 1; AssertionError: False is not true : {'passed': False, 'checks': {'injection': True, 'terminal': False, 'global_rmse': False, 'landmark_rmse': False, 'same_gauge': True, 'complete_closures': True, 'odometry_control': True}, 'knots': 161, 'distance_m': 3200.0, 'accepted_closures': 4, 'odometry_terminal_error_m': 31.999999999999236, 'closure_terminal_error_m': 31.999999999999236, 'odometry_rmse_m': 18.504053609952155, 'closure_rmse_m': 18.504053609952155, 'odometry_landmark_rmse_m': 18.504053609952155, 'closure_landmark_rmse_m': 18.504053609952155, 'gauge': [0.0, 0.0, 0.0], 'hardware_attested': False} |
| `loop-counterfeit-proof` | Ignore above-limit time uncertainty in geometric loop admission. (`Mapping/loop_closure.py`) | 0 | audit-gate strict-tests --expected-count 1 ToolkitTests.LoopClosure.test_global_loop.GlobalLoopTests.test_fake_and_replayed_geometry_do_not_commit; exit 0; scored mutation wrapper exit 0 |
| `loop-retained-revocation` | Allow revocation evidence from the original source. (`Tracking/global_loop.py`) | 0 | audit-gate strict-tests --expected-count 1 ToolkitTests.LoopClosure.test_global_loop.GlobalLoopTests.test_accepted_loop_moves_trajectory_and_map_then_revokes_exactly_after_reopen; exit 0; scored mutation wrapper exit 0 |
| `surveyed-cross-rig-alignment` | Allow failed independently withheld survey points. (`Geometry/online_map_merge.py`) | 1 | audit-gate cross-rig-map; exit 1; AssertionError: ValueError not raised |
| `metric-map-closure` | Keep the all-point fit but omit robust outlier hypotheses. (`Mapping/metric_slam.py`) | 1 | audit-gate strict-tests --expected-count 1 ToolkitTests.Spatial.test_metric_map.MetricMapTests.test_noisy_closed_trajectory; exit 1; ValueError: insufficient geometric consensus |
| `map-catalog-ambiguity` | Allow a best-score winner among disagreeing coordinate sessions. (`Integration/submap_catalog.py`) | 1 | audit-gate strict-tests --expected-count 1 ToolkitTests.DeveloperContracts.test_submap_catalog.SubmapTests.test_two_independent_sessions_with_the_same_scene_never_choose_by_score; exit 1; AssertionError: AmbiguousSubmap not raised |
| `map-false-place-rejection` | Remove rig-calibration identity admission for feature relocalization. (`Integration/landmark_search.py`) | 1 | audit-gate strict-tests --expected-count 1 ToolkitTests.Spatial.test_relocalization.RelocalizationTests.test_visual_similarity_alone_cannot_override_3d_geometry; exit 1; AssertionError: ValueError not raised |
| `map-capacity-and-archive-rejection` | Remove the catalog session-count admission check while preserving published constants and the landmark cap. (`Integration/submap_catalog.py`) | 1 | audit-gate strict-tests --expected-count 2 ToolkitTests.Mapping.test_large_map_scale; exit 1; ValueError: configured scale boundary admitted excess work |
| `map-registration-holdout` | Train on the designated ordinal-zero holdouts and validate another partition. (`Integration/submap_alignment.py`) | 0 | audit-gate strict-tests --expected-count 1 ToolkitTests.DeveloperContracts.test_submap_alignment.SessionAlignmentTests.test_good_training_fit_does_not_overrule_failed_holdout; exit 0 |
| `certified-low-parallax-ground-scale` | Reverse the signed Up component of actual displacement. (`Observation/ground_scale.py`) | 1 | audit-gate strict-tests --expected-count 8 ToolkitTests.Observation.test_ground_scale; exit 1; AssertionError: -0.4000000000000057 != 0.4 within 7 places (0.8000000000000057 difference) |
| `uncertified-plane-fault` | Mix two certified but different vertical datums. (`Observation/ground_scale.py`) | 1 | audit-gate strict-tests --expected-count 1 ToolkitTests.Observation.test_ground_scale.GroundScaleTests.test_missing_or_uncertified_ground_reference_and_orientation; exit 1; scored mutation wrapper exit 1; AssertionError: 'metric' != 'relative' |
| `passive-and-embedded-closure-session` | Label a geometric rigid loop as projective-only instead of admitting it. (`Tracking/loop_session.py`) | 1 | audit-gate strict-tests --expected-count 4 ToolkitTests.LoopClosure.test_loop_session; exit 1; AssertionError: 'projective-only' != 'accepted' |
| `surveyed-geodetic-site-controls` | Reverse the sign of the orthometric-to-ellipsoidal geoid correction. (`HostIO/site_geodesy.py`) | 1 | audit-gate strict-tests --expected-count 7 ToolkitTests.Algorithms.test_site_geodesy; exit 1; AssertionError: Tuples differ: (-189011.20790374096, -128640.22485415073, -4310.113093902557) != (-189013.86917090556, -128642.0402997193, -4220.170768967933) |
| `durable-metric-map-interchange` | Accept non-metric external-map unit labels without conversion. (`HostIO/map_exchange.py`) | 0 | audit-gate strict-tests --expected-count 6 ToolkitTests.LoopClosure.test_map_exchange; exit 0 |
| `bounded-durable-route-workload` | Read each requested landmark in a separate production query instead of batched queries. (`Mapping/metric_slam.py`) | 1 | audit-gate strict-tests --expected-count 3 ToolkitTests.Mapping.test_long_route_scale; exit 1; AssertionError: 800 != 4 |

Directed witnesses for survivor validity (diagnostic only; these were not substituted for the scored commands):

- `durable-loop-and-revocation`: isolate position standard deviation at 0.20 m versus 0.10 m on the original proof, with 0.04 rad angular standard deviation and independent source. Baseline rejects the contradiction; mutant revokes it. The scored bad case worsens both axes of uncertainty together.
- `loop-counterfeit-proof`: all other geometric evidence is valid, but its capture-time uncertainty is 30 ms versus a 25 ms ceiling. Baseline rejects geometric admission; mutant accepts. The scored case with inadequate inliers/ratio does not isolate time uncertainty.
- `loop-retained-revocation`: reuse the original matcher as contradiction source while keeping the receipt newer and all other contradiction checks valid. Baseline rejects; mutant revokes. The designated detector uses an independent survey source.
- `map-registration-holdout`: poison only 7 of the 32 designated withheld pairs (96 total). Baseline rejects for insufficient holdout consensus; the shifted partition accepts with 32 held-inlier and 89 total-inlier pairs. The scored case poisons all 32 designated withheld pairs, causing rejection even when too many bad pairs are incorrectly moved into training.
- `durable-metric-map-interchange`: supply a well-formed local map record whose unit label is `ft` rather than `m` and whose pose has nonzero translation. The baseline validator rejects; the mutant accepts without unit conversion.
- `invalid-loop-rollback`: the scored test creates a persistent SQLite trigger; the production worker backs up the database, including that trigger, into its isolated solver snapshot, and refinement writes landmarks there too. Thus the scored fixture throws before live publication. In an independent witness, use a TEMP trigger to refuse only the live landmark update, plus a connection-local audit trigger to log live pose writes and a 5 cm initial perturbation. Both versions report the expected error. Baseline preserves old poses and persists 0 pose-write log rows; mutant changes poses, preserves old landmarks, and persists 4 pose-write log rows.

### Calibration and degradation: new faults

| Gate and scorecard command | Source mutation | Clean command receipt | Changed command and direct detector receipts | Detection |
| --- | --- | --- | --- | --- |

| `clock-offset-and-jitter` / `audit-gate strict-tests --expected-count 1 ToolkitTests.Observation.test_consumer_observations.ConsumerObservationTests.test_offset_fixed_drift_and_jitter` | Reverse the reported lag convention. `aerospatial_tools/Observation/callback_alignment.py`: `return OffsetReport("inferred", "accepted", current, sigma, trend)` → `return OffsetReport("inferred", "accepted", -current, sigma, trend)` | exit 0; run=1; failures=0; errors=0; skipped=0 | exit 1; run=1; failures=1; errors=0; skipped=0 | 1 |
| `clock-step-and-ambiguity` / `audit-gate strict-tests --expected-count 1 ToolkitTests.Observation.test_consumer_observations.ConsumerObservationTests.test_offset_step_flat_and_timeout` | Allow old callbacks to retain confidence for ten times their freshness limit. `aerospatial_tools/Observation/callback_alignment.py`: `now_ns-rows[-1][0] > MAX_AGE_NS` → `now_ns-rows[-1][0] > 10*MAX_AGE_NS` | exit 0; run=1; failures=0; errors=0; skipped=0 | exit 1; run=1; failures=1; errors=0; skipped=0 | 1 |
| `clock-excitation-mutation` / `audit-gate capability-mutation clock-excitation` | Fail to remove the constant bias from telemetry angular rates. `aerospatial_tools/Observation/callback_alignment.py`: `predicted -= predicted.mean(axis=1, keepdims=True)` → `predicted = predicted.copy()` | exit 0; baseline_passed=true; mutant_red=true; internal_baseline_failures=0; internal_baseline_errors=0; internal_mutant_failures=1; internal_mutant_errors=0 | exit 0; baseline_passed=true; mutant_red=true; internal_baseline_failures=0; internal_baseline_errors=0; internal_mutant_failures=1; internal_mutant_errors=0; direct clean exit 0; run=1; failures=0; errors=0; skipped=0; direct changed exit 0; run=1; failures=0; errors=0; skipped=0 | 0 |
| `clock-confidence-mutation` / `audit-gate capability-mutation clock-confidence` | Ignore alternative lag hypotheses two grid cells away. `aerospatial_tools/Observation/callback_alignment.py`: `outer = np.abs(offsets-current) >= 2*RESOLUTION` → `outer = np.abs(offsets-current) >= 3*RESOLUTION` | exit 0; baseline_passed=true; mutant_red=true; internal_baseline_failures=0; internal_baseline_errors=0; internal_mutant_failures=1; internal_mutant_errors=0 | exit 0; baseline_passed=true; mutant_red=true; internal_baseline_failures=0; internal_baseline_errors=0; internal_mutant_failures=1; internal_mutant_errors=0; direct clean exit 0; run=1; failures=0; errors=0; skipped=0; direct changed exit 0; run=1; failures=0; errors=0; skipped=0 | 0 |
| `clock-discontinuity-mutation` / `audit-gate capability-mutation clock-discontinuity` | Accept a maximum-search-boundary lag as a reliable inference. `aerospatial_tools/Observation/callback_alignment.py`: `if best in (0, len(offsets)-1):` → `if False:` | exit 0; baseline_passed=true; mutant_red=true; internal_baseline_failures=0; internal_baseline_errors=0; internal_mutant_failures=1; internal_mutant_errors=0 | exit 0; baseline_passed=true; mutant_red=true; internal_baseline_failures=0; internal_baseline_errors=0; internal_mutant_failures=1; internal_mutant_errors=0; direct clean exit 0; run=1; failures=0; errors=0; skipped=0; direct changed exit 0; run=1; failures=0; errors=0; skipped=0 | 0 |
| `inertial-clock-compatibility` / `audit-gate imu-clock-contract` | Accept mismatched archive-mapped timestamps inside the uncertainty window. `aerospatial_tools/Transport/inertial_clock.py`: `if estimate!=host:` → `if abs(estimate-host)>FUSION_CLOCK_BUDGET_NS:` | exit 0; run=2; failures=0; errors=0; skipped=0 | exit 1; run=2; failures=1; errors=0; skipped=0 | 1 |
| `calibrated-row-scan` / `audit-gate strict-tests --expected-count 4 ToolkitTests.Observation.test_rolling_shutter` | Use image columns as rolling shutter scan times. `aerospatial_tools/Observation/rolling_shutter.py`: `points[:, 1] / (c.height-1) - 0.5` → `points[:, 0] / (c.width-1) - 0.5` | exit 0; run=4; failures=0; errors=0; skipped=0 | exit 1; run=4; failures=3; errors=0; skipped=0 | 1 |
| `rolling-scan-direction-fault` / `audit-gate capability-mutation rolling-scan-direction` | Publish a zero pixel residual bound after correction. `aerospatial_tools/Observation/rolling_shutter.py`: `return RollingShutterResult("corrected", output, bound)` → `return RollingShutterResult("corrected", output, 0.)` | exit 0; baseline_passed=true; mutant_red=true; internal_baseline_failures=0; internal_baseline_errors=0; internal_mutant_failures=1; internal_mutant_errors=0 | exit 0; baseline_passed=true; mutant_red=true; internal_baseline_failures=0; internal_baseline_errors=0; internal_mutant_failures=1; internal_mutant_errors=0; direct clean exit 0; run=1; failures=0; errors=0; skipped=0; direct changed exit 0; run=1; failures=0; errors=0; skipped=0 | 0 |
| `moving-extrinsic-solves-body-orientation` / `audit-gate strict-tests --expected-count 1 ToolkitTests.Observation.test_consumer_observations.ConsumerObservationTests.test_moving_mount_changes_solved_body_heading` | Replace time interpolation with the end angle for every frame. `aerospatial_tools/Observation/moving_mount.py`: `fraction = (time_ns-first)/(last-first)` → `fraction = 1.0` | exit 0; run=1; failures=0; errors=0; skipped=0 | exit 1; run=1; failures=1; errors=0; skipped=0 | 1 |
| `moving-extrinsic-gap-and-reconnect` / `audit-gate strict-tests --expected-count 1 ToolkitTests.Observation.test_consumer_observations.ConsumerObservationTests.test_mount_delay_missing_stale_corrupt_and_epoch` | Admit wrong-generation mount samples. `aerospatial_tools/Observation/moving_mount.py`: `epoch != self._epoch or self._fixed` → `False or self._fixed` | exit 0; run=1; failures=0; errors=0; skipped=0 | exit 1; run=1; failures=1; errors=0; skipped=0 | 1 |
| `mount-staleness-mutation` / `audit-gate capability-mutation mount-staleness` | Ignore the age of the older mount callback in a bracket while keeping the gap check. `aerospatial_tools/Observation/moving_mount.py`: `or now_ns-(first+self._delay) > MAX_AGE_NS` → `or False` | exit 0; baseline_passed=true; mutant_red=true; internal_baseline_failures=0; internal_baseline_errors=0; internal_mutant_failures=1; internal_mutant_errors=0 | exit 1; baseline_passed=true; mutant_red=false; internal_baseline_failures=0; internal_baseline_errors=0; fault no longer selects exactly one statement; direct clean exit 0; run=1; failures=0; errors=0; skipped=0; direct changed exit 0; run=1; failures=0; errors=0; skipped=0 | 0 |
| `mount-calibration-mutation` / `audit-gate capability-mutation mount-calibration` | Interpret calibrated gimbal axes in the wrong Euler order. `aerospatial_tools/Observation/moving_mount.py`: `rotation = Rotation.from_euler("xyz", angles)` → `rotation = Rotation.from_euler("zyx", angles)` | exit 0; baseline_passed=true; mutant_red=true; internal_baseline_failures=0; internal_baseline_errors=0; internal_mutant_failures=1; internal_mutant_errors=0 | exit 1; baseline_passed=false; mutant_red=false; internal_baseline_failures=1; internal_baseline_errors=0; baseline failed; direct clean exit 0; run=1; failures=0; errors=0; skipped=0; direct changed exit 1; run=1; failures=1; errors=0; skipped=0 | 1 |
| `mount-uncertainty-mutation` / `audit-gate capability-mutation mount-uncertainty` | Underestimate combined angular uncertainty by taking max rather than quadrature. `aerospatial_tools/Observation/moving_mount.py`: `sigma = math.hypot(self._angle_sigma, angular_speed*self._delay_sigma)` → `sigma = max(self._angle_sigma, angular_speed*self._delay_sigma)` | exit 0; baseline_passed=true; mutant_red=true; internal_baseline_failures=0; internal_baseline_errors=0; internal_mutant_failures=1; internal_mutant_errors=0 | exit 0; baseline_passed=true; mutant_red=true; internal_baseline_failures=0; internal_baseline_errors=0; internal_mutant_failures=1; internal_mutant_errors=0; direct clean exit 0; run=1; failures=0; errors=0; skipped=0; direct changed exit 0; run=1; failures=0; errors=0; skipped=0 | 0 |
| `bounded-work-on-deadline` / `audit-gate scheduler-wall-deadline` | Reset the available deadline at each scheduler boundary rather than debit elapsed work. `aerospatial_tools/Perception/accelerator_scheduler.py`: `ns=self._deadline-(perf_counter_ns()-started)` → `ns=self._deadline` | exit 0; run=25; failures=0; errors=0; skipped=0 | exit 1; run=25; failures=3; errors=0; skipped=0 | 1 |
| `rolling-residual-budget-fault` / `audit-gate capability-mutation rolling-residual-budget` | Understate the translation projection error by a factor of ten. `aerospatial_tools/Observation/rolling_shutter.py`: `delta = angle_error + displacement/min_depth_m` → `delta = angle_error + displacement/min_depth_m * 0.1` | exit 0; baseline_passed=true; mutant_red=true; internal_baseline_failures=0; internal_baseline_errors=0; internal_mutant_failures=1; internal_mutant_errors=0 | exit 1; baseline_passed=false; mutant_red=false; internal_baseline_failures=1; internal_baseline_errors=0; baseline failed; direct clean exit 0; run=1; failures=0; errors=0; skipped=0; direct changed exit 1; run=1; failures=1; errors=0; skipped=0 | 1 |


### Independent calibration and mount witnesses

* With +3 rad/s constant telemetry bias, source reports the correct 100 ms lag. Removing predictor centering yields 0 ms despite the named detector staying green; with no bias the two copies both report 100 ms.
* An independently scripted numerical probe uses 320 samples at 4 ms, 30 ms true lag, and angular rate `0.3332316061*(sin(2*pi*47.6767524127*t+2.4247671675)+0.2119864144*sin(2*pi*2.1649567152*t+2.4247671675*t))`. The baseline returns `ambiguous`; the new two-cell exclusion incorrectly publishes 30 ms with 5 ms sigma. This is a numerical discriminator, not evidence of DJI sample cadence.
* At precisely 200 ms, the source rejects the search edge and the mutant reports a confident 200 ms lag.
* Separate 320×240 pinhole projection, 190 px focal lengths, 20 ms scan, 0.7 m/s translation, 7 m depth floor and mid-readout±20 ms orientations produce an original residual bound of 0.37733636 px; the fresh mutant publishes 0.
* Gimbal observations at 0 and 150 ms with zero delay, query at 100 ms and current time at 550 ms: the original rejects the older callback; the fresh omission accepts despite the old callback, while gap checking is still present.
* Two separate 1.5° angle and lag components yield approximately 2.12° and are rejected against 2°. Taking the max instead accepts 1.5°; the original uncertainty detector misses it.

### Directed witnesses for surviving faults

These independent probes exercise consequences the unchanged gate misses. Each probe ran on the clean audited checkout and on a fresh disposable copy containing only that row’s new mutation. These measurements are synthetic software evidence, not field flight.

#### `telemetry-innovation-mutation`

```json
{
  "clean": {
    "10000": {
      "reason": "innovation",
      "position_m": [
        0.0,
        0.0,
        0.0
      ]
    },
    "-10000": {
      "reason": "innovation",
      "position_m": [
        0.0,
        0.0,
        0.0
      ]
    }
  },
  "mutant": {
    "10000": {
      "reason": "innovation",
      "position_m": [
        0.0,
        0.0,
        0.0
      ]
    },
    "-10000": {
      "reason": "accepted",
      "position_m": [
        -4969.630038652678,
        0.0,
        0.0
      ]
    }
  }
}
```

#### `sealed-site-host-recording`

```json
{
  "clean": {
    "position": {
      "latitude_deg": 40.0,
      "longitude_deg": -82.9999
    },
    "dispositions": {
      "accepted": 1,
      "initial": 1,
      "lost": 5
    },
    "first_position_m": [
      4.239109849219431,
      2.377997254397687e-06,
      0.0
    ],
    "pose_output_frames": 6
  },
  "mutant": {
    "position": {
      "latitude_deg": 40.0,
      "longitude_deg": -82.9999
    },
    "dispositions": {
      "accepted": 1,
      "initial": 1,
      "lost": 5
    },
    "first_position_m": [
      2.377997254397687e-06,
      4.239109849219431,
      0.0
    ],
    "pose_output_frames": 6
  }
}
```

#### `consumer-video-without-exposure`

```json
{
  "clean": {
    "historical_compressed_fixture": [
      {
        "visual": "initial",
        "scale": "telemetry-only",
        "exposure": false,
        "translation_m": null
      },
      {
        "visual": "lost",
        "scale": "telemetry-only",
        "exposure": false,
        "translation_m": null
      },
      {
        "visual": "lost",
        "scale": "telemetry-only",
        "exposure": false,
        "translation_m": null
      },
      {
        "visual": "lost",
        "scale": "telemetry-only",
        "exposure": false,
        "translation_m": null
      },
      {
        "visual": "lost",
        "scale": "telemetry-only",
        "exposure": false,
        "translation_m": null
      },
      {
        "visual": "lost",
        "scale": "telemetry-only",
        "exposure": false,
        "translation_m": null
      }
    ],
    "independent_projected_motion": {
      "visual": "relative-only",
      "scale": "telemetry-only",
      "exposure": false,
      "translation_m": null,
      "direction": [
        0.9812335396528272,
        -0.17259150745378238,
        0.08598204588874717
      ]
    }
  },
  "mutant": {
    "historical_compressed_fixture": [
      {
        "visual": "initial",
        "scale": "telemetry-only",
        "exposure": false,
        "translation_m": null
      },
      {
        "visual": "lost",
        "scale": "telemetry-only",
        "exposure": false,
        "translation_m": [
          0.0,
          0.0,
          0.0
        ]
      },
      {
        "visual": "lost",
        "scale": "telemetry-only",
        "exposure": false,
        "translation_m": [
          0.0,
          0.0,
          0.0
        ]
      },
      {
        "visual": "lost",
        "scale": "telemetry-only",
        "exposure": false,
        "translation_m": [
          0.0,
          0.0,
          0.0
        ]
      },
      {
        "visual": "lost",
        "scale": "telemetry-only",
        "exposure": false,
        "translation_m": [
          0.0,
          0.0,
          0.0
        ]
      },
      {
        "visual": "lost",
        "scale": "telemetry-only",
        "exposure": false,
        "translation_m": [
          0.0,
          0.0,
          0.0
        ]
      }
    ],
    "independent_projected_motion": {
      "visual": "relative-only",
      "scale": "telemetry-only",
      "exposure": false,
      "translation_m": [
        0.0,
        0.0,
        0.0
      ],
      "direction": [
        0.9812335396528272,
        -0.17259150745378238,
        0.08598204588874717
      ]
    }
  }
}
```

## Public holdout replay

The audit selected ETH Zurich EuRoC Vicon Room 2 Medium and Difficult before reading the results. The three published branches' reachable Git history has zero diff matches for `V2_0|vicon_room2|Vicon Room 2` (`git log --all -G 'V2_0|vicon_room2|Vicon Room 2' --`). This checks recorded development history; undisclosed private experiments cannot be excluded. [ETH source](https://doi.org/10.3929/ethz-b-000690084), [publisher dataset notes](https://projects.asl.ethz.ch/datasets/euroc-mav/), In Copyright – Non-Commercial Use Permitted. These are vehicle recordings with calibrated stereo, raw IMU and independent Vicon; the consumer DJI adapter has a different observation boundary.

The official Room 2 container is 6,013,384,949 bytes (publisher MD5 `c6347f4e0476aaa9a43a919c163c49c5`). Its central directory and selected member bytes were downloaded using HTTP 206 byte ranges; the complete nested members were decompressed and checked against publisher ZIP CRC and size. Audited SHA-256 values:

| Holdout | Nested ZIP bytes | ZIP CRC-32 | SHA-256 |
| --- | ---: | --- | --- |
| Vicon Room 2 Medium | 898,452,319 | `c31003da` | `6bbaae64fa28d888533f8659284d5a7b4cd0278ec8f5d2548a919e296518edd2` |
| Vicon Room 2 Difficult | 820,796,031 | `ba8f2bff` | `98f78ae99e35a93af3f641c62d29d8826a63d013ffa89263a363ab03aab4ad7e` |

Both unmodified public CLI invocations exited nonzero: `Public trajectory qualification refused: expected the exact pinned full public sequence archive size`. The acceptance CLI only recognizes previously chosen Room 1 Easy and Medium. The audit-only Python harness added pins in process memory, without changing the checkout; the stock stereo-frontier checks, calibration, estimate, recovery, and scoring ran unchanged. An archive guard allowed only left, right, and IMU files during estimation; it refused reference reads until the stock harness had sealed the estimate. Alignment uses the first paired pose's translation and yaw only, after estimation; scale is fixed. Runtime: CPython 3.12.16, NumPy 2.5.5, SciPy 1.18.1, OpenCV 5.1.0.95, PyYAML 6.0.5; `OPENBLAS_NUM_THREADS=1`, OpenCV single-thread and RNG seed from the stock harness.

Difficult prior to any pose solve: 1,922 primary, 2,336 right, 1,921 exact pairs; the first primary exposure has no exact right partner; 415 right-only records remain. The unchanged frontier throws `published stereo input lacks an exact primary partner`. No stock initialization attempt reached the solver, no pose was published and full-stream status is 0. For sensitivity only, a second harness discarded the one unmatched primary and the 415 unmatched right observations at acquisition, with no interpolation or replay-timestamp rewrite, and kept 1,922 as the tracking/coverage denominator. Reference brackets exist for 1,921/1,922 original exposures. Estimator initialization was attempted once; the stationary check rejected motion and moving initialization independently failed on frame 1 with `moving cold-start lacks metric stereo geometry`. It returned 0 poses, 0/1 startup success, 0/1,922 tracked, 0/1,922 scored, and unavailable position/attitude errors. Diagnostic status 0.

Frozen comparators: position RMSE ≤ 0.25 m, attitude RMSE ≤ 5°, one-second relative position p95 ≤ 0.15 m, relative attitude p95 ≤ 4°, complete primary-frame coverage. An unavailable error is not assigned a numeric value.

Reproduction from audited checkout. The full-download alternative requires about 8 GB of free storage; the audit used selected ranges `161–898305865` and `4135028573–4955694775` plus the final 131,072 bytes, verified nested CRC, and did not retain the full outer file.

```sh
scratch=$(mktemp -d)
curl --fail --location --retry 3 \
  https://www.research-collection.ethz.ch/server/api/core/bitstreams/ea12bc01-3677-4b4c-853d-87c7870b8c44/content \
  -o "$scratch/vicon_room2.zip"
printf '%s  %s\n' c6347f4e0476aaa9a43a919c163c49c5 "$scratch/vicon_room2.zip" | md5sum -c -
for seq in V2_02_medium V2_03_difficult; do
  unzip -p "$scratch/vicon_room2.zip" "vicon_room2/$seq/$seq.zip" >"$scratch/$seq.zip"
done
printf '%s  %s\n' \
  6bbaae64fa28d888533f8659284d5a7b4cd0278ec8f5d2548a919e296518edd2 "$scratch/V2_02_medium.zip" \
  98f78ae99e35a93af3f641c62d29d8826a63d013ffa89263a363ab03aab4ad7e "$scratch/V2_03_difficult.zip" | sha256sum -c -
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH="$PWD"
for seq in V2_02_medium V2_03_difficult; do
  python -m aerospatial_tools.Validation.audit_gate sequence-truth "$scratch/$seq.zip"
done
```

For the estimator and the difficult sensitivity check, continue in the same checkout and shell. These scripts stay in the temporary directory. Neither writes to the repository.

```sh
cat >"$scratch/holdout_replay.py" <<'PY'
"""Audit-only source admission adapter; no changes to the checked out estimator."""
from pathlib import Path
from zipfile import ZipFile
import json, runpy, sys
p=Path(sys.argv[1]).resolve()
sha=sys.argv[2]
m=runpy.run_path("Scripts/Validation/qualify-sequence-truth.py")
with ZipFile(p) as a:
    left=m["rows"](a,"cam0/data.csv",limit=20_000)
    right=m["rows"](a,"cam1/data.csv",limit=20_000)
    extras=tuple(sorted({k for k,_ in right}-{k for k,_ in left}))
    print(json.dumps(dict(primary=len(left),right=len(right),right_only_count=len(extras))),file=sys.stderr)
    # The existing function retains its check that these can only be trailing
    # auxiliary exposures, outside both the primary and inertial frontiers.
    optical="mav0/vicon0/data.csv" in a.namelist()
    if not optical: raise SystemExit("No raw optical stream; do not score against inertial-fused truth")
m["verify_archive"].__globals__["SOURCES"]={p.stat().st_size:m["SourceContract"](p.stem,p.stat().st_size,sha,True,extras)}
class SensorArchive:
    def __init__(self, archive): self.archive=archive
    @staticmethod
    def guard(name):
        name = getattr(name,"filename",name)
        if not name.startswith(("mav0/cam0/", "mav0/cam1/", "mav0/imu0/")):
            raise RuntimeError("Reference or undeclared input opened during estimate: " + name)
    def open(self,name,*args,**kwargs):
        self.guard(name)
        return self.archive.open(name,*args,**kwargs)
    def read(self,name,*args,**kwargs):
        self.guard(name)
        return self.archive.read(name,*args,**kwargs)
    def getinfo(self,name):
        self.guard(name)
        return self.archive.getinfo(name)
orig=m["estimate"]
def guarded(archive,contract): return orig(SensorArchive(archive),contract)
m["run"].__globals__["estimate"]=guarded

result=m["run"](p)
print(json.dumps(result,sort_keys=True,allow_nan=False))
raise SystemExit(0 if result["passed"] else 1)
PY
cat >"$scratch/holdout_diagnostic.py" <<'PY'
"""Discard only unmatched pairs at acquisition; count them as loss in original primary denominator."""
import hashlib, json, runpy, sys
from pathlib import Path
from zipfile import ZipFile
import cv2, numpy as np
p=Path(sys.argv[1]).resolve()
sha=sys.argv[2]
exec(Path(__file__).with_name('holdout_replay.py').read_text().split('orig=m["estimate"]')[0])
cv2.setNumThreads(1)
with p.open('rb') as stream:
    contract=m['verify_archive'](stream)
    with ZipFile(stream) as a:
        gp=SensorArchive(a)
        l,r=(m['rows'](gp,f'cam{i}/data.csv',limit=20_000) for i in (0,1))
        primary=np.array([x for x,_ in l],dtype=np.int64)
        left,right=({x:y[0] for x,y in images} for images in (l,r))
        matched=np.array([x for x in primary if x in right],dtype=np.int64)
        origin=int(matched[0])-2_000_000_000
        exposures=matched-origin
        names=[(left[x],right[x]) for x in matched]
        inertial=m['rows'](gp,'imu0/data.csv')
        imu_ns=np.asarray([x-origin for x,_ in inertial],dtype=np.int64)
        imu=np.asarray([x for _,x in inertial],dtype=float)[:,[3,4,5,0,1,2]]
        cal=m['calibrate'](gp)
        get=m['frame_reader'](gp,exposures,names,cal[1],cal[2],cal[4])
        def attempt(*,preserve_metric_anchor):
            cv2.setRNGSeed(0)
            r=m['estimate_calibrated'](matched,exposures,imu_ns,imu,cal,get,preserve_metric_anchor=preserve_metric_anchor)
            r[7]['metric_anchor_replay_used']=preserve_metric_anchor
            return r
        stamps,published,poses,ext,failure,losses,recovery,startup=m['estimate_with_anchor_recovery'](attempt)
        receipt=hashlib.sha256(published.astype('<i8').tobytes()+poses.tobytes()).hexdigest()
        truth=m['references'](a,primary,ext,contract)
        result=m['score_trajectory'](published,poses,truth[np.searchsorted(primary,published)],len(primary))
        print(json.dumps(result|dict(diagnostic_only=True,primary=len(primary),matched_pairs=len(matched),right_exposures=len(right),
              primary_starts_with_pair=int(primary[0])==int(matched[0]),reference_frames=int(np.isfinite(truth).all(axis=(1,2)).sum()),
              failure=failure,startup=startup,loss_recovery=recovery,unavailable_first12=losses[:12],
              estimate_sha256_before_reference=receipt),allow_nan=False,sort_keys=True))
PY
python "$scratch/holdout_replay.py" "$scratch/V2_02_medium.zip"   6bbaae64fa28d888533f8659284d5a7b4cd0278ec8f5d2548a919e296518edd2
python "$scratch/holdout_replay.py" "$scratch/V2_03_difficult.zip"   98f78ae99e35a93af3f641c62d29d8826a63d013ffa89263a363ab03aab4ad7e
python "$scratch/holdout_diagnostic.py" "$scratch/V2_03_difficult.zip"   98f78ae99e35a93af3f641c62d29d8826a63d013ffa89263a363ab03aab4ad7e
```

Difficult matched-pair sensitivity output (actual):

```json
{"attitude_rmse_deg": null, "checks": {"attitude": false, "coverage": false, "position": false, "relative_attitude": false, "relative_position": false}, "coverage": 0.0, "covered_frames": 0, "diagnostic_only": true, "estimate_sha256_before_reference": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855", "estimated_frames": 0, "expected_frames": 1922, "failure": "moving cold-start frame 1 has no bounded metric pose: moving cold-start lacks metric stereo geometry", "limits": {"attitude_rmse_deg": 5.0, "coverage": 1.0, "position_rmse_m": 0.25, "relative_attitude_p95_deg": 4.0, "relative_position_p95_m": 0.15}, "loss_recovery": {"passed": false, "reason": "no public frame successfully reached the loss control"}, "matched_pairs": 1921, "passed": false, "position_rmse_m": null, "primary": 1922, "primary_starts_with_pair": false, "reference_frames": 1921, "relative_attitude_p95_deg": null, "relative_pair_count": 0, "relative_position_p95_m": null, "right_exposures": 2336, "startup": {"metric_anchor_replay_used": false, "mode": "metric stereo/inertial motion", "stationary_failure": "inertial startup must be stationary; refusing to guess velocity or gravity"}, "unavailable_first12": []}
```

### Measured holdout outcomes

| Source and intake | Status | Initialization | Tracking | Reference-scored coverage | Position RMSE against 0.25 m | Attitude RMSE against 5 deg | Relative p95 against 0.15 m / 4 deg |
| --- | ---: | --- | --- | --- | --- | --- | --- |
| Medium, new exact pin only | 0 | 1/1 | 224/2348 (9.54%) | 224/2348 (9.54%); 2344 reference brackets | 0.200730 m | 7.298918 deg | 0.382475 m / 13.132643 deg |
| Difficult, new exact pin only | 0 | 0/1 end-to-end; solver never reached | 0/1922 | 0/1922 | unavailable | unavailable | unavailable |
| Difficult, exact-pair sensitivity (same original denominator) | 0 | 0/1 attempted | 0/1922 | 0/1922; 1921 reference brackets | unavailable | unavailable | unavailable |

Both stock distributed commands rejected the new archives before estimation. On two auditor-run estimator attempts (Medium plus Difficult matched-pair sensitivity), startup acceptance was 1/2. On the two original full-primary-frontier holdout replays, end-to-end acceptance is 0/2. Keep those denominators separate.

Medium ran on the acquired sensor data without injecting a synthetic IMU stream or any reference measurements. Its binary status comes from the returned flags plus its recovery/failure checks. Exact Medium replay output:

```json
{"attitude_rmse_deg":7.29891784224388,"checks":{"attitude":false,"coverage":false,"position":true,"relative_attitude":false,"relative_position":false},"coverage":0.09540034071550256,"covered_frames":224,"estimate_sha256_before_reference_access":"77bcbb09fac4a850f475405d8bfacc582c0ff05716a46efc64655d24dadd5792","estimated_frames":224,"expected_frames":2348,"failure":null,"first_losses":[{"frame_index":224,"reason":"insufficient metric feature support"},{"frame_index":225,"reason":"insufficient metric feature support"},{"frame_index":226,"reason":"insufficient metric feature support"},{"frame_index":227,"reason":"unreliable inertial or visual residuals"},{"frame_index":228,"reason":"insufficient metric feature support"},{"frame_index":229,"reason":"insufficient metric feature support"},{"frame_index":230,"reason":"insufficient metric feature support"},{"frame_index":231,"reason":"insufficient metric feature support"},{"frame_index":232,"reason":"insufficient metric feature support"},{"frame_index":233,"reason":"unreliable inertial or visual residuals"},{"frame_index":234,"reason":"missing inertial coverage"},{"frame_index":235,"reason":"missing inertial coverage"}],"gauge":"post-estimation first-frame translation and yaw only, fixed metric scale","hardware_attested":false,"input_archive_sha256":"6bbaae64fa28d888533f8659284d5a7b4cd0278ec8f5d2548a919e296518edd2","limits":{"attitude_rmse_deg":5.0,"coverage":1.0,"position_rmse_m":0.25,"relative_attitude_p95_deg":4.0,"relative_position_p95_m":0.15},"loss_recovery":{"passed":true,"reason":"lost tracks","retry_exact":true,"state_unchanged":true},"lost_frames":2124,"passed":false,"position_rmse_m":0.2007299614312244,"reference_frames":2344,"reference_source":"raw-vicon","rejected_right_only_timestamps_ns":[],"relative_attitude_p95_deg":13.132642716471132,"relative_pair_count":204,"relative_position_p95_m":0.38247511191972844,"sequence":"V2_02_medium","startup":{"accepted":true,"metric_anchor_replay_used":false,"mode":"metric stereo/inertial motion","stationary_failure":"inertial startup must be stationary; refusing to guess velocity or gravity"}}
```

## Independent consumer audit: shipped visual C SDK

Reviewed branch head `d44ff6a25952e9fb45b15cf3c7af8ca9c021d29f`. Downloaded the
actual hosted [Linux release-assets artifact](https://github.com/hwspen7/AeroSpatial/actions/runs/50528480892/artifacts/17326281147),
not a rebuild. The ZIP SHA-256 is
`e9fb8e6f6a80169ef845fa512baf169152dcf935bb6dda035198a6e5104d3d3b`;
the contained SDK archive SHA-256 is
`a445c8d823d71600224d474cc6fd5ead96c0c313a5e237ae685c5c0d6f7f668e`,
matching the documented and packaged receipt. The package source was
`b3e3795554958f6de6715bb103edcc2ddbb888b0`; Git shows only `status.md`
and `Docs/Capability/ASSERTION_REVIEW.md` changed through the reviewed
branch head. No tracked files were modified in this audit.

I wrote a standalone C consumer from the packaged SDK header and
documented wire schema. No included sample or engine-supplied probe was
used. It compiled with `cc -std=c11 -Wall -Wextra -Werror -O2` against
only the package include and static archive; its only dynamic dependency
was platform libc. Execution used `env -i ... unshare -Urn chroot ...`,
with the package, consumer, empty writable state, and only the audited
platform ELF dependencies in the root. No source checkout, host Python,
shell, or network existed inside the runtime; the package carried its
private interpreter. The independent consumer is reproduced in the appendix, without reliance on a private scratch path.

| Control | State | What actually happened |
|---|---:|---|
| Declared aligned-depth fixture yields pose and map | 1 | 256×192 textured plane at 2.5 m, fx=188 px, three frames translated by two pixels each step. Three acknowledged poses, 1,397 map points, final X=0.053347600 m against analytic 0.053191489 m, frame labeled `first-sensor-meters`. |
| Duplicate clock and absent calibration rejection | 1 | Repeated frame refused with `state=stale` and specific receipt-frontier reason. Missing calibration refused with generic `unexpected metadata fields`; an extra NED frame label received the same generic reason. Both labels could be more actionable. |
| Missing inertial sample gate and retry | 1 | Missing IMU on the second frame refused with `calibrated camera and IMU clock fields are required`. Valid retry returned `bundle_adjusted=true`, frontier two, and a populated map. This was input-admission testing, not pose accuracy qualification for this inertial fixture. |
| Wrong-unit clock diagnostic | 0 | Intentionally passed millisecond counts 1000, 1050, 1100 for the exact same capture. All acknowledged and committed with identical poses/maps but persisted and returned with those values labeled ns. A measured 50 ms interval became 50 ns. No diagnostic. `visual_worker.py:64,167-186` checks integer range/dimensions; receipt order alone cannot establish units. |
| Plausible wrong depth units | 0 | Changing only the depth numerics from 2.5 to 25.0 still returned `tracking` and a metric map with 1,397 points; final X was 0.527553619 m (9.89 times baseline). This is the strict caller-calibration contract, not proof of scale integrity. Range and geometric agreement alone cannot identify coherent scaling. |
| Wrong coordinate convention diagnostic | 0 | A handedness-breaking reflection was correctly refused with `proper rigid transform required` and no map mutation. A proper NED-like axis permutation supplied as camera-to-body was accepted without disclosure; both inertial frames then wrote map poses. Physically valid rotations are indistinguishable without trusted frame/calibration provenance. |
| Missing passive telemetry suppresses asserted map/metric visual translation | 1 | Accepted visual observations as degraded estimates, provided no hardware exposure or metric visual translation, and refused a map as unsupported. The output still advertised `scale_provenance=telemetry-only` and numeric initialized zero position despite receiving no telemetry. Callers must inspect fusion quality rather than treating success status as an absolute fix. |
| Lossless active response clock contract | 0 | With a host clock of 9007199354740993 ns, the top-level receipt string remained exact. Nested passive `output.receipt_ns` and `output.fusion.time_ns` were JSON numbers; Node's JSON parser rounded both to 9007199354740992. The source uses `asdict(result)` directly (`aerospatial_tools/HostIO/visual_worker.py:212`), contrary to the decimal-string preservation promise at `Docs/VisualSDK/README.md:91`. |

The positive integration evidence is real but limited to the Linux
x86-64 visual companion archive and synthetic, decoded, calibrated
inputs. This does not verify a physical camera or consumer DJI capture,
a direct C H.264 input surface, signed public-prerelease availability,
or any unsupported desktop target. Metric C replies expose fit counts
and RMS/pixel RMS but no pose covariance or calibrated confidence.

## Simulation and physical representativeness

Reviewed revision: `d44ff6a25952e9fb45b15cf3c7af8ca9c021d29f`. Verdict 1 signifies that the evidence supports the stated bounded software property; 0 signifies that it does not support the broader physical claim or is contradicted.

| Model and affected gates | What the source actually measures | Relationship to DJI consumer inputs | Physical extrapolation |
|---|---|---|---|
| H.264: consumer-video-without-exposure, aerial-coded-motion-matrix, aerial-geometric-observability, coded-fixture-provenance | `aerial_replay.py` synthesizes 640×360 grayscale views at 20 Hz using three planar layers and one moving object; FFmpeg/libx264 yuv420p encodes at 150/600 kbps with GOPs of 5/20, forced B frames and scene cut disabled, then decodes MP4 to display-order frames. Callback receipts are separately manufactured as bounded monotonic offsets 80±12 ms. A separate six-frame camera test expects initial/lost states; it does not establish usable visual positioning. | Real source hands Annex-B fragments through NAL/access-unit assembly and AVCC/VideoToolbox (`CPP_VIDEO_RUNTIME.md`), uses provisional receipt-based timestamps, and does not support B-frame reorder. Synthetic predecoded replay cannot test callback fragmentation, correlated drop/latency bursts, missing parameter sets, changing camera configuration, surface/timing contention, or decode-order reorder. | 0: accepted-pair p95 translation chord ≤1 is up to 60° of direction error and is not metric error. Weak-texture and fast-motion minima accept 25% and 50% of pairs respectively. Adequate for scoped signed synthetic criteria, too permissive for physical accuracy/coverage claims. |
| Row scan: calibrated-row-scan, rolling-scan-direction-fault, rolling-residual-budget-fault | `ToolkitTests/Observation/test_rolling_shutter.py` projects a known 20 ms row scan with known intrinsics, exact 100 Hz orientation samples, known scan direction, a constant 2 rad/s test rotation, and static geometry. Injection is separately implemented and tested in both scan directions. It checks corrected RMS ≤0.05 px and conservative residual refusal at a 0.5 px budget; a translational fixture uses controlled geometry. | Device callback does not prove exposure center, scan duration/direction, synchrony, or per-row orientations. The installed passive visual worker calls frame processing with receipt only and does not pass scan or independent scene geometry (`aerospatial_tools/HostIO/visual_worker.py:195–212`). | 0: exact calibration and timing in the fixture eliminate principal real error terms. RMS bound applies to the stated model. |
| Fused telemetry: telemetry-joint-observation, telemetry-delay-and-faults, telemetry-receipt-and-recovery, telemetry-innovation-mutation, telemetry-clock-mutation, telemetry-order-mutation | `consumer_fusion` uses 100 ms nominal delay, 50 ms delay sigma, per-observation noise scales of 3 m horizontal, 4 m altitude, 1 m/s velocity and 10° heading; tests use controlled delays, duplicates, stale observations, a 10 km jump, and other injected errors. | Flight-controller fusion induces shared correlated errors and unknown sample ages. DJI callbacks do not identify an independent physical delay, and fixtures do not characterize multipath, control-dependent lag, covariance cross-correlation or outages with link saturation. Additional synthetic GNSS/barometer/magnetometer independence tests exercise non-DJI APIs only. | 0: tuning scales remain engineering assumptions rather than measured noise or uncertainty coverage. |
| Callback offsets: clock-offset-and-jitter, clock-step-and-ambiguity, clock-excitation-mutation, clock-confidence-mutation, clock-discontinuity-mutation | Tests identify fixed delays and separately use sinusoidal ±10 ms jitter, 10 ms/s drift, 80 ms steps, and non-excitation refusal. Known matching rate signatures avoid independent measurement gain/error differences and clock wander. | Matching callback-derived motion cannot establish exposure. Readout, frame backlog, interstream bursts, changing end-to-end buffering and incorrect lag confidence can vary together. A direct new red test refutes the stated 50% loss tolerance, below. | 0 |
| Gimbal: moving-extrinsic-solves-body-orientation, moving-extrinsic-gap-and-reconnect, mount-staleness-mutation, mount-calibration-mutation, mount-uncertainty-mutation | `moving_mount.py` assumes 50 ms lag, 50 ms delay sigma, 1° angle sigma, rigid calibrated transforms and quaternion interpolation under a 200 ms support gap/500 ms maximum age; reference positive solved-heading test sets delay sigma to zero with known axes and favorable bracketing. | Actual independent exposure/gimbal timing is unavailable; frame conventions, cross-axis motion, delayed/coalesced callbacks, quantization, settling and mechanical behavior are not captured or validated. | 0: software error fences remain valid; timing/accuracy assumptions are uncalibrated on target. |
| Synthetic ground scale: certified-low-parallax-ground-scale, uncertified-plane-fault | Independent analytic plane, bounded known camera attitude, calibrated scene and reference height; fixture includes 120 m height with 1.2 m baseline, rejection without certification. | Takeoff-relative altitude is not confirmed local height above a sloped/moving/unknown surface; C passive input cannot supply the analytic plane certificate. | 0 for DJI metric map; 1 for model-specific proof-or-refuse. |

Protocol/state source mutations, manufactured catalog/loop geometry, model-fitting fixtures, SDK packaging fixtures, and public replay answer different questions. A faulty clock-domain branch going red does not certify timing accuracy. A real public sequence is independent of the simulator but is not a real DJI capture with documented independent shutter/gimbal timing.

### Independent 50% callback-loss probe

Run from clean source with project's Python dependencies; this does not change tracked files:

```sh
PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 python - <<'PY'
import math
from aerospatial_tools.Observation.callback_alignment import OffsetTracker
for stride in (1, 2):
    t0 = 10**10
    tracker = OffsetTracker()
    def rate(t):
        return math.sin(7*t) + .6*math.cos(11*t) + .2*math.sin(t*t/2)
    for index in range(150):
        t = index / 20
        tracker.push("telemetry", t0+round(t*1e9), rate(t))
        if index % stride == 0:
            tracker.push("video", t0+round((t+.1)*1e9), rate(t))
    last = ((149//stride)*stride/20 + .1)
    print(stride, tracker.estimate(t0+round(last*1e9)))
PY
```

Observed full input: `state='inferred', offset_ns=100000000, sigma_ns=5000000, reason='accepted'`. With every other video callback removed, observed `state='degraded', offset_ns=None, sigma_ns=None, reason='insufficient'`. `thresholds.md:285` derives a minimum 20 samples per 2 s as tolerating 50% loss; clock support trimming occurs before the 20-sample count, so nominal 50% residual sampling is insufficient even with independent noise removed. Rejection itself remains fail-closed.

## Claim evidence ledger

Scope: tracked README, Docs Markdown, exported headers, and Studio HTML at this revision. The 106 scoped files produce 1,057 keyword-matching physical lines with this triage search; a line can contain zero or multiple claims, and this search cannot certify sentence-level exhaustiveness. Studio visible strings in Python and text without the listed terms are outside this scanner. The ledger separately counts reviewed statements (12): 8 supported, 4 unsupported or contradicted. Unreviewed candidate lines have no verdict from this ledger; a whole-corpus unsupported-claim count is not claimed. Claim-audit completeness: 0.

```sh
git ls-files README.md 'Docs/*.md' 'Kernel/include/*.h' \
  Kernel/VisualSDK/aerospatial_visual.h 'Studio/*.html' | wc -l
git grep -n -Ei 'support(s|ed)?|guarantee|accuracy|precision|latency|real.time|platform|tracking|calibrat|throughput|transport|memory|[0-9]+[[:space:]]*(ms|Hz|fps|GiB|MB)' \
  HEAD -- README.md 'Docs/*.md' 'Kernel/include/*.h' \
  Kernel/VisualSDK/aerospatial_visual.h 'Studio/*.html' | wc -l
```

| Claim | Verdict | Fresh evidence and scope |
|---|---:|---|
| README:25–27, bounded supported DJI path excludes raw sensor observations and verified exposure | 1 | `DJIAdapter`/encoded receiver deliver fused observations and callback timestamps; `visual_worker.py:195–212` returns null exposure and false hardware verification for passive. Scoped to the implemented integration, not every DJI product. |
| README:376, standard build never transmits gimbal pitch commands | 1 | Switched by the experimental bench build fence; hardware is unqualified and does not enter this source verdict. The statement explicitly excludes the bench build. |
| SDK README:8–9, native Windows/macOS/iPhone runtime support does not imply companion visual support | 1 | Separate Linux x86-64 visual archive and Linux loader contract at SDK README:3–9,88–89. No false cross-platform scope inferred. |
| SDK README:69–70, host-provided exposure fields do not manufacture hardware attestation | 1 | Passive output hard-codes false; inertial input explicitly requires host clock fields. Device-calibrated attestation remains external. |
| SDK README:73–79, passive host supplies decoded mono images; fused ENU/quality, no metric visual map absent independent geometry | 1 | `visual_worker.py:177–185,195–212,323–342`: one decoded byte plane per pixel; explicit unsupported metric relocalization and map branches. |
| Studio `index.html:382–386`, verified candidate is reported as not applied | 1 | Rendering forms a separate candidate string with explicit not-applied suffix; it does not attach that candidate as an active correction. |
| Studio `index.html:495`, storage verified at check time, not live tracking accuracy | 1 | Dashboard explicitly restricts claim; displayed check reference is recovery/storage status, not trajectory truth. |
| Studio `graph.html:62,260–261`, editor behavior checks metadata and does not validate live execution | 1 | Remote compatibility labels are contract metadata, described as such alongside graph assessment; no runtime result is produced by editor. |
| `MULTIMODAL_BUS.md:50–51`, app live video producer is not connected | 0 | `AppModel.swift:259–271` wires `VideoPacketPublisher` in DJI mode and attaches it to adapter. Static integration has no device qualification. |
| `MULTIMODAL_BUS.md:50–51`, app live perception producer is not connected | 0 | `App/Services/LivePerception.swift:142–145` publishes actual completed results to native bus; producer is wired when diagnostics run. |
| `RUNTIME_FOUNDATION.md:22`, decoder/adapter are incomplete and pipeline only consumes already encoded frames | 0 | `AppModel.swift:263–268` connects parsed access units to the decoder, with `App/Video/H264VideoDecodePipeline.swift` and `VideoToolboxDecoder.swift` supplying iOS decode. Physical validation exclusion still stands. |
| `thresholds.md:284–291`, 20-sample minimum tolerates up to 50% packet loss | 0 | Running the independent alternating-loss probe yields insufficient support rather than recovery. |

Primary vendor boundary checks: [DJI flight controller state](https://developer.dji.com/api-reference/ios-api/Components/FlightController/DJIFlightController_DJIFlightControllerCurrentState.html), [DJI iOS video feed](https://developer.dji.com/api-reference/ios-api/BaseClasses/DJIVideoFeeder_DJIVideoFeed.html). The repo's exact adapter is the authority for which of these feeds are integrated.

### Additional verified and unsupported claims

The exact source scope was 106 files. A broader lexical index scanned every physical line at the reviewed Git revision, excluding Markdown code fences and headings, splitting multiple punctuation-delimited sentence candidates on a line and normalizing exact duplicate whitespace/case. It emits 1,745 candidate-bearing lines yielding 1,873 distinct statement fragments: 1,389 current-contract candidates, 451 historical-evidence/validation-register candidates, and 33 instruction-shaped candidates, with 3 exact repeats omitted. These are index labels rather than evidence judgments. Abbreviations, line wraps, and tables can split or join statements; the index does not transform document structure into perfect sentences. In particular, historical test-result references do not constitute freshly checked present support and instruction-shaped rows may still contain capability claims. Claim completeness verdict: 0. Scope excludes Python Studio entry points (the shipped browser UI texts were scanned) and untracked distribution material.


| Additional independently checked contract | Verdict | Evidence |
|---|---:|---|
| SDK README:91–93, receipt and exposure identifiers preserve integer bits as decimal strings | 0 | Shipped archive, standalone C host in a network-disabled chroot: top-level receipt `"9007199354740993"` remains exact but nested `output.receipt_ns` and `output.fusion.time_ns` are numbers. Node parsed 9007199354740992 in both fields. Runtime `visual_worker.py:211–212` serializes unnormalized `asdict(result)`; this is a concrete wire-contract violation. |
| SDK README:20–21, each admitted observation updates live pose and associated map before reply | 0 | Packaged passive frames acknowledge while MAP returns unsupported. Source `visual_worker.py:206–212,323–343`: mount success only pushes a sample and telemetry success returns observation update; neither produces a corresponding committed map. README:77–78 states the narrower correct passive behavior. |
| SDK README:3–8 / README:33–35, Linux x86-64 C host can get pose and map without installing/loading host Python | 1 | Standalone consumer statically linked only package C archive in chroot without host Python/source/network. Three 256×192 aligned depth frames yielded three valid poses and 1,397 map points; final X 0.053347600 m versus analytic 0.053191489 m. Package includes its own interpreter. |
| SDK README:60–61, depth relocation query does not advance pose frontier | 1 | `visual_worker.py:213–218` invokes `relocalize_rgbd` then returns current count without modifying it; normal measure path explicitly commits new index at :225–228. Only the aligned depth route permits query. |
| SDK README:45–50, deadline encoded on requests only, UTF-8 length-delimited response and sequence advances on semantic rejection | 1 | `client.c:169–182,194–202` emits 24 request and expects 16 response header bytes, no terminator added; increments sequence before returning success/semantic rejection. Independent same-session invalid then valid retry succeeded. |
| Multimodal bus docs:27, an invalid per-stream payload reservation beyond 128 MiB is refused | 1 | `Kernel/Bus/bus_core.cpp` declares 128 MiB `kTopicLimitBytes` and validates maximum reservation before topic creation. |
| Multimodal bus docs:91, default native/Swift app payload budgets are separately 256/64 MiB | 1 | `Kernel/Bus/bus_internal.hpp:81` constructs a 256 MiB native aggregate; `Core/Events/TopicBus.swift:37` declares a default 64 MiB accepted by app initialization. These bound payload, not total RSS. |
| Runtime foundation:20, p95/p99 are bucket upper bounds, not exact quantiles | 1 | `Kernel/Runtime/runtime_metrics.cpp:19–33` returns bucket ceiling `2^(b+1)-1` or uint64 maximum. Scope is settled histogram; values are not a strict concurrent snapshot. Studio labels these upper bounds as such. |
| C++ video runtime:34, separate scheduler has a 150 ms default interval | 1 | `App/Controls/ControlCadence.swift:16` default is 0.15 seconds; source uses a Dispatch timer. It is a commanded cadence, not achieved delivery-rate evidence. |
| C++ video runtime:57, fixture is 64×64 six-frame H.264, no B frames, GOP length three | 1 | Fresh ffprobe decode: H.264 Constrained Baseline, 64×64, 6 frames, B-frames field 0, picture sequence I/P/P/I/P/P. Raw SPS trace carries time_scale 20 and num_units_in_tick 1 (nominal 10 Hz under 2-clock-tick frame timing); raw demuxer guessed r_frame_rate and avg_frame_rate are not producer timestamps. |
| SDK targets:9–13, desktop Linux/Windows/macOS runtime compatibility claims | 0 | Independently verified Linux x86-64 artifact only. Specific glibc 2.35 floor, Windows runtime and macOS floor were not exercised here. This verdict records missing independent target evidence, not discovered incompatibility. |
| Performance docs minimum-device latency, thermal and power evidence | 1 | Published text explicitly limits hosted fixture to simulated power/thermal and bars hardware-qualified state; no evidence was found that the text asserts physical support. Keep threshold specification separate from benchmark proof. |
| Platform boundary:15, application of calibrated moving extrinsics on actual DJI capture | 0 | Adapter's Swift gimbal callback writes angle values/receipt and passes snapshots, but fresh SDK result exercises decoded mono plus manually supplied mount lines; no fresh actual DJI capture→mounted visual solve was observed. Scoped engine math and its synthetic acceptance remain valid. Physically fresh delivery evidence is missing, not contradicted. |


Indexed overlap: the cited evidence ranges intersect 40 current-contract fragments; 1,349 other current-contract fragments, 451 historical/register fragments and 33 instruction-shaped fragments fall outside those ranges. The 40 overlaps include context and do not establish that every sentence in those ranges earned a verdict. Counting 1,833 outside-range fragments marks the exact mechanical coverage boundary of this ledger, not a claim count or assertion of falsehood.
### Public C-header claims: source and execution cross-check

Scope: the following 45 distinct public behavioral statements from the core C headers and Visual SDK transport header at `d44ff6a`. Verdict 1 means supported within the specified boundary; 0 means contradicted (C) or no qualifying evidence (U). Caller preconditions are not provider-side validation guarantees. Other public claims elsewhere in this report must not be counted again here. Native CTest was freshly executed using the audit build: 44/44 passed. The two small independent C probes were compiled and run against the shared native library and the extracted visual SDK's static archive, respectively; the visual probe ran with `PATH=/nonexistent`.

| Header:line | Behavioral statement | Verdict | Independent evidence or gap |
| --- | --- | --- | --- |
| `aerospatial_native.h:14` | C ABI is stable across the historical releases and consumer combinations. | 0 (U) | `native_abi_contract` checks this build's layout and flags, not every released binary/package and consumer; no such matrix was exercised in this check. |
| `aerospatial_native.h:34` | Legacy distance uses spherical geodesy and degrees clockwise from North for bearing. | 1 | `Kernel/Geometry/geometry.cpp`; `native_geometry`. |
| `aerospatial_native.h:37` | Legacy ENU rejects horizontal offsets over 50 km. | 1 | `geometry.cpp:46` rejects distances above 50,000 m; `native_geometry`. |
| `aerospatial_native.h:40` | WGS84 geodesy functions use ellipsoidal heights; same vertical datum is a caller precondition for ENU. | 1 | `Kernel/Geometry/frames.cpp` conversion; `native_frames`. No datum tags exist in `ASGeodetic3`. |
| `aerospatial_native.h:44` | Euler conversion uses right-handed ENU, intrinsic ZYX, degrees. | 1 | `native_orientation`, `native_transform`; quaternion conversion in `Kernel/Geometry`. |
| `aerospatial_native.h:48` | Quaternion composition applies b then a. | 1 | `Kernel/Geometry/transform.cpp` gives Hamilton product ordering; `native_transform` exercises inverse composition. |
| `aerospatial_native.h:51` | Slerp uses the shortest arc and rejects t outside [0,1]. | 1 | `native_slerp`. |
| `aerospatial_native.h:59` | Batch ECEF does not write a valid prefix when a later input is invalid. | 1 | `native_batch` exercises invalid input and output sentinels. |
| `aerospatial_native.h:62` | Lowpass supports in-place output with complete validation before mutation. | 1 | `native_batch` and batch implementation's validation pass. |
| `aerospatial_native.h:65` | Camera unprojection yields a unit ray in right/down/forward coordinates, not depth. | 1 | `native_camera`; source normalizes the returned ray. |
| `aerospatial_native.h:81` | Audio helper computes static left/right balance, without HRTF. | 1 | Geometry implementation computes a scalar pan value only; `native_orientation`. |
| `aerospatial_bus.h:64–69` | Topic rejects timestamp regression/domain changes and assigns its sequence. | 1 | `Kernel/Bus/bus_core.cpp:83`; `native_bus`. |
| `aerospatial_bus.h:92–94` | A live subscriber can drain retained events after parent destroy and then sees CLOSED. | 1 | Bus consumer handle/lifetime implementation; `native_bus`. |
| `aerospatial_bus.h:106–109` | A publisher handle supports multiple producer threads and returns CLOSED after parent destruction. | 1 | `native_bus_concurrency`, `native_bus`; public method shares the topic lifetime. |
| `aerospatial_bus.h:118` | Cursor selects retained history for 0 and starts just beyond the newest retained event for 1. | 1 | `Kernel/Bus/bus_consumer.cpp:72`; `native_bus`. |
| `aerospatial_bus.h:122–123` | Too-small copy output returns required bytes without advancing cursor. | 1 | `native_bus`; poll writes needed size before success-only cursor advancement. |
| `aerospatial_bus.h:128–130` | One outstanding leased payload per subscriber remains protected against overwrite. | 1 | `native_bus_resources`, `native_bus_budget_race`. |
| `aerospatial_calibration.h:8–15` | Brown–Conrady distortion is inverted by a bounded solver returning a unit ray. | 1 | `native_calibration`; bounded iteration and unit normalization in `Kernel/Estimation/calibration.cpp`. |
| `aerospatial_calibration.h:17–28` | Clock-fit input is monotonic with at most 128 rows, and robust fit uses pairwise initial slopes. | 1 | `native_calibration`; checked row bounds, timestamp ordering and pairwise fit in `calibration.cpp`. |
| `aerospatial_calibration.h:32–33` | Translation uncertainty includes residual/drift; extrapolation is bounded, no certified hardware guarantee. | 1 | `native_calibration`; extrapolation refusal and explicit uncertainty model. |
| `aerospatial_estimation.h:16` | SE(3) map uses SO(3) left Jacobian. | 1 | `native_estimation`, plus exact transform expression in Lie implementation. |
| `aerospatial_estimation.h:49–58` | ESKF takes an independently established initial pose; position-update rejection uses isotropic chi-square/NIS. | 1 | `native_estimation`, `native_consistency`; no bootstrap in initialization. |
| `aerospatial_fusion.h:19` | IMU and position sequences are independently strictly increasing. | 1 | `native_fusion`; separate sequence counters and duplicate rejection in `fusion.cpp`. |
| `aerospatial_fusion.h:19–21` | Immediate position timestamp must exactly match current filter time. | 0 (C) | Direct C probe: filter time 1.01 s; immediate error −0.5 µs returns OK (0), −2 µs returns INVALID (1). `fusion.cpp:12,63–64` allows up to ±1 µs. |
| `aerospatial_fusion.h:30–34` | Delayed replay requires a retained checkpoint within 1 µs, is bounded and rejects a conflict with later observations transactionally. | 1 | `fusion.cpp` holds 256 checkpoints and replays from the chosen match; `native_fusion`. |
| `aerospatial_fusion.h:38–39` | Timed API splits a retained IMU interval and does not extrapolate. | 1 | `native_fusion`; no positive-length extrapolation beyond the last retained interval in `fusion.cpp`. |
| `aerospatial_runtime.h:18` | All metrics operations are thread-safe, including concurrent reset/lifetime. | 0 (C) | `Kernel/Runtime/runtime_metrics.cpp` reset explicitly requires caller serialization against producers/reporters and uses independent relaxed atomic resets; destroy directly deletes the handle. `native_runtime_metrics` joins writers before reporting and does not exercise either race. |
| `aerospatial_runtime.h:45` | An undersized ABI output buffer is rejected without writing the structure. | 1 | `native_abi_contract` checks short buffer and sentinel major. |
| `aerospatial_runtime.h:60–61` | An external lease remains charged after governor/producer shutdown. | 1 | `native_resource_governor`, `native_work_lease`, `native_bus_resources`. |
| `aerospatial_runtime.h:85–102` | No implicit clock registration; rejects duplicate/zero/exhausted IDs. | 1 | `native_clock_quality`, `native_host_clock_domains`. |
| `aerospatial_runtime.h:96–98` | Clock-quality API does not infer timestamp offset; caller provides the mapped timestamp. | 1 | `Kernel/Runtime/clock_quality.cpp` checks supplied counters/anchors without solving a transform; `native_clock_quality`. |
| `aerospatial_runtime.h:115–117` | Pipeline reports conservative bucket upper bounds and rejects reversed intervals; common domain is caller precondition. | 1 | `native_pipeline_metrics`; implementation sees only begin/end values and rejects end < begin. |
| `aerospatial_runtime.h:194–195` | Rejected graph leaves caller's output handle unchanged. | 1 | `native_graph_config`; handle publication occurs only after successful open. |
| `aerospatial_runtime.h:199–201` | Additional graph domains require explicit host registration; invalid registration is rejected before callbacks. | 1 | `native_host_clock_domains`, `native_graph_config`. |
| `aerospatial_runtime.h:209–215` | Typed mismatch does not publish and current/historical results are distinct. | 1 | `native_engine_contracts`, `native_graph_config`. |
| `aerospatial_runtime.h:220–223` | Profile counters report worker attempts, not only published outputs. | 1 | Profile and worker timing source in `Kernel/Engine`; `native_engine` reads attempt counts; `native_graph_config` exercises worker error/timeout. Fresh shared-library `GraphBridgeTests.test_native_profiles_are_attempt_metrics_and_not_outputs`: 1 passed, 0 skipped. |
| `aerospatial_runtime.h:226–245` | IMU interpolation is strictly interior, requires matching registered clock and closed watermark, and preserves output on failure. | 1 | `native_temporal_join`, `native_host_clock_domains`; interpolation entry points validate the typed stamp and window. |
| `aerospatial_access_unit.h:25–31` | Callback borrows length-prefixed NALs; assembler requires parameter sets and IDR after discontinuity and does not decode. | 1 | `native_access_unit`, `native_h264_real`; source constructs AVCC bytes and resets decoder qualification state. |
| `aerospatial_access_unit.h:30` | Independent stated ranges fully describe acceptable sizing. | 0 (C) | Omitted constraint: `max_access >= max(8, max_nal + 4)`. Direct C probe using max_nal=512 rejects max_access=515 and accepts 516. |
| `aerospatial_access_unit.h:37–47` | Both callbacks run serially in one pass; flushing incomplete trailing bytes is reserved for explicit EOS. | 1 | `native_access_dual`; callbacks are synchronous calls in the assembler, with terminal flush separate from reset. |
| `VisualSDK/aerospatial_visual.h:11` | A single owner must keep at most one in-flight call per session. | 1 | This is an explicit caller precondition; `client.c` shares mutable socket/sequence and has no concurrent-call admission guard. |
| `VisualSDK/aerospatial_visual.h:36–37` | Package/database paths are absolute; first CONFIGURE timeout covers worker readiness. | 1 | Installed-package C probe: relative database INVALID (2), absolute open OK (0), initial CONFIGURE with 1 ms returns TIMEOUT (5). Process creation itself begins in open, before the CONFIGURE stopwatch. |
| `VisualSDK/aerospatial_visual.h:41` | Structured reply is UTF-8 JSON bytes without a NUL terminator. | 1 | Probe sees a 57-byte rejection object; following byte remains sentinel '#' (35); `visual_worker.py:78` encodes JSON and `client.c` copies exactly reported bytes. |
| `VisualSDK/aerospatial_visual.h:41–42` | Caller-supplied reply_size is set only on success or semantic rejection. | 0 (C) | Set sentinel 31337 before calls. Invalid limit, response buffer capacity, transport disconnect and timeout each overwrite reply_size with 0. Only a nonzero *reply length* is exclusive to successful/rejected worker replies. |
| `VisualSDK/aerospatial_visual.h:42–44` | Timeout poisons the session; frame limit 1,000 ms, other operation limit 10,000 ms. | 1 | C probe: first CONFIGURE 1 ms TIMEOUT then reuse DISCONNECTED (4); FRAME 1001 and MAP 10001 return INVALID (2). |

Header subtotal: **45** statements; **40** supported; **4** contradicted; **1** without qualifying evidence.


### Fresh Studio browser checks

| User-visible statement | Verdict | Actual result |
| --- | ---: | --- |
| `Studio/index.html:30–32`, orbit/select view displays metric landmarks and sensor path for admitted host-frame input. | 1 | Fresh `Studio/coordinate_check.py`: imported two transformed metric landmarks and two poses, selected a point and displayed its coordinates in meters; refused nine invalid imports. |
| `Studio/index.html:28`, Save copy remains a copy after label editing. | 1 | The fresh same test changed a label, downloaded a copy, preserved coordinates/transforms and left the imported source values intact. `Studio/check.py` also completed visualization and file round trip. |
| `Studio/index.html:55`, a review links to the exact map export. | 1 | Fresh report linked only with matching frame, raw map bytes/digest and mapped pose; otherwise refused without displacing the prior linked scene. The check returned `exact_report_binding=true`. |

The preinstalled launcher pointed at an absent binary (exit 127); Playwright's download request returned HTTP 403. The alternative fresh local test used Chromium 158.0.8127.0 from `@sparticuz/chromium@158.0.1`, verified against registry package integrity, with no install scripts. Only the browser executable differed; source and check scripts were unchanged. `CHROMIUM_PATH=PATH_TO_CHROMIUM PYTHONPATH=. python Studio/coordinate_check.py` printed `{"browser":"Chromium","exact_report_binding":true,"landmarks":2,"negative_imports":9,"passed":true,"poses":2}` and exited 0. `Studio/check.py` and `Studio/graph_check.py` also exited 0. Scoped file/browser input coverage has verdict 1; coverage for all browsers and physical capture by these tests has verdict 0.

### Additional development and package documentation checks

| Statement | Verdict | Source/output cross-check |
| --- | ---: | --- |
| `Docs/Development/NATIVE_QUALITY.md:31–32` says the native ABI reports 1.2. | 0 | `Kernel/Runtime/abi_contract.cpp:8–9` reports 1.6, also named by `ENGINE.md`. |
| `Docs/Development/DEVELOPER_PLATFORM.md:23` locates the adaptive Swift facade in `Core/Algorithms/AdaptivePerception.swift`. | 0 | That path is absent; Git tracks `Demo/Algorithms/AdaptivePerception.swift`. The integration exists at the other path. |
| `Docs/Development/DEVELOPER_PLATFORM.md:25` locates model deployment in `Core/Algorithms/ModelDeployment.swift`. | 0 | Git tracks `Observation/Algorithms/ModelDeployment.swift`; the published pointer is stale. |
| `Docs/Development/CPP_VIDEO_RUNTIME.md:32` describes a reusable 2 MiB scratch arena in decoded-video worker processing. | 0 | `Observation/Video/VideoPacketPublisher.swift:54,76–98` leases and borrows a native slice; 2 MiB is a packet cap with timestamp metadata, not that scratch allocation. |
| `Docs/Development/NATIVE_QUALITY.md:8–17` bounds opt-in retained/popped native payload leases rather than all process RSS. | 1 | Permit lifecycle and budgeted constructors in `Kernel/Runtime/resource_governor.cpp`, `native_resource_governor` and `native_work_lease` from the fresh native run. |
| `Docs/Development/NATIVE_QUALITY.md:42–44,79–80` lists sanitizer, soak, concurrency and Windows verification jobs. | 1 | The listed jobs/selectors exist in `.github/workflows/core-tests.yml`. This verifies configuration, not past job verdicts. |
| `Docs/Development/CPP_VIDEO_RUNTIME.md:32` coalesces wakeups and retains source receipt separate from native dispatch clock. | 1 | `VideoPacketPublisher.swift:52–89` uses `bufferingNewest(1)`, stores the receipt and uses a separate native queue DispatchTime. |
| `Docs/Development/CPP_VIDEO_RUNTIME.md:57` runs 100 seeded real fixture callback partitions. | 1 | `NativeTests/Video/test_h264_real.cpp` has `repeat < 100`; fresh native test ran. |
| `Docs/Development/OFFLINE_INTEGRATION.md:10–16` CPU integration runs a minimal real Relu model. | 1 | `ToolkitTests/Integration/test_onnx_inference.py` serializes a standard ONNX fixture and calls `VerifiedONNXRunner`. |
| `Docs/Development/OFFLINE_INTEGRATION.md:75–78` contract tests run a fake ROS node. | 1 | `ToolkitTests/Integration/test_ros2_bridge.py` supplies a fake node, specifically not DDS. |
| `Docs/Development/ENGINE.md:268–269` recording folders request complete protection and backup exclusion. | 1 | `App/Services/SessionRecorder.swift:58–68` sets directory protection and URL resource options. Request is distinct from real device proof. |
| `Docs/Development/EXTENDING.md:47` bounds session notes and requires finite numeric payload fields. | 1 | `aerospatial_tools/Data/events.py` enforces finite payload and the existing 4,096-byte note cap. |
| `Docs/VisualSDK/README.md:29–31` inertial state after process loss opens for inspection, not automated continuation. | 1 | `visual_worker.py:155–165,219–220` opens the existing map and explicitly refuses a new live frame. |
| `Docs/VisualSDK/README.md:33–36` acknowledges aligned-depth commits after FULL WAL. | 1 | Opt-in constructor and SQLite pragma in `visual_worker.py` and `metric_slam.py`; exact C trial verifies live WAL and durable reopen. No physical power cut inferred. |
| `Docs/VisualSDK/README.md:53–54` exposes four named input modes with mode-specific admission. | 1 | `visual_worker.py:112–165`; eager configuration checks for depth, depth/IMU, stereo/IMU, and passive. |
| `Docs/VisualSDK/README.md:80–83` exposes different depth and inertial map/optimization operations. | 1 | `visual_worker.py:284–300,323–333` returns correct snapshot route, rejects explicit inertial optimize and uses loop-driven enrollment. |
| `Docs/VisualSDK/README.md:85–87` bundles interpreter and dependency notices beside the component. | 1 | `visual_sdk_notices.py`; actual exact rebuilt SDK qualification checks 23 notices. |
| `Docs/Development/PRODUCTION_CAPTURE_CLOCK.md:17–21` tags calibrated archives, legacy compatibility replay and live proof separately. | 1 | `camera_stream.py:335–339` records the different provenance, and the fresh camera input quality gate ran its live/replay differences. |
| `Docs/Development/PRODUCTION_CAPTURE_CLOCK.md:111–116` export does not independently attest hardware timing. | 1 | `camera_stream.py:339,780` records false hardware attestation. |
| `Docs/Development/ENGINE.md:266–267` quarantines after three consecutive inference failures. | 1 | `App/Services/LivePerception.swift` checks `failures >= 3` and explicit reset/replacement logic. |

The single-writer sentence in the Visual SDK guide is read as an application constraint in the context of single ownership and trusted local paths. SQLite serializes individual write transactions; the documentation provides no separately demonstrated exclusive per-database process lock.

### Current-facing prose spot audit

Read README, `Docs/Architecture/*.md` and `Docs/Platform/PLATFORM_BOUNDARY.md` at the reviewed commit. The previous 27 claim entries and separate header ledger are not counted here. Group compound sentences only where the same evidence addresses all stated properties. Commands, operator duties, future targets, historical pass receipts, and repeated restrictions are not counted as new distinct capability claims. This ledger remains a semantic subset of the source; unadjudicated prose is not classified as false.

| Contract and source | Verdict | Independent evidence and limits |
|---|---:|---|
| README:258–266, no-extras offline validation works from checkout | 1 | Ran `python -S -m aerospatial_tools validate Fixtures/session.jsonl`; 64 records, one 2.0 s session, zero issues. `-S` disables site initialization, so this path did not need optional dependencies. |
| README:401, fixed-capacity ring has no shifting and logarithmic search | 1 | `Core/Timing/TimestampRing.swift:13–61`: modulo addressing with a preallocated array, lower/upper-bound bisection. Unshared buffer appends are constant time; Swift Array copy-on-write can copy the buffer after the struct is copied. This is not a worst-case allocator-latency guarantee. |
| README:472, current app writes legacy JSONL sessions through the writer and has not finished segment-journal UI migration | 0 | `SessionRecorder.swift:69–99` constructs a `SessionArchive`, appends to it, and exports JSONL only after the stream exits. README:198–200 accurately documents the authoritative segmented path. This is a stale software architecture description, not a hardware qualification claim. |
| README:476–480, Python passive engine provides bounded covariance, callback-offset uncertainty and quality without declaring exposure | 1 | `consumer_camera.py` exposes these fields. The fresh passive output cases kept estimator/callback clocks distinct, rejected malformed covariance and suppressed unusable poses. This is software output inspection; hardware timestamp accuracy is outside the assertion. |
| README:119–121, actual CPU model inference processes decoded video | 1 | `test_real_cpu_forward_with_exact_model_and_conditional_fallback` and `test_real_decoded_video_flows_through_scheduler` passed in the fresh batch. This did not exercise hardware accelerator placement. |
| README:121–122, optional ROS 2 observation publisher integrates outside the process | 0 | The optional serializer/publisher code exists; a live ROS 2 network peer was not exercised in this audit. Reading the observation-only code proves policy scope, not end-to-end external interoperability. |
| ARCHITECTURE:48, default head-relative alignment expires after 120 s | 1 | `Demo/Tracking/HeadRelativeAwareness.swift:31` sets 120 s and checks calibration age during preview. This is a default, not a physical accuracy claim. |
| ARCHITECTURE:18, wall clock is only used for human logs | 0 | The motion-control timing qualification remains monotonic; the unqualified wall-clock clause is contradicted by Studio's `device_diagnostics.py:114–119`, where wall time is used to make machine freshness decisions. The Studio console documentation correctly explains this exception. |
| EVENT_PROTOCOL:20–37, versioned bounded numeric JSONL and gap/uptime validation with legacy decode | 1 | Native `EventContract.swift:6–7` sets 128 fields and 4,096 note bytes; Swift `ReplayDiagnostics.swift:16–44` and Python `Validation/validation.py:39–58` flag nonzero first sequence, gaps and backward uptime. Fresh event tests rejected boolean/nonfinite values and accepted legacy. |
| MULTIMODAL_BUS:55–61, Python bus audit reads bounded metadata without video payload capture | 1 | `Core/Events/TopicBus.swift` exposes metadata; the envelope suppresses binary video; Python's bus reader validates exported records from file without a DJI connection. Scope is offline envelope auditing, not memory overhead for all analytics. |
| RUNTIME_FOUNDATION:33, ingress queues and discards on overload instead of stalling UI | 1 | `Observation/Events/SpatialIngressPublisher.swift` uses bounded `AsyncStream` with new-item drop and a separate consumer. No real iPhone contention measurement was inferred. |
| RUNTIME_FOUNDATION:35, bounded recording admission uses 512 outstanding records | 1 | `App/Services/SessionRecorder.swift:35,75–89,112–130` uses a 512-slot semaphore; nonblocking enqueue refuses when exhausted, and worker releases per dequeued record. |
| MATHEMATICAL_FOUNDATION:29–32, noninvertible extreme lens configurations are rejected | 0 | Fresh native SDK counterexample shown below. Local Newton convergence does not certify global uniqueness. |
| MATHEMATICAL_FOUNDATION:54–60, offline image retrieval uses ORB/Hamming ratio and 2D affine RANSAC only | 1 | `aerospatial_tools/Mapping/relocalization.py:30,60–74` implements ORB and Hamming k-NN before affine-partial RANSAC. This tool does not return a metric 3D pose; separate map relocalization APIs do. |
| MATHEMATICAL_FOUNDATION:64–69, offline frames are bounded and timing is estimated with half-frame default | 1 | `aerospatial_tools/Perception/video_source.py` enforces frame/pixel count, fallback to estimated FPS timing and strictly ordered presentation values; emits estimated flag and `round(500000000/fps)` ns. Bounds check decoded frame dimensions, not authority over every codec allocation. |
| ACCELERATOR_DISPATCH:3–11, provider order GPU/NPU/CPU; no CPU fallback after started accelerator request fails | 1 | `accelerator_scheduler.py:86,216–255,493+` enforces preference and disables ONNX Runtime automatic fallback. Fresh software tests covered strict unavailable NPU, real CPU fallback, output/timeout rejection and re-use. No physical provider claim. |
| ALGORITHM_PLATFORM:17–19, synchronous in-process harness checks deadline only after return | 1 | `aerospatial_tools/Runtime/runtime.py` invokes the registered callable in-process then evaluates end time and quarantines failures. No guarantee for a callable that never returns. A distinct isolated worker handles selected production paths. |
| ONLINE_MAP_MERGE:3–9, atomic map/catalog union, source retained for inspection and excluded from active hypotheses | 1 | Fresh online merge suite includes `visible_atomically_in_active_query_and_survives_reopen`, storage rollback and exact retry; source and target snapshots remain independently addressable. No live estimator state or flight controls are implied. |
| ONLINE_MAP_MERGE:44–80, directed cross-rig localization/merge needs independent distinct holdout and rejects stale/invalid evidence | 1 | Fresh cross-rig suite (5 tests) rejected wrong axes/units/identities, readonly/capacity and competing/tampered evidence. Constructed 12 landmark holdouts had maximum 0.004000 m vs 0.020000 m. This is a surveyed-input software disposition test, not measured field surveying accuracy. |
| SPATIAL_ESTIMATION:99–119, committed rollback restores exact map identities, rejects stale or dependent revisions | 1 | Fresh rollback controls passed: reopen exact target and reactivate source; stale snapshot/contention, dependency order and pre-revision rejection; process-death survival. |
| SPATIAL_FRAMES:5–9, DJI relative altitude has a different vertical datum and needs an explicit tie | 1 | Fresh site-geodesy suite includes IOGP independent published forward/inverse controls, pole/dateline/negative-height round trips and relative-height-only tie; no actual DJI altitude independent truth collected. |
| SPATIAL_FRAMES:13–17, directed frame graph inverts observed transforms and does not invent path | 1 | `Core/Geometry/FrameGraph.swift:25–57` stores forward/inverse edges, rejects already-connected alternatives and returns nil for an unknown path between different frames. Same-ID resolution deliberately returns identity. |
| STUDIO_DEVICE_CONSOLE:19–28, device diagnostics blunts invalid/stale/replayed inputs and distinguishes simulation | 1 | Fresh five-test device suite passed rewritten/partial/overbudget records, disconnect/reconnect, and enrollment rejection; source `Studio/device_diagnostics.py` emits reduced metadata, not raw stream identity. No actual iPhone console required for these controls. |
| STUDIO_DEVICE_CONSOLE:41–76, default retired-stream history is bounded to 512, enrollment explicitly rotates or fails closed | 1 | `Studio/device_diagnostics.py:91–140`; fresh tests verified bounded history, old-stream rejection and owner enrollment checks. Persisted per-sample watermark across process restart is explicitly not promised. |

Additional ledger: 24 distinct reviewed statements, 20 supported, 4 at 0 (3 contradicted, 1 unverified for live ROS scope). Targeted test evidence: `python -m unittest -v ToolkitTests.Data.test_events ToolkitTests.Storage.test_online_relocalization_and_merge ToolkitTests.Mapping.test_cross_rig_map ToolkitTests.Integration.test_accelerator_scheduler ToolkitTests.Integration.test_studio_live_device ToolkitTests.Observation.test_engine_output ToolkitTests.Algorithms.test_site_geodesy ToolkitTests.Spatial.test_relocalization` with locked audit dependencies, `PYTHONPATH=.`, `OPENBLAS_NUM_THREADS=1` and bytecode off: 62 tests in 7.373 s, OK. A first smaller virtual environment lacked psutil and errored one test; full environment reran all 62 rather than excluding it.

Native optical counterexample: build the reviewed C++ SDK with normal shared library configuration. Call `as_camera_project_distorted` twice with `ASCameraIntrinsics{100,100,200,200,400,400}`, `ASLensDistortion{-1,0,0,0,0}`, and camera vectors `{0.2,0,1}` then `{(-0.2+sqrt(3.88))/2,0,1}`. Both return status 0 and pixel (219.2,200.0). `as_camera_unproject_distorted` at that pixel again returns status 0 and x/z approximately 0.2, discarding the distinct valid direction x/z approximately 0.8848857801796105 with no invalid-calibration diagnostic. No source or tests were changed.

### Claim ledger scope and counts

The merged ledger contains **117 distinct reviewed statements** after removing overlapping SDK header propositions and equivalent test-coverage wording. **96 supported; 17 contradicted; 4 lacked qualifying independent evidence. Total verdict-0 statements: 21.** Mechanical candidate enumeration found 1,873 fragments across 106 files. A range join mapped **144** fragments to inspected lines and left **1,729** outside them (1245 current-contract candidates, 451 historic/register candidates, 33 instruction-shaped candidates). A range overlap can include surrounding words or related propositions, so it is not an independent semantic verdict. A fragment outside those lines is unadjudicated, not a proven unsupported statement. Complete semantic review remains 0. Reproduce the lexical triage at the audited revision using the following standalone standard-library program:
```python
"""Run with checkout as working directory; JSONL output is a triage index."""
import json
import re
import subprocess
from collections import Counter

scope = ["README.md", "Docs/*.md", "Kernel/include/*.h",
         "Kernel/VisualSDK/aerospatial_visual.h", "Studio/*.html"]
rx = re.compile(r"\bsupport|guarantee|accuracy|precision|latency|real.time|platform|tracking|calibrat|throughput|transport|memory|\bp(?:95|99)\b|\b(?:provides|requires|rejects|enforces|handles|exposes|returns|uses|stores|delivers|ships|ensures|bounds|preserves|prevents|validates|refuses|discards|suppresses|observes|only|never|always)\b|\d+\s*(?:ms|hz|fps|gib|mb|mib|kib)\b", re.I)
files = subprocess.check_output(["git", "ls-files", "-z", "--", *scope]).decode().strip("\0").split("\0")
counts = Counter()
seen = set()
fence = None
for file in files:
    data = subprocess.check_output(["git", "show", "HEAD:"+file]).decode()
    counts["files"] += 1
    for no, line in enumerate(data.splitlines(), 1):
        s = line.strip()
        if file.endswith(".md"):
            if s.startswith(("~~~", "```")):
                if fence is None:
                    fence = s[0]
                elif s[0] == fence:
                    fence = None
                continue
            if fence is not None:
                continue
        if s.startswith(("# ", "## ", "### ", "#### ", "<!--")) or not rx.search(s):
            continue
        counts["matched_lines"] += 1
        kind = ("legacy-evidence-and-register" if file.startswith(("Docs/Reports/", "Docs/Validation/"))
                else "operating-instructions" if re.match(r"(?:run|use|read|see|compare|supply|enable|execute|keep)\b", s, re.I)
                else "current-contract-candidate")
        for candidate in re.split(r"(?<=[.!?])\s+(?=[A-Z])", s):
            if not rx.search(candidate):
                continue
            key = re.sub(r"\s+", " ", candidate).casefold()
            if key in seen:
                counts["exact_duplicates"] += 1
                continue
            seen.add(key)
            counts[kind] += 1
            print(json.dumps(dict(file=file, line=no, kind=kind, wording=candidate)))
    fence = None
print(json.dumps(dict(kind="summary", **counts)))
```

### Mechanical claim coverage by file

The sorted table reports indexed fragments, inspected-line overlaps and remaining fragments. Each indexed fragment retains file, source line and wording in the preceding reproducible script. Zero overlap means no cited range, not a detected contradiction.

| File | Indexed | In reviewed line ranges | Outside reviewed line ranges |
| --- | ---: | ---: | ---: |
| `Docs/Architecture/ACCELERATOR_DISPATCH.md` | 5 | 2 | 3 |
| `Docs/Architecture/ALGORITHM_PLATFORM.md` | 18 | 1 | 17 |
| `Docs/Architecture/ARCHITECTURE.md` | 14 | 1 | 13 |
| `Docs/Architecture/EVENT_PROTOCOL.md` | 9 | 4 | 5 |
| `Docs/Architecture/MATHEMATICAL_FOUNDATION.md` | 10 | 3 | 7 |
| `Docs/Architecture/MULTIMODAL_BUS.md` | 27 | 6 | 21 |
| `Docs/Architecture/ONLINE_MAP_MERGE.md` | 10 | 4 | 6 |
| `Docs/Architecture/RUNTIME_FOUNDATION.md` | 20 | 6 | 14 |
| `Docs/Architecture/SPATIAL_ESTIMATION.md` | 18 | 1 | 17 |
| `Docs/Architecture/SPATIAL_FRAMES.md` | 4 | 4 | 0 |
| `Docs/Architecture/STUDIO_DEVICE_CONSOLE.md` | 14 | 11 | 3 |
| `Docs/Architecture/STUDIO_INDEPENDENT_REFERENCE.md` | 9 | 0 | 9 |
| `Docs/Capability/ASSERTION_REVIEW.md` | 36 | 0 | 36 |
| `Docs/Development/CPP_VIDEO_RUNTIME.md` | 26 | 9 | 17 |
| `Docs/Development/DEVELOPER_PLATFORM.md` | 18 | 2 | 16 |
| `Docs/Development/DEVELOPMENT.md` | 10 | 0 | 10 |
| `Docs/Development/DEVELOPMENT_TRACKS.md` | 9 | 0 | 9 |
| `Docs/Development/ENGINE.md` | 45 | 1 | 44 |
| `Docs/Development/EXTENDING.md` | 10 | 1 | 9 |
| `Docs/Development/NATIVE_QUALITY.md` | 13 | 5 | 8 |
| `Docs/Development/OFFLINE_INTEGRATION.md` | 17 | 3 | 14 |
| `Docs/Development/PERFORMANCE.md` | 19 | 7 | 12 |
| `Docs/Development/PRODUCTION_CAPTURE_CLOCK.md` | 22 | 5 | 17 |
| `Docs/Development/RESOURCE_ADMISSION.md` | 68 | 0 | 68 |
| `Docs/Development/ROADMAP.md` | 8 | 0 | 8 |
| `Docs/DeviceAcceptance/accelerator.md` | 11 | 0 | 11 |
| `Docs/DeviceAcceptance/airpods.md` | 3 | 0 | 3 |
| `Docs/DeviceAcceptance/consumer-capture.md` | 28 | 0 | 28 |
| `Docs/DeviceAcceptance/field-track.md` | 5 | 0 | 5 |
| `Docs/DeviceAcceptance/iphone-endurance.md` | 7 | 0 | 7 |
| `Docs/DeviceAcceptance/passive-camera.md` | 3 | 0 | 3 |
| `Docs/DeviceAcceptance/physical-acceptance-runbook.md` | 6 | 0 | 6 |
| `Docs/DeviceAcceptance/power-loss-restart.md` | 10 | 0 | 10 |
| `Docs/DeviceAcceptance/video-reconnect.md` | 3 | 0 | 3 |
| `Docs/Legal/SOFTWARE_AND_DATA_ORIGINS.md` | 6 | 0 | 6 |
| `Docs/Platform/PLATFORM_BOUNDARY.md` | 16 | 1 | 15 |
| `Docs/ReleaseEngineering/EXTERNAL_HOST.md` | 12 | 0 | 12 |
| `Docs/ReleaseEngineering/SDK_BINARY_CONTRACTS.md` | 10 | 0 | 10 |
| `Docs/ReleaseEngineering/SDK_SIGNING.md` | 9 | 0 | 9 |
| `Docs/ReleaseEngineering/SDK_TARGETS.md` | 4 | 3 | 1 |
| `Docs/ReleaseEngineering/design-decisions.md` | 165 | 0 | 165 |
| `Docs/ReleaseEngineering/engine-capability-scorecard.md` | 22 | 0 | 22 |
| `Docs/ReleaseEngineering/inference-wall-deadline.md` | 9 | 0 | 9 |
| `Docs/ReleaseEngineering/public-corpus-intake.md` | 8 | 0 | 8 |
| `Docs/ReleaseEngineering/public-sequence-truth.md` | 11 | 0 | 11 |
| `Docs/ReleaseEngineering/sdk-installation-lifecycle.md` | 6 | 0 | 6 |
| `Docs/ReleaseEngineering/thresholds.md` | 234 | 2 | 232 |
| `Docs/ReleaseEngineering/tumvie-public-sequence.md` | 15 | 0 | 15 |
| `Docs/Reports/DURABLE_TRACKING_TRANSITION.md` | 8 | 0 | 8 |
| `Docs/Reports/IPHONE_CAPTURE_CLOCK.md` | 12 | 0 | 12 |
| `Docs/Reports/LARGE_SCENE_SCALE.md` | 4 | 0 | 4 |
| `Docs/Reports/SDK_PUBLICATION_EVIDENCE.md` | 6 | 0 | 6 |
| `Docs/Reports/SDK_PUBLICATION_REQUEST.md` | 5 | 0 | 5 |
| `Docs/Reports/SDK_RELEASE_ASSETS.md` | 21 | 0 | 21 |
| `Docs/Reports/TEST_MATRIX.md` | 6 | 0 | 6 |
| `Docs/Reports/TEST_RESULTS_LOCAL.md` | 2 | 0 | 2 |
| `Docs/Reports/VERIFICATION_SUMMARY.md` | 8 | 0 | 8 |
| `Docs/Reports/project-gap-audit.md` | 64 | 0 | 64 |
| `Docs/Reports/rename-plan.md` | 1 | 0 | 1 |
| `Docs/SOURCE_LAYOUT.md` | 14 | 0 | 14 |
| `Docs/Safety/APPLE_ACCELERATOR_CAPTURE.md` | 6 | 0 | 6 |
| `Docs/Safety/COMMAND_SAFETY.md` | 8 | 0 | 8 |
| `Docs/Safety/DATA_GOVERNANCE.md` | 13 | 0 | 13 |
| `Docs/Safety/DEVICE_TEST_READINESS.md` | 46 | 0 | 46 |
| `Docs/Safety/HARDWARE_TEST_PLAN.md` | 8 | 0 | 8 |
| `Docs/Safety/PREFLIGHT_SOFTWARE_GATE.md` | 8 | 0 | 8 |
| `Docs/Safety/QUALITY_GATES.md` | 3 | 0 | 3 |
| `Docs/Safety/STORAGE_PROTOCOL.md` | 5 | 0 | 5 |
| `Docs/Safety/regional-policy.md` | 1 | 0 | 1 |
| `Docs/Studio/device-history.md` | 4 | 0 | 4 |
| `Docs/Studio/host-sources.md` | 18 | 0 | 18 |
| `Docs/Transport/PASSIVE_OUTPUT.md` | 8 | 0 | 8 |
| `Docs/Transport/POSE_TRANSPORT.md` | 7 | 0 | 7 |
| `Docs/Transport/STUDIO_HOST_COORDINATES.md` | 4 | 0 | 4 |
| `Docs/Validation/ACCEPTANCE_REVIEW.md` | 15 | 0 | 15 |
| `Docs/Validation/ENGINEERING_AUDIT.md` | 4 | 0 | 4 |
| `Docs/Validation/ENGINE_GAPS.md` | 22 | 0 | 22 |
| `Docs/Validation/ENGINE_REGRESSION_REGISTER.md` | 58 | 0 | 58 |
| `Docs/Validation/INTEGRATION_ACCEPTANCE.md` | 15 | 0 | 15 |
| `Docs/Validation/NATIVE_FREEZE_REVIEW.md` | 15 | 0 | 15 |
| `Docs/Validation/OFFLINE_INTEGRATION_ACCEPTANCE.md` | 6 | 0 | 6 |
| `Docs/Validation/PORTABLE_PLATFORM_ACCEPTANCE.md` | 16 | 0 | 16 |
| `Docs/Validation/PORTABLE_PLATFORM_FOUNDATIONS.md` | 138 | 0 | 138 |
| `Docs/Validation/REMEDIATION_REGISTER.md` | 8 | 0 | 8 |
| `Docs/Validation/RUNTIME_ACCEPTANCE.md` | 7 | 0 | 7 |
| `Docs/Validation/SPATIAL_ACCEPTANCE.md` | 10 | 0 | 10 |
| `Docs/VisualSDK/README.md` | 15 | 10 | 5 |
| `Kernel/VisualSDK/aerospatial_visual.h` | 3 | 3 | 0 |
| `Kernel/include/aerospatial_access_unit.h` | 6 | 6 | 0 |
| `Kernel/include/aerospatial_adaptive.h` | 4 | 0 | 4 |
| `Kernel/include/aerospatial_bus.h` | 11 | 5 | 6 |
| `Kernel/include/aerospatial_calibration.h` | 4 | 2 | 2 |
| `Kernel/include/aerospatial_estimation.h` | 3 | 1 | 2 |
| `Kernel/include/aerospatial_executor.h` | 2 | 0 | 2 |
| `Kernel/include/aerospatial_fusion.h` | 5 | 3 | 2 |
| `Kernel/include/aerospatial_h264.h` | 2 | 0 | 2 |
| `Kernel/include/aerospatial_memory.h` | 14 | 0 | 14 |
| `Kernel/include/aerospatial_native.h` | 8 | 4 | 4 |
| `Kernel/include/aerospatial_qos.h` | 5 | 0 | 5 |
| `Kernel/include/aerospatial_runtime.h` | 26 | 20 | 6 |
| `Kernel/include/aerospatial_tracking.h` | 4 | 0 | 4 |
| `Kernel/include/aerospatial_wire.h` | 0 | 0 | 0 |
| `Kernel/include/aerospatial_work_queue.h` | 3 | 0 | 3 |
| `README.md` | 77 | 4 | 73 |
| `Studio/graph.html` | 4 | 3 | 1 |
| `Studio/index.html` | 11 | 1 | 10 |

## Independently credited capability

A row earns its original category share only when its pristine named baseline passed, its unchanged detector caught the fresh fault, and the audit found no non-independent acceptance path for that row. Deduct a row once even when multiple reasons apply. The broader physical generalization is not given additional credit; it is judged separately, and the held-out failure is attached to the public-method row that already loses credit. This rating measures strength of the demonstrated evidence, not percentage of code implemented. It is a verified subset, not an estimate of field accuracy.

Fresh whole-card `audit-gate capability-score` at the audited SHA, with the exact rebuilt SDK: **100.00/100**, 69/69 rows, 18 historical faults red. Those historical faults are not counted as fresh detections.

| Category | Rows | Fresh red | Survived | Independently credited | Points | Each deduction |
| --- | ---: | ---: | ---: | ---: | ---: | --- |

| Runtime architecture | 11 | 8 | 3 | 6 | 8.1818/15 | `durable-host-example` (survived); `passive-pose-interchange` (dependent acceptance); `sealed-site-host-recording` (survived and dependent acceptance); `fused-data-provenance-fault` (survived); `isolated-installed-visual-sdk` (dependent acceptance) |
| Fusion and telemetry observations | 7 | 6 | 1 | 3 | 8.5714/20 | `telemetry-delay-and-faults` (dependent acceptance); `telemetry-innovation-mutation` (survived and dependent acceptance); `telemetry-clock-mutation` (dependent acceptance); `telemetry-order-mutation` (dependent acceptance) |
| Visual frontend and degradation | 14 | 10 | 4 | 7 | 10.0000/20 | `tracked-visual-suppression` (survived); `independent-public-method` (dependent acceptance); `consumer-video-without-exposure` (survived); `aerial-coded-motion-matrix` (dependent acceptance); `coded-fixture-provenance` (dependent acceptance); `loop-repetitive-appearance` (survived); `loop-permuted-geometry` (survived) |
| Backend optimization and loop closure | 10 | 6 | 4 | 5 | 7.5000/15 | `invalid-loop-rollback` (survived); `durable-loop-and-revocation` (survived); `fixed-origin-long-route-drift` (dependent acceptance); `loop-counterfeit-proof` (survived); `loop-retained-revocation` (survived) |
| Mapping and geospatial alignment | 12 | 10 | 2 | 7 | 8.7500/15 | `map-registration-holdout` (survived); `certified-low-parallax-ground-scale` (dependent acceptance); `surveyed-geodetic-site-controls` (dependent acceptance); `durable-metric-map-interchange` (survived and dependent acceptance); `bounded-durable-route-workload` (dependent acceptance) |
| Calibration and time offset | 8 | 4 | 4 | 3 | 3.7500/10 | `clock-excitation-mutation` (survived); `clock-confidence-mutation` (survived); `clock-discontinuity-mutation` (survived); `calibrated-row-scan` (dependent acceptance); `rolling-scan-direction-fault` (survived and dependent acceptance) |
| Robustness and graceful degradation | 7 | 5 | 2 | 5 | 3.5714/5 | `mount-staleness-mutation` (survived); `mount-uncertainty-mutation` (survived) |

Final: **69 rows, 49 red, 20 survived, 17 dependent, 36 independently credited.** Exact category fractions are summed before rounding.

Survivors: `clock-confidence-mutation`, `clock-discontinuity-mutation`, `clock-excitation-mutation`, `consumer-video-without-exposure`, `durable-host-example`, `durable-loop-and-revocation`, `durable-metric-map-interchange`, `fused-data-provenance-fault`, `invalid-loop-rollback`, `loop-counterfeit-proof`, `loop-permuted-geometry`, `loop-repetitive-appearance`, `loop-retained-revocation`, `map-registration-holdout`, `mount-staleness-mutation`, `mount-uncertainty-mutation`, `rolling-scan-direction-fault`, `sealed-site-host-recording`, `telemetry-innovation-mutation`, `tracked-visual-suppression`.

### Ten strongest reasons for the gap

1. Both real Room 2 holdouts fail their overall requirements, while the public-method score row runs unit methods rather than a new full archive. Medium loses most of the tracking frontier; Difficult never obtains a pose, even under the separate matched-pair diagnostic.
2. Publication rollback's original test fails inside the copied worker database, before live publication. With an independently staged trigger the fresh mutant leaves four committed pose writes after failure.
3. The signed-innovation fault lets a negative 10 km correction through and moves the estimate −4,969.63 m, although the detector still passes.
4. The sealed geodetic recorder detector does not stop East and North being swapped. A direct eastward test placed approximately 4.2391 m on the wrong axis.
5. The no-exposure consumer test stays green when relative-only vision emits a numeric metric translation. The independent synthetic projection reaches `relative-only` with no scale evidence.
6. The shipped C worker commits integer timestamps in the wrong supplied unit, and the published decimal-string claim fails in nested fields above JavaScript's safe integer range. The package also accepts a plausible but 10× incorrectly scaled depth plane. Detectability and caller scope are described in the SDK section.
7. The three added callback-clock witnesses demonstrate bias-induced zero lag, acceptance of a competing close peak, and false confidence exactly at the search limit, while the named checks remain green.
8. Wrong scene bounds, stale mount support and falsely narrow combined angular uncertainty survive their fresh tests; numeric witnesses are given above.
9. Wrong holdout partitioning, accepting feet as metric and lower-quality or same-source map proof effects survive unchanged detectors, with independent direct witnesses.
10. Card hashing protects literal gate rows. Appended rows temporarily fell outside it, tested workload boundaries changed after inscription, and some threshold prose changed after the initial freeze. Thus a perfect result on the printed card has a narrower meaning than a broadly independent field capability rating.

## Appendix: independent SDK consumer reproduction

Extract the actual hosted artifact's contained tar into a fresh
directory, then compile the following as `consumer.c` using only its
include directory and static client. The repo qualifier helper stages a
platform ELF closure without running its built-in consumer. That setup
helper uses Python outside the tested root. The standalone C consumer
runs without an installed system interpreter.

```sh
rootfs=$(mktemp -d)
tar -xzf "$ARCHIVE" -C "$rootfs"
mv "$rootfs/aerospatial-visual-sdk" "$rootfs/package"
mkdir "$rootfs/state"
cc -std=c11 -O2 -Wall -Wextra -Werror -I "$rootfs/package/include" consumer.c "$rootfs/package/lib/libaerospatial_visual.a" -lm -o "$rootfs/consumer"
python - "$rootfs" <<'PYCODE'
import runpy, sys
from pathlib import Path
root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(Path("Scripts/Distribution").resolve()))
scope = runpy.run_path("Scripts/Distribution/qualify-visual-sdk.py")
scope["isolated_libraries"](root, root/"package", root/"consumer")
PYCODE
env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin unshare --user --map-root-user --net chroot "$rootfs" /consumer /package
```

For the nested-clock precision check, replace the passive start
1000000000 ns with 9007199254740993 ns and the first passive receipt
1100000000 ns with 9007199354740993 ns, retaining a 50,000,000 ns
cadence. Compare the top-level string and nested JSON numeric values
using Node's JSON parser. This code uses the small-clock variant for the
other controls.

```c
#define _POSIX_C_SOURCE 200809L
#include "aerospatial_visual.h"
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

enum { W=256, H=192, P=W*H };
static unsigned char texture[P], packed[4+2048+5*P];
static unsigned char out[4*1024*1024];

static void fail(char const *s) { fputs(s, stderr); fputc('\n',stderr); exit(2); }

static int call(aero_visual *s, unsigned op, const void *buf, size_t bytes) {
    size_t got=0;
    int code=aero_visual_call(s,op,buf,bytes,out,sizeof(out)-1,&got,op==AERO_VISUAL_CONFIGURE?10000:1000);
    out[got]='\0';
    return code;
}
static void tell(const char *label, int code) {
    printf("%s status=%d body=%s\n",label,code,out);
}
static unsigned count(const char *key) {
    unsigned n=0; const char *scan=(const char *)out;
    while ((scan=strstr(scan,key))!=NULL) { n++; scan+=strlen(key); }
    return n;
}
static aero_visual *open_sdk(const char *pk, const char *stem) {
    char path[256]; aero_visual *s=NULL;
    snprintf(path,sizeof(path),"/state/%s.sqlite",stem);
    if (aero_visual_open(&s,pk,path)) fail("open failed");
    return s;
}
static size_t payload(const char *metadata, unsigned shift, unsigned plane, float d) {
    size_t length=strlen(metadata);
    for (unsigned i=0;i<4;i++) packed[i]=(unsigned char)(length>>(8*i));
    memcpy(packed+4,metadata,length);
    unsigned char *raw=packed+4+length;
    for (unsigned y=0;y<H;y++) for (unsigned x=0;x<W;x++) raw[y*W+x]=texture[y*W+(x+shift)%W];
    if (plane) {
        uint32_t bits;
        memcpy(&bits,&d,4);
        for (unsigned i=0;i<P;i++) for(unsigned b=0;b<4;b++) raw[P+4*i+b]=(unsigned char)(bits>>(8*b));
    }
    return 4+length+(plane?5:1)*P;
}

static const char config[]="{\"mode\":\"depth\",\"calibration\":\"independent-depth-fixture\",\"intrinsics\":[188,188,128,96],\"max_frames\":20,\"max_landmarks\":6000}";
static const char I[]="[[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]]";
static const char NED[]="[[0,1,0,0],[1,0,0,0],[0,0,-1,0],[0,0,0,1]]";
static const char reflection[]="[[1,0,0,0],[0,1,0,0],[0,0,-1,0],[0,0,0,1]]";

static void depth_case(const char *pkg, const char *tag, uint64_t begin, uint64_t dt, float depth) {
    aero_visual *s=open_sdk(pkg,tag);
    char meta[2048], label[192];
    if(call(s,AERO_VISUAL_CONFIGURE,config,strlen(config))) fail("depth configure");
    for(unsigned i=0;i<3;i++) {
        snprintf(meta,sizeof(meta),"{\"receipt_ns\":%llu,\"width\":%d,\"height\":%d}",(unsigned long long)(begin+i*dt),W,H);
        size_t len=payload(meta,2*i,1,depth);
        snprintf(label,sizeof(label),"%s_frame_%u",tag,i);
        tell(label,call(s,AERO_VISUAL_FRAME,packed,len));
    }
    snprintf(meta,sizeof(meta),"{\"receipt_ns\":%llu,\"width\":%d,\"height\":%d,\"frame_id\":\"NED\"}",(unsigned long long)(begin+3*dt),W,H);
    size_t len=payload(meta,6,1,depth);
    snprintf(label,sizeof(label),"%s_frame_label",tag);
    tell(label,call(s,AERO_VISUAL_FRAME,packed,len));
    snprintf(meta,sizeof(meta),"{\"receipt_ns\":%llu,\"width\":%d,\"height\":%d}",(unsigned long long)(begin+2*dt),W,H);
    len=payload(meta,4,1,depth);
    snprintf(label,sizeof(label),"%s_stale",tag);
    tell(label,call(s,AERO_VISUAL_FRAME,packed,len));
    int rc=call(s,AERO_VISUAL_MAP,NULL,0);
    printf("%s_map status=%d points=%u poses=%u metric=%d\n",tag,rc,count("\"id\":"),count("\"time\":"),strstr((const char *)out,"\"frame\":\"first-sensor-meters\"")!=NULL);
    aero_visual_close(s);
}

static void passive_case(const char *pkg) {
    aero_visual *s=open_sdk(pkg,"passive");
    char format[2048];
    snprintf(format,sizeof(format),
     "{\"mode\":\"passive\",\"calibration\":\"independent-passive\",\"intrinsics\":[188,188,128,96],\"max_frames\":20,\"max_landmarks\":6000,\"initial_time_ns\":1000000000,\"model\":{},\"mount\":{\"epoch\":0,\"body_from_mount\":%s,\"mount_from_camera\":%s,\"fixed\":true},\"world_from_camera\":%s}",I,I,I);
    tell("passive_config",call(s,AERO_VISUAL_CONFIGURE,format,strlen(format)));
    for(unsigned i=0;i<3;i++) {
        snprintf(format,sizeof(format),"{\"receipt_ns\":%llu,\"width\":%d,\"height\":%d}",(unsigned long long)(1100000000+50000000*i),W,H);
        size_t len=payload(format,2*i,0,0);
        char label[32];
        snprintf(label,sizeof(label),"passive_no_telemetry_%u",i);
        tell(label,call(s,AERO_VISUAL_FRAME,packed,len));
    }
    tell("passive_no_telemetry_map",call(s,AERO_VISUAL_MAP,NULL,0));
    aero_visual_close(s);
}

static void inertial_case(const char *pkg, const char *tag, const char *transform) {
    aero_visual *s=open_sdk(pkg,tag);
    char metadata[2048];
    snprintf(metadata,sizeof(metadata),"{\"mode\":\"depth-imu\",\"calibration\":\"independent-inertial\",\"intrinsics\":[188,188,128,96],\"max_frames\":20,\"max_landmarks\":6000,\"initial_body\":%s,\"initial_velocity\":[0,0,0],\"initial_bias\":[0,0,0,0,0,0]}",I);
    int opened=call(s,AERO_VISUAL_CONFIGURE,metadata,strlen(metadata));
    if(opened) { tell("inertial configure",opened); fail("inertial configure"); }
    snprintf(metadata,sizeof(metadata),"{\"receipt_ns\":1000100000,\"exposure_ns\":1000000000,\"uncertainty_ns\":10000,\"width\":%d,\"height\":%d,\"body_from_camera\":%s}",W,H,transform);
    size_t len=payload(metadata,0,1,2.5f);
    tell(tag,call(s,AERO_VISUAL_FRAME,packed,len));
    snprintf(metadata,sizeof(metadata),"{\"receipt_ns\":1050100000,\"exposure_ns\":1050000000,\"uncertainty_ns\":10000,\"width\":%d,\"height\":%d,\"body_from_camera\":%s}",W,H,transform);
    len=payload(metadata,2,1,2.5f);
    if (!strcmp(tag,"inertial_identity")) tell("inertial_missing_imu",call(s,AERO_VISUAL_FRAME,packed,len));
    snprintf(metadata,sizeof(metadata),"{\"receipt_ns\":1050100000,\"exposure_ns\":1050000000,\"uncertainty_ns\":10000,\"width\":%d,\"height\":%d,\"body_from_camera\":%s,\"imu_ns\":[1000000000,1025000000,1050000000],\"imu\":[[0,0,9.80665,0,0,0],[0,0,9.80665,0,0,0],[0,0,9.80665,0,0,0]]}",W,H,transform);
    len=payload(metadata,2,1,2.5f);
    char label[128];
    snprintf(label,sizeof(label),"%s_next",tag);
    tell(label,call(s,AERO_VISUAL_FRAME,packed,len));
    int rc=call(s,AERO_VISUAL_MAP,NULL,0);
    printf("%s_map status=%d trajectories=%u landmarks=%d\n",tag,rc,count(":[["),
           strstr((const char *)out,"\"landmarks\":{\"")!=NULL);
    aero_visual_close(s);
}

int main(int argc,char **argv) {
    if(argc!=2) fail("usage: independent /package");
    uint32_t p=37823781u;
    for(size_t i=0;i<P;i++) { p=p*UINT32_C(1664525)+UINT32_C(1013904223); texture[i]=(unsigned char)(p>>24); }
    aero_visual *s=open_sdk(argv[1],"badcal");
    char input[]="{\"mode\":\"depth\",\"intrinsics\":[188,188,128,96],\"max_frames\":20,\"max_landmarks\":5000}";
    tell("missing_calibration",call(s,AERO_VISUAL_CONFIGURE,input,strlen(input)));
    strcpy(input,"{\"mode\":\"x\"}");
    tell("malformed_config",call(s,AERO_VISUAL_CONFIGURE,input,strlen(input)));
    aero_visual_close(s);
    depth_case(argv[1],"depth_ns",UINT64_C(1000000000),50000000,2.5f);
    depth_case(argv[1],"depth_ms_numeric_wrong",1000,50,2.5f);
    depth_case(argv[1],"depth_plausible_10x_mislabeled",UINT64_C(1000000000),50000000,25.0f);
    passive_case(argv[1]);
    inertial_case(argv[1],"inertial_identity",I);
    inertial_case(argv[1],"inertial_proper_wrong_frame",NED);
    inertial_case(argv[1],"inertial_reflection",reflection);
    return 0;
}
```
