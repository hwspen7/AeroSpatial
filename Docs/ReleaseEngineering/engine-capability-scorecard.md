# Engine capability scorecard

This is the frozen, append-only acceptance contract. Each gate has one point of evidence within its category, and either earns it in full or earns zero. Category points equal the listed weight multiplied by accepted gates divided by all listed gates in that category. The total is the sum of the seven unrounded category scores. Every gate runs from the same source checkout; missing dependencies, timeout, unreadable output, skipped tests, and unexpected failures score zero. Engine acceptance requires every row to score 1. Numeric justification is in [thresholds](thresholds.md#passive-camera-and-fused-telemetry-observation-thresholds). The release and physical field registers remain distinct.

Run `audit-gate capability-score` from the root of the repository in its published regression environment. Each suite command is part of the baseline and runs the exact expected assertions with no skips. Mutation rows run the associated suite before and after one source change in an isolated temporary copy, and earn credit only when the baseline passes and the same assertions report a failure after the change. Test-loading errors and command failures without an assertion failure earn zero. There are initially 42 gates, of which 9 (21.43%) are independent source mutations.

## Runtime architecture (15)

| Gate | Command | Expected output |
| --- | --- | --- |
| installed-interface-identity | `audit-gate installed-import-identity` | exit 0; passed=true; run=1; skipped=0 |
| camera-service-contract | `audit-gate camera-service-boundaries` | exit 0; passed=true; run=44; skipped=0 |
| host-sensor-contract | `audit-gate sensor-mode-matrix` | exit 0; passed=true; run=8; skipped=0 |
| durable-host-example | `audit-gate external-host` | exit 0; passed=true; run=1; skipped=0 |
| required-suite-enforcement | `audit-gate focused-test-enforcement` | exit 0; passed=true; run=9; skipped=0 |
| independent-clock-ownership | `audit-gate strict-tests --expected-count 1 ToolkitTests.Transport.test_bus.BusEventTests.test_bad_clock_domain_and_order` | exit 0; passed=true; run=1; skipped=0 |
| passive-pose-interchange | `audit-gate strict-tests --expected-count 6 ToolkitTests.Observation.test_engine_output` | exit 0; passed=true; run=6; skipped=0 |
| sealed-site-host-recording | `audit-gate strict-tests --expected-count 6 ToolkitTests.EngineHost.test_site_recording` | exit 0; passed=true; run=6; skipped=0 |
| supported-platform-boundary | `audit-gate platform-boundary` | exit 0; passed=true; run=19; skipped=0 |
| fused-data-provenance-fault | `audit-gate capability-mutation platform-fused-as-raw` | exit 0; baseline_passed=true; mutant_red=true; failures>=1 |
| isolated-installed-visual-sdk | `audit-gate installed-visual-sdk` | exit 0; passed=true; run=1; skipped=0 |


## Fusion and telemetry observations (20)

| Gate | Command | Expected output |
| --- | --- | --- |
| telemetry-joint-observation | `audit-gate strict-tests --expected-count 1 ToolkitTests.Observation.test_consumer_observations.ConsumerObservationTests.test_telemetry_observations_affect_pose_and_uncertainty` | exit 0; passed=true; run=1; skipped=0 |
| telemetry-delay-and-faults | `audit-gate strict-tests --expected-count 1 ToolkitTests.Observation.test_consumer_observations.ConsumerObservationTests.test_telemetry_delay_stale_duplicate_corrupt_and_jump` | exit 0; passed=true; run=1; skipped=0 |
| telemetry-receipt-and-recovery | `audit-gate strict-tests --expected-count 1 ToolkitTests.Observation.test_consumer_observations.ConsumerObservationTests.test_generation_timeout_capacity_and_recovery` | exit 0; passed=true; run=1; skipped=0 |
| telemetry-innovation-mutation | `audit-gate capability-mutation telemetry-innovation` | exit 0; baseline_passed=true; mutant_red=true; failures>=1 |
| telemetry-clock-mutation | `audit-gate capability-mutation telemetry-clock` | exit 0; baseline_passed=true; mutant_red=true; failures>=1 |
| telemetry-order-mutation | `audit-gate capability-mutation telemetry-order` | exit 0; baseline_passed=true; mutant_red=true; failures>=1 |
| independent-raw-observations | `audit-gate strict-tests --expected-count 8 ToolkitTests.Observation.test_raw_measurements` | exit 0; passed=true; run=8; skipped=0 |


## Visual frontend and degradation (20)

| Gate | Command | Expected output |
| --- | --- | --- |
| tracked-visual-suppression | `audit-gate tracking-recovery` | exit 0; passed=true; run=8; skipped=0 |
| visual-weak-texture | `audit-gate strict-tests --expected-count 4 ToolkitTests.Mapping.test_photometric_tracking` | exit 0; passed=true; run=4; skipped=0 |
| visual-parser-bounds | `audit-gate strict-tests --expected-count 3 ToolkitTests.Algorithms.test_video_vision` | exit 0; passed=true; run=3; skipped=0 |
| independent-public-method | `audit-gate sequence-truth-method` | exit 0; passed=true; run=20; skipped=0 |
| consumer-video-without-exposure | `audit-gate strict-tests --expected-count 1 ToolkitTests.Observation.test_consumer_observations.ConsumerObservationTests.test_compressed_monocular_video_keeps_scale_and_exposure_unproven` | exit 0; passed=true; run=1; skipped=0 |
| camera-imu-input-quality | `audit-gate exposure-clock-contract` | exit 0; passed=true; run=20; skipped=0 |
| aerial-coded-motion-matrix | `audit-gate aerial-video-robustness` | exit 0; passed=true; run=13; skipped=0 |
| aerial-geometric-observability | `audit-gate strict-tests --expected-count 4 ToolkitTests.Observation.test_aerial_frontend` | exit 0; passed=true; run=4; skipped=0 |
| coded-fixture-provenance | `audit-gate strict-tests --expected-count 6 ToolkitTests.Observation.test_aerial_replay` | exit 0; passed=true; run=6; skipped=0 |
| visual-place-retrieval | `audit-gate strict-tests --expected-count 6 ToolkitTests.LoopClosure.test_place_recognition` | exit 0; passed=true; run=6; skipped=0 |
| public-revisit-truth-isolation | `audit-gate strict-tests --expected-count 3 ToolkitTests.LoopClosure.test_public_revisit_relevance` | exit 0; passed=true; run=3; skipped=0 |
| loop-repetitive-appearance | `audit-gate capability-mutation loop-repetitive-appearance` | exit 0; baseline_passed=true; mutant_red=true; failures>=1 |
| loop-permuted-geometry | `audit-gate capability-mutation loop-permuted-geometry` | exit 0; baseline_passed=true; mutant_red=true; failures>=1 |
| ordered-visual-worker-fault | `audit-gate capability-mutation worker-stale-receipt` | exit 0; baseline_passed=true; mutant_red=true; failures>=1 |

## Backend optimization and loop closure (15)

| Gate | Command | Expected output |
| --- | --- | --- |
| loop-reduces-residual | `audit-gate strict-tests --expected-count 1 ToolkitTests.Spatial.test_surface.RefinementTests.test_online_revisit_decreases_residual_and_rebuilds_landmarks` | exit 0; passed=true; run=1; skipped=0 |
| invalid-loop-rollback | `audit-gate strict-tests --expected-count 1 ToolkitTests.Spatial.test_surface.RefinementTests.test_sql_failure_rolls_back_and_no_false_loop_with_few_features` | exit 0; passed=true; run=1; skipped=0 |
| optimizer-error-isolation | `audit-gate strict-tests --expected-count 1 ToolkitTests.Spatial.test_surface.RefinementTests.test_optimizer_error_preserves_original_registration` | exit 0; passed=true; run=1; skipped=0 |
| loop-baseline-preservation | `audit-gate strict-tests --expected-count 1 ToolkitTests.Spatial.test_surface.RefinementTests.test_no_revisit_for_continuous_visibility_and_no_silent_truncation` | exit 0; passed=true; run=1; skipped=0 |
| optimizer-stale-results | `audit-gate strict-tests --expected-count 1 ToolkitTests.Spatial.test_surface.RefinementTests.test_worker_does_not_lock_writer_and_stale_revision_is_discarded` | exit 0; passed=true; run=1; skipped=0 |
| map-transaction-rollback | `audit-gate map-revision-rollback` | exit 0; passed=true; run=13; skipped=0 |
| durable-loop-and-revocation | `audit-gate strict-tests --expected-count 4 ToolkitTests.LoopClosure.test_global_loop` | exit 0; passed=true; run=4; skipped=0 |
| fixed-origin-long-route-drift | `audit-gate strict-tests --expected-count 1 ToolkitTests.LoopClosure.test_long_route_closure` | exit 0; passed=true; run=1; skipped=0 |
| loop-counterfeit-proof | `audit-gate capability-mutation loop-counterfeit-proof` | exit 0; baseline_passed=true; mutant_red=true; failures>=1 |
| loop-retained-revocation | `audit-gate capability-mutation loop-retained-revocation` | exit 0; baseline_passed=true; mutant_red=true; failures>=1 |

## Mapping and geospatial alignment (15)

| Gate | Command | Expected output |
| --- | --- | --- |
| surveyed-cross-rig-alignment | `audit-gate cross-rig-map` | exit 0; passed=true; run=5; skipped=0 |
| metric-map-closure | `audit-gate strict-tests --expected-count 1 ToolkitTests.Spatial.test_metric_map.MetricMapTests.test_noisy_closed_trajectory` | exit 0; passed=true; run=1; skipped=0 |
| map-catalog-ambiguity | `audit-gate strict-tests --expected-count 1 ToolkitTests.DeveloperContracts.test_submap_catalog.SubmapTests.test_two_independent_sessions_with_the_same_scene_never_choose_by_score` | exit 0; passed=true; run=1; skipped=0 |
| map-false-place-rejection | `audit-gate strict-tests --expected-count 1 ToolkitTests.Spatial.test_relocalization.RelocalizationTests.test_visual_similarity_alone_cannot_override_3d_geometry` | exit 0; passed=true; run=1; skipped=0 |
| map-capacity-and-archive-rejection | `audit-gate strict-tests --expected-count 2 ToolkitTests.Mapping.test_large_map_scale` | exit 0; passed=true; run=2; skipped=0 |
| map-registration-holdout | `audit-gate strict-tests --expected-count 1 ToolkitTests.DeveloperContracts.test_submap_alignment.SessionAlignmentTests.test_good_training_fit_does_not_overrule_failed_holdout` | exit 0; passed=true; run=1; skipped=0 |
| certified-low-parallax-ground-scale | `audit-gate strict-tests --expected-count 8 ToolkitTests.Observation.test_ground_scale` | exit 0; passed=true; run=8; skipped=0 |
| uncertified-plane-fault | `audit-gate capability-mutation ground-reference-certification` | exit 0; baseline_passed=true; mutant_red=true; failures>=1 |
| passive-and-embedded-closure-session | `audit-gate strict-tests --expected-count 4 ToolkitTests.LoopClosure.test_loop_session` | exit 0; passed=true; run=4; skipped=0 |
| surveyed-geodetic-site-controls | `audit-gate strict-tests --expected-count 7 ToolkitTests.Algorithms.test_site_geodesy` | exit 0; passed=true; run=7; skipped=0 |
| durable-metric-map-interchange | `audit-gate strict-tests --expected-count 6 ToolkitTests.LoopClosure.test_map_exchange` | exit 0; passed=true; run=6; skipped=0 |
| bounded-durable-route-workload | `audit-gate strict-tests --expected-count 3 ToolkitTests.Mapping.test_long_route_scale` | exit 0; passed=true; run=3; skipped=0 |


## Calibration and time offset (10)

| Gate | Command | Expected output |
| --- | --- | --- |
| clock-offset-and-jitter | `audit-gate strict-tests --expected-count 1 ToolkitTests.Observation.test_consumer_observations.ConsumerObservationTests.test_offset_fixed_drift_and_jitter` | exit 0; passed=true; run=1; skipped=0 |
| clock-step-and-ambiguity | `audit-gate strict-tests --expected-count 1 ToolkitTests.Observation.test_consumer_observations.ConsumerObservationTests.test_offset_step_flat_and_timeout` | exit 0; passed=true; run=1; skipped=0 |
| clock-excitation-mutation | `audit-gate capability-mutation clock-excitation` | exit 0; baseline_passed=true; mutant_red=true; failures>=1 |
| clock-confidence-mutation | `audit-gate capability-mutation clock-confidence` | exit 0; baseline_passed=true; mutant_red=true; failures>=1 |
| clock-discontinuity-mutation | `audit-gate capability-mutation clock-discontinuity` | exit 0; baseline_passed=true; mutant_red=true; failures>=1 |
| inertial-clock-compatibility | `audit-gate imu-clock-contract` | exit 0; passed=true; run=2; skipped=0 |
| calibrated-row-scan | `audit-gate strict-tests --expected-count 4 ToolkitTests.Observation.test_rolling_shutter` | exit 0; passed=true; run=4; skipped=0 |
| rolling-scan-direction-fault | `audit-gate capability-mutation rolling-scan-direction` | exit 0; baseline_passed=true; mutant_red=true; failures>=1 |

## Robustness and graceful degradation (5)

| Gate | Command | Expected output |
| --- | --- | --- |
| moving-extrinsic-solves-body-orientation | `audit-gate strict-tests --expected-count 1 ToolkitTests.Observation.test_consumer_observations.ConsumerObservationTests.test_moving_mount_changes_solved_body_heading` | exit 0; passed=true; run=1; skipped=0 |
| moving-extrinsic-gap-and-reconnect | `audit-gate strict-tests --expected-count 1 ToolkitTests.Observation.test_consumer_observations.ConsumerObservationTests.test_mount_delay_missing_stale_corrupt_and_epoch` | exit 0; passed=true; run=1; skipped=0 |
| mount-staleness-mutation | `audit-gate capability-mutation mount-staleness` | exit 0; baseline_passed=true; mutant_red=true; failures>=1 |
| mount-calibration-mutation | `audit-gate capability-mutation mount-calibration` | exit 0; baseline_passed=true; mutant_red=true; failures>=1 |
| mount-uncertainty-mutation | `audit-gate capability-mutation mount-uncertainty` | exit 0; baseline_passed=true; mutant_red=true; failures>=1 |
| bounded-work-on-deadline | `audit-gate scheduler-wall-deadline` | exit 0; passed=true; run=25; skipped=0 |
| rolling-residual-budget-fault | `audit-gate capability-mutation rolling-residual-budget` | exit 0; baseline_passed=true; mutant_red=true; failures>=1 |

## Fixed injected faults

| Mutation | Source change | Counterexample |
| --- | --- | --- |
| telemetry-innovation | Widen the scalar innovation gate indefinitely. | A finite but implausible location jump must leave the posterior unchanged. |
| telemetry-clock | Use the callback receipt as the effective observation timestamp. | Delayed position must be transported to the estimate time with delay uncertainty. |
| telemetry-order | Admit a duplicate observation of the same source epoch and sequence. | Duplicates must never reduce posterior variance. |
| clock-excitation | Remove the minimum motion excitation check. | A nearly flat signal must remain degraded with no credible offset. |
| clock-confidence | Omit the separated-alternative likelihood rejection. | Repeated motion with separated offset aliases must remain degraded. |
| clock-discontinuity | Remove the continuity check between two trusted windows. | A one-period or greater step must cause a degraded report before reconvergence. |
| mount-staleness | Permit an interpolation bracket that exceeds its age envelope. | Expired angles must never yield a calibrated moving extrinsic. |
| mount-calibration | Replace the calibrated mount transform with identity. | A known camera rotation caused only by the mount must recover the same body orientation. |
| mount-uncertainty | Omit the propagated angle uncertainty limit. | Delayed high-rate motion must trigger explicit extrinsic degradation. |

Only additional gates may be appended. Do not replace an existing command, widen an expected output or threshold, or change category weights.



## Aerial acceptance additions

The frozen rows and seven category weights above remain unchanged. The
added replay command requires all thirteen cases. The published errors
are measured against independent pose truth; encoded observations use
unit-baseline position diagnostics, while the surveyed ground route has
separate metric displacement acceptance. In new source-fault checks,
remove the surveyed-plane certification, remove the reverse scan sign,
or discard the rolling-shutter residual cap. Each corresponding named
negative assertion must fail rather than skip.


## Reversible loop additions

Earlier commands and weights remain unchanged. The causal long-route
gate compares the same independent metric odometry with and without
admitted closures in one fixed start gauge. Embedded recognition,
trajectory and map recomputation, durable evidence, reference isolation
and fault behavior each have an exact verification command. Source
faults remove the repetitive-image guard, replace epipolar residuals
with zeros, admit a counterfeit metric proof, or retain a revoked edge.
Only an explicit failure of the targeted negative assertion earns
mutation credit.

## Surveyed site, host interchange and durable route additions

Earlier gates and their category weights are unchanged. The new focused
gates exercise independent survey controls, map interchange, callback and
pose clock distinctions, raw physical observation models, capture manifests,
and recorded-map service boundaries. The score's route fixture is bounded
and deterministic; the separately pinned public recorded motion is measured
by the full long-route qualification and is reported separately from physical
flight and real-scene reconstruction claims.


## Verified platform boundary addition

The platform contract reruns the actual consumer callback, raw-input,
exposure, gimbal, and degradation probes. Its source fault disables the
closed claim matrix comparison: a documentation row relabeling fused
position as raw GNSS must cause the named mismatch assertion to fail.


## Distributed online visual SDK addition

The Linux x86-64 acceptance builds the SDK package (or uses the
same-source CI package named by `AEROSPATIAL_VISUAL_SDK_BUNDLE`), then
compiles a C host against only the extracted SDK header and client library.
The host sends images, reads poses and maps, and exercises stale, damaged,
nonfinite, capacity, timeout and disconnect controls within a networkless
empty root that has no system Python. Removal of the receipt-boundary test
must change the distinct stale-frame assertion to red. This is an online
software workload, not a test of physical flight accuracy or another OS.
