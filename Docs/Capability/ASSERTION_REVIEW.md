# Capability assertion review

This register states what makes each frozen gate discriminate between correct
behavior and an incorrect result. Exact executed statuses, controlled mutation
output, and the source SHA are recorded in the [acceptance log](../../status.md).
A passing method fixture does not certify its independent physical or public
trajectory counterpart. No test command or expected result was weakened.

## Runtime architecture

| Gate | Decision checked |
| --- | --- |
| installed-interface-identity | Installed wheel import identity and stable package origins, not a source-path import. |
| camera-service-contract | Required persisted session, service boundaries, and recovery assertions; a superficial service response cannot satisfy the suite. |
| host-sensor-contract | Supported sensor combinations run; missing, conflicting, and unused sensors are rejected. |
| durable-host-example | External installed host produces an observable pose/map and exercises teardown and restart. |
| required-suite-enforcement | Empty discovery, missing dependency, skip, count drift, and real failure produce nonzero status. |
| independent-clock-ownership | Rejects the wrong clock domain and incorrect sample order. |
| passive-pose-interchange | Checks confidence, covariance, time-domain separation, and nonadvancement after rejected input. |
| sealed-site-host-recording | Replays a sealed encoded capture; undefined datum or raw profile must not publish. |
| supported-platform-boundary | Closed adapter matrix plus executable substitution and degradation probes; no physical qualifier is credited. |
| fused-data-provenance-fault | Turning off the matrix comparison incorrectly accepts a fused GPS row relabelled as raw. |
| isolated-installed-visual-sdk | A relocated archive runs behind a C client in a root with no system Python; metric pose, map, relocalization, joint solve and measured latency must pass. |

## Fusion and telemetry observations

| Gate | Decision checked |
| --- | --- |
| telemetry-joint-observation | Checks posterior state and covariance change due to admitted delayed measurements. |
| telemetry-delay-and-faults | Contrasts estimated and delayed observation time; rejects stale, duplicated, corrupt, and jumped values. |
| telemetry-receipt-and-recovery | Tests timeout, capacity, and reconnect generation isolation with recovery. |
| telemetry-innovation-mutation | Accepting an implausible finite jump corrupts the asserted posterior. |
| telemetry-clock-mutation | Using arrival time instead of effective time changes the delayed update. |
| telemetry-order-mutation | Replaying the same observation wrongly changes the posterior. |
| independent-raw-observations | Analytic truth quantifies the contribution of each calibrated raw channel; bad models and overlapping fused evidence are refused. |

## Visual frontend and degradation

| Gate | Decision checked |
| --- | --- |
| tracked-visual-suppression | Loss and reacquisition are distinguished from valid publication; ambiguity and stale results are rejected. |
| visual-weak-texture | Asserts photometric tracking quality and failure behavior against independent fixture geometry. |
| visual-parser-bounds | Rejects malformed or oversized inputs rather than interpreting them as valid frames. |
| independent-public-method | Checks cold-start independence, absent/invalid truth, and fixed-gauge scoring; the raw archive rerun is separate. |
| consumer-video-without-exposure | Compressed monocular callback data cannot produce verified exposure or unjustified metric displacement. |
| camera-imu-input-quality | Calibrated enrollment accepts admissible pairs and rejects timing, provenance, replay, reconnect, and jitter faults. |
| aerial-coded-motion-matrix | Real encoder alters acquisition data; asserts motion errors and accepted pairs against independent fixture poses. |
| aerial-geometric-observability | Checks frustum support, geometric degeneracy, alias rejection, and bounded optical output. |
| coded-fixture-provenance | Checks sequence frontiers, archive digest, coded recorder and clock labels; no complete Easy accuracy claim. |
| visual-place-retrieval | Positive revisits need disjoint geometric support; repetitive roofs, water, and farmland are negatives. |
| public-revisit-truth-isolation | Independent pose labels never enter the retrieval/verification stage; ambiguous and absent truth stay unscored. |
| loop-repetitive-appearance | Dropping the repetitive-image guard produces false acceptance in deliberately repetitive scenes. |
| loop-permuted-geometry | Zero residual on disordered holdout geometry produces a false loop. |
| ordered-visual-worker-fault | Removing the worker receipt frontier admits or misclassifies a stale frame rather than preserving the exact accepted state. |

## Backend optimization and loop closure

| Gate | Decision checked |
| --- | --- |
| loop-reduces-residual | Requires improved residual and rebuilt landmarks, not just an optimizer return code. |
| invalid-loop-rollback | SQL failure preserves the prior commit; insufficient features cannot produce a loop. |
| optimizer-error-isolation | An explicit failing optimizer cannot mutate registered state. |
| loop-baseline-preservation | Continuous visibility cannot masquerade as a revisit; capacity cannot silently truncate. |
| optimizer-stale-results | Optimization cannot block the writer or publish from an out-of-date snapshot. |
| map-transaction-rollback | Exercises real durable state after interrupted, conflicting, and invalid map operations. |
| durable-loop-and-revocation | Requires published trajectory/map change and exact selective reversal after process reopen. |
| fixed-origin-long-route-drift | Compares the same route with and without verified closures in a fixed gauge under the frozen drift bounds. |
| loop-counterfeit-proof | Forcing a forged metric approval would create a prohibited durable edge. |
| loop-retained-revocation | An active revoked edge prevents the prior trajectory/map from being restored. |

## Mapping and geospatial alignment

| Gate | Decision checked |
| --- | --- |
| surveyed-cross-rig-alignment | Different calibrated rigs must recover held-out survey points and refuse ambiguous or corrupted evidence. |
| metric-map-closure | A noisy closed trajectory must fit known metric points and its fixed-gauge path. |
| map-catalog-ambiguity | Two legitimately matching candidates cannot be arbitrarily resolved by a score. |
| map-false-place-rejection | Appearance alone cannot override incompatible independent three-dimensional evidence. |
| map-capacity-and-archive-rejection | Verifies bounded fixture scale and refuses damaged or mismatched sources without a fabricated pass. |
| map-registration-holdout | A strong fitted transform with contradictory withheld controls must be rejected. |
| certified-low-parallax-ground-scale | Requires independent plane/height/extrinsic support; degenerate or unobservable motion cannot be labeled metres. |
| uncertified-plane-fault | Removing certified ground evidence admits a forbidden metric result. |
| passive-and-embedded-closure-session | Accepted proof can reach durable mapping; invalidated or uncommitted evidence cannot. |
| surveyed-geodetic-site-controls | Known independent ENU controls and round trip distinguish axis/datum mistakes; holdout and bad-input refusals are explicit. |
| durable-metric-map-interchange | Export and reopen preserve a durable revision and strict datum, capacity, and integrity contracts. |
| bounded-durable-route-workload | Independent fresh-process measurements enforce commit, reopen, merge, and peak RSS limits and retain landmark identities. |

## Calibration and time offset

| Gate | Decision checked |
| --- | --- |
| clock-offset-and-jitter | Compares known fixed and drifting shifts against uncertainty and injected jitter. |
| clock-step-and-ambiguity | Controlled discontinuity or ambiguous excitation causes explicit confidence loss before reconvergence. |
| clock-excitation-mutation | Removing the motion floor fabricates confidence on a nearly flat signal. |
| clock-confidence-mutation | Removing separated-alternative rejection fabricates confidence on repetitive motion. |
| clock-discontinuity-mutation | Removing continuity rejection hides an injected offset step. |
| inertial-clock-compatibility | Cross-clock offset/drift is applied before commit; forged holdouts and recycled camera clock are refused. |
| calibrated-row-scan | Projected fixture geometry quantifies both scan signs and unsupported timing or motion. |
| rolling-scan-direction-fault | Using one correction sign for both row directions worsens the reverse scan result. |

## Robustness and graceful degradation

| Gate | Decision checked |
| --- | --- |
| moving-extrinsic-solves-body-orientation | Known camera motion induced only by a mount must recover unchanged body heading. |
| moving-extrinsic-gap-and-reconnect | Missing, stale, corrupt, or wrong-generation mount evidence is rejected with distinct behavior. |
| mount-staleness-mutation | Using an expired interpolation bracket produces a falsely admitted transform. |
| mount-calibration-mutation | Identity extrinsics no longer recover the same body orientation. |
| mount-uncertainty-mutation | Allowing excess uncertainty falsely promotes a fast delayed mount observation. |
| bounded-work-on-deadline | Hard timeout and process/resource isolation require suppression, teardown, and successful fresh work. |
| rolling-residual-budget-fault | Ignoring the calibrated optical residual limit emits a result that must be refused. |

## Threshold chronology

An ancestry check is stronger than comparing author timestamps, which may
be changed by local clocks or duplicated by transport. Each threshold
checkpoint below changes `Docs/ReleaseEngineering/thresholds.md` and is a
strict ancestor of the associated implementation checkpoint. These
are evidence identifiers, not instructions to change history.

| Numeric contract used by the gates | Threshold checkpoint | Implementation checkpoint |
| --- | --- | --- |
| Surveyed cross-rig evidence and holdout admission | `f83013a` | `caf8225` |
| Calibrated tracking loss and independent recovery | `fd53006` | `596789e` |
| Fused telemetry covariance, age, innovation, and callback delay | `6678d55` | `05f212e` |
| Callback offset, excitation, ambiguity, and continuity | `6678d55` | `3d51ef9` |
| Callback alignment report epoch during slow drift | `c344594` | `3821551` |
| Moving mount noise, delay, age, and interpolation limits | `6678d55` | `65c2504` |
| Aerial admission and distributed visual support | `e0d5b6d` | `ae7b53f` |
| Compression replay, ground-plane observability, and shutter readout | `bd5310d` | `40b409f`, `728f57e`, `afde2b7` |
| Essential cheirality horizon | `e4f1203` | `dd8d15b` |
| Traceable appearance retrieval and geometric verification | `ea15a22` | `fc59f13` |
| Independent periodic image peak discrimination | `958b5f4` | `c572f46` |
| Atomic graph acceptance and rollback | `ea15a22` | `946114c` |
| Sparse graph conditioning | `f037b13` | `af281ee` |
| Long-route drift and fixed-gauge public revisit relevance | `3599be1` | `ab76802` |
| Surveyed site controls and transform fit | `55a54f6` | `0e58582` |
| Calibrated optional physical measurements | `6bf9129` | `6b94973` |
| Passive pose and metric map exchange, including identifier capacity | `e9d6b98` | `218a439` |
| Site replay admission | `3b68448` | `82c653d` |
| Durable route phase ceilings, overlap, and indexed cell envelope | `2a5362f` | `c061c82` |
| Existing independent trajectory limits, before the new Medium adapter/recovery | `6ddf5c0` | `6193488` |
| Installed C visual package's latency, wall, and input budget | `9aaab2c` | `1287cc5` |
| Existing one-second map cadence applied to the installed inertial route | `a387078` | `5c1cc59` |

The old independent-public-method gate retained the original limits. The
historical initial public sequence qualification `0c45afa` contains both
its first written acceptance thresholds and its harness; a distinct earlier
threshold commit for that original harness is not evidenced. Its executable
method status and chronology status are separate. A new benchmark
qualification must predeclare any new numbers before implementation, not
retroactively edit or re-date this commit.

Package identity, test discovery, device-feature declarations, lifecycle
rollback, timestamp field semantics, and wrong-clock-/invalid-input
rejection assertions reuse their existing interface contracts. They do not
introduce new numeric acceptance limits in this review. Fault rows reuse the
same thresholds and assertion as their unmutated execution.

## Separate evidence which remains open

These diagnostic and physical results are outside the weighted software
card. They remain explicit; a clean software score does not upgrade them.

| Evidence | State | Reason | Real flight required |
| --- | ---: | --- | --- |
| Original EuRoC Easy full raw optical frontier | 0 | The final 17 original exposures have no published independent Vicon measurements. Only the 2,895 covered exposures were accepted. | No; requires missing independent truth from the original capture, not a substitute flight. |
| Original Easy strict revisit relevance | 0 | The required reference definition labels no eligible positive return; accepted projective overlaps do not supply an admissible metric edge. | No; diagnostics need a capture with independently labelled positive and hard negative revisits. |
| Original Easy heavily compressed translation | 0 | Accepted pairs lacked full coverage and the relative translation tail exceeded its fixed bound; absent reference samples were retained. | No; archived camera data is sufficient to continue software diagnosis. |
| Original Easy recorded splice diagnostic | 0 | The injected revisit contains valid matches but the full sequence retains false projective overlaps and unresolved truth. | No; the synthetic perturbation and archive already reproduce the failure. |
| Original public-method chronology | 0 | First legacy harness and threshold text share a commit; history was preserved. | No; the historical ordering cannot be retroactively established. |
| DJI physical capture and trajectory accuracy | 0 | No signed device capture with synchronized independent optical or RTK reference. | Yes for flight accuracy; stationary reconnect is a separate bench test. |
| DJI stationary video reconnect | 0 | Three witnessed transport interruptions on supported hardware are absent. | No; stationary bench. |
| Fixed camera attitude | 0 | No independent synchronized physical angle reference. | No; stationary bench. |
| AirPods orientation and reconnect | 0 | No independent angle reference, true reconnect record, or blinded listening outcomes. | No; bench. |
| iPhone endurance | 0 | No exact-device independent clock, long-run resource, and durable restart records. | No; bench. |
| Physical acceleration and pressure | 0 | No signed NVIDIA/Apple target-placement, thermal, power, or authorized memory-pressure records. | No; bench. |
| Strict NPU allocator | 0 | No real device driver reporting and enforcing an independently readable hard allocator cap. | No; bench. |
| Physical power loss | 0 | Process-kill rehearsals are available; independent evidence of actual power interruption and reattachment is absent. | No; controlled disposable test disk. |
| Minimum-device thermal limits | 0 | Hosted workload replay supplies no measurements from the physical target's power and thermal instruments. | No; controlled target-device bench. |
| Public release, distributed language interoperability, and signing | 0 | Existing hosted bundles do not supply public, approved signed download URLs or publisher receipts. | No; public artifacts and signing are release evidence. |
| Visual companion on Windows, macOS, and iPhone | 0 | This companion archive and C transport qualification target Linux x86-64. The base SDK support register is unchanged. | No; platform-specific packaging and execution are needed. |

The [private consumer capture runbook](../DeviceAcceptance/consumer-capture.md)
and [independent device procedures](../DeviceAcceptance/physical-acceptance-runbook.md)
list raw inputs and exact commands. The [release audit](../Reports/project-gap-audit.md#final-re-audit)
retains the publication and signing workflow. Do not request a new flight
to replace an absent original EuRoC reference.
