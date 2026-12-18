import os
import unittest
from aerospatial_tools.cue_engine import CueEngine


@unittest.skipUnless(os.environ.get('AEROSPATIAL_SDK'), 'shared C SDK not requested')
class CueTests(unittest.TestCase):
    def test_real_library(self):
        with CueEngine(os.environ['AEROSPATIAL_SDK']) as engine:
            bearing, elevation, distance = engine.step(1, 10, 12, 1, [0]*3, [1, 0, 1])
            self.assertAlmostEqual(bearing, 90)
            self.assertAlmostEqual(elevation, 45)
            self.assertAlmostEqual(distance, 2**.5)
            with self.assertRaises(ValueError):
                engine.step(1, 10, 12, 1, [0]*3, [1, 0, 1])
            with self.assertRaises(ValueError):
                engine.step(2, 15, 500000016, 0, [0]*3, [0, 1, 0])
        with self.assertRaises(RuntimeError):
            engine.step(2, 15, 16, 0, [0]*3, [0, 1, 0])
