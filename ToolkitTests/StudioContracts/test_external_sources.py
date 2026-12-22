import json
import os
from pathlib import Path
import tempfile
import time
import unittest

from Studio.Sources.host_sources import HostSources


class HostDiagnostics(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name)
        self.a, self.b = self.root/"a.json", self.root/"b.json"
        self.sources = HostSources([("scanner", self.a), ("rig", self.b)])
        self.now = time.time_ns() // 1_000_000

    def publish(self, path, **updates):
        record = dict(schema="aerospatial.host-diagnostics/1", generation=1, sequence=1,
                      observed_unix_ms=self.now, connected=True, decoded_frames=7,
                      callback_failures=2, thermal_level=1)
        record.update(updates)
        path.write_text(json.dumps(record))
        path.chmod(0o600)

    def test_independent_sources_corruption_disconnect_and_reconnect(self):
        self.publish(self.a)
        self.publish(self.b)
        self.assertEqual([x["state"] for x in self.sources.snapshot(3)], ["current", "current"])
        self.a.write_text('{"broken":')
        self.publish(self.b, sequence=2, connected=False, observed_unix_ms=self.now+5)
        time.sleep(.008)
        self.assertEqual([x["state"] for x in self.sources.snapshot(3)], ["invalid", "disconnected"])
        self.publish(self.b, generation=2, observed_unix_ms=self.now + 6)
        time.sleep(.005)
        self.assertEqual(self.sources.get("rig", 3)[0]["state"], "current")
        self.publish(self.b, sequence=3)
        self.assertEqual(self.sources.get("rig", 3)[0]["state"], "replayed")

    def test_isolated_timeline_keeps_good_counters_across_peer_errors(self):
        self.publish(self.a, callback_failures=3, thermal_level=1)
        self.publish(self.b, callback_failures=1, thermal_level=0)
        first = self.sources.snapshot(3)
        self.assertEqual(first[0]["history"][-1]["callback_failures"], 3)
        self.assertEqual(first[1]["history"][-1]["thermal_level"], 0)
        self.a.write_text('{"invalid":')
        self.publish(self.b, sequence=2, connected=False, thermal_level=3,
                     callback_failures=5, observed_unix_ms=self.now+5)
        time.sleep(.008)
        first, second = self.sources.snapshot(3)
        self.assertEqual([x["state"] for x in first["history"]], ["current", "invalid"])
        self.assertNotIn("callback_failures", first["history"][-1])
        self.assertEqual([x["state"] for x in second["history"]], ["current", "disconnected"])
        self.assertEqual(second["history"][-1]["callback_failures"], 5)
        self.assertEqual(second["history"][-1]["thermal_level"], 3)
        self.assertNotIn("map", second["history"][-1])
        self.assertNotIn("observed_unix_ms", second["history"][-1])

    def test_permission_size_and_unknown_source(self):
        self.assertEqual(self.sources.get("unknown", 3), (None, None))
        self.publish(self.a)
        if os.name == "posix":
            self.a.chmod(0o666)
            self.assertEqual(self.sources.get("scanner", 3)[0]["state"], "unavailable")
            self.a.chmod(0o600)
        self.a.write_bytes(b"x" * (4 * 1024 * 1024 + 1))
        self.assertEqual(self.sources.get("scanner", 3)[0]["state"], "invalid")

    def test_expiry_releases_public_map_and_old_generation_cannot_return(self):
        self.publish(self.a)
        info, _ = self.sources.get("scanner", 3)
        self.assertEqual(info["state"], "current")
        from unittest.mock import patch
        with patch("Studio.Sources.host_sources.time.time_ns", return_value=(self.now + 5000)*1_000_000):
            info, scene = self.sources.get("scanner", 3)
        self.assertEqual(info["state"], "stale")
        self.assertIsNone(scene)
        self.assertNotIn("observed_unix_ms", info)
