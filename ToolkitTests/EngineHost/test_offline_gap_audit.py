import unittest
from aerospatial_tools.Observation.offline_gap_audit import audit

class TestGapAudit(unittest.TestCase):
    def fixtures(self):
        return ({"source_sha256":"test","checks":[{"target_component":0,"source_component":1,"accepted":False,"matches":3,"reason":"insufficient"}]},
                {"source_sha256":"test","components":[{"last_frame":1},{"first_frame":2}]},
                {"source_sha256":"test","presentation_seconds":[0.,.25,.5]},
                {"source_sha256":"test","combined_components":2},{"placed_components":0})
    def test_reports_exact_interval(self):
        r=audit(*self.fixtures())
        self.assertEqual(r["intervals"][0]["before_pts_s"],.25)
        self.assertEqual(r["intervals"][0]["after_pts_s"],.5)
        self.assertEqual(r["accepted"],0)
    def test_source_mismatch(self):
        f=self.fixtures();f[2]["source_sha256"]="other"
        with self.assertRaises(ValueError):audit(*f)
    def test_invalid_component_index(self):
        f=self.fixtures();f[0]["checks"][0]["target_component"]=-1
        with self.assertRaises(ValueError):audit(*f)
