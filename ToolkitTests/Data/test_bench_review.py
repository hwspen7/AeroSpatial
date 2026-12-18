import json
import tempfile
import unittest
from pathlib import Path

from aerospatial_tools.bench_review import check_profile, check_response


class BenchReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'bench.jsonl'
        self.events = [
            ('session_start', 1, {}),
            ('arm', 1.02, {}),
            ('head', 1.1, dict(yaw=1, pitch=-2, roll=3, sensor_uptime=1.1)),
            ('telemetry', 1.1, dict(gimbal_pitch=-20, gimbal_uptime=1.05)),
            ('gimbal_command', 1.2, dict(target_pitch=-24, head_timestamp=1.1, command_uptime=1.2, generation=1, ticket=10)),
            ('gimbal_ack', 1.25, dict(target_pitch=-24, command_uptime=1.2, generation=1, ticket=10)),
            ('telemetry', 1.5, dict(gimbal_pitch=-23.5, gimbal_uptime=1.42)),
            ('telemetry', 1.6, dict(gimbal_pitch=-24, gimbal_uptime=1.55)),
            ('session_end', 2, {})]

    def review(self, events, source='dji'):
        self.path.write_text(''.join(json.dumps(dict(schemaVersion=1, sessionId='test', sequence=i,
            kind=kind, source={"arm":"app","head":"airpods"}.get(kind,source), fields=fields, uptime=t, wallTime='2026-01-01T00:00:00Z'))+'\n'
            for i,(kind,t,fields) in enumerate(events)))
        return check_response(self.path, tolerance_deg=1, deadline_s=.5)

    def test_measured_confirmation(self):
        report = self.review(self.events)
        self.assertEqual(report['confirmed_steps'], 1)
        self.assertAlmostEqual(report['max_confirmation_s'], .4)

    def test_callback_alone_stale_duplicates_and_unverified_source_blocked(self):
        e = self.events
        late = ('gimbal_ack', 1.65, e[5][2])
        result = self.review(e[:5]+e[6:8]+[late,e[-1]])
        self.assertAlmostEqual(result['max_confirmation_s'], .45)
        for bad in [e[:i]+e[i+1:] for i in range(1,9)] + [
                e[:7]+[e[6], e[-1]], e[:7]+[('disarm', 1.55, {})]+e[7:],
                e[:5]+[('gimbal_ack',1.25,dict(e[5][2],ticket=11))]+e[6:]]:
            with self.assertRaises(ValueError):
                self.review(bad)
        with self.assertRaises(ValueError):
            self.review(self.events, 'simulator')

    def test_profile_coverage(self):
        profile = dict(window_id="A", video_start=[0]*4, video_end=[120,122,123,130],
                       video_intervals=60, video_interruptions=0, duration_s=60, thermal_samples=[50, 8, 2, 1], sample_errors=0,
                       paired_fresh_samples=59, fresh_gimbal_samples=61, mean_cpu_cores=.2,
                       process_peak_rss_bytes=100000000, max_sample_gap_s=1)
        data = dict(source='DJI MSDK V4', physical_aircraft_connected=True, headphone_motion_active=True,
                    window_id="A", decoded_frames_accepted=120, decoder_decoded=122, decoder_submitted=123, complete_access_units=130,
                    evidence_class='device_observation_not_attestation', session_profile=profile)
        self.assertEqual(check_profile(data, 60)['hot_samples'], 3)
        self.assertFalse(check_profile(data,60)['performance'])
        for update in [dict(decoded_frames_accepted=300),dict(decoder_decoded=30),dict(window_id='B')]:
            with self.assertRaises(ValueError):
                check_profile(dict(data,**update),60)
        for invalid in [dict(video_interruptions=1),dict(video_start=[0]*3),dict(max_sample_gap_s=5), dict(duration_s=59), dict(thermal_samples=[1]*4),
                        dict(mean_cpu_cores=float('nan')), dict(fresh_gimbal_samples=25),
                        dict(duration_s=120), dict(max_sample_gap_s=1.5), dict(mean_cpu_cores=10**400)]:
            with self.assertRaises(ValueError):
                check_profile(dict(data, session_profile={**profile, **invalid}), 60)

        self.assertTrue(check_profile(dict(data, session_profile={**profile, 'duration_s': 74,
                                                                 'max_sample_gap_s': 1.5}), 60)['structure'])
