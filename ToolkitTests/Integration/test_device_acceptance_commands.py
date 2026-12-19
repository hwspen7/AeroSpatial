"""Run the production evidence checkers as external processes; no devices are attested."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[2]
GATE = ROOT / 'Scripts' / 'Validation' / 'device-acceptance-gate.py'


class DeviceAcceptanceCommands(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.evidence = self.base / 'evidence.json'
        self.raw = self.base / 'trace.log'
        self.raw.write_bytes(b'fixture trace\n')
        self.evidence.write_text('{}', encoding='utf-8')

    def command(self, *args):
        return subprocess.run([sys.executable, str(GATE), *map(str, args)], cwd=ROOT,
                              capture_output=True, timeout=20, text=True)

    def reject(self, cmd, detail):
        result = self.command(*cmd)
        self.assertEqual(result.stdout, '0\n', result.stderr)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(detail, result.stderr)
        return result

    def test_blank_documents_reach_each_real_checker(self):
        cases = {
            'video-reconnect': ([self.evidence, self.raw], 'physical preflight evidence is incomplete'),
            'field-track': ([self.evidence]*3, 'evidence-rejected'),
            'accelerator': ([self.evidence]*3+[self.raw], 'evidence-rejected'),
            'airpods': ([self.evidence, self.raw], 'physical recording'),
            'passive-camera': ([self.evidence, self.raw], 'physical'),
            'iphone-endurance': ([self.evidence, self.raw], 'physical'),
        }
        for kind, (paths, detail) in cases.items():
            with self.subTest(kind=kind):
                self.reject([kind, *paths], detail)

    def test_real_numerical_path_succeeds_on_fixture_but_marker_blocks_device_pass(self):
        # Deterministic synthetic evidence exercises the checker itself,
        # then the wrapper refuses the explicitly disclosed fixture.
        initial=9_007_199_254_740_999
        shared=dict(metric=True, shared_frame_id='grid', clock_id='clock', capture_id='capture',
                    simulated=False, recording_kind='field', source_clock_verified=True,
                    clock_uncertainty_ns=1_000_000)
        poses=[dict(time=str(initial+i*250_000_000), xyz=[i/100.,0,0]) for i in range(121)]
        truth=[dict(time=str(initial+i*250_000_000+1_000_000), xyz=[i/100.+.01,0,0])
               for i in range(121)]
        values=[dict(shared,role='estimator',producer_id='software',trajectory=poses),
                dict(shared,role='independent-reference',producer_id='survey',trajectory=truth,fixture=True),
                dict(schema='aerospatial.field-registration/1',capture_id='capture',frame_id='grid',
                     fit_source='surveyed-control-points',held_out_controls=4,held_out_p95_m=.01,
                     operator_review='generated fixture only')]
        paths=[self.base/f'input-{i}.json' for i in range(3)]
        for path,value in zip(paths,values):
            path.write_text(json.dumps(value), encoding='utf-8')
        direct=subprocess.run([sys.executable,str(ROOT/'Scripts'/'qualification-field-track.py'),*map(str,paths)],
                              cwd=ROOT,capture_output=True,text=True,timeout=20)
        self.assertEqual(direct.returncode,0,direct.stderr)
        self.assertEqual(json.loads(direct.stdout)['decision'],'numerical-gates-met')
        self.assertIs(json.loads(direct.stdout)['attestation'],False)
        self.reject(['field-track',*paths],'declares fixture or simulated evidence')

    def test_missing_invalid_and_explicitly_untrusted_inputs_print_zero(self):
        self.reject(['airpods', self.evidence], 'required')
        self.reject(['airpods', self.evidence, self.base/'missing'],'path not found')
        self.reject(['airpods', self.evidence, self.base],'regular file')
        self.evidence.write_text('{"bad":', encoding='utf-8')
        self.reject(['airpods', self.evidence, self.raw],'malformed evidence')
        self.evidence.write_text('{"physical_device":true,"simulated":true}', encoding='utf-8')
        self.reject(['airpods', self.evidence, self.raw],'declares fixture or simulated evidence')
        self.evidence.write_text('{"physical_device":false}', encoding='utf-8')
        self.reject(['airpods', self.evidence, self.raw],'declares fixture or simulated evidence')

    def test_duplicate_nonfinite_and_oversized_evidence_fail_closed(self):
        for payload, detail in (
            ('{"simulated": true, "simulated": false}', 'duplicate JSON field'),
            ('{"reading":NaN}', 'nonfinite JSON constant'),
        ):
            self.evidence.write_text(payload,encoding='utf-8')
            self.reject(['airpods', self.evidence, self.raw],detail)
        with self.evidence.open('wb') as file:
            file.truncate(64*1024**2+1)
        self.reject(['airpods', self.evidence, self.raw],'exceeds 64 MiB')

    def test_actual_unauthorized_path_refuses_without_output_side_effect(self):
        if os.name=='posix' and os.getuid()!=0:
            try:
                self.evidence.chmod(0)
                self.reject(['airpods', self.evidence, self.raw],'Permission denied')
            finally:
                self.evidence.chmod(0o600)
        self.reject(['passive-camera', self.base/'unavailable', self.raw],'path not found')

    def test_checker_timeout_uses_actual_process_and_preserves_single_result(self):
        self.reject(['--timeout-seconds','0.001','airpods',self.evidence,self.raw],'timed out')

    def test_device_checker_propagates_raw_digest_failure_on_actual_inputs(self):
        self.evidence.write_text(json.dumps({'physical_device':True,'simulated':False,
            'raw_log_sha256':sha256(b'different trace').hexdigest()}),encoding='utf-8')
        self.reject(['passive-camera',self.evidence,self.raw],'raw log digest mismatch')
