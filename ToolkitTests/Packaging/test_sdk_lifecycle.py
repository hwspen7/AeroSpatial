"""Fail-closed lifecycle fixtures; real two-generation ABI is in the release gate."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[2]
TOOL=ROOT/"Scripts/Distribution/sdk-install.py"


def run(*args):
    return subprocess.run([sys.executable,str(TOOL),*map(str,args)],capture_output=True,text=True,timeout=20)


class SDKInstallContract(unittest.TestCase):
    def test_only_empty_target_is_claimed_and_external_data_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            scope=Path(tmp)
            data=scope/"customer.db"
            data.write_bytes(b"customer data")
            self.assertNotEqual(run(scope,"init").returncode,0)
            store=scope/"sdk"
            self.assertEqual(run(store,"init").returncode,0)
            report=run(store,"status")
            self.assertEqual(report.returncode,0,report.stderr)
            self.assertEqual(json.loads(report.stdout),{"active":None,"previous":None})
            self.assertNotEqual(run(store,"activate","missing").returncode,0)
            self.assertNotEqual(run(store,"remove","../customer.db","--confirm").returncode,0)
            self.assertEqual(data.read_bytes(),b"customer data")

    def test_failed_staging_never_selects_or_leaves_an_installation(self):
        with tempfile.TemporaryDirectory() as tmp:
            scope=Path(tmp)
            store=scope/"sdk"
            source=scope/"source"
            source.mkdir()
            probes=scope/"probes"
            probes.mkdir()
            self.assertEqual(run(store,"init").returncode,0)
            state=(store/"selection.json").read_bytes()
            failure=run(store,"install","candidate",source,"--asset","sdk-test","a"*40,"0"*64,"6",
                        "--probe-dir",probes)
            self.assertNotEqual(failure.returncode,0)
            self.assertIn("unexpected SDK asset type or size",failure.stderr)
            self.assertEqual((store/"selection.json").read_bytes(),state)
            self.assertEqual(list((store/"generations").iterdir()),[])
            self.assertEqual(list(store.glob(".stage-*")),[])

    def test_corrupt_pointer_is_rejected_without_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Path(tmp)/"sdk"
            self.assertEqual(run(store,"init").returncode,0)
            pointer=store/"selection.json"
            corrupt=b'{"active":"../../outside","previous":null}'
            pointer.write_bytes(corrupt)
            self.assertNotEqual(run(store,"deactivate","--confirm").returncode,0)
            self.assertEqual(pointer.read_bytes(),corrupt)
