import importlib.util
import json
import os
from pathlib import Path
import tempfile
from threading import Thread
import time
from urllib.error import HTTPError
from urllib.request import Request,urlopen
from uuid import uuid4
import unittest

spec=importlib.util.spec_from_file_location('studio_server',Path('Studio/serve.py'))
studio=importlib.util.module_from_spec(spec)
spec.loader.exec_module(studio)


class StudioLiveDeviceTests(unittest.TestCase):
    def setUp(self):
        area=tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.log=Path(area.name)/'private-device.log'
        self.log.write_bytes(b'')
        server=studio.listen(None,device_log=self.log,port=0,stale_after=5.)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        Thread(target=server.serve_forever,daemon=True).start()
        self.root=f'http://127.0.0.1:{server.server_port}'
        self.session=str(uuid4())
        self.wall=int(time.time_ns()//1_000_000)-200
        self.last=0

    def write(self,**overrides):
        self.last+=1
        record=dict(schema='aerospatial.device-diagnostics/1',stream=self.session,sequence=self.last,
            observed_unix_ms=self.wall+self.last,device_uptime_ns=str(9_007_199_254_740_994+self.last),
            source='device-adapter',connected=True,decoded_frames=self.last*7,callback_failures=0,
            thermal_level=1,includes_exposure_time=False,hardware_attested=False)
        record.update(overrides)
        line='native app console: AEROSPATIAL_DIAGNOSTIC '+json.dumps(record)+'\n'
        with self.log.open('a',encoding='utf-8') as log:
            log.write(line)
        return record,line

    def fetch(self):
        with urlopen(self.root+'/api/device-diagnostics',timeout=3) as result:
            return json.load(result)

    def test_current_disconnect_reconnect_and_disallowed_noncurrent_record(self):
        self.assertEqual(self.fetch()['state'],'waiting')
        first,line=self.write()
        self.assertEqual(self.fetch()['state'],'current')
        self.assertEqual(self.fetch()['decoded_frames'],7)
        self.assertNotIn(self.session,json.dumps(self.fetch()))
        self.assertNotIn(first['device_uptime_ns'],json.dumps(self.fetch()))
        self.write(connected=False)
        self.assertEqual(self.fetch()['state'],'disconnected')
        self.write()
        self.assertEqual(self.fetch()['state'],'current')
        with self.log.open('a',encoding='utf-8') as log:
            log.write(line)
        self.assertEqual(self.fetch()['state'],'replayed')
        self.write()
        self.assertEqual(self.fetch()['state'],'current')
        self.write(observed_unix_ms=self.wall-10_000)
        self.assertEqual(self.fetch()['state'],'stale')
        self.write(includes_exposure_time=True)
        self.assertEqual(self.fetch()['state'],'invalid')
        self.write(latitude=2.0)
        self.assertEqual(self.fetch()['state'],'invalid')
        self.write(source='simulation')
        self.assertEqual(self.fetch()['state'],'invalid')
        self.session=str(uuid4())
        self.write(source='simulation',connected=False)
        self.assertEqual(self.fetch()['state'],'simulation')
        for request in (Request(self.root+'/private-device.log'),
                        Request(self.root+'/api/device-diagnostics',headers={'Host':'outside.example'}),
                        Request(self.root+'/api/device-diagnostics',headers={'Origin':'https://outside.example'})):
            with self.assertRaises(HTTPError):
                urlopen(request,timeout=3)

    def test_partial_rewritten_or_overbudget_record_never_becomes_current(self):
        _,line=self.write()
        self.assertEqual(self.fetch()['state'],'current')
        with self.log.open('a',encoding='utf-8') as log:
            log.write('AEROSPATIAL_DIAGNOSTIC {')
        self.assertEqual(self.fetch()['state'],'partial')
        self.log.write_text(line.replace('"decoded_frames": 7','"decoded_frames": 14'),encoding='utf-8')
        self.assertEqual(self.fetch()['state'],'replayed')
        self.log.write_text('AEROSPATIAL_DIAGNOSTIC '+'x'*262145+'\n',encoding='utf-8')
        self.assertIn(self.fetch()['state'],('partial','invalid'))
        self.log.unlink()
        self.assertEqual(self.fetch()['state'],'unavailable')


class TrustedStudioSessionsTests(unittest.TestCase):
    def sample(self, stream, wall, sequence=1, **options):
        return dict(schema='aerospatial.device-diagnostics/1',stream=stream,sequence=sequence,
            observed_unix_ms=wall,device_uptime_ns=str(sequence),source='device-adapter',
            connected=True,decoded_frames=sequence,callback_failures=0,thermal_level=1,
            includes_exposure_time=False,hardware_attested=False,**options)

    def test_trusted_camera_rotations_stay_bounded_and_reject_old_samples(self):
        from Studio.Diagnostics.device_diagnostics import DeviceConsole, TrustedSession
        console=DeviceConsole(trusted=True)
        wall=time.time_ns()//1_000_000
        def update(record,enrollment):
            return console.update('record',record,60,enrollment=enrollment)['state']

        first=None
        first_enrollment=None
        previous=None
        for generation in range(1,516):
            stream=str(uuid4())
            seen=wall-2000+generation
            enrollment=TrustedSession(generation,stream,seen)
            sample=self.sample(stream,seen)
            if generation==1:
                first,first_enrollment=sample,enrollment
                self.assertEqual(update(sample,None),'unavailable')
            elif previous:
                self.assertEqual(update(previous,enrollment),'replayed')
                self.assertEqual(update(dict(previous,observed_unix_ms=seen),enrollment),'replayed')
            self.assertEqual(update(sample,enrollment),'current')
            previous=sample

        self.assertEqual(len(console.retired),0)
        self.assertEqual(update(first,first_enrollment),'replayed')
        self.assertEqual(update(first,enrollment),'replayed')
        self.assertEqual(update(dict(first,stream=enrollment.stream),enrollment),'replayed')
        conflicting=TrustedSession(enrollment.generation,str(uuid4()),enrollment.start_unix_ms)
        self.assertEqual(update(self.sample(conflicting.stream,enrollment.start_unix_ms),conflicting),'replayed')
        self.assertEqual(update(sample,None),'unavailable')
        self.assertEqual(update(sample,enrollment),'current')
        self.assertEqual(update(dict(sample,decoded_frames=111),enrollment),'replayed')

    def test_unenrolled_console_preserves_bounded_retired_identifiers(self):
        from Studio.Diagnostics.device_diagnostics import DeviceConsole
        console=DeviceConsole()
        wall=time.time_ns()//1_000_000-2000
        first=self.sample(str(uuid4()),wall)
        self.assertEqual(console.update('record',first,60)['state'],'current')
        for offset in range(1,513):
            record=self.sample(str(uuid4()),wall+offset)
            self.assertEqual(console.update('record',record,60)['state'],'current')
        self.assertEqual(len(console.retired),512)
        later=self.sample(str(uuid4()),wall+514)
        self.assertEqual(console.update('record',later,60)['state'],'rotation-required')
        replay=dict(first,observed_unix_ms=wall+515)
        self.assertEqual(console.update('record',replay,60)['state'],'replayed')
        self.assertEqual(console.update('record',record,60)['state'],'current')

    def test_trusted_enrollment_file_fails_closed_and_does_not_expose_identifiers(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            log,enrollment=root/'device.log',root/'owner-enrollment'
            log.touch()
            stream=str(uuid4())
            now=time.time_ns()//1_000_000
            sample=self.sample(stream,now-300)
            log.write_text('console AEROSPATIAL_DIAGNOSTIC '+json.dumps(sample)+'\n')
            enrollment.write_text(json.dumps(dict(generation=1,stream=stream,start_unix_ms=now-300)))
            enrollment.chmod(0o600)
            server=studio.listen(None,device_log=log,device_session=enrollment,port=0)
            address=f'http://127.0.0.1:{server.server_port}'
            worker=Thread(target=server.serve_forever,daemon=True)
            worker.start()
            def fetch():
                with urlopen(address+'/api/device-diagnostics',timeout=3) as response:
                    return json.load(response)
            try:
                result=fetch()
                self.assertEqual(result['state'],'current')
                self.assertNotIn(stream,json.dumps(result))
                if os.name=='posix':
                    enrollment.chmod(0o644)
                    self.assertEqual(fetch()['state'],'unavailable')
                    enrollment.chmod(0o600)
                    self.assertEqual(fetch()['state'],'current')
                enrollment.write_text('{}')
                self.assertEqual(fetch()['state'],'unavailable')
                new=str(uuid4())
                enrollment.write_text(json.dumps(dict(generation=2,stream=new,start_unix_ms=now-299)))
                self.assertEqual(fetch()['state'],'replayed')
                log.write_text('console AEROSPATIAL_DIAGNOSTIC '+json.dumps(self.sample(new,now-299))+'\n')
                self.assertEqual(fetch()['state'],'current')
                with self.assertRaises(HTTPError):
                    urlopen(address+'/owner-enrollment',timeout=3)
            finally:
                server.shutdown()
                server.server_close()
                worker.join(3)
