"""Telemetry parser requirements and real fail-closed no-driver command."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPT=Path(__file__).resolve().parents[2]/'Scripts'/'Validation'/'collect-nvidia-telemetry.py'
spec=importlib.util.spec_from_file_location('accelerator_telemetry',SCRIPT)
telemetry=importlib.util.module_from_spec(spec)
spec.loader.exec_module(telemetry)

DEVICE='GPU-01234567-abcd-0123-abcd-0123456789ab'


class AcceleratorTelemetryTests(unittest.TestCase):
    def test_strict_runtime_source_decode_and_thermal_mask(self):
        value=telemetry.decode_nvidia(f'{DEVICE}, 74.62, 61, 89, 0x0000000000000020\n',DEVICE)
        self.assertEqual(value,dict(power_w=74.62,temperature_c=61,utilization_percent=89,
                                    active_clock_reasons=32,thermal_throttled=True))
        quiet=telemetry.decode_nvidia(f'{DEVICE}, 40.2, 58, 15, 0x1\n',DEVICE)
        self.assertFalse(quiet['thermal_throttled'])

    def test_bad_measurements_and_device_swaps_are_rejected(self):
        for malformed in ('"unterminated',f'{DEVICE}, N/A, 61, 89, 0x0',f'{DEVICE}, inf, 61, 89, 0x0',
                          f'{DEVICE}, 50, 500, 89, 0x0',f'{DEVICE}, 75, 61, 102, 0x0',
                          f'{DEVICE}, 75, 61, 80, 0x20000',
                          f'{DEVICE}, 75, 61, 80, 0x0\n{DEVICE}, 75, 61, 80, 0x0',
                          f'{DEVICE.replace("0123","0000")}, 75, 61, 80, 0x0'):
            with self.subTest(malformed=malformed),self.assertRaises(ValueError):
                telemetry.decode_nvidia(malformed,DEVICE)

    def test_no_real_driver_executable_means_no_published_trace(self):
        with TemporaryDirectory() as directory:
            path=Path(directory)
            trace=path/'trace.jsonl'
            child=subprocess.run([sys.executable,str(SCRIPT),'--device',DEVICE,
                                  '--seconds','1','--interval','.2','--output',str(trace)],
                                 env={**os.environ,'PATH':str(path)},cwd=path,capture_output=True,
                                 text=True,timeout=5)
            self.assertEqual(child.returncode,2,child.stderr)
            self.assertIn('driver tool unavailable',child.stderr)
            self.assertFalse(trace.exists())
