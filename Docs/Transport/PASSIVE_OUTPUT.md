# Passive pose stream and metric map interchange

The Python host entry point is
`aerospatial_tools.Observation.engine_output.PassiveOutputSession`. It wraps
the same passive observation and camera engine used by existing clients.
Enroll the camera intrinsics, a local metric frame, the mount, and the
source epoch before use. Feed fused position/velocity/heading with
`telemetry(sample, receipt_ns)`; hosts that explicitly enroll independent
raw models can use `raw_observation(sample, receipt_ns)`. Feed images with
`frame(image, arrival_ns)`, or `frame_with_result` to also receive the
unchanged camera result from the same processing operation. One producer
owns the session. `drain()` delivers queued immutable records in emission
order. If the queue is full, frame publication and changing connection
generation refuse before touching the estimator; drain then retry. A
disconnect emits a diagnostic event, clears input provenance, and starts
a new source generation.

Each `PoseOutput.to_bytes()` is one bounded canonical ASCII JSON object
(type `aerospatial.passive-pose`). `PoseOutput.from_bytes()` accepts that
object, rejects damaged or inconsistent data, and does not modify any
estimator. It reports:

- `arrival_ns`: image callback or disconnect notification on the host clock.
- `estimate_ns`: the epoch of the pose estimate on the host clock, set to
  the frame callback time on this adapter. It is not a camera exposure.
- `publication_ns` and `latency_ns`: host completion clock and
  publication minus arrival. A replay host supplies a clock projected
  into the recorded receipt domain and labels it `replay-projected-host`;
  it does not label replay with live latency provenance.
- `telemetry` and `raw_observations`: the most recent accepted observation
  by stream. They carry callback arrival, effective time per contributing
  channel, and whether that time is host-mapped or delay-model inferred.
  Freshness describes the receipt age; it does not certify a hardware
  clock. Clock and sequence integers are encoded as decimal strings.
- `tracking`: state, explicit reason, estimator quality, and available
  visual support/reprojection metrics. A suppressed state such as stale,
  disconnected or timed out carries no pose. An available passive pose
  provides ENU position and velocity, heading in radians, and the complete
  covariance in the declared seven-state order. It does not assert full
  attitude or an exposure timestamp.

Use `aerospatial_tools.Mapping.map_exchange.export_metric_map` to write
one committed `GlobalLoopMap` revision to a new path and
`load_metric_map` to check it before use. The JSON envelope contains
`payload` and the SHA-256 of the canonical payload. SHA-256 detects
accidental corruption here, not the identity or authorization of a
sender. The payload identifies the metric frame, calibration, revision,
epoch and units. `trajectory` maps frame identifiers to metric
`position_m` and a world-from-camera axis-angle `rotation_vector_rad`.
`landmarks` maps landmark identifiers to metric triples. This is a
metric geometry interchange format; it does not export raw frames, loop
proofs, or a database journal. Apply an explicit `SiteAlignment` to export
surveyed site ENU positions and orientations with the datum and residuals.
An explicitly labeled bare rigid transform can put data in site ENU but
carries no survey claim. In either case the store is unchanged. Export
does not overwrite a destination; readers refuse damaged, oversized,
nonfinite or structurally invalid files.
