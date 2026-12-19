import copy
import unittest

from aerospatial_tools.Performance import benchmark_regression as gate


def result(ops=60000, p95=1500, p99=2000):
    return dict(throughput_ops_s=ops, p95_ns=p95, p99_ns=p99, samples=gate.SAMPLES,
                peak_rss_bytes=1 << 20, payload_peak_bytes=1024, cpu_count=1,
                address_space_bytes=gate.ADDRESS_SPACE)


class BenchmarkRegressionTests(unittest.TestCase):
    def test_normal_and_relative_regressions_consider_paired_rounds(self):
        baseline = [result()] * gate.ROUNDS
        current = [result()] * gate.ROUNDS
        self.assertEqual(gate.score("queue", baseline, current)["failures"], [])
        current[0] = result(1000, 100000, 200000)
        self.assertEqual(gate.score("queue", baseline, current)["failures"], [])
        current = [result(46000, 5000, 6000)] * gate.ROUNDS
        self.assertEqual(gate.score("queue", baseline, current)["failures"], [
            "relative-throughput", "relative-p95", "relative-p99"])

    def test_absolute_limits_apply_even_against_a_slow_baseline(self):
        slow = [result(18000, 300000, 400000)] * gate.ROUNDS
        self.assertEqual(gate.score("queue", slow, slow)["failures"], [
            "baseline-absolute-throughput", "baseline-absolute-p95", "baseline-absolute-p99",
            "absolute-throughput", "absolute-p95", "absolute-p99"])

    def test_resource_and_sample_corruption_do_not_get_averaged_or_ignored(self):
        normal = [result()] * gate.ROUNDS
        for field, value in dict(cpu_count=0, samples=gate.SAMPLES-1, p99_ns=1,
                                 throughput_ops_s=float("nan"), p95_ns=0,
                                 peak_rss_bytes=1 << 27, address_space_bytes=0,
                                 payload_peak_bytes=0).items():
            with self.subTest(field=field), self.assertRaises(ValueError):
                broken = copy.deepcopy(normal)
                broken[0][field] = value
                gate.score("queue", normal, broken)
        with self.assertRaises(ValueError):
            gate.score("queue", normal, normal[:-1])

    def test_permissions_timeout_and_invalid_command_output_fail(self):
        from pathlib import Path
        from subprocess import TimeoutExpired
        from unittest.mock import patch

        for error in (PermissionError("cpu affinity unavailable"), TimeoutExpired("bench", 2),
                      OSError("missing binary")):
            with self.subTest(error=type(error)), patch.object(gate.subprocess, "run", side_effect=error):
                with self.assertRaises(type(error)):
                    gate.measure(Path("bench"), "queue", cpu=0)
        with patch.object(gate, "_run", return_value="truncated native receipt"):
            with self.assertRaises(ValueError):
                gate.measure(Path("bench"), "queue", cpu=0)

    def test_terminated_benchmark_does_not_supply_a_result(self):
        import subprocess
        from unittest.mock import patch

        disconnected = subprocess.CompletedProcess(["bench"], -9, stdout="", stderr="")
        with patch.object(gate.subprocess, "run", return_value=disconnected):
            with self.assertRaisesRegex(ValueError, "exited -9"):
                gate.measure("bench", "queue", cpu=0)
