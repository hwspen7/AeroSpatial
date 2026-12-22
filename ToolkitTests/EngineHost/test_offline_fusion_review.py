import unittest
import numpy as np
from aerospatial_tools.Observation.offline_fusion_review import compare_positions

class TestFusionReview(unittest.TestCase):
    def test_paired_holdout_comparison(self):
        rows=[{"video_frame":17,"reported_time_s":.1,"recorded_consensus_position":[3,0,0],"visual_refined_position":[1.5,0,0]}]
        r=compare_positions(rows,np.array([0.,.2]),np.array([[0.,0,0],[2.,0,0]]))
        self.assertEqual(r["count"],1);self.assertEqual(r["improved"],1)
        self.assertEqual(r["baseline_median_m"],2.);self.assertEqual(r["candidate_median_m"],.5)
    def test_missing_reference_not_counted(self):
        rows=[{"video_frame":1,"reported_time_s":2.,"recorded_consensus_position":[0,0,0],"visual_refined_position":[0,0,0]}]
        r=compare_positions(rows,np.array([0.,.2]),np.zeros((2,3)))
        self.assertEqual(r["count"],0);self.assertIsNone(r["baseline_median_m"])
if __name__=="__main__":unittest.main()
