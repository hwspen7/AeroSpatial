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
