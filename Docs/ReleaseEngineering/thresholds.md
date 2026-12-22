# Acceptance thresholds

## Architecture support registry

The acceptance set is **Linux x86_64, Windows x86_64, and Darwin arm64**. Source: the three exact platform package jobs in [run 50403937313](https://github.com/hwspen7/AeroSpatial/actions/runs/50403937313) and their platform-specific archives and native runtime reports. A runner label or cross-compiler does not establish support. Every other binary target is unsupported without separate evidence.

For each pair require **two** generation archives, two matching manifests, and **one** native comparison report binding both archives. These quantities follow from the comparison mandated in the existing [acceptance criteria](../../acceptance-criteria.md). Coverage is exact: zero missing, extra, duplicate or failed target pairs. Each report must bind archive and manifest SHA-256, revision, target and native loader result. No evidence threshold is selected from results of this implementation.

## Supported macOS line

The supported desktop SDK target is **macOS Golden Gate 27 on Apple silicon**. The minimum deployment target is **27.0**. That choice follows the editor's approved move to the current stable macOS line, not a change made to satisfy a test. [Apple's release list](https://support.apple.com/en-us/100100) identifies 27.3 as the current stable patch as of December 18, 2026; the deployment floor is the start of the supported major line. Releases older than 27 and Intel Macs are outside the support contract. The iOS deployment target is unchanged.

The qualified package must declare exactly 27.0.0 and use the arm64 Darwin slice. The lowest-runtime test accepts only a 27.0.x arm64 host and records its exact version and build. Tests on other patches, including the latest stable patch, are reported separately. Neither the linker setting nor tests on a newer patch prove operation on the floor. Before making a current-patch claim, record a real native run at that exact patch. Future major releases require a separate policy update and fresh validation.

## Bounded temporal reordering

Opt in per stream by declaring its nominal integer sampling rate in hertz; zero preserves strict behavior. The tolerated mapped event-time disorder is one sample period, rounded up: `ceil(1,000,000,000 / rate_hz)` ns. One period covers an adjacent swap, not arbitrary bursts. The repository camera qualification fixture `ToolkitTests/Spatial/test_camera.py` uses 50,000,000 ns cadence (20 Hz); use the actual configured rate, not a guessed sensor identity. The primary [ETH dataset specification](https://projects.asl.ethz.ch/datasets/euroc-mav/) independently declares each stereo imager at 20 Hz and inertial sampling at 200 Hz; these yield 50 ms and 5 ms, respectively. At 100 Hz the bound is 10 ms. Reject configuration if the resulting period exceeds the existing maximum sample age or if fewer than two slots exist. These are policy design bounds, not estimates of measured radio delay.

## Cross-calibration map evidence

Cross-calibration operations apply the existing independent map-merge limits in `Geometry/online_map_merge.py` and descriptor-overlap limits in `Integration/submap_alignment.py`, rather than introducing a weaker policy for foreign rigs. Keep the pre-existing 128 KiB registration cap, eight non-reused three-dimensionally distributed survey markers in each partition, separate fit and holdout, 20 mm worst independent residual and 20 mm maximum disagreement with map geometry. Fit the descriptor overlap at the existing 30 mm registration tolerance. The legacy map agreement, catalog work, and publication limits remain unchanged. Exact directed identity and immutable map-digest matches are required; descriptor aliases and any survey role reuse are rejected. No numeric limits are inferred from the new tests.
## Tracking recovery acceptance

Bootstrap requires at least three calibrated exposures: two map observations
to establish a finite-difference velocity (velocity is not observable from a
single pose), followed by an independent holdout that does not seed position
or velocity. The packet remains within the existing one-to-five-frame worker
admission cap and configured relocalization freshness budget. Pose consistency
reuses the existing independent tracking-state agreement bounds of 25 mm and
2 degrees in `tracking_handoff._matches_pose`; these bounds apply separately
to each non-seeding position/orientation output. No optimizer tolerance,
clock-error bound, deadline, or catalog match threshold is weakened.
## Independent cold-start stereo/IMU sequence

Use all camera rows of the pinned, metric-scale EuRoC Vicon Room 1 01 easy
sequence. Require 100% paired coverage, position RMSE at most 0.25 m, attitude
rotation-angle RMSE at most 5 degrees, and both nearest-rank p95 relative drift
bounds at approximately one-second lag (25 ms maximum discrete timing error):
0.15 m relative translation and 4 degrees relative rotation. These are
engineering acceptance bounds allocated up front for indoor spatial-engine
validation (25 cm route absolute error and 15 cm local motion error), not
measured capability, a claim about all EuRoC sequences, or percentages derived
from qualification output. The earlier initialized snippet's 0.08 m is a
different test, and its threshold remains unchanged. Time interpolation uses
the public 20 Hz stereo / 200 Hz IMU rates; reference interpolation spans at
most 20 ms. Missing estimates and missing reference observations both lower
coverage. In the loss/retry control a blank frame has to be rejected, maintain
the exact anchor/body/velocity/bias state, and allow an exact successful retry.

The estimator may collect 400 ms of inertial samples at startup for the
stationary check and gravity direction (zero position and velocity, no
reference access). If that static test rejects, a separate moving fit may use the first 1.5 s
of calibrated stereo motion and IMU, still beginning with the first exposure.
Each relative pose needs at least 24 reprojection-supported matches and
at least 45% inlier fraction under a 1.5-pixel inlier threshold. The inertial
least-squares fit reserves alternate visual rows, bounds the design condition
number at 30, limits maximum displacement residual to 0.10 m,
gravity magnitude deviation to 0.7 m/s², and initial velocity to 4 m/s.
These are moving-start admission checks, not relaxed stationary checks.
Position and attitude are scored after fixing only the
translation and gravity-axis yaw gauge at the first paired frame. There is no
best-fit alignment, scale fit, tilt alignment, truth-fed initialization or
truth-fed relocalization. Report all metric checks independently and return 1
if any check or the recovery subcase fails.

## Metric corner reserve after depleted stereo support

The reserve is activated only by the existing minimum metric support
contract, never to override a rejected fit or fill a missing pose. The
initial detector remains unchanged. If it cannot supply a valid solve,
reuse the existing four-row by six-column feature-spread grid to keep
low-ranking regions from being crowded out. Divide the existing
256-candidate limit evenly over 24 cells (10 proposals per cell,
240 total), so the reserve fits one call to the existing raw stereo
checker. The configured solver limit applies unchanged; use the same
texture, disparity,
ambiguity, reverse-match, temporal-track and estimator checks.

The bounded search addresses detector ranking, not a reduction of
confidence. On the pinned public Vicon Room stereo stream the first
depleted anchor provides 191 temporal tracks but only nine accepted raw
metric points among the strongest corners. The grid search on those same
raw exposures finds 55 already-conforming metric points (spread 690 by
410 pixels) with unchanged camera and disparity calibration. Enlarging the
disparity span or introducing dense disparity did not restore sufficient
independently agreed support on that anchor.

### Independently measured full optical reference

The full-source qualification can use the official EuRoC Vicon Room 1 02
medium archive, selected from the publisher's bytes for complete independent
optical-reference brackets before scoring any pose. The inner archive is
668,079,368 bytes, ZIP CRC-32 `369b3afd`, and SHA-256
`0cf5d44baf7aac5d6d705dfb6c5abdd097139bc95aa252dc0c00c66d479ebfc2`.
The left imager is the pose frontier. Each of its 1,710 original exposures
must have an exact published right-camera exposure, an estimate, and an
independent optical reference bracket of at most 20 ms. The one published
right-only record occurs after the last left exposure and after the IMU ends;
report it as an unmatched auxiliary observation, never as an accepted pose.
Missing left exposure pairs or any other right-only records reject the intake.

The reference is the original Vicon rigid-body measurements at publisher
timestamps transformed by the publisher's Vicon-to-IMU extrinsic. Do not use the
alternate reference that fuses the same IMU stream for this qualification.
The published 3×3 extrinsic rotation is rounded to five decimal places:
a projection to the nearest proper rotation is admissible only within a
Frobenius norm of `0.00002` (the worst 3×3 component-rounding error is
`sqrt(9) × 0.000005`, plus a small numerical allowance). The fixed spatial
calibration and all previously declared position, orientation, relative
drift, coverage, and loss/retry thresholds remain unchanged. The original
source hash and actual incomplete-reference rejection also remain in force
when replaying Vicon Room 1 01 easy.

### Bounded exposure-anchor continuity

Keep at most two preceding startup exposures when checking a metric stereo
anchor. At the declared 20 Hz camera rate this is 100 ms, plus 10 ms of interval jitter per camera cell for a total 120 ms.
This is a sensor-only anchor search horizon, not a reference error budget. This does not change the independent reference interpolation policy
or any estimator, inlier, residual, motion, or coverage threshold. Each
exposure obtains its own validated metric measurement. Select normal replay
batch endpoints only inside the existing five-frame limit using measured
stereo support; report any exposure for which there is no valid solve.

## Pose transport deadline and fault envelope

A live pose is valid only within two 20 Hz exposure periods (100 ms,
using the existing EuRoC exposure fixture), including the declared
clock-error bound. A request has one exposure period (50 ms) to receive
a matching response. No default clock authority is assumed; the pairwise
UTC error bound is supplied by a trusted host and may consume at most
one tenth of the freshness budget (10 ms). Receive time is not exposure
time. After an expired/missing request there is no live output; the first
new properly timed acquisition after reconnect may recover immediately.
The fault relay drops one response, delays another by three exposure
periods (150 ms), and disconnects for two request attempts before
reconnecting. At least one response retained before disconnection must
be rejected after reconnect. A 1,200-byte payload leaves room for network
headers within the IPv6 1,280-byte minimum link MTU; oversized datagrams
are rejected, never partially decoded. These are transport-policy limits
and fixture inputs, not benchmark measurements or WAN latency guarantees.

## Native performance regression card

The smoke gate qualifies the existing native queue and bus workloads, not
device endurance or general hardware performance. Compare an independent
build of commit `7e1c86670652ae451160eccad84fa3cef25c3c5a` (the accepted
development head preceding this gate) and the candidate from fresh source
using the same Release compiler, harness, inputs and fixed runner resource
card. The baseline is independent of candidate code; changing the baseline
is a separate reviewed performance policy decision.

The runner card permits one logical CPU and 512 MiB of virtual address space
per benchmark process. One CPU avoids rewarding concurrency for these
serial hot paths. The address-space cap is the existing 512 MiB
scene-qualification envelope; measured benchmark RSS must not exceed
64 MiB, the [app's existing native bus envelope](https://github.com/hwspen7/AeroSpatial/blob/1f7508543f140f3df9da88c01362d82a3e17e0a2/Docs/Architecture/MULTIMODAL_BUS.md).
The harness requires kernel confirmation of both constraints. The four
workloads are queue push/pop with 1 KiB, fast and indexed bus publication
with 8 B, and fast bus publication with four copy readers at 1 KiB. These
payload and reader settings preserve the existing Foundation smoke inputs.
Each round warms up for one 1,024-operation bus ring, then measures 50,000
operations at each workload (the approximate geometric midpoint of the
prior CI sizes of 20,000 and 100,000, rounded up). Use five matched rounds
(the existing published Python benchmark comparison convention); alternate
candidate/baseline order to counter warmup bias. Report per-round throughput
and nearest-rank p95/p99 wall latency plus peak resident and payload bytes.

The documented 200 Hz inertial input yields a 5 ms sample interval. This
smoke budget allocates only 5% of that interval (250 µs) to the slower tail
of a queue/bus operation and requires throughput for 100 such source
equivalents (20,000 operations/s). These are conservative internal regression
floors, not measured capacity or promised device concurrency. A candidate
must retain 80% of paired baseline throughput and its p95 and p99 must each
be at most 150% of baseline or baseline plus 2.5 µs (1% of the absolute
tail budget), whichever is greater. These headroom allowances tolerate
scheduler and timer noise in microbenchmarks while flagging a sustained
cost increase; the absolute limits always apply, even if a baseline
regresses. Use the median of exactly five per-round observations for
absolute and exactly five per-pair ratios for relative limits; reject
errors, omitted samples and exceeded resource accounting in any round.

Negative controls insert one 1 ms blocking interval every 16 operations
(4× the absolute latency limit and over 1% of observations). This supplies
a genuine degraded native workload, expected to violate both the throughput
and tail thresholds on the fixed card without changing output correctness.
The gate also deliberately rejects missing resource receipts, invalid
measurements, unexpected resource use, command timeouts and failed builds.

## Minimum-device workload

The minimum qualified CPU-only desktop profile is Linux x86_64 on the
[Intel Core i3-12100](https://www.intel.com/content/www/us/en/products/sku/134584/intel-core-i312100-processor-12m-cache-up-to-4-30-ghz/specifications.html),
with 4 GiB installed RAM or greater, and no GPU offload. Four physical
cores are required for the native reference; the benchmark worker uses no
more than two logical CPUs and one OpenCV and BLAS thread so the profile
reserves resources for the OS and host. This row is not an iPhone, Windows,
or macOS hardware qualification.

The workload is grayscale 752×480 rectified stereo at 20 pairs/s and
inertial samples at 200 Hz, following the [ETH EuRoC capture
specification](https://projects.asl.ethz.ch/datasets/euroc-mav/). It runs
PNG decode, metric stereo/IMU estimation and per-frame durable SQLite pose
commit. Frame deadlines measure scheduled host ingress through durable
commit, including backlog and input decoding. Require p95 at most two
camera periods (100 ms), p99 at most three periods (150 ms), at least 19.8
on-time outputs/s against the fixed scheduled exposure interval, and no
more than 1% missing or >150 ms late outputs. Together the thresholds
allocate at most 1% of the producer's required 20 Hz output slots to
loss, with no decay allowance for overrun. Nearest rank statistics use
all completed samples including late outputs, not just on-time results.
Run 1,200 pairs (60 s) for the native screen, giving a 12-observation
p99 tail. The pressure fixture runs 120 pairs (6 s) so the p99 tail has
more than one sample, using the same pipeline and latency/throughput
bounds; it is not a sustained hardware result.

Reserve half of the minimum 4 GiB for system/host overhead: 2 GiB
kernel-enforced worker virtual address-space cap, with a separate peak
RSS acceptance cap of 1 GiB (the remaining half of the worker cap leaves
room for code mappings and non-resident allocations). The fixture uses the
same OS CPU affinity and address-space cap and machine-readable simulated
telemetry to exercise the acceptance paths. That receipt is deliberately ineligible
for any hardware claim. On the matching real desktop profile, sample
package energy and hardware thermal-event counters at the camera cadence.
Require average package power at most the Intel 60 W processor base-power
rating (not wall-outlet power) and zero increment in thermal throttle
counts. Kernel telemetry must identify the real source; missing or
unreadable channels fail rather than substitute synthetic numbers. The
60-second native screen is separate from the existing physical endurance
acceptance and does not establish longer runtimes.

## Host data policy bounds

Reuse the existing authenticated vault's 64 MiB plaintext maximum and
AES-256-GCM key, nonce and tag sizes. A host key identifier is limited to
128 ASCII characters, matching the bounded catalog identifier envelope;
one authenticated record can reference exactly one active key identifier.
The engine makes no independent offline grant or timeout: the trusted host
authorizes each action and expires or denies requests using its own policy.

### Desktop durable writer admission bound

The pending writer queue has at most three records, derived from the existing
150 ms p99 deadline divided by the 50 ms input period. A blocked writer applies
backpressure at that bound. Queued records get no additional time allowance;
an estimate is timed at the original exposure, and only a completed FULL
SQLite transaction can end that clock. Native workload, telemetry, drop,
latency, affinity, and memory thresholds are unchanged.

## Passive camera and fused telemetry observation thresholds

These are software admission and qualification values, not manufacturer
accuracy specifications. Use a calibrated, independent metric visual
trajectory where available. Consumer compressed monocular imagery has no
intrinsic metric scale. Do not infer a raw-IMU calibration or treat callback
receipt as exposure. The flight-controller estimate is one source: do not
independently count its correlated position, altitude, speed and heading
components as repeated measurements.

- Local metric observation variances are 9 m² on each horizontal axis,
  16 m² vertically, 1 (m/s)² on each velocity axis, and (10 degrees)²
  for heading. These are declared conservative qualification-fixture
  assumptions: the mapping task assigns horizontal and vertical one-sigma
  error margins of 3 m and 4 m, a 1 m/s velocity margin and a 10 degree
  heading margin. They are replaceable by calibrated, explicit host values
  and have no implied suitability for any particular aircraft.
- Reject a scalar innovation beyond three predictive standard deviations.
  The three-sigma policy allocates a nominal two-sided Gaussian tail of
  approximately 0.27% per scalar observation. Horizontal independently
  supplied position components share their admission decision. Do not infer
  an observation from malformed, duplicate or stale values. Dynamics model
  variance rates are 1 m²/s for position, 1 (m/s)²/s for velocity and
  (10 degrees)²/s for heading, corresponding to one standard test uncertainty
  increment after a one-second observation gap.
- The original EuRoC imagery is 20 Hz. Use the 50 ms image period as the
  timing resolution basis. A callback is eligible within ten periods
  (500 ms), consistent with the existing passive gimbal age envelope in
  `App/Devices/DJIAdapter.swift`. Uncertain delay increases effective
  spatial variance by the square of motion rate times delay uncertainty.
  Consumer callback timing begins at 100 ms delay and 50 ms one-sigma
  uncertainty in the regression fixture; the API requires declared clock
  provenance and allows a calibrated host to supply different values.
- Offset search spans plus or minus four periods (200 ms), sampled at one
  fifth of a period (10 ms). The trailing match window is 40 image periods
  (2 seconds); it needs at least half that many independent matching
  samples, 20, to tolerate up to 50% packet loss. Offset is credible only
  when the centered angular-rate RMS exceeds the one-sigma angular-rate
  noise floor (0.05 rad/s in the injected signal) and alternative modes
  separated by at least two search cells have materially worse likelihood
  (delta chi-square greater than 3.84, the one-parameter 95% criterion).
  Report at least half a grid cell of standard uncertainty. Reject a match
  with 95% interval half-width beyond half an image period (25 ms).
  A fixed or slow-drift fixture must stay within half an image period; a
  step of at least one image period requires a degraded interval before
  reconvergence. A 10 ms per second drift is one grid cell per second.
  Match jitter of one grid cell in the qualification fixture, without
  changing the known underlying delay.
- Use a rigid body-from-mount and mount-from-camera calibration with measured
  angular axes and a declared static extrinsic fallback that is eligible
  only for a fixed mount. Moving mounts require bracketing samples from the
  same source/connection epoch, no more than four image periods (200 ms)
  apart after applying angle delay; the 500 ms receipt ceiling remains in
  force. The fixture assumes 1 degree angular observation noise, a
  one-tenth share of the heading margin, and 50 ms angle delay, one camera
  period. Propagate time uncertainty using measured angular rate. Use a
  2 degree angular uncertainty limit (twice the observation margin) only
  for the stated fixture. Missing bracket, excessive uncertainty, invalid
  angles or reconnect intervals yield an explicit degraded extrinsic.
- Queues retain at most four windows (160 observations per stream). At a
  nominal 20 Hz that admits the active 2-second window plus three windows
  for bounded delay and recovery; admission rejects overflow before mutation.
  Offset, data age, covariance and uncertainty outputs carry units.
- The frozen capability card uses the requested seven weights, at least
  six gates per category and at least 20% source-mutation controls. Existing
  named gates retain their full expected counts and numeric limits. A
  software mutation qualifies only if its baseline is green and the changed
  source executes the same targeted assertions and returns a red result;
  missing inputs or import/compile failures provide no mutation credit.

The fixed public source is EuRoC MAV Vicon Room 1 01 easy, the entire source
sequence, nested ZIP SHA-256
`a920fe5b5e69a6ad19b32f1cfaf90ac2f59d45dfd1ca18cc9722e07684ba45fa`.
The [publisher's dataset record](https://doi.org/10.3929/ethz-b-000690084)
marks it In Copyright - Non-Commercial Use Permitted. Follow the
[archive intake and reproducibility instructions](https://github.com/hwspen7/AeroSpatial/blob/1f7508543f140f3df9da88c01362d82a3e17e0a2/Docs/ReleaseEngineering/public-sequence-truth.md);
do not distribute the capture in an SDK. Ground truth may supply controlled
degraded observations in a separate software fixture and may score a sealed
result; it may not initialize the independent raw-sensor cold-start estimator.

### Report epoch for a drifting offset

The inferred offset describes the report epoch, not the center of its
trailing observation window. Keep the original offset search range,
sample cadence, motion floor, ambiguity test, and 25 ms credible half-width.
Use the existing two-second slope history and require at least half that
window between reference centers before scheduling a correction. Each
center is weighted by the rate fit's Fisher information. Extrapolate from
the latest center to the report time using the observed center-to-center
lag rate. Two lag estimates are quantized to half a search cell each;
a conservative slope uncertainty is one full cell divided by the observed
center separation. Propagate it over the extrapolation horizon in
quadrature with the fitted uncertainty. Existing fixed and jitter cases
must preserve their acceptance contract. A uniform slow-drift fixture must
also fall inside the already declared 95% interval at the reported epoch.

## Aerial frontend admission and observability

The new CPU frontend inherits the 4096 × 2160 decoded pixel envelope, 500 ms
consumer callback freshness ceiling, and the prior calibrated monocular
ORB ceiling of 1200 features, minimum 25 inliers and 1 px geometric
reprojection tolerance (`consumer_camera.py` and `visual_geometry.py`).
Use the stereo sparse-track spatial reserve's existing 6 × 4 grid, .02 minimum
relative corner strength, 6 px seed separation and .7 px forward/backward
error ceiling (`camera_replay.py`). Allocate no more than 50 seeds per
cell (1200 / 24), including descriptor recovery. This reuses existing limits
rather than increasing working memory for harder scenes. Descriptor recovery
uses the old .72 ratio and additionally requires reciprocal agreement.
Expose both detected counts and geometry inlier counts.

A common rigid scene must explain strictly more than half the valid tracks;
a solution backed by a minority is ambiguous with the moving foreground.
Require at least six occupied cells (at least one quarter of the 24-cell
grid, spanning at least two columns and two rows) in both frames. This
rejects concentrated support without requiring texture everywhere. Pure
rotation is eligible only if its predicted rays pass the same 1 px
reprojection limit with distributed majority support. A planar model that
accounts for at least 90% of essential inlier support leaves fewer than
one in ten independent nonplanar constraints; report that ambiguity without
a certified plane. For translation require at least 2 px of median
rotation-compensated ray parallax, or twice the existing reprojection
tolerance. Check the parallax on the actual cheirality-qualified inliers.
Do not substitute the magnitude of uncorrected image flow for this check.

The track budget and deadline are resource controls; deadline passage is
checked before and after each non-interruptible OpenCV stage. Rejected,
invalid, stale, and interrupted observations do not create metric results.
The [OpenCV calibrated geometry reference](https://docs.opencv.org/4.x/d9/d0c/group__calib3d.html)
defines the essential-matrix conventions; translation from essential
geometry remains unitless. A registered ground constraint is an independent
metric admission path with its own limits below, not a waiver of uncertainty.

## Ground-plane metric motion

The estimator is a gated camera-center displacement measurement above a
certified static horizontal plane. Rectified pinhole geometry follows the
[OpenCV projection model](https://docs.opencv.org/4.x/d9/d0c/group__calib3d.html).
For ray \(r=RK^{-1}[u,v,1]^T\), the horizontal offset from the camera is
\(-h r_{xy}/r_z\), where \(h\) is positive height above that plane. Differences
of offsets estimate horizontal motion; the independently measured height
difference supplies vertical motion.

- Require an optical axis within 30 degrees of down and each accepted ray
  within 45 degrees of down. This limits the tangent gain to two per radian
  and height-to-horizontal error gain to one. Exclude rays closer to the
  horizon rather than amplify their error.
- Require 24 tracks and 75 percent consensus, justified by a six-tracks-per-
  quadrant minimum synthetic support budget and a requirement to tolerate
  up to one quarter foreground or corrupted tracks. Require consensus in
  all four quadrants of both camera-normalized images and a span of at least
  0.30 normalized units (about 17 degrees) on both axes. Track budget is
  4,096, bounding each temporary numeric buffer by 128 KiB.
- Require 3 undistorted pixel-equivalents of rotation-compensated mismatch
  from both views, and exceed twice the admitted attitude/pixel noise
  envelope. A one-pixel tracking budget per image implies a two-pixel
  bounded pair contribution; an additional one pixel separates near-zero
  motion from that contribution. Reject motion whose horizontal baseline
  is within the propagated error envelope. A ceiling of 0.1 degree for
  per-frame attitude error limits angular error to under one pixel at a
  focal length of 500 pixels. The explicit bound must include mount,
  calibration and timestamp effects.
- Limit each three-sigma height uncertainty to five percent of the
  measurement; scale is linear in height, so this limits its fractional
  contribution on a single observation. Height evidence is valid within
  0.020 s of its video observation, less than half the interval at the
  20 Hz reference cadence; callers must already include any residual timing
  uncertainty in the declared height and attitude bounds. Frame pairs are
  limited to 1 s so unsupported temporal gaps are not bridged.
- Use the sum of both endpoint horizontal error envelopes, each combining
  height uncertainty and the maximum tangent gain applied to pixel and
  angular uncertainty. Use the sum of the three-sigma height uncertainties
  on the vertical axis; do not assume independence or divide shared errors
  by the number of tracks. Do not claim a physical bound when the input
  camera, tracking, plane, pose or timestamp assumptions are unverified.
- The synthetic qualification uses 1,000 px focal length, a 120 m height,
  a 1.2 m baseline and a 0.05 degree attitude bound; geometry predicts
  approximately 10 px of lateral motion before rotation and camera-model
  perturbations. Require less than 0.15 m horizontal error (one projected
  reference-image pixel at 120 m plus 0.03 m) and exact vertical displacement
  for exact heights. At the same height, 0.15 m of motion yields only 1.25 px
  and must never authorize meter output.

## Rolling-shutter observation budget

Use a configured first-to-last exposure-center duration divided by image
height minus one; do not infer it from frame cadence. [Oth et al., rolling-shutter
camera calibration](https://openaccess.thecvf.com/content_cvpr_2013/papers/Oth_Rolling_Shutter_Camera_2013_CVPR_paper.pdf)
derive this line-delay model. No readout time, scan direction, timestamp
error, pose interpolation error, angular speed, translation speed, scene
depth, or sample cadence defaults to a value for any device.

One independent synthetic fixture uses 720 rows, 600 px focal length,
20 ms end-to-end readout, 100 Hz camera orientation and a rotation of 2
rad/s. The chosen scan is shorter than a 30 Hz frame period; the resulting
edge shift is approximately 12 px in the small-angle limit. Require at least
3 px uncorrected RMS to establish fixture excitation and at most 0.05 px
corrected RMS, below one tenth of a pixel and comfortably above floating-point
and synthetic fixed-point iteration error. The fixture compares independently
projected static scene points; a separate injected translating scene must
remain inside the reported worst-point error bound.

For a unit compensated ray `r`, let `delta` be the sum of the relative
orientation angle error and translation displacement divided by the minimum
distance along the observed ray. Bound the angle error by twice the sum of
the certified absolute interpolation error and angular speed times the
certified timestamp error; bound displacement by maximum speed times the
absolute row offset plus twice that timestamp error. For `r.z > delta`,
the pixel displacement is bounded by
`norm(K[0:2,0:2],2) * (1 + norm(r.xy)/r.z) * delta / (r.z-delta)`.
This follows by directly subtracting the two perspective divisions and
applying the triangle inequality; otherwise the projection is unbounded.
Require the upper bound to be no greater than the configured pixel budget.
For integration, the existing 1.5 px reprojection gate allows a 0.5 px
per-frame allocation, leaving at least 0.5 px of a two-image budget for
other residuals. Inputs outside the bracket/age envelopes are graded,
not extrapolated.

Resource limits reuse the visual feature frontend's 5,000 upper feature
budget and the existing consumer histories' 160-sample bounded workspace.
No production age or bracket duration is invented: both are configured
from the source cadence and measured freshness, respectively.

## Passive aerial video replay acceptance

The reproducible scene uses a 640 by 360 pinhole sensor with focal lengths of
420 pixels and a 20 Hz acquisition clock. Four libx264 modes cross 150 and
600 kbit/s targets with fixed keyframe intervals of 5 and 20 frames. These
span roughly one quarter to one second of prediction and a fourfold bitrate
budget. Actual measured bitrate and keyframe indices are reported; the target
does not assert a realized bitrate. Compression is verified by stream probing
and decoding, not by a pixel-noise approximation. Delivery is modeled as
80 ms plus deterministic bounded 12 ms jitter. Since the 50 ms nominal frame
period exceeds the 24 ms peak-to-peak jitter, receipt order is preserved.

Use an independent analytic position and attitude for every frame. For normal
compression, lighting change and moving foreground, at least 75% of successive
pairs must yield a valid geometric estimate: one short disruption in four is
the maximum continuity budget. For rapid motion the baseline is 50% because
one rejected pair may be isolated by a reliable pair; for sparse texture it is
25% while requiring a reason on every rejection, because lower observability
is expected and recovery must still occur. These are synthetic qualification
requirements, not estimates of field-device performance. Position error is
the unit-baseline relative displacement chord, with median at most 0.52 and
95th percentile at most 1.00 (30 and 60 degrees of translation direction).
This rejects reversed directions and avoids assigning a metre scale to
monocular tracking. Attitude error is the geodesic rotation distance, at most
3 degrees median and 6 degrees at the 95th percentile; the median limit
corresponds to a roughly 22 pixel rotation displacement near the optical
axis in this fixture. Rejected pairs are counted in coverage, never treated
as zero-error pairs.

For the aerial essential hypothesis only, the maximum positive-depth
search distance in unit-baseline camera coordinates is
`max(focal_x, focal_y) / minimum_parallax_px`. This follows from the
pinhole first-order displacement of one unit of baseline at depth z
(`f / z`). The actual post-rotation angular support test must still pass
the original 2 px floor. No existing raw stereo/inertial gate is changed.

### Binary visual place recognition

Retain the aerial front end's grayscale pixel bound, 1,200 binary features,
reciprocal 0.72 nearest-neighbor ratio, 25 inliers and 6-by-4 image grid.
A candidate requires at least six occupied cells spanning two rows and
two columns in both views; model residuals must be at most one rectified
pixel. Inlier fraction and frame separation also retain the metric loop
validator's 0.65 and ten frames. Check host receipt freshness against the
existing 500 ms age cap when the caller supplies the current host clock.
A skipped frame number or seek advances no source epoch by itself.

Use eight 12-bit, nonoverlapping deterministic ORB word slices. Two
distinct agreeing slices contribute independent retrieval votes; eight
slices at a 12-bit resolution consume only twelve of the 32 descriptor
bytes in the inverted key. Under an independent uniform-bit reference,
a random descriptor pair shares at least two slices with probability no
more than 28 / 4096 squared; real features violate independence, so
this bound is not used to admit loops. Repeated words contribute reduced
voting weight and full descriptors provide the geometric association.
The existing refinement query limit of eight candidates and pose-graph
capacity of 1,000 records bound work and storage. More plausible candidates
than can be validated are ambiguous and do not authorize a loop.

Divide correspondences deterministically into two interleaved subsets
before model fitting. Holdout support must meet the same inlier fraction
and at least eight inliers (the legacy minimum allowed by the loop
validator); the combined support retains the stricter 25 inliers.
Multiple nonlocal supported matches are ambiguous. For positives retain
the previous compression fixture's 75 percent minimum continuity floor.
Require zero false accepts in separately evaluated field-row, water
pattern, and roof-tile hard-negative fixtures and report recall and false
positive rate with denominators. These are coverage targets for fixed
test fixtures, not confidence intervals for arbitrary footage.

Appearance geometry yields projective recognition. A metric edge
requires calibrated source-metric depth in both images, positive depth,
valid calibration identity, observed timing uncertainty within the existing
25 ms limit, and an independently checked rigid 3D model. Where the
surveyed registration applies, retain the existing 0.03 m residual
tolerance. Independent scale is never inferred from image appearance.

## Reversible metric loop limits

Keep the existing refinement's maximum of 1,000 poses, 3,000 graph edges
or retained edge events, and metric map's 20,000 camera-local landmark
observations by default. Each consecutive metric odometry edge consumes one
edge slot and each retained closure consumes one additional slot, regardless
of whether it was revoked. Count retained observations (not just unique
landmarks) to bound projection work. Reuse the existing pose graph's fixed
anchor, Huber transition 2.5 and 75 evaluations, and existing loop validation
of at least 20 geometric matches, at least 65% inliers, at least 10 keyframes
of separation, and at most 25 ms capture uncertainty. For independent
contradictions compare the Euclidean translation difference in the same
first-camera coordinates and the geodesic attitude disagreement. Either
must exceed three times the root-sum-square standard deviations of the two
independent estimates, reusing the estimator's three-sigma rejection
principle. The contradicting measurement must be no less precise in either
channel, use a distinct geometry evidence and source identity, be submitted
at a newer revision's receipt, and address the same directed pair.
Finite coordinates and true active-epoch revision equality are hard
admission requirements. Caller-supplied deadlines use the host monotonic
clock; no new timing cap is imposed. Reuse the existing 64-character pose
ID, 128-character calibration ID, 64-hex-character evidence SHA-256 and
platform SQLite signed timestamp domain.

### Passive and embedded loop entry points

Frame identity, calibration, source epoch, sequence and monotonic receipt
must agree between recognition and mapping. Reuse the detector and solver
limits above without translating receipt times into verified exposure.
There is no new numeric default in the orchestrator. A projectively
verified image never authorizes a metric constraint without an independent
scale-bearing observation. Preserve the complete existing scorecard and
require that both injected shortcuts reach a named negative assertion.

The passive adapter defaults to one appearance keyframe per second.
The long-route fixture covers 3.2 km: a nominal five metres per second
over that fixture is 640 seconds and yields at most 641 keyframes, within
the existing 1,000-record bound. Logging every 20 Hz frame would fill the
same index in 50 seconds. This is a storage/work allocation rather than
a minimum aircraft speed. A host may configure a different positive
monotonic interval for a different coverage budget. An expired observation
does not move the keyframe sampling frontier.

The optional appearance-verification ledger uses three existing 64-digit
SHA-256 fields and the existing 64-character identifier budget for its model.
Fit and holdout counts together must fit the visual front end's existing
5,000-feature bound. Each partition must report at least one inlier and no
more inliers than its counted matches, and their inlier sum must account for
the declared geometry support. Reprojection diagnostics must be finite
and nonnegative; their algorithm-specific gate is owned by the independent
geometric verifier. No graph iteration, robust loss, or route pass threshold
changes with numerical preconditioning.

For anti-aliasing, discard a cross-frame match if either frame contains
an equally good or better descriptor from a different image grid cell;
use the same Hamming distance as the cross-frame measurement. A distinct
cell tests spatial aliasing instead of penalizing repeated extraction
at the same location. Independent matching still requires two nearest
cross-frame descriptors and exact reciprocal ownership. Metric
uncertainty is explicit: use the supplied positive per-capture depth and
angle standard deviations as independent lower bounds, and never infer
historical calibration from callback receipt times.

Store the eight word slices as four position-tagged 24-bit paired
keys, so isolated slice collisions cannot nominate a frame. Shortlist
a frame after eight shared unique keys across at least two pairs of word
slices; eight reuses the legacy minimum match support. Rank by balanced
normalized unique-word overlap so a burst of repeated descriptors or a
larger feature set cannot dominate. The exact candidate budget is eight;
a tied boundary means the candidate set exceeds the provable work budget.
Use compact sorted per-frame postings and count all qualifying candidates
before ranking, avoiding unbounded per-word Python posting objects.
Frame and calibration identities retain the pose-graph 64-character limit.

Image-domain alias corroboration uses the existing 640 by 360 qualification
image bound (aspect preserved) and the existing six-pixel corner spacing as
the minimum independent displacement. Compare the central half-width and
half-height template with displaced windows; a normalized correlation at or
above the existing 0.90 planar support fraction has at most a one-in-ten
normalized correlation deficit from a perfectly repeating template. Require this
check in both camera images, regardless of which ORB octaves supplied
matches. It uses a transient grayscale buffer, not a second image archive.

Hosts may declare an additional minimum interval in their receipt clock
to separate continuous viewing from revisits. It composes conjunctively
with the ten-frame minimum and never overrides it. The default adds no
receipt interval beyond the existing frame separation. The public MAV
replay supplies its independently specified twenty-second gap.

The global inverted index packs each unique word posting as the
position-tagged word followed by a keyframe slot. The 1,000-record cap
requires ten low bits, and the four tag values and 24 descriptor bits
require 26 high bits. Use 64-bit words. Four descriptor words per
feature, 1,200 features and 1,000 keyframes bound the complete index at
4,800,000 postings and 38,400,000 bytes, excluding fixed arrays and
transient merge or query scratch. Each binary run represents a power-of-two
number of committed keyframes. At most ten immutable runs exist, and
merging allocates at most one additional index-sized buffer. Queries scan
only contiguous ranges of exact matching words in these runs; candidate
votes and independent two-band admission are unchanged.

## Long-route drift and independent revisit relevance

The controlled route makes four identical 200 m square passes, giving 3.2 km
of independently specified motion. Sample every 20 m (ten edges per side,
161 shared-endpoint knots); use the same odometry with and without accepted
closure. Add a world-horizontal bias of one percent of walked distance
(0.2 m per edge). The no-closure terminal error must exceed or equal 30 m,
below the deterministic expected 32 m to prove the injection is active.
With independent loop constraints, the terminal error and full-route
position RMSE must each be at most 4 m: half the accumulated 8 m error of
one uncontrolled lap. Preserve the first pose gauge and never fit a scale
or a post-hoc trajectory alignment. Truth labels are separate from appearance
and odometry inputs. Check map point world coordinates from the same pose
generation when the test admits an anchored point.

For the public EuRoC Vicon Room 1 01 easy relevance audit, sample the original
left exposure frontier at one-second spacing, using the existing nearest
exposure tolerance of 25 ms. Exclude temporal separation below 20 seconds
as adjacent passage: four five-second survey viewpoints define one distinct
lap for this diagnostic. Use the existing indoor absolute route budget
(0.25 m) and twice the 5 degree attitude allocation to label reference
pairs at most 0.25 m and 10 degrees as positive; pairs beyond 0.50 m or
20 degrees are negative. Intermediate distances, attitudes and missing
reference coverage are unresolved and reported, never relabelled. Report
recall over reference-eligible queries, false-positive fraction among
reference-labelled accepted queries, and rate over negative-only queries.
Do not use these held-out observed rates to tune retrieval or to replace the
existing independent full-coverage acceptance rule.

In the controlled route the 0.2 m per-edge translation bias also supplies the
declared odometry sigma. The independent loop sigma is one fifth of that
single-edge budget (0.04 m). The known level, fixed camera attitude uses
the existing 5-degree absolute attitude allocation for every edge; no yaw
fault is injected. Evidence declares one independent projected support set
at the same station. Its verified all-match ratio is one, and clock error
is zero because the fixture knows the exact acquisition instant.

The recorded-source revisit control repeats the entire same camera frontier
after one full minimum elapsed revisit gap. This deliberate splice guarantees
observable reference positives without assigning truth to a new flight. The
second observation uses the existing aerial photometric fixture transform
(round and clamp the original grayscale image after multiplication by 0.66
and addition of 41 levels). The held-out pass retains the same place labels
and does not alter original single-pass measurements. A detected repeat is
evaluated as projective overlap, with no inferred metric displacement.

### Stereo reserve after visual rejection

A visual-only layout or reprojection rejection may spend the existing
spatial reserve once on the same immutable stereo and inertial batch.
Reuse the original 24-cell corner allocation, the configured feature cap,
the full estimator admission thresholds and the caller's deadline. No
additional time, feature, body-motion or residual tolerance is allocated.
An invalid inertial measurement, numerical failure or expired budget
terminates the transaction rather than trying alternative image support.

### Cross-exposure stereo support after a failed joint fit

Retry a rejected stereo solution using depth measured by both eyes at
multiple exposures. Reuse the existing metric revisit registration
tolerance of 0.03 m for shared calibrated points, the joint window's
3-pixel reprojection and 12-inlier support bounds, and the existing
one-to-five-frame window and resource limits. Each candidate depth is
checked by the unchanged reciprocal stereo matcher. The original joint
inertial/visual acceptance rules apply to the second solve. No pose is
published from the registration alone.

### Whole-source recovery for offline stereo replay

Preserve the primary incremental trajectory if every expected exposure was
estimated. When a validated replay completes with tracking losses, make one
new sensor-only replay using the existing metric-anchor continuity policy.
Select it only when it has strictly more accepted original exposures and
passes the unchanged loss/retry control. Keep a single coherent trajectory:
never union two pose frontiers, alter a timestamp, or read reference poses
to select either replay. Both attempts retain the original source bounds,
window size, calibration, inlier and independent-reference criteria.

### Liveness checks inside an inference request

The public wall deadline and the existing native termination reserve stay
unchanged. During a blocked pipe wait, reuse the existing 50 ms native wait
poll interval as the maximum interval between read-only POSIX child-state
checks. Never extend an earlier deadline to reach another poll. Only a
kernel-observed stopped state of the current owned child allows early
termination. Unavailable state information, normal sleep, and unsupported
platforms preserve the original elapsed-time watchdog. The gate does not
credit release until the existing reaper and containment checks succeed.

### Site recording replay admission

Site-aware recording uses the existing event line limit, strictly ordered
decoded frame indices, original file digests and shared host receipt clock.
A geodetic record with height must declare its vertical datum. A horizontal
record without height may update East and North but supplies no Up
observation. Keep the existing estimator delay, age and noise limits; the
recorder does not fit clocks or synthesize sensor timestamps. The installed
decoder and legacy recording output remain unchanged unless the host opts in
to named site, raw sensor, or normalized pose output.

### Surveyed site and external map alignment

Use WGS 84 ellipsoidal latitude, longitude and height for geocentric
conversion, followed by EPSG method 9837 for east, north and up in metres.
Orthometric height requires an explicitly named vertical reference and
a signed local geoid undulation; per NOAA NGS, ellipsoidal height is
orthometric height plus that undulation. The published
[IOGP control](https://www.iogp.org/wp-content/uploads/2019/09/373-07-02.pdf#page=99)
and [PROJ example](https://proj.org/en/stable/operations/conversions/topocentric.html)
round the answer to millimetres; permit at most 2 mm on those independent
component comparisons. Internally composed round trips use the existing
0.1 mm native/reference coordinate parity allowance.

The forward elevation range retains the existing 10,000 km positive
ceiling, and negative ellipsoid heights must lie outside the ambiguous
deep interior. The lower height boundary is minus half the WGS 84 minor
radius: there the normal-coordinate iteration has derivative bounded by
0.1 because the first eccentricity squared is below 0.007 and the relevant
normal radius denominator stays above about half an Earth radius. A
maximum of 16 iterations reduces an initial angular interval at most pi
to near double precision. Do not extrapolate an inverse through the
Earth centre. Exact poles have no unique longitude; return the site's
reference meridian when the distance to the polar axis is at or below
one floating-point unit at Earth scale.

Surveyed map alignment uses a rigid, proper transform at the input's
declared metre scale. Three noncollinear controls fix rotation and
translation; require at least three noncollinear, independent held-out
controls too. Reuse the surveyed cross-rig residual ceiling of 20 mm,
0.06 m second-axis RMS spread already used for alignment, and the
256-point geometric work budget. Admission requires the maximum
residual of each group inside the caller's declared budget, never wider
than the existing 20 mm survey ceiling. No validation point is refit.

## Optional physical observation calibration

The optional measurement path has no implicit sensor noise or latency defaults.
GNSS antenna position and velocity in surveyed local ENU use a calibrated
joint covariance in metre and metre-per-second units. A complete fix retains
position–velocity cross terms. For a position measured a duration \(d\) before
the estimate, the kinematic Jacobian is \([I,-dI]\). Timing uncertainty is
projected onto the velocity vector and its posterior covariance; a declared
RMS acceleration or turn rate spreads a delayed velocity or heading update.
Use the existing three predictive standard deviations per reported axis and
the existing 500 ms age, not a wider raw-measurement gate. Retain the existing
160-measurement transaction bound and deadline units. Sensor clocks must be
mapped to the same host clock by the caller, or observations use receipt minus
the calibrated transport delay. No estimator assigns a device timestamp.

Convert locally calibrated pressure using the hydrostatic ideal-gas equation
\(z=z_0+(R_d T/g)\log(p_0/p)\). Use dry-air specific gas constant
\(R_d=287.05\) J/(kg K) from the [NOAA flux handbook](https://downloads.psl.noaa.gov/BLO/Air-Sea/wcrp_wgsf/flux_handbook/fluxhandbook_NOAA-TECH%20PSD-311v3.pdf)
and existing standard gravity \(g=9.80665\) m/s². The host declares
mean layer temperature, reference pressure, reference ENU height, and their
uncertainties. First-order propagation includes pressure, reference pressure,
temperature and datum uncertainty. Per-sample pressure noise is independent;
reference pressure, layer temperature and datum are static calibration
uncertainties across the same enrollment. This local model makes no assumption
about weather, sea level, or geopotential outside a calibrated layer.

Magnetic observations report tilt-compensated clockwise bearing from magnetic
north. Add [east-positive declination](https://www.ncei.noaa.gov/products/magnetic-declination)
to obtain true bearing, and convert to
counterclockwise ENU yaw as \(\pi/2 - \text{bearing}\). The declared sensor and
declination variances add when independent; delayed headings also retain
process and declared turn-rate timing variance. Synthetic inputs invert
these physical relationships at exactly known sample times rather than
fitting thresholds to estimator output.

### Durable long-route map phases

Reuse the 3.2 km analytic route and the published EuRoC Medium left-camera
frontier (1,710 measurements). Record every original capture epoch; no
subsampling of the measured poses is admissible. Form one landmark station
per ten exposures on the published 20 Hz sequence (half a second), and one
per two adjacent 20 m analytic knots. Each station contributes 32 labeled
3D points, eight times the four-point registration minimum. Keep the
previous and next stations visible along with the current station so the
window shares stable observations without carrying the complete map.
At most 171 stations times 32 points fit the existing 8,192-point merge
frontier. The two simultaneous catalog source sessions and retained merge
history stay under the existing 16,384-point storage bound. Fix the
catalog cell at the existing maximum supported 100 m for the 3.2 km
analytic route; each 200 m square remains within the existing 64-cell cap.
The public room-scale catalog uses a cell edge in whole metres bounded by
the existing supported range. Compute the upper bound on cloud diameter
as the Euclidean norm of the optical route's three axis spans plus the
diagonal of a single 1 m cubic landmark station; round up and use at least
the 3 m default. A rotation of the local map frame cannot increase this
diameter. A scene fitting within one edge can touch adjacent bins but
does not need separate duplicate halo scans. This changes no capacity
ceiling, verification tolerance, point count, or geographic extent.

Measure each phase in a separate fresh process using the kernel process
RSS high-water (peak working set on Windows). Apply the existing scene
scale limit of 512 MiB to each incremental, merge, and reopen phase.
Reuse the existing minimum-device 150 ms pose-commit latency limit as the
incremental commit p99; no individual transaction or reopening may stall
past the existing one-second mapping keyframe interval. Reuse the existing
10-second merge allowance and scene-scale known-geometry absolute tolerance
of 0.0000001 m. The phase process watchdog is the existing 90-second
scene-scale watchdog. None of these software limits imply a target device
or physical flight passed.

The two map captures meet across a shared central interval. Retain at least
one twentieth of the full acquisition frontier on each side of the split
(round up to a whole station). The overlap then covers at least one tenth of
the full frontier in addition to the landmark windows' halo. This guarantees
the existing minimum 10 percent overlap check for the smaller map without
changing the matching or independent registration gates.

### Passive output and metric map interchange

Use the existing 160-entry observation capacity as the output stream
default and ceiling, the existing 500 ms observation-age bound for freshness
labels, and the existing 32,768-byte bus record bound for one encoded pose.
Backpressure must never advance sequence or tracking state. Timing values
are signed-clock-domain positive integer nanoseconds, encoded as decimal
strings to preserve every bit in JavaScript consumers. Latencies are exact
differences on the same caller-owned host clock, never exposure guesses.
A covariance is seven by seven, ordered by the passive estimator state;
the numerical symmetry allowance is twice that dimension times binary64
epsilon relative to matrix scale. Its normalized symmetric form must be
positive definite. Reuse the metric loop store limits of 1,000 frames and
20,000 landmarks. Allow 2,048 encoded bytes per map entry and 4,096 for the
header: a 128-code-point landmark identifier uses at most 1,536 bytes under JSON ASCII
escaping; six binary64 values need fewer than 150 bytes, leaving room
for delimiters. The header includes two 128-code-point identities. The
reader and writer apply the same resulting upper bound. A canonical
digest detects accidental file corruption, not an authorization claim.

## Installed visual worker budget

Use 150 ms as the warm pose request p95, inherited from the existing
minimum-device observation-to-commit latency limit (not a physical-device
claim). The host measures its monotonic wall clock from starting request
transmission through receiving the complete pose acknowledgement. The
nearest-rank percentile includes every submitted frame in the declared
qualification workload; no failures or missing outputs may be excluded.
Exercise at least 20 frames so each sample contributes at most five
percent to the empirical distribution. The same 1 s mapping keyframe
interval bounds any individual frame request. Startup, map read and
optimization are measured separately and use the existing 10 s map
operation allowance; use a shorter caller timeout where needed.

The wire permits one in-flight request per connection. The 256 MiB
camera ingestion limit is also the maximum payload length, and the
4096 by 2160 ceiling comes from the calibrated incremental image
contract. Frame timestamps use positive signed 64-bit nanoseconds;
repeated or reversed times are rejected. For deterministic exact-data
fixture assertions reuse the 0.02 m surveyed control bound for camera
translation and the 0.15 m public relative-translation bound where
image quantization and feature localization are both present. No
accuracy or latency figure is claimed for a different input resolution,
sensor configuration or platform without executing its own workload.

The installed inertial pipeline retains every admitted estimate and uses
the pre-existing one-second consumer map keyframe cadence for descriptor
catalog and landmark enrollment. The interval is measured in monotonic
capture arrival time from the preceding keyframe. Intermediate frames
still run the same calibrated feature tracking and joint inertial bundle
adjustment and commit their graph poses; the interval neither downsamples
pose observations nor changes the 150 ms end-to-end latency threshold.
The installed tests use separate full-frontier latency series for each
metric input mode and inspect the durable landmark and pose outputs.
