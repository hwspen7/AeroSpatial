import importlib.util
import json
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
