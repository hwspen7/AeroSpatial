"""Adversarial fixture tests of the Independent trajectory truth offline evidence checker, not device evidence."""
import copy
import importlib.util
from pathlib import Path
import unittest

SPEC=importlib.util.spec_from_file_location('qualification_field_track',
    Path(__file__).resolve().parents[2]/'Scripts'/'qualification-field-track.py')
gate=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)


class FieldTrackEvidence(unittest.TestCase):
    def setUp(self):
        # Preserve integer epoch precision; the alternative pose feed does not share XYZ values.
        start=9_007_199_254_740_999
        candidate=[dict(time=str(start+i*250_000_000),xyz=[i/100,0,0]) for i in range(121)]
        truth=[dict(time=str(start+i*250_000_000+1_000_000),xyz=[i/100+.01,0,0]) for i in range(121)]
        shared=dict(metric=True,shared_frame_id='survey-grid',clock_id='hardware-clock',capture_id='capture-1',
                    simulated=False,recording_kind="field",source_clock_verified=True,clock_uncertainty_ns=1_000_000)
        self.candidate=dict(shared,role='estimator',producer_id='aerospatial',trajectory=candidate)
        self.truth=dict(shared,role='independent-reference',producer_id='external-tracker',trajectory=truth)
        self.registration=dict(schema='aerospatial.field-registration/1',capture_id='capture-1',
            frame_id='survey-grid',fit_source='surveyed-control-points',held_out_controls=4,
            held_out_p95_m=.01,operator_review='unit-fixture-only')

    def test_clean_math_fixture_meets_thresholds_without_attestation(self):
        result=gate.evaluate(self.candidate,self.truth,self.registration)
        self.assertEqual(result['matched'],121)
        self.assertAlmostEqual(result['rmse_m'],.01,places=10)
        self.assertFalse(result['attestation'])
        self.assertEqual(result['decision'],'numerical-gates-met')

    def test_clock_circular_truth_and_coverage_fail_closed(self):
        cases=[
            (dict(self.truth,clock_id='not-the-same-clock'),self.registration),
            (dict(self.truth,producer_id='aerospatial'),self.registration),
            (dict(self.truth,trajectory=self.candidate['trajectory']),self.registration),
            (dict(self.truth,clock_uncertainty_ns=5_000_000),self.registration),
            (dict(self.truth,simulated=True),self.registration),
            (self.truth,dict(self.registration,fit_source='estimated-trajectory')),
            (self.truth,dict(self.registration,held_out_p95_m=.2)),
        ]
        for reference,registration in cases:
            with self.subTest(reference=reference.get('producer_id'),registration=registration.get('fit_source')):
                with self.assertRaises(ValueError):
                    gate.evaluate(self.candidate,reference,registration)
        drift=copy.deepcopy(self.truth)
        drift['trajectory'][60]['xyz'][0]+=.55
        self.assertEqual(gate.evaluate(self.candidate,drift,self.registration)['decision'],'numerical-gates-failed')
        missing=dict(self.truth,trajectory=self.truth['trajectory'][:25]+self.truth['trajectory'][75:])
        self.assertEqual(gate.evaluate(self.candidate,missing,self.registration)['decision'],'numerical-gates-failed')


if __name__=='__main__':
    unittest.main()
