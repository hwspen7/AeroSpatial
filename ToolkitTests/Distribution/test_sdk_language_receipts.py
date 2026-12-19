import unittest

from aerospatial_tools.Distribution.sdk_language_receipts import check_language_receipt


class SDKLanguageReceiptTests(unittest.TestCase):
    def setUp(self):
        self.pin = {"library_sha256": "a" * 64, "abi_minor": 6}
        self.native = {
            "status": "passed",
            "legacy_runtime_client": "legacy-sdk-client: ABI 1.6 passed",
            "sha256": "a" * 64,
            "installed_language_contracts": {
                "sdk_sha256": "a" * 64,
                "library_path": "/extracted/lib/libaerospatial_sdk.so",
                "c": {"status": "passed", "verdict": "installed-c-sdk: ABI 1.6 passed"},
                "python": {"status": "passed", "verdict": "Python ABI negotiation, graph, and calibrated IMU bracket"},
                "swift": {"status": "passed", "verdict": "installed-swift-sdk: ABI 1.6 passed"},
            },
        }

    def test_exact_subject_and_all_supported_languages_required(self):
        self.assertEqual(check_language_receipt(self.native, self.pin, "Linux")["c"]["status"], "passed")
        self.native["installed_language_contracts"]["swift"] = {"status": "not-supported"}
        with self.assertRaisesRegex(ValueError, "Swift"):
            check_language_receipt(self.native, self.pin, "Linux")

    def test_other_bytes_or_relative_load_path_are_refused(self):
        self.native["installed_language_contracts"]["sdk_sha256"] = "b" * 64
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            check_language_receipt(self.native, self.pin, "Linux")
        self.native["installed_language_contracts"]["sdk_sha256"] = "a" * 64
        self.native["installed_language_contracts"]["library_path"] = "relative/libaerospatial_sdk.so"
        with self.assertRaisesRegex(ValueError, "load path"):
            check_language_receipt(self.native, self.pin, "Linux")
