"""Independent numerical controls and explicit datum/map invariants."""

import math
from unittest import TestCase

from aerospatial_tools.Geometry.site_geodesy import (
    GeodeticPoint, LocalSite, SurveyControl, align_map_to_site,
)


class SiteGeodesyTests(TestCase):
    def setUp(self):
        self.site = LocalSite(GeodeticPoint(55, 5, 200), 'survey-site')

    def test_published_iogp_topocentric_control_forward_and_inverse(self):
        # IOGP Guidance Note 7, method 9837; decimal values from the PROJ example.
        target = GeodeticPoint(53.80939444, 2.12955, 73)
        external = (-189013.869, -128642.040, -4220.171)
        for value, control in zip(self.site.to_enu(target), external):
            self.assertAlmostEqual(value, control, delta=.002)
        reconstructed = self.site.from_enu(external)
        for value, control in zip(self.site.to_enu(reconstructed), external):
            self.assertAlmostEqual(value, control, delta=.0001)
        self.assertAlmostEqual(reconstructed.height_m, 73, delta=.002)
        self.assertAlmostEqual(reconstructed.latitude_deg, target.latitude_deg, delta=3e-8)
        self.assertAlmostEqual(reconstructed.longitude_deg, target.longitude_deg, delta=3e-8)

    def test_round_trip_dateline_pole_and_negative_height(self):
        for lat, lon, height, qlat, qlon in ((20, 179.999, -80, 20.02, -179.999),
                                              (89.999, -17, 190, 90, 128),
                                              (-89.999, 90, 50, -89.998, -98),
                                              (0, 0, 0, 0, 0)):
            with self.subTest(origin=(lat, lon)):
                site = LocalSite(GeodeticPoint(lat, lon, height), 'field')
                target = GeodeticPoint(qlat, qlon, height + 25)
                xyz = site.to_enu(target)
                for x, y in zip(site.to_enu(site.from_enu(xyz)), xyz):
                    self.assertAlmostEqual(x, y, delta=.0001)

    def test_explicit_orthometric_height_and_external_axis_order(self):
        published = GeodeticPoint(53.80939444, 2.12955, 28,
                                  vertical_datum='orthometric', vertical_reference='survey-geoid',
                                  geoid_undulation_m=45)
        xyz = self.site.to_enu(published)
        self.assertEqual(xyz, self.site.to_enu(GeodeticPoint(53.80939444, 2.12955, 73)))
        exported = self.site.geojson_coordinate(xyz)
        for x, y in zip(exported, (2.12955, 53.80939444, 73)):
            self.assertAlmostEqual(x, y, delta=.0001)
        self.assertEqual(self.site.metadata()['horizontal_datum'], 'WGS84')
        with self.assertRaises(ValueError):
            GeodeticPoint(1, 2, 3, vertical_datum='orthometric', vertical_reference='survey-geoid')
        with self.assertRaises(ValueError):
            GeodeticPoint(1, 2, 3, geoid_undulation_m=5)

    def test_relative_height_is_an_up_plane_not_an_ellipsoid_readout(self):
        original = GeodeticPoint(53.80939444, 2.12955, 73)
        expected = self.site.to_enu(original)
        actual = self.site.horizontal_enu(original.latitude_deg, original.longitude_deg,
                                          up_m=expected[2])
        for x, y in zip(actual, expected[:2]):
            self.assertAlmostEqual(x, y, delta=.0001)
        with self.assertRaises(ValueError):
            self.site.horizontal_enu(-55, -175, up_m=0)

    def controls(self):
        # A known right-handed map rotation and metre translation, generated
        # separately from the fitter. Verify agreement on unused locations.
        def control(index, local):
            x, y, z = local
            east, north, up = 4 - y, -7 + x, 2 + z
            return SurveyControl(f'mark-{index}', local, self.site.from_enu((east, north, up)))
        return ([control(i, p) for i, p in enumerate(((0, 0, 0), (3, 0, 0), (0, 4, 0), (5, 2, 1)))],
                [control(i, p) for i, p in enumerate(((10, 10, 2), (14, 11, 4), (11, 15, 3)), 10)])

    def test_external_map_alignment_consumes_fresh_holdouts_without_scale_fit(self):
        train, held = self.controls()
        result = align_map_to_site(self.site, 'camera-map', train, held)
        self.assertEqual(result.training_controls, 4)
        self.assertEqual(result.holdout_controls, 3)
        self.assertLess(result.holdout_max_m, .0001)
        for x, y in zip(result.to_enu((8, 10, 4)), (-6, 1, 6)):
            self.assertAlmostEqual(x, y, delta=.0001)
        self.assertEqual(result.site.frame_id, 'survey-site')
        self.assertEqual(result.map_frame_id, 'camera-map')

    def test_corrupt_degenerate_contradictory_and_oversized_controls_reject(self):
        train, held = self.controls()
        damaged = [held[0], held[1], SurveyControl('bad', held[2].map_xyz_m,
                                                 self.site.from_enu((90, 90, 95)))]
        degenerate = [SurveyControl(f'degenerate-{i}', (i, 0, 0), self.site.from_enu((i, 0, 0)))
                      for i in range(3)]
        for control, independent in ((train, damaged), (degenerate, held), (train, train),
                                     (train * 64, held)):
            with self.subTest(lengths=(len(control), len(independent))), self.assertRaises(ValueError):
                align_map_to_site(self.site, 'camera-map', control, independent)
        for invalid in ((math.nan, 0, 0), (91, 0, 0), (0, 182, 0), (True, 0, 0)):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                GeodeticPoint(*invalid)
        with self.assertRaises(ValueError):
            GeodeticPoint(1, 2, 3, horizontal_datum='unknown')
        with self.assertRaises(ValueError):
            self.site.from_enu((math.inf, 0, 0))
        with self.assertRaises(ValueError):
            align_map_to_site(self.site, 'camera-map', train, held, tolerance_m=.5)

    def test_dji_surveyed_takeoff_uses_the_site_vertical_datum(self):
        from aerospatial_tools.Observation.consumer_recording import DJIInput

        takeoff = self.site.from_enu((8., 12., 4.))
        expected = (28., 47., 54.)
        target = self.site.from_enu(expected)
        adapter = DJIInput(site=self.site, takeoff=takeoff, mount_signs=(1, 1, 1))
        snapshot = {'source': 'dji', 'connected': True, 'uptime': 2.,
                    'position': {'latitude': target.latitude_deg, 'longitude': target.longitude_deg},
                    'altitudeMeters': 50.}
        result, mount = adapter.convert(snapshot, epoch=2, sequence=1)
        self.assertIsNone(mount)
        self.assertAlmostEqual(result['altitude_m'], expected[2], delta=.0001)
        for x, y in zip(result['horizontal_m'], expected[:2]):
            self.assertAlmostEqual(x, y, delta=.0001)
        del snapshot['altitudeMeters']
        result, _ = adapter.convert(snapshot, epoch=2, sequence=2)
        self.assertNotIn('altitude_m', result)
        with self.assertRaises(ValueError):
            DJIInput(site=self.site, takeoff=takeoff, altitude_offset_m=4, mount_signs=(1, 1, 1))
        with self.assertRaises(ValueError):
            DJIInput(site=self.site, mount_signs=(1, 1, 1))
        with self.assertRaises(ValueError):
            adapter.convert(dict(snapshot, position=[]), epoch=2, sequence=2)
