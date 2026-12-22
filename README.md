# AeroSpatial

**Spatial perception and mapping for civilian robotics.**

AeroSpatial is a local-first spatial sensing engine for recorded and host-provided observations. Its SDK supports trajectory estimation, geometric reconstruction, and reproducible validation. The engine is observational: it does not command aircraft or other vehicles.

## Capabilities

**Multisensor estimation.** Calibrated visual and inertial observations can be combined with available depth and telemetry data.

**Geometric reconstruction.** Camera trajectories, sparse landmarks, and map connectivity are reconstructed and assessed with explicit quality checks.

**Auditable results.** Held-out measurements, reproducible regression checks, and documented sensor limitations distinguish supported estimates from provisional outputs.

**Embeddable architecture.** A C++17 core exposes a C ABI, with Python tooling, Swift integration, and local Studio diagnostics.

## Recorded-flight research

These visualizations are from an offline drone-recording experiment. Results use a provisional local coordinate frame. Agreement with withheld DJI telemetry is not an independent measure of absolute positioning accuracy.

### Spatial reconstruction

24,580 transferred landmark identifiers, displayed with the reconstructed camera path and RGB point cloud.

![Sparse three-dimensional reconstruction and camera path](Assets/01_global_reconstruction.png)

### Camera trajectory

403 provisional camera poses compared with 135 withheld DJI positions.

![Camera trajectory and held-out horizontal and vertical residuals](Assets/02_camera_trajectory.png)

### Visual tracking

1,361 landmarks observed across multiple frames in a selected recording segment.

![Image-space feature tracks and landmark observation coverage](Assets/03_visual_feature_tracks.png)

### Map connectivity

A connectivity review reduced 89 components to 72 across 106 recording fragments. Connectivity alone does not establish geometric correctness.

![Map component connectivity before and after review](Assets/04_map_connectivity.png)

### Timing and validation

Clock alignment and held-out reprojection analysis. The 95th-percentile local fixed-span reprojection error was 0.90 pixels, below the 2-pixel threshold.

![Clock alignment and held-out reprojection validation](Assets/05_timing_and_validation.png)

## Getting started

Python 3.10 or later is required for the offline tools.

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

**Windows PowerShell**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
aerospatial --help
aerospatial-device-kit --help
```

### Offline example

The bundled fixture can be validated without optional dependencies.

```sh
python -m aerospatial_tools validate Fixtures/session.jsonl
python -m aerospatial_tools report Fixtures/session.jsonl
```

### Regression suite

Use Python 3.11 in a clean environment. On Linux or macOS:

```sh
python -m pip install --require-hashes --only-binary=:all: -r Scripts/Dependencies/runtime.lock
python -m pip install --no-deps --no-build-isolation -e .
./Scripts/run-checks.sh
```

On Windows, use the same installation commands followed by `pwsh -File Scripts/Run-Checks.ps1`.

## Native SDK

The native library requires CMake 3.16 or later and a C++17 compiler.

```sh
cmake -S Kernel -B build-native -DCMAKE_BUILD_TYPE=Release -DAEROSPATIAL_SHARED_SDK=ON
cmake --build build-native --config Release
cmake --install build-native --config Release --prefix sdk
```

Swift integration requires Swift 5.9 or later. Published macOS SDK binaries target Apple silicon on macOS 27 or later. Archive qualification requires Python tarfile extraction filters (CPython 3.10.12+ with the backport).

For local inspection, open [Studio](Studio/index.html) or start `python Studio/serve.py`.

### Linux visual SDK

The Linux x86-64 visual SDK includes an isolated worker and Python runtime. The C host does not need a Python installation.

```sh
cc -std=c11 -O2 -I PACKAGE/include PACKAGE/share/aerospatial/host.c PACKAGE/lib/libaerospatial_visual.a -lm -o visual-sdk-host
./visual-sdk-host /absolute/PACKAGE /absolute/writable-empty-directory
```

Use the packaged `aerospatial_visual.h` interface. Supported modes are `depth`, `depth-imu`, `stereo-imu`, and `passive`. Operations are synchronous and single-owner. After a timeout, reopen the worker and inspect the durable frontier before retrying. Live inertial continuation requires independent reinitialization. Preserve SQLite sidecars during recovery and export a logical snapshot rather than copying an open database. Depth acknowledgements follow FULL WAL durability. Passive input alone does not guarantee a metric map.

## Platform boundaries

The standalone iOS application is retired. DJI consumer telemetry does not provide raw IMU, raw GNSS, barometer, magnetometer, or verified camera exposure timestamps. Receipt timestamps must not be treated as exposure timestamps. See the [platform boundary](platform-boundary.json).

Processing is local by default, with no automatic remote upload. Input access requires operator opt-in and host authorization. Report security or privacy concerns privately to the repository owner.

[Engine scorecard](engine-capability-scorecard.json) · [SDK provenance](software-and-data-manifest.json) · [Source inventory](governance-inventory.json) · [MIT license](LICENSE)
