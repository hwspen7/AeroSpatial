# Passive consumer camera and fused telemetry capture

This procedure is for authorized civilian sensor recording only. It does
not command the aircraft, control the gimbal, or establish physical
acceptance. Retain precise geolocation and imagery privately. See
[the DJI callback fields](https://developer.dji.com/api-reference/ios-api/Components/FlightController/DJIFlightController_DJIFlightControllerCurrentState.html)
and [mount callback fields](https://developer.dji.com/api-reference/ios-api/Components/Gimbal/DJIGimbal_GimbalState.html)
for platform quantities. The app's passive telemetry stream preserves
fused ENU velocity, body attitude, reported mount angles and the separate
mount callback clock when they are available. Altitude is relative to
takeoff on that platform and must use an independently declared offset.

A host records original encoded bytes and a monotonically ordered stream
of JSON observation objects on the host monotonic clock. Record a video
receipt once per decoded frame, using its corresponding complete access
unit callback clock; do not treat a fragment receipt, file presentation
timestamp, or host write time as an exposure. Preserve every original
frame, including blank or degraded frames, until the end of the recording.
If the decoder reorders frames, bind the recorded frame index to decoded
order rather than packet order; reject an ambiguous match.

Use `DJIInput.convert` in
`aerospatial_tools.Observation.consumer_recording` to convert connected
SDK snapshots from the app telemetry bus. Supply surveyed latitude and
longitude, the takeoff-to-local height offset, verified camera mount sign
conventions, an incrementing event sequence and per-connection epoch.
The converter emits telemetry and the optional nonduplicate mount record;
an SDK-specific DTO never enters the shared estimator. Other hosts may
emit those same local observed values directly. The mount angle order is
roll, pitch, yaw in radians in the calibrated mount frame. Never substitute
absolute heading for a measured relative yaw, or invent missing axes.

A recording may contain these objects:

- `telemetry`: `epoch`, `sequence`, `receipt_ns`; optional
  `horizontal_m`, `altitude_m`, `heading_rad`, and `velocity_mps`.
- `mount`: `epoch`, `receipt_ns`, `angles_rad`.
- `frame`: `index` starting at zero and `receipt_ns`.
- `disconnect`: the next `epoch` and `receipt_ns`.
- `anchor`: `world_from_camera` and `receipt_ns` from an independently
  registered reference when a new visual anchor is acquired.

The calibration JSON contains `intrinsics`, `world_from_camera`,
`body_from_mount`, `mount_from_camera`, `fixed_mount`, `epoch`,
`first_receipt_ns`, and optional `observation_model` and `mount_model`.
Verify calibrated matrices and declared noise before collection.

```sh
python -m aerospatial_tools.Observation.consumer_recording capture \
  --events events.jsonl --video original.264 --manifest recording.json < callbacks.jsonl
python -m aerospatial_tools.Observation.consumer_recording qualify \
  --config calibration.json --events events.jsonl --video original.264 \
  --manifest recording.json --output estimates.jsonl
```

These commands preserve source digests, verify full decoder/receipt
coverage, retain degradation counts and produce replayed pose, uncertainty,
and offset records. Capture a separate independent trajectory in the same
coordinate frame for physical accuracy scoring. See the [field-track
qualification](field-track.md) for independent ground truth and review.

### Revisit detection in passive recordings

Set `place_calibration_id` to a stable lens-and-rectification identity
in the existing calibration JSON to enable place recognition in
`consumer_recording qualify`. The default retains one appearance
keyframe per second; an application can set a positive
`place_keyframe_interval_ns` for its chosen survey cadence and index
capacity. The replay preserves old outputs when recognition is disabled.

A verified monocular result reports projective image overlap and its
source digests, geometric support, residual and trace identity. It does
not alter the metric map. An embedding host with independently
calibrated metric odometry and synchronized depth can use
`aerospatial_tools.Tracking.loop_session.LoopMappingSession` to publish a
verified metric closure. The trajectory, landmarks and accepted evidence
share a durable generation. A later independently verified contradiction
can revoke the specific closure without dropping subsequent observations.
Keep input video and location records private.

## Optional surveyed site and independent sensor replay

The passive recording commands accept an opt-in `site` configuration with
a `frame_id` and `origin`. The origin is WGS 84 latitude and longitude,
with height in metres and an explicit `vertical_datum`. For orthometric
heights include `vertical_reference` and the measured
`geoid_undulation_m`; the conversion uses ellipsoidal height equal to
orthometric height plus that undulation. Never mix different vertical
datums without the applicable conversion.

A `geodetic` callback record has `epoch`, `sequence`, `receipt_ns` and
`position`. That position supplies `latitude_deg` and `longitude_deg`.
It may also supply `height_m` with explicit `vertical_datum` and the same
orthometric metadata rules. An absent height updates horizontal ENU only.
Optional `heading_rad` and `velocity_mps` remain in the local ENU convention.
Setting `pose_output_frame` to the declared site frame adds validated
`pose_output` records alongside the original frame output. The recorded
callback clock is retained. Replay processing latency includes decode
and engine output work in the explicitly projected replay clock, never
sensor-to-host latency or a hardware exposure timestamp.

The raw observation contract is opt-in for hosts with independent sensors.
Only configure `raw_observation_model` when the host can provide the
calibrated noise and delay terms. A raw record declares `epoch`,
`sequence`, and `receipt_ns` plus the fields below:

| Record | Measurement | Optional host-mapped acquisition time |
| --- | --- | --- |
| `raw-gnss` | `position_m` in local ENU, or `geodetic_position` with declared height and datum; optional `velocity_mps` in ENU | `position_ns`, `velocity_ns` |
| `raw-pressure` | `pressure_pa` with a surveyed pressure/height reference and atmospheric calibration | `measurement_ns` |
| `raw-magnetic` | `bearing_rad` clockwise from magnetic north, with calibrated declination | `measurement_ns` |

A velocity-only GNSS record is permitted. The clock must already have been
mapped onto the declared host clock; absent acquisition stamps remain
explicitly model-inferred. Consumer DJI SDK capture does not supply these
raw inputs. Keep that path on the fused telemetry model and do not relabel
a fused fix as a raw observation. If the host combines observation models,
independence must be explicitly justified and declared.

Seal and replay a complete passive recording:

```sh
python -m aerospatial_tools.Observation.consumer_recording capture \
  --events events.ndjson --video recording.264 --manifest manifest.json < capture.ndjson
python -m aerospatial_tools.Observation.consumer_recording qualify \
  --config session.json --events events.ndjson --video recording.264 \
  --manifest manifest.json --output poses.ndjson
```

Use the [metric map export contract](../Transport/PASSIVE_OUTPUT.md)
to publish a committed map revision with its surveyed alignment and
held-out residual. A recorded replay, synthetic sensor injection, or
device SDK compilation does not attest a physical flight.
