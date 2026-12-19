# Design decisions

## Architecture support contract

**Problem.** A source build, simulation, or hosted runner label alone cannot prove that a packaged SDK is usable on that platform. Third-party hosts need to know which packages have executable evidence.

**Options.** Declare the platforms supported by the compiler and add targets as requests arrive; or list exact platform and architecture pairs from packages with two-generation native runtime reports bound to the same archive and manifest digests.

**Decision.** Require the evidence-bound allowlist. Every unlisted pair is unsupported. Existing filenames, manifest fields, and release check remain available; the support check adds a required evidence guard. Scope OS versions and optional bindings separately. A metadata deployment minimum proves the linker floor, while a native runtime report proves only the tested OS.

**Tradeoff.** The unselected compiler-based model would offer preview targets sooner but silently expand the commitment to unbuilt packages and untested runtimes. The selected model requires an actual hosted log and artifact pair to add a target.

**Verification.** Rebuild both SDK generations in the three existing hosted package lanes. Match platform manifests, archive bytes, and runtime report for each lane; refuse missing, extra, duplicate, mismatched and failing entries. A public matrix repeats checks on the downloaded bytes.

## Bounded temporal reordering

- Sort by mapped event time inside the existing fixed-capacity per-port vector. This keeps nearest/bracket/causal behavior and one memory budget; insertion costs at most the configured 64 records. A global closure uses the largest opted-in period, trading bounded additional event-time latency for comparability across rates.
- Add separate per-stream heaps and explicitly flush per-stream watermarks before matching. Heaps improve insertion for larger unbounded queues, but introduce duplicate buffers and independent flush/reset semantics and require a watermark per adapter. At 64 entries the additional state and memory would outweigh the simpler vector's insertion cost.

Choose the first. The existing join memory and global record-capacity contract remains. No allocation beyond the pre-reserved records is needed.

### Invariants

For active reordering, the host supplies its monotonically non-decreasing mapped event-time frontier after polling sources; the closed watermark is `max(0, frontier - max(port periods))`. Do not call this a wall-time SLA when the frontier stops advancing. The additional closed-event-time lag is exactly the largest period, plus the existing alignment window for anchor release. Strict mode with no opted-in ports is unchanged, including its original direct closed-watermark meaning. Reject mapped event times at or before closure, and reject samples more than their own port period behind that port's highest admitted mapped time; future samples are neither matched prematurely nor used as interpolation endpoints beyond closure.

A sample already seen and still retained in the open reorder set is a duplicate (same stream sequence and timestamps). A sample on the closed side without an exact retained record is late. Conflicting order across sequence, source clock and mapped clock is a regression, even inside a window; late and duplicate diagnostics have separate per-stream and aggregate counters. Pre-existing gap validations apply unchanged. No out-of-order admission may overwrite a queued sample or advance maxima on a failed insertion. Test valid permutations, deadline equality and adjacent swap, duplicate versus conflict versus too late, independently configured ports, strict legacy, unequal periods and monotonic closure, capacity pressure and cleanup.

## Cross-calibration map interoperability

**Problem.** Imported metric maps may come from different calibrated rigs, while a calibration identifier alone does not prove that coordinates or descriptors are interchangeable.

**Options.** Allow candidate matching by calibration family or an operator-supplied rigid matrix; or allow only explicitly selected session pairs with a host-pinned independent survey, compatible coordinate and descriptor semantics, and separately validated geometric overlap. Family matching simplifies discovery but authorizes unrelated sessions and cannot detect honest-but-wrong registration; a naked matrix cannot establish accuracy. A directed independent proof requires more acquisition effort and must be renewed after either map changes.

**Decision.** Keep legacy APIs and same-calibration behavior unchanged. Use an additive, directed evidence contract with calibrated XYZ in meters, right-handed axes, matching descriptor semantics, exact source and target session/frame/calibration identities and checksummed snapshots. A trusted host pins the digest of independent survey evidence; the engine verifies its binding and arithmetic, not the identity of the survey operator. Fit the rigid transform using disjoint survey controls and verify independent holdout before comparing it against a separately derived map transform. Accept a pose only in the named target frame; never silently search other foreign rigs. The atomic merge retains the trusted evidence digest and preserves the target geometry/calibration.

**Verification.** Test persisted two-rig maps for alignment, targeted retrieval, durable merged geometry and legacy non-opt-in behavior; verify that calibration, handedness, descriptor, stale-snapshot, alias, geometric and held-out survey failures cause no catalog mutation.
## Explicit calibrated tracking recovery

- **Problem:** An unreadable or miscalibrated packet is not spatial tracking
  loss. A fresh valid packet may establish that visual geometry is lost, and
  a stale anchor cannot bridge prolonged occlusion reliably.
- **Alternatives:** (1) Retry the old anchor indefinitely; this preserves
  convenience but cannot bridge a scene discontinuity or guarantee a truthful
  pose. (2) Restart from a supplied pose on every outage; this trusts the
  producer to pick a pose and silently loses the prior coordinate contract.
  (3) Latch visual loss and validate an independent map-based bootstrap.
- **Decision:** Use (3). Keep the previous committed anchor as history but
  publish no live pose while lost. Explicit reacquisition locates fresh
  calibrated images against a pinned catalog and requires a fresh inertial
  solve to agree with the map before atomically committing the replacement.
  Only the host can nominate a surveyed gravity-aligned catalog frame.
  Unrelated or ambiguous map frames, contradictory estimates, malformed input,
  timeouts and failed writes cannot commit a recovery. There is no pose output
  during admission. The existing reset remains an explicit separate segment;
  existing uninterrupted request and checkpoint formats remain readable.
- **Verification:** `audit-gate tracking-recovery` runs real image tracking,
  occlusion, registration, post-recovery VIO and checkpoint reopen. It also
  covers excluded target frame, map ambiguity, malformed packets, lost-state
  suppression, deadlines and rejected storage writes.
## Camera pose sensor combinations

**Problem.** The offline replay and incremental worker expose different
camera routes. A caller could mistake a monocular relative direction for
meter-valued translation or assume that adding inertial samples enables
an unimplemented monocular fusion path.

**Alternatives.** Infer the output and scale entirely from present arrays,
using the legacy relative fallback for every caller; or expose an explicit
per-route capability registry and let a caller pin its intended combination.
Pure inference is easy for old recordings but cannot distinguish incidental
inertial fields from a request for actual fusion.

**Decision.** Use one queryable registry for the camera replay and incremental
pose routes. Only monocular without IMU supports relative replay; calibrated
stereo with synchronized IMU and aligned depth with synchronized IMU support
metric replay and incremental poses. The remaining combinations return an
explicit unsupported-mode error. A caller can pin a mode before opening its
source. This is a pose-route contract and does not make claims about
standalone depth generation or point-cloud mapping. Unpinned replay keeps
the legacy monocular fallback, reports if it ignored inertial fields, and
scales no translation to meters.

**Tradeoff.** Explicit callers have one more setting but cannot get a
different algorithm or scale silently. The contract does not add unverified
estimation methods or change calibration, geometry or timing thresholds.

**Verification.** Run `audit-gate sensor-mode-matrix` against real decoding,
stereo/depth/inertial consumers, and all six declared combinations in both
routes. Reject incomplete or conflicting inputs and a mismatched batch
before it can replace an accepted anchor. Verify legacy metric and
relative behavior, and query the capabilities without the mapping extra.

Hosts can query the JSON table without installing geometry extras:

```sh
aerospatial sensor-modes
```

Use the exact `name` from the table to pin an implementation, for example:

```sh
python -m aerospatial_tools.camera_replay capture.asluma camera.npz scene --sensor-mode stereo-imu
python -m aerospatial_tools.camera_stream initial.npz inbox --sensor-mode depth-imu
```

In Python, query `aerospatial_tools.Validation.sensor_modes.sensor_capabilities()`.
The table lists the required `mapping` extra for supported routes; route
support does not confer physical verification or waive input calibration.
The incremental worker requires actual timed IMU samples in each batch,
even though its initial file contains only the estimator anchor and IMU
initialization. A mode change requires a new worker with the new declared
combination. Explicit mode errors have stable `unknown-sensor-mode`,
`unsupported-sensor-mode`, or `sensor-mode-input-mismatch` codes; a failed
batch emits no pose and the original anchor remains available for retry.
Only meter-valued products carry `position_unit: "meters"`.

## Host-authorized private data lifecycle

The host must decide who can read, persist, share or back up observations.
Filesystem permissions alone cannot express purpose or distinguish backup
from sharing; embedding secrets and permission state in engine storage
would make revocation and recovery depend on the same files being protected.
Choose host callbacks for authorization, active/read key lookup and durable
auditing at the action boundary. Use the existing AES-256-GCM implementation,
with authenticated subject binding and host-controlled retired key recovery.
The host owns identity, keys and policy clocks; the engine owns file atomicity,
encryption, and non-bypassable admission within this interface. Planned
verification denies every action before sensitive I/O, tests restart/rotation,
key loss, tampering and output races, and keeps existing unhosted APIs compatible.

App recording injects its host policy into the recorder and rechecks
authorization before every queue admission. The recording UI gates both
the source read and share preparation before invoking the privacy reducer.
The default app never grants backup; existing complete file protection and
backup exclusion remain mandatory. App logging does not include paths,
location, payloads or keys. App storage relies on iOS-managed data-protection
keys; it does not extract those keys or reuse them for external packages.
An embedding host uses the encrypted storage boundary with its own key
service and durable audit, and serializes changes across store instances.
Approve encrypted sharing separately from backup. An approved backup can
be restored only with a matching subject and resolvable key, and cannot
overwrite a live record. Legacy portable formats remain available outside
the opt-in encrypted host interface.

## Capture and export governance inventory

**Problem.** A blanket denial of live video contradicts the optional DJI
callback, and a prose-only inventory can miss newly added sources or exports.
Consider manual prose review (cheap but drifts), generated API documentation
(queue-friendly but cannot describe consent), or a checked source inventory
plus explicit human-reviewed flow contracts. Choose the latter: new or changed
capture/export entrypoints require review; key platform behavior is checked
against source and authentic transport permissions are documented separately.
Verify with unregistered-entry and stale-document negative controls. There are
no numerical defaults or hardware claims.

## Host-declared regional policy boundary

**Problem.** Jurisdiction and disclosure purposes are business decisions the
engine cannot infer. Consider hard-coding country laws (requires legal
maintenance and implies coverage), global on/off (cannot separate collection
from onward disclosure), or an exact host-owned region/action/data matrix with
mandatory decision telemetry. Choose the matrix. Unknown or absent region and
unlisted operations deny; no default permissive rule. A configured hook runs
before I/O, and an unavailable audit sink denies. Compatible standalone local
APIs remain available without a configured deployment; calling them is not an
authorized regional deployment. Verify two different host policy profiles,
unknown and missing entries, audit sink failure, and filesystem non-effects.
No numerical thresholds are introduced.


An application host may inject its session authorization and auditing policy
into AppModel. Preview requires local read permission; confirmation separately
checks read, backup, source retirement and destination write grants before any
copy or removal; restore checks authorization before reading the backup folder
and creating a recovered session. The built-in interactive app policy grants
backup only through confirmed retention. Generic recorder policy denies backup
by default. A folder read grant authorizes reading the verified backups within
that folder; host apps must use folder-level isolation where subjects differ.

## Reproducible dependency lane

Supported CI lanes install the universal marker-aware runtime lock rather
than resolving dependency ranges from package metadata. The Linux CUDA
simulator uses its combined, separately admission-checked lock. Broad
metadata requirements remain for downstream compatibility; reproducible
source builds use the lock, disable build isolation and dependency
resolution for the project, and archive selected wheel component hashes.
Every external action in both write-capable SDK workflows is fixed to an
audited upstream commit, with the upstream reference in the review register.
Build toolchain and runner provenance remain tracked independently from
Python distribution resolution; the Playwright wheel pins its browser revision.

## Independent private pose-network qualification

**Problem.** Three processes on one loopback stack establish datagram and
request behavior, but cannot establish routing behavior across independent
network stacks. The original replay and monotonic policy must remain intact.

**Alternatives.** Keep loopback alone, or use two independently provisioned
real hosts, or use two connected Linux network namespaces. Loopback lacks a
link boundary; separately managed hosts require consent, clock calibration
and a lab link. Use namespaces for reproducible software qualification, and
retain the loopback smoke case for portable developer checks. The two
namespaces expose no default route to the outside network. They share the
runner clock, so this does not cover independent hardware clocks.

**Verification.** Bind the producer and relay to the two ends of a private
virtual link, report distinct kernel namespace identities and nonloopback
endpoint addresses, replay the same pinned capture in order, and require
the same loss, latency, disconnect, corruption and stale-sample controls.
Same-namespace inputs, invalid routing, and absent host privileges fail closed.

## Ordered desktop workload commit lane

Hosted diagnostics isolated a serial bottleneck: one synchronous write can
stall the following estimation and decode, so queue age grows even though each
estimate finishes below one frame period. Keep the same SQLite WAL and FULL
synchronous contract. Moving to relaxed synchronization or recording estimates
before the commit would falsely improve the trace. A writer per frame would
compete for the same SQLite transaction lock and desynchronize record order.

Use one owned writer and a bounded queue. Drain immediately when idle; if
additional estimates arrive while a transaction is already in progress, commit
the pending ordered rows in one FULL transaction. There is no batching timer.
Only the successfully committed rows have completion observations, each timestamped
after the transaction returns. A write failure invalidates the qualification;
read-only reopen still reconciles the row count. Verify ordered real SQLite
commit, bounded backlog, atomic rollback, end-to-end deadlines, and that actual
late commits still fail the existing gate. Storage stalls themselves remain
observable and are not exempted.

## Fused consumer telemetry and passive camera observations

**Problem.** The consumer capture path has a monocular compressed stream and
flight-controller estimates with arrival clocks. The existing stereo/IMU
solver accepts instrumented exposures and inertial data. Reusing callback
time as exposure or manufacturing inertial measurements would break that
contract; replacing the raw-sensor API would break existing hosts.

**Alternatives.** Keep telemetry only as displayed metadata; add correlated
coordinates as independent raw sensor factors to the stereo/IMU backend; or
expose a separate device-neutral, bounded estimator that consumes calibrated
visual constraints and typed fused observations on a common host clock.
Select the last approach. Display-only metadata cannot improve estimates.
Raw-factor reuse would overcount one source and confound missing-exposure
inputs. The selected adapter needs explicit covariance, an epoch and ordered
sequence, delay modelling, local coordinate conventions, and a declared
camera mount; it does not change existing raw-sensor inputs or their gates.

**Fusion and timing.** Use a causal kinematic state with local position,
velocity and heading and explicit predictive and observation variances.
Update only supplied observables; keep altitude/yaw handling explicit and
wrap angular innovations. Evaluate observations at a delay-corrected time,
with the delay error projected through motion before forming innovation.
Admit in source order, reject malformed or inconsistent observations before
mutation, and report per-channel quality and covariance. Keeping a smoother
would allow revising old output, but complicates durability and host order.
For online video/telemetry alignment, use bounded lag search on calibrated
visual and body/mount-compensated telemetry angular rates, with excitation,
ambiguity, and uncertainty checks over a trailing window. Offline global
alignment uses future data; clock-only interpolation cannot distinguish
variable transport delay from exposure. On a change point withdraw the
trusted result and reacquire from new observations. Output an inferred
offset, never an asserted hardware exposure timestamp.

**Moving mount.** Compose declared rigid body-from-mount and mount-from-camera
transforms with the interpolated observed rotation at the requested sample
time. Delays and uncertainty are independent of the body stream and use
only same-epoch, fresh brackets. Static calibration would contaminate body
pose during camera motion; using the last angle without a bracket converts
unknown motion into a false observation. For a missing moving mount publish
an explicit quality state and omit the affected body constraint. Hosts
with a physically fixed calibrated mount can supply the rigid transform
without a mount stream. This is an observation-only interface.

**Verification.** Run the frozen capability card and full existing
regression. Compare state and observability against injected shifts, drift,
jitter, step changes, stale and duplicate data, capacity overflow, malformed
records, motion ambiguity, and disconnects. Compare mount solutions with
analytic rigid transforms and body orientation with independent reference.
Run complete pinned public raw-sensor qualification with the unchanged
path. Keep any flight-controller-like transformations of the recorded data
labelled as fixture conditions, and require real recordings before device
claims. Protect prior compatibility with existing route and fixture assertions.

## Hosted durability measurement starts after prerequisite writeback

The full minimum-device qualifier succeeded on the independently mounted
ext4 disk in three unchanged trials. On two GitHub runners sharing the root
block filesystem with checkout and dependency setup, each first trial
exceeded the latency cap in durable commit and each following trial passed.
On the second runner, the worst frame spent 330.009 ms awaiting durable
acknowledgment, compared with 4.538 ms in decode and 18.276 ms in estimation.
There was no CPU throttling. These observations isolate the wait to I/O;
they do not identify which queued writes caused the storage latency.

Alternatives were an arbitrary settle delay, discarding the first trial,
changing the journal durability, or synchronously finishing setup I/O and
then running all existing exposure-to-durable trials. A sleep does not
establish completion and the next two options weaken the acceptance
contract. Use native filesystem synchronization for the already written
dependency, staging, and benchmark-storage filesystems before the trial
clock begins. A synchronization failure stops the workflow. Retain the
same block filesystem, the same namespace and accounting, all three
measured trials, FULL transactions, and the unchanged latency and drop
thresholds. An actual stall during the measured workload still fails.
Verify the shell contract and qualification on clean hosted runners and
retain the original red receipts if the storage stall recurs.

## Calibrated passive aerial pair frontend

**Problem.** The consumer route used one binary-descriptor match pass and
reported a generic loss when image evidence disappeared or was geometrically
ambiguous. Callback delivery times must stay separate from exposure and
rolling readout. A monocular solution along a weak translational direction
is unsuitable as a metric observation across distant terrain.

**Alternatives.** Expand the old ORB budget for every frame, carry the last
pose through unsupported frames, or use bounded complementary correspondence
models with geometry-specific outputs. An ORB-only increase pays the full
resource cost without handling subtle displacement or monotone exposure
changes. Carry-forward would disguise loss and feed the clock estimator
artificial rotation. Select separate raw bidirectional tracking, monotone
exposure compensation, and descriptor recovery with reciprocal matching.
Select a geometry result from distributed static support rather than the
largest raw match count. Return rotation within the pure-rotation residual
when support exists, refuse unconstrained homography or weak parallax as
translation evidence, and never attach metric units to monocular scale.

**Engine boundary.** Preserve the prior raw sensor and passive camera APIs.
Add an opt-in calibrated geometry observation rather than converting DJI
takeoff-relative altitude to ground height. A host providing two surveyed
height observations, calibrated camera rotations, and a declared shutter
model may use the static-plane estimator. The mount, offset, and telemetry
filters retain their existing clock/epoch responsibilities and do not
equate arrival with exposure. For a moving rolling shutter, correct sparse
pixel rays into each frame's estimated central camera orientation only
when the declared residual is admissible. Unknown readout or missing
brackets cannot authorize a metric observation.

**Verification.** Use projected, independent scene and camera trajectories
and real compressed bytes, record the complete attempted-pair denominator,
and test corrupted frames, stale input, reconnect, resource and deadline
refusal, invalid calibration, low support and degraded geometry. Compare
orientation and relative translation to an independent reference; provide
separate survey-scale fixture errors in meters. Preserve raw stereo/IMU
regressions and published cross-platform clean checks.

## Ground-plane scale from independent height and orientation

**Problem.** Downward monocular imagery can have weak parallax and a
dominant plane. A flight callback's altitude alone does not identify the
plane or certify height above it.

**Alternatives.** Apply takeoff-relative altitude to monocular translation,
or decompose a free homography and select its solution by reprojection
error. The former can scale motion against an unrelated surface; the latter
has a scale gauge and may admit multiple physically plausible solutions.
Either can yield crisp but incorrect meter output.

**Decision.** Accept a contemporaneous camera-center height pair for a
named, explicitly certified static horizontal plane and calibrated,
independent, bounded camera-to-world rotations. Intersect individual
undistorted rays with that plane. Require coverage and agreement across
both views, check rotation-compensated parallax and propagate bounded
measurement uncertainty before returning a metric camera-center delta.
Always keep a machine-readable relative or rejection reason without
meter translation. The interface applies to generic passive cameras.

**Tradeoff.** Favor rejecting motion over assigning false scale where
height, camera alignment, a shared static plane or parallax is unverified.
Plane agreement can reject inconsistent depth, but cannot discover datum
truth: a moving planar foreground or another parallel plane can be
indistinguishable from ground in two views. The upstream plane certification
must establish that the matched scene is the reference surface.

**Verification.** Project surveyed points from independently specified
poses for known truth; include changing height and orientation, high
altitude and short baseline, mixed ground points and off-plane points,
concentrated tracks, unavailable or mismatched datum, invalid numerical
input, stale height, resource exhaustion and deadlines.

## Calibrated rolling-shutter observations

**Question.** How should passive mapping consume scanline exposure
geometry when precise camera exposure timestamps and per-feature depths
may be absent?

**Decision.** Use an additive sparse observation correction, supporting
both scan directions. Bracket the entire timing-error-expanded readout
in the current common-clock epoch using independently observed camera
orientations with certified interpolation error. Rotate unprojected
feature rays into the middle-of-readout camera and propagate an explicit
worst-point perspective error bound for timestamp, attitude, and
unmodeled translation. A host supplies validated camera-coordinate
rotations, calibrated timing, motion envelopes, and a minimum static
surface depth; callback receipt by itself is insufficient. Refuse
correction and report its quality state when any input cannot support the
declared pixel budget. No corrected metric constraint is issued by this
standalone observation model.

**Alternatives.** Dense optical-flow dewarping introduces texture,
foreground motion, and interpolation dependencies in the decoder path.
Joint continuous-time pose and depth estimation can model translation but
needs a sufficiently informative scene, calibration, and more supporting
observations than the consumer callback contract ensures. Treating all
rows as simultaneous saves computation but introduces unaccounted reprojection
bias. Sparse correction preserves feature identity and avoids dense copies
while exposing cases that require one of those richer models.

**Verification.** Independently render a row-scanned scene and report
uncorrected and corrected RMS against ideal mid-readout projections in
both scan directions. Verify the stated bound with injected translation,
and force stale, missing, future, malformed, and disconnected observations,
capacity exhaustion, and excessive residuals to reject atomically.

### Independent test for nonplanar evidence

The planar regression reproduced a model-selection error: one-pixel
homography inlier counts can be smaller than essential inlier counts, as
the homography predicts two pixel coordinates and the epipolar model
constrains one. Retain the one-pixel fit tolerance. Compare essential
inliers against **independent, separable** evidence: after refinement on
the homography consensus, require the already declared ten percent
independent support outside the existing two-pixel separability floor
before preferring unconstrained translation. This preserves the original
fit, support, and parallax tolerances without comparing unlike errors at
their inlier count alone.

A repeated-texture counterexample retained bidirectionally consistent
flow matches displaced by one texture period. Those aliases passed the
epipolar line test but appeared outside a valid planar model. Do not
count those points as separable nonplanar evidence without independently
confirming patch identity. When a distributed majority fits a plane,
cross-check the proposed exceptions at the original pixel coordinates
using reciprocal ORB patch matches with the existing .72 ratio. This
retains the fixed ten-percent exception requirement and rejects
bidirectionally reversible but visually mislabeled flow.

### Recovering a coherent essential hypothesis under compression

The severe short-GOP replay had distributed 1 px epipolar consensus even
on rejected pairs. A minimal essential hypothesis can still fail positive
depth on the same support, particularly when a default triangulation
distance cuts off points whose rotation-corrected parallax is observable.
Keep the same image, track, support, residual, and planar ambiguity tests.
Tie the positive-depth distance to the declared resolution bound rather
than its library default. If the initial fit fails those checks, try the
OpenCV accurate and MAGSAC robust fits, each with its own independent
epipolar support and the same validation. Increasing inlier tolerance or
publishing the highest support regardless of depth would admit erroneous
handedness and distant planar alternatives.

An experimental use of the full geometric search distance improved
coverage but admitted reversed translations in the sparse-texture fixture:
its compressed position-error p95 became 1.932 unit baselines. Preserve
the existing OpenCV 50-unit depth cap whenever it is shorter than the
derived optical maximum. Use independent robust fits for the remaining
valid coverage. This retains the sparse-case sign check and the published
replay thresholds rather than converting distant, ambiguous tracks to pose.

### Passive camera frame admission and recovery

A timed-out frame or a delayed row-readout packet from the previous
connection must not occupy the current image frontier. Two alternatives
were to advance the frontier on receipt (which makes exact retry stale),
or to reset the entire visual chain for every rejected input (which
discards a trustworthy reference after a transient scheduler timeout).
Validate the source epoch owned by fusion and commit a frame only after
admission and visual work meet their deadline. Lost tracking on an
admitted image still advances the image frontier and invalidates the old
visual anchor. Missing optional ground observations suppress metric
scale without blocking an otherwise valid optical pair. Tests reuse the
same timestamp after timeout and reconnect and then recover surveyed
scale after a one-frame absence. This adds no timing or geometric limit.

### Independent visual place retrieval

**Problem.** Track reappearance is unsuitable for finding revisits after
an independent tracker reset, and repeated agricultural rows, water
patterns and roof modules can share much of their appearance.

**Alternatives.** Exhaustive binary matching compares every query with
every stored feature, which does not give bounded per-query geometric work.
A learned global embedding may encode broader context but adds another
trained artifact, license, runtime and aerial-domain calibration.
Choose a compact inverted index over deterministic ORB word slices and
verify with reciprocal full descriptors, spatial support and held-out
geometry. This keeps the existing CPU toolchain and exposes why a result
is accepted or withheld. Its tradeoff is reduced recall for extreme
viewpoint, appearance and disconnected calibration changes.

Rank similarity without trusting it as geometry. Multiple non-local
supported candidates, duplicate texture and missing metric authority
cannot silently update a map. Preserve evidence binding query and map
frame identities, calibration, image data and the original correspondences.
Test independently labeled genuine revisits, three repetitive terrain
families, loss after disconnect, stale and corrupt input, work limits and
deadline refusal. Verify no accepted metric edge when both inputs cannot
supply independent metric scale.

## Reversible metric loop optimization

The current covisibility refiner overwrites derived poses and landmark
positions. Retain that API, and use an observation-owned graph when an
appearance-verified nonlocal edge is admitted. One option is an undo
snapshot per constraint; reverting a snapshot discards later observations
and valid constraints. Another is adding switch variables to a joint
pose/landmark solve; downweighting an edge cannot provide deterministic,
auditable removal when independent evidence invalidates it. Use the existing
anchored sparse SE(3) Huber solver with immutable metric odometry edges and
landmarks in their camera coordinate frames. Store original evidence,
independent contradictory evidence, and current pose and map projections
together under a compare-and-commit revision. To revoke one edge, remove
that edge from the solve and rebuild from the remaining graph and local
landmark observations, including any observations accepted later. Recompute
world landmarks from optimized poses, averaging repeated observations.
Validate that a revoked solution matches a counterfactual run never given
the invalid constraint; verify that a simultaneous reader, solver failure,
old epoch, exhausted capacity, and deadline expiry cannot publish a mixed
pose, map, or evidence revision. Appearance without independent metric
geometry is not an edge and never creates metric map coordinates.

### Passive camera linkage and application loop sessions

The consumer camera and the global map have separate observation clocks
and scale authority. Always appending pure monocular constraints would
mislabel map metres; keeping only isolated research commands would leave
the production camera and application SDK routes disconnected. Expose
opt-in image recognition on the passive frame result and a combined
application session that accepts independently measured metric odometry
and optional calibrated depth. Use one source epoch and bind the same
frame identity and receipt to both stages. Stage a visual proposal before
the graph frontier changes, and enroll it only after the map accepts the
frame. The accepted trajectory and map are published by the same backend
transaction; refusal leaves the most recent admissible map generation.
Verify live frame, disconnect, projective-only and stale-revision paths,
then measure and deliberately corrupt the full candidate-to-map route.

Appearance-originated metric evidence also retains bounded structured
verification data in the same graph ledger transaction. A reference to an
external file can be lost, and copying a raw match array multiplies persistent
state by the detector's feature budget. Retain the two image identities, the
association digest, the selected model, separate fit and holdout counts, and
a reprojection diagnostic. Independently supplied metric observations retain
their own source and digest without claiming image-based validation.

The sparse solver keeps its evaluation limit. Raising that limit can hide a
conditioning problem; feeding dense finite differences scales poorly with
route length. Use an anchored weighted linear translation initialization at
the initial rotations, then the existing nonlinear robust objective with
Jacobian column scaling, keeping the old initialization if the warm start
has a higher robust cost. Validate on a long route with several returns and
re-run the original graph tests to preserve previous behavior.

A raw-image periodicity check is independent of the descriptor pyramid.
Descriptor-only patch identity can acquire a physically misleading identity
from a downsampled pixel grid: distinct off-phase resampling coordinates
can produce locally unique ORB descriptions of an identical periodic
scene. A size-bounded template search tests for repeated texture in the
image itself. It is an ambiguity gate rather than a loop ranking input.

Use compact ordered global postings instead of scanning each keyframe
word list. A Python dictionary with a heap object per word/posting
has prohibitive memory overhead at the cap. A single sorted dense array
requires copying the entire active database for every frame. Binary
sorted runs bound resident storage, amortize insertions and permit
exact binary lookup without visiting unrelated frames. Stage new runs
before commit; a timeout or resource failure keeps existing runs intact.

### Distinguish repeated peaks from a broad central match

The initial image-period check labeled shifts within one smooth
autocorrelation lobe as a second texture match. Rejecting every
above-threshold translation loses low-frequency but distinctive
structures; raising the correlation threshold would tune a frozen limit.
Instead classify a second repeated image patch only when the existing
correlation superlevel set has a disconnected off-origin component
beyond the existing displacement margin. Keep the independent reciprocal,
holdout, spatial-coverage and geometry checks. A single broad synthetic
blob is not periodic; existing genuinely tiled field, water, and roof
fixtures must still reject, and full public frontiers must be replayed.

### Controlled long-route and public revisit measurements

**Problem.** Reusing the optimized pose to label the same candidate or
aligning the trajectory with scale after the solve can hide both false loops
and accumulated drift.

**Alternatives.** Using only hand-entered fixture loop IDs is easy to
reproduce but excludes visual decisions on real images. Using only original
public poses does not isolate the effect of a known drift injection and can
bias the sample toward large capture files. An unconstrained alignment would
also obscure the very error being measured.

**Decision.** Use a fixed-gauge controlled long route for causal with/without
closure comparison, and separately use the pinned EuRoC archive for the
appearance relevance measurement. Record camera decisions before opening
the publisher's independent reference stream. Retain class ambiguities and
missing truth rather than treating either as a true negative. The public
archive remains external.

**Verification.** Repeat the exact route with identical graph inputs and
only closure admission changed; report terminal and all-knot errors from
the fixed first pose. In public replay, verify the source hash, log all
chosen timestamps and decisions, and independently score every decision
with available reference at both endpoints.

### Keep exposure identity separate from admitted keyframe order

The public replay originally supplied raw exposure indices to a detector
whose ambiguity rule counts admitted keyframes. At the one-second
sampling cadence, successive views of one stationary place became
multiple disjoint candidate groups. Dropping the ambiguity rejection
would admit genuine aliases; changing the minimum elapsed gap would
change the reference population. Keep the original camera indices and
hardware timestamps in the receipt, but pass monotonic admitted
keyframe ordinals to the detector, as in the live passive adapter.
The independent elapsed gap, truth labels, and geometry gates stay fixed.

### Stereo support recovery after a rejected visual fit

A nominally populated optical track set can be internally inconsistent in
motion blur or when a foreground object supplies the strongest corners.
Counting tracks then committing the invalid solve would move the estimate
without trustworthy geometry. Retrying the same track pool in a shorter
batch can preserve useful anchors, but does not replace biased image support
for an isolated exposure. Reducing the reprojection or inertial acceptance
requirements would admit contradictory evidence and is rejected. Choose one
bounded retry of the existing spatial reserve after a visual-only rejection,
still using the original stereo inputs and joint estimator. This spends
additional feature work only on failure, and resource deadlines still apply.
Verify physically consistent raw stereo through the real solver, fail closed
on invalid inertial coverage and rejected retry, and rerun both full archives
without selecting a validation window or altering the independent reference.

### Cross-exposure corroboration for inconsistent anchor depth

A stereo disparity can pass a same-exposure patch test and still be wrong
at an occlusion boundary. A second source of sparse depth at a different
exposure can constrain the same track. Increasing the number of same-anchor
corners provides no new ranging observation. Reducing the inertial residual
guard would treat a conflicting pixel fit as a pose. Instead, reuse rigid
registration to check already matched tracks with independent right-image
measurements at later exposures, then run the same solver on corroborated
geometry. Do not use the registration as a published trajectory or use it to
rewrite the inertial history. Distinguish a rejected fit from malformed
input; invalid clocks and samples do not get a retry. Exercise reliable
reconstruction with depth outliers and fail closed on contradictory or
missing later views. Replay complete public frontiers to measure the effect.

### Whole-source stereo replay after an unusable anchor

Local live processing cannot revisit an already published anchor. An offline
qualification can replay the original calibrated sensors from the start.
Keeping the primary replay regardless of losses rejects reproducible input
whose alternate anchors have independently supported observations. Joining
primary and alternate estimates per exposure would mix incompatible states
and conceal the loss. Select one coherent sensor-only replay: retain the
primary if complete and retry with the established bounded metric endpoint
policy only if useful. Admit the retry only when it retains all previously accepted
exposures, estimates additional original exposures, and its blank-image rollback/retry control succeeds. Calibration
and ground truth are separate: branch selection sees sensor results only,
and the selected estimate is sealed before opening the reference member.

### Reject a provably suspended inference child before deadline expiry

A stopped native inference worker cannot produce a pipe response without
external intervention. Waiting for its full execution window spends the
time needed by verified teardown even when the kernel already knows that
progress is suspended. Increasing the cancellation reserve takes execution
time from every healthy request; waiting for cleanup outside the public
deadline weakens the wall bound. Use bounded read-only process-state checks
inside waits on the already owned POSIX child instead. A confirmed stop
enters the existing kill and reap path immediately. A missing or ambiguous
state never relaxes the original deadline, and process-state inspection never
authorizes publication or releases budget. The decision is checked with a
real stopped child, ordinary blocked work and a transport that cannot
inspect the child. Existing scheduler and containment tests stay unchanged.

### Explicit site datums and external map tie

A longitude/latitude pair carries no vertical datum. Flight-controller
height relative to takeoff also cannot be inserted directly into a
geocentric conversion. A degree-to-metre approximation drops curvature,
changes scale with latitude, and fails near the antimeridian. An always
implicit geoid offset would silently mix vertical references. Select
WGS 84 geocentric conversion and an explicitly enrolled ENU frame, with
per-point signed geoid separation for an identified orthometric reference.
Keep the legacy consumer adapter and add a surveyed origin/takeoff option:
relative height stays a local Up observation, and a longitude/latitude
pair can intersect that Up plane without inventing an ellipsoidal sensor.

For an external metric map, a scale fit or reuse of training marks as
validation can hide a faulty reconstruction. Use one directed proper rigid
fit against surveyed training marks, with separately identified withheld
points and absolute residuals on both groups. Controls within the declared
survey error budget cannot establish spatial independence and are rejected
across both groups, even if they have different identifiers. Export external positions in
longitude, latitude, ellipsoidal-height order; the map cannot silently
inherit the source survey's orthometric height. Site and map frame
identities, sample counts, and training/holdout residuals travel with the
transform. Verify independently published ENU controls, datum mismatches,
round trips at the dateline and high latitude, non-rigid or degenerate
maps, and failure of conflicting holdouts without replacing the fit.

## Device-neutral physical observations

**Problem.** Instrumented hosts can measure a GNSS fix, atmospheric pressure,
and independent magnetic bearing. Passing these into fused flight-controller
fields discards reference frames, source-specific delays and cross covariance;
a passive consumer camera has no obligation to produce these measurements.

**Considered.** Converting raw input to display telemetry preserves UI
compatibility but cannot improve estimation. Adding independent scalar updates
for every reported component loses joint GNSS correlations. Requiring a
second smoothing backend could preserve correlations but adds buffering,
future-data dependencies, and incompatible publication semantics.

**Decision.** Extend the existing causal kinematic estimator with additive
typed physical observations, calibrated host-clock delays, an explicit local
vertical pressure reference, a tilt-corrected magnetic bearing reference and
a joint GNSS update. A consider filter carries the cross covariance of the
pose with four fixed calibration nuisances: pressure reference, layer
temperature, altitude datum and magnetic declination. It never re-estimates
their means or counts a common reference error as repeatedly independent.
The external pose shape is unchanged. GNSS lever arms and velocity
coordinate conversion are host calibration responsibilities. Reject fused telemetry in a declared
raw-input epoch unless the host establishes that its fused source is
independent of the raw measurements. Existing clients which do not request
raw inputs retain their original behavior. The DJI consumer SDK path does
not supply raw GNSS, barometric pressure or magnetic heading. The core does
not select or load a particular device adapter.

**Verification.** Drive the existing estimator entry point with known moving
states, independent correlated GNSS innovations, pressure calculated from a
known local height, and magnetic bearings across north. Verify quantitative
effects on posterior pose and covariance and exercise malformed, stale,
reordered, disconnected, expired and over-capacity requests. Only a
complete numerical update commits a candidate; a failed batch deadline
does not advance its transaction.

### Measure long-route durability with isolated commit phases

A single interpreter lifetime high-water cannot identify which phase used
memory, and Python heap probes miss NumPy and SQLite allocations. Use fresh
worker processes for incremental storage/catalog import, durable merge and
read-only reopen; report kernel peaks and monotonic operation times. The
existing long-route loop score measures a different property and remains
unchanged. Reporting one aggregate timing is simpler but obscures commit
stalls and reopening costs. Running full stereo reconstruction would mix
front-end and map costs; instead drive calibrated local landmark observations
from a deliberately labeled analytic fixture and independently archived EuRoC
optical motion. The published motion is real; the landmark geometry and
registration controls are generated and do not certify field map accuracy.

The incremental landmark store previously issued an indexed SQLite lookup
per visible point, even when all these lookups used the same snapshot.
Use bounded parameterized set queries with the existing 256-point
relocalization query width; reconstruct the original sorted order before
the same fit so numerical reproducibility and transaction semantics remain.
An unbounded IN clause may exceed portable SQLite limits; a cache can go
stale after an independently confirmed-map revision. The bounded keyed read
works on either live or confirmed tables without caching. Verify actual
SQL statements, stable pose and map geometry, and rollback under failure.

On Linux, use the worker address space's kernel `VmHWM` for the RSS
receipt: a parent's process high-water can persist in `getrusage` across
a child exec. Prepare optical motion in its own process on all platforms
so the measurement parent does not retain the archive/reference readers.
Reopening also compares the endpoint error of the estimated pose axes
applied to three one-metre basis vectors against the same known-geometry
position tolerance.

## Passive pose and map interchange

A pose consumer needs distinct time semantics and a validated uncertainty,
rather than treating callback time as exposure time or a yaw as full
attitude. A mapping consumer needs a snapshot that identifies the exact map
frame and revision. Changing existing camera and SDK records would break
clients and force new metadata onto legacy paths. Streaming unstructured
quality and cached state would be easy to add but would allow stale or
corrupt poses through, make cross-language clock fields ambiguous, and let
the output buffer grow without limit. Use an opt-in bounded SDK session
over the existing passive engine and a separate canonical map interchange
format over one durable snapshot. Clients may read one record or drain a
bounded queue; observations do not commit under backpressure. Distinguish
fused estimate time, modeled per-channel telemetry time, frame arrival,
and publication explicitly. Delegate no confidence or attitude values to
the exporter that were not produced by the engine. Explicit live host
clock injection also makes exact replay deterministic without claiming
hardware exposure. Maps use JSON with named metric coordinates and
rotation vectors; a declared rigid ENU alignment projects all positions
and orientations consistently from the same map generation. Export is an
atomic create without overwrite, and read, capacity, timing and integrity
checks fail closed. The cost is keeping the old API and two explicit,
validated interchange shapes. Exercise real accepted observations, stale
and disconnect paths, deadline and resource limits, corruption, and a
durable map projected through a known rigid control.

### Site and optional observation integration in recorded engine sessions

The passive recorder already seals the decoded-video source and its callback
frontier. A separate simulator-only reader would leave the actual host
entry point unable to reproduce a geodetic or raw-sensor session. Changing
every legacy row to a new output shape would break existing integrations.
Use additive, opt-in site and raw sensor records with the same manifest
and replay engine. A named site transforms geodetic telemetry before fusion;
an optional pose stream records the resulting timing, uncertainty and quality
without removing any legacy frame facts. Pass through independently measured
raw-sensor records only when a host declares the corresponding estimator
model. Verify ordinary H.264 module entry points with multiple inputs, exact
replay and reproducible rejection; invalid input never makes a partial file
visible. The consumer adapter still uses fused controller telemetry by
default and does not require or invent raw sensors or exposure measurements.

A stored host receipt belongs to the recording clock, not this replay
machine's boot. An alternative would copy receipt as publication time and
report every frame as zero latency. Instead, anchor the replay output clock
to each original receipt and add the measured elapsed work on the replay
machine's monotonic clock, constrained by prior publication. The explicit
`replay-projected-host` domain identifies replay service latency; the
original sensor-to-host arrival assessment and measured exposure evidence
remain separate. A recording with a distinct boot epoch exercises the path.

The host interchange interfaces share one bounded HostIO package. Scattering
the added boundary types across already full implementation packages would
violate the existing layout contract; relocating legacy modules to make room
would risk import-identity regressions. The new modules moved before release.
Existing canonical and flat compatibility imports for established modules
remain unchanged.

## Checked platform capability and evidence boundary

**Problem.** Optional consumer SDK callbacks, independently instrumented
inputs, and software replay have different observability and evidence.
README or a device matrix can accidentally turn a substitute into a hardware
claim, or imply that all DJI models or all native hosts provide a feature.

**Alternatives.** A prose-only review is readable, but cannot fail CI when a
callback changes. A documentation generator driven by a single unchecked
manifest prevents formatting drift but would repeat false claims. A
fail-closed contract with a closed, reviewed row vocabulary, source probes at
producer/consumer boundaries, and executed observation tests prevents both
classes of drift while leaving explanatory prose readable.

**Decision.** Use the third option. Match the public capability matrix and
README positioning to an explicit contract. Check the shipping DJI callback
bindings and neutral engine interfaces, then execute existing independent
behavioral probes. Keep physical acceptance separate: the existing device-kit
evidence commands, not compile status or replay, decide hardware claims.
Allow the deliberately separate propeller-removed bench gimbal integration
only as an explicitly scoped app behavior, never as an engine feature.

**Verification.** Fail closed on missing, duplicate, reworded and unexpected
rows, mutated source boundaries, false hardware statements, and behavioral
evidence failures. Check in a clean checkout using the public audit command.
No new sensor limit or timing threshold is introduced.

## Visual processing in a distributed host SDK

**Problem.** A C host needs to operate the online visual and map engine
with no system Python installation, and without embedding a scripting
interpreter in its own address space.

**Alternatives.** Port OpenCV tracking, calibration, visual-inertial
adjustment, relocalization and mapping to C++. This would reduce the
boundary cost but would require a second numerical implementation and
separate qualification against the production estimators. Bundle the
existing production engine and its pinned interpreter and native wheels
as a supervised process. This adds image copies and a redistribution
obligation, but keeps one algorithm implementation and isolates failures
from the host. Keep visualization and mapping offline only. This avoids
a runtime service but removes the required live host workflow, and is
not selected.

**Decision.** Ship a separately installable visual SDK component alongside
the unchanged native SDK. Its C client supervises a private, bounded,
length-framed stream. It starts the shipped runtime by absolute path,
never searches the host PATH for Python, and does not let user Python
packages select the algorithms. A completed pose reply includes a clock,
status and admitted map frontier; long map requests are separate from
the pose latency budget. Close a poisoned transport before allowing
another session. The existing Python APIs remain supported.

**Verification.** Build and relocate the distribution. Compile the C
host only against the distributed header and library; run without a system
Python command, package paths, source checkout or network; submit live
camera-shaped observations, verify pose motion and inspect a real map.
Exercise invalid, stale, oversized, dropped and timed-out operations.
Record the elapsed warm end-to-end pose percentiles against the frozen
budget. Opt-in sensor availability does not manufacture depth, raw IMU
or exposure clocks on consumer DJI paths.

### Installed depth map journal

The installed depth route initially used SQLite's rollback journal,
which rewrites database pages and synchronizes the rollback journal,
database, and where required journal metadata in the observation
transaction. A hosted qualification rejected the frozen latency gate.
As with the existing durable pose writer, select SQLite's write-ahead
journal with FULL synchronous acknowledgement on the installed depth
route. Its append-and-sync path avoids those ordered rollback-journal
updates on every pose while preserving durability before acknowledgement.
Keep the existing MetricMap default for other callers. The alternative
of NORMAL synchronization could acknowledge an update that vanishes
after power loss, and is not selected. The legacy rollback path remains
useful when the caller manages a single-file lifecycle without a WAL.

The existing automatic checkpoint policy and 150 ms acceptance limit
are unchanged. Record exact map/pose recovery after abrupt worker
termination and refuse startup when either journal policy cannot be
established. A live local map consists of its SQLite file and its
companion journal files; use the package map operation for a live
logical snapshot, not a file copy while the writer is active.
