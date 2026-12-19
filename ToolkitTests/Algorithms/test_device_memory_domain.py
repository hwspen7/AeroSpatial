"""NVIDIA authority is distinct from observational occupancy and fake controls."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from aerospatial_tools.device_memory_domain import NvidiaDeviceMemoryDomain, _driver_region, _region_value
from aerospatial_tools.process_memory import HardResourceLimitUnavailable, ResourceBudget


GPU='GPU-12345678-1234-1234-1234-123456789012'
REGION='nvidia/00000000:1b:00.0/vidmem'


class DeviceMemoryDomainTests(unittest.TestCase):
    def test_exact_nvidia_region_decimal_unlimited_and_duplicates(self):
        self.assertEqual(_driver_region('0000:1B:00.0',0,27,0),REGION)
        self.assertEqual(_driver_region('00000000:1b:00.0',0,27,0),REGION)
        with self.assertRaises(HardResourceLimitUnavailable):
            _driver_region('0000:1b:00.0',0,28,0)
        self.assertEqual(_region_value((REGION+' 8192\n').encode(),REGION),8192)
        self.assertIsNone(_region_value((REGION+' max\n').encode(),REGION,allow_max=True))
        for text in (REGION+' 1\n'+REGION+' 2\n',REGION+' max\n',REGION+' -1\n',
                     REGION+' 9223372036854775808\n', REGION+' 1 extra\n',
                     REGION.replace('1b','1a')+' 1\n'):
            with self.subTest(text=text),self.assertRaises(HardResourceLimitUnavailable):
                _region_value(text.encode(),REGION)

    def test_actual_process_cannot_promote_fake_or_unmounted_domain(self):
        with TemporaryDirectory() as folder:
            path=Path(folder)
            (path/'dmem.max').write_text(REGION+' 8192\n')
            (path/'dmem.current').write_text(REGION+' 0\n')
            (path/'cgroup.procs').write_text(str(os.getpid())+'\n')
            group = str(path) if os.name != "nt" else "/" + path.name
            if os.name == "nt":
                with self.assertRaises(ValueError):
                    NvidiaDeviceMemoryDomain(str(path),GPU,8192)
            domain=NvidiaDeviceMemoryDomain(group,GPU,8192)
            with self.assertRaises(HardResourceLimitUnavailable):
                domain.check()
            with self.assertRaises(HardResourceLimitUnavailable):
                ResourceBudget(8192,maximum_device_workspace_bytes=1024,
                               hard_device_group_path=group,hard_device_uuid=GPU,
                               hard_device_bytes=8192)

    def test_reject_mig_and_malformed_cpu_or_gpu_authority_options(self):
        for gpu in ('MIG-'+GPU[4:],'unknown','0000:1b:00.0',None):
            with self.assertRaises(ValueError):
                NvidiaDeviceMemoryDomain('/job.slice/task.scope',gpu,8192)
        with self.assertRaises(ValueError):
            ResourceBudget(8192,hard_device_uuid=GPU)
        with self.assertRaises(ValueError):
            ResourceBudget(8192,maximum_device_workspace_bytes=4096,
                           hard_device_group_path='/job.slice/task.scope',hard_device_uuid=GPU,
                           hard_device_bytes=1024)

    def test_real_device_if_operator_provisioned_otherwise_verify_ineligible_adapter(self):
        group=os.environ.get('AEROSPATIAL_TEST_DMEM_GROUP')
        if not group:
            with self.assertRaises(HardResourceLimitUnavailable):
                NvidiaDeviceMemoryDomain('/unprovisioned.scope',GPU,1 << 30).check()
            return
        import numpy as np
        from aerospatial_tools.geometry_dispatch import dispatch_transform
        gpu=os.environ['AEROSPATIAL_TEST_DMEM_UUID']
        ceiling=int(os.environ['AEROSPATIAL_TEST_DMEM_CAP_BYTES'])
        budget=ResourceBudget(32 << 20,maximum_device_workspace_bytes=16 << 20,
                              hard_device_group_path=group,hard_device_uuid=gpu,hard_device_bytes=ceiling)
        marker=budget.check_device()
        self.assertEqual((marker.group,marker.device_uuid),(group,gpu))
        self.assertLessEqual(marker.limit_bytes,ceiling)
        pts=np.asarray([[1.,2.,3.],[7.,8.,9.]])
        output=dispatch_transform(pts,np.eye(3),np.zeros(3),preference='cuda',device_headroom_bytes=0,
                                  resource_budget=budget,resource_workspace_bytes=1 << 20)
        np.testing.assert_array_equal(output.points,pts)
        self.assertEqual((output.backend,output.cuda_kernel_cap_bytes),('cuda',marker.limit_bytes))
        self.assertIsNotNone(output.cuda_kernel_charged_after_bytes)
        self.assertEqual(budget.reserved_bytes,(0,0))
