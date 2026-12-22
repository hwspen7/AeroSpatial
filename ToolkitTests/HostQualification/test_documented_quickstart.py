from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from aerospatial_tools.HostQualification.documented_quickstart import verify_document, suite_count


class QuickstartDocTests(unittest.TestCase):
    def test_document_separates_base_demo_from_locked_regression(self):
        root = Path(__file__).resolve().parents[2]
        self.assertTrue(verify_document(root))

    def test_skipped_and_empty_suites_do_not_pass(self):
        for output in ("Ran 2 tests in 0.1s\nOK (skipped=1)\n",
                       "Ran 0 tests in 0.1s\nOK\n",
                       "attempted only\n", "Ran 2 tests in 0.1s\nFAILED (errors=1)\n"):
            with self.subTest(output=output), self.assertRaises(ValueError):
                suite_count(output)
        self.assertEqual(suite_count("Ran 15 tests in 0.1s\n\nOK\n"), 15)

    def test_both_documented_shells_expose_identical_demo_commands(self):
        from aerospatial_tools.HostQualification.documented_quickstart import shell_recipe
        root = Path(__file__).resolve().parents[2]
        self.assertEqual(shell_recipe(root, windows=True), shell_recipe(root, windows=False))
