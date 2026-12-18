# Engine regression register

This register uses the 24 issue IDs from the review of `1e7b02f`. The checks below cover software behavior. Software and physical qualification are scored separately: device-related software checks can pass without physical sign-off. Experimental pitch remains disabled in ordinary builds.

| ID | Enforced behavior | Reproduction or regression |
|---|---|---|
| Engine state isolation | Each engine binds a new filter. Stopping one graph leaves another running. | native_engine_contracts, concurrent inputs and restart |
| Transactional retry | The route stages filter, clock, sequence and output. On failure a retry can reuse the same input identity. | native_engine_contracts, failed child after acceleration |
| Trusted map export | A fusion-reviewed map exports the corrected anchor and confirmed states. Rejected and pending tracks and descriptors cannot enter confirmed products. | VisualInertialTests, 50 m jump, ID reuse, SQLite abort and retry |
| Release assertion enforcement | Native tests execute REQUIRE in all builds. A deliberately false check must exit unsuccessfully. | native_release_negative_control, Linux and Windows Release, Debug sanitizers, check-layout.py |
| Diagnostic evidence validation | Sampled window IDs, counters, interruptions, bounded numeric fields and duration consistency are checked. Structural checks are not attestation. | BenchReviewTests and DeviceAcceptanceTests |
| Delayed observation replay | The graph replays a delayed measurement and reports measurement and state epochs separately. | native_engine_contracts, native_fusion |
| IMU interval splitting | Mapped observations can split an IMU interval. Unbracketed or excessively uncertain observations fail. | native_fusion compares all 225 covariance entries with explicit integration, VisualInertialTests at 35 ms |
| Expired work isolation | An expired route drops the result and retires the worker generation. The single-step local directional API computes inline, drops expired samples and can retry without changing sequence or clock state. | native_engine_contracts, blocked promise and verified teardown |
| Output freshness separation | Current output, age-qualified output and historical success are separate queries. | native_engine and native_engine_contracts, interleaving and clock rejection |
| Pose input validation | Position and pose require local ENU meters, bounded translation and a unit rotation for poses. | native_engine_contracts, zero and non-unit quaternion, unit, frame and range checks |
| Clock domain round-trip | Domain 1 is headphone motion, 2 is host time, 3 is aircraft time. Host receipt stays estimated. Clock alignment carries uncertainty and optional fit revision. | Swift + C++ bridge exports both sensor events and Python checks their packet round trip |
| Rolling clock fit | Each fourth accepted pair refreshes the rolling fit. Predictions outside the extrapolation bound expire. | RobustClockTests with 5, 47 and 48 samples and a drift change |
| Measured sample age and skew | Control uses two actual nonfuture samples, validates individual ages and limits skew to 250 ms. Display alignment remains independent. | RobustClockTests, stale, skewed and future samples |
| Calibrated camera ingestion | Opt-in protected grayscale clips are replayed with explicit clock, rig, IMU and depth evidence. | IntegrationTests for luma stride, CameraTests for CLI through PLY |
| Visual-inertial fusion | Native rotation and position pass separate innovation gates together. The offline solver jointly fits pixel tracks, inertial increments, velocities and biases. | native_fusion, CameraTests, rotation, bias, translation, outlier and timing cases |
| Metric scale integrity | Per-frame extrinsics and calibrated depth determine metric scale. Without depth the output contains only relative camera edges. | CameraTests, moving gimbal, low parallax, refusal of phone IMU |
| Verified revisits | Continuous visibility produces covisibility constraints. Revisit counts require disappearance, a verified return and a geometric departure. | RefinementTests and qualification-map.py |
| Background optimization isolation | One background job, coalesced requests and revision checks keep the solve outside the live write transaction. Submission or worker errors remain visible to explicit flush without rejecting or misreporting a foreground observation. | RefinementTests: blocked worker, stale revision, SQL abort, submit and worker faults, and 100-frame benchmark. |
| Stored map capacity | Opening and reading below stored capacity raises an error before export. | RefinementTests, 12 frames and 32 points |
| Mesh depth boundaries | Decimated faces require a valid native cell including its boundary and interior. | SurfaceTests, stride-two trench, step, infinity and zero |
| Video disconnect epochs | Disconnect invalidates delivery immediately. Stale epochs, callback failures and queue drops have separate counters. | VideoPacketPublisherTests, IntegrationTests with no next packet and late failure |
| Unresolved session ticket | An unresolved pitch command invalidates its ticket and requires a new connection and review. | IntegrationTests, old and new session tokens |
| Review ordering and readback | Isolated step review requires session, arm, independent head sample, command identity, callback and two fresh readbacks in either arrival order. | BenchReviewTests, missing or duplicated records and late ACK |
| Spatial audio confidence | Direction is suppressed for tilt over 10 degrees or horizontal error above the smaller of 5 m and a quarter of target range. Height includes both fix errors in the 5 m movement bound. | IntegrationTests, uncertain fix and tilt |

## Run the map checks

From the project root, install the mapping extras and compile the shared SDK. For the native filter tests set AEROSPATIAL_SDK to its absolute path. The Foundation workflow also runs the GPU parity test separately under CUDA simulation.

```sh
python Scripts/Validation/run-regression-suite.py spatial
PYTHONPATH=. OPENBLAS_NUM_THREADS=1 python Scripts/qualification-map.py
```

The seeded check labels three return trajectories and six continuous or stationary trajectories. It checks precision, recall and absolute trajectory RMSE before and after refinement. The 100-frame run measures foreground registration, including submission and any ready publication. The final flush is separate. These short synthetic runs do not establish a field error rate or a hardware latency guarantee.

## Calibrated camera replay

Use the connected app's opt-in grayscale control. Stop capture before explicitly sharing a temporary protected clip. Keep the file private. It can identify people or places. A gap ends the clip. The writer admits at most two pending images and limits a clip to 256 MiB. Each record contains ASCII ASLUMA01, little-endian unsigned 64-bit host receipt nanoseconds, width and height, then width times height tightly packed luma bytes.

```sh
python -m aerospatial_tools.camera_replay capture.asluma rig.npz new-output
```

Provide an NPZ file of numerical or Unicode arrays. Object arrays are disabled. Inputs must describe the same recording and use undistorted images.

| NPZ field | Meaning |
|---|---|
| calibration, resolution_wh, intrinsics | Nonempty version string, width and height, then fx, fy, cx, cy in pixels |
| receipt_ns | Ordered integer vector matching all records exactly |
| exposure_ns, uncertainty_ns, clock_domain | Externally mapped integer exposure times and bounds in ns, with clock_domain set to host-monotonic. Maximum error is 2 ms. Exposure must precede or coincide with receipt. |
| body_from_camera | N by 4 by 4 rigid transforms including the gimbal and lever arm for each exposure |
| imu_mount, imu_ns, imu | aircraft-body, ordered host ns, and M by 6 body specific force in m/s² followed by angular rates in rad/s. Right-end averages must cover every exposure. Maximum interval is 50 ms. |
| enu_from_body0, velocity0, bias0 | Initial 4 by 4 body pose, 3-vector ENU velocity and six bias values in sensor order |
| depth_m | N by H by W aligned floating optical-axis depth in meters |

The metric path produces trajectory.json and surface.ply in first-camera coordinates. Windows of up to six views share a boundary state. Anchor depth fixes landmarks. The solver uses forward/backward optical flow, robust pixel residuals and bias-linearized IMU preintegration. It checks residuals, feature spread and inertial coverage. Without depth only the first two table rows are used. The relative output contains adjacent camera rotations and unit translation directions when observable. There is no metric mesh in that mode. The app cannot derive aircraft IMU, exposure timestamps, calibration or depth from the compressed feed.

### Incremental ingestion and independent stereo scale

`aerospatial_tools.incremental_vio.IncrementalVIO` is a host-side worker API.
A calibrated producer supplies an initial frame, pose, velocity and bias,
then passes one to five new frames and the associated IMU coverage to
`advance`. Each successful batch returns only the new poses in the original
first-camera frame; a rejected batch does not move the committed anchor.
The replay CLI uses this same path. This is not an iOS live wire-up or a
guarantee that the nonlinear solver will meet a device-specific frame budget.

For process integration, run `python -m aerospatial_tools.camera_stream initial.npz inbox/`.
A trusted local producer atomically publishes each batch NPZ in that directory,
then writes its basename plus a newline to the worker's stdin. The worker
returns one flushed JSON-line response per request, without waiting for EOF.
The initialization NPZ contains one calibrated frame plus `intrinsics`,
`enu_from_body0`, `velocity0`, `bias0`, `clock_domain` (host-monotonic),
`imu_mount` (rig-body or aircraft-body), and `calibration` (version string).
Every frame batch contains `receipt_ns`, `exposure_ns`, `uncertainty_ns`,
`luma`, `body_from_camera`, and `depth_m`. Subsequent NPZ batches contain
the same calibration ID and bracketing `imu_ns` and `imu` arrays. The worker
uses caller-provided aligned depth, not monocular scale guesses. The interface
is local and intended for trusted calibrated producers, not arbitrary uploads.
A rejection leaves the previous anchor available for retry, even if a tracking callback has overwritten the images it was handed before returning an invalid result. The worker validates the NPZ schema, expanded size (256 MiB per archive) and ndarray storage lengths before allocating arrays. A malformed batch or overlong request does not close the worker.

The pose-only worker can alternatively use a rectified stereo pair instead of
`depth_m`. Both initialization and frame batches then include `right_luma`,
`right_exposure_ns`, and `right_uncertainty_ns`. Initialization also includes
the scalar `stereo_baseline_m`. Mixing the two depth sources is rejected.
Left/right exposure skew plus both uncertainty bounds must be at most 2 ms.
Sparse left/right matching only measures tracked anchor features; zero or
repeated-pattern disparity does not provide scale. The default sparse
solver admits at most 64 spatially distributed metric features. There is no
dense surface output on this worker path.

Pass `--ready-event` for an initialization acknowledgement and
`--max-service-ms` to include archive decoding and reject late pose commits without advancing the
committed anchor. Reproduce the pose-only NPZ/IPC service benchmark with:

```sh
PYTHONPATH=. OPENBLAS_NUM_THREADS=1 python Scripts/qualification-euroc.py /path/to/V1_01_easy/mav0 471 --frames 61 --stereo sparse --worker --max-rmse-m .08 --max-service-ms 250
```

On the cloud CPU, that three-second segment returned 60 poses (position
RMSE about 67 mm), with all 12 five-frame requests below the 250 ms service
limit. This measures steady-state worker file decoding, pose calculation and
IPC, not sensor acquisition, window accumulation, packaging, phone power,
or dense mapping. A good batch throughput result is not a single-frame
latency or an always-real-time guarantee. The analytic derivatives are
checked against centered finite differences, and batched IMU integration
is checked against the scalar midpoint rule.

For a rectified stereo recording, omit `depth_m` and provide all of:
`right_luma` (N by H by W, uint8), `right_exposure_ns` and
`right_uncertainty_ns` (integer vectors on the same clock), and
`stereo_baseline_m` (floating scalar). The physical rig must have the
right camera translated along the left camera's +X axis in rectified
coordinates, with matched intrinsics and principal points; the supplied
per-frame body transform is for the rectified left camera. The sum of
reported timing uncertainties and the observed stereo skew cannot exceed
2 ms. Depth uses the calibrated baseline and left/right-consistent disparity;
invalid or photometrically ambiguous disparity is missing depth, not zero range. A local patch-cost check compares alternatives independently of the regularized left/right disparity result inside the searched range. Output records
`calibrated-stereo-baseline-m` as the scale source. Do not supply both depth
sources.

The synthetic regressions exercise ingestion across multiple batches, retry
after inertial rejection, provenance tagging, stereo skew rejection, and
changing a known baseline. Real iOS streaming, device calibration and
latency, and absolute scale from a single uncalibrated image stream are not
established. A bare monocular stream still emits relative camera edges only.

### Public synchronized stereo/IMU check

For the [ETH Zurich EuRoC ASL dataset](https://projects.asl.ethz.ch/datasets/euroc-mav/),
install the mapping extra plus PyYAML, then run:

```sh
PYTHONPATH=. OPENBLAS_NUM_THREADS=1 python Scripts/qualification-euroc.py /path/to/V1_01_easy/mav0 31 231 471 --max-rmse-m .03
```

The runner rectifies the original stereo pairs with their calibration,
validates synchronous timestamps, and supplies IMU observations with
approximated interval means. Truth initializes the first state of each
snippet only; there is no trajectory fitting or scale alignment to truth
after estimation. An incomplete snippet or excess position RMSE returns
nonzero. In cloud CPU validation, the three 0.5 s snippets yielded all 30
post-initialization poses with positional RMSEs of approximately 0.8, 6.8,
and 11.0 mm. These short spans include one nearly stationary segment and
are not a drift, speed, or accuracy guarantee for a full run. Timing is
archived and rectified; no iPhone or DJI video transport was tested. CPU
stereo depth by itself exceeded the archived 50 ms frame interval.

## Device review

Profile checks require matching window identifiers, at least 30 accepted frames, advancing video in every sampled interval, consistent nondecreasing stage counts, at least 95% fresh pairs and gimbal samples, and nonzero peak RSS. Frame counters are ordered accepted, decoded, submitted, complete access units. A successful structural check reports a separate performance screen requiring zero critical thermal samples and at least 95% acceptance per submission. The digest check only binds file contents. Neither screen authenticates the recording or authorizes a command.

A physical decision still needs operator review of original logs, sustained paired streams, timing calibration, controlled propeller-off measurements, independent ground truth and device-specific thermal and resource limits. Synthetic evidence is only for regressions.

The concurrent engine isolation regression uses a separate one-second test budget
so shared-runner scheduling does not masquerade as an isolation failure. It
checks both engines' final sequences. The production deadline is unchanged;
the separate blocked-worker test still enforces its five-millisecond budget,
checks that nothing is published, and requires worker teardown. The
sensor-fusion demonstration's CTest also uses the explicit functional-only
budget; running the demo without arguments still uses the usual deadline.
A failed observation now prints its input, sequence and rejection result.

Module binding may replace execution hooks and allocate isolated runtime
state, but cannot change its registered identity, version, streams, backend,
or port and parent declarations. If binding throws or changes a contract,
registration fails without changing graph lookup or reserving a node slot.
The native graph configuration tests require that the original node still
runs and that a clean declaration with the rejected name can be registered.
