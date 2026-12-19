"""An unverified device scheduler never mistakes visibility for a hard cap."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from aerospatial_tools.npu_memory_authority import inspect_npu_memory_authority, require_npu_memory_authority
from aerospatial_tools.process_memory import HardResourceLimitUnavailable


class NpuMemoryAuthorityTests(unittest.TestCase):
    def test_machine_command_reports_actual_refusal_before_provider_load(self):
        self.assertRaises(HardResourceLimitUnavailable,require_npu_memory_authority,16 << 20)
        measured=inspect_npu_memory_authority(16 << 20)
        result=subprocess.run([sys.executable,'-m','aerospatial_tools.npu_memory_authority',
                               '--maximum-bytes',str(16 << 20)],text=True,capture_output=True,timeout=10)
        self.assertEqual(result.returncode,2)
        self.assertEqual(json.loads(result.stdout),measured)
        self.assertFalse(measured['allocation_authority'])
        self.assertFalse(measured['provider_loaded'])
        self.assertIsNone(measured['effective_device_limit_bytes'])

    def test_fake_provider_and_faked_environment_do_not_initialize_npu(self):
        code="""
from pathlib import Path
import sys
from aerospatial_tools.accelerator_scheduler import ScheduledONNXRunner, _Unavailable
sys.path.insert(0,sys.argv[1])
runner=object.__new__(ScheduledONNXRunner)
runner._device_workspace=1 << 20
try:
    runner._accelerated('npu',None,None,0)
except _Unavailable as exc:
    assert 'NPU allocation authority' in str(exc), str(exc)
else:
    raise SystemExit('not rejected')
assert 'onnxruntime' not in sys.modules
"""
        with TemporaryDirectory() as folder:
            marker=Path(folder)/'imported'
            (Path(folder)/'onnxruntime.py').write_text('from pathlib import Path\n'+
                                                    f'Path({str(marker)!r}).touch()\n')
            env=dict(os.environ,FASTRPC_MEM_LIMIT='8192',QNN_HTP_DEVICE_CAP_BYTES='8192',
                     CUDA_VISIBLE_DEVICES='0')
            done=subprocess.run([sys.executable,'-c',code,folder],env=env,capture_output=True,
                                text=True,timeout=10)
            self.assertEqual(done.returncode,0,done.stderr)
            self.assertFalse(marker.exists())

    def test_invalid_byte_amount_never_becomes_an_unbounded_request(self):
        for amount in (None,True,0,-10,4.25,2**63):
            with self.subTest(amount=amount),self.assertRaises(ValueError):
                inspect_npu_memory_authority(amount)
