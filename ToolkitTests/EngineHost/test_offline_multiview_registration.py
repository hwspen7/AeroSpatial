import unittest
import numpy as np
from aerospatial_tools.Observation.offline_multiview_registration import register_pair
from aerospatial_tools.Observation.offline_relative_map import project

class TestMultiviewRegistration(unittest.TestCase):
    def test_shared_image_and_different_view_checks(self):
        k=np.array([[400.,0,160.],[0,400.,120.],[0,0,1.]])
        x=np.random.default_rng(43).uniform([-2,-2,6],[2,2,10],(36,3))
        def pose(frame,points,t):
            return {"frame":frame,"rotation":np.eye(3).tolist(),"translation":list(t),
                    "landmark_ids":list(range(len(points))),"pixels":project(k,points+t).tolist()}
        a={"landmarks":x.tolist(),"poses":[pose(0,x,[.2,0,0]),pose(1,x,[0,0,0])]}
        b={"landmarks":(x/2).tolist(),"poses":[pose(1,x/2,[0,0,0]),pose(2,x/2,[-.1,0,0])]}
        self.assertTrue(register_pair(a,b,k)["accepted"])
        b["poses"][1]["pixels"]=(np.asarray(b["poses"][1]["pixels"])+20).tolist()
        self.assertFalse(register_pair(a,b,k)["accepted"])
    def test_shared_image_only_is_not_evidence(self):
        p={"frame":0,"landmark_ids":list(range(30)),"pixels":[[i*3,0] for i in range(30)]}
        a={"poses":[p],"landmarks":[]}
        self.assertEqual(register_pair(a,a,np.eye(3))["reason"],"no-independent-view-support")
if __name__=="__main__":unittest.main()
