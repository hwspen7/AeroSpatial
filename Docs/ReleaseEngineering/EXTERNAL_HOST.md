# Independent headless observation host

The [example host](../../Examples/Consumer/headless_observation_host.py) is a
standalone Python application. It uses the documented installed AeroSpatial
Python wheel and the installed shared native library. It does not import
examples, repository test helpers, or private SDK modules. It does not accept
location commands or configure a camera or vehicle.

Run the complete installed-consumer gate from a source checkout with CMake, a
C++ compiler, Python, setuptools, wheel, and the Python mapping dependencies:

```sh
python -m pip install -e '.[mapping]' setuptools wheel
audit-gate external-host
```

The gate builds and installs the native SDK into a disposable prefix, builds
and installs a Python wheel separately, copies only the external app into a
new working directory, and invokes that host with `python -I`. It verifies
the imported package path is from the wheel install and the serviced native
library digest is the one from the SDK install. Fixed **generated** sensor
captures are consumed by the real mapping and native visual-inertial paths.
This verifies an installed-host integration on the execution platform, not
physical sensor or release-binary qualification.

## Build and run as a consumer

For a CMake install and a separately supplied wheel, substitute the actual
paths below. The wheel must match the documented SDK compatibility contract.
The example needs NumPy, SciPy and OpenCV through the installed wheel's
mapping extra.

```sh
python -m pip install '/path/to/aerospatial_tools-0.4.0-py3-none-any.whl[mapping]'
python headless_observation_host.py --sdk /path/to/sdk/lib/libaerospatial_sdk.so \
    --plan /private/replay/plan.json --output /private/new-output
```

On macOS use the installed `.dylib`; on Windows use the installed `.dll`.
Use a private output directory that does not exist. The example accepts
only local, trusted capture files, not arbitrary uploads.

The plan is a JSON object with:

- `source`: the honest recording/evidence label; a label does not authenticate
  the recording or imply hardware execution.
- `calibration`: a nonempty identifier for this rigid rig, intrinsics, and
  independently measured camera-to-IMU timing relationship.
- `intrinsics`: `[fx,fy,cx,cy]` for already undistorted RGB-D pixels.
- `enu_from_body`, `body_from_camera`: calibrated rigid 4×4 matrices, with
  the initial ENU pose corresponding to the first stationary camera frame.
- `camera_offset_ns`: measured signed offset from the exposure clock to
  the independent IMU clock. Both timebases must be monotonic and mapped.
- `sessions`: one to six objects with a unique `name`, `camera`, and
  `imu`; the two separate paths are relative to the plan directory.

The camera source is an uncompressed NumPy archive from `numpy.savez`, with
`exposure_ns` and `uncertainty_ns` integer vectors, `luma` uint8 frames,
and registered `depth_m` float32 optical-axis depths. The independent IMU
source is UTF-8 JSONL, each row exactly `time_ns` as a decimal string,
`specific_force` (m/s²), and `gyro` (rad/s), with increasing samples
through the last aligned exposure. For real capture, collect both streams
from calibrated producers. Do not substitute callback receipt for exposure.

An early IMU EOF, malformed stream, or failed map registration rejects the
affected session. The host closes both inputs, native filter and map, writes
bounded diagnostics, and admits any later plan entry only as a **new**
calibrated generation with its own map. It never publishes a failed session's
scene. A completed session exports a fusion-confirmed scene, separately
timestamped native poses and lifecycle diagnostics. Completed scene and pose
outputs appear together under the generation’s `accepted/` directory. The export reopens the
closed database through the public read-only export function. This example
does not automatically recover a filter or join maps across disconnected
generations.

Exit 0 means every configured session succeeded; exit 1 means one or more
sessions were rejected and recorded; exit 2 means the host refused the plan
or setup. Diagnostic files and metric maps remain local. Inspect them
privately, especially for captures from a real rig.
