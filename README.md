# AeroSpatial

**An embeddable civilian spatial sensing and mapping engine.**

AeroSpatial aligns timestamped video with telemetry. Calibrated host IMU and other observations support metric estimation. Integrate through the SDK. Studio is for viewing local results.

## Capabilities

| Component | Scope |
| --- | --- |
| Motion estimation | Camera orientation and trajectories from time-aligned observations. |
| Spatial mapping | Local 3D maps from independently scaled geometry. |
| Visual tracking | Multi-frame landmark tracking with geometric verification. |
| Map refinement | Evidence-gated loop closure with a reversible constraint ledger. |
| Runtime | Native C interface with an isolated visual worker for Linux x86-64. |

## Recorded-flight evaluation

Offline analysis of a DJI recording. The coordinate frame is provisional; withheld DJI positions are a consistency reference rather than independent ground truth.

### Spatial reconstruction

24,580 transferred landmark identifiers in a provisional 3D reconstruction.

![Sparse 3D reconstruction with camera trajectory](Assets/01_global_reconstruction.png)

### Trajectory estimation

403 provisional camera poses evaluated against 135 withheld telemetry positions.

![Camera trajectory with horizontal and vertical residuals](Assets/02_camera_trajectory.png)

### Visual tracking

1,361 landmarks observed across multiple frames of a selected segment.

![Image-space feature tracks and observation coverage](Assets/03_visual_feature_tracks.png)

### Map connectivity

89 → 72 connected components across 106 fragments in a connectivity review. This measures co-membership rather than verified global geometry.

![Fragment connectivity before and after the review](Assets/04_map_connectivity.png)

### Temporal alignment

Fixed-span validation achieved a 95th-percentile reprojection error of 0.90 px against a 2 px gate.

![Time-offset estimation and held-out reprojection analysis](Assets/05_timing_and_validation.png)

## Installation

Python 3.10+ supports the offline tools. Start from the repository root.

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

## Native SDK

Build the shared C ABI library with CMake 3.16+ and a C++17 compiler.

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

## Platform boundaries

The engine observes and does not issue aircraft flight-control commands. The standalone iOS app is retired. DJI recordings remain supported for offline analysis.

The DJI consumer SDK does not expose raw IMU or raw GNSS. It does not expose barometer or magnetometer measurements. Verified camera exposure timestamps are also unavailable. See [platform limits](platform-boundary.json).

The SDK accepts host-supplied encoded video. There is no automatic remote upload. Inputs require operator opt-in and host authorization. Software checks do not qualify physical hardware.

## Resources

[Studio](Studio/index.html) · [Engine scorecard](engine-capability-scorecard.json) · [SDK provenance](software-and-data-manifest.json) · [source inventory](governance-inventory.json)

Report security or privacy issues privately to the repository owner. Keep credentials and sensitive recordings out of public issues.

[MIT license](LICENSE)
