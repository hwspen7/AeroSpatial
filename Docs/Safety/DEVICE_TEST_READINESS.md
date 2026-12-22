# Mavic Air 2 physical test readiness: evidence rather than assumed success

The standalone iOS app was retired. Live device collection requires a separate authorized passive host. Later examples describing old app-specific capture formats explain what the existing evidence validators consume; they are not a setup guide for this branch. See the [current platform scope](../Architecture/PLATFORM_BOUNDARY.md) and [physical device runbook](https://github.com/hwspen7/AeroSpatial/blob/1f7508543f140f3df9da88c01362d82a3e17e0a2/Docs/DeviceAcceptance/physical-acceptance-runbook.md).

## Checking an exported profile and a recorded response

The app samples process CPU time, Darwin lifetime peak RSS and thermal levels
(nominal, fair, serious, critical) about once per second while the control loop
runs. A new start or mode change resets sampling. Video counters can cover a
different lifetime. For a fresh run restart the process and keep the mode fixed.
Export Diagnostics while still connected. The export excludes ear height, images
and location. Compare it with a separate Instruments trace for energy, execution
placement and stalls. The following are example review limits, not hardware specifications.

```sh
python -m aerospatial_tools.bench_review profile diagnostics.json --seconds 1800
python -m aerospatial_tools.bench_review response bench.jsonl --tolerance-deg 1 --deadline-s 1
python Scripts/device-acceptance.py bench-evidence.json --log bench.jsonl
```

The profile check requires a maximum two-second sample gap, at least 95% fresh
paired and gimbal samples each, plus video observations. Hot samples are reported
for review. This does not certify continuous frame delivery or acceptable temperature.
The response check consumes an existing versioned recording of isolated bench steps.
It requires a distinct pre-command pitch, a matching callback and two distinct
post-command gimbal timestamps within the supplied angular tolerance and deadline.
Cached telemetry cannot be counted twice. Overlapping steps and simulator records
are refused. These are observed host times, not independent measurements of the
mechanical response. The SHA-256 comparison checks file consistency only.

The standard build keeps physical gimbal output disabled. No review command
enables it. Use independent observation to assess physical motion, AirPods
direction, hearing comfort and stability. For optional elevated cues, the
stationary listener must enter measured ear height relative to the takeoff plane
and align while level. Recalibrate after movement, stale measurements, or 120 s.
Leave the field empty for horizontal-only cues.

## Stationary video and telemetry reconnection

Use only the standard build, with physical outputs disabled, no propellers
and no flight or actuation. Collect a private raw trace on the exact candidate
commit with app/device/firmware versions. The existing DJI compile check does
not produce this trace.

1. With the stationary video and read-only telemetry streams healthy, observe
   three independent link interruptions. In each, record loss, the moment
   the UI/input clears both streams, and return of the link. Keep one calibrated
   monotonic host log; do not substitute wall clock or fabricate timestamps
   when the app or independent instrument cannot observe them.
2. Confirm and record zero old frames and zero old telemetry publications after
   the link interruption, at least one second of cleared state, then record
   the new keyframe, the first subsequently accepted decoded frame, and the
   first genuinely new telemetry observation. Review the source trace to
   distinguish cached telemetry from a new observation. If that distinction or
   keyframe provenance cannot be observed, leave Video and telemetry reconnection pending.
3. Copy `Fixtures/reconnect-evidence-template.json` privately. It is intentionally
   ineligible as committed. Fill it from reviewed device observations only.
   Set the raw trace SHA-256 and run:

```sh
python Scripts/device-acceptance.py private-evidence.json --require-reconnect --log private-trace.log
```

Regression targets: clear both streams within two seconds of measured loss;
no stale publications; new keyframe precedes the next accepted frame;
both video and telemetry recover within ten seconds of measured reconnect.
Use decimal-string host nanoseconds from a single monotonic timeline. Counts
and thresholds are bench review gates, not an SDK guarantee. The checker
proves ordering and file consistency only, not authenticity or device
acceptance. Keep media, GPS, private IDs and keys out of the repository.

## Independent metric trajectory truth

Use a civilian ground bench or passive hand-carried sensor rig. Record a
private candidate trace from the exact tested commit and a simultaneous
independent survey-grade optical tracker or Survey/RTK reference in the same
capture. Measure capture timestamps and verify the common calibrated reference
clock independently (no receipt-time substitution). Record each clock's
uncertainty. Use surveyed control points to align both systems before comparing;
do not fit, rescale or retime against the candidate trajectory being graded.
Keep at least three independent held-out controls and their registration
residual. An independent estimate of the same trajectory is necessary; a copy
or postfit of the candidate is not truth.

Copy the three blank objects in `Fixtures/field-track-evidence-template.json` to separate
private files. Use original decimal-string monotonic nanoseconds and metric XYZ
rows. Record source identities, calibration evidence, registration observations,
and hashes with the raw traces. Set the field-provenance flags only for real,
calibrated measurements. Run from the repository root:

```sh
PYTHONPATH=. python Scripts/qualification-field-track.py candidate.json reference.json registration.json
```

This bench gate requires at least 20 seconds of common support, 100 distinct
matches, 95% coverage of both traces, no gap above 0.5 second, at least 1 m of
reference motion along an axis, and ≤5 ms combined pairing/clock uncertainty.
Required residual position errors are RMSE ≤0.10 m,
p95 ≤0.15 m and worst match ≤0.30 m; held-out alignment p95 ≤0.03 m. The script
reports exact input SHA-256 and numerical results, never physical attestation.
No reference instrument, real capture, or verified registration means pending
acceptance. EuRoC regression is separate. Do not commit raw tracks, private
locations or equipment identifiers.

## NVIDIA and Apple acceleration, power and thermal evidence

For NVIDIA, execute both commands on the **same GPU-equipped host** with
Numba CUDA simulation disabled. Use the exact candidate commit, fixed input
count and the installed `cuda` extra. Capture the two JSON outputs separately.

```sh
PYTHONPATH=. python Scripts/qualification-backend.py --backend cpu --points 262144 --repeats 100 > cpu.json
PYTHONPATH=. python Scripts/qualification-backend.py --backend cuda --points 262144 --repeats 100 > accelerated.json
```

Collect an independent device execution timeline and sustained temperature,
power, and throttling trace during the same workload. Set the host's
temperature and power limits from its actual configuration before the run.
CUDA simulation and CPU fallback never stand in for a device trace.

For Apple, use the same signed app build, validated Core ML artifact and fixed
input set on the same physical device. Collect CPU-only and intended accelerator
runs separately, recording at least 100 post-warmup samples each, measured host
p95 and numerical output differences against CPU with a predeclared tolerance.
An Instruments Core ML trace must show actual Neural Engine or GPU work for the
tested workload, not just a requested `MLComputeUnits` policy. Export manually
reviewed summaries with `scope: "same-artifact-coreml"`, backend
`cpu-only`, `neural-engine` or `gpu`, exact `model_sha256` and
`inputs_sha256`, `status`, `samples`, `p95_ms`, `agrees_with_cpu`,
`maximum_abs_error` and `numeric_tolerance`. Unavailable per-operation
placement or missing trustworthy power measurement stays pending.

For each target separately, fill a private copy of
`Fixtures/accelerator-evidence-template.json` only after reviewing real
observations. Use target `nvidia-cuda`, `apple-ane` or `apple-gpu` and the
observed placement label `cuda-timeline`, `coreml-instruments-neural-engine`,
or `coreml-instruments-gpu`. Include exact hashes of both reports and the raw
profiler trace. Require at least 10 minutes and 60 power measurements,
no observed throttling, no serious/critical Apple thermal state, measured
power within the predeclared budget, correct output and improved p95 versus
the directly measured CPU baseline. Do not force operation through a thermal
warning. Run:

```sh
PYTHONPATH=. python Scripts/qualification-accelerator-trace.py profile.json cpu.json accelerated.json profiler.trace
```

This checks declared measurements and file consistency, not instrument
authenticity or actual device placement on its own. No compatible physical
hardware or instrumentation means pending; files and simulator output cannot
establish acceptance.

## Stationary AirPods orientation and listening evidence

Use the exact candidate app build and a compatible physical headset. Keep
this a stationary, passive listening and orientation check, separate from
flight or hardware outputs. Record a private raw trace and the actual device
model. Obtain an independent orientation reference on the same host timeline
without reading the app estimate as the reference. Use only the software's
normal listening mode at a comfortable level; stop if uncomfortable.

1. Hold a known orientation for at least 120 seconds. Record each reading
   as `time_ns`, `yaw_deg`, `pitch_deg`, `roll_deg` with matching
   `reference_yaw_deg`, `reference_pitch_deg`, `reference_roll_deg`
   and `physical_sample`. Use actual monotonic timestamps encoded as decimal
   strings. Require at least 61 observations, no gap over two seconds, and
   no absolute orientation error over five degrees, including wraparound.
2. For at least three interruption/reconnect trials, record `loss_ns`,
   `mute_ns`, `reconnect_ns`, `fresh_orientation_ns`, `first_cue_ns`
   and `stale_cues`. Require muting within two seconds, at least one
   second muted, zero stale cues, and the first cue after actual fresh
   orientation within ten seconds of reconnect. If the app cannot export
   these events, leave the trial pending rather than infer them from UI.
3. Use at least three blinded listener reports for each of left, right,
   front, back, above, below. Log both `expected` and `reported`.
   Require at least 80% correct per direction, not pooled accuracy. If the
   build cannot emit verified vertical cues, record vertical acceptance as
   pending; don't turn absence into a pass.

Save the `airpods` object from `Fixtures/passive-device-evidence-templates.json`
as a private evidence file and populate it only with measured results. Set
the exact app commit and trace SHA-256; run from the root:

```sh
PYTHONPATH=. python Scripts/qualification-passive-device.py airpods observations.json raw-trace.jsonl
```

The checker verifies declared observations and the raw digest, not the
authenticity or quality of a physical capture by itself.

## Passive stationary camera orientation evidence

This kit covers only the standard build with powered output disabled. It
does not exercise any movement or evaluate powered response, load,
stabilization, or flight. Leave those unqualified. If the required
read-only metadata is absent in that build, report the run as blocked;
do not enable an output to obtain it.

On a stationary civilian camera, collect at least 30 seconds of
read-only angle metadata and an independently observed static reference in
the same frame. Record matching observations with monotonic decimal-string
`time_ns`, `reported_deg`, `reference_deg` and `physical_sample`.
Use at least 31 samples with none repeated or more than one second apart.
Review the trace for zero stale updates and zero output events. The passive
metadata gate allows at most five degrees of absolute static disagreement.
An independently recorded angle is not a commanded setpoint.

Fill a private copy of the `passive-camera` object in
`Fixtures/passive-device-evidence-templates.json` with the actual app commit,
observations and exact log digest. Run:

```sh
PYTHONPATH=. python Scripts/qualification-passive-device.py passive-camera observations.json raw-trace.jsonl
```

The output always leaves powered performance null and hardware attestation
false. A software regression, simulated scene or disconnected physical
actuator is not powered-response validation.

## iPhone endurance and durable recovery

Use a physical test iPhone with the exact candidate build and private,
disposable test artifacts. Record OS/build, app commit and run configuration.
Start with enough storage and battery for the test. Do not delete personal
data, deliberately fill a device, or force operation through a thermal
warning. A terminated or externally powered run cannot be reused as the
requested battery endurance evidence.

- On the test phone, start **Session recorder** and then **Local iPhone
  endurance evidence**. Resource trace samples have one-second initial
  settling and a 30-second foreground cadence. The app uses the continuous
  monotonic clock, UIKit's battery state/level, the current process resident
  bytes, the filesystem's free bytes, and the number of app session records
  whose CRC-framed writes successfully synchronized. Diagnostic samples do
  not increment the session recorder count. Free storage appears in the app;
  the diagnostic stops on low storage, serious/critical thermal state,
  charging, unknown resource data or a real write failure. No additional
  storage is consumed to force a failure.
- The card identifies the protected file in
  `Library/Application Support/AeroSpatialEndurance/` under the app container.
  It is excluded from backups; the app does not share, upload, add location,
  or add media to the trace. Review it through an approved local developer
  setup, offline, with physical consent. Copy only rows whose `event` is
  `sample` into the manually reviewed `observations` array, keeping only the sample
  timestamp, resource fields and durable count. Set `raw_log_format` to
  `aerospatial.iphone-resource-trace/1` and retain the exact raw file for
  its SHA-256; the gate compares every declared sample to these app rows. A source of `simulator` is software
  evidence only. Record the app revision, operating system, connection
  conditions and independent review separately.
- The trace marks observed scene entries to background/foreground. These
  markers do not measure archive recovery, supply checkpoint hashes, or
  classify a storage or process event. Existing app policy stops a session
  recording when the view deactivates; restart it explicitly when testing
  a return. App process relaunch starts a separate private trace; preserve
  the original file and independently correlate both traces, existing
  durable archives and monotonic times. The collector does not synthesize
  missing observations, join disjoint trace clocks, or claim a successful
  interruption trial.

- Run passive local capture for at least 60 minutes. Record at least 61
  same-clock observations at intervals of at most 90 seconds. Each has
  decimal-string monotonic `time_ns`, `thermal_state`, `battery_percent`,
  `charging`, measured `rss_mib`, `free_bytes`, and cumulatively distinct
  `durable_records` as verified from the log. Require at least 600 new
  durable records, no unexpected exits or corruption, and nominal/fair
  thermal state throughout. Declare battery percentage-point and RSS
  budgets before starting; this kit caps the acceptable budget at 30 points
  and 4096 MiB. These caps are project gates, not device guarantees.
- Independently record a background/return, normal process relaunch, and
  storage admission denial observed on a test device. Do not simulate the
  denial and label it physical. If a genuine denial cannot be captured
  safely, leave that trial pending. For each event record `kind`
  (`background-return`, `process-relaunch`, or `storage-denial`),
  `start_ns`, `recovered_ns`, `before_sha256`, `recovered_sha256`,
  `fresh_resume`, `duplicates`, and `uncommitted_published`. Hash the
  same immutable committed snapshot before and after recovery (before resumed
  writes), and then verify a fresh acknowledged batch. Require matching hashes,
  zero duplicates/uncommitted publications, and recovery within 30 seconds.
- Fill the `iphone-endurance` section of
  `Fixtures/passive-device-evidence-templates.json` in a separate private file. Run:

```sh
PYTHONPATH=. python Scripts/qualification-passive-device.py iphone-endurance observations.json raw-trace.jsonl
```

The report only checks declared observations and the exact trace digest.
No iPhone run, thermal evidence, or genuine storage interruption means
pending physical acceptance even if simulator tests pass.

## Single-result acceptance command

The dispatcher runs the existing evidence checkers with their full thresholds.
It prints one result on standard output, with diagnostics on standard error:
`1` and exit 0 for accepted evidence or `0` and exit 1 for missing, rejected
or interrupted evidence. It does not start a recording or move equipment.

| Evidence | Command prefix and input files |
|---|---|
| Stationary video and passive telemetry | `python Scripts/Validation/device-acceptance-gate.py video-reconnect REVIEW TRACE` |
| Independent trajectory | `python Scripts/Validation/device-acceptance-gate.py field-track CANDIDATE REFERENCE REGISTRATION` |
| Accelerated placement, temperature and power | `python Scripts/Validation/device-acceptance-gate.py accelerator PROFILE CPU ACCELERATED TRACE` |
| Stationary AirPods observations | `python Scripts/Validation/device-acceptance-gate.py airpods OBSERVATIONS RAW_LOG` |
| Passive stationary camera orientation, outputs disabled | `python Scripts/Validation/device-acceptance-gate.py passive-camera OBSERVATIONS RAW_LOG` |
| iPhone endurance | `python Scripts/Validation/device-acceptance-gate.py iphone-endurance OBSERVATIONS RAW_LOG` |

Keep traces private and confirm recording provenance. Fixture inputs and
simulator data are rejected by the physical acceptance gate when declared.
An unknown or missing recording cannot establish a physical result.
