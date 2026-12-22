import unittest
from aerospatial_tools.Observation.offline_clock_review import review_profile
class TestClockReview(unittest.TestCase):
    def test_interior_consistent(self):
        e=review_profile([1,2,3,4],[4,1,3,5],[5,1,3,6])
        self.assertEqual(e["same_recording_relative_clock_supported"],1)
        self.assertEqual(e["independent_exposure_calibration"],0)
    def test_boundary_rejected(self):
        self.assertEqual(review_profile([1,2,3],[1,2,3],[1,2,3])["reason"],"search-boundary")
    def test_disagreement_rejected(self):
        self.assertEqual(review_profile([0,1,2,3,4],[4,1,4,5,6],[6,5,4,1,4])["reason"],"split-disagreement")
if __name__=="__main__":unittest.main()
