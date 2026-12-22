import dataclasses
import unittest
from enum import IntEnum
from aerospatial_tools.Observation.offline_dji_txt import build_payload, json_value, require_authorization


class Mode(IntEnum):
    FIRST = 1


@dataclasses.dataclass
class Value:
    unknown: bytes
    mode: Mode


class HeaderOnly:
    version = 14
    details = {"name": "fixture"}

    def fetch_keychains(self, *args):
        raise AssertionError("header inspection contacted network")


class TestOfflineDJITxt(unittest.TestCase):
    def test_preserves_bytes_enum_and_nonfinite(self):
        self.assertEqual(json_value(Value(b"\x00\xff", Mode.FIRST)), {
            "unknown": {"encoding": "base64", "data": "AP8="},
            "mode": {"enum": "Mode", "name": "FIRST", "value": 1}})
        self.assertEqual(json_value(float("inf")), {"nonfinite_source_value": "inf"})

    def test_metadata_only_never_marks_decrypted(self):
        result = build_payload(b"header", HeaderOnly())
        self.assertEqual(result["decrypted"], 0)
        self.assertEqual(result["records"], [])
        self.assertEqual(result["frames"], [])

    def test_encrypted_decode_requires_both_permissions(self):
        for permission, key in ((False, "key"), (True, None), (False, None)):
            with self.assertRaises(PermissionError):
                build_payload(b"header", HeaderOnly(), decode=True,
                              allow_request=permission, api_key=key)

    def test_legacy_authorization(self):
        require_authorization(12, False, None)

    def test_rejects_unrepresented_type(self):
        with self.assertRaises(TypeError):
            json_value(object())


if __name__ == "__main__":
    unittest.main()
