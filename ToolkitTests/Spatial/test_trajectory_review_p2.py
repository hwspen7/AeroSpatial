import unittest
from aerospatial_tools.trajectory_review import review


def trace(times,points,frame='survey-enu-7',**extra):
    return dict(metric=True,shared_frame_id=frame,
                trajectory=[dict(time=str(t),xyz=[x,0.,0.],**extra) for t,x in zip(times,points)])


class TrajectoryReviewTests(unittest.TestCase):
    def test_exact_coverage_divergence_and_latency(self):
        observed=trace([11,21,31,41],[0.,.2,0.,0.],latency_ms=7.)
        truth=trace([11,21,35,41],[0.,0.,0.,0.])
        result=review(observed,truth,divergence_m=.1)
        self.assertEqual(result['schema'],'aerospatial.trajectory-review/1')
        self.assertEqual((result['max_skew_ns'],result['divergence_m']),(0,.1))
        self.assertEqual(result['matched'],3)
        self.assertEqual(result['unmatched_times'],['31'])
        self.assertEqual(result['unmatched_reference'],1)
        self.assertEqual(result['first_divergence']['time'],'21')
        self.assertEqual(result['first_divergence']['latency_ms'],7.)
        self.assertAlmostEqual(result['rmse_m'],.2/3**.5)

    def test_tolerance_never_reuses_reference_and_does_not_hide_zero_overlap(self):
        truth=trace([100,110],[0,0])
        rows=review(trace([99,101,111],[0,0,0]),truth,max_skew_ns=2)
        self.assertEqual([r['reference_time'] for r in rows['pairs']],['100','110'])
        self.assertEqual(rows['unmatched_times'],['101'])
        empty=review(trace([99,101,111],[0,0,0]),truth)
        self.assertEqual(empty['matched'],0)
        self.assertIsNone(empty['rmse_m'])

    def test_reject_unknown_frame_unsorted_or_nonmetric(self):
        ref=trace([1],[0])
        for bad in (trace([1],[0],frame='another-frame'),trace([2,1],[0,0]),
                    trace([1],[float('nan')]),trace([1],[10**400]),
                    dict(ref,metric=False),dict(ref,shared_frame_id='')):
            with self.subTest():
                with self.assertRaises(ValueError):
                    review(bad,ref)
