import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from aerospatial_tools.Distribution import sdk_release_signatures as signing


REVISION = "a" * 40


class ReleaseSignatureTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.archive = self.root / "sdk-linux-x86_64.tar.gz"
        self.manifest = self.root / "sdk-linux-x86_64.json"
        self.bundle = self.root / "sdk-linux-x86_64.sigstore.json"
        (self.root / "independent").mkdir()
        self.trust = self.root / "independent" / "trusted-root.jsonl"
        for path in (self.archive, self.manifest, self.bundle, self.trust):
            path.write_text("unit test input", encoding="utf-8")

    def check(self, **kwargs):
        return signing.verify_pair(self.archive, self.manifest, self.bundle, REVISION, **kwargs)

    @patch.object(signing.subprocess, "run")
    def test_both_subjects_require_exact_identity(self, execute):
        execute.return_value = subprocess.CompletedProcess([], 0, json.dumps([{"verificationResult": {}}]), "")
        paths = self.check(trusted_root=self.trust)
        self.assertEqual(len(paths), 2)
        for index, call in enumerate(execute.call_args_list):
            command = call.args[0]
            self.assertEqual(command[:3], ["gh", "attestation", "verify"])
            self.assertEqual(Path(command[3]), (self.manifest, self.archive)[index].resolve(strict=True))
            self.assertIn(signing.REPOSITORY, command)
            self.assertIn(signing.SIGNER, command)
            self.assertIn(signing.CANONICAL_REF, command)
            self.assertIn("--deny-self-hosted-runners", command)
            self.assertEqual(command[command.index("--source-digest")+1], REVISION)
            self.assertEqual(command[command.index("--signer-digest")+1], REVISION)
            self.assertEqual(command[command.index("--custom-trusted-root")+1], str(self.trust.resolve(strict=True)))

    @patch.object(signing.subprocess, "run")
    def test_missing_bundle_refused_before_cli(self, execute):
        self.bundle.unlink()
        with self.assertRaisesRegex(ValueError, "attestation bundle"):
            self.check()
        execute.assert_not_called()

    @patch.object(signing.subprocess, "run")
    def test_unknown_identity_and_missing_verified_results_refused(self, execute):
        for result in (subprocess.CompletedProcess([], 1, "", "unexpected certificate identity"),
                       subprocess.CompletedProcess([], 0, "[]", "")):
            execute.return_value = result
            with self.assertRaisesRegex(ValueError, "signed SDK"):
                self.check()

    @patch.object(signing.subprocess, "run")
    def test_metadata_accepted_but_rejected_binary_is_not_a_success(self, execute):
        execute.side_effect = [subprocess.CompletedProcess([], 0, '[{"verificationResult":{}}]', ""),
                               subprocess.CompletedProcess([], 1, "", "subject digest does not match")]
        with self.assertRaisesRegex(ValueError, "signed SDK"):
            self.check()
        self.assertEqual(execute.call_count, 2)
