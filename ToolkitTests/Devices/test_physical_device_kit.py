"""Installed host-kit CLI contracts with real checker subprocesses, no physical run."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import zipfile

ROOT=Path(__file__).resolve().parents[2]
ROLES={
    'video-reconnect':('review','trace'),
    'field-track':('candidate','reference','registration'),
    'accelerator':('profile','cpu','accelerated','trace'),
    'airpods':('observations','trace'),
    'passive-camera':('observations','trace'),
    'iphone-endurance':('observations','trace'),
}


class PhysicalDeviceKit(unittest.TestCase):
    def setUp(self):
        directory=TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root=Path(directory.name)

    def invoke(self,*args):
        return subprocess.run([sys.executable,'-m','aerospatial_tools.device_kit',*map(str,args)],
                              cwd=self.root,env={**os.environ,'PYTHONPATH':str(ROOT)},text=True,
                              capture_output=True,timeout=30)

    def config(self,profile,*,source='fixture',contents=None):
        inputs={}
        for role in ROLES[profile]:
            filename=f'{profile}-{role}'
            raw=(contents or {}).get(role,b'fixture trace\n' if role=='trace' else b'{}')
            (self.root/filename).write_bytes(raw)
            inputs[role]={'path':filename,'sha256':sha256(raw).hexdigest()}
        config=self.root/f'{profile}.json'
        config.write_text(json.dumps({'schema':'aerospatial.device-kit-input/1','profile':profile,
                                     'source':source,'inputs':inputs,'commit':'a'*40,'capture_id':'f'*32}),encoding='utf-8')
        return config

    def test_selfcheck_reports_six_existing_gates_and_thresholds(self):
        result=self.invoke('selfcheck')
        self.assertEqual(result.returncode,0,result.stderr)
        data=json.loads(result.stdout)
        self.assertEqual(set(data['profiles']),set(ROLES))
        self.assertTrue(all(section['thresholds'] for section in data['profiles'].values()))

    def test_each_fixture_exercises_exact_staging_and_refuses_physical_pass(self):
        for profile in ROLES:
            with self.subTest(profile=profile):
                expected=self.config(profile)
                output=self.root/(profile+'-stage')
                cmd=self.invoke('run',profile,'--config',expected,'--output',output)
                self.assertEqual((cmd.returncode,cmd.stdout),(1,'0\n'),cmd.stderr)
                self.assertIn('fixture',cmd.stderr.lower())
                for role,details in json.loads(expected.read_text())['inputs'].items():
                    self.assertEqual((output/role).read_bytes(),(self.root/details['path']).read_bytes())
                gate=self.invoke('gate',profile,'--input',output)
                self.assertEqual((gate.returncode,gate.stdout),(1,'0\n'),gate.stderr)

    def test_apparent_device_export_passes_staging_but_real_gate_rejects_empty_evidence(self):
        for profile in ROLES:
            with self.subTest(profile=profile):
                cfg=self.config(profile,source='instrument-export' if profile in ('accelerator','field-track')
                                else 'device-export')
                cmd=self.invoke('run',profile,'--config',cfg,'--output',self.root/(profile+'-empty'))
                self.assertEqual((cmd.returncode,cmd.stdout),(1,'0\n'),cmd.stderr)
                self.assertRegex(cmd.stderr,'rejected|incomplete|physical|coordinate|iOS app')

    def test_detects_raw_mutation_never_overwrites_and_suppresses_raw_in_default_bundle(self):
        expected=self.config('video-reconnect')
        output=self.root/'verified'
        ok=self.invoke('capture','video-reconnect','--config',expected,'--output',output)
        self.assertEqual(ok.returncode,0,ok.stderr)
        duplicate=self.invoke('capture','video-reconnect','--config',expected,'--output',output)
        self.assertNotEqual(duplicate.returncode,0)
        self.assertIn('exists',duplicate.stderr)
        package=self.root/'digest-only.zip'
        result=self.invoke('bundle','video-reconnect','--input',output,'--output',package)
        self.assertEqual(result.returncode,0,result.stderr)
        with zipfile.ZipFile(package) as archive:
            self.assertEqual(archive.namelist(),['evidence-manifest.json','bundle-scope.json'])
            self.assertNotIn('path',archive.read('evidence-manifest.json').decode())
        target=output/'trace'
        target.write_bytes(target.read_bytes()+b'tampered')
        refused=self.invoke('gate','video-reconnect','--input',output)
        self.assertEqual((refused.returncode,refused.stdout),(1,'0\n'),refused.stderr)
        self.assertIn('digest mismatch',refused.stderr)

    def test_diagnose_missing_or_wrong_digest_leaves_no_evidence(self):
        expected=self.config('field-track')
        (self.root/'field-track-reference').write_bytes(b'changed ')
        failure=self.invoke('diagnose','field-track','--config',expected)
        self.assertNotEqual(failure.returncode,0)
        self.assertIn('digest mismatch',failure.stderr)
        output=self.root/'not-produced'
        denied=self.invoke('run','field-track','--config',expected,'--output',output)
        self.assertEqual((denied.returncode,denied.stdout),(1,'0\n'),denied.stderr)
        self.assertFalse(output.exists())

    def test_all_six_complete_numerical_fixtures_reach_real_validators_but_remain_zero(self):
        from ToolkitTests.Data.test_device_acceptance import DeviceAcceptanceTests
        from ToolkitTests.Data.test_field_track_gate import FieldTrackEvidence
        from ToolkitTests.Storage.test_accelerator_evidence import AcceleratorEvidence
        from ToolkitTests.Storage.test_passive_device_evidence import (
            AirPodsAcceptance, IPhoneEnduranceAcceptance, PassiveCameraOrientation,
        )
        raw=b'Generated acceptance fixture; no physical data.\n'
        raw_digest=sha256(raw).hexdigest()
        encoded=lambda data: json.dumps(data).encode('utf-8')
        track=FieldTrackEvidence()
        track.setUp()
        acceleration=AcceleratorEvidence()
        acceleration.setUp()
        profile=acceleration.profile
        cpu=encoded(acceleration.cpu)
        accelerated=encoded(acceleration.device)
        profile.update(trace_sha256=raw_digest,cpu_report_sha256=sha256(cpu).hexdigest(),
                       accelerated_report_sha256=sha256(accelerated).hexdigest())
        video=DeviceAcceptanceTests().reconnect_fixture()
        video['evidence_log_sha256']=raw_digest
        inputs={
            'video-reconnect':dict(review=encoded(video),trace=raw),
            'field-track':dict(candidate=encoded(track.candidate),reference=encoded(track.truth),
                               registration=encoded(track.registration)),
            'accelerator':dict(profile=encoded(profile),cpu=cpu,accelerated=accelerated,trace=raw),
        }
        for key,example in (
            ('airpods',AirPodsAcceptance()),('passive-camera',PassiveCameraOrientation()),
            ('iphone-endurance',IPhoneEnduranceAcceptance()),
        ):
            data=example.fixture()
            data['raw_log_sha256']=raw_digest
            inputs[key]=dict(observations=encoded(data),trace=raw)
        for profile,values in inputs.items():
            with self.subTest(profile=profile):
                config=self.config(profile,contents=values)
                result=self.invoke('run',profile,'--config',config,'--output',self.root/(profile+'-complete'))
                self.assertEqual((result.returncode,result.stdout),(1,'0\n'),result.stderr)
                self.assertRegex(result.stderr,'gates-met|"reconnect_trials_checked": 3')
                self.assertIn('physical result is 0',result.stderr)

    def test_typed_effectively_complete_unsigned_evidence_cannot_pass(self):
        from ToolkitTests.Data.test_device_acceptance import DeviceAcceptanceTests
        raw=b'Generated disposable software regression input\n'
        data=DeviceAcceptanceTests().reconnect_fixture()
        data['evidence_log_sha256']=sha256(raw).hexdigest()
        cfg=self.config('video-reconnect',source='device-export',
                        contents=dict(review=json.dumps(data).encode(),trace=raw))
        result=self.invoke('run','video-reconnect','--config',cfg,'--output',self.root/'unsigned')
        self.assertEqual((result.returncode,result.stdout),(1,'0\n'),result.stderr)
        self.assertIn('independent signed physical review',result.stderr)
