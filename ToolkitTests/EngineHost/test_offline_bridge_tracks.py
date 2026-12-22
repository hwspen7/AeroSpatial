import unittest
import cv2
import numpy as np
from aerospatial_tools.Observation.offline_bridge_tracks import chained_matches,bidirectional_matches,unambiguous_union

class TestBridgeTracks(unittest.TestCase):
    def test_intermediate_images_preserve_identity(self):
        a=np.random.default_rng(80).integers(0,256,(160,240),dtype=np.uint8)
        ims=[cv2.warpAffine(a,np.array([[1.,0,dx],[0,1.,0.]]),(240,160)) for dx in (0,4,8)]
        p=np.array([[x,y] for x in range(40,180,20) for y in range(40,120,20)],float)
        matches=chained_matches(ims,p,p+[8,0])
        self.assertGreater(len(matches),20)
        self.assertTrue(all(i==j for i,j in matches))
    def test_empty_evidence(self):
        im=np.zeros((80,80),np.uint8)
        self.assertEqual(chained_matches([im,im],[],[]),[])

    def test_conflicting_tracks_are_discarded(self):
        self.assertEqual(unambiguous_union([(0,1),(3,3)],[(0,2),(3,3)]),[(3,3)])
        self.assertEqual(unambiguous_union([(0,1)],[(2,1)]),[])

    def test_two_sided_tracks_retain_identity(self):
        a=np.random.default_rng(81).integers(0,256,(160,240),dtype=np.uint8)
        ims=[cv2.warpAffine(a,np.array([[1.,0,dx],[0,1.,0.]]),(240,160)) for dx in (0,4,8)]
        p=np.array([[x,y] for x in range(40,180,20) for y in range(40,120,20)],float)
        matches=bidirectional_matches(ims,p,p+[8,0])
        self.assertGreater(len(matches),20)
        self.assertTrue(all(i==j for i,j in matches))
