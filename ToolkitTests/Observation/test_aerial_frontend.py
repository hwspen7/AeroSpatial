import math
import time
import unittest

import cv2
import numpy as np

from aerospatial_tools.VisualFrontend.aerial_frontend import estimate_aerial_pair


def fixture(*, planar=False, pure_rotation=False, brighter=False):
    """Project deterministic separate surface points; poses never come from tracking."""
    rng = np.random.default_rng(81)
    size = (360, 640)
    k = np.array([[370., 0, 320], [0, 370., 180], [0, 0, 1]])
    pixels = np.array([(x, y) for y in range(25, 340, 17) for x in range(30, 615, 18)], float)
    depth = np.full(len(pixels), 5.) if planar else rng.uniform(3., 7., size=len(pixels))
    rays = (np.linalg.inv(k) @ np.c_[pixels, np.ones(len(pixels))].T).T
    points = rays * depth[:, None]
    rot = cv2.Rodrigues(np.array([.005, -.012, .009]))[0]
    translation = np.array([0., 0., 0.]) if pure_rotation else np.array([.15, -.021, .015])
    moved = (rot @ points.T).T + translation
    projected = (moved @ k.T)
    second_pixels = projected[:, :2] / projected[:, 2, None]
    patches = rng.integers(30, 215, (len(pixels), 7, 7), dtype=np.uint8)
    def draw(uv):
        image = np.full(size, 24, np.uint8)
        for center, patch in zip(uv, patches):
            u, v = np.rint(center).astype(int)
            if 4 <= u < size[1]-4 and 4 <= v < size[0]-4:
                image[v-3:v+4, u-3:u+4] = patch
        return cv2.GaussianBlur(image, (3,3), .55)
    first = draw(pixels)
    second = draw(second_pixels)
    if brighter:
        second = np.uint8(np.clip(second.astype(float)*.66+41, 0, 255))
    return first, second, k, rot, translation


class AerialFrontendTests(unittest.TestCase):
    def test_distributed_texture_yields_relative_geometry_and_quality(self):
        prev, cur, k, reference_r, reference_t = fixture(brighter=True)
        result = estimate_aerial_pair(prev, cur, k, 1_000_000_000, 1_050_000_000)
        self.assertEqual(result.status, "relative", result)
        error_r = (math.acos(np.clip((np.trace(result.rotation@reference_r.T)-1)/2,-1,1))*180/math.pi)
        direction = reference_t/np.linalg.norm(reference_t)
        self.assertLessEqual(error_r, 3.)
        self.assertGreaterEqual(np.dot(result.translation_direction, direction), math.cos(math.radians(30)))
        self.assertGreaterEqual(result.inliers,25)
        self.assertGreater(result.inlier_fraction,.5)
        self.assertGreaterEqual(result.occupied_cells,6)
        self.assertIsNone(result.translation_m)

    def test_planar_rotation_and_weak_observability_never_emit_meters(self):
        for kwargs, allowed in (({"planar":True},{"planar","low-parallax","rotation-only"}),
                                ({"pure_rotation":True},{"rotation-only","low-parallax","planar"})):
            prev, cur, k, _, _ = fixture(**kwargs)
            r = estimate_aerial_pair(prev, cur, k, 1_000_000_000, 1_050_000_000)
            self.assertIn(r.status, allowed)
            self.assertIsNone(r.translation_direction, r)
            self.assertIsNone(r.translation_m)
        blank = np.zeros((120,160),dtype=np.uint8)
        result = estimate_aerial_pair(blank,blank,np.eye(3),1_000_000_000,1_050_000_000)
        self.assertEqual(result.status,"lost")
        self.assertTrue(result.reason)

    def test_invalid_exhausted_stale_disconnected_or_expired_pair(self):
        a,b,k,_,_ = fixture()
        norm = (1_000_000_000,1_050_000_000)
        self.assertEqual(estimate_aerial_pair(a,b,k,*norm,deadline_ns=time.perf_counter_ns()-1).status,"timeout")
        self.assertEqual(estimate_aerial_pair(a,b,k,*norm,first_epoch=2,second_epoch=3).status,"disconnected")
        self.assertEqual(estimate_aerial_pair(a,b,k,1_050_000_000,1_000_000_000).status,"stale")
        self.assertEqual(estimate_aerial_pair(a,b,k,1_000_000_000,1_600_000_000).status,"stale")
        self.assertEqual(estimate_aerial_pair(a.astype(float),b,k,*norm).status,"invalid")
        bad_k=k.copy();bad_k[0,0]=float('nan')
        self.assertEqual(estimate_aerial_pair(a,b,bad_k,*norm).status,"invalid")
        oversized=np.empty((2161,4096),dtype=np.uint8)
        self.assertEqual(estimate_aerial_pair(oversized,oversized,k,*norm).status,"resource-limit")
        self.assertEqual(estimate_aerial_pair(a,b[:-1],k,*norm).status,"disconnected")
