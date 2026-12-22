import unittest
import numpy as np
from aerospatial_tools.Observation.offline_hybrid_map import seed_tie
from aerospatial_tools.Observation.offline_fragment_registration import graph_components
class TestHybridMap(unittest.TestCase):
    def test_exact_seed_identity_and_transform(self):
        points=np.array([[1.,2,3],[3.,4,5],[2.,2,7]])
        v={"point_count":3,"point_offset":0,"camera_to_component_rotation":np.eye(3).tolist(),
           "camera_origin":[1,0,0],"component_units_per_camera_unit":2.}
        mv={"landmarks":points.tolist()};p={"points":points.tolist()}
        q={"points":(2*points+[1,0,0]).tolist()}
        r=seed_tie(mv,p,v,q)
        self.assertTrue(r["accepted"])
        q["points"][0][0]+=1
        with self.assertRaises(ValueError):seed_tie(mv,p,v,q)
    def test_bridge_without_duplicate_points(self):
        parts=[{"points":[[1.,0,0]]},{"points":[[2.,0,0]]},{"points":[]}]
        common={"accepted":True,"heldout_p95_px":0.,"matches":30,"scale":1.,"rotation":np.eye(3).tolist(),"translation":[0,0,0]}
        groups,forest=graph_components(parts,[common|{"target_component":2,"source_component":0},
                                               common|{"target_component":2,"source_component":1}])
        self.assertEqual(forest,2);self.assertEqual(len(groups),1)
        self.assertEqual(len(groups[0]["points"]),2)
if __name__=="__main__":unittest.main()
