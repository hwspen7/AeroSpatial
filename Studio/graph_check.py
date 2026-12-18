"""Real-browser qualification of the standalone, non-executing graph editor."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright


def check():
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'))
        page=browser.new_page(viewport={'width':1100,'height':800},accept_downloads=True)
        errors=[]
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.goto(Path('Studio/graph.html').resolve().as_uri())
        source=page.locator('#manifest').input_value()
        assert 'node b relay 1 0 1 a' in source
        page.fill('#node-name','c')
        page.fill('#impl-name','relay')
        page.click('#add-node')
        page.locator('[data-output="b"]').drag_to(page.locator('[data-input="c"]'))
        assert 'node c relay 1 0 1 b' in page.locator('#manifest').input_value()
        page.locator('[data-output="c"]').drag_to(page.locator('[data-input="a"]'))
        assert 'cycle' in page.locator('#status').inner_text().lower()
        current=page.locator('#manifest').input_value()
        assert 'node a input 1 0 0' in current
        malformed='AeroSpatialGraph 1\nsource 1 2 6 3 6 17 1\nnode a input 1 0 1 ghost\n'
        page.fill('#draft',malformed)
        page.click('#import')
        assert 'unknown parent' in page.locator('#status').inner_text().lower()
        assert page.locator('#manifest').input_value()==current
        page.select_option('#parent','a')
        page.select_option('#child','c')
        page.click('#connect')
        assert 'node c relay 1 0 2 b a' in page.locator('#manifest').input_value()
        with page.expect_download() as download:
            page.click('#export')
        assert download.value.path().read_text()==page.locator('#manifest').input_value()
        page.set_viewport_size({'width':390,'height':820})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert not errors,errors
        browser.close()


if __name__=='__main__':
    check()
