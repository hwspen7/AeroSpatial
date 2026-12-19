"""No configured or synthetic GPU can impersonate a physical pressure pass."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from aerospatial_tools.Devices.nvidia_memory_pressure import validate_pressure


GPU='GPU-12345678-1234-1234-1234-123456789012'


class NvidiaPressureTests(unittest.TestCase):
    def test_real_unsupported_job_returns_private_refusal_and_does_not_overwrite(self):
        with TemporaryDirectory() as folder:
            out=Path(folder)/'pressure.json'
            command=[sys.executable,'-m','aerospatial_tools.Devices.nvidia_memory_pressure',
                     '--group','/nonprovisioned.scope','--device',GPU,'--maximum-bytes',str(128<<20),
                     '--output',str(out)]
            result=subprocess.run(command,capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,2,result.stderr)
            if os.name!='posix':
                self.assertFalse(out.exists())
                self.assertIn('no physical attempt made',result.stderr)
                return
            raw=out.read_bytes()
            report=json.loads(raw)
            self.assertFalse(report['accepted'])
            self.assertFalse(report['physical_trial'])
            self.assertIsNone(report['below'])
            self.assertIsNone(report['over'])
            with self.assertRaises(ValueError):
                validate_pressure(report,device_uuid=GPU)
            repeat=subprocess.run(command,capture_output=True,text=True,timeout=10)
            self.assertEqual(repeat.returncode,2)
            self.assertEqual(out.read_bytes(),raw)

    def test_out_of_bounds_limit_never_creates_report_or_allocates(self):
        with TemporaryDirectory() as folder:
            out=Path(folder)/'oversized.json'
            result=subprocess.run([sys.executable,'-m','aerospatial_tools.Devices.nvidia_memory_pressure',
                                   '--group','/nonprovisioned.scope','--device',GPU,
                                   '--maximum-bytes',str(513<<20),'--output',str(out)],
                                  capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,2)
            self.assertFalse(out.exists())
