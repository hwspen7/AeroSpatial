# AeroSpatial

**An embeddable civilian spatial sensing and mapping engine.**



![Swift](https://img.shields.io/badge/Swift-6%20%2F%205.9%2B-F05138?logo=swift&logoColor=white)
![C++](https://img.shields.io/badge/C%2B%2B-17-00599C?logo=cplusplus&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Tests](https://img.shields.io/badge/Portable_Tests-Verified-16A34A)
![Safety](https://img.shields.io/badge/Flight_Commands-Not_Implemented-16A34A)
![License](https://img.shields.io/badge/License-MIT-8B5CF6)

AeroSpatial aligns timestamped video, telemetry, IMU, and other observations
when those inputs are available, and fuses them into device position,
orientation, trajectories, and maps. Third-party applications integrate
through the SDK; Studio is for viewing results and diagnosing sessions.
The engine observes and does not issue aircraft flight-control commands.

Recorded DJI Mavic Air 2 video and telemetry can be analyzed offline. The DJI consumer SDK does not expose raw IMU, raw GNSS, barometer, magnetometer, or verified camera exposure timestamps. Independently instrumented host platforms can provide their own
calibrated sensors; the portable core does not depend on DJI.

The C++ runtime provides the native bus, synchronization, and numerical
primitives behind a C interface. Swift provides portable sensor contracts and host APIs. The Python toolkit provides visual reconstruction and
replay, diagnostics, and mapping services. The
[Linux visual SDK companion](Docs/Development/VISUAL_SDK.md) exposes online poses
and maps to C applications without a system Python installation. The separate
worker bundles its runtime; the native SDK interface stays compatible. The
[platform capability boundary](Docs/Architecture/PLATFORM_BOUNDARY.md) lists
what each input can establish and what requires independent evidence.

[Studio](Studio/index.html) · [Build and install](Docs/Development/DEVELOPMENT.md) · [Acceptance criteria](acceptance-criteria.md) · [Security](SECURITY.md)

## Run the foundation without an aircraft

The supported desktop macOS SDK line is **macOS Golden Gate 27 on Apple silicon**, with a 27.0 deployment floor. Older macOS versions and Intel Macs are outside this SDK support contract. The newest stable patch and the minimum runtime have separate acceptance evidence. This policy does not change the iOS deployment target.

**On supported macOS or Linux, with Swift 5.9+, CMake 3.16+, a C++17 compiler and Python 3.10+:**

SDK qualification and packaging also require the security backport for
[tarfile extraction filters](https://docs.python.org/3.10/library/tarfile.html#extraction-filters):
use the latest Python 3.10 patch release (at least CPython 3.10.12), or a
supported newer minor with that security update. This does not change the
Python package's Python 3.10 minimum. Run the release-tool compatibility
check from the repository root with
`python -m unittest ToolkitTests.Packaging.test_release_python_floor -v`.


### No-extras offline demo

From the repository root, these commands use Python 3.10+ and the standard
library only. They inspect a checked-in fixture and do not run the regression suite.

POSIX shell (Linux/macOS):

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

Use a fresh Python 3.11 environment for the locked test profile. This profile
adds mapping, OpenCV, privacy, model inference, and SDK build dependencies;
the no-extras demo does not install them. Activate the environment as shown
in the [development guide](Docs/Development/DEVELOPMENT.md#editable-cli-installation),
then run:

```sh
python -m pip install --require-hashes --only-binary=:all: -r Scripts/Dependencies/runtime.lock
python -m pip install --no-deps --no-build-isolation -e .
./Scripts/run-checks.sh
```

Windows uses the same Python lock; run `Scripts/Run-Checks.ps1` for the
native and strict Python checks on that platform. For the CUDA software
simulation CI profile, use `Scripts/Dependencies/cuda.lock` as documented in
its workflow. The strict Python gate runs all required suites with native
probes and rejects zero tests, failures, errors, expected failures and skips.
To reproduce the dependency-free demo and strict Python suite in two fresh
environments on the host, run `audit-gate documented-quickstart`. Other
language and device workflows retain their own acceptance gates.

Alternatively, run individual Swift or native checks independently:

```bash
# Swift and the embedded C++ kernel
swift test
swift run aerospatial-replay Fixtures/session.jsonl

# Pure C++ release build
cmake -S Kernel -B build-native -DCMAKE_BUILD_TYPE=Release
cmake --build build-native --parallel
ctest --test-dir build-native --output-on-failure

swift run aerospatial-scenario /tmp/swift-loop.jsonl 5 42 2
PYTHONPATH=. python3 -m aerospatial_tools validate /tmp/swift-loop.jsonl
```

On Windows, run `pwsh -File Scripts/Run-Checks.ps1` with the locked developer dependencies installed. It builds and loads the shared C SDK and all probes, runs the Release C++ and strict Python suites without skips, and owns an isolated temporary workspace. Missing tools, dependencies, or artifacts fail the command. The native Swift package is supported on Linux/macOS; the standalone iOS app is retired.

The MIT license is in [LICENSE](LICENSE). Older explanatory material is available in Git history.
