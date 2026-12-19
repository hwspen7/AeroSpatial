"""Calibrated physical observations drive the existing estimator state."""

from dataclasses import replace
from math import exp, pi
from time import perf_counter_ns
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from aerospatial_tools.Observation.consumer_fusion import CAPACITY, ConsumerFusion, Telemetry
from aerospatial_tools.Observation.raw_measurements import (
    BarometerModel, DelayModel, GnssFix, GnssModel, MagneticHeading, MagnetometerModel,
    PressureObservation, RawObservationModel,
)


class RawMeasurementTests(TestCase):
    def setUp(self):
        self.start = 1_000_000_000
        self.delay = DelayModel(.1, .02, .2)
        self.truth_p = np.array([2., -1., 6.])
        self.truth_v = np.array([2., 1., .4])
        self.truth_yaw = .24
        self.cov = np.diag([.5**2, .5**2, .8**2, .2**2, .2**2, .2**2])
        self.cov[0, 3] = self.cov[3, 0] = .04
        self.model = RawObservationModel(
            gnss=GnssModel(self.cov, self.delay, DelayModel(.05, .015, .2)),
            barometer=BarometerModel(100000., 5., 288., 5., 8., 1., .2, self.delay),
            magnetometer=MagnetometerModel(.12, .01, .02, DelayModel(.025, .005, .1)),
        )

    def engine(self, model=None):
        return ConsumerFusion(self.start, epoch=2, position_m=(1., -1.2, 5.1),
                              velocity_mps=(1.6, .7, .3), heading_rad=.05,
                              raw_model=self.model if model is None else model)

    def physical_readings(self, i):
        at = self.start + i * 100_000_000
        elapsed = (at - self.start) / 1e9
        position = self.truth_p + self.truth_v * (elapsed - .1)
        height = position[2]
        pressure = 100000 * exp(-(height - 5) * 9.80665 / (287.05 * 288))
        # Convert from the fixture's true ENU yaw to its magnetic bearing.
        bearing = pi / 2 - self.truth_yaw - .12
        return at, (
            GnssFix(2, i, at, tuple(position), tuple(self.truth_v)),
            PressureObservation(2, i, at, pressure),
            MagneticHeading(2, i, at, bearing),
        )

    def test_simulated_moving_host_fuses_all_calibrated_channels(self):
        fusion = self.engine()
        for i in range(1, 11):
            at, observations = self.physical_readings(i)
            reports = fusion.observe_raw_many(observations, at)
            self.assertEqual([v.reason for v in reports], ['accepted'] * 3)
            self.assertEqual(reports[0].channel_time_ns,
                             (('gnss-position', at - 100_000_000), ('gnss-velocity', at - 50_000_000)))
            self.assertEqual(reports[2].effective_ns, at - 25_000_000)
        pose = fusion.snapshot(at)
        np.testing.assert_allclose(pose.position_m, self.truth_p + self.truth_v, atol=.15, rtol=0.)
        np.testing.assert_allclose(pose.velocity_mps, self.truth_v, atol=.07, rtol=0.)
        self.assertAlmostEqual(pose.heading_rad, self.truth_yaw, delta=.03)
        self.assertGreater(np.linalg.eigvalsh(pose.covariance).min(), 0)

    def test_joint_gnss_updates_covariance_and_timestamp_override(self):
        at, (fix, _, _) = self.physical_readings(3)
        fix = replace(fix, position_ns=at - 80_000_000, velocity_ns=at - 30_000_000)
        fused = self.engine().observe_raw(fix, at)
        uncorrelated = replace(self.model, gnss=replace(self.model.gnss, covariance=np.diag(self.cov.diagonal())))
        other = self.engine(uncorrelated).observe_raw(fix, at)
        self.assertEqual(fused.channel_time_ns, (('gnss-position', at-80_000_000), ('gnss-velocity', at-30_000_000)))
        self.assertNotAlmostEqual(fused.pose.covariance[0][3], other.pose.covariance[0][3], places=5)
        pending = self.engine()
        self.assertEqual(pending.observe_raw(replace(fix, position_ns=at+1), at).reason, 'invalid')

    def test_delay_uncertainty_and_raw_calibration_are_not_implicit(self):
        at, (fix, _, bearing) = self.physical_readings(3)
        fix = replace(fix, velocity_mps=None)
        more_jitter = replace(self.model, gnss=replace(self.model.gnss,
                              position_delay=replace(self.delay, sigma_s=.2)))
        low = self.engine().observe_raw(fix, at).pose.covariance[0][0]
        high = self.engine(more_jitter).observe_raw(fix, at).pose.covariance[0][0]
        self.assertGreater(high, low)
        legacy = ConsumerFusion(self.start, epoch=2)
        self.assertIn('raw-disabled', legacy.observe_raw(fix, at).reason)
        self.assertEqual(legacy.observe(Telemetry(2, 1, at, altitude_m=2.), at).reason, 'accepted')
        self.assertEqual(self.engine().observe(Telemetry(2, 1, at, altitude_m=2.), at).reason,
                         'fused-source-not-independent')
        mag = replace(bearing, bearing_rad=pi/2 + pi - .12)
        engine = ConsumerFusion(self.start, epoch=2, heading_rad=pi-.01, raw_model=self.model)
        result = engine.observe_raw(mag, at)
        self.assertEqual(result.reason, 'accepted')
        self.assertLess(abs(abs(result.pose.heading_rad)-pi), .02)

    def test_bad_observations_are_atomic_and_disconnect_requires_a_new_epoch(self):
        fusion = self.engine()
        at, (fix, pressure, bearing) = self.physical_readings(3)
        before = fusion.snapshot(at)
        for sample, reason in (
            (replace(fix, epoch=1), 'wrong-epoch'),
            (replace(fix, receipt_ns=self.start-1_000_000_000+1), 'stale'),
            (replace(pressure, pressure_pa=0), 'invalid'),
            (replace(bearing, bearing_rad=float('nan')), 'invalid'),
            (replace(fix, position_m=(1e309, 0, 0)), 'invalid'),
            (replace(fix, position_m=(1000, 0, 0)), 'innovation'),
        ):
            with self.subTest(reason=reason):
                self.assertEqual(fusion.observe_raw(sample, at).reason, reason)
                self.assertEqual(fusion.snapshot(at), before)
        self.assertEqual(fusion.observe_raw(replace(fix, sequence=4), at).reason, 'accepted')
        self.assertEqual(fusion.observe_raw(fix, at).reason, 'duplicate-or-reordered')
        fusion.disconnect(3, at)
        self.assertEqual(fusion.observe_raw(fix, at).reason, 'wrong-epoch')
        self.assertEqual(fusion.observe_raw(replace(fix, epoch=3, sequence=0), at).reason, 'accepted')

    def test_replayed_acquisition_time_never_becomes_a_new_measurement(self):
        fusion = self.engine()
        at, (fix, _, _) = self.physical_readings(3)
        fix = replace(fix, position_ns=at - 80_000_000)
        self.assertEqual(fusion.observe_raw(fix, at).reason, 'accepted')
        advanced = at + 20_000_000
        before = fusion.snapshot(advanced)
        duplicate = replace(fix, sequence=4, receipt_ns=advanced)
        self.assertEqual(fusion.observe_raw(duplicate, advanced).reason, 'duplicate-or-reordered')
        self.assertEqual(fusion.snapshot(advanced), before)
        # A partial GNSS packet may carry independently refreshed velocity.
        velocity = replace(duplicate, position_m=None, position_ns=None)
        self.assertEqual(fusion.observe_raw(velocity, advanced).reason, 'accepted')

    def test_timeout_and_resource_exhaustion_leave_the_entire_batch_uncommitted(self):
        fusion = self.engine()
        at, readings = self.physical_readings(3)
        before = fusion.snapshot(at)
        self.assertEqual(fusion.observe_raw_many([readings[0]] * (CAPACITY + 1), at), 'capacity')
        self.assertEqual(fusion.observe_raw(readings[0], at, deadline_ns=perf_counter_ns()-1).reason,
                         'timeout')
        with patch('aerospatial_tools.Observation.consumer_fusion.perf_counter_ns',
                   side_effect=[1, 1, 1, 2, 100]):
            self.assertEqual(fusion.observe_raw_many(readings, at, deadline_ns=10), 'timeout')
        self.assertEqual(fusion.snapshot(at), before)
        self.assertEqual(fusion.observe_raw(readings[0], at).reason, 'accepted')

    def test_shared_datum_and_declination_uncertainty_do_not_average_away(self):
        delay = DelayModel(0., 0., 0.)
        model = RawObservationModel(
            barometer=BarometerModel(100000., 0., 288., .01, .01, .01, 10., delay),
            magnetometer=MagnetometerModel(0., .3, .0001, delay),
        )
        fusion = ConsumerFusion(self.start, epoch=2, raw_model=model)
        at = self.start + 100_000_000
        for i in range(1, 51):
            stamp = at - 51 + i
            self.assertEqual(fusion.observe_raw(PressureObservation(2, i, stamp, 100000.), at).reason,
                             'accepted')
            result = fusion.observe_raw(MagneticHeading(2, i, stamp, pi/2), at)
            self.assertEqual(result.reason, 'accepted')
        pose = result.pose
        # A perfect reading would still observe only sums of state and
        # constant calibration bias; this is their analytic posterior limit.
        initial_up = fusion.model.altitude_m**2
        initial_yaw = fusion.model.heading_rad**2
        self.assertGreaterEqual(pose.covariance[2][2], initial_up*100./(initial_up+100.))
        self.assertGreaterEqual(pose.covariance[6][6], initial_yaw*.09/(initial_yaw+.09))

    def test_calibration_rejects_numeric_and_physical_errors(self):
        for covariance in (np.eye(5), -np.eye(6), np.full((6, 6), np.nan),
                           self.cov + np.triu(np.ones((6, 6)), 1)):
            with self.subTest(covariance=covariance), self.assertRaises(ValueError):
                GnssModel(covariance, self.delay, self.delay)
        for delay_args in ((.6, .1, 0), (.1, -.1, 0), (.1, .1, float('inf'))):
            with self.subTest(delay=delay_args), self.assertRaises(ValueError):
                DelayModel(*delay_args)
        with self.assertRaises(ValueError):
            replace(self.model.barometer, reference_pressure_pa=-1)
        with self.assertRaises(ValueError):
            replace(self.model.magnetometer, sigma_bearing_rad=0)
