# Durable passive tracking transition

The opt-in camera-worker transition updates the live visual-inertial state
only with an independently measured current pose, velocity, calibrated
body-frame IMU bias, and independently measured target-frame gravity.
It requires a fresh accepted RGB-D anchor, a real catalog match, exact
per-exposure camera extrinsics, and a durable checkpoint. It does not
enable outputs, drive equipment, or initialize state from map geometry
alone. Continue using explicit acquisition evidence; the saved map cannot
supply missing exposure timestamps.

Start the worker with its ordinary private inputs and:

```sh
python -m aerospatial_tools.camera_stream initial.npz private-inbox --ready-event \
  --checkpoint private-capture.sqlite3 --relocalization-catalog private-catalog.db \
  --allow-map-state-handoff
```

A trusted local producer requests `map-anchor` after a newly accepted
multiple-image batch. The producer writes an independent state JSON file
into the private inbox and sends
`apply-map-handoff:EXACT_STATE_SHA256:state.json` on the same worker's
standard input. Archive and trust establishment remain with the producer.
The JSON contract uses `schema` equal to
`aerospatial.independent-tracking-state/1`, `units` equal to
`meters-seconds-radians`, `clock_domain` equal to `host-monotonic`, and
the proposal's exact `calibration`, `session_id`, `frame_id`,
`catalog_snapshot` and `anchor_token`. Include independent
`gravity_map_m_s2`, `velocity_map_m_s`, `body_imu_bias` (first
accelerometer then gyro), and `references`: time-ordered objects with
exact accepted `exposure_ns` (decimal strings) and independently
measured homogeneous `body_to_map` matrices. Supply the final accepted
exposure plus at least one previously accepted, displaced exposure in
that batch. Measurements must come from an independent reference rig or
survey instrument, not a copy of the worker's own pose output. The pinned
digest binds bytes; it does not authenticate a surveyor.

The worker compares held-out pose, current state, gravity direction,
velocity, and body-frame biases with separate physical bounds. It pins the
catalog using a rollback-journal read transaction and changes the frame
only after checkpoint commit. A lost or rejected write leaves the original
estimator unchanged. Future accepted batches and a resumed checkpoint
carry explicit target-frame provenance. A later intentional segment reset
returns to the new segment's local frame. The physical acquisition and
measurement system still needs acceptance using an actual instrument.

```sh
PYTHONPATH=. OPENBLAS_NUM_THREADS=1 python -m aerospatial_tools.Validation.audit_gate strict-tests --expected-count 3 \
  ToolkitTests.Integration.test_durable_tracking_transition
```
