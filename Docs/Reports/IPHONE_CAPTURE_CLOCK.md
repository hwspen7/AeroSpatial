# Passive iPhone capture-clock recording

The iPhone source uses Apple's documented [ARFrame timestamp](https://developer.apple.com/documentation/arkit/arframe/timestamp)
from the same [captured frame](https://developer.apple.com/documentation/arkit/arframe/capturedimage).
The API describes a capture time; it does not specify a rolling-shutter row,
exposure midpoint, an inter-device clock transform, or an error bound. The
option therefore exports this raw, documented source separately from the
local dispatch callback's arrival clock. Arrival time is never a substitute
for an exposure. This is distinct from
[AVFoundation's synchronization clock](https://developer.apple.com/documentation/avfoundation/avcapturesession/synchronizationclock),
which identifies the timebase of buffer presentation timestamps, and from
[DJI Mobile SDK video callbacks](https://developer.dji.com/api-reference/ios-api/BaseClasses/DJIVideoFeeder_DJIVideoFeed.html),
which provide H.264 bytes without a camera exposure stamp. The existing DJI
appearance and receipt-timed legacy recording stay unchanged. Never attach
iPhone camera stamps to a DJI image.

On a stationary iPhone with camera permission, select **Record iPhone capture
clock** under Diagnostics. Stop and explicitly share the protected clip. Frames
are captured from the phone camera only; no aircraft, powered output, or
motion command is involved. A gap, changed format, resource refusal, bad
clock, disconnect or session interruption refuses the clip. Start a new
recording rather than pretending clocks are continuous across a reconnect.
Passive pixel data can identify places or people, so keep captures private.

Each binary record is ASCII `ASLCLOCK`, followed by five little-endian
unsigned 64-bit fields: host receipt ns, raw ARKit capture ns, sequence,
width, height; the next `width * height` bytes are tightly packed luma.
Clock fields remain positive, increasing and distinct, and each file starts
at sequence 1. Maximum 4096 frames and 256 MiB per clip. The Swift test feeds
deterministic stamps and jittered arrival through the same public encoder
used by the actual iPhone capture. The iOS simulator writer fixture exercises
real luma bytes and refuses receipt-only data in capture-clock mode.

## External timing fixture and calibrated replay

Use a still, privately observed timing rig: for example a clock-referenced
optical marker and a separate clock monitor with measured uncertainty, both
observed for the phone camera's exact clip. Establish the source-to-host
clock independently with two bracketing anchors plus held-out observations;
bound drift and any row/exposure uncertainty. Buffer arrival or PTS do not
supply those measurements. For a DJI source an independently observed
per-frame native exposure clock or instrumented frame/time binding is needed;
its encoded callback alone cannot qualify. Stereo/IMU sensor calibration,
capture-time extrinsics, metric depth and independent truth are separate
inputs, not produced by this clip.

Save a private JSON with `schema: "aerospatial.phone-capture-calibration/1"`,
`source_clock: "arkit-frame-clock"`, exact `native_sha256`, `calibration`,
`capture_id`, integer `generation`, `drift_bound_ppm`, two `timing_anchors`
and independent `holdout` observations in the standard measured clock proof
format. Run:

```sh
PYTHONPATH=. python -m aerospatial_tools.phone_capture_bridge phone.clockcap calibrated-clock.json new-output
```

The bridge validates the exact native bytes, checked clock mapping, frame
ordering and uncertainty before publishing. It creates `clip.asluma`,
`clock.json`, `timing.npz` and `provenance.json`. The timing NPZ supplies
only receipt/exposure/uncertainty vectors. Combine those with the same rig's
independently measured intrinsics, IMU coverage, depth or stereo and initial
state to run the existing strict `camera_replay --capture-clock` path. It
cannot attest the raw timing instrument or physical device. Run the same
deterministic gate without hardware using:

```sh
audit-gate strict-swift --expected-count 2 --filter PassiveCaptureClockTests
PYTHONPATH=. python -m aerospatial_tools.Validation.audit_gate strict-tests --expected-count 2 ToolkitTests.Runtime.test_phone_capture_bridge
```
