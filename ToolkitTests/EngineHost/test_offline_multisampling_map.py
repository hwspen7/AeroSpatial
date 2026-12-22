import unittest
import numpy as np
from aerospatial_tools.Observation.offline_multisampling_map import component_views
class TestMultisamplingMap(unittest.TestCase):
    def test_component_camera_conversion(self):
        v={"first_frame":0,"second_frame":1,"point_offset":0,"point_count":2,"camera_to_component_rotation":np.eye(3).tolist(),"camera_origin":[2.,0,0],"component_units_per_camera_unit":3.}
        p={"points":[[1,2,3],[3,4,5]],"first_pixels":[[1,1],[2,2]],"second_pixels":[[0,1],[1,2]]}
        row={"nominal_relative_rotation":np.eye(3).tolist(),"translation_unit_direction":[-1,0,0]}
        r=component_views({"points":[[5,6,9],[11,12,15]],"views":[v]},{(0,1):p},{(0,1):row})
        np.testing.assert_allclose(r["poses"][0]["translation"],[-2,0,0])
        np.testing.assert_allclose(r["poses"][1]["translation"],[-5,0,0])
        self.assertEqual(r["poses"][0]["landmark_ids"],[0,1])
if __name__=="__main__":unittest.main()
