
from pathlib import Path
import runpy
import subprocess
import unittest
from urllib.error import HTTPError
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[2]


class PublicResumeTests(unittest.TestCase):
    def setUp(self):
        self.release = runpy.run_path(str(ROOT / "Scripts/Distribution/resume-sdk-public-matrix.py"))
        self.receipt = {
            "status": "passed",
            "source": "unpublished-ci-artifacts",
            "verified_targets": 3,
            "verified_archives": 6,
            "targets": [
                dict(system=system, architecture=arch,
                     old=dict(revision="a0929f934da5e2a516437254f87556d68eeb62e2", manifest_sha256="a"*64, tag="sdk-old"),
                     new=dict(revision="2"*40, manifest_sha256="b"*64, tag="sdk-new"))
                for system, arch in (("Linux", "x86_64"), ("Windows", "x86_64"), ("Darwin", "arm64"))
            ],
        }

    def test_absence_of_either_release_does_not_dispatch(self):
        absent = HTTPError("https://api.github.com/missing", 404, "Not Found", {}, None)
        present = dict(tag_name="sdk-old", draft=False, prerelease=True, published_at="time")
        for outcomes in ((absent,), (present, absent)):
            with self.subTest(outcomes=len(outcomes)):
                contents = Mock(side_effect=outcomes)
                dispatch = Mock()
                result = self.release["resume"](self.receipt, lookup=contents, dispatch=dispatch)
                self.assertEqual(result, 22)
                dispatch.assert_not_called()

    def test_valid_exact_public_release_metadata_dispatches_only_read_only_workflow(self):
        def lookup(url):
            tag = url.rsplit("/", 1)[1]
            return dict(tag_name=tag, draft=False, prerelease=True, published_at="time")
        dispatch = Mock(return_value=subprocess.CompletedProcess([], 0))
        self.assertEqual(self.release["resume"](self.receipt, lookup=lookup, dispatch=dispatch), 0)
        command = dispatch.call_args.args[0]
        self.assertEqual(command[:4], ["gh", "workflow", "run", "sdk-release-assets.yml"])
        self.assertIn("candidate_revision=" + "2"*40, command)
        self.assertEqual(command[command.index("--ref")+1], "sdk-new")
        self.assertIn("old_manifest_sha_macos=" + "a"*64, command)
        self.assertNotIn("sign_bundles=true", command)
        self.assertNotIn("sdk-publication.yml", command)

    def test_extra_or_mismatched_target_fails_before_network(self):
        self.receipt["targets"][0]["architecture"] = "arm64"
        lookup = Mock()
        dispatch = Mock()
        with self.assertRaisesRegex(ValueError, "target"):
            self.release["resume"](self.receipt, lookup=lookup, dispatch=dispatch)
        lookup.assert_not_called()
        dispatch.assert_not_called()
