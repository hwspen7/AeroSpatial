"""Run the passive export intake through its real CLI and files."""

from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile


class PassiveCaptureIntakeTests(unittest.TestCase):
    def setUp(self):
        scope=tempfile.TemporaryDirectory()
        self.addCleanup(scope.cleanup)
        self.folder=Path(scope.name)
        self.config=self.folder/'capture.json'
        (self.folder/'observations.json').write_text('{"kind":"fixture"}\n')
        (self.folder/'trace.log').write_bytes(b'fixture log\n')

    def invoke(self,*extra,trace='trace.log',output=None):
        command=[sys.executable,'-m','aerospatial_tools.Devices.capture_intake',
                 'passive-camera','--commit','b'*40,'--source','fixture','--output',
                 str(output or self.config),'--input','observations=observations.json',
                 '--input',f'trace={trace}',*extra]
        return subprocess.run(command,capture_output=True,text=True,timeout=10)

    def test_existing_exports_preserve_raw_bytes_and_mark_host_receipt(self):
        result=self.invoke()
        self.assertEqual(result.returncode,0,result.stderr)
        config=json.loads(self.config.read_text())
        self.assertEqual(config['source'],'fixture')
        self.assertEqual(config['inputs']['trace']['sha256'],sha256(b'fixture log\n').hexdigest())
        self.assertEqual((self.folder/'trace.log').read_bytes(),b'fixture log\n')
        receipt=json.loads((self.folder/'capture-receipt.json').read_text())
        self.assertTrue(receipt['host_timestamp_only'])
        self.assertEqual(receipt['capture_id'],config['capture_id'])
        self.assertEqual(self.invoke().returncode,1)

    def test_missing_empty_outside_or_duplicate_roles_fail_before_writing(self):
        (self.folder/'empty.log').touch()
        for path in ('unknown.log','empty.log','../unknown.log'):
            with self.subTest(path=path):
                out=self.invoke(trace=path)
                self.assertNotEqual(out.returncode,0)
                self.assertFalse(self.config.exists())
        out=self.invoke('--input','observations=observations.json')
        self.assertNotEqual(out.returncode,0)
        self.assertFalse(self.config.exists())

    def test_live_wait_refuses_old_exports_instead_of_fabricating_new_data(self):
        import os
        for name in ('observations.json','trace.log'):
            os.utime(self.folder/name,(1,1))
        out=self.invoke('--wait-seconds','1')
        self.assertNotEqual(out.returncode,0)
        self.assertIn('fresh',out.stderr)
        self.assertFalse(self.config.exists())

    def test_session_selfcheck_diagnosis_and_full_private_bundle(self):
        from ToolkitTests.Data.test_device_acceptance import DeviceAcceptanceTests
        trace=b'fixture data from the real validator software scenario\n'
        (self.folder/'video.log').write_bytes(trace)
        observed=DeviceAcceptanceTests().reconnect_fixture()
        observed['evidence_log_sha256']=sha256(trace).hexdigest()
        observed['reconnect_trials'][0]['cleared_ns']=str(
            int(observed['reconnect_trials'][0]['link_lost_ns'])+2_200_000_000)
        (self.folder/'reconnect.json').write_text(json.dumps(observed))
        info=self.folder/'device-info.json'
        info.write_text(json.dumps(dict(model='software fixture',os_version='none',driver_version='none')))
        stage=self.folder/'stage'
        package=self.folder/'audit.zip'
        commands=[sys.executable,'-m','aerospatial_tools.device_kit']
        invoke=lambda *argv:subprocess.run([*commands,*map(str,argv)],capture_output=True,text=True,timeout=30)
        result=invoke('session','video-reconnect','--commit','b'*40,'--source','fixture','--config',self.config,
                      '--output',stage,'--input','review=reconnect.json','--input','trace=video.log')
        self.assertEqual((result.returncode,result.stdout),(1,'0\n'),result.stderr)
        selfcheck=invoke('selfcheck','video-reconnect','--config',self.config)
        self.assertEqual(selfcheck.returncode,0,selfcheck.stderr)
        self.assertEqual(json.loads(selfcheck.stdout)['missing'],[])
        missing=invoke('selfcheck','video-reconnect','--config',self.folder/'absent.json')
        self.assertNotEqual(missing.returncode,0)
        diagnostic=invoke('diagnose','video-reconnect','--input',stage)
        self.assertEqual(diagnostic.returncode,1,diagnostic.stderr)
        self.assertEqual(json.loads(diagnostic.stdout)['actual_and_required']['trial_1_clear_seconds'],
                         {'actual':2.2,'required':{'maximum':2}})
        bundle=invoke('bundle','video-reconnect','--input',stage,'--output',package,
                      '--include-raw','--device-info',info)
        self.assertEqual(bundle.returncode,0,bundle.stderr)
        with zipfile.ZipFile(package) as archive:
            self.assertEqual(archive.read('trace'),trace)
            self.assertEqual(set(archive.namelist()),{'evidence-manifest.json','review','trace','bundle-scope.json',
                                                    'device-info.json','environment-check.json','acceptance-output.json'})
            self.assertEqual(json.loads(archive.read('acceptance-output.json'))['verdict'],0)
