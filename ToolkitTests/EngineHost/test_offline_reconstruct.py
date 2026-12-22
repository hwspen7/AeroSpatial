"""Public video command, real compressed input, and fail-closed publication."""
import argparse
from contextlib import redirect_stdout
from datetime import datetime, timezone
from io import StringIO
import json
import math
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from aerospatial_tools import cli
from aerospatial_tools.Observation import offline_reconstruct as entry
from ToolkitTests.Observation.test_aerial_frontend import fixture


def encode(path, frames):
    height, width = frames[0].shape
    subprocess.run(['ffmpeg', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'gray',
                    '-s', f'{width}x{height}', '-r', '20', '-i', '-', '-c:v', 'libx264',
                    '-crf', '10', '-pix_fmt', 'yuv420p', str(path)],
                   input=b''.join(x.tobytes() for x in frames), check=True)


class PublicReconstructionTests(unittest.TestCase):
    def invoke(self, *args):
        output = StringIO()
        with redirect_stdout(output):
            code = cli.main(['reconstruct', *map(str, args)])
        return code, json.loads(output.getvalue())

    def test_real_mp4_produces_local_cloud_and_camera_path(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            video, result = root/'flight with spaces.mp4', root/'result'
            a, b, k, _, _ = fixture()
            encode(video, [a, b])
            identity = entry.digest(video)
            fov = math.degrees(2*math.atan(math.hypot(*a.shape)/(2*k[0, 0])))
            code, summary = self.invoke('--video', video, '--diagonal-fov', fov, '--stride', 1, '--output', result)
            self.assertEqual(code, 0, summary)
            self.assertEqual(summary['video_sha256'], identity)
            self.assertEqual(entry.digest(video), identity)
            self.assertEqual(summary['frames'], 2)
            self.assertGreater(summary['landmarks'], 25)
            self.assertEqual(summary['metric_map'], 0)
            self.assertEqual(summary['independent_reference'], 0)
            self.assertEqual(summary['global_status'], 'not-requested')
            self.assertTrue((result/'AeroSpatial-flight.html').is_file())
            self.assertTrue(list((result/'components').glob('*.ply')))
            cameras = entry.read(result/'cameras.json')
            self.assertEqual(len(cameras['components'][0]['poses']), 2)
            self.assertNotEqual(cameras['components'][0]['poses'][0]['center'], cameras['components'][0]['poses'][1]['center'])
            self.assertEqual(entry.read(result/'summary.json'), summary)
            second, error = self.invoke('--video', video, '--diagonal-fov', fov, '--output', result)
            self.assertEqual(second, 2)
            self.assertIn('already exists', error['error'])
            self.assertEqual(entry.read(result/'summary.json'), summary)

    def test_real_video_without_geometric_evidence_is_not_published(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            video, result = root/'blank.mp4', root/'result'
            frame = np.zeros((120, 160), np.uint8)
            encode(video, [frame, frame])
            code, error = self.invoke('--video', video, '--diagonal-fov', 84, '--stride', 1, '--output', result)
            self.assertEqual(code, 2)
            self.assertIn('no geometrically admitted', error['error'])
            self.assertFalse(result.exists())
            self.assertFalse(list(root.glob('aero-reconstruct-*')))

    def test_telemetry_is_not_used_to_fake_global_qualification(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            video, result = root/'flight.mp4', root/'result'
            a, b, k, _, _ = fixture()
            encode(video, [a, b])
            fov = math.degrees(2*math.atan(math.hypot(*a.shape)/(2*k[0, 0])))
            txt, decoded = root/'flight.txt', root/'decoded.json'
            txt.write_bytes(b'generated test identity only')
            frames = [{'custom': {'date_time': datetime.fromtimestamp(1700000000+i*.1, timezone.utc).isoformat()},
                       'osd': {'latitude': 40., 'longitude': -83.+i*.000001, 'height': 10.},
                       'gimbal': {'yaw': 12.}} for i in range(40)]
            entry.write(decoded, {'source_sha256': entry.digest(txt), 'decrypted': 1, 'frames': frames})
            args = ('--video', video, '--diagonal-fov', fov, '--stride', 1, '--telemetry', txt,
                    '--decoded-telemetry', decoded, '--video-start', '2023-11-14T22:13:20Z', '--offset-range', -1, 1)
            code, summary = self.invoke(*args, '--output', result)
            self.assertEqual(code, 0, summary)
            self.assertEqual(summary['global_status'], 'clock-review-rejected')
            self.assertEqual(summary['metric_map'], 0)
            self.assertFalse((result/'global').exists())
            track = entry.read(result/'telemetry-trajectory.json')
            self.assertEqual(len(track['positions']), 40)
            self.assertEqual(track['positions'][0]['quality'], 'single-source-DJI-position-unvalidated')
            self.assertEqual(entry.read(result/'clock-review.json')['same_recording_relative_clock_supported'], 0)
            txt.write_bytes(b'changed original')
            code, error = self.invoke(*args, '--output', root/'wrong')
            self.assertEqual(code, 2)
            self.assertIn('identity', error['error'])
            self.assertFalse((root/'wrong').exists())

    def test_archive_dispatches_existing_restoration_and_solver(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            archive, output = root/'archive', root/'output'
            archive.mkdir()
            parser = argparse.ArgumentParser()
            entry.arguments(parser)
            args = parser.parse_args(['--archive', str(archive), '--output', str(output)])
            def global_solver(source, dest, *, restored):
                self.assertEqual(source, archive)
                self.assertEqual(entry.read(restored), {'original': 'measurements'})
                dest.mkdir()
                entry.write(dest/'summary.json', {'metric_map': 0})
                return {'metric_map': 0}
            with patch('aerospatial_tools.Observation.offline_multiview_map.run', return_value={'original': 'measurements'}) as source, patch('aerospatial_tools.Observation.offline_global_map.run', side_effect=global_solver):
                self.assertEqual(entry.run(args), {'metric_map': 0})
                source.assert_called_once_with(archive)
            self.assertTrue((output/'summary.json').is_file())

    def test_bad_options_fail_without_touching_output(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            video, out = root/'video.mp4', root/'result'
            video.touch()
            for extra in ([], ['--diagonal-fov', 'NaN'], ['--diagonal-fov', '84', '--stride', '0'],
                          ['--diagonal-fov', '84', '--allow-dji-key-request']):
                code, _ = self.invoke('--video', video, '--output', out, *extra)
                self.assertEqual(code, 2)
                self.assertFalse(out.exists())
