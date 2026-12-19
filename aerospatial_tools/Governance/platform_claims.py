"""Verify a closed, source-backed consumer adapter claim matrix."""

import ast
from pathlib import Path
import re

_DOC = "Docs/Architecture/PLATFORM_BOUNDARY.md"
_README = "README.md"
_ADAPTER = "App/Devices/DJIAdapter.swift"
_RECEIVER = "App/Devices/DJIEncodedVideoReceiver.swift"
_VIDEO = "Observation/Video/VideoPacketPublisher.swift"
_BENCH = "App/Controls/BenchSafety.swift"
_CONFIG = "project.yml"
_FUSION = "aerospatial_tools/Observation/consumer_fusion.py"
_MEASUREMENTS = "aerospatial_tools/HostIO/raw_measurements.py"
_CAM = "aerospatial_tools/Observation/consumer_camera.py"

INPUTS = (_DOC, _README, _ADAPTER, _RECEIVER, _VIDEO, _BENCH, _CONFIG,
          _FUSION, _MEASUREMENTS, _CAM)
_HEADER = "| Capability | DJI consumer adapter | AeroSpatial behavior and limits |"
_DIVIDER = "| --- | --- | --- |"
# The public claims are deliberate allow-listed sentences, not arbitrary prose
# interpreted by a keyword heuristic. Source and behavior are checked separately.
_ROWS = (
    ("Position and velocity", "Fused flight-controller callback", "Ingest as one fused source with separately modeled channel noise and delay; position is not an independent GNSS fix."),
    ("Height", "Fused takeoff-relative altitude", "Carry a local vertical offset or a surveyed takeoff tie; no independent barometric or ellipsoid measurement."),
    ("Body attitude and heading", "Fused flight-controller callback", "Use body attitude and heading as fused observations; do not infer inertial or magnetic samples."),
    ("Gimbal orientation", "Fused gimbal callback", "Apply calibrated moving extrinsics when fresh; reject a stale or missing mount transform."),
    ("Compressed video", "Encoded callback fragments", "Assemble bounded H.264 access units; do not label fragments as frames."),
    ("Callback time", "Host monotonic receipt", "Keep arrival, estimate time and clock evidence distinct; estimate a callback offset only when observable."),
    ("Raw IMU", "Not exposed", "No DJI inertial preintegration; a separate calibrated host IMU may supply independently timed samples."),
    ("Raw GNSS", "Not exposed", "A separate host fix can supply calibrated position and velocity with uncertainty; never duplicate fused telemetry as raw evidence."),
    ("Raw barometer", "Not exposed", "A separate host pressure observation can supply height with declared datum and calibration."),
    ("Raw magnetometer", "Not exposed", "A separate calibrated host bearing can supply heading with declination and uncertainty."),
    ("Camera exposure clock", "Not exposed", "Never promote a callback stamp or estimated offset to a verified exposure timestamp; instrumented hosts can supply independent exposure proof."),
    ("Rolling-shutter metadata", "Not exposed", "Compensation requires independently characterized readout; otherwise report degraded or unverified optical geometry."),
    ("Monocular metric translation", "Not available from monocular video alone", "Refuse metric displacement without admissible independent scale and geometry, such as certified ground constraints and usable parallax."),
    ("Aircraft flight commands", "Not supported", "Engine and SDK remain observational; a separate propeller-removed experimental app build may exercise a guarded bench gimbal operation, disabled in the standard build."),
    ("Physical qualification", "Requires independent device evidence", "Source, SDK compilation, simulation and replay do not verify physical flight, timing, power, or accuracy; use the device evidence gates."),
)

# These probes exercise substitutions and fail-closed behavior independent of
# the documentation. Keeping fully qualified test identities avoids empty green.
_CONSUMER = "ToolkitTests.Observation.test_consumer_observations.ConsumerObservationTests."
EVIDENCE = (
    _CONSUMER + "test_telemetry_observations_affect_pose_and_uncertainty",
    _CONSUMER + "test_offset_fixed_drift_and_jitter",
    _CONSUMER + "test_mount_delay_missing_stale_corrupt_and_epoch",
    _CONSUMER + "test_compressed_monocular_video_keeps_scale_and_exposure_unproven",
    "ToolkitTests.Observation.test_ground_scale.GroundScaleTests.test_missing_or_uncertified_ground_reference_and_orientation",
    "ToolkitTests.Observation.test_raw_measurements.RawMeasurementTests.test_simulated_moving_host_fuses_all_calibrated_channels",
    "ToolkitTests.EngineHost.test_site_recording.SiteRecordingTests.test_undeclared_height_datum_refuses_without_publishing",
    "ToolkitTests.EngineHost.test_site_recording.SiteRecordingTests.test_undeclared_raw_profile_refuses_without_publishing",
    "ToolkitTests.Spatial.test_incremental_camera.IncrementalCameraTests.test_camera_command_rejects_unproven_live_input_and_marks_accepted_replay",
    "ToolkitTests.ExternalHost.test_sensor_modes.SensorModeMatrix.test_declared_replay_mode_rejects_unconsumed_missing_and_conflicting_sensors",
)


def _swift(text):
    # Drop comments and literal messages so wording cannot satisfy a binding
    # probe. These files use ordinary Swift comments and quoted literals.
    return re.sub(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"', " ", text, flags=re.S)


def _squash(text):
    return " ".join(text.split())


def _swift_method(source, keyword):
    start = re.search(r"\bfunc " + keyword + r"\s*\([^\{]+\{", source)
    if not start:
        return ""
    body = start.end()
    brace = 1
    for i in range(body, len(source)):
        brace += (source[i] == "{") - (source[i] == "}")
        if not brace:
            return source[body:i]
    return ""


def _state(source):
    return set(re.findall(r"\bstate\.([A-Za-z_]\w*)\b", source))


def _python_symbols(text):
    tree = ast.parse(text)
    names = set()
    vendor = False
    for node in ast.walk(tree):
        if isinstance(node, (ast.ClassDef, ast.FunctionDef)):
            names.add(node.name)
        if isinstance(node, ast.Import):
            vendor |= any("dji" in alias.name.lower() for alias in node.names)
        if isinstance(node, ast.ImportFrom):
            vendor |= "dji" in (node.module or "").lower()
    return names, vendor


_FALSE_PROSE = re.compile(
    r"\bphysical DJI flight (?:is |has been )?(?:fully )?(?:verified|validated|qualified)\b"
    r"|\bDJI (?:adapter|consumer SDK) (?:provides|exposes) (?:verified )?(?:raw|camera exposure)\b"
    r"|\b(?:engine|SDK) (?:issues|sends) (?:aircraft )?flight.control commands\b",
    re.I,
)


def verify(root):
    """Return source/document results; the public gate also runs EVIDENCE."""
    root = Path(root)
    failures = []
    contents = {}
    for name in INPUTS:
        try:
            contents[name] = (root / name).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            failures.append(f"missing-or-damaged:{name}")
            contents[name] = ""
    doc = contents[_DOC]
    table = tuple(line.strip() for line in doc.splitlines() if line.lstrip().startswith("|"))
    expected = (_HEADER, _DIVIDER, *("| " + " | ".join(row) + " |" for row in _ROWS))
    if table != expected:
        failures.append("platform-matrix")
    prose = _squash("\n".join(line for line in doc.splitlines() if not line.startswith("|")))
    if _FALSE_PROSE.search(prose):
        failures.append("platform-prose")
    readme = _squash(contents[_README])
    if not all(part in readme for part in (
        "**An embeddable civilian spatial sensing and mapping engine.**",
        "aligns timestamped video, telemetry, IMU, and other observations",
        "orientation, trajectories, and maps", "through the SDK; Studio is for viewing",
        "observes and does not issue aircraft flight-control commands",
        "does not expose raw IMU, raw GNSS, barometer, magnetometer, or verified camera exposure timestamps",
        "(Docs/Architecture/PLATFORM_BOUNDARY.md)",
    )) or _FALSE_PROSE.search(readme):
        failures.append("readme-positioning")

    adapter = _swift(contents[_ADAPTER])
    flight = _swift_method(adapter, "flightController")
    mount = _swift_method(adapter, "gimbal")
    fused = {"aircraftLocation", "altitude", "attitude", "isFlying", "velocityX", "velocityY", "velocityZ"}
    if not (re.search(r"\bextension DJIAdapter: DJIFlightControllerDelegate\s*\{", adapter)
            and _state(flight) == fused
            and "ProcessInfo.processInfo.systemUptime" in flight
            and "enqueue(fc, received, .flight(" in flight
            and _state(mount) == {"attitudeInDegrees", "yawRelativeToAircraftHeading"}
            and "ProcessInfo.processInfo.systemUptime" in mount
            and "enqueue(gimbal, received, .mount(" in mount):
        failures.append("fused-callback-fields")

    receiver = _swift(contents[_RECEIVER])
    callback = _squash(_swift_method(receiver, "videoFeed"))
    if not ("DJIVideoFeedListener" in receiver
            and "didUpdateVideoData videoData: Data" in receiver
            and "publisher.receive(videoData, receivedAtNanoseconds: DispatchTime.now().uptimeNanoseconds)" in callback
            and not re.search(r"\bvideoFeed\s*\.", callback)):
        failures.append("video-callback-provenance")

    video = _swift(contents[_VIDEO])
    quality = re.findall(r"\b(?:var|let) quality:\s*SpatialQuality\s*=\s*\[([^\]]+)\]", video)
    if (not quality or any(set(item.replace(" ", "").split(",")) != {".valid", ".clockEstimated", ".lowConfidence"}
                           for item in quality)
            or "H264AccessUnitAssembler()" not in video or "clockDomain: receiptClockDomain" not in video):
        failures.append("video-clock-quality")

    bench = _squash(_swift(contents[_BENCH]))
    guard = "#if AEROSPATIAL_EXPERIMENTAL_BENCH return true #else return false #endif"
    command = r"\.\s*(?:startTakeoff|startLanding|startGoHome|cancelGoHome|setVirtualStickModeEnabled|sendVirtualStickFlightControlData|setFlightMode|turnOnMotors|turnOffMotors|sendFlightControlData)\s*\("
    if (guard not in bench or "AEROSPATIAL_EXPERIMENTAL_BENCH" in contents[_CONFIG]
            or "BenchSafety.allowsExperimentalGimbal" not in adapter
            or "guard pitchAuthorized," not in adapter or re.search(command, adapter + receiver)):
        failures.append("passive-control")

    try:
        for path, expected_names in (
            (_FUSION, {"ConsumerFusion", "observe_raw_many"}),
            (_MEASUREMENTS, {"GnssFix", "PressureObservation", "MagneticHeading", "RawObservationModel"}),
            (_CAM, {"PassiveCameraEngine", "frame"}),
        ):
            names, vendor = _python_symbols(contents[path])
            if vendor or not expected_names <= names:
                failures.append(f"neutral-engine:{path}")
    except SyntaxError:
        failures.append("neutral-engine:invalid-source")
    return dict(passed=not failures, failed=failures, rows=max(0, len(table) - 2),
                hardware_attested=False)
