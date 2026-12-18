"""Backend policy must not report the CUDA simulator as physical acceleration."""
import json
import os
import subprocess
import sys
import unittest

import numpy as np
from aerospatial_tools.geometry_dispatch import dispatch_transform


class GeometryDispatchTests(unittest.TestCase):
    def test_real_cpu_policy_executes_numeric_xyz_transform(self):
        data=np.array([[1.,2.,3.],[-4.,5.,-6.]])
        rotation=np.array([[0.,-1.,0.],[1.,0.,0.],[0.,0.,1.]])
        answer=dispatch_transform(data,rotation,[3.,4.,5.],preference='cpu')
        self.assertEqual((answer.backend,answer.reason),('cpu','explicit-cpu'))
        np.testing.assert_array_equal(answer.points,[[1.,5.,8.],[-2.,0.,-1.]])
        self.assertIsNone(answer.device_free_bytes)
        self.assertGreaterEqual(answer.elapsed_ns,0)

    def test_real_numba_simulator_does_not_satisfy_physical_cuda_preflight(self):
        script = """
import json
import numpy as np
from numba import cuda
from aerospatial_tools.geometry_dispatch import dispatch_transform, AcceleratorUnavailable
assert cuda.is_available()  # This is deliberately the configured, real simulator.
args=(np.ones((32,3)),np.eye(3),[1,2,3])
fallback=dispatch_transform(*args,preference='auto',minimum_cuda_points=1)
try:
    dispatch_transform(*args,preference='cuda')
except AcceleratorUnavailable as exc:
    print(json.dumps([fallback.backend,fallback.reason,fallback.points[0].tolist(),str(exc)]))
else:
    raise AssertionError('simulator was accepted as physical')
"""
        out=subprocess.check_output([sys.executable,'-c',script],text=True,timeout=30,
                                    env=dict(os.environ,NUMBA_ENABLE_CUDASIM='1'))
        backend,reason,point,error=json.loads(out)
        self.assertEqual((backend,reason,point),('cpu','cuda-simulator',[2,3,4]))
        self.assertIn('cuda-simulator',error)

    def test_invalid_policy_or_geometry_is_not_routed_to_fallback(self):
        for kwargs in ({'preference':'npu'},{'maximum_cuda_bytes':True},{'minimum_cuda_points':0}):
            with self.assertRaises(ValueError):
                dispatch_transform([[1,2,3]],np.eye(3),[0,0,0],**kwargs)
        with self.assertRaises(ValueError):
            dispatch_transform([[1,2,float('nan')]],np.eye(3),[0,0,0],preference='auto')

    def test_auto_mesh_on_real_simulator_labels_cpu_and_matches_cpu_mesh(self):
        script = """
import json
import numpy as np
from numba import cuda
from aerospatial_tools.dense_mesh import reconstruct
assert cuda.is_available()
scene={'schema':1,'frame':'first-sensor-meters',
       'trajectory':[{'time':'1','rotation':np.eye(3).ravel().tolist(),'xyz':[0,0,0]}]}
d=np.full((72,72),2.0)
d[0,0]=np.nan
args=(scene,[(1,d)],(100,100,36,36))
auto=reconstruct(*args,backend='auto',step=1,voxel_m=.005)
cpu=reconstruct(*args,backend='cpu',step=1,voxel_m=.005)
np.testing.assert_array_equal(auto.vertices,cpu.vertices)
np.testing.assert_array_equal(auto.faces,cpu.faces)
print(json.dumps([dict(auto.backend_frames),dict(auto.dispatch_reasons),len(auto.faces)]))
"""
        out=subprocess.check_output([sys.executable,'-c',script],text=True,timeout=30,
                                    env=dict(os.environ,NUMBA_ENABLE_CUDASIM='1'))
        frames,reasons,faces=json.loads(out)
        self.assertEqual(frames,{'cpu':1})
        self.assertEqual(reasons,{'cuda-simulator':1})
        self.assertGreater(faces,100)

    def test_workspace_admission_refuses_oversize_cuda_before_any_probe(self):
        from aerospatial_tools.geometry_dispatch import AcceleratorUnavailable, dispatch_project

        d=np.ones((6,6),dtype=float)
        assert_args=(d,(100,100,3,3),np.eye(3),[0,0,0])
        plan=dispatch_project(*assert_args,preference='auto',minimum_cuda_points=1,maximum_cuda_bytes=100)
        self.assertEqual((plan.backend,plan.reason),('cpu','cuda-workspace-budget'))
        self.assertGreater(plan.estimated_device_workspace_bytes,100)
        with self.assertRaisesRegex(AcceleratorUnavailable,'cuda-workspace-budget'):
            dispatch_project(*assert_args,preference='cuda',maximum_cuda_bytes=100)

    def test_acceptance_cli_cannot_turn_numba_simulator_into_gpu_pass(self):
        command=[sys.executable,'Scripts/qualification-backend.py','--points','32','--repeats','3']
        env=dict(os.environ,NUMBA_ENABLE_CUDASIM='1')
        gpu=subprocess.run(command+['--backend','cuda'],env=env,
                           capture_output=True,text=True,timeout=30)
        self.assertEqual(gpu.returncode,3,gpu.stderr)
        unavailable=json.loads(gpu.stdout)
        self.assertEqual((unavailable['status'],unavailable['reason']),('not-tested','cuda-simulator'))
        self.assertNotIn('p95_ms',unavailable)
        cpu=subprocess.run(command+['--backend','cpu'],env=env,capture_output=True,text=True,timeout=30,check=True)
        checked=json.loads(cpu.stdout)
        self.assertEqual((checked['status'],checked['backend'],checked['samples']),('pass','cpu',3))
        self.assertFalse(checked['physical_accelerator_qualified'])
        self.assertLessEqual(checked['maximum_error_m'],1e-10)

    def test_residency_policy_refuses_projected_or_observed_overage_and_identity_changes(self):
        from aerospatial_tools.geometry_dispatch import CUDAResidencyBudget, CUDADeviceSnapshot, AcceleratorBudgetViolation
        uid='GPU-01234567-89ab-cdef-0123-456789abcdef'
        other='GPU-fedcba98-7654-3210-fedc-ba9876543210'
        before=CUDADeviceSnapshot(uid,free_bytes=650,total_bytes=1000)
        policy=CUDAResidencyBudget(500)
        self.assertIsNone(policy.preflight(before,150))
        self.assertEqual(policy.preflight(before,151),'cuda-observed-residency-budget')
        self.assertEqual(policy.preflight(None,1),'cuda-accounting-unverified')
        self.assertEqual(policy.preflight(CUDADeviceSnapshot(None,650,1000),1),'cuda-accounting-unverified')
        self.assertEqual(policy.confirm(before,CUDADeviceSnapshot(uid,500,1000)),500)
        with self.assertRaisesRegex(AcceleratorBudgetViolation,'residency'):
            policy.confirm(before,CUDADeviceSnapshot(uid,499,1000))
        for invalid in (None,CUDADeviceSnapshot(other,650,1000),CUDADeviceSnapshot(uid,650,1001)):
            with self.subTest(after=invalid), self.assertRaisesRegex(AcceleratorBudgetViolation,'accounting'):
                policy.confirm(before,invalid)

    def test_opt_in_limit_preserves_real_cpu_results_and_never_invents_cuda_accounting(self):
        cpu=dispatch_transform([[1.,2.,3.]],np.eye(3),[1,1,1],preference='cpu',
                               maximum_cuda_observed_bytes=256*1024**2)
        np.testing.assert_array_equal(cpu.points,[[2,3,4]])
        self.assertIsNone(cpu.cuda_observed_used_before_bytes)
        self.assertIsNone(cpu.cuda_observed_used_after_bytes)
        with self.assertRaisesRegex(ValueError,'residency'):
            dispatch_transform([[1,2,3]],np.eye(3),[0,0,0],maximum_cuda_observed_bytes=True)
        args=[sys.executable,'Scripts/qualification-backend.py','--points','32','--repeats','3',
              '--backend','cuda','--max-cuda-observed-mib','256']
        simulator=subprocess.run(args,capture_output=True,text=True,timeout=30,
                                 env=dict(os.environ,NUMBA_ENABLE_CUDASIM='1'))
        self.assertEqual(simulator.returncode,3,simulator.stderr)
        self.assertEqual(json.loads(simulator.stdout)['reason'],'cuda-simulator')
        self.assertNotIn('maximum_sampled_cuda_used_bytes',json.loads(simulator.stdout))

    def test_mesh_cli_report_is_opt_in_and_tracks_actual_backend(self):
        from ToolkitTests.Spatial import test_surface_p1 as fixtures

        fixture=fixtures.SurfaceTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        for stamp in (1,2):
            np.save(fixture.path/f'{stamp}.npy',fixture.depth)
        cmd=[sys.executable,'-m','aerospatial_tools.dense_mesh',str(fixture.path/'map.db'),
             str(fixture.path),str(fixture.path/'report.ply'),'--calibration','lens','--step','1',
             '--intrinsics',*map(str,fixture.k),'--backend','auto','--backend-report']
        output=json.loads(subprocess.check_output(cmd,text=True,timeout=20))
        self.assertEqual((output['requested'],output['backend_frames'],output['faces']),('auto',{'cpu':2},30))
        self.assertEqual(output['dispatch_reasons'],{'below-cuda-batch-threshold':2})
        self.assertNotIn('maximum_sampled_cuda_used_bytes',output)
        cmd[cmd.index(str(fixture.path/'report.ply'))]=str(fixture.path/'observed-limit.ply')
        policy=json.loads(subprocess.check_output(cmd+['--max-cuda-observed-mib','256'],text=True,timeout=20))
        self.assertIsNone(policy['maximum_sampled_cuda_used_bytes'])
        self.assertEqual(policy['cuda_observed_residency_limit_bytes'],256*1024**2)
        self.assertEqual(policy['backend_frames'],{'cpu':2})
