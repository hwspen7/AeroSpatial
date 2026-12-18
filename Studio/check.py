"""Run from the repository root with Playwright and a local Chromium installation."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from playwright.sync_api import sync_playwright
from aerospatial_tools.metric_slam import MetricMap
from aerospatial_tools.scene_export import export_scene


def check():
    with TemporaryDirectory() as folder, sync_playwright() as pw:
        browser = pw.chromium.launch()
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
        assert not errors, errors
        browser.close()


if __name__ == '__main__':
    check()
