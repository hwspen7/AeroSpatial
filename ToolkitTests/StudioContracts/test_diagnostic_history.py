import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

from Studio.Diagnostics.diagnostic_history import HISTORY_LIMIT, ClockBinding, DiagnosticHistory, read_clock_binding


class DiagnosticTimelineTests(unittest.TestCase):
    def setUp(self):
        self.stream = str(uuid4())
        self.digest = "a" * 64

    def test_only_current_verified_position_is_linked_and_exposes_no_source_identifier(self):
        history = DiagnosticHistory()
        clock = ClockBinding(
            self.stream, self.digest,
            ((10, 1_000), (110, 2_000)),
        )
        raw = {"stream": self.stream, "sequence": 1, "device_uptime_ns": "50"}
        primary = {"state": "current", "decoded_frames": 2, "callback_failures": 1, "thermal_level": 3}
        history.observe(primary, raw, clock=clock)
        history.observe(primary, raw, clock=clock)
        history.observe({"state": "stale"}, raw, clock=clock)
        history.observe({"state": "invalid", "callback_failures": 1000}, raw, clock=clock)
        history.observe(primary, dict(raw, sequence=2, device_uptime_ns="115"), clock=clock)
        report = history.snapshot()
        self.assertEqual([e["state"] for e in report], ["current", "stale", "invalid", "current"])
        self.assertEqual(report[0]["map"], {"sha256": self.digest, "time": "1400"})
        self.assertNotIn("map", report[-1])
        self.assertNotIn("callback_failures", report[1])
        self.assertNotIn("callback_failures", report[2])
        self.assertNotIn(self.stream, json.dumps(report))
        self.assertNotIn("device_uptime_ns", json.dumps(report))
        self.assertEqual(report[0]["thermal_level"], 3)

    def test_bounded_retention_and_independent_invalid_state(self):
        a, b = DiagnosticHistory(), DiagnosticHistory()
        for sequence in range(1, HISTORY_LIMIT+5):
            a.observe({"state": "current", "decoded_frames": sequence}, {
                "stream": self.stream, "sequence": sequence, "device_uptime_ns": str(sequence)})
        other = str(uuid4())
        b.observe({"state": "current", "decoded_frames": 5}, {
            "stream": other, "sequence": 1, "device_uptime_ns": "10"})
        a.observe({"state": "invalid"}, {})
        report = a.snapshot()
        self.assertEqual(len(report), HISTORY_LIMIT)
        self.assertEqual(report[0]["decoded_frames"], 6)
        self.assertEqual(report[-1]["state"], "invalid")
        self.assertEqual(b.snapshot()[0]["decoded_frames"], 5)
        report[-1]["state"] = "modified"
        self.assertEqual(a.snapshot()[-1]["state"], "invalid")

    def test_binding_rejects_wrong_clock_duplicate_fields_permissions_and_special_path(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            binding = root/"mapping.json"
            data = {"stream": self.stream, "map_sha256": self.digest,
                    "anchors": [["10", "1000"], ["110", "2000"]]}
            binding.write_text(json.dumps(data))
            binding.chmod(0o600)
            clock = read_clock_binding(binding)
            self.assertEqual(clock.map_time(self.stream, "60"), 1500)
            self.assertIsNone(clock.map_time(str(uuid4()), "60"))
            self.assertIsNone(clock.map_time(self.stream, "9"))
            self.assertIsNone(clock.map_time(self.stream, "111"))
            link=root/"linked.json"
            try: link.symlink_to(binding)
            except OSError: pass  # Host may not allow creating a symlink.
            self.assertIsNone(read_clock_binding(link))
            self.assertIsNone(read_clock_binding(root))
            if __import__("os").name == "posix":
                binding.chmod(0o644)
                self.assertIsNone(read_clock_binding(binding))
                binding.chmod(0o600)
            binding.write_text('{"stream":"a","stream":"b"}')
            self.assertIsNone(read_clock_binding(binding))
            data["anchors"][1][1]="900"
            binding.write_text(json.dumps(data))
            self.assertIsNone(read_clock_binding(binding))
