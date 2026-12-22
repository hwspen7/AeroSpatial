import unittest
import numpy as np
import cv2
from aerospatial_tools.Observation.offline_relative_reconstruction import reconstruct_pair,carry_tracks


class TestRelativeReconstruction(unittest.TestCase):
    def setUp(self):
        self.k=np.array([[400.,0,159.5],[0,400.,119.5],[0,0,1.]])
        self.r=np.eye(3)

    def test_no_texture_yields_no_points(self):
        a=np.zeros((240,320),np.uint8)
        result=reconstruct_pair(a,a,self.k,self.r,[-1,0,0])
        self.assertEqual(result["accepted"],0)

    def test_unit_baseline_real_image_geometry(self):
        a=np.random.default_rng(23).integers(0,256,(240,320),dtype=np.uint8)
        b=cv2.warpAffine(a,np.array([[1.,0,-20.],[0,1.,0.]]),(320,240))
        r=reconstruct_pair(a,b,self.k,self.r,[-1,0,0])
        self.assertGreater(r["accepted"],25)
        xyz=np.array(r["points"])
        self.assertTrue(np.isfinite(xyz).all())
        self.assertTrue((xyz[:,2]>0).all())
        self.assertAlmostEqual(float(np.median(xyz[:,2])),20.,delta=1.)

    def test_carried_tracks_keep_shared_pixel_identity(self):
        a=np.random.default_rng(31).integers(0,256,(240,320),dtype=np.uint8)
        b=cv2.warpAffine(a,np.array([[1.,0,-10.],[0,1.,0.]]),(320,240))
        seeds=np.array([[x,y] for x in (80,120,160,200,240) for y in (60,100,140,180)],dtype=float)
        u,v=carry_tracks(a,b,seeds)
        self.assertGreater(len(u),10)
        self.assertTrue(all(any(np.array_equal(q,s) for s in seeds) for q in u))
        np.testing.assert_allclose(np.median(v-u,axis=0),[-10,0],atol=.5)

    def test_zero_baseline_rejected(self):
        a=np.zeros((240,320),np.uint8)
        with self.assertRaises(ValueError):reconstruct_pair(a,a,self.k,self.r,[0,0,0])


if __name__=="__main__":unittest.main()
