from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from aerospatial_tools.Governance.regional import DeploymentPolicy
from aerospatial_tools.privacy import redact_session
from aerospatial_tools.scene_export import export_scene
from aerospatial_tools.camera_stream import serve


class RegionalTests(unittest.TestCase):
    def test_profiles_and_unknown_default_deny(self):
        events = []
        policy = DeploymentPolicy({"office": {("collect", "camera")},
                                   "archive": {("export", "session")}}, events.append)
        policy.require("office", "collect", "camera")
        policy.require("archive", "export", "session")
        for region, action, data in (("archive", "collect", "camera"),
                                     ("office", "export", "session"),
                                     ("unknown", "collect", "camera"), (None, "export", "session")):
            with self.assertRaises(PermissionError):
                policy.require(region, action, data)
        self.assertEqual([row["allowed"] for row in events], [True, True, False, False, False, False])

    def test_production_paths_deny_before_io(self):
        events = []
        policy = DeploymentPolicy({"site": {("collect", "camera")}}, events.append)
        with TemporaryDirectory() as work:
            folder = Path(work)
            absent, out = folder/"missing", folder/"out"
            with self.assertRaises(PermissionError):
                redact_session(absent, out, policy=policy, region="site")
            with self.assertRaises(PermissionError):
                export_scene(absent, out, policy=policy, region="site")
            with self.assertRaises(PermissionError):
                serve(absent, absent, None, out, policy=policy, region="site")
            self.assertFalse(out.exists())
        self.assertEqual([(x["action"], x["allowed"]) for x in events],
                         [("export",False), ("export",False), ("collect",True), ("retain",False)])

    def test_audit_failure_denies(self):
        def blocked(event):
            raise OSError("cannot persist")
        policy = DeploymentPolicy({"site": {("collect", "camera")}}, blocked)
        with self.assertRaises(PermissionError):
            policy.require("site", "collect", "camera")

    def test_allowed_session_export_publishes_after_decision(self):
        events = []
        policy = DeploymentPolicy({"office": {("export", "session")}}, events.append)
        fixture = Path(__file__).resolve().parents[2]/"Fixtures/session.jsonl"
        with TemporaryDirectory() as work:
            destination = Path(work)/"approved.jsonl"
            count = redact_session(fixture, destination, policy=policy, region="office")
            self.assertGreater(count, 0)
            self.assertEqual(len(destination.read_text().splitlines()), count)
            with self.assertRaises(PermissionError):
                redact_session(fixture, Path(work)/"unmanaged.jsonl", region="office")
        self.assertEqual([(event["allowed"], event["region"]) for event in events],
                         [(True, "office")])
