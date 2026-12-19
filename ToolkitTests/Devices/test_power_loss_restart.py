import json
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest

from aerospatial_tools.Devices.power_loss_restart import inspect_capture
from aerospatial_tools.Devices.physical_attestation import make_review, trust_entry
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from hashlib import sha256


def digest(data):
    return sha256(data).hexdigest()


class PowerLossRestartTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.commit = "a" * 40
        self.key = Ed25519PrivateKey.generate()
        self.report = dict(schema="aerospatial.power-loss-restart", source="software-rehearsal",
                           commit=self.commit, capture_id="b" * 32,
                           device={"platform": "test-linux-x86_64", "firmware": "synthetic-test-firmware",
                                   "storage": "disposable-fixture", "filesystem": "ext4", "instrument": "synthetic-test-meter"},
                           trials=[])
        self.trace = []
        for i, boundary in enumerate(("before-commit", "after-commit-before-ack", "after-ack"), 1):
            name = f"cut-{i}"
            data = bytes([i, 0, 0, 0, 2])
            for phase in ("before", "after"):
                (self.root / f"{name}-{phase}.bin").write_bytes(data)
            acknowledged = [{"generation": 1, "digest": digest(b"first")}]
            submitted = acknowledged + [{"generation": 2, "digest": digest(b"second")}]
            self.report["trials"].append(dict(trial=name, boundary=boundary, baseline=submitted,
                acknowledged=2 if i == 3 else 1, recovered=submitted if i > 1 else acknowledged,
                damaged_before=f"{name}-before.bin", damaged_after=f"{name}-after.bin"))
            self.trace.append(dict(trial=name, boundary=boundary, acknowledged=2 if i == 3 else 1, boot_before=f"boot-{i}", boot_after=f"boot-{i+1}",
                armed=100 * i, unpowered=100 * i + 1, restored=100 * i + 2, mounted=100 * i + 3))

    def write(self, *, sign=False):
        report = self.root / "report.json"
        trace = self.root / "instrument.json"
        review = self.root / "review.json"
        trust = self.root / "trust.json"
        report.write_text(json.dumps(self.report))
        trace.write_text(json.dumps(self.trace))
        if sign:
            statement = make_review(self.key, witness="fixture-witness", profile="power-loss-restart",
                commit=self.commit, capture_id=self.report["capture_id"], source="instrument-export",
                digests={"report": digest(report.read_bytes()), "instrument": digest(trace.read_bytes()),
                         **{f"raw-{t['trial']}": digest((self.root / t["damaged_before"]).read_bytes())
                            for t in self.report["trials"]}})
            review.write_text(json.dumps(statement))
            trust.write_text(json.dumps(trust_entry("fixture-witness", self.key.public_key())))
        return report, trace, review, trust

    def test_rehearsal_validates_numeric_contract_without_physical_pass(self):
        report, trace, _, _ = self.write()
        self.assertFalse(inspect_capture(report, trace, commit=self.commit, rehearsal=True)["passed"])
        with self.assertRaises(ValueError):
            inspect_capture(report, trace, commit=self.commit)

    def test_actual_cli_keeps_rehearsal_zero_and_preserves_all_inputs(self):
        report, trace, _, _ = self.write()
        before = {path.name: digest(path.read_bytes()) for path in self.root.iterdir()}
        args = [sys.executable, "-m", "aerospatial_tools.Validation.audit_gate", "power-loss-restart",
                "--report", str(report), "--instrument", str(trace), "--commit", self.commit]
        receipt = subprocess.run([*args, "--rehearsal"], capture_output=True, text=True, timeout=10)
        self.assertEqual(receipt.returncode, 1, receipt.stderr)
        self.assertEqual(json.loads(receipt.stdout), dict(passed=False, source="software-rehearsal",
            hardware_attested=False, contract_valid=True, trials=3))
        self.assertEqual(subprocess.run(args, capture_output=True, timeout=10).returncode, 1)
        self.assertEqual({path.name: digest(path.read_bytes()) for path in self.root.iterdir()}, before)

    def test_rejects_lost_ack_gap_corruption_and_unchanged_boot(self):
        report = self.report["trials"][-1]
        saved = report["recovered"]
        report["recovered"] = saved[:1]
        with self.assertRaisesRegex(ValueError, "acknowledged"):
            inspect_capture(*self.write()[:2], commit=self.commit, rehearsal=True)
        report["recovered"] = saved[::-1]
        with self.assertRaisesRegex(ValueError, "prefix"):
            inspect_capture(*self.write()[:2], commit=self.commit, rehearsal=True)
        report["recovered"] = saved
        (self.root / report["damaged_after"]).write_bytes(b"overwritten")
        with self.assertRaisesRegex(ValueError, "damage"):
            inspect_capture(*self.write()[:2], commit=self.commit, rehearsal=True)
        (self.root / report["damaged_after"]).write_bytes((self.root / report["damaged_before"]).read_bytes())
        self.trace[-1]["boot_after"] = self.trace[-1]["boot_before"]
        with self.assertRaisesRegex(ValueError, "instrument"):
            inspect_capture(*self.write()[:2], commit=self.commit, rehearsal=True)

    def test_signed_envelope_cannot_upgrade_software_rehearsal(self):
        report, trace, review, trust = self.write(sign=True)
        with self.assertRaisesRegex(ValueError, "source"):
            inspect_capture(report, trace, commit=self.commit, review=review, trust=trust)
