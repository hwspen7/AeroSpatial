import io
import subprocess
import sys
import tarfile
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
EXTRACT = ROOT / 'Examples/WindowsLoader/extract-loader-input.py'
DLL = 'bin/aerospatial_sdk.dll'


class WindowsLoaderIntake(unittest.TestCase):
    def verify(self, entries, success):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive, destination = (root / n for n in ('test.tar.gz', 'test.dll'))
            with tarfile.open(archive, 'w:gz') as pkg:
                for name, value in entries:
                    member = tarfile.TarInfo(name)
                    if value is None:
                        member.type = tarfile.SYMTYPE
                        member.linkname = 'arbitrary-file'
                        pkg.addfile(member)
                    else:
                        member.size = len(value)
                        pkg.addfile(member, io.BytesIO(value))
            result = subprocess.run([sys.executable, EXTRACT, archive, destination],
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode == 0, success, result.stderr)
            if success:
                self.assertEqual(destination.read_bytes(), bytes(range(256)))
                self.assertFalse((root / 'outside').exists())
            else:
                self.assertFalse(destination.exists())

    def test_copies_exact_entry_without_extracting_other_members(self):
        self.verify([('../outside', b'not extracted'), (DLL, bytes(range(256)))], True)

    def test_missing_duplicate_or_link_is_rejected(self):
        for entries in ([], [(DLL, b'one'), (DLL, b'two')], [(DLL, None)]):
            with self.subTest(entries=entries):
                self.verify(entries, False)
