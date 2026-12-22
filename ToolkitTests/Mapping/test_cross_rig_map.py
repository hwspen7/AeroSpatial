"""Exercise independently surveyed metric maps from different calibration identities."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from aerospatial_tools.metric_slam import MetricMap
from aerospatial_tools.online_map_merge import merge_sessions
from aerospatial_tools.submap_alignment import align_sessions
from aerospatial_tools.submap_catalog import SubmapCatalog
from aerospatial_tools.submap_refresh import snapshot_token


class CrossRigTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.path = Path(workspace.name) / "maps.sqlite"
        self.proof = self.path.with_suffix(".json")
        rng = np.random.default_rng(4125)
        self.xyz = rng.uniform(-0.75, 0.75, (56, 3))
        self.desc = rng.integers(0, 256, (56, 32), dtype=np.uint8)
        angle = 0.37
        c, s = np.cos(angle), np.sin(angle)
        self.r = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
        self.t = np.array([1.2, -0.4, 0.6])
        self.extra = rng.uniform(-0.5, 0.5, (12, 3))
        self.extra_desc = rng.integers(0, 256, (12, 32), dtype=np.uint8)
        self.target_xyz = np.vstack((self.project(self.xyz[:40]), self.extra))
        self.target_desc = np.vstack((self.desc[:40], self.extra_desc))
        self.put("source", "front-camera", self.xyz, self.desc)
        self.put("target", "replacement-camera", self.target_xyz, self.target_desc)
        surveyed = rng.uniform(-0.7, 0.7, (24, 3))
        self.expected_digest = self.tokens()
        self.record = {
            "schema": "aerospatial.cross-rig-map-registration",
            "units": "meters",
            "handedness": "right",
            "descriptors": "aerospatial-binary-landmarks",
            "source_session": "source",
            "target_session": "target",
            "source_frame": "frame-source",
            "target_frame": "frame-target",
            "source_calibration": "front-camera",
            "target_calibration": "replacement-camera",
            "source_snapshot": self.expected_digest[0],
            "target_snapshot": self.expected_digest[1],
            "references": [
                dict(id=f"survey-{i}", role="fit" if i < 12 else "holdout",
                     source=a.tolist(), target=b.tolist())
                for i, (a, b) in enumerate(zip(surveyed, self.project(surveyed)))
            ],
        }

    def put(self, name, calibration, xyz, desc):
        path = self.path.with_name(name + ".sqlite")
        labels = [f"landmark-{i:03}" for i in range(len(xyz))]
        with MetricMap(path, calibration) as record:
            for t in (1, 2):
                record.observe(t, dict(zip(labels, xyz)),
                               descriptors=dict(zip(labels, map(bytes, desc))))
        with SubmapCatalog(self.path) as catalog:
            catalog.add(path, session_id=name, frame_id="frame-" + name,
                        calibration=calibration, cell_m=5.0)

    def project(self, xyz):
        return xyz @ self.r.T + self.t

    def tokens(self):
        with SubmapCatalog(self.path, read_only=True) as catalog:
            return tuple(snapshot_token(catalog, name)["snapshot"] for name in ("source", "target"))

    def registration(self):
        raw = json.dumps(self.record, allow_nan=False).encode()
        self.proof.write_bytes(raw)
        return hashlib.sha256(raw).hexdigest()

    def merge(self, **changes):
        options = dict(expected_source_snapshot=self.expected_digest[0],
                       expected_target_snapshot=self.expected_digest[1],
                       registration_sha256=self.registration())
        options.update(changes)
        with SubmapCatalog(self.path) as catalog:
            return merge_sessions(catalog, "source", "target", self.proof, **options)

    def assertRejected(self, message):
        before = self.path.read_bytes()
        proof_hash = self.registration()
        with SubmapCatalog(self.path, read_only=True) as catalog:
            with self.assertRaisesRegex(ValueError, message):
                align_sessions(catalog, "source", "target", registration=self.proof,
                               registration_sha256=proof_hash)
        with self.assertRaisesRegex(ValueError, message):
            self.merge()
        self.assertEqual(before, self.path.read_bytes())
        self.assertEqual(self.tokens(), self.expected_digest)

    def test_independent_holdout_query_and_durable_merge(self):
        # Real verification computes this from an independently withheld point,
        # not from the fitted control set or synthetic landmark correspondences.
        self.record["references"][-1]["target"][0] += 0.004
        digest = self.registration()
        with SubmapCatalog(self.path, read_only=True) as catalog:
            with self.assertRaisesRegex(ValueError, "same calibration"):
                align_sessions(catalog, "source", "target")
            transform = align_sessions(catalog, "source", "target", registration=self.proof,
                                       registration_sha256=digest)
            self.assertEqual((transform.source_calibration, transform.calibration),
                             ("front-camera", "replacement-camera"))
            self.assertEqual(transform.survey_holdout_pairs, 12)
            self.assertAlmostEqual(transform.survey_holdout_max_m, 0.004, places=8)
            self.assertLessEqual(transform.survey_holdout_max_m, 0.02)
            print(f"independent cross-rig holdout: {transform.survey_holdout_pairs} landmarks, "
                  f"maximum {transform.survey_holdout_max_m:.6f} m (limit 0.020000 m)")
            np.testing.assert_allclose(transform.target_from_source, np.block([
                [self.r, self.t[:, None]], [np.zeros((1, 3)), np.ones((1, 1))]
            ]), atol=1e-9)
            hit = catalog.query_cross_rig(3, self.xyz[:40], self.desc[:40], calibration="front-camera",
                                          source="source", target="target", registration=self.proof,
                                          registration_sha256=digest)
            self.assertEqual((hit.session_id, hit.frame_id), ("target", "frame-target"))
            np.testing.assert_allclose(hit.pose.position, self.t, atol=2e-7)
        report = self.merge()
        self.assertEqual((report["new_landmarks"], report["common_landmarks"], report["registration_sha256"]),
                         (16, 40, digest))
        with SubmapCatalog(self.path, read_only=True) as catalog:
            self.assertEqual(catalog.db.execute("PRAGMA integrity_check").fetchone(), ("ok",))
            self.assertEqual(catalog.db.execute("SELECT hex(registration_digest) FROM map_merge").fetchone(),
                             (digest.upper(),))
            hit = catalog.query(4, self.xyz[20:], self.desc[20:], calibration="replacement-camera")
            self.assertEqual(hit.frame_id, "frame-target")
            np.testing.assert_allclose(hit.pose.position, self.t, atol=2e-7)
            with self.assertRaisesRegex(ValueError, "retired"):
                align_sessions(catalog, "source", "target", registration=self.proof,
                               registration_sha256=digest)

    def test_wrong_identity_units_axes_feature_family_and_snapshot_fail_closed(self):
        for key, value, issue in [
            ("source_calibration", "unauthorized", "identity"),
            ("target_frame", "other-frame", "identity"),
            ("source_session", "other-session", "identity"),
            ("units", "millimeters", "contract"),
            ("handedness", "left", "contract"),
            ("descriptors", "another-family", "contract"),
            ("source_snapshot", "0" * 64, "snapshot"),
        ]:
            with self.subTest(key=key):
                original, self.record[key] = self.record[key], value
                try:
                    self.assertRejected(issue)
                finally:
                    self.record[key] = original

    def test_holdout_error_and_consistent_but_wrong_survey_fail_closed(self):
        holdout = self.record["references"][-1]
        holdout["target"][0] += 0.2
        self.assertRejected("holdout")
        holdout["target"][0] -= 0.2
        for point in self.record["references"]:
            point["target"][0] += 0.2
        self.assertRejected("contradicts overlapping")

    def test_alias_is_rejected_without_catalog_change(self):
        # True stable descriptors exist, but another source landmark uses an
        # identical target descriptor. A registration cannot choose which one.
        with SubmapCatalog(self.path) as catalog, catalog.db:
            catalog.db.execute("DELETE FROM map_session WHERE id='source'")
        self.path.with_name("source.sqlite").unlink()
        tampered = self.desc.copy()
        tampered[-1] = tampered[0]
        self.put("source", "front-camera", self.xyz, tampered)
        self.expected_digest = self.tokens()
        self.record["source_snapshot"] = self.expected_digest[0]
        self.assertRejected("ambiguous")

    def test_readonly_timeout_tampering_and_capacity_cannot_commit(self):
        before = self.path.read_bytes()
        proof_hash = self.registration()
        with SubmapCatalog(self.path, read_only=True) as catalog:
            with self.assertRaisesRegex(ValueError, "writable"):
                merge_sessions(catalog, "source", "target", self.proof,
                               expected_source_snapshot=self.expected_digest[0],
                               expected_target_snapshot=self.expected_digest[1],
                               registration_sha256=proof_hash)
            with self.assertRaisesRegex(ValueError, "query calibration"):
                catalog.query_cross_rig(5, self.xyz[:40], self.desc[:40], calibration="unrelated",
                                        source="source", target="target", registration=self.proof,
                                        registration_sha256=proof_hash)
        with self.assertRaisesRegex(TimeoutError, "deadline"):
            self.merge(deadline_ns=1)
        with self.assertRaisesRegex(ValueError, "capacity"):
            self.merge(maximum_landmarks=67)
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.merge(registration_sha256="f" * 64)
        self.assertEqual(before, self.path.read_bytes())
        with SubmapCatalog(self.path) as catalog, catalog.db:
            catalog.db.execute("UPDATE map_session SET payload=zeroblob(length(payload)) WHERE id='target'")
        corrupted = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.merge()
        self.assertEqual(corrupted, self.path.read_bytes())


if __name__ == "__main__":
    unittest.main()
