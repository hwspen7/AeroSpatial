"""Long-route scale works through the production durable map path."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from aerospatial_tools.metric_slam import MetricMap


class RouteScaleTests(unittest.TestCase):
    def test_incremental_landmark_reads_are_batched_with_unchanged_pose(self):
        rng = np.random.default_rng(17)
        ids = [f"landmark-{i:04}" for i in range(800)]
        xyz = rng.normal(0, 1, (len(ids), 3))
        with TemporaryDirectory() as workspace:
            with MetricMap(Path(workspace) / "landmarks.sqlite", "survey") as mapping:
                mapping.observe(1, dict(zip(ids, xyz)))
                selects = []
                mapping.db.set_trace_callback(
                    lambda sql: selects.append(sql) if "hits FROM metric_points" in sql else None)
                shift = np.array([3., 1., -.3])
                value = mapping.observe(2, dict(zip(reversed(ids), reversed(xyz - shift))))
                np.testing.assert_allclose(value.position, shift, atol=1e-7)
                self.assertEqual(value.inliers, len(ids))
                self.assertEqual(len(selects), 4)

    def test_durable_route_worker_reports_separate_phases_and_geometry(self):
        from aerospatial_tools.MapQualification.long_route_scale import _refuse, run_route

        result = run_route()
        self.assertTrue(result["passed"])
        self.assertEqual(result["source"]["frames"], 161)
        self.assertEqual(result["source"]["distance_m"], 3200.)
        phases = result["phases"]
        self.assertEqual(set(phases), {"incremental", "merge", "reopen"})
        self.assertEqual(len({x["pid"] for x in phases.values()}), 3)
        self.assertTrue(all(x["peak_rss_bytes"] > 0 for x in phases.values()))
        self.assertTrue(all(x["elapsed_ns"] > 0 for x in phases.values()))
        self.assertEqual(phases["reopen"]["verified_frames"], 161)
        self.assertEqual(phases["reopen"]["missing_landmarks"], 0)
        self.assertGreater(phases["merge"]["added_landmarks"], 0)
        self.assertEqual(set(phases["merge"]["refusals"]),
                         {"timeout", "corrupt-registration", "stale-snapshot", "capacity"})
        self.assertEqual(set(phases["incremental"]["refusals"]),
                         {"stale", "nonfinite", "capacity", "disconnected"})
        self.assertEqual(phases["incremental"]["journal_mode"], "wal")
        self.assertEqual(phases["incremental"]["synchronous"], 2)

        # A faulty operation that writes a WAL generation before reporting
        # refusal must be detected even if the main file is unchanged.
        with TemporaryDirectory() as workspace:
            path = Path(workspace) / "wal.sqlite"
            with MetricMap(path, "survey", durable_wal=True) as mapping:
                def false_refusal():
                    with mapping.db:
                        mapping.db.execute("UPDATE metric_info SET calibration='changed'")
                    raise ValueError("simulated refusal")
                with self.assertRaisesRegex(ValueError, "changed durable bytes"):
                    _refuse(path, false_refusal, ValueError, "simulated refusal")

    def test_public_route_refuses_damaged_archive(self):
        from aerospatial_tools.MapQualification.long_route_scale import recorded_route

        with TemporaryDirectory() as workspace:
            path = Path(workspace) / "vicon.zip"
            path.write_bytes(b"corrupt")
            with self.assertRaises(ValueError):
                recorded_route(path)


if __name__ == "__main__":
    unittest.main()
