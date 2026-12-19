# Production measured camera exposure

The live worker accepts timing only from a producer already trusted by the
host. Put its enrollment file and sidecars in a dedicated directory which the
inbox writer cannot modify. The host, not the archive customer, chooses this
directory and enrolls the genuine passive camera adapter. Keep the trusted
directory separate from the acquisition inbox; the worker rejects a directory
inside the inbox, or a directory containing the inbox.

```sh
PYTHONPATH=. python -m aerospatial_tools.camera_stream inbox/initial.npz inbox \
  --live-proof-directory trusted-producer --allow-explicit-reset --ready-event
```

The former `--require-exposure-proof` spelling remains a live-mode assertion;
provide the new trusted directory alongside it. A co-located layout no longer
qualifies as live. To replay co-located proofs explicitly use
`--calibrated-replay`, which validates the evidence but never labels it live.
Use `--replay` (also the compatibility default) for unverified legacy files.
A legacy or calibrated replay checkpoint cannot become a live checkpoint.

In the host-controlled directory, prepare `source.json` with schema
`aerospatial.live-camera-source/1`, the installed adapter's `capture_id` and
`calibration`, its `left_clock`, and a separate `right_clock` (or JSON
`null` for mono). The file is read at startup and the binding is verified
again against a restored checkpoint. A user-supplied archive or same-named
sidecar in the inbox cannot enroll itself. This is a local access-control
boundary, not hardware or cryptographic attestation. Do not let untrusted
archive publishers write the trusted directory or launch their own worker.

Submit only a basename such as `batch.npz` per stdin line. The trusted
producer writes a regular `batch.clock.json` into its own directory,
including `initial.clock.json`, and publishes complete archive and proof
before enqueueing the name. Use a new basename for each acquisition.
Camera decoder receipt, presentation timing and true exposure are distinct.
Receipt-only and presentation-only sources do not qualify.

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

Successful replies carry a mandatory `timing_provenance` mode and preserve the original exposure clock and separate host
receipt stamps in `capture_clock`, identify the exact archive, and report
the maximum declared exposure uncertainty and worst held-out fit residual in nanoseconds. The field
`hardware_attested` always remains false. The actual iPhone/DJI encoded
stream must provide independently measured exposure evidence to use this
mode; receipt-only callback data cannot satisfy it.

Run the same worker with a deterministic exposure/delivery jitter source and
real RGB-D and stereo tracking:

```sh
PYTHONPATH=. OPENBLAS_NUM_THREADS=1 python -m unittest ToolkitTests.Integration.test_production_capture_sync -v
```
