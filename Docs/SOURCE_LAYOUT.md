# AeroSpatial source layout

All tracked files use at most **two directory levels below the repository root**.
Files are grouped by responsibility rather than by delivery phase.

## Major folders

- `Core/<Area>/`: portable Swift contracts, native interop, geometry, timing, safety, storage and algorithms.
- `Tests/<Area>/`: portable Swift tests. Tests that locate root fixtures must account for their two-level source directory.
- `Kernel/<Area>/`: native C++ source in `Bus`, `Geometry`, `Estimation`, `Runtime` and `Video`. `Kernel/Tools/` contains benchmarking and probe executables.
- `Kernel/include/`: the stable public C ABI headers. This folder intentionally retains all 15 public headers so the Swift/C++ integration ABI does not change.
- `NativeTests/<Area>/`: C++ tests with a shared test header at the root of the test tree.
- `aerospatial_tools/<Area>/`: offline Python implementation, split into functional groups. `aerospatial_tools/__init__.py` extends Python's module search path to these bundled subpackages so existing imports such as `aerospatial_tools.cli`, `aerospatial_tools.frames`, and `aerospatial_tools.evidence_pipeline` still resolve.
- `ToolkitTests/<Area>/`: recursive Python unittest packages grouped by domain.
- `Docs/<Area>/`: architecture, development, validation, safety and reports, with related relative links updated.
- `Compatibility/`: the separate SwiftPM umbrella target that preserves the public `AeroSpatialCore` import.
- `Studio/Sources/`: host ingestion and replay frontiers.
- `Studio/Diagnostics/`: device admission, clock binding, and diagnostic history.
- `Studio/Checks/`: browser and data-contract checks. Public pages and the server launcher stay at the Studio root.
- `Core/Estimation/`: inertial estimation, separate from transforms and event contracts.
- `Demo/`: separate simulation, perception, cueing, and tracking examples.
- `Commands/`: the replay, scenario and benchmark executable entry points.
- `Fixtures/`: stable recorded and synthetic test input files.
- `Scripts/`: cross-platform test scripts and layout verification.

## Build contracts

- `Package.swift` defines the Swift and C++ targets; `Kernel/CMakeLists.txt` enumerates native source and test paths.
- `pyproject.toml` is the installable Python project's build definition. Install with `python -m pip install -e .` or an extras group such as `'.[vision,privacy]'`.
- `PYTHONPATH=.` makes the Python tooling available from the repository root without installation.
- `python Scripts/check-layout.py` checks depth and dynamic C++ source/test registration. See [native runtime quality](Development/NATIVE_QUALITY.md) for budget, clock, ABI, Fuzzing, TSAN, latency and estimator contracts.
- GitHub Actions runs Swift, C++, Python and SDK packaging checks. Software CI cannot substitute for AirPods and Mavic Air 2 hardware acceptance.

Do not create nested third-level folders. There is no fixed file-count limit per directory. Public ABI headers and import paths should only change through a separate compatibility-reviewed migration.

## Swift products for independent hosts

| Product and import | Responsibility |
| --- | --- |
| `AeroSpatialPortableCore` | Native-backed geometry and estimation, host topic IDs and queue policies, explicit clocks, timing, frame and video primitives, and schema-selected journal and record operations. Depends only on the portable native kernel. |
| `AeroSpatialObservation` | Legacy observation topics and clock aliases, passive source profiles, observation encoders and health, callback adapters, and observation-specific diagnostic and privacy schemas. |
| `AeroSpatialDemo` | Simulator scenarios and application-level presentation, advisory and safety policies. The standalone scenario executable uses this product. |
| `AeroSpatialCore` | Source-compatible umbrella that re-exports the three products for the existing app and SDK clients. It intentionally includes device and demo symbols. Rebuild existing Swift clients; this is not a Swift binary-ABI promise. |

New hosts should depend on only `.product(name: "AeroSpatialPortableCore", package: "AeroSpatial")`.
[The independent example](../Examples/SDKLanguage/portable_host.swift) defines its own
topic enum and clock IDs. It creates a `TopicBus` with an explicit set of
`TopicConfiguration` values and selects a queue limit, payload limit and overflow
policy per topic. Its graph opens with an explicit clock registration list.
The SDK does not infer clock calibration from registration. The three legacy
numerical clock values remain reserved, with their old aliases available in
the observation adapter.

Pass a receipt clock to the observation callback adapter when the source does
not use the historical host-uptime domain. Generic encoded-frame ingress asks
for the target topic and uses the explicit provenance on every frame.
Recorded `aircraft-body` metadata is translated to `rig-body` at capture intake;
rigid numeric extrinsics remain required by the camera paths.

A portable host chooses the fields of a named `SessionRedaction.Schema` or uses
the generic journal and bounded replay without sharing any fields. The old
observation privacy policy and iPhone resource trace are in the observation
product. Offline Python clients can pass an explicit `TopicCatalog` to
`TransportPacket.from_dict`, `read_bus_envelopes` and `BusAudit`, and a named
`AuditSchema` to `audit_session`. Observation presets remain the default only at
the existing compatibility entry points.

Build the C++ SDK without the standalone engine demo with
`-DAEROSPATIAL_BUILD_ENGINE_DEMO=OFF -DBUILD_TESTING=OFF`. The default still
builds the existing demo; enabling tests always builds and runs the native demo
regression.

Run `audit-gate core-only-package` from the repository root. The gate builds
the independent host in an empty temporary SwiftPM workspace, refuses device
and demo modules in its dependency graph, links the native library, and
executes registered clock, topic, resource, and overflow contracts.
