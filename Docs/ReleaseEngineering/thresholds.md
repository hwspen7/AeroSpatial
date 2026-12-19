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
