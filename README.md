# AeroSpatial

**A spatial perception engine for real-world mapping.**

AeroSpatial reconstructs spatial structure from recorded sensor observations. Its local-first engine supports camera motion estimation and geometric mapping, with reproducible evaluation through an embeddable SDK. Vehicle control remains outside its scope.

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

## Install

Requires Python 3.10+ for the offline tools. Clone the repository and run the commands from the checkout containing this README.

```sh
git clone https://github.com/hwspen7/AeroSpatial.git
cd AeroSpatial
```

**Linux and macOS**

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

### No-extras offline demo

Run from the repository root with Python's standard library alone.

Linux and macOS:

```sh
python -m aerospatial_tools validate Fixtures/session.jsonl
python -m aerospatial_tools report Fixtures/session.jsonl
```

Windows:

```powershell
python -m aerospatial_tools validate Fixtures/session.jsonl
python -m aerospatial_tools report Fixtures/session.jsonl
```

### Full strict regression

Use Python 3.11 in a fresh environment:

```sh
python -m pip install --require-hashes --only-binary=:all: -r Scripts/Dependencies/runtime.lock
python -m pip install --no-deps --no-build-isolation -e .
./Scripts/run-checks.sh
```

On Windows, run the same installation commands, then `pwsh -File Scripts/Run-Checks.ps1`.

## Native SDK

Requires CMake 3.16+ and a C++17 compiler. Build and install the native library and C ABI on Linux, macOS, or Windows:

```sh
cmake -S Kernel -B build-native -DCMAKE_BUILD_TYPE=Release -DAEROSPATIAL_SHARED_SDK=ON
cmake --build build-native --config Release
cmake --install build-native --config Release --prefix sdk
```

Swift integration requires Swift 5.9+. Published macOS SDK binaries target Apple silicon, macOS 27+. Archive qualification requires Python tarfile extraction filters (CPython 3.10.12+ with the backport).

Open [Studio](Studio/index.html) or run `python Studio/serve.py` for local diagnostics.

## Visual SDK

The Linux x86-64 visual SDK ships its own isolated worker and Python runtime. The C host does not install Python.

```sh
cc -std=c11 -O2 -I PACKAGE/include PACKAGE/share/aerospatial/host.c PACKAGE/lib/libaerospatial_visual.a -lm -o visual-sdk-host
./visual-sdk-host /absolute/PACKAGE /absolute/writable-empty-directory
```

- Use the installed `aerospatial_visual.h`. Supported modes: `depth`, `depth-imu`, `stereo-imu`, and `passive`. Supply calibrated host timing; receipt time is not exposure proof.
- Calls are synchronous and single-owner. After a timeout, reopen and inspect the durable frontier before retrying. Live inertial continuation requires independent reinitialization. Preserve SQLite sidecar files during recovery; export a logical snapshot rather than copying an open database.
- The depth route acknowledges only after FULL WAL durability. Passive consumer input alone does not promise a metric visual map. Package-specific notices remain with the SDK.

## Platform and privacy

The standalone iOS app is retired. Recorded DJI data can be used offline. The DJI consumer SDK does not expose raw IMU, raw GNSS, barometer, magnetometer, or verified camera exposure timestamps. See [platform limits](platform-boundary.json).

The SDK accepts host-supplied encoded video. Arrival is receipt time, not exposure proof. There is no automatic remote upload. Inputs require operator opt-in and host authorization. Report security or privacy issues privately to the repository owner.

[Engine scorecard](engine-capability-scorecard.json) · [SDK provenance](software-and-data-manifest.json) · [source inventory](governance-inventory.json) · [MIT license](LICENSE)
