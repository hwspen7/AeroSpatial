import math
import unittest

import numpy as np

from aerospatial_tools.Observation.consumer_fusion import ConsumerFusion, Telemetry

S = 1_000_000_000
TIME = 10 * S


def sample(index, at=TIME, **fields):
    return Telemetry(epoch=1, sequence=index, receipt_ns=at, **fields)


class ConsumerObservationTests(unittest.TestCase):
    def test_telemetry_observations_affect_pose_and_uncertainty(self):
        core = ConsumerFusion(TIME, epoch=1)
        same = core.snapshot(TIME)
        result = core.observe(sample(1, horizontal_m=(3.0, -1.0), altitude_m=3.0,
                                     heading_rad=0.2, velocity_mps=(1, 0, 0)),
                              TIME)
        self.assertEqual(result.used, ("horizontal", "altitude", "heading", "velocity"))
        pose = result.pose
        self.assertGreater(pose.position_m[0], same.position_m[0])
        self.assertLess(pose.position_m[1], same.position_m[1])
        self.assertGreater(pose.position_m[2], same.position_m[2])
        self.assertGreater(pose.velocity_mps[0], same.velocity_mps[0])
        self.assertGreater(pose.heading_rad, same.heading_rad)
        self.assertTrue(np.all(np.diag(pose.covariance) < np.diag(same.covariance)))
        self.assertGreater(np.linalg.eigvalsh(pose.covariance).min(), 0)

    def test_telemetry_delay_stale_duplicate_corrupt_and_jump(self):
        core = ConsumerFusion(TIME, epoch=1, velocity_mps=(2, 0, 0))
        model = core.model
        reading = sample(1, horizontal_m=(-2 * model.delay_s, 0))
        receipt = core.observe(reading, TIME)
        self.assertAlmostEqual(receipt.pose.position_m[0], 0, places=10)
        self.assertEqual(receipt.effective_ns, TIME - round(model.delay_s * S))
        self.assertGreater(receipt.pose.covariance[0][0], 0)
        self.assertEqual(core.observe(reading, TIME).reason, "duplicate-or-reordered")
        self.assertEqual(core.snapshot(TIME), receipt.pose)
        self.assertEqual(core.observe(sample(2, TIME - S, altitude_m=8), TIME).reason, "stale")
        self.assertEqual(core.observe(sample(2, altitude_m=math.nan), TIME).reason, "invalid")
        self.assertEqual(core.observe(sample(2, horizontal_m=(10_000, 0)), TIME).reason, "innovation")
        self.assertEqual(core.snapshot(TIME), receipt.pose)

    def test_generation_timeout_capacity_and_recovery(self):
        core = ConsumerFusion(TIME, epoch=1)
        self.assertEqual(core.observe(sample(1, altitude_m=1), TIME).reason, "accepted")
        after = TIME + S
        self.assertEqual(core.snapshot(after).quality, "degraded")
        self.assertEqual(core.observe_many((sample(i, after, altitude_m=1) for i in range(2, 164)), after),
                         "capacity")
        self.assertEqual(core.snapshot(after).quality, "degraded")
        core.disconnect(2, after)
        self.assertEqual(core.observe(sample(3, after, altitude_m=1), after).reason, "wrong-epoch")
        current = Telemetry(epoch=2, sequence=0, receipt_ns=after, altitude_m=1)
        self.assertEqual(core.observe(current, after).reason, "accepted")
        self.assertEqual(core.snapshot(after).quality, "bounded")
        with self.assertRaises(ValueError):
            core.snapshot(TIME)
