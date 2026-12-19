from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import os

from aerospatial_tools.HostQualification.documented_editable import verify_document, require_editable_uri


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

    def test_canonical_file_uri_matches_physical_directory(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root/"source with space and %"
            source.mkdir()
            alias = source
            if os.name != "nt":
                alias = root/"lexical"
                alias.symlink_to(source, target_is_directory=True)
            require_editable_uri(source.resolve().as_uri(), alias)
            require_editable_uri(alias.absolute().as_uri(), source)
            other = root/"other"
            other.mkdir()
            for location in (other.as_uri(), root.as_uri(), source.as_uri()+"?mode=ro",
                             "https://somewhere.invalid/path", "file://foreign.invalid/source",
                             "file:source"):
                with self.subTest(location=location), self.assertRaises(ValueError):
                    require_editable_uri(location, source)
