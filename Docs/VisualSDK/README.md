# Installed visual SDK

AeroSpatial ships a process-backed visual component for a Linux x86-64 C
host. The host does not install or load Python: the component owns its
relocatable interpreter, extension libraries and worker. The host keeps
the existing native runtime, SDK and bindings. The visual component is
an opt-in companion archive, not a change to their binary interfaces.
Windows, macOS and iPhone native-runtime support does not imply support
for this visual component.

Extract the archive, compile the sample with the installed header and
archive, and run it with absolute package and state directory paths:

```sh
cc -std=c11 -O2 -I PACKAGE/include PACKAGE/share/aerospatial/host.c \
   PACKAGE/lib/libaerospatial_visual.a -lm -o visual-sdk-host
./visual-sdk-host /absolute/PACKAGE /absolute/writable-empty-directory
```

For each admitted observation the production engine processes data and
updates the live pose and associated map before replying. Pose acknowledgements
carry the committed revision without materializing the entire scene; hosts
request the full scene independently. A call is
synchronous and single-owner; use a dedicated host worker thread if the
application must retain UI responsiveness. Configuration and map traffic
have separate deadlines from the frame path. On an IPC timeout, the
connection is poisoned. An application must reopen and inspect its
durable frontier before repeating a potentially acknowledged operation.
An inertial session needs a new independent initialization after worker
loss; prior data persists and reopens for inspection without silently resuming an
uninitialized live estimator. Database paths are trusted
local application paths and are not used for interprocess framing. One
writer is permitted per database. The depth route acknowledges commits
after SQLite's FULL write-ahead synchronization. Preserve its SQLite
companion files for crash recovery and use the map request to export a
live logical snapshot instead of copying the open file.

## C protocol

See `aerospatial_visual.h` for the callable interface and status enums.
The generic C request supplies one operation and its bounded payload.
The C API adds and validates the pipe header; the wire envelope begins
with four ASCII bytes ASVW, then request sequence, operation (response
status for a reply) and payload bytes, all unsigned big-endian 32-bit.
Requests append an unsigned big-endian 64-bit monotonic deadline in
nanoseconds before the payload. The engine checks it before dispatch
and before committing metric frame state. Responses omit that field.
Sequences begin at one and increase on every frame, including semantic
errors. An invalid header or interrupted payload disconnects. Results
are UTF-8 JSON (length-delimited, no implicit trailing NUL).

- Configure: a JSON object with `mode`, `calibration`, `intrinsics`
  (fx, fy, cx, cy), `max_frames` and `max_landmarks`. Supported inputs
  are `depth`, `depth-imu`, `stereo-imu` and `passive`.
- Frame/relocation: a little-endian unsigned 32-bit length, then the
  JSON frame header, then row-major, tightly packed grayscale bytes.
  The header contains integer `width`, `height`, `receipt_ns`.
  Depth modes add a floating-point-32 little-endian depth plane in
  meters; zero marks a missing depth observation. Stereo modes add
  the right grayscale plane. The depth map has descriptor-based
  geometric relocalization; this query never advances a pose frontier.
- Depth/stereo inertial modes configure `initial_body`,
  `initial_velocity`, `initial_bias`. Stereo also requires
  `stereo_baseline_m`. Supply `body_from_camera`, `exposure_ns` and
  `uncertainty_ns` (and corresponding `right_exposure_ns` and
  `right_uncertainty_ns` for stereo). After the initial frame use
  `imu_ns` and `imu` for the physically calibrated, host-mapped sample
  interval. IMU rows order acceleration before angular velocity. The
  SDK labels host-supplied time as such; it does not manufacture
  hardware clock attestation.
- Passive mode configures `initial_time_ns`, `model`, `mount` and
  `world_from_camera` for the consumer observation models. A host
  supplies decoded undistorted monochrome images (e.g. decoded from
  DJI H.264 by the capture adapter), the fused telemetry observation
  with epoch/sequence/receipt and values, and optional mount samples
  with epoch/receipt/angles. Disconnect invalidates the active
  observation generation. Without independent geometric support this
  route returns fused ENU and visual quality, not a metric visual map.
  It exposes no actuation or raw DJI observations.
- Map and optimize: zero payload. The depth route returns the production
  metric scene and exposes global map refinement. The inertial route
  returns the actual pose graph and landmark revisions; the production
  verifier triggers optimization on admissible loop evidence.

The package retains the pinned interpreter and wheel license files and
OpenCV's redistributed third-party notices, including its FFmpeg notice.
The inventory and byte hashes are in the packaged input manifest. The
platform must supply its normal Linux dynamic loader and system C/C++
libraries; private numerical and codec dependencies move with the SDK.

All protocol clock values are host-mapped integer nanoseconds; JSON
response receipt and exposure identifiers preserve integer bits as decimal
strings. The image stream is not a flight controller interface.
