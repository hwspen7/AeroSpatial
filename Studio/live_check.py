"""Browser acceptance using real camera replies and a read-only loopback server."""
import importlib.util
import io
import json
import os
import re
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import unittest

from playwright.sync_api import expect, sync_playwright
from ToolkitTests.Spatial import test_p2_camera_checkpoint as camera_tests
from ToolkitTests.Storage import test_submap_handoff as handoff_tests
from ToolkitTests.Integration import test_studio_device_ingress as studio_reference_tests
from aerospatial_tools.camera_stream import serve
from aerospatial_tools.metric_slam import MetricMap
from aerospatial_tools.scene_export import export_scene
from aerospatial_tools.trajectory_review import review_map

spec=importlib.util.spec_from_file_location('studio_serve',Path('Studio/serve.py'))
studio=importlib.util.module_from_spec(spec)
spec.loader.exec_module(studio)


class LiveStudio(unittest.TestCase):
    def test_real_camera_live_privacy_stale_and_disconnect(self):
        fixture=camera_tests.CameraCheckpointTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        log=fixture.root/'private-camera.ndjson'
        with log.open('w',encoding='utf-8') as sink:
            serve(fixture.initial,fixture.root,io.StringIO('one.npz\n'),sink,ready_event=True)
        server=studio.listen(log,port=0,stale_after=2.)
        thread=Thread(target=server.serve_forever,daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        root=f'http://127.0.0.1:{server.server_port}'
        for request in [Request(root+'/private-camera.ndjson'),
                        Request(root+'/api/diagnostics',headers={'Host':'untrusted.invalid'}),
                        Request(root+'/api/diagnostics',headers={'Origin':'https://untrusted.invalid'})]:
            with self.assertRaises(HTTPError):
                urlopen(request,timeout=3)
        with urlopen(root+'/api/diagnostics',timeout=3) as response:
            snapshot=json.load(response)
            self.assertEqual(snapshot['latest_status'],'accepted')
            self.assertNotIn('pose_matrices',json.dumps(snapshot))
            self.assertNotIn('one.npz',json.dumps(snapshot))
            self.assertEqual(response.headers['Cache-Control'],'no-store')
        old=time.time()-5
        os.utime(log,(old,old))
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'))
            page=browser.new_page()
            errors=[]
            page.on('pageerror',lambda value:errors.append(str(value)))
            page.goto(root)
            page.click('#live-start')
            expect(page.locator('#live-status')).to_have_text(re.compile(r'^Stale'),timeout=7000)
            with log.open('a',encoding='utf-8') as sink:
                serve(fixture.initial,fixture.root,io.StringIO('one.npz\n'),sink,ready_event=True)
            expect(page.locator('#live-status')).to_have_text(re.compile(r'^Accepted'),timeout=7000)
            with log.open('a',encoding='utf-8') as sink:
                sink.write('{"status":')
            expect(page.locator('#live-status')).to_have_text(re.compile(r'^Partial'),timeout=7000)
            server.shutdown()
            expect(page.locator('#live-status')).to_have_text(re.compile(r'^Disconnected'),timeout=7000)
            self.assertEqual(errors,[])
            browser.close()

    def test_actual_camera_checkpoint_proof_detects_tampering_and_replay(self):
        from aerospatial_tools.camera_checkpoint import CameraCheckpoint
        fixture=camera_tests.CameraCheckpointTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        log=fixture.root/'private-camera.ndjson'
        key=os.urandom(32)
        with CameraCheckpoint(fixture.state,encryption_key=key) as state:
            with log.open('w',encoding='utf-8') as sink:
                serve(fixture.initial,fixture.root,io.StringIO('one.npz\n'),sink,checkpoint=state)
            first=log.read_bytes()
            self.assertEqual(json.loads(first)['status'],'accepted')
        server=studio.listen(log,checkpoint=fixture.state,checkpoint_key=key,port=0)
        thread=Thread(target=server.serve_forever,daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        root=f'http://127.0.0.1:{server.server_port}'
        route=root+'/api/committed-camera'
        with self.assertRaises(HTTPError) as denied:
            urlopen(route,timeout=3)
        self.assertEqual(denied.exception.code,403)
        def check_state(expected):
            with urlopen(Request(route,headers={'X-AeroSpatial-Studio':'checkpoint-review'}),timeout=3) as response:
                wire=response.read()
            self.assertEqual(json.loads(wire),{'schema':'aerospatial.studio-camera-commit/1','state':expected})
            for secret in (b'one.npz',b'pose_matrices',b'exposure_ns',b'calibration'):
                self.assertNotIn(secret,wire)
        check_state('matched')
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'))
            page=browser.new_page()
            page.goto(root)
            page.get_by_role('button',name='Verify camera commit').click()
            expect(page.locator('#commit-status')).to_have_text(re.compile('^Exact committed batch'))
            tampered=json.loads(first)
            tampered['pose_matrices'][-1][0][3]+=1
            log.write_text(json.dumps(tampered)+'\n')
            page.get_by_role('button',name='Verify camera commit').click()
            expect(page.locator('#commit-status')).to_have_text(re.compile('^No exact match'))
            with CameraCheckpoint(fixture.state,encryption_key=key) as state:
                with log.open('w',encoding='utf-8') as sink:
                    serve(fixture.initial,fixture.root,io.StringIO('two.npz\n'),sink,checkpoint=state)
                self.assertEqual(state.load_versioned()[0],2)
            checkpoint_before=fixture.state.read_bytes()
            second=log.read_bytes()
            check_state('matched')
            log.write_bytes(first)
            check_state('mismatch')
            log.write_bytes(second[:-1])
            check_state('partial')
            log.write_bytes(b'{"status":"rejected",'+second.lstrip()[1:])
            check_state('invalid')
            log.write_bytes(second)
            check_state('matched')
            self.assertEqual(fixture.state.read_bytes(),checkpoint_before)
            self.assertFalse(Path(str(fixture.state)+'-journal').exists())
            self.assertEqual(studio._committed_camera(log,fixture.state,os.urandom(32))['state'],'unavailable')
            browser.close()

    def test_real_anchor_review_status_never_exposes_map_transform(self):
        fixture=handoff_tests.SubmapHandoffTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        server=studio.listen(fixture.root/'worker.ndjson',port=0,stale_after=3.)
        thread=Thread(target=server.serve_forever,daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        path=fixture.root/'worker.ndjson'
        root=f'http://127.0.0.1:{server.server_port}'
        def lines(out):
            yield 'one.npz\n'
            yield 'map-anchor\n'
            token=json.loads(out.getvalue().splitlines()[-1])['anchor_token']
            yield 'verify-map-anchor:'+token+'\n'
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'))
            page=browser.new_page()
            page.goto(root)
            page.click('#live-start')
            fixture.anchor_batch()
            (_,proposal,verified),_=fixture.run_locate(lines,max_age_ns=10_000_000_000)
            self.assertEqual(verified['status'],'map-anchor-verified')
            path.write_text(json.dumps(proposal)+'\n')
            with urlopen(root+'/api/diagnostics',timeout=3) as response:
                snapshot=json.load(response)
            self.assertEqual(snapshot['state'],'current')
            self.assertEqual(snapshot['latest_status'],'map-anchor-proposal')
            for key in ('map_from_first_sensor','anchor_token','frame_id','catalog_snapshot','anchor_exposure_ns'):
                self.assertNotIn(key,snapshot)
            expect(page.locator('#live-status')).to_have_text(re.compile('Map anchor proposed.*not applied'))
            path.write_text(json.dumps(verified)+'\n')
            expect(page.locator('#live-status')).to_have_text(re.compile('Map anchor verified.*not applied'))
            with self.assertRaises(HTTPError):
                urlopen(root+'/worker.ndjson',timeout=3)
            # Wait on the real source clock; a fresh append cannot refresh this evidence.
            expires=int(verified['expires_monotonic_ns'])
            time.sleep(max(0,(expires-time.perf_counter_ns())/1e9)+.02)
            path.write_text(json.dumps(verified)+'\n')
            expect(page.locator('#live-status')).to_have_text(re.compile(r'^Stale'),timeout=3000)
            browser.close()

    def test_native_graph_attempt_profile_appears_without_serving_raw_log(self):
        from aerospatial_tools.graph_sdk import Graph, Port, Stamp
        library=os.environ['AEROSPATIAL_SDK']
        port=Port(6,3,6,17,1)
        manifest='AeroSpatialGraph 1\nsource 1 2 6 3 6 17 1\nnode first input 1 0 0\nnode second relay 1 0 1 first\n'
        bindings=[('input',1,1,port),('relay',1,2,port)]
        with TemporaryDirectory() as folder, Graph(library,manifest,bindings,deadline_ns=1_000_000_000) as graph:
            path=Path(folder)/'private-profile.jsonl'
            for i in range(1,6):
                graph.push(Stamp(1,2,i,1000+i,1000+i,1001+i,0),port,[1,2,3])
            payload=graph.profile_report(('first','second'))
            payload['untrusted_extra']='not for UI'
            path.write_text(json.dumps(payload)+'\n')
            server=studio.listen(None,graph_log=path,port=0,stale_after=2.)
            thread=Thread(target=server.serve_forever,daemon=True)
            thread.start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            root=f'http://127.0.0.1:{server.server_port}'
            with urlopen(root+'/api/graph-profile',timeout=3) as response:
                profile=json.load(response)
            self.assertEqual(profile['nodes'][0]['samples'],'5')
            self.assertNotIn('untrusted_extra',json.dumps(profile))
            self.assertFalse(profile['counts_are_published_outputs'])
            with self.assertRaises(HTTPError):
                urlopen(root+'/private-profile.jsonl',timeout=3)
            old=time.time()-5
            os.utime(path,(old,old))
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'))
                page=browser.new_page()
                page.goto(root)
                page.click('#live-start')
                expect(page.locator('#live-graph-profile')).to_have_text(re.compile('Stale'),timeout=7000)
                graph.push(Stamp(1,2,6,1006,1006,1007,0),port,[1,2,3])
                path.write_text(json.dumps(graph.profile_report(('first','second')))+'\n')
                expect(page.locator('#live-graph-profile')).to_have_text(re.compile('second.*6 attempts'),timeout=7000)
                browser.close()

    def test_independently_registered_report_preserves_visual_divergence_and_exact_link(self):
        fixture=studio_reference_tests.StudioReferenceRegistration()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        report=fixture.root/'registered-report.json'
        report.write_text(fixture.run_review().stdout,encoding='utf-8')
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'))
            page=browser.new_page()
            page.goto(Path('Studio/index.html').resolve().as_uri())
            page.set_input_files('#file',fixture.scene)
            page.set_input_files('#review-file',report)
            expect(page.locator('#review-link')).to_have_text('Linked · exact map export')
            page.locator('#review-first').click()
            expect(page.locator('#review-row')).to_have_text(re.compile('0.2400 m error'))
            self.assertEqual(page.locator('#step').input_value(),'4')
            wrong=fixture.root/'different-map.json'
            wrong.write_bytes(fixture.scene.read_bytes()+b' ')
            page.set_input_files('#file',wrong)
            expect(page.locator('#review-link')).to_have_text(re.compile('^Not linked'))
            browser.close()

    def test_review_controls_only_drive_the_exact_exported_map(self):
        with TemporaryDirectory() as tmp, sync_playwright() as pw:
            tmp=Path(tmp)
            with MetricMap(tmp/'map.sqlite3','fixture') as store:
                sample={'a':[0,0,0],'b':[0,1,0],'c':[1,0,0],'d':[0,0,1]}
                for stamp in (101,102,103):
                    store.observe(stamp,sample)
            original=tmp/'original.json'
            export_scene(tmp/'map.sqlite3',original)
            path=tmp/'report.json'
            reference={'metric':True,'shared_frame_id':'independently-registered-fixture',
                       'trajectory':json.loads(original.read_text())['trajectory']}
            report=review_map(original,reference,frame_id='independently-registered-fixture')
            path.write_text(json.dumps(report))
            browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'))
            page=browser.new_page()
            page.goto(Path('Studio/index.html').resolve().as_uri())
            page.set_input_files('#file',original)
            page.wait_for_function('document.querySelector("#source").textContent.includes("original.json")')
            page.set_input_files('#review-file',path)
            page.wait_for_function('document.querySelector("#review-link").textContent.includes("Linked")')
            page.locator('#review-step').press('Home')
            self.assertEqual(page.locator('#step').input_value(),'0')
            page.locator('#review-step').press('ArrowRight')
            self.assertEqual(page.locator('#step').input_value(),'1')
            page.locator('#step').press('ArrowRight')
            self.assertEqual(page.locator('#review-step').input_value(),'2')
            changed=tmp/'different.json'
            mutation=json.loads(original.read_text())
            mutation['points'][0]['xyz'][0]+=1
            changed.write_text(json.dumps(mutation))
            page.set_input_files('#file',changed)
            page.wait_for_function('document.querySelector("#review-link").textContent.includes("Not linked")')
            page.locator('#review-step').press('ArrowLeft')
            self.assertEqual(page.locator('#step').input_value(),'2')
            browser.close()


if __name__=='__main__':
    unittest.main()
