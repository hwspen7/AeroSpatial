import json
import tempfile
from pathlib import Path
import unittest
from hashlib import sha256
from aerospatial_tools.Observation.offline_research_pipeline import verify_txt,run

class TestOfflineResearchPipeline(unittest.TestCase):
    def test_verifies_original_txt_identity(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/"flight-record.txt").write_bytes(b"record")
            (p/"txt-decoded.json").write_text(json.dumps({"decrypted":1,"source_sha256":sha256(b"record").hexdigest()}))
            self.assertEqual(verify_txt(p),sha256(b"record").hexdigest())
            (p/"flight-record.txt").write_bytes(b"changed")
            with self.assertRaises(ValueError):verify_txt(p)

    def test_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            with self.assertRaises(FileExistsError):run(p,"visual.json",p)
            self.assertTrue(p.exists())

if __name__=="__main__": unittest.main()
