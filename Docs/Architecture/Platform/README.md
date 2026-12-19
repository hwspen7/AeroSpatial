# Platform capability boundary

Scope: the current passive DJI Mavic Air 2 mobile SDK adapter, not every
aircraft or SDK product. The core does not depend on DJI. Independently
instrumented hosts can use calibrated camera and IMU sources and optional
GNSS, pressure, and magnetic observations when they provide the required
clock, calibration, and uncertainty. The following matrix is checked against
the adapter, the core, and executed software evidence.

| Capability | DJI consumer adapter | AeroSpatial behavior and limits |
| --- | --- | --- |
| Position and velocity | Fused flight-controller callback | Ingest as one fused source with separately modeled channel noise and delay; position is not an independent GNSS fix. |
| Height | Fused takeoff-relative altitude | Carry a local vertical offset or a surveyed takeoff tie; no independent barometric or ellipsoid measurement. |
| Body attitude and heading | Fused flight-controller callback | Use body attitude and heading as fused observations; do not infer inertial or magnetic samples. |
| Gimbal orientation | Fused gimbal callback | Apply calibrated moving extrinsics when fresh; reject a stale or missing mount transform. |
| Compressed video | Encoded callback fragments | Assemble bounded H.264 access units; do not label fragments as frames. |
| Callback time | Host monotonic receipt | Keep arrival, estimate time and clock evidence distinct; estimate a callback offset only when observable. |
| Raw IMU | Not exposed | No DJI inertial preintegration; a separate calibrated host IMU may supply independently timed samples. |
| Raw GNSS | Not exposed | A separate host fix can supply calibrated position and velocity with uncertainty; never duplicate fused telemetry as raw evidence. |
| Raw barometer | Not exposed | A separate host pressure observation can supply height with declared datum and calibration. |
| Raw magnetometer | Not exposed | A separate calibrated host bearing can supply heading with declination and uncertainty. |
| Camera exposure clock | Not exposed | Never promote a callback stamp or estimated offset to a verified exposure timestamp; instrumented hosts can supply independent exposure proof. |
| Rolling-shutter metadata | Not exposed | Compensation requires independently characterized readout; otherwise report degraded or unverified optical geometry. |
| Monocular metric translation | Not available from monocular video alone | Refuse metric displacement without admissible independent scale and geometry, such as certified ground constraints and usable parallax. |
| Aircraft flight commands | Not supported | Engine and SDK remain observational; a separate propeller-removed experimental app build may exercise a guarded bench gimbal operation, disabled in the standard build. |
| Physical qualification | Requires independent device evidence | Source, SDK compilation, simulation and replay do not verify physical flight, timing, power, or accuracy; use the device evidence gates. |

Run `audit-gate platform-boundary` at the repository root. It checks this
matrix, README positioning, the Swift callback and video-clock bindings, core
decoupling, and existing executable replay, degradation, sensor and
provenance probes. It never awards physical qualification.
See [device acceptance](../../Safety/HARDWARE_TEST_PLAN.md) and
[passive capture](../../DeviceAcceptance/consumer-capture.md).

The [DJI flight-controller state documentation](https://developer.dji.com/api-reference/ios-api/Components/FlightController/DJIFlightController_DJIFlightControllerCurrentState.html)
lists the location, relative altitude, attitude, and velocity fields used here.
The [DJI video listener signature](https://developer.dji.com/api-reference/ios-api/BaseClasses/DJIVideoFeeder_DJIVideoFeed.html)
delivers encoded data, not an exposure timestamp. These vendor interfaces
describe the inputs; the checked adapter and evidence above define this
project's support.
