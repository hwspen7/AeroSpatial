"""Run the release tool contract under the interpreter running this suite."""
from hashlib import sha256
from pathlib import Path
import runpy
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
QUALIFY = ROOT / "Scripts/Validation/qualify-sdk-release.py"
PUBLISH = ROOT / "Scripts/Validation/publish-sdk-release.py"


class ReleasePythonFloor(unittest.TestCase):
    def test_both_release_entry_points_stream_actual_archive_digests(self):
        qualify, publish = [runpy.run_path(str(script)) for script in (QUALIFY, PUBLISH)]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            payload = root / "payload.bin"
            body = b"portable release validation\0" * 150_000
            payload.write_bytes(body)
            archive = root / "sdk.tar.gz"
            with tarfile.open(archive, "w:gz") as tar:
                tar.add(payload, arcname="payload.bin")
            archive_sha = sha256(archive.read_bytes()).hexdigest()
            self.assertEqual(qualify["file_sha"](archive, 16 * 1024 * 1024), archive_sha)
            self.assertEqual(publish["digest"](archive), archive_sha)
            self.assertEqual(publish["digest"](payload), sha256(body).hexdigest())
            verify = root / "verified"
            qualify["extract"](archive, verify)
            self.assertEqual(qualify["file_sha"](verify / payload.name, len(body)), sha256(body).hexdigest())
            with self.assertRaisesRegex(ValueError, "size"):
                qualify["file_sha"](verify / payload.name, len(body)-1)

    def test_tool_startup_on_declared_interpreter(self):
        for script in (QUALIFY, PUBLISH):
            with self.subTest(script=script.name):
                result = subprocess.run([sys.executable, str(script), "--help"], text=True,
                                        capture_output=True, check=True, timeout=10)
                self.assertIn("usage:", result.stdout)
