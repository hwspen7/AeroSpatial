"""Run from the repository root with Playwright and a local Chromium installation."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from playwright.sync_api import sync_playwright
from aerospatial_tools.metric_slam import MetricMap
from aerospatial_tools.scene_export import export_scene
from aerospatial_tools.trajectory_review import review


def check():
    with TemporaryDirectory() as folder, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'))
        page = browser.new_page(viewport=dict(width=1280, height=780))
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto(Path('Studio/index.html').resolve().as_uri())
        assert page.locator('#points').inner_text() == '420'
        page.locator('#view').click(position=page.evaluate(
            '({x:projected[0][0][0], y:projected[0][0][1]})'))
        page.fill('#label', 'Reference point')
        page.click('#edit button')
        with page.expect_download() as download:
            page.click('#save')
        path = download.value.path()
        assert any(p.get('label') == 'Reference point' for p in json.loads(path.read_text())['points'])
        page.set_input_files('#file', path)
        page.wait_for_function('document.getElementById("source").textContent.indexOf("Synthetic")<0')
        page.click('#play')
        page.wait_for_function('Number(document.getElementById("step").value) < 79')
        page.click('#play')
        page.set_viewport_size(dict(width=390, height=820))
        assert page.evaluate('document.body.scrollWidth <= innerWidth')
        database = Path(folder)/'test.sqlite3'
        with MetricMap(database, 'fixture') as store:
            store.observe(1, {'a':[0,0,0], 'b':[0,1,0], 'c':[1,0,0], 'd':[0,0,1]})
        target = Path(folder)/'scene.json'
        export_scene(database, target)
        page.set_input_files('#file', target)
        page.wait_for_function('document.getElementById("points").textContent === "4"')
        target.write_text('{}')
        page.set_input_files('#file', target)
        page.wait_for_function('document.getElementById("error").textContent.length>0')
        assert page.locator('#points').inner_text() == '4'
        origin = 9_000_000_000_000_000_000
        def pose(offset, x, latency=None):
            return dict(time=str(origin+offset), xyz=[x, 0, 0], latency_ms=latency)
        estimate = dict(metric=True, shared_frame_id='<b>fixture</b>',
                        trajectory=[pose(1, 0), pose(2, 1), pose(3, 2, 12)])
        reference = dict(estimate, trajectory=[pose(1, 0), pose(3, 3)])
        report = review(estimate, reference)
        target.write_text(json.dumps(report))
        page.set_input_files('#review-file', target)
        page.wait_for_function('document.querySelector("#review-summary").textContent.startsWith("2 / 3")')
        assert '<b>fixture</b>' in page.locator('#review-name').inner_text()
        assert not page.locator('#review-name b').count()
        page.click('#review-first')
        assert page.locator('#review-step').input_value() == '2'
        assert '1.0000 m error · 12.00 ms latency' in page.locator('#review-row').inner_text()
        page.locator('#review-step').press('ArrowLeft')
        assert 'No reference match' in page.locator('#review-row').inner_text()
        assert page.locator('#points').inner_text() == '4'
        bad = dict(report, unmatched_times=[str(origin+3)])
        target.write_text(json.dumps(bad))
        page.set_input_files('#review-file', target)
        page.wait_for_function('document.querySelector("#review-error").textContent.includes("both matched")')
        assert page.locator('#review-step').input_value() == '1'
        assert page.evaluate('document.body.scrollWidth <= innerWidth')
        # A valid zero-match report is distinct from zero error.
        target.write_text(json.dumps(review(estimate, dict(reference, trajectory=[pose(4, 0)]))))
        page.set_input_files('#review-file', target)
        page.wait_for_function('document.querySelector("#review-summary").textContent.startsWith("0 / 3")')
        assert page.locator('#review-first').is_disabled()
        assert 'No reference match' in page.locator('#review-row').inner_text()
        assert not errors, errors
        browser.close()


if __name__ == '__main__':
    check()
