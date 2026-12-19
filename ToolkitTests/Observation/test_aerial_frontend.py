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
        self._assert_passive_epoch_and_timeout_reject_without_advancing_frontier()

    def test_passive_path_exports_observability_with_calibrated_ground_only(self):
        from aerospatial_tools.Observation.consumer_camera import PassiveCameraEngine
        from aerospatial_tools.Observation.consumer_fusion import ConsumerFusion
        from aerospatial_tools.Observation.ground_scale import GroundHeight
        from aerospatial_tools.Observation.moving_mount import MovingMount
        from aerospatial_tools.VisualFrontend.aerial_frontend import GroundConstraint

        a,b,k,R,t=fixture(planar=True)
        t0,t1=1_000_000_000,1_050_000_000
        first=np.diag([1.,-1.,-1.]);second=first@R.T
        delta=-second@t
        datum="fixture-certified-horizontal-plane"
        g0=GroundConstraint(GroundHeight(5.,.01,1.,datum,plane_certified=True),first,.0002,t0)
        g1=GroundConstraint(GroundHeight(5.+delta[2],.01,1.05,datum,plane_certified=True),second,.0002,t1)
        mount=MovingMount(epoch=1,body_from_mount=np.eye(4),mount_from_camera=np.eye(4),fixed=True)
        no_exposure=PassiveCameraEngine(k, ConsumerFusion(t0,epoch=1),mount,np.eye(4))
        no_exposure.frame(a,t0,ground=g0)
        result=no_exposure.frame(b,t1,ground=g1)
        self.assertIsNone(result.visual_translation_m)
        self.assertEqual(result.visual_quality["metric_reason"],"uncharacterized-shutter")
        configured=PassiveCameraEngine(k, ConsumerFusion(t0,epoch=1),mount,np.eye(4),documented_global_shutter=True)
        configured.frame(a,t0,ground=g0)
        result=configured.frame(b,t1,ground=g1)
        self.assertEqual(result.scale_provenance,"surveyed-ground-height")
        self.assertFalse(result.hardware_exposure_verified)
        self.assertAlmostEqual(result.visual_translation_m[2],delta[2],places=10)
        self.assertLessEqual(np.linalg.norm(np.asarray(result.visual_translation_m)-delta),.15)
        self.assertGreaterEqual(result.visual_quality["inliers"],25)
        self.assertEqual(configured.frame(b,t1,ground=g1).visual,"stale")
        sequence = PassiveCameraEngine(k, ConsumerFusion(t0, epoch=1), mount, np.eye(4),
                                       documented_global_shutter=True)
        sequence.frame(a, t0)
        handoff = sequence.frame(a, t1, ground=GroundConstraint(
            GroundHeight(5., .01, 1.05, datum, plane_certified=True), first, .0002, t1))
        self.assertIsNone(handoff.visual_translation_m)
        self.assertNotEqual(handoff.visual, "invalid")
        t2 = t1 + 50_000_000
        recovered = sequence.frame(b, t2, ground=GroundConstraint(
            GroundHeight(5.+delta[2], .01, 1.10, datum, plane_certified=True), second, .0002, t2))
        self.assertEqual(recovered.scale_provenance, "surveyed-ground-height")


    def _assert_passive_epoch_and_timeout_reject_without_advancing_frontier(self):
        from aerospatial_tools.Observation.consumer_camera import PassiveCameraEngine
        from aerospatial_tools.Observation.consumer_fusion import ConsumerFusion
        from aerospatial_tools.Observation.moving_mount import MovingMount
        from aerospatial_tools.VisualFrontend.aerial_frontend import ReadoutConstraint

        a, b, k, _, _ = fixture()
        t0, t1, t2 = 1_000_000_000, 1_050_000_000, 1_100_000_000
        mount = MovingMount(epoch=1, body_from_mount=np.eye(4),
                            mount_from_camera=np.eye(4), fixed=True)
        engine = PassiveCameraEngine(k, ConsumerFusion(t0, epoch=1), mount, np.eye(4))
        expired = time.perf_counter_ns() - 1
        self.assertEqual(engine.frame(a, t0, deadline_ns=expired).visual, "timeout")
        self.assertEqual(engine.frame(a, t0).visual, "initial")
        self.assertEqual(engine.frame(b, t1, deadline_ns=expired).visual, "timeout")
        self.assertEqual(engine.frame(b, t1).visual_quality["status"], "relative")
        engine.disconnect(2, t2)
        engine.enroll_visual_anchor(np.eye(4))
        delayed = ReadoutConstraint(None, (), t2, 1, 0., 1., .5)
        fault = engine.frame(a, t2, readout=delayed)
        self.assertEqual(fault.visual, "disconnected")
        self.assertEqual(fault.visual_quality["reason"], "readout-epoch-changed")
        self.assertIsNone(fault.visual_translation_m)
        self.assertEqual(engine.frame(a, t2).visual, "initial")
        self.assertEqual(engine.frame(b, t2 + 50_000_000).visual_quality["status"], "relative")
