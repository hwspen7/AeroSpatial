"""Verify Studio host-frame import through the real browser and review generator."""
import copy
import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

from aerospatial_tools.trajectory_review import review_map


def host_scene():
    def pose(t, x, y, z):
        return dict(time=str(t), xyz=[x, y, z], rms=10, inliers=8, rejected=0, added=1)
    return dict(schema=1, frame='host-coordinates',
                coordinates=dict(source_frame='survey-grid', target_frame='local-map-North',
                    unit='cm', rotation=[[0, -1, 0], [1, 0, 0], [0, 0, 1]],
                    translation_m=[10, 20, 30]),
                points=[dict(id='a', xyz=[100, 200, 300], first='1', last='2', hits=2),
                        dict(id='b', xyz=[-100, 100, -200], first='2', last='2', hits=1)],
                trajectory=[pose(1, 0, 0, 0), pose(2, 300, -200, 500)])


def check():
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as directory, sync_playwright() as pw:
        baseline = host_scene()
        browser = pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'))
        page = browser.new_page(viewport=dict(width=1280, height=780))
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(Path('Studio/index.html').resolve().as_uri())
        folder = Path(directory)
        path = folder/'host.json'
        path.write_text(json.dumps(baseline), encoding='utf-8')
        page.set_input_files('#file', path)
        page.wait_for_function("document.querySelector('#source').textContent.includes('host.json')", timeout=4000)
        assert page.evaluate('scene.points.map(p=>p.xyz)') == [[8,21,33], [9,19,28]]
        assert page.evaluate('scene.trajectory.map(p=>p.xyz)') == [[10,20,30], [12,23,35]]
        assert page.evaluate('scene.trajectory.map(p=>p.rms)') == [0.1, 0.1]
        assert 'local-map-North' in page.locator('#coordinate-frame').inner_text()
        page.locator('#view').click(position=page.evaluate('({x:projected[0][0][0],y:projected[0][0][1]})'))
        assert '8.00, 21.00, 33.00 m' in page.locator('#details').inner_text()
        page.fill('#label', 'Survey anchor')
        page.click('#edit button')
        with page.expect_download() as download:
            page.click('#save')
        annotated = json.loads(download.value.path().read_bytes())
        assert annotated['coordinates'] == baseline['coordinates']
        assert annotated['points'][0]['xyz'] == [100, 200, 300]
        assert annotated['points'][0]['label'] == 'Survey anchor'
        reference = dict(metric=True, shared_frame_id='local-map-North',
                         trajectory=[dict(time='1', xyz=[10,20,30]), dict(time='2', xyz=[12,23,35])])
        report = review_map(path, reference, frame_id='local-map-North')
        assert report['matched'] == 2 and report['rmse_m'] == 0
        review_path = folder/'review.json'
        def send_review(value, linked):
            review_path.write_text(json.dumps(value), encoding='utf-8')
            page.set_input_files('#review-file', review_path)
            page.wait_for_function("""([frame,linked]) =>
                document.querySelector('#review-name').textContent.includes(frame) &&
                document.querySelector('#review-link').textContent.startsWith(linked?'Linked':'Not linked')""",
                arg=[value['frame_id'], linked], timeout=4000)
        send_review(report, True)
        send_review(dict(report, frame_id='different-grid'), False)
        send_review(report, True)
        alternate = folder/'alternate.json'
        alternate.write_text(json.dumps(baseline, indent=2), encoding='utf-8')
        page.set_input_files('#file', alternate)
        page.wait_for_function("document.querySelector('#source').textContent.includes('alternate.json')")
        assert page.locator('#review-link').inner_text().startswith('Not linked')
        send_review(review_map(alternate, reference, frame_id='local-map-North'), True)
        assert page.locator('#review-link').inner_text().startswith('Linked')

        candidates = [
            ('unknown-unit', lambda d: d['coordinates'].update(unit='feet')),
            ('reflection', lambda d: d['coordinates'].update(rotation=[[1,0,0],[0,1,0],[0,0,-1]])),
            ('scale-in-transform', lambda d: d['coordinates']['rotation'][0].__setitem__(1, -2)),
            ('ambiguous-frame', lambda d: d['coordinates'].update(source_frame='local-map-North')),
            ('nonfinite', lambda d: d['coordinates']['translation_m'].__setitem__(0, None)),
            ('resource-limit', lambda d: d['points'][0].__setitem__('xyz', [10**10,0,0])),
            ('translation-overflow', lambda d: (d['coordinates'].update(unit='m',translation_m=[0,10**7,0]),
                d['points'][0].__setitem__('xyz', [100,0,0]))),
        ]
        for name, mutate in candidates:
            invalid = copy.deepcopy(baseline)
            mutate(invalid)
            rejected = folder/(name+'.json')
            rejected.write_text(json.dumps(invalid), encoding='utf-8')
            page.evaluate("document.querySelector('#error').textContent=''")
            page.set_input_files('#file', rejected)
            page.wait_for_function("document.querySelector('#error').textContent.length>0", timeout=4000)
            assert 'alternate.json' in page.locator('#source').inner_text()
            assert page.locator('#review-link').inner_text().startswith('Linked')
            try:
                review_map(rejected, reference, frame_id='local-map-North')
            except ValueError:
                pass
            else:
                raise AssertionError(f'review generator accepted {name}')

        page.evaluate("""() => {
            window.originalFileBytes=File.prototype.arrayBuffer;
            File.prototype.arrayBuffer=()=>Promise.reject(new DOMException('Import denied','NotReadableError'));
        }""")
        page.set_input_files('#file', path)
        page.wait_for_function("document.querySelector('#error').textContent.includes('Import denied')")
        assert 'alternate.json' in page.locator('#source').inner_text()
        assert page.locator('#review-link').inner_text().startswith('Linked')
        page.evaluate("""() => {
            const picker=document.querySelector('#file'), original=picker.onchange;
            window.coordinateImports=[];
            picker.onchange=event=>window.coordinateImports.push(original(event));
            File.prototype.arrayBuffer=function(){
                if(this.name==='host.json'){
                    return new Promise(resolve=>{
                        window.finishStalledRead=()=>resolve(window.originalFileBytes.call(this));
                    });
                }
                return window.originalFileBytes.call(this);
            };
        }""")
        page.set_input_files('#file', path)
        page.wait_for_function("typeof window.finishStalledRead==='function'")
        replacement = folder/'replacement.json'
        replacement.write_bytes(alternate.read_bytes())
        page.set_input_files('#file', replacement)
        page.wait_for_function("document.querySelector('#source').textContent.includes('replacement.json')")
        page.evaluate("async () => { window.finishStalledRead(); await window.coordinateImports[0]; }")
        page.wait_for_function("document.querySelector('#review-link').textContent.startsWith('Linked')")
        assert 'replacement.json' in page.locator('#source').inner_text()
        assert not errors, errors
        browser.close()
    return dict(passed=True, landmarks=2, poses=2, negative_imports=len(candidates)+2,
                exact_report_binding=True, browser='Chromium')


if __name__ == '__main__':
    print(json.dumps(check(), sort_keys=True))
