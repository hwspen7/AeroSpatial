"""Accelerator efficiency checker contracts; these fixtures are not hardware measurements."""
import importlib.util
from pathlib import Path
import unittest

SPEC=importlib.util.spec_from_file_location('accelerator_evidence',
    Path(__file__).resolve().parents[2]/'Scripts'/'qualification-accelerator-trace.py')
kit=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(kit)


class AcceleratorEvidence(unittest.TestCase):
    def setUp(self):
        self.profile=dict(schema='aerospatial.accelerator-evidence/1',target='nvidia-cuda',
            physical_device=True,simulated=False,placement='cuda-timeline',device_model='fixture',
            workload_sha256='a'*64,trace_sha256='b'*64,independent_review='unit fixture only',
            seconds=600,power_samples=600,average_power_w=20,thermal_throttled=False,
            peak_temperature_c=60,temperature_limit_c=80,project_power_budget_w=30)
        self.cpu=dict(status='pass',backend='cpu',scope='passive-geometry-parity-and-latency',
                      points=262144,samples=100,p95_ms=20,maximum_error_m=0)
        self.device=dict(self.cpu,backend='cuda',physical_accelerator_qualified=True,p95_ms=10)

    def test_nvidia_requires_direct_device_and_independent_trace(self):
        result=kit.audit(self.profile,self.cpu,self.device)
        self.assertEqual(result['decision'],'numerical-gates-met')
        self.assertFalse(result['attestation'])
        for profile,device in ((dict(self.profile,simulated=True),self.device),
            (dict(self.profile,placement='requested'),self.device),
            (self.profile,dict(self.device,backend='cpu')),
            (self.profile,dict(self.device,points=64)),
            (self.profile,dict(self.device,maximum_error_m=1.)),
            (dict(self.profile,thermal_throttled=True),self.device),
            (dict(self.profile,average_power_w=31),self.device)):
            with self.subTest(profile=profile,device=device):
                self.assertNotEqual(kit.audit(profile,self.cpu,device)['decision'],'numerical-gates-met')

    def test_coreml_policy_does_not_attest_execution_placement(self):
        report=dict(status='pass',scope='same-artifact-coreml',backend='cpu-only',
                    model_sha256='c'*64,inputs_sha256='d'*64,samples=100,p95_ms=20,
                    agrees_with_cpu=True,maximum_abs_error=0.,numeric_tolerance=.001)
        profile=dict(self.profile,target='apple-ane',placement='coreml-instruments-neural-engine',
                     peak_thermal_state='fair')
        accelerated=dict(report,backend='neural-engine',p95_ms=10)
        self.assertEqual(kit.audit(profile,report,accelerated)['decision'],'numerical-gates-met')
        self.assertNotEqual(kit.audit(dict(profile,placement='cpuAndNeuralEngine'),report,accelerated)['decision'],
                            'numerical-gates-met')
        self.assertNotEqual(kit.audit(profile,report,dict(accelerated,model_sha256='f'*64))['decision'],
                            'numerical-gates-met')
