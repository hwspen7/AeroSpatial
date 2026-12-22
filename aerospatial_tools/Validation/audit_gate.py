"""Source-checkout acceptance commands with nonzero status on incomplete evidence."""

import argparse
import contextlib
import json
import platform
import runpy
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import unittest

from aerospatial_tools.Governance.platform_claims import EVIDENCE as _PLATFORM_EVIDENCE


_CONTRACTS = {
    "platform-boundary": ("ToolkitTests.Governance.test_platform_claims", *_PLATFORM_EVIDENCE),
    "installed-import-identity": ("ToolkitTests.Packaging.test_installed_import_identity",),
    "camera-service-boundaries": (
        "ToolkitTests.CameraService.test_service_boundaries",
        "ToolkitTests.Spatial.test_incremental_camera",
        "ToolkitTests.Spatial.test_camera_checkpoint",
        "ToolkitTests.Mapping.test_tracking_recovery",
    ),
    "host-data-policy": ("ToolkitTests.ExternalHost.test_host_data_policy",),
    "regional-policy": ("ToolkitTests.Governance.test_regional",),
    "studio-external-source": ("ToolkitTests.StudioContracts.test_external_sources", "Studio.Checks.host_live_check"),
    "studio-host-replay-frontier": ("Studio.Checks.host_frontier_check",),
    "cross-rig-map": ("ToolkitTests.Mapping.test_cross_rig_map",),
    "scheduler-wall-deadline": (
        "ToolkitTests.RuntimeSafety.test_scheduler_wall_deadline",
        "ToolkitTests.Integration.test_accelerator_scheduler",
        "ToolkitTests.Runtime.test_contained_inference_worker",
    ),
    "sensor-mode-matrix": ("ToolkitTests.ExternalHost.test_sensor_modes",),
    "sequence-truth-method": (
        "ToolkitTests.Mapping.test_sequence_truth",
        "ToolkitTests.Mapping.test_photometric_tracking",
        "ToolkitTests.Mapping.test_public_corpus_intake",
        "ToolkitTests.Mapping.test_tumvie_public_adapter",
    ),
    "exposure-clock-contract": (
        "ToolkitTests.Spatial.test_incremental_camera",
        "ToolkitTests.Integration.test_production_capture_sync",
    ),
    "map-revision-rollback": ("ToolkitTests.Storage.test_online_relocalization_and_merge",),
    "documented-python-support": ("ToolkitTests.Packaging.test_release_python_floor",),
    "imu-clock-contract": (
        "ToolkitTests.Integration.test_production_capture_sync.ProductionCaptureSyncTests.test_inertial_clock_contract_corrects_offset_drift_and_rejects_before_commit",
        "ToolkitTests.Integration.test_production_capture_sync.ProductionCaptureSyncTests.test_inertial_enrollment_refuses_forged_holdout_and_reused_camera_clock",
    ),
    "tracking-recovery": ("ToolkitTests.Mapping.test_tracking_recovery",),
    "external-host": ("ToolkitTests.ExternalHost.test_headless_installed_host",),
    "studio-diagnostic-history": (
        "ToolkitTests.StudioContracts.test_diagnostic_history", "Studio.Checks.history_check",
    ),
    "studio-session-rotation": ("ToolkitTests.Integration.test_studio_live_device",),
    "focused-test-enforcement": ("ToolkitTests.Transport.test_audit_gate",),
}
_CONTRACT_EXPECTED = {
    "platform-boundary": 17,
    'installed-import-identity': 1,
    'camera-service-boundaries': 44,
    'host-data-policy': 7,
    'regional-policy': 4,
    'studio-external-source': 6,
    'studio-host-replay-frontier': 7,
    'cross-rig-map': 5,
    'scheduler-wall-deadline': 25,
    'sensor-mode-matrix': 8,
    'sequence-truth-method': 20,
    'exposure-clock-contract': 20,
    'map-revision-rollback': 13,
    'documented-python-support': 2,
    'imu-clock-contract': 2,
    'tracking-recovery': 8,
    'external-host': 1,
    'studio-diagnostic-history': 4,
    'studio-session-rotation': 5,
    'focused-test-enforcement': 9,
}
_TIMING_NATIVE_CASES = {
    "reconnect-clock-generation": ("native_temporal_join", "native_temporal_join_reconnect"),
    "temporal-reordering": ("native_temporal_reordering",),
}

_TEST_MODULE = re.compile(r"ToolkitTests(?:\.[A-Za-z_][A-Za-z0-9_]*)+\Z")


def _test_contract(names, *, expected_count=None):
    with contextlib.redirect_stdout(sys.stderr):
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromNames(names)
    return run_required_suite(suite, expected_count=expected_count)


def run_required_suite(suite, *, expected_count=None):
    """Report actual execution and fail closed for any unmet coverage."""
    count = suite.countTestCases()
    with contextlib.redirect_stdout(sys.stderr):
        result = unittest.TextTestRunner(stream=sys.stderr, verbosity=2).run(suite)
    expected = count if expected_count is None else expected_count
    accepted = bool(
        expected and count == result.testsRun == expected
        and result.wasSuccessful() and not result.skipped and not result.expectedFailures
    )
    print(json.dumps(dict(
        passed=accepted, expected=expected, discovered=count, run=result.testsRun,
        skipped=len(result.skipped), failures=len(result.failures), errors=len(result.errors),
        expected_failures=len(result.expectedFailures),
    ), sort_keys=True))
    return 0 if accepted else 1


_XCTEST_COUNT = re.compile(r"Executed (\d+) tests?, with (?:(\d+) tests? skipped and )?(\d+) failures")
_CTEST_COUNT = re.compile(r"100% tests passed(?:, 0 tests failed)? out of (\d+)")


def _focused_tool(args):
    if args.expected_count < 1:
        raise ValueError("expected test count must be positive")
    if args.command == "strict-swift":
        command = ["swift", "test", "--filter", args.filter]
        output_pattern = _XCTEST_COUNT
    else:
        command = ["ctest", "--test-dir", str(args.build_dir), "--output-on-failure", "-R", args.filter]
        if args.config:
            command.extend(("-C", args.config))
        if args.repeat:
            command.extend(("--repeat", args.repeat))
        output_pattern = _CTEST_COUNT
    try:
        result = subprocess.run(command, text=True, capture_output=True, timeout=360)
    except (OSError, subprocess.TimeoutExpired) as error:
        print(json.dumps(dict(passed=False, expected=args.expected_count, failure=str(error)), sort_keys=True))
        return 1
    output = result.stdout + result.stderr
    sys.stderr.write(output)
    matches = output_pattern.findall(output)
    if args.command == "strict-swift":
        total = max((int(case[0]) for case in matches), default=0)
        clean = all(not int(case[1] or 0) and not int(case[2]) for case in matches)
        clean &= re.search(r"Test Case [^\n]+ skipped", output) is None
    else:
        total = int(matches[-1]) if matches else 0
        clean = re.search(r"(?:\*\*\*Skipped|\(Not Run\)|No tests were found)", output, re.I) is None
    passed = bool(result.returncode == 0 and clean and total == args.expected_count)
    print(json.dumps(dict(passed=passed, expected=args.expected_count, run=total, skips_or_failures=not clean,
                          runner_exit=result.returncode), sort_keys=True))
    return 0 if passed else 1


def _app_retention():
    import os
    from tempfile import TemporaryDirectory

    with TemporaryDirectory(prefix="app-retention-") as temporary:
        try:
            result = subprocess.run(
                ["swift", "test", "--scratch-path", str(Path(temporary) / "build"), "--jobs", "2",
                 "--filter", "AppRetentionTests"], capture_output=True, text=True, timeout=360,
                env=dict(os.environ, CLANG_MODULE_CACHE_PATH=str(Path(temporary) / "module-cache"),
                         XDG_CACHE_HOME=str(Path(temporary) / "cache")),
            )
        except (OSError, subprocess.SubprocessError) as error:
            print(error, file=sys.stderr)
            return 1
    sys.stderr.write(result.stderr + result.stdout)
    output = result.stdout + result.stderr
    pattern = r"Test Case '(?:AppRetentionTests\.(\w+)|-\[[^']*\.AppRetentionTests (\w+)\])' passed"
    names = sorted(next(name for name in pair if name) for pair in re.findall(pattern, output))
    expected = {
        "testPreviewExcludesActiveAndRequiresUnchangedPlan",
        "testProtectedSessionMatchesThroughAncestorAliasInBothDirections",
        "testDiskFullAndInterruptedPublicationLeaveSourceAndRestartCanRetry",
        "testCorruptOrUnwritableBackupDoesNotRetireSource",
        "testSeparateBackupRoundTripAndUnsafeDestinationFailsClosed",
    }
    passed = (result.returncode == 0 and len(names) == len(expected)
              and set(names) == expected and re.search(r"Test Case [^\n]+ skipped", output) is None)
    print(json.dumps(dict(passed=passed, tests=names), sort_keys=True))
    return 0 if passed else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("capability-score", help="Score the frozen engine capability gates")
    commands.add_parser("installed-visual-sdk", help="Run the extracted visual SDK and C host without system Python")
    commands.add_parser("aerial-video-robustness", help="Qualify real compressed video against independent synthetic pose truth")
    mutation = commands.add_parser("capability-mutation", help="Run one frozen source fault control")
    mutation.add_argument("name")
    commands.add_parser("benchmark-regression", help="Compare native throughput and tails on a fixed runner card")
    commands.add_parser("studio-host-coordinate-import", help="Verify strict coordinate imports in Chromium")
    large_map = commands.add_parser("large-map", help="Qualify map scale on synthetic and published recorded geometry")
    large_map.add_argument("--recorded-archive", type=Path, required=True)
    sequence = commands.add_parser("sequence-truth", help="Qualify the exact full public stereo-inertial sequence")
    sequence.add_argument("archive", type=Path, help="original pinned public sequence archive")
    sequence.add_argument("--capture", help="fixed TUM-VIE optical capture name")
    sequence.add_argument("--camera-calibration", type=Path)
    sequence.add_argument("--marker-calibration", type=Path)
    network = commands.add_parser("external-network", help="Qualify passive poses across processes or private network stacks")
    network.add_argument("--recorded-archive", type=Path, required=True)
    network.add_argument("--source-network-namespace", type=Path,
                         help="Require a distinct Linux source network stack instead of loopback")
    minimum_workload = commands.add_parser("minimum-device-workload", help="Qualify the fixed minimum desktop workload")
    from aerospatial_tools.minimum_device_workload import configure as configure_minimum_workload
    configure_minimum_workload(minimum_workload)
    strict = commands.add_parser("strict-tests", help="Run required repository test modules")
    strict.add_argument("--expected-count", type=int)
    strict.add_argument("modules", nargs="+")
    commands.add_parser("safe-export-schema", help="Check the shared Swift and Python export fixture")
    swift = commands.add_parser("strict-swift", help="Require an exact XCTest count and no skips")
    native = commands.add_parser("strict-native", help="Require an exact CTest count and no skips")
    for suite in (swift, native):
        suite.add_argument("--expected-count", type=int, required=True)
        suite.add_argument("--filter", required=True)
    native.add_argument("--build-dir", type=Path, required=True)
    native.add_argument("--config")
    native.add_argument("--repeat")
    clocks = commands.add_parser("host-clock-domains", help="Validate independent clocks in the native build")
    clocks.add_argument("--build-dir", type=Path, default=Path("build-native"))
    for name, cases in sorted(_TIMING_NATIVE_CASES.items()):
        timing = commands.add_parser(name, help=f"Require native execution of {', '.join(cases)}")
        timing.add_argument("--build-dir", type=Path, default=Path("build-native"))
    notices = commands.add_parser("sdk-license-notice", help="Read six archived licensing notices")
    notices.add_argument("evidence", type=Path)
    notices.add_argument("--legacy-revision", required=True)
    notices.add_argument("--current-revision", required=True)
    targets = commands.add_parser("supported-targets", help="Verify all native target architecture evidence")
    targets.add_argument("evidence", type=Path)
    targets.add_argument("--legacy-revision", required=True)
    targets.add_argument("--current-revision", required=True)
    targets.add_argument("--ci-active-targets", action="store_true",
                        help="Check Linux and Windows CI evidence only; not full release qualification")
    origin = commands.add_parser("software-and-data-manifest", help="Validate third-party and asset origins")
    origin.add_argument("--evidence", type=Path)
    origin.add_argument("--legacy-revision")
    origin.add_argument("--current-revision")
    origin.add_argument("--ci-active-targets", action="store_true",
                        help="Check Linux and Windows CI evidence only; not full release qualification")
    for name in ("clean-install-upgrade-rollback", "sdk-export-allowlist"):
        command = commands.add_parser(name, help="Verify both pinned SDK generations on this host")
        command.add_argument("old_assets", type=Path)
        command.add_argument("new_assets", type=Path)
        command.add_argument("legacy_probe_dir", type=Path)
        command.add_argument("--old", required=True, nargs=4)
        command.add_argument("--new", required=True, nargs=4)
    windows = commands.add_parser("clean-windows-loader", help="Run the SDK loaders in a fresh Windows Server Core image")
    windows.add_argument("sdk_artifact", type=Path)
    windows.add_argument("--legacy-revision", required=True)
    windows.add_argument("--current-revision", required=True)
    windows.add_argument("--output", type=Path, required=True)
    languages = commands.add_parser("distributed-language-matrix", help="Check all native distributed language reports")
    languages.add_argument("evidence", type=Path)
    languages.add_argument("--legacy-revision", required=True)
    languages.add_argument("--current-revision", required=True)
    languages.add_argument("--ci-active-targets", action="store_true",
                        help="Check Linux and Windows CI evidence only; not full release qualification")
    languages.add_argument("--public-support-receipt", type=Path)
    signed = commands.add_parser("signed-release", help="Verify every pinned SDK archive and manifest signature")
    signed.add_argument("evidence", type=Path)
    signed.add_argument("bundles", type=Path)
    signed.add_argument("--legacy-revision", required=True)
    signed.add_argument("--current-revision", required=True)
    signed.add_argument("--trusted-root", type=Path, required=True)
    minimum = commands.add_parser("minimum-macos-loader", help="Load both SDK generations on the declared oldest OS")
    minimum.add_argument("old_assets", type=Path)
    minimum.add_argument("new_assets", type=Path)
    minimum.add_argument("legacy_probe_dir", type=Path)
    minimum.add_argument("--old", required=True, nargs=4)
    minimum.add_argument("--new", required=True, nargs=4)
    commands.add_parser("multi-process-quotas", help="Qualify the actual shared kernel process-tree limit")
    for contract in sorted(_CONTRACTS):
        commands.add_parser(contract)
    commands.add_parser("core-only-package", help="Run isolated portable Swift SDK host")
    commands.add_parser("governance-inventory")
    commands.add_parser("app-retention", help="Verify app recording retention and recovery")
    reproducibility=commands.add_parser("dependency-reproducibility",help="Clean hash-only dependency installation")
    reproducibility.add_argument("--profile",choices=("runtime","cuda"),default="runtime")
    reproducibility.add_argument("--output",type=Path)
    commands.add_parser("windows-checks-isolation", help="Run concurrent PowerShell validation workspaces")
    commands.add_parser("documented-editable-install")
    commands.add_parser("documented-quickstart")
    commands.add_parser("documented-offline-demo")
    power_loss = commands.add_parser("power-loss-restart", help="Verify independent controlled power-loss evidence")
    power_loss.add_argument("--report", type=Path, required=True)
    power_loss.add_argument("--instrument", type=Path, required=True)
    power_loss.add_argument("--commit", required=True)
    power_loss.add_argument("--review", type=Path)
    power_loss.add_argument("--trust-store", type=Path)
    power_loss.add_argument("--rehearsal", action="store_true")
    args = parser.parse_args(argv)
    checkout = Path.cwd()
    if not (checkout / "ToolkitTests").is_dir() or not (checkout / "Kernel" / "CMakeLists.txt").is_file():
        parser.error("run the gate from the root of a source checkout")
    sys.path.insert(0, str(checkout))
    if args.command == "installed-visual-sdk":
        from aerospatial_tools.Distribution.visual_sdk_gate import installed
        return installed(checkout)
    if args.command == "aerial-video-robustness":
        from aerospatial_tools.VisualQualification.aerial_replay import ReplayError, qualification
        import cv2

        cv2.setNumThreads(1)
        expected = 13
        try:
            report = qualification()
        except ReplayError as error:
            report = dict(passed=False, failure=str(error), cases=[])
        cases = report["cases"]
        errors = int(len(cases) != expected)
        failures = sum(not at["passed"] for at in cases)
        passed = not (errors or failures) and report["passed"] is True
        report.update(passed=passed, expected=expected, discovered=len(cases), run=len(cases),
                      failures=failures, errors=errors, skipped=0, expected_failures=0)
        print(json.dumps(report, sort_keys=True, allow_nan=False))
        return 0 if passed else 1
    if args.command in ("capability-score", "capability-mutation"):
        from aerospatial_tools.Observation.capability_score import MUTATIONS, mutate, score
        try:
            if args.command == "capability-mutation":
                if args.name not in MUTATIONS:
                    parser.error("unknown capability mutation")
                result = mutate(checkout, args.name)
                passed = result["baseline_passed"] and result["mutant_red"]
            else:
                result = score(checkout)
                passed = result["passed"]
        except (ValueError, OSError) as error:
            parser.exit(1, f"Capability card rejected: {error}\n")
        print(json.dumps(result, sort_keys=True))
        return 0 if passed else 1
    if args.command == "dependency-reproducibility":
        script=runpy.run_path(str(checkout/"Scripts/Dependencies/verify.py"))
        options=["--profile",args.profile]
        if args.output is not None:
            options.extend(("--output",str(args.output)))
        return script["main"](options)
    if args.command == "windows-checks-isolation":
        completed = subprocess.run(
            [sys.executable, str(checkout / "Scripts/Validation/check-windows-isolation.py")],
            timeout=100,
        )
        return completed.returncode
    if args.command in ("documented-editable-install", "documented-quickstart", "documented-offline-demo"):
        if args.command == "documented-editable-install":
            from aerospatial_tools.HostQualification.documented_editable import verify
        elif args.command == "documented-offline-demo":
            from aerospatial_tools.HostQualification.documented_quickstart import verify_demo as verify
        else:
            from aerospatial_tools.HostQualification.documented_quickstart import verify
        try:
            receipt = verify(checkout)
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            receipt = {"passed": False, "error": str(error)}
        print(json.dumps(receipt, sort_keys=True))
        return 0 if receipt["passed"] else 1

    if args.command == "power-loss-restart":
        from aerospatial_tools.Devices.power_loss_restart import inspect_capture

        try:
            result = inspect_capture(args.report, args.instrument, commit=args.commit,
                                     review=args.review, trust=args.trust_store, rehearsal=args.rehearsal)
        except (ValueError, TypeError, OSError) as error:
            print(json.dumps(dict(passed=False, hardware_attested=False, error=str(error)), sort_keys=True))
            return 1
        print(json.dumps(result, sort_keys=True))
        return 0 if result["passed"] else 1
    if args.command == "governance-inventory":
        from aerospatial_tools.Governance.inventory import verify
        receipt = verify(checkout)
        print(json.dumps(receipt, sort_keys=True))
        return 0 if receipt["passed"] else 1

    if args.command == "app-retention":
        return _app_retention()
    if args.command == "studio-host-coordinate-import":
        try:
            receipt = runpy.run_path(str(checkout / "Studio" / "Checks" / "coordinate_check.py"))["check"]()
        except Exception as error:
            parser.exit(1, f"Studio coordinate import qualification failed: {error}\n")
        print(json.dumps(receipt, sort_keys=True))
        return 0 if receipt["passed"] is True else 1
    if args.command == "benchmark-regression":
        from aerospatial_tools.Performance.benchmark_regression import qualify

        try:
            receipt = qualify(checkout)
        except (OSError, ValueError, subprocess.SubprocessError, tarfile.TarError) as error:
            print(json.dumps(dict(passed=False, failure=str(error)), sort_keys=True))
            return 1
        print(json.dumps(receipt, sort_keys=True, allow_nan=False))
        return 0 if receipt["passed"] else 1
    if args.command == "multi-process-quotas":
        from aerospatial_tools.Validation.process_tree_qualification import main as qualify_tree
        return qualify_tree([])
    if args.command == "minimum-device-workload":
        from aerospatial_tools.minimum_device_workload import qualify as qualify_minimum_workload
        if args.native != (args.recorded_archive is not None):
            minimum_workload.error("--native requires --recorded-archive; fixture does not accept archive inputs")
        return qualify_minimum_workload(args)
    if args.command == "core-only-package":
        from aerospatial_tools.HostQualification.portable_host_gate import main as check_portable_host
        return check_portable_host()
    if args.command == "large-map":
        from aerospatial_tools.MapQualification.large_map_scale import main as qualify_large_map
        return qualify_large_map(["--recorded-archive", str(args.recorded_archive)])
    if args.command == "sequence-truth":
        if args.capture is not None:
            if args.camera_calibration is None or args.marker_calibration is None:
                parser.error("the optical capture requires both pinned calibration inputs")
            qualifier = runpy.run_path(str(checkout / "Scripts/Validation/qualify-tumvie-sequence.py"))
            return qualifier["main"]([args.capture, str(args.archive), str(args.camera_calibration),
                                      str(args.marker_calibration)])
        if args.camera_calibration is not None or args.marker_calibration is not None:
            parser.error("calibration arguments require a named optical capture")
        qualifier = runpy.run_path(str(checkout / "Scripts/Validation/qualify-sequence-truth.py"))
        return qualifier["main"]([str(args.archive)])
    if args.command == "external-network":
        from aerospatial_tools.Transport.pose_network_gate import qualify

        try:
            receipt = qualify(args.recorded_archive, source_namespace=args.source_network_namespace)
        except (OSError, ValueError, RuntimeError, tarfile.TarError) as error:
            parser.exit(1, f"Network qualification failed: {error}\n")
        print(json.dumps(receipt, sort_keys=True))
        return 0 if receipt["passed"] else 1
    if args.command == "safe-export-schema":
        try:
            result = subprocess.run(
                ["swift", "test", "--jobs", "4", "--filter", "SessionPrivacyExportTests"],
                cwd=checkout, capture_output=True, text=True, timeout=300,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            parser.exit(1, f"Swift export schema qualification did not execute: {error}\n")
        sys.stderr.write(result.stdout + result.stderr)
        combined = result.stdout + result.stderr
        if (result.returncode or "testSharedExportSchemaFixture" not in combined
                or re.search(r"Executed 5 tests, with 0 failures", combined) is None
                or re.search(r"(?:Test Case [^\n]+ skipped|[1-9]\d* tests? skipped)", combined)):
            parser.exit(1, "Swift export schema test did not pass\n")
        return _test_contract(("ToolkitTests.Governance.test_safe_export_schema",
                               "ToolkitTests.Data.test_foundation"), expected_count=7)
    if args.command in ("strict-swift", "strict-native"):
        try:
            return _focused_tool(args)
        except ValueError as error:
            parser.error(str(error))
    if args.command == "strict-tests":
        if not all(_TEST_MODULE.fullmatch(name) for name in args.modules):
            parser.error("test names must be inside ToolkitTests")
        if args.expected_count is not None and args.expected_count < 1:
            parser.error("expected test count must be positive")
        return _test_contract(args.modules, expected_count=args.expected_count)
    if args.command in _TIMING_NATIVE_CASES:
        test_names = _TIMING_NATIVE_CASES[args.command]
        try:
            result = subprocess.run(
                ["ctest", "--test-dir", str(args.build_dir), "--output-on-failure", "--no-tests=error",
                 "-R", f"^({'|'.join(test_names)})$"],
                capture_output=True, text=True, timeout=90,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            parser.exit(1, f"Native sensor timing acceptance could not run: {error}\n")
        sys.stderr.write(result.stdout + result.stderr)
        executed = re.findall(
            r"^\s*\d+/\d+\s+Test\s+#\d+:\s+(\S+)\s+\.+\s+Passed\b", result.stdout, re.MULTILINE)
        if result.returncode != 0 or sorted(executed) != sorted(test_names):
            parser.exit(1, f"Required native sensor timing tests did not all pass: {', '.join(test_names)}\n")
        print(json.dumps(dict(passed=True, executed=len(executed), contract=args.command, tests=executed),
                         sort_keys=True))
        return 0
    if args.command == "host-clock-domains":
        try:
            result = subprocess.run(
                ["ctest", "--test-dir", str(args.build_dir), "--output-on-failure", "--no-tests=error",
                 "-R", "^native_(host_clock_domains|clock_quality|temporal_join|graph_config)$"],
                capture_output=True, text=True, timeout=90,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            parser.exit(1, f"Native clock acceptance could not run: {error}\n")
        sys.stderr.write(result.stdout + result.stderr)
        if result.returncode != 0:
            return 1
        # Test discovery and execution must include the new contract and all three legacy suites.
        if not all("native_" + suffix in result.stdout
                   for suffix in ("host_clock_domains", "clock_quality", "temporal_join", "graph_config")):
            print("Required native clock tests were not all executed", file=sys.stderr)
            return 1
        print(json.dumps(dict(passed=True, executed=4, contract="host-clock-domains"), sort_keys=True))
        return 0
    if args.command == "software-and-data-manifest":
        from aerospatial_tools.Distribution.sdk_origins_evidence import verify_origins

        try:
            receipt = verify_origins(args.evidence, args.legacy_revision, args.current_revision,
                                     ci_active_targets=args.ci_active_targets)
        except (ValueError, KeyError, OSError, TypeError, subprocess.SubprocessError, tarfile.TarError) as error:
            parser.exit(1, f"SDK software/data manifest failed: {error}\n")
        print(json.dumps(receipt, sort_keys=True))
        return 0
    if args.command in ("clean-install-upgrade-rollback", "sdk-export-allowlist"):
        import tempfile

        try:
            if args.command == "clean-install-upgrade-rollback":
                qualifier = runpy.run_path(str(checkout / "Scripts/Distribution/qualify-sdk-lifecycle.py"))
                receipt = qualifier["gate"](args.old_assets, args.new_assets, args.legacy_probe_dir,
                                            args.old, args.new)
            else:
                qualifier = runpy.run_path(str(checkout / "Scripts/Validation/qualify-sdk-release.py"))
                with tempfile.TemporaryDirectory(prefix="sdk-export-allowlist-") as workspace:
                    old, new = qualifier["expectation"](*args.old), qualifier["expectation"](*args.new)
                    qualifier["require"](old[0] != new[0] and old[1] != new[1] and old[3] < new[3],
                                         "invalid old/new release matrix")
                    system, arch = qualifier["host"]()
                    receipt = dict(status="passed", source="local-unpublished-assets",
                                   platform=system, architecture=arch, results=[
                        qualifier["verify"](folder, pins, Path(workspace) / role, args.legacy_probe_dir)
                        for role, folder, pins in (("old", args.old_assets, old), ("new", args.new_assets, new))
                    ])
        except (ValueError, RuntimeError, KeyError, OSError, TypeError, subprocess.SubprocessError, tarfile.TarError) as error:
            parser.exit(1, f"SDK native contract failed: {error}\n")
        print(json.dumps(receipt, sort_keys=True))
        return 0
    if args.command == "clean-windows-loader":
        if platform.system() != "Windows":
            parser.exit(1, "Windows SDK qualification needs a native Windows host and container daemon\n")
        if args.output.exists():
            parser.exit(1, "Windows SDK qualification requires a new output file\n")
        try:
            result = subprocess.run(
                ["pwsh", "-NoProfile", "-NonInteractive", "-File",
                 str(checkout / "Examples/WindowsLoader/servercore-evidence.ps1"),
                 "-ArtifactDir", str(args.sdk_artifact.resolve(strict=True)), "-Revision", args.current_revision,
                 "-LegacyRevision", args.legacy_revision, "-Output", str(args.output.resolve())],
                capture_output=True, text=True, timeout=1400,
            )
            if result.returncode:
                parser.exit(1, f"Windows SDK qualification did not pass: {result.stderr.strip()}\n{result.stdout.strip()}\n")
            receipt = json.loads(args.output.read_text(encoding="utf-8-sig"))
            if (receipt.get("schema") != "aerospatial.windows-servercore-loader/1"
                    or len(receipt.get("sdk", [])) != 2
                    or not all(row["native"]["mode"] == "no-devtools-or-vc-redist"
                               and row["native"]["status"] == "passed" for row in receipt["sdk"])):
                raise ValueError("Windows SDK loader output lacks clean native evidence")
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
            parser.exit(1, f"Windows SDK qualification failed: {error}\n")
        print(json.dumps(receipt, sort_keys=True))
        return 0
    if args.command == "distributed-language-matrix":
        from aerospatial_tools.Distribution.sdk_language_receipts import verify_language_matrix

        try:
            receipt = verify_language_matrix(
                args.evidence, args.legacy_revision, args.current_revision, args.public_support_receipt,
                ci_active_targets=args.ci_active_targets)
        except (ValueError, KeyError, OSError, TypeError, subprocess.SubprocessError, tarfile.TarError) as error:
            parser.exit(1, f"SDK language matrix failed: {error}\n")
        print(json.dumps(receipt, sort_keys=True))
        return 0
    if args.command == "signed-release":
        from aerospatial_tools.Distribution.sdk_release_signatures import verify_release_signatures
        try:
            receipt = verify_release_signatures(
                args.evidence, args.bundles, args.legacy_revision, args.current_revision, trusted_root=args.trusted_root)
        except (ValueError, KeyError, OSError, TypeError, subprocess.SubprocessError, tarfile.TarError) as error:
            parser.exit(1, f"SDK signed release failed: {error}\n")
        print(json.dumps(receipt, sort_keys=True))
        return 0
    if args.command == "supported-targets":
        from aerospatial_tools.Distribution.sdk_supported_targets import verify_matrix

        try:
            receipt = verify_matrix(args.evidence, args.legacy_revision, args.current_revision,
                                    ci_active_targets=args.ci_active_targets)
        except (ValueError, KeyError, OSError, TypeError, subprocess.SubprocessError, tarfile.TarError) as error:
            parser.exit(1, f"SDK support contract failed: {error}\n")
        print(json.dumps(receipt, sort_keys=True))
        return 0
    if args.command == "sdk-license-notice":
        try:
            verifier = runpy.run_path(str(checkout / "Scripts/Validation/qualify-sdk-release.py"))
            receipt = verifier["verify_notice_matrix"](args.evidence, args.legacy_revision, args.current_revision)
        except (ValueError, KeyError, OSError, TypeError, subprocess.SubprocessError, tarfile.TarError) as error:
            parser.exit(1, f"SDK notice review failed: {error}\n")
        print(json.dumps(receipt, sort_keys=True))
        return 0
    if args.command == "minimum-macos-loader":
        if platform.system() != "Darwin" or platform.machine().lower() != "arm64":
            parser.exit(1, "Minimum macOS runtime verification requires a real macOS 27.0.x arm64 host\n")
        try:
            os_release = subprocess.check_output(["/usr/bin/sw_vers", "-productVersion"],
                                                 text=True, timeout=10).strip()
            if re.fullmatch(r"27\.0(?:\.[0-9]+)?", os_release) is None:
                parser.exit(1, f"Expected macOS 27.0.x runtime, found {os_release}\n")
            os_build = subprocess.check_output(["/usr/bin/sw_vers", "-buildVersion"], text=True, timeout=10).strip()
            result = subprocess.run(
                [sys.executable, "-m", "aerospatial_tools.Validation.audit_gate", "sdk-export-allowlist",
                 str(args.old_assets), str(args.new_assets), str(args.legacy_probe_dir),
                 "--old", *args.old, "--new", *args.new],
                check=True, capture_output=True, text=True, timeout=300,
            )
            receipt = json.loads(result.stdout)
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            parser.exit(1, f"Minimum macOS runtime check failed: {error}\n")
        print(json.dumps(dict(os_release=os_release, os_build=os_build, architecture="arm64", native=receipt, passed=True), sort_keys=True))
        return 0
    return _test_contract(_CONTRACTS[args.command], expected_count=_CONTRACT_EXPECTED[args.command])


if __name__ == "__main__":
    raise SystemExit(main())
