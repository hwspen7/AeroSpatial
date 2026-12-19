from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import patch

from aerospatial_tools.Devices.device_workspace import document, open_exact


class DeviceFileIdentityTests(unittest.TestCase):
    def test_regular_file_read_remains_compatible_with_windows_path_stat_placeholders(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "device_profiles.json"
            path.write_text('{"profile":"fixture"}', encoding="utf-8")
            real_stat = type(path).lstat

            def legacy_stat(value):
                measured = real_stat(value)
                fields = list(measured)
                # Older Windows Python path stat can report zero identity or link count.
                fields[1:4] = [0, 0, 0]
                return os.stat_result(fields)

            if os.name == "nt":
                with patch.object(type(path), "lstat", legacy_stat):
                    self.assertEqual(document(path), {"profile": "fixture"})
            else:
                self.assertEqual(document(path), {"profile": "fixture"})

    def test_passive_intake_preserves_hash_and_refuses_replacement(self):
        from hashlib import sha256
        from aerospatial_tools.Devices.capture_intake import _hash, _observed

        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "export.dat"
            path.write_bytes(b"original")
            observed = _observed(path, 64)
            self.assertEqual(_hash(path, observed, 64), sha256(b"original").hexdigest())
            # The independent observation and reading must see the same exact file.
            replacement = path.with_name("replacement.dat")
            replacement.write_bytes(b"modified")
            replacement.replace(path)
            with self.assertRaisesRegex(ValueError, "changed before reading"):
                _hash(path, observed, 64)

    def test_hardlinks_and_mutating_path_do_not_pass(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "record.json"
            target = path.with_name("second.json")
            path.write_bytes(b"original")
            os.link(path, target)
            with self.assertRaises(ValueError), open_exact(path, 64):
                self.fail("hard-linked evidence was opened")
            target.unlink()
            if os.name == "nt":
                with open_exact(path, 64):
                    with self.assertRaises(PermissionError):
                        path.write_bytes(b"changed!")
            else:
                with self.assertRaisesRegex(ValueError, "changed during"), open_exact(path, 64):
                    target.write_bytes(b"changed!")
                    target.replace(path)

    def test_installed_windows_launcher_uses_the_same_public_command_name(self):
        from contextlib import redirect_stderr
        from io import StringIO
        from aerospatial_tools.Devices.device_kit import main

        stderr = StringIO()
        with patch("sys.argv", ["aerospatial-device-kit.exe", "--help"]), redirect_stderr(stderr):
            with self.assertRaises(SystemExit) as outcome:
                main()
        self.assertEqual(outcome.exception.code, 0)
        self.assertIn("usage: aerospatial-device-kit ", stderr.getvalue())
