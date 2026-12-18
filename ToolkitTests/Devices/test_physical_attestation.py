"""Real Ed25519 verification at the physical-evidence trust boundary."""

import base64
import json
from pathlib import Path
import tempfile
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from aerospatial_tools.Devices.physical_attestation import (
    make_review, trust_entry, verify_review,
)


class PassiveEvidenceReviewTests(unittest.TestCase):
    def setUp(self):
        scope=tempfile.TemporaryDirectory()
        self.addCleanup(scope.cleanup)
        root=Path(scope.name)
        self.review=root/'review.json'
        self.trust=root/'witnesses.json'
        self.witness=Ed25519PrivateKey.generate()
        self.trust.write_text(json.dumps(trust_entry('bench-witness',self.witness.public_key())))
        self.case=dict(profile='airpods',commit='a'*40,capture_id='b'*32,
                       source='instrument-export',digests={'observations':'c'*64,'trace':'d'*64})

    def sign(self,key=None,**changes):
        self.review.write_text(json.dumps(make_review(
            key or self.witness,witness='bench-witness',**dict(self.case,**changes))))

    def verify(self,**changes):
        return verify_review(self.review,self.trust,**dict(self.case,**changes))

    def test_valid_witness_repository_capture_and_raw_hashes_are_bound(self):
        self.sign()
        self.assertEqual(self.verify(),'bench-witness')
        for changes in (dict(profile='passive-camera'),dict(commit='e'*40),dict(capture_id='f'*32),
                        dict(source='device-export'),dict(digests={'observations':'1'*64,'trace':'d'*64})):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.verify(**changes)

    def test_forged_witness_raw_digests_and_missing_authority_refused(self):
        self.sign(Ed25519PrivateKey.generate())
        with self.assertRaises(ValueError):
            self.verify()
        self.sign()
        forged=json.loads(self.review.read_text())
        forged['statement']['digests']['trace']='8'*64
        self.review.write_text(json.dumps(forged))
        with self.assertRaises(ValueError):
            self.verify(digests={'observations':'c'*64,'trace':'8'*64})
        self.trust.unlink()
        with self.assertRaises(OSError):
            self.verify()

    def test_empty_ambiguous_malformed_or_fixture_statements_refused(self):
        self.sign()
        for raw in ('','{}','{"statement":{},"statement":{},"signature": "bad"}'):
            with self.subTest(raw=raw):
                self.review.write_text(raw)
                with self.assertRaises(ValueError):
                    self.verify()
        for source in ('fixture','simulator',''):
            with self.subTest(source=source), self.assertRaises(ValueError):
                self.sign(source=source)
        with self.assertRaises(ValueError):
            self.sign(digests={})

    def test_trust_store_cannot_be_replaced_by_attestation_supplied_key(self):
        self.sign()
        payload=json.loads(self.review.read_text())
        payload['public_key']=base64.b64encode(self.witness.public_key().public_bytes(
            Encoding.Raw,PublicFormat.Raw)).decode()
        self.review.write_text(json.dumps(payload))
        with self.assertRaises(ValueError):
            self.verify()
