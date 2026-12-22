"""Physical evidence gate always fails closed when claims are missing."""
import importlib.util
import math
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("device_acceptance", ROOT / "Scripts" / "device-acceptance.py")
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)


class DeviceAcceptanceTests(unittest.TestCase):
    def example(self):
        return dict(device_model="DJI Mavic Air 2", ios_version="18.0", dji_sdk_version="4.16.2",
                    aircraft_firmware="1.0.0", physical_device=True, propellers_removed=True,
                    manual_controller_ready=True, sdk_linked=True, sdk_registered=True,
                    verified_mavic_air_2=True, manual_stop_observed=True, disconnect_stopped_video=True,
                    encoded_callbacks=100, complete_access_units=95, decoded_pixel_buffers=94,
                    queue_p95_ms=4, decode_p95_ms=12, decode_p99_ms=20, peak_rss_mb=180,
                    evidence_log_sha256="a" * 64, operator_review="reviewed device capture")

    def test_missing_real_evidence_is_blocked(self):
        self.assertTrue(mod.audit({}))
        self.assertTrue(mod.audit({"simulated": True}))

    def test_explicit_complete_record_passes_structural_gate(self):
        self.assertEqual(mod.audit(self.example()), [])
        self.assertTrue(mod.audit(dict(self.example(), peak_rss_mb=0)))

    def test_simulation_flag_and_raw_log_digest(self):
        import hashlib
        import tempfile
        import subprocess
        import sys
        import json
        record = self.example()
        self.assertTrue(mod.audit(dict(record, simulated=True)))
        with tempfile.TemporaryDirectory() as root:
            raw = pathlib.Path(root)/'bench.log'
            evidence = pathlib.Path(root)/'review.json'
            raw.write_bytes(b'fixture')
            record['evidence_log_sha256'] = hashlib.sha256(raw.read_bytes()).hexdigest()
            evidence.write_text(json.dumps(record))
            args = [sys.executable, SPEC.origin, str(evidence), '--log', str(raw)]
            self.assertEqual(subprocess.run(args, capture_output=True).returncode, 0)
            raw.write_bytes(b'changed')
            self.assertEqual(subprocess.run(args, capture_output=True).returncode, 2)

    def test_negative_and_malformed_metrics_are_blocked(self):
        record = self.example()
        record["decoded_pixel_buffers"] = record["complete_access_units"] + 1
        record["decode_p95_ms"] = float("nan")
        record["physical_device"] = 1
        self.assertGreaterEqual(len(mod.audit(record)), 3)

    def test_extreme_integer_is_rejected_without_overflow(self):
        self.assertTrue(any('queue_p95_ms' in e for e in mod.audit(dict(self.example(), queue_p95_ms=10**400))))
        self.assertTrue(any('uncertainty' in e for e in mod.audit(dict(self.example(),
            camera_capture_clock_verified=True, measured_capture_clock_uncertainty_ms=10**400))))

    def test_unverified_clock_claim_is_blocked(self):
        record = self.example()
        record["camera_capture_clock_verified"] = True
        self.assertTrue(any("uncertainty" in err for err in mod.audit(record)))


    def reconnect_fixture(self):
        record=self.example()
        record['reconnect_schema']='aerospatial.video-reconnect/1'
        record['reconnect_trials']=[]
        for i in range(3):
            t=9_007_199_254_740_995 + i*20_000_000_000
            record['reconnect_trials'].append(dict(
                link_lost_ns=str(t), cleared_ns=str(t+800_000_000),
                link_restored_ns=str(t+3_000_000_000), keyframe_ns=str(t+4_000_000_000),
                fresh_video_ns=str(t+4_100_000_000), fresh_telemetry_ns=str(t+4_600_000_000),
                stale_video_published=0, stale_telemetry_published=0,
                video_from_new_keyframe=True, telemetry_from_new_observation=True))
        return record

    def test_reconnect_gate_requires_three_distinct_clean_cycles(self):
        from copy import deepcopy
        record=self.reconnect_fixture()
        self.assertEqual(mod.audit_reconnect(record),[])
        for field,value in [
            ('cleared_ns','1'),('link_restored_ns','9007199254740996'),
            ('keyframe_ns','9999999999999999999'),('fresh_telemetry_ns','0'),
            ('stale_telemetry_published',1),('stale_video_published',True),
            ('video_from_new_keyframe',False),('telemetry_from_new_observation','yes'),
        ]:
            with self.subTest(field=field):
                bad=deepcopy(record)
                bad['reconnect_trials'][0][field]=value
                self.assertTrue(mod.audit_reconnect(bad))
        self.assertTrue(mod.audit_reconnect(dict(record,reconnect_trials=record['reconnect_trials'][:2])))
        self.assertTrue(mod.audit_reconnect(dict(record,reconnect_trials=[record['reconnect_trials'][0]]*3)))

    def test_strict_reconnect_requires_matching_raw_log_and_never_attests_device(self):
        from hashlib import sha256
        import json
        import subprocess
        import sys
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as root:
            log=pathlib.Path(root)/'test-fixture.log'
            log.write_bytes(b'synthetic unit-test bytes, not field evidence')
            evidence=pathlib.Path(root)/'reconnect.json'
            record=dict(self.reconnect_fixture(),evidence_log_sha256=sha256(log.read_bytes()).hexdigest())
            evidence.write_text(json.dumps(record))
            cmd=[sys.executable,SPEC.origin,str(evidence),'--require-reconnect']
            rejected=subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(rejected.returncode,2)
            self.assertIn('--log',rejected.stdout)
            accepted=subprocess.run([*cmd,'--log',str(log)],capture_output=True,text=True)
            self.assertEqual(accepted.returncode,0,accepted.stdout+accepted.stderr)
            report=json.loads(accepted.stdout.splitlines()[0])
            self.assertFalse(report['attestation'])
            self.assertTrue(report['digest_matched'])
            self.assertEqual(report['reconnect_trials_checked'],3)


if __name__ == "__main__":
    unittest.main()
