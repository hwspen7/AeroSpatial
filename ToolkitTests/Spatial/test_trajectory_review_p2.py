import unittest
from functools import lru_cache
from itertools import combinations

from aerospatial_tools.trajectory_review import _ordered_matches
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

    def test_unequal_rate_coverage_not_lost_to_nearest_sample(self):
        compared=review(trace([100,101],[0,0]),trace([98,100],[0,0]),max_skew_ns=2)
        self.assertEqual(compared['matching_policy'],'max-coverage-ordered')
        self.assertEqual([row['reference_time'] for row in compared['pairs']],['98','100'])
        self.assertEqual(compared['coverage'],1.)

    def test_linear_match_count_against_exhaustive_independent_oracle(self):
        sequences=[v for count in range(7) for v in combinations(range(1,7),count)]
        for estimate in sequences:
            for truth in sequences:
                for tolerance in range(4):
                    @lru_cache(None)
                    def oracle(i,j):
                        if i==len(estimate) or j==len(truth):
                            return 0
                        best=max(oracle(i+1,j),oracle(i,j+1))
                        if abs(estimate[i]-truth[j])<=tolerance:
                            best=max(best,1+oracle(i+1,j+1))
                        return best
                    pairs=[(time,truth[j]) for time,j in zip(estimate,_ordered_matches(estimate,truth,tolerance))
                           if j is not None]
                    self.assertEqual(len(pairs),oracle(0,0))
                    self.assertEqual(sorted({t for _,t in pairs}),[t for _,t in pairs])
                    self.assertTrue(all(abs(t-r)<=tolerance for t,r in pairs))

    def test_large_timeline_preserves_last_sample_and_timestamp_precision(self):
        origin=9_000_000_000_000_000_000
        count=200_000
        times=range(origin,origin+2*count,2)
        last=None
        n=0
        for n,last in enumerate(_ordered_matches(times,range(origin+1,origin+2*count,2),1),1):
            self.assertEqual(last,n-1)
        self.assertEqual((n,last),(count,count-1))

    def test_reject_unknown_frame_unsorted_or_nonmetric(self):
        ref=trace([1],[0])
        for bad in (trace([1],[0],frame='another-frame'),trace([2,1],[0,0]),
                    trace([1],[float('nan')]),trace([1],[10**400]),
                    dict(ref,metric=False),dict(ref,shared_frame_id='')):
            with self.subTest():
                with self.assertRaises(ValueError):
                    review(bad,ref)
