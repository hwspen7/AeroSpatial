# Production measured camera exposure

A trusted local producer publishing passive camera batches can require the
same calibrated timing envelope used by the clip verifier, before any
tracking state changes:

```sh
PYTHONPATH=. python -m aerospatial_tools.camera_stream initial.npz inbox \
  --require-exposure-proof --allow-explicit-reset --ready-event
```

Submit only a basename such as `batch.npz` per stdin line. Give the worker a
regular `batch.clock.json` next to each archive, including `initial.clock.json`.
The producer publishes the complete proof and archive before enqueueing their
name; use a new basename for each acquisition. Camera decoder receipt,
presentation timing, and true exposure are distinct measurements. A source
that only records receipt can use the existing non-proof replay interfaces,
but does not qualify for admission here. This local interface expects an
external calibrated exposure producer, and does not attest timing hardware.

The JSON field `schema` is `aerospatial.camera-archive-clock/1`. Use the
exact NPZ SHA-256 in `archive_sha256` and its calibration ID in
`calibration`. Use `clock_domain: "host-monotonic"` and
`source_kind: "measured-exposure"`, with non-host `source_clock`,
stable `capture_id`, and positive integer `generation`. Include:

- Two `timing_anchors` bracketing the exposures and at least one independent,
  interior `holdout` timing observation. Each entry has positive
  decimal-string `source_ns`, decimal-string `host_ns`, and measured
  integer `uncertainty_ns`. Indicate the independently established
  `drift_bound_ppm` (0–500).
- One `frames` entry per archive exposure: `source_ns`, `receipt_ns`,
  `sequence`, `generation`, `capture_id` and `source_clock`.
  Preserve exact, increasing sequence and original timestamps; use strings
  for nanoseconds. Do not set a camera source stamp from the arrival clock.
- For stereo, include `stereo_right`, a second complete archive timing
  record with its own physical measurement clock and held-out observations.
  The capture ID, generation, and sequences match the left camera; combined
  validated skew and uncertainty remain bounded by two milliseconds.
  The calibrated worker independently requires an IMU bracket with no
  gap over 50 milliseconds.

Mapping is by integer affine interpolation inside the anchors with the
declared drift envelope; the checker refuses inconsistent holdouts,
overlapping uncertainty intervals, receipt precedences and excess error.
A rejected batch does not advance tracking, its checkpoint, or the admitted
clock sequence. On reconnect, submit `reset:fresh-anchor.npz` from the
same capture ID with the next generation and sequence 1. Failed or old
generation data do not advance state. Open a separate session if the clock
identity changes. An existing strict checkpoint must be resumed with strict
admission enabled; legacy checkpoints retain their established mode.

Successful replies preserve the original exposure clock and separate host
receipt stamps in `capture_clock`, identify the exact archive, and report
the worst held-out fit residual in nanoseconds. The field
`hardware_attested` always remains false. The actual iPhone/DJI encoded
stream must provide independently measured exposure evidence to use this
mode; receipt-only callback data cannot satisfy it.

Run the same worker with a deterministic exposure/delivery jitter source and
real RGB-D and stereo tracking:

```sh
PYTHONPATH=. OPENBLAS_NUM_THREADS=1 python -m unittest ToolkitTests.Integration.test_production_capture_sync -v
```
