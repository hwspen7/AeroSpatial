import unittest
import numpy as np
from aerospatial_tools.Observation.offline_map_placement import place_component
class TestMapPlacement(unittest.TestCase):
    def test_known_local_similarity(self):
        a=np.array([[0.,0,0],[2,0,0],[0,2,0],[2,2,1],[4,1,0],[1,4,1],[4,4,0],[2,6,2],[4,6,1]])
        b=2*a+[1,2,3]
        result=place_component(a,b)
        self.assertTrue(result["accepted"]);self.assertAlmostEqual(result["scale"],2.)
        self.assertEqual(result["independent_reference"],0)
    def test_insufficient_baseline_rejected(self):
        a=np.random.default_rng(7).random((10,3))*.01
        self.assertEqual(place_component(a,a)["reason"],"insufficient-recorded-motion-scale")
    def test_missing_views(self):
        self.assertEqual(place_component(np.ones((3,3)),np.ones((3,3)))["reason"],"insufficient-distinct-views")
if __name__=="__main__":unittest.main()
