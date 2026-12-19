"""Real durable maps cross a bounded, version-independent export boundary."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from aerospatial_tools.HostIO.map_exchange import (
    export_metric_map, load_metric_map, map_snapshot_record,
)
from aerospatial_tools.Tracking.global_loop import GlobalLoopMap, LoopFrame


class MapExchangeTests(unittest.TestCase):
    def test_real_snapshot_roundtrip_and_optional_site_alignment(self):
        with TemporaryDirectory() as d, GlobalLoopMap(Path(d, "map.db"), "rig") as store:
            store.append(LoopFrame("camera", 1, {"sample": (1, 2, 3)}), epoch=0, expected_revision=0)
            site = np.array([[0., -1., 0., 4.], [1., 0., 0., 5.], [0., 0., 1., 6.], [0., 0., 0., 1.]])
            target = Path(d, "map.json")
            record = export_metric_map(store, target, frame_id="survey-enu", source_frame_id="camera-map", site_from_map=site)
            self.assertEqual(record, load_metric_map(target))
            self.assertEqual(record["revision"], "1")
            self.assertEqual(record["coordinates"]["kind"], "site-enu")
            self.assertEqual(record["landmarks"]["sample"], [2., 6., 9.])
            self.assertEqual(record["trajectory"]["camera"]["position_m"], [4., 5., 6.])
            self.assertAlmostEqual(record["trajectory"]["camera"]["rotation_vector_rad"][2], np.pi / 2)
            self.assertEqual(record, map_snapshot_record(store, frame_id="survey-enu", source_frame_id="camera-map", site_from_map=site))
            self.assertEqual(store.snapshot()["landmarks"]["sample"], (1., 2., 3.))

    def test_expired_damaged_duplicate_and_overwrite_fail_closed(self):
        with TemporaryDirectory() as d, GlobalLoopMap(Path(d, "map.db"), "rig") as store:
            store.append(LoopFrame("camera", 1, {}), epoch=0, expected_revision=0)
            target = Path(d, "map.json")
            with self.assertRaises(TimeoutError):
                export_metric_map(store, target, frame_id="local", deadline_ns=0)
            self.assertFalse(target.exists())
            export_metric_map(store, target, frame_id="local")
            original = target.read_bytes()
            with self.assertRaises(FileExistsError):
                export_metric_map(store, target, frame_id="local")
            self.assertEqual(target.read_bytes(), original)
            target.write_bytes(original.replace(b'"revision":"1"', b'"revision":"2"'))
            with self.assertRaises(ValueError):
                load_metric_map(target)
            target.write_bytes(b'{"payload":{},"payload":{},"sha256":"damaged"}')
            with self.assertRaises(ValueError):
                load_metric_map(target)

    def test_invalid_transform_or_corrupt_store_cannot_export(self):
        with TemporaryDirectory() as d, GlobalLoopMap(Path(d, "map.db"), "rig") as store:
            target = Path(d, "map.json")
            scaled = np.diag([2., 2., 2., 1.])
            with self.assertRaises(ValueError):
                export_metric_map(store, target, frame_id="survey", source_frame_id="map", site_from_map=scaled)
            store.db.execute("UPDATE loop_graph_state SET digest='damaged'")
            with self.assertRaises(ValueError):
                export_metric_map(store, target, frame_id="survey")
            self.assertFalse(target.exists())

    def test_over_budget_file_is_refused_before_parsing(self):
        from aerospatial_tools.HostIO.map_exchange import MAX_MAP_BYTES
        with TemporaryDirectory() as d:
            target = Path(d, "oversize.json")
            with target.open("wb") as stream:
                stream.truncate(MAX_MAP_BYTES + 1)
            with self.assertRaisesRegex(ValueError, "byte budget"):
                load_metric_map(target)

    def test_survey_backed_map_retains_explicit_datum_and_held_out_residual(self):
        from aerospatial_tools.HostIO.site_geodesy import (
            GeodeticPoint, LocalSite, SurveyControl, align_map_to_site,
        )

        site = LocalSite(GeodeticPoint(45., 6., 120.), "survey")
        control_xyz = [(0., 0., 0.), (2., 0., 0.), (0., 2., 0.),
                       (1., 0., 2.), (2., 2., 1.), (0., 3., 2.)]
        shift = np.array([4., 5., 6.])
        points = [SurveyControl(str(i), xyz, site.from_enu(shift + xyz))
                  for i, xyz in enumerate(control_xyz)]
        alignment = align_map_to_site(site, "camera-map", points[:3], points[3:])
        with TemporaryDirectory() as d, GlobalLoopMap(Path(d, "map.db"), "rig") as store:
            store.append(LoopFrame("camera", 1, {"point": (0., 0., 0.)}), epoch=0, expected_revision=0)
            target = Path(d, "map.json")
            record = export_metric_map(store, target, alignment=alignment)
            self.assertEqual(load_metric_map(target), record)
            coords = record["coordinates"]
            self.assertEqual(coords["frame_id"], "survey")
            self.assertEqual(coords["source_frame_id"], "camera-map")
            self.assertEqual(coords["survey"]["site"]["origin"]["vertical_datum"], "ellipsoid")
            self.assertEqual(coords["survey"]["holdout_controls"], 3)
            self.assertEqual(coords["survey"]["holdout_max_m"], alignment.holdout_max_m)
            self.assertLess(coords["survey"]["holdout_max_m"], alignment.tolerance_m)
            with self.assertRaisesRegex(ValueError, "relabeled|relabelled"):
                map_snapshot_record(store, frame_id="different-site", alignment=alignment)

    def test_survey_map_preserves_enrolled_datum_and_rejects_rehashed_datum_error(self):
        from hashlib import sha256

        from aerospatial_tools.HostIO.site_geodesy import (
            GeodeticPoint, LocalSite, SurveyControl, align_map_to_site,
        )

        site = LocalSite(GeodeticPoint(40., -83., 200., vertical_datum="orthometric",
                                      vertical_reference="survey-benchmark", geoid_undulation_m=-30.),
                         "surveyed-site")
        shift = np.array([4., 5., 6.])
        controls = [SurveyControl(str(i), point, site.from_enu(np.array(point)+shift))
                    for i, point in enumerate(((0., 0., 0.), (2., 0., 0.), (0., 3., 0.),
                                               (4., 5., 2.), (5., 7., 1.), (8., 5., 0.)))]
        alignment = align_map_to_site(site, "local-map", controls[:3], controls[3:])
        with TemporaryDirectory() as d, GlobalLoopMap(Path(d, "map.db"), "rig") as store:
            store.append(LoopFrame("camera", 1, {"sample": (1, 2, 3)}), epoch=0, expected_revision=0)
            target = Path(d, "map.json")
            export_metric_map(store, target, alignment=alignment)
            record = load_metric_map(target)
            survey = record["coordinates"]["survey"]
            self.assertEqual(survey["site"]["origin"]["vertical_datum"], "orthometric")
            self.assertEqual(survey["site"]["origin"]["ellipsoidal_height_m"], 170.)
            self.assertLess(survey["holdout_max_m"], .02)
            np.testing.assert_allclose(record["landmarks"]["sample"], [5., 7., 9.], atol=.02, rtol=0)
            valid = target.read_bytes()
            for defect in ("height", "control-count"):
                with self.subTest(defect=defect):
                    envelope = json.loads(valid)
                    survey = envelope["payload"]["coordinates"]["survey"]
                    if defect == "height":
                        survey["site"]["origin"]["ellipsoidal_height_m"] = 200.
                        error = "survey height datum"
                    else:
                        from aerospatial_tools.HostIO.site_geodesy import _MAX_CONTROLS
                        survey["holdout_controls"] = _MAX_CONTROLS
                        error = "survey control budget"
                    canonical = json.dumps(envelope["payload"], ensure_ascii=True, sort_keys=True,
                                           separators=(",", ":"), allow_nan=False).encode("ascii")
                    envelope["sha256"] = sha256(canonical).hexdigest()
                    target.write_text(json.dumps(envelope), encoding="ascii")
                    with self.assertRaisesRegex(ValueError, error):
                        load_metric_map(target)
