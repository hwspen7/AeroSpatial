import unittest
import numpy as np
from aerospatial_tools.Observation.offline_recorded_fusion import collapse_samples,interpolate,direction_fit,segments,solve_hypothesis,estimate_clock_shift


class TestRecordedFusion(unittest.TestCase):
    def test_duplicate_time(self):
        t,p,s=collapse_samples([(1,[0,0,0],0),(1,[2,0,0],1),(1.1,[2,0,0],2)])
        self.assertEqual(list(t),[1,1.1]); np.testing.assert_allclose(p[0],[1,0,0]); self.assertEqual(s[0],[0,1])

    def test_interpolation_rejects_gaps_extrapolation(self):
        t=np.array([0.,.2,1.]); p=np.array([[0,0,0],[2,0,0],[10,0,0]])
        np.testing.assert_allclose(interpolate(t,p,.1),[1,0,0])
        self.assertIsNone(interpolate(t,p,.6)); self.assertIsNone(interpolate(t,p,-1))
        self.assertIsNone(interpolate(t,p,2))

    def test_known_direction_fit_holdout(self):
        a=np.array([[1,0,0],[0,1,0],[0,1,0],[0,0,1],[0,0,1],[1,0,0]],dtype=float)
        r=np.array([[0,-1,0],[1,0,0],[0,0,1]])
        actual,errors=direction_fit(a,a@r.T)
        np.testing.assert_allclose(actual,r,atol=1e-8); self.assertLess(max(errors),1e-6)

    def test_weighted_fit_disregards_tiny_training_displacement(self):
        a=np.array([[1,0,0],[0,1,0],[0,1,0],[0,0,1],[0,0,1],[1,0,0]],dtype=float)
        b=a.copy(); b[4]*=-1
        r,errors=direction_fit(a,b,[1,1,1,1,.001,1])
        self.assertLess(max(errors),1e-5)

    def test_rank_deficient_rejected(self):
        a=np.tile([1.,0,0],(6,1)); self.assertIsNone(direction_fit(a,a))

    def test_holding_out_conflict_detected(self):
        a=np.array([[1,0,0],[0,1,0],[0,1,0],[0,0,1],[0,0,1],[1,0,0]],dtype=float)
        b=a.copy(); b[1::2]*=-1
        _,errors=direction_fit(a,b); self.assertGreater(min(errors),170)

    def test_invalid_rotation(self):
        with self.assertRaises(ValueError):
            list(segments([{"status":"relative","first_frame":0,"second_frame":1,"nominal_relative_rotation":np.zeros((3,3)),"translation_unit_direction":[1,0,0]}]))

    def test_clock_fit_rejects_empty_evidence(self):
        self.assertIsNone(estimate_clock_shift([],np.array([0.,.1]),np.zeros((2,3)),0.,0.,.2))
        with self.assertRaises(ValueError):
            estimate_clock_shift([],np.array([0.,.1]),np.zeros((2,3)),0.,2.,1.)

    def test_geometry_gap_does_not_invent_direction(self):
        self.assertEqual(list(segments([{"status":"planar"},{"status":"lost"}])),[])


if __name__=="__main__": unittest.main()
