import unittest
import numpy as np
from aerospatial_tools.Observation.offline_relative_map import project,scale_link,merge_patches,optimize_scale_on_training

class TestOfflineRelativeMap(unittest.TestCase):
    def setUp(self):
        self.k=np.array([[400.,0,159.5],[0,400.,119.5],[0,0,1.]])
        g=np.linspace(-2,2,9)
        a=np.array([[x,y,10.+.1*x] for x in g for y in g])
        shared=a-np.array([1.,0,0]); b=shared/2
        self.a={"first_frame":0,"second_frame":1,"accepted":len(a),"points":a.tolist(),
                "first_pixels":project(self.k,a).tolist(),"second_pixels":project(self.k,shared).tolist()}
        self.b={"first_frame":1,"second_frame":2,"accepted":len(b),"points":b.tolist(),
                "first_pixels":project(self.k,b).tolist(),"second_pixels":project(self.k,b-np.array([1.,0,0])).tolist()}
        self.ra={"first_frame":0,"second_frame":1,"nominal_relative_rotation":np.eye(3).tolist(),"translation_unit_direction":[-1,0,0]}
        self.rb=dict(self.ra,first_frame=1,second_frame=2)

    def test_shared_scale_and_local_merge(self):
        r=scale_link(self.a,self.b,self.ra,self.rb,self.k)
        self.assertTrue(r["accepted"]);self.assertAlmostEqual(r["relative_scale"],2.)
        parts,links=merge_patches([self.a,self.b],[self.ra,self.rb],self.k)
        self.assertEqual(len(parts),1);self.assertEqual(parts[0]["patch_count"],2);self.assertTrue(links[0]["accepted"])

    def test_scale_optimization_training_only(self):
        scale=optimize_scale_on_training([1.,2.,4.],lambda x:(x-2.5)**2)
        self.assertAlmostEqual(scale,2.5,places=5)
        check=scale_link(self.a,self.b,self.ra,self.rb,self.k,optimize=True)
        self.assertTrue(check["accepted"])

    def test_wrong_geometry_rejects(self):
        self.b["second_pixels"]=(np.array(self.b["second_pixels"])+20).tolist()
        self.assertFalse(scale_link(self.a,self.b,self.ra,self.rb,self.k)["accepted"])
        parts,links=merge_patches([self.a,self.b],[self.ra,self.rb],self.k)
        self.assertEqual(len(parts),2)

    def test_gap_refuses_join(self):
        self.b["first_frame"]=5
        self.assertFalse(scale_link(self.a,self.b,self.ra,self.rb,self.k)["accepted"])

if __name__=="__main__": unittest.main()
