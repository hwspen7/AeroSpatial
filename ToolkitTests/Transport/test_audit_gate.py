"""Subprocess contracts for the source-checkout audit entry point."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]


class AuditGateTests(unittest.TestCase):
    def invoke(self, *args):
        env = os.environ.copy()
        env.pop("AEROSPATIAL_SDK", None)
        return subprocess.run(
            [sys.executable, "-m", "aerospatial_tools.Validation.audit_gate", *args],
            cwd=ROOT, env=env, text=True, capture_output=True, timeout=30,
        )

    def test_real_suite_without_skips_returns_success(self):
        result = self.invoke("strict-tests", "ToolkitTests.Transport.test_access")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertGreater(data["run"], 0)
        self.assertEqual(data["run"], data["expected"])
        self.assertEqual(data["skipped"], 0)

    def test_required_sdk_suite_does_not_pass_with_skips(self):
        result = self.invoke("strict-tests", "ToolkitTests.DeveloperContracts.test_graph_sdk")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertGreater(json.loads(result.stdout)["skipped"], 0)

    def test_missing_required_suite_closes_gate(self):
        result = self.invoke("strict-tests", "ToolkitTests.missing_audit_fixture")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertGreater(json.loads(result.stdout)["errors"], 0)

    def test_wrong_expected_count_refuses_an_otherwise_green_suite(self):
        baseline = self.invoke("strict-tests", "ToolkitTests.Transport.test_access")
        self.assertEqual(baseline.returncode, 0, baseline.stderr)
        count = json.loads(baseline.stdout)["discovered"]
        result = self.invoke("strict-tests", "--expected-count", str(count + 1),
                             "ToolkitTests.Transport.test_access")
        self.assertEqual(result.returncode, 1, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertFalse(receipt["passed"])
        self.assertEqual(receipt["discovered"], count)
        self.assertEqual(receipt["errors"] + receipt["failures"] + receipt["skipped"], 0)

    def test_real_vision_suite_without_dependencies_cannot_exit_green(self):
        import tempfile
        import venv

        with tempfile.TemporaryDirectory(prefix="bare-audit-test-") as directory:
            venv.EnvBuilder(with_pip=False, system_site_packages=False).create(directory)
            python = Path(directory) / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONNOUSERSITE="1")
            env.pop("AEROSPATIAL_SDK", None)
            probe = subprocess.run([str(python), "-I", "-c",
                "import importlib.util as u; assert not u.find_spec('cv2') and not u.find_spec('numpy')"],
                env=env, text=True, capture_output=True, timeout=30)
            self.assertEqual(probe.returncode, 0, probe.stderr)
            result = subprocess.run([str(python), "-m", "aerospatial_tools.Validation.audit_gate",
                "strict-tests", "--expected-count", "3", "ToolkitTests.Algorithms.test_video_vision"],
                cwd=ROOT, env=env, text=True, capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 1, result.stderr)
            receipt = json.loads(result.stdout)
            self.assertEqual(receipt["discovered"], 3)
            self.assertEqual(receipt["skipped"], 3)
            self.assertFalse(receipt["passed"])

    def test_required_ci_steps_use_a_strict_entry_point(self):
        for workflow in (ROOT / ".github" / "workflows").glob("*.yml"):
            with self.subTest(workflow=workflow.name):
                content = workflow.read_text(encoding="utf-8")
                self.assertNotRegex(content, r"(?m)^\s*(?:run:\s*)?python(?:3)? -m unittest\b")
                self.assertNotRegex(content, r"(?m)^.*\bctest\b[^\n]* -R(?: |$)")
                self.assertNotRegex(content, r"(?m)^.*\bswift test\b[^\n]* --filter(?: |$)")
                for line in content.splitlines():
                    if "-m aerospatial_tools.Validation.audit_gate strict-tests" in line:
                        self.assertRegex(line, r"--expected-count\s+[1-9][0-9]*\b")

    def test_named_unittest_contracts_pin_an_explicit_count(self):
        from aerospatial_tools.Validation import audit_gate

        self.assertEqual(set(audit_gate._CONTRACT_EXPECTED), set(audit_gate._CONTRACTS))
        self.assertTrue(all(type(n) is int and n > 0 for n in audit_gate._CONTRACT_EXPECTED.values()))

    def test_native_and_swift_success_without_required_cases_are_refused(self):
        from argparse import Namespace
        from contextlib import redirect_stderr, redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        from aerospatial_tools.Validation import audit_gate

        for command, output, expected, exit_status in (
            ("strict-native", "No tests were found", 1, 1),
            ("strict-native", "100% tests passed, 0 tests failed out of 2", 2, 0),
            ("strict-swift", "Executed 1 test, with 1 test skipped and 0 failures", 1, 1),
            ("strict-swift", "Executed 1 test, with 0 failures", 2, 1),
            ("strict-swift", "Executed 2 tests, with 0 failures", 2, 0),
        ):
            with self.subTest(command=command, output=output), patch.object(
                    audit_gate.subprocess, "run", return_value=subprocess.CompletedProcess(
                        [], 0, stdout=output, stderr="")), redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                args = Namespace(command=command, expected_count=expected, filter="^example$",
                                 build_dir=Path("build"), config=None, repeat=None)
                self.assertEqual(audit_gate._focused_tool(args), exit_status)
    def test_hosted_regression_checkouts_bind_the_exact_candidate(self):
        import re

        for name, expected_checkouts in (("core-tests.yml", 16), ("ios-manual.yml", 1),
                                         ("dji-sdk-compile.yml", 1)):
            with self.subTest(workflow=name):
                workflow = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
                checkouts = re.findall(
                    r"(?m)^      - uses: actions/checkout@[^\n]+\n((?:        [^\n]*\n)*)", workflow)
                self.assertEqual(len(checkouts), expected_checkouts)
                for config in checkouts:
                    if "path: legacy-source" in config:
                        if "ref: ${{ env.BASELINE_REVISION }}" in config:
                            self.assertRegex(workflow, r"(?m)^      BASELINE_REVISION: [a-f0-9]{40}$")
                        else:
                            self.assertRegex(config, r"(?m)^          ref: [a-f0-9]{40}$")
                    else:
                        self.assertTrue(
                            "ref: ${{ env.CANDIDATE_REVISION }}" in config or
                            "ref: ${{ github.event.pull_request.head.sha || github.sha }}" in config,
                            config)
