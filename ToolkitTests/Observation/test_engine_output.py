"""Exercise the bounded public output on real passive estimates."""

import json
import unittest

import numpy as np

from aerospatial_tools.Observation.consumer_camera import PassiveCameraEngine
from aerospatial_tools.Observation.consumer_fusion import ConsumerFusion, Telemetry
from aerospatial_tools.Observation.engine_output import PassiveOutputSession, PoseOutput
from aerospatial_tools.Observation.moving_mount import MovingMount

T = 10_000_000_000
IMAGE = np.zeros((24, 24), dtype=np.uint8)


def harness(*, capacity=4):
    fusion = ConsumerFusion(T, epoch=1)
    mount = MovingMount(body_from_mount=np.eye(4), mount_from_camera=np.eye(4), epoch=1)
    engine = PassiveCameraEngine(np.array([[25., 0., 12.], [0., 25., 12.], [0., 0., 1.]]),
                                 fusion, mount, np.eye(4))
    clock = [T + 20]
    return PassiveOutputSession(engine, frame_id="survey-enu", clock=lambda: clock[0],
                                capacity=capacity), clock


class PoseOutputTests(unittest.TestCase):
    def test_estimator_source_and_callback_clock_remain_distinct_through_wire(self):
        session, clock = harness()
        accepted = session.telemetry(Telemetry(1, 0, T, horizontal_m=(2, 1), altitude_m=1), T)
        self.assertEqual(accepted.reason, "accepted")
        output = session.frame(IMAGE, T + 10)
        wire = output.to_bytes()
        packet = json.loads(wire)
        self.assertEqual(packet["frame_id"], "survey-enu")
        self.assertEqual(packet["arrival_ns"], str(T + 10))
        self.assertEqual(packet["estimate_ns"], str(T + 10))
        self.assertEqual(packet["publication_ns"], str(T + 20))
        self.assertEqual(packet["latency_ns"], "10")
        self.assertEqual(packet["telemetry"]["arrival_ns"], str(T))
        self.assertEqual(packet["telemetry"]["effective_ns"]["horizontal"], str(T - 100_000_000))
        self.assertIsNone(packet["hardware_exposure_ns"])
        self.assertEqual(packet["tracking"]["reason"], "initial")
        self.assertEqual(packet["pose"]["covariance"],
                         json.loads(json.dumps(output.record()["pose"]["covariance"])))
        self.assertEqual(PoseOutput.from_bytes(wire), output)
        self.assertEqual(session.drain(), (output,))

    def test_stale_disconnected_timeout_and_invalid_frames_publish_no_pose(self):
        session, clock = harness(capacity=4)
        session.frame(IMAGE, T + 1)
        stale = session.frame(IMAGE, T + 1).record()
        timeout = session.frame(IMAGE, T + 2, deadline_ns=0).record()
        invalid = session.frame(np.zeros((2, 2)), T + 3).record()
        for packet, state in ((stale, "stale"), (timeout, "timeout"), (invalid, "invalid")):
            self.assertEqual(packet["tracking"]["state"], state)
            self.assertIsNone(packet["pose"])
            self.assertIsNone(packet["estimate_ns"])
        session.drain()
        drop = session.disconnect(2, T + 4).record()
        self.assertEqual(drop["tracking"]["state"], "disconnected")
        self.assertIsNone(drop["telemetry"])
        self.assertEqual(drop["epoch"], "2")
        self.assertEqual(session.telemetry(Telemetry(1, 1, T + 5, altitude_m=1), T + 5).reason, "wrong-epoch")
        session.drain()
        session.telemetry(Telemetry(2, 0, T + 5, altitude_m=1), T + 5)
        clock[0] = T + 25
        self.assertEqual(session.frame(IMAGE, T + 6).record()["epoch"], "2")

    def test_backpressure_leaves_engine_and_frontier_unchanged(self):
        session, clock = harness(capacity=1)
        a = session.frame(IMAGE, T)
        with self.assertRaises(BufferError):
            session.frame(IMAGE, T + 1)
        with self.assertRaises(BufferError):
            session.disconnect(2, T + 1)
        self.assertEqual(session.drain(), (a,))
        session.frame(IMAGE, T + 1, deadline_ns=0)
        self.assertEqual(session.drain()[0].record()["sequence"], "1")
        self.assertEqual(session.telemetry(Telemetry(1, 1, T + 2, altitude_m=1), T + 2).reason, "accepted")

    def test_decode_rejects_damaged_clocks_quality_and_covariance(self):
        session, _ = harness()
        output = session.frame(IMAGE, T + 1)
        with self.assertRaises(ValueError):
            PoseOutput.from_bytes(output.to_bytes()[:10])
        for mutate in (lambda p: p.update(latency_ns="2"),
                       lambda p: p.update(hardware_exposure_ns=str(T)),
                       lambda p: p["pose"]["covariance"][0].__setitem__(0, -1),
                       lambda p: p["tracking"].update(reason=""),
                       lambda p: p.update(estimate_ns=str(T - 1))):
            value = output.record()
            mutate(value)
            with self.assertRaises(ValueError):
                PoseOutput.from_bytes(json.dumps(value).encode())

    def test_fusion_runtime_uses_bounded_covariance_and_preserves_estimate_age(self):
        session, clock = harness()
        output = session.frame(IMAGE, T).record()
        self.assertEqual(output["tracking"]["fusion_quality"], "degraded")
        self.assertTrue(np.linalg.eigvalsh(output["pose"]["covariance"]).min() > 0)
        clock[0] = T + 600_000_000
        session.telemetry(Telemetry(1, 0, T + 1, altitude_m=1), T + 1)
        report = session.frame(IMAGE, T + 550_000_000).record()
        self.assertEqual(report["telemetry"]["freshness"], "stale")
        self.assertIsNotNone(report["tracking"]["quality"])

    def test_raw_position_clock_does_not_overwrite_camera_tracking_state(self):
        from aerospatial_tools.Observation.raw_measurements import (
            DelayModel, GnssFix, GnssModel, RawObservationModel,
        )

        model = RawObservationModel(gnss=GnssModel(np.eye(6), DelayModel(.02, .01, 1.),
                                                   DelayModel(.015, .02, 1.)))
        fusion = ConsumerFusion(T, epoch=1, raw_model=model)
        mount = MovingMount(body_from_mount=np.eye(4), mount_from_camera=np.eye(4), epoch=1)
        engine = PassiveCameraEngine(np.eye(3), fusion, mount, np.eye(4))
        session = PassiveOutputSession(engine, frame_id="survey-enu", clock_domain="replay-projected-host",
                                       clock=lambda: T + 30_000_000)
        receipt = T + 25_000_000
        result = session.raw_observation(GnssFix(1, 1, receipt, (0, 0, 0), (0, 0, 0),
                                                 T + 1_000_000), receipt)
        self.assertEqual(result.used, ("gnss-position", "gnss-velocity"))
        frame, output = session.frame_with_result(IMAGE, T + 26_000_000)
        packet = output.record()
        self.assertEqual(packet["clock"], "replay-projected-host")
        self.assertEqual(packet["tracking"]["state"], frame.visual)
        raw = packet["raw_observations"]["gnss"]
        self.assertEqual(raw["effective_ns"]["gnss-position"], str(T + 1_000_000))
        self.assertEqual(raw["effective_ns"]["gnss-velocity"], str(receipt - 15_000_000))
        self.assertEqual(raw["time_basis"], {"gnss-position": "host-mapped-sensor-time",
                                             "gnss-velocity": "modeled-on-host-clock"})
        self.assertIsNone(packet["telemetry"])
