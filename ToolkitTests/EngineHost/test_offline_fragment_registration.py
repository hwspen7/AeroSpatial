import unittest
import numpy as np
from aerospatial_tools.Observation.offline_fragment_registration import fit_similarity,alignment,graph_components
from aerospatial_tools.Observation.offline_relative_map import project

class TestFragmentRegistration(unittest.TestCase):
    def test_known_similarity_and_heldout(self):
        src=np.random.default_rng(9).uniform([-2,-2,5],[2,2,10],(36,3))
        r=np.array([[0.,-1,0],[1,0,0],[0,0,1]])
        scale=1.7; t=np.array([.2,.1,1.])
        target=scale*src@r.T+t
        s,R,T=fit_similarity(src,target)
        self.assertAlmostEqual(s,scale);np.testing.assert_allclose(R,r,atol=1e-7);np.testing.assert_allclose(T,t,atol=1e-7)
        k=np.array([[400.,0,160.],[0,400.,120.],[0,0,1.]])
        view={"camera_origin":[0,0,0],"camera_to_component_rotation":np.eye(3).tolist(),"component_units_per_camera_unit":1}
        a=project(k,src);b=project(k,target)
        check=alignment(src,target,a,b,view,view,k)
        self.assertTrue(check["accepted"])
        b[::3]+=20
        self.assertFalse(alignment(src,target,a,b,view,view,k)["accepted"])

    def test_fragment_forest_preserves_transform_and_rejects_edges(self):
        parts=[{"points":[[0.,0,0]]},{"points":[[1.,0,0]]},{"points":[[8.,0,0]]}]
        link={"accepted":True,"target_component":0,"source_component":1,"scale":2.,
              "rotation":np.eye(3).tolist(),"translation":[3.,0,0],"heldout_p95_px":1.,"matches":30}
        rejected={"accepted":False,"target_component":1,"source_component":2}
        groups,n=graph_components(parts,[link,rejected])
        self.assertEqual(n,1);self.assertEqual(len(groups),2)
        np.testing.assert_allclose(groups[0]["points"],[[0,0,0],[5,0,0]])
        np.testing.assert_allclose(groups[1]["points"],[[8,0,0]])
        # A duplicate cycle cannot create a second transform.
        _,n2=graph_components(parts,[link,link,rejected]);self.assertEqual(n2,1)

    def test_degenerate_rejected(self):
        x=np.c_[np.arange(5),np.zeros((5,2))]
        with self.assertRaises(ValueError):fit_similarity(x,x)
if __name__=="__main__":unittest.main()
