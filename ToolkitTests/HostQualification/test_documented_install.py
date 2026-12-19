from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from aerospatial_tools.HostQualification.documented_editable import verify_document


class EditableDocTests(unittest.TestCase):
    def test_both_platform_recipes_are_current(self):
        root = Path(__file__).resolve().parents[2]
        self.assertTrue(verify_document(root))

    def test_missing_windows_recipe_is_refused(self):
        root = Path(__file__).resolve().parents[2]
        with TemporaryDirectory() as directory:
            bad = Path(directory)/"development.md"
            text = (root/"Docs/Development/DEVELOPMENT.md").read_text(encoding="utf-8")
            bad.write_text(text.replace(".venv\\Scripts\\Activate.ps1", "activation missing"), encoding="utf-8")
            with self.assertRaises(ValueError):
                verify_document(root, document=bad)
