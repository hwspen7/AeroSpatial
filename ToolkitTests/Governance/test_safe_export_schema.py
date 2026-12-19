import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from aerospatial_tools.privacy import redact_session


class SafeExportSchemaTests(unittest.TestCase):
    def test_shared_fixture_and_exclusive_output(self):
        source = Path(__file__).resolve().parents[2] / "Fixtures/export-schema.jsonl"
        raw = source.read_bytes()
        with TemporaryDirectory() as directory:
            output = Path(directory)/"export.jsonl"
            self.assertEqual(redact_session(source, output), 3)
            shared = output.read_bytes()
            rows = [json.loads(line) for line in shared.splitlines()]
            self.assertEqual([r["kind"] for r in rows], ["head", "other", "gimbal_command"])
            self.assertEqual([r["source"] for r in rows], ["simulator", "other", "simulator"])
            self.assertEqual([r["fields"] for r in rows],
                             [{"yaw": 2}, {"battery_percent": 73},
                              {"target_pitch": -10, "head_timestamp": 1}])
            self.assertEqual([r["uptime"] for r in rows], [0, 1, 2])
            self.assertEqual(len({r["sessionId"] for r in rows}), 1)
            self.assertTrue(all(r["sessionId"].startswith("anon-") for r in rows))
            self.assertNotIn(b"private_", shared)
            self.assertEqual(source.read_bytes(), raw)
            with self.assertRaises(FileExistsError):
                redact_session(source, output)
            self.assertEqual(output.read_bytes(), shared)
            invalid = Path(directory)/"invalid.jsonl"
            invalid.write_bytes(raw + b'{"kind":"broken"}\n')
            invalid_output = Path(directory)/"invalid-export.jsonl"
            with self.assertRaises(ValueError):
                redact_session(invalid, invalid_output)
            self.assertFalse(invalid_output.exists())

    def test_publish_permission_failure_leaves_no_capsule_or_output(self):
        from unittest.mock import patch
        source = Path(__file__).resolve().parents[2] / "Fixtures/export-schema.jsonl"
        raw = source.read_bytes()
        with TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "export.jsonl"
            with patch("aerospatial_tools.privacy.os.link", side_effect=PermissionError("denied")):
                with self.assertRaises(PermissionError):
                    redact_session(source, output)
            self.assertEqual(list(root.iterdir()), [])
            self.assertEqual(source.read_bytes(), raw)
