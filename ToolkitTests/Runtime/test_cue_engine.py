import math
import os
import unittest
from aerospatial_tools.cue_engine import CueEngine


@unittest.skipUnless(os.environ.get('AEROSPATIAL_SDK'), 'shared C SDK not requested')
class CueTests(unittest.TestCase):
    def test_heading_sweep(self):
        with CueEngine(os.environ['AEROSPATIAL_SDK']) as engine:
            for sequence in range(1, 10001):
                yaw = sequence % 360
                a = math.radians(yaw)
                t = 1000 * sequence
                angle, elevation, distance = engine.step(sequence, t, t+1, 1, [yaw, 0, 0],
                                                         [math.sin(a), math.cos(a), 1])
                self.assertAlmostEqual(angle, 0)
                self.assertAlmostEqual(elevation, 45)
                self.assertAlmostEqual(distance, math.sqrt(2))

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


class NegotiationTests(unittest.TestCase):
    def test_version_size_and_feature_gate(self):
        import ctypes as c
        from unittest.mock import patch
        from aerospatial_tools.native_abi import load_sdk, _Info
        with patch('aerospatial_tools.native_abi.c.CDLL') as loader:
            for major, minor, size, flags in [(2, 0, 24, 16), (1, 1, 24, 16),
                                              (1, 3, 12, 16), (1, 2, 24, 0)]:
                def query(addr, capacity):
                    self.assertEqual(capacity, c.sizeof(_Info))
                    c.cast(addr, c.POINTER(_Info))[0] = _Info(size, major, minor, 0, flags)
                    return 1
                loader.return_value.as_native_abi_info.side_effect = query
                with self.assertRaises(RuntimeError):
                    load_sdk(__file__, features=16)
