import unittest
import numpy as np
from aerospatial_tools.Observation.offline_multiview_map import checked_resection,within_recovery_window,descriptor_relocalization
from aerospatial_tools.Observation.offline_relative_map import project

class TestMultiviewMap(unittest.TestCase):
    def test_real_projected_3d_pose(self):
        points=np.random.default_rng(33).uniform([-2,-2,5],[2,2,12],(90,3))
        k=np.array([[400.,0,160.],[0,400.,120.],[0,0,1.]])
        t=np.array([-.2,.1,0.5]);uv=project(k,points+t)
        result=checked_resection(points,uv,k)
        self.assertIsNotNone(result);np.testing.assert_allclose(result[1],t,atol=1e-5)
        self.assertLess(result[3],1e-4)
        uv[::3]+=30
        self.assertIsNone(checked_resection(points,uv,k))
    def test_recovery_is_bounded(self):
        self.assertTrue(within_recovery_window(0.,.8))
        self.assertFalse(within_recovery_window(0.,1.))
        self.assertFalse(within_recovery_window(1.,0.))
    def test_blank_descriptor_fallback(self):
        img=np.zeros((200,200),np.uint8)
        i,p=descriptor_relocalization(img,img,[[100,100]])
        self.assertEqual(len(i),0)
        self.assertEqual(len(p),0)
    def test_insufficient_points(self):
        self.assertIsNone(checked_resection(np.zeros((3,3)),np.zeros((3,2)),np.eye(3)))
if __name__=="__main__":unittest.main()
