import unittest,tempfile,json
from pathlib import Path
from aerospatial_tools.Observation.offline_map_export import run
class TestOfflineMapExport(unittest.TestCase):
    def test_partition_and_no_overwrite(self):
        graph={"components":[{"points":[[0.,1,2]]},{"points":[[3.,4,5]]}]}
        placement={"common_coordinate_hypotheses":[{"source_component":0,"points":[[7.,8,9]]}],"unplaced_components":[1]}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"result";r=run(graph,placement,p)
            self.assertEqual(r["placed_points"],1);self.assertEqual(r["unplaced_points"],1)
            self.assertIn("element vertex 1",(p/"provisional-common-frame.ply").read_text())
            with self.assertRaises(FileExistsError):run(graph,placement,p)
    def test_duplicate_disposition_fails(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):run({"components":[{"points":[]}]},{"common_coordinate_hypotheses":[{"source_component":0,"points":[]}],"unplaced_components":[0]},Path(d)/"out")
if __name__=="__main__":unittest.main()
