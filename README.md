# AeroSpatial

**An embeddable civilian spatial sensing and mapping engine.**

AeroSpatial aligns timestamped video, telemetry, IMU, and other observations to estimate orientation, trajectories, and maps. Integrate through the SDK; Studio is for viewing and diagnosing results. The engine observes and does not issue aircraft flight-control commands.

The standalone iOS App is retired. Recorded DJI data can be used offline. The DJI consumer SDK does not expose raw IMU, raw GNSS, barometer, magnetometer, or verified camera exposure timestamps. See [platform limits](platform-boundary.json).

## Install

From the repository root:

Linux and macOS (POSIX shell):

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
aerospatial --help
aerospatial-device-kit --help
```

Windows (PowerShell):

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
aerospatial --help
aerospatial-device-kit --help
```

### No-extras offline demo

From the repository root, Python 3.10+ and its standard library are enough.

POSIX:

```sh
python -m aerospatial_tools validate Fixtures/session.jsonl
python -m aerospatial_tools report Fixtures/session.jsonl
```

PowerShell (Windows):

```powershell
python -m aerospatial_tools validate Fixtures/session.jsonl
python -m aerospatial_tools report Fixtures/session.jsonl
```


### Full strict regression

Use a fresh Python 3.11 environment, then run:

```sh
python -m pip install --require-hashes --only-binary=:all: -r Scripts/Dependencies/runtime.lock
python -m pip install --no-deps --no-build-isolation -e .
./Scripts/run-checks.sh
```

On Windows, use the same lock and run `pwsh -File Scripts/Run-Checks.ps1`. Open [Studio](Studio/index.html) to view local results. Swift and C++ build requirements and macOS binary support are separate from the offline Python demo: Swift 5.9+, CMake 3.16+, a C++17 compiler, and Apple silicon macOS 27+ for the published macOS SDK. Python archive qualification requires tarfile extraction filters (CPython 3.10.12 or newer with the backport).

## Visual SDK

The Linux x86-64 visual SDK ships its own isolated worker and Python runtime. The C host does not install Python.

```sh
cc -std=c11 -O2 -I PACKAGE/include PACKAGE/share/aerospatial/host.c PACKAGE/lib/libaerospatial_visual.a -lm -o visual-sdk-host
./visual-sdk-host /absolute/PACKAGE /absolute/writable-empty-directory
```

- Use the installed `aerospatial_visual.h`. Supported modes: `depth`, `depth-imu`, `stereo-imu`, and `passive`. Supply calibrated host timing; receipt time is not exposure proof.
- Calls are synchronous and single-owner. After a timeout, reopen and inspect the durable frontier before retrying. Live inertial continuation requires independent reinitialization. Preserve SQLite sidecar files during recovery; export a logical snapshot rather than copying an open database.
- The depth route acknowledges only after FULL WAL durability. Passive consumer input alone does not promise a metric visual map. Package-specific notices remain with the SDK.

## Checks and security

[Acceptance policy](acceptance-policy.json) · [Engine scorecard](engine-capability-scorecard.json) · [SDK provenance](software-and-data-manifest.json) · [source inventory](governance-inventory.json)

The SDK accepts host-supplied encoded video. Arrival is receipt time, not exposure proof. There is no automatic remote upload. Inputs require operator opt-in and host authorization.

Report security or privacy issues privately to the repository owner. Do not post credentials, precise coordinates, aircraft identifiers, or private recordings. The project is observational research software, not flight-control software. Software checks do not qualify physical hardware.

[MIT license](LICENSE)
