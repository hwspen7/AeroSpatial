<div align="center">

<h1>AeroSpatial</h1>

<p><strong>Spatial sensing, built for civilian drones.</strong></p>

<p>
  <a href="https://github.com/hwspen7/AeroSpatial/actions/workflows/core-tests.yml"><img src="https://github.com/hwspen7/AeroSpatial/actions/workflows/core-tests.yml/badge.svg" alt="Foundation CI"></a>
  <img src="https://img.shields.io/badge/C%2B%2B-17-00599C?style=flat&amp;logo=cplusplus&amp;logoColor=white" alt="C++17">
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat&amp;logo=python&amp;logoColor=white" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/C%20ABI-1.6-2EA44F?style=flat" alt="C ABI 1.6">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=flat" alt="MIT License"></a>
</p>

</div>

AeroSpatial is a local-first C++17 engine that aligns timestamped video with host sensor streams to estimate trajectories and reconstruct 3D structure. It runs across DJI platforms and custom multi-sensor rigs, keeping asynchronous airborne sensors synchronized by modeling clock offsets and latency alongside calibrated gimbal extrinsics. Depth and inertial inputs feed directly into the same pipeline for metric scale, while visual tracking and geometric loop closure preserve consistency over extended flights. Every map update commits transactionally to durable storage so each reconstruction stays grounded in observable geometry and reproducible on replay. Applications embed the engine through the SDK and inspect flights locally in Studio, leaving perception to AeroSpatial and flight control to the host.

## Technical capabilities

The results below showcase a recorded DJI flight evaluated in a provisional local coordinate frame. Telemetry positions excluded from fitting serve as a held-out consistency reference.

### Sparse spatial reconstruction

Monocular aerial video alone is enough to recover a coherent 3D scene. This reconstruction carries **24,580 transferred landmark IDs**, pairing elevation and RGB color to place the camera path inside crisp spatial structure.

![Sparse 3D reconstruction with elevation and RGB projections](Assets/01_global_reconstruction.png)

### Trajectory estimation

Continuous, time-aligned visual constraints keep the estimated motion smooth and tightly coupled across the flight. The recovered trajectory spans **403 poses**, evaluated against **135 held-out DJI positions** left untouched during fitting to measure trajectory consistency.

![Camera trajectory and withheld telemetry residuals](Assets/02_camera_trajectory.png)

### Persistent visual correspondence

Accurate mapping depends on feature tracks that endure well beyond isolated two-view matches. AeroSpatial carries persistent landmark identity across shifting viewpoints, maintaining **1,361 multi-frame landmarks** in the highlighted segment to give local geometry solid multi-view support.

![Image-space feature trajectories and landmark coverage](Assets/03_visual_feature_tracks.png)

### Evidence-gated map connectivity

Map fragments merge strictly on supporting evidence, tightening scene connectivity with geometric discipline. Across **106 source fragments**, connectivity review consolidates **89 components into 72**, a **19.1%** reduction in component count that measures fragment co-membership separately from common-scale global alignment.

![Map connectivity before and after fragment review](Assets/04_map_connectivity.png)

### Temporal alignment and geometric validation

The engine estimates relative clock offset directly through visual agreement and evaluates the resulting geometry against held-out observations. Fixed-span verification achieves a subpixel **95th-percentile reprojection error of 0.90 px**, well inside the **2 px** acceptance threshold.

![Clock-offset search and held-out reprojection validation](Assets/05_timing_and_validation.png)

## Installation

Python 3.10+ supports the base tools. Recorded-video reconstruction requires Python 3.11+ with FFmpeg (including `ffprobe`) available on PATH.

```sh
git clone https://github.com/hwspen7/AeroSpatial.git
cd AeroSpatial
```

**Linux / macOS**

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
aerospatial --help
aerospatial-device-kit --help
```

**Windows (PowerShell)**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
aerospatial --help
aerospatial-device-kit --help
```

## Reconstruct your own flight

Install the mapping dependencies in the activated environment:

```sh
python -m pip install -e ".[mapping]"
```

### Video only

Use original footage with visible texture and sufficient inter-frame overlap. Camera translation is required for triangulation. Replace `84` with your camera's nominal diagonal field of view in degrees.

```sh
aerospatial reconstruct --video flight.mp4 --diagonal-fov 84 --output results
```

Open `results/AeroSpatial-flight.html` in your browser. Inspect the PLY clouds in `results/components/` or the evidence-checked groups in `results/registered-components/`. Component-local camera poses are saved in `cameras.json`. Reconstruction diagnostics are available in `summary.json`. Independently scaled components remain separate. For low-frame-rate recordings, reduce `--stride` from its default of 5.

### Video with DJI telemetry

Supply the corresponding original flight log. Install the separately maintained `pydjirecord` decoder or provide its decoded JSON through `--decoded-telemetry`.

```sh
aerospatial reconstruct --video flight.mp4 --diagonal-fov 84 --telemetry flight.txt --offset-range -2 8 --output flight-results
```

The offset interval is specific to the recording; adjust the illustrated bounds as needed. For encrypted logs, set an authorized `DJI_API_KEY` and explicitly enable `--allow-dji-key-request`. If the video lacks a trustworthy creation-time candidate, provide `--video-start` with a timezone-qualified first-frame time.

A supported clock alignment enables provisional global reconstruction. Open `flight-results/global/AeroSpatial-flight.html` when produced. Otherwise, local geometry remains separate from recorded telemetry. Consult `summary.json` for the actual outcome.

<details>
<summary>Replay a prepared research archive</summary>

```sh
aerospatial reconstruct --archive /path/to/flight-archive --output replay-results
```

This entry point reruns the original restoration and global optimization pipeline. It requires the complete prepared archive, which is not distributed with the repository. Use `--legacy-python` if the original vision interpreter is required. The output directory must not already exist; inputs are preserved.

</details>

## Native SDK

Build the shared C ABI library with CMake 3.16+ and a C++17 compiler. The native C ABI (`aerospatial_mapping.h`) includes the bounded sparse voxel map, sparse 6-DoF pose-graph solver, two-view triangulation, 3D rigid RANSAC registration, IMU preintegration, and visual spatial support gates.

```sh
cmake -S Kernel -B build-native -DCMAKE_BUILD_TYPE=Release -DAEROSPATIAL_SHARED_SDK=ON
cmake --build build-native --config Release
cmake --install build-native --config Release --prefix sdk
```

Swift integration requires Swift 5.9+. Published macOS SDK binaries target Apple silicon on macOS 27+. Archive qualification requires CPython 3.10.12+ with tarfile extraction filters.

## Visual SDK

The Linux x86-64 package includes its own isolated Python runtime. No system Python installation is required by the host.

```sh
cc -std=c11 -O2 -I PACKAGE/include PACKAGE/share/aerospatial/host.c PACKAGE/lib/libaerospatial_visual.a -lm -o visual-sdk-host
./visual-sdk-host /absolute/PACKAGE /absolute/writable-empty-directory
```

Use `aerospatial_visual.h` for synchronous, single-owner integration.

| Mode | Input contract |
| --- | --- |
| `depth` | Calibrated RGB-D |
| `depth-imu` | Calibrated RGB-D with independent IMU |
| `stereo-imu` | Calibrated stereo with independent IMU |
| `passive` | Consumer telemetry with camera observations; metric mapping is not implied |

Supply calibrated host timing. Arrival is receipt time, not exposure proof. Depth and inertial map updates use FULL synchronous WAL commits. After a timeout, inspect the durable frontier before retrying. Inertial continuation requires independent reinitialization. Preserve SQLite companion files during recovery; export a logical snapshot instead of copying an open database.

## Engine scope

- Camera orientation and trajectories from time-aligned observations.
- Local 3D maps from independently scaled geometry.
- Integrate through the SDK. Studio is for viewing local results.

The engine observes and does not issue aircraft flight-control commands. The standalone iOS app is retired. The DJI consumer SDK does not expose raw IMU or raw GNSS. It does not expose barometer or magnetometer measurements. Verified camera exposure timestamps are also unavailable. See [platform limits](platform-boundary.json).

The SDK accepts host-supplied encoded video. There is no automatic remote upload. Inputs require operator opt-in and host authorization. Software checks do not qualify physical hardware.

## Developer verification

<details>
<summary>Offline smoke test and strict regression suite</summary>

### No-extras offline demo

Run the checked-in fixture using only the Python standard library.

```sh
python -m aerospatial_tools validate Fixtures/session.jsonl
python -m aerospatial_tools report Fixtures/session.jsonl
```

PowerShell:

```powershell
python -m aerospatial_tools validate Fixtures/session.jsonl
python -m aerospatial_tools report Fixtures/session.jsonl
```

### Full strict regression

Use a fresh Python 3.11 environment.

```sh
python -m pip install --require-hashes --only-binary=:all: -r Scripts/Dependencies/runtime.lock
python -m pip install --no-deps --no-build-isolation -e .
./Scripts/run-checks.sh
```

On Windows, use the same installation commands followed by `pwsh -File Scripts/Run-Checks.ps1`.

</details>

## Resources

[Studio](Studio/index.html) · [Engine scorecard](engine-capability-scorecard.json) · [SDK provenance](software-and-data-manifest.json) · [source inventory](governance-inventory.json)

Report security or privacy issues privately to the repository owner. Keep credentials and sensitive recordings out of public issues.

[MIT license](LICENSE)
