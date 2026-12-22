"""Independent registered trajectory checks through Studio's actual review CLI."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


class StudioReferenceRegistration(unittest.TestCase):
    def setUp(self):
        area=TemporaryDirectory(); self.addCleanup(area.cleanup)
        self.root=Path(area.name)
        self.scene=self.root/'map.json'
        self.reference=self.root/'reference.json'
        self.proof=self.root/'registration.json'
        self.base=10_000_000_001
        self.offset=84_000_000
        self.truth=[[.4+i*.23,1.4+i*.15,3.7-i*.1] for i in range(8)]
        self.transform=lambda p:[-p[1]+5,p[0]-2,p[2]+1]
        self.scene.write_text(json.dumps(dict(schema=1,frame='first-sensor-meters',
            points=[dict(id='fixture-point', xyz=[0,0,0], first=str(self.base),last=str(self.base),hits=1)],trajectory=[
                dict(time=str(self.base+i*100_000_000),rms=.002,inliers=20,rejected=0,added=0,xyz=self.transform(p) if i!=4 else
                     [self.transform(p)[0]+.24,*self.transform(p)[1:]])
                for i,p in enumerate(self.truth)])),encoding='utf-8')
        self.reference.write_text(json.dumps(dict(metric=True,units='m',shared_frame_id='survey-grid',
            role='independent-reference',producer_id='optical-tracker',capture_id='shared-passive-capture',
            clock_id='optical-clock',clock_uncertainty_ns=100,
            trajectory=[dict(time=str(self.base+i*100_000_000+self.offset),xyz=p)
                        for i,p in enumerate(self.truth)])),encoding='utf-8')
        controls=[[0,0,0],[2,0,0],[0,2,0],[0,0,2],[2,2,2],[4,0,3],[0,4,3],[3,4,0]]
        def control(i,p):
            return dict(id='marker-'+str(i),reference_xyz=p,map_xyz=self.transform(p))
        def point(target,residual=0):
            return dict(reference_ns=str(target+self.offset),target_ns=str(target+residual),uncertainty_ns=100)
        self.calibration=dict(schema='aerospatial.independent-trajectory-registration/1',
            map_sha256=sha256(self.scene.read_bytes()).hexdigest(),
            reference_sha256=sha256(self.reference.read_bytes()).hexdigest(),
            capture_id='shared-passive-capture',units='m',fit_source='surveyed-control-points',
            reference_frame_id='survey-grid',target_frame_id='device-registered-grid',
            estimate_producer_id='camera-worker',survey_producer_id='survey-controls',
            reference_clock='optical-clock',target_clock='device-monotonic',
            target_clock_uncertainty_ns=100,drift_bound_ppm=5,
            fit_controls=[control(i,p) for i,p in enumerate(controls[:5])],
            held_out_controls=[control(i+5,p) for i,p in enumerate(controls[5:])],
            clock_anchors=[point(self.base-1_000_000),point(self.base+801_000_000)],
            clock_holdout=[point(self.base+i*180_000_000,10*i) for i in range(1,4)])

    def run_review(self,check=True):
        self.proof.write_text(json.dumps(self.calibration),encoding='utf-8')
        return subprocess.run([sys.executable,'-m','aerospatial_tools.trajectory_review',
            str(self.scene),str(self.reference),'--registration',str(self.proof)],
            check=check,timeout=15,text=True,capture_output=True)

    def test_calibration_fits_controls_only_retains_real_trajectory_error_and_map_digest(self):
        result=json.loads(self.run_review().stdout)
        self.assertEqual(result['map_export_sha256'],self.calibration['map_sha256'])
        self.assertEqual(result['registration']['reference_sha256'],self.calibration['reference_sha256'])
        self.assertEqual(result['registration']['registration_sha256'],sha256(self.proof.read_bytes()).hexdigest())
        self.assertFalse(result['registration']['hardware_attested'])
        self.assertLess(result['registration']['held_out_p95_m'],1e-8)
        self.assertEqual(result['registration']['max_clock_holdout_error_ns'],30)
        self.assertEqual(result['matched'],8)
        self.assertTrue(all(row['skew_ns']==0 for row in result['pairs']))
        self.assertEqual(result['first_divergence']['time'],str(self.base+400_000_000))
        self.assertAlmostEqual(result['p95_m'],.24,places=9)

    def rejection(self,message):
        result=self.run_review(check=False)
        self.assertNotEqual(result.returncode,0)
        self.assertFalse(result.stdout)
        self.assertIn(message,result.stderr)

    def test_mutated_bytes_and_incompatible_frame_units_or_producers_fail_closed(self):
        self.calibration['units']='cm'
        self.rejection('metric')
        self.calibration['units']='m'
        self.calibration['reference_frame_id']='different-grid'
        self.rejection('frame')
        self.calibration['reference_frame_id']='survey-grid'
        self.calibration['estimate_producer_id']='optical-tracker'
        self.rejection('distinct')
        self.calibration['estimate_producer_id']='camera-worker'
        self.scene.write_bytes(self.scene.read_bytes()+b' ')
        self.rejection('map digest')

    def test_spatial_and_clock_holdouts_stop_circular_or_wrong_calibration(self):
        backup=self.calibration['held_out_controls'][:]
        self.calibration['held_out_controls']=self.calibration['fit_controls'][:3]
        self.rejection('disjoint')
        self.calibration['held_out_controls']=backup[:2]
        self.rejection('three')
        self.calibration['held_out_controls']=backup
        backup[0]['map_xyz'][0]+=.04
        self.rejection('spatial holdout')
        backup[0]['map_xyz'][0]-=.04
        self.calibration['clock_holdout'][1]['target_ns']=str(self.base+356_000_000)
        self.rejection('clock holdout')

    def test_no_clock_extrapolation_or_reused_timestamp(self):
        proof=self.calibration
        proof['clock_anchors'][1]['reference_ns']=str(self.base+self.offset+680_000_000)
        proof['clock_anchors'][1]['target_ns']=str(self.base+680_000_000)
        self.rejection('extrapolation')
        proof['clock_holdout'][1]=dict(proof['clock_holdout'][0])
        self.rejection('distinct clock holdout')


if __name__=='__main__':
    unittest.main()
