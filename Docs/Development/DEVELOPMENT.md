# Development guide

## Tools

- C++17 with CMake 3.16+ (Linux/macOS/MSVC Windows)
- Swift toolchain 5.9+ for the portable core (CI uses Swift 6.2)
- Python 3.10+ (offline tooling intentionally has no runtime package dependencies)
- Xcode 15+ and XcodeGen on macOS for native iOS application compilation
- Optional, separately licensed DJI MSDK iOS V4 + DJI App Key for experimental hardware integration

## Quick checks

```bash
./Scripts/run-checks.sh
```

On Windows, use `Scripts/Run-Checks.ps1` for C++ and Python. Native iOS builds require macOS. See the [README regression setup](../../README.md#run-the-foundation-without-an-aircraft) for the full test dependencies; the editable installation below installs only the base command-line package.

### Editable CLI installation

Run from the repository root containing `pyproject.toml`, in a fresh virtual
environment. Installing the base CLI requires build tooling from your configured
Python package index, but installs no third-party runtime dependencies.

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

If your Windows host does not allow activation scripts, invoke the environment
directly without changing the execution policy:
`& .\.venv\Scripts\python.exe -m pip install -e .`, then run
`& .\.venv\Scripts\aerospatial.exe --help` and
`& .\.venv\Scripts\aerospatial-device-kit.exe --help`.

From the repository root, `audit-gate documented-editable-install` repeats
the installation in a new temporary environment and runs both executables
outside the repository to verify the editable installation.

## Modular code rules

- Each module should have a single reason to change. Aim for **fewer than 200 lines per source file**, extracting extensions, adapters, structs and independent tests instead of building monoliths.
- Source and code comments use English. Prefer precise physical units in names and API contracts.
- C++ module public functions are exported through `aerospatial_native.h` as a stable C ABI. Do not expose STL types, exceptions, raw pointers to owned memory or hardware dependencies across the Swift boundary.
- Avoid app-framework imports in the portable `AeroSpatialCore` target. SwiftUI, CoreMotion, CoreLocation and DJI APIs belong under `App` or `App`.
- Python may consume recording files, but must not become a dependency of the on-device control loop.
- A new device adapter must declare capabilities, timestamp provenance, simulator support and specific fail-closed behavior.
- Each new numerical operation needs a native test, a Swift integration test, and a Python parity case when cross-language behavior matters.
- Use `FrameGraph` for explicit transforms rather than implicit world/head assumptions, and `GimbalCommandGate` for every gimbal output path.
- Add quality rules through the explicit Python audit protocol without auto-importing executable code from recordings.
- For any publicly shared sample, use `sanitize` and manually inspect the export for custom location-like fields.

## iOS simulation compilation

```bash
brew install xcodegen
xcodegen generate
xcodebuild -project AeroSpatial.xcodeproj -scheme AeroSpatial \
  -configuration Debug -sdk iphonesimulator \
  -destination 'generic/platform=iOS Simulator' CODE_SIGNING_ALLOWED=NO build
```

The `ios-manual.yml` workflow offers a manual GitHub-hosted macOS compile check after publishing. It is **not evidence of physical accessory or SDK operation**. When linking the optional DJI CocoaPod, generate the `.xcodeproj` before `pod install`, then open the `.xcworkspace`.

## Hardware output safety

The standard iOS binary cannot send live DJI gimbal commands. A developer experimenting with an aircraft **on a bench, without propellers, with motors stopped**, may explicitly add `AEROSPATIAL_EXPERIMENTAL_BENCH` to the Xcode target's `SWIFT_ACTIVE_COMPILATION_CONDITIONS` **for a local dedicated build only**. Do not commit that flag to `project.yml`, distribute such a build or use it in flight. The live path still requires fresh genuine AirPods samples, camera calibration, an operator confirmation, and a nonflying connected aircraft. See `HARDWARE_TEST_PLAN.md` before enabling the flag.

## Pull requests

Document the invariant being changed, include tests for invalid timestamps or inputs, include regression fixtures where applicable and state which execution environment was actually used. Do not describe an SDK interface as hardware validated without a model/firmware/Xcode/iOS evidence log.

## Reproducible scenario and release-quality checks

```bash
swift run aerospatial-scenario /tmp/swift-scenario.jsonl 5 42 2
PYTHONPATH=. python3 -m aerospatial_tools validate /tmp/swift-scenario.jsonl
PYTHONPATH=. python3 -m aerospatial_tools audit /tmp/swift-scenario.jsonl
PYTHONPATH=. python3 -m aerospatial_tools simulate /tmp/python-sim.jsonl --seconds 5 --seed 42
PYTHONPATH=. python3 -m aerospatial_tools gate /tmp/python-sim.jsonl \
  --profile Quality/simulator.json
```

The additional CLI arguments after the Swift output path specify seconds, seed and the optional dropout-start second. Neither executable connects to actual aircraft hardware.


### Python import compatibility

The original flat module name (for example, `aerospatial_tools.graph_sdk`)
is canonical for each implementation. Its owning subsystem path
(`aerospatial_tools.Integration.graph_sdk`) returns the same module object,
including its classes, exceptions and patched globals. This permits old
pickles and both ordinary import spellings without executing the module
twice. Both the flat and grouped command paths support `python -m`.

Keep flat basenames unique when adding implementations. The legacy
`Data.audit_rules` compatibility wrapper remains the flat owner of
`audit_rules`; it re-exports the actual rule classes from the separate
observation implementation.

`audit-gate installed-import-identity` builds one wheel offline and checks
both import orders, exception handling, reload, pickle compatibility,
patched globals and command entry points in a fresh isolated environment.

### Camera worker boundaries

`CameraService.request_framing` owns bounded line framing and the command names;
`CameraService.tracking` owns immutable tracking-state transitions;
`CameraService.commit` owns checkpoint generation and resource checks.
The camera adapter binds those pieces to the estimator and SQLite catalog
through per-request handlers. Keep initialization, dispatch and each handler
under 32 syntax-tree branches (including nested control flow within that
handler), less than half the audited 69-branch request function. The gate
checks both the dependency boundaries and the behavior/rollback suite:

```sh
audit-gate camera-service-boundaries
```
