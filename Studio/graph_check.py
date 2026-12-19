"""Real-browser qualification of the standalone, non-executing graph editor."""
import json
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
        host_clock = source.replace('source 1 2 ', 'source 1 90001 ')
        assert host_clock != source
        page.fill('#draft',host_clock)
        page.click('#import')
        assert 'source 1 90001 ' in page.locator('#manifest').input_value()
        page.fill('#draft',host_clock.replace('source 1 90001 ', 'source 1 0 '))
        page.click('#import')
        assert 'invalid' in page.locator('#status').inner_text().lower()
        assert 'source 1 90001 ' in page.locator('#manifest').input_value()
        page.fill('#draft',source)
        page.click('#import')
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


def check_typed():
    from aerospatial_tools.graph_sdk import Graph, HostModule, Port, Stamp, export_host_contract
    position=Port(6,3,6,17,1)
    other_frame=Port(6,3,6,23,1)
    same=lambda values: values
    modules=[
        HostModule('input',1,'source',(position,),position,same),
        HostModule('relay',1,'parents',(position,),position,same),
        HostModule('frame23',1,'source',(position,),other_frame,same),
    ]
    registry=json.dumps(export_host_contract(modules))
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'))
        page=browser.new_page(viewport={'width':1100,'height':800},accept_downloads=True)
        issues=[]
        page.on('pageerror',lambda error:issues.append(str(error)))
        page.goto(Path('Studio/graph.html').resolve().as_uri())
        page.locator('#contract-details').evaluate('(item) => item.open=true')
        page.fill('#host-contract',registry)
        page.click('#use-host-contract')
        assert 'contracts matched' in page.locator('#host-status').inner_text().lower()
        for name,implementation in [('different','frame23'),('unwired','relay')]:
            page.fill('#node-name',name)
            page.fill('#impl-name',implementation)
            page.click('#add-node')
        page.click('#export')
        assert 'waiting for' in page.locator('#status').inner_text().lower()
        page.locator('[data-output="different"]').drag_to(page.locator('[data-input="unwired"]'))
        assert 'type mismatch' in page.locator('#status').inner_text().lower()
        assert 'node unwired relay 1 0 0' in page.locator('#manifest').input_value()
        page.locator('[data-output="b"]').drag_to(page.locator('[data-input="unwired"]'))
        assert 'node unwired relay 1 0 1 b' in page.locator('#manifest').input_value()
        before=page.locator('#manifest').input_value()
        page.fill('#draft',before.replace('6 3 6 17 1','6 3 6 23 1'))
        page.click('#import')
        assert 'source type mismatch' in page.locator('#status').inner_text().lower()
        assert page.locator('#manifest').input_value()==before
        routed=before.replace('node a input 1 0 0','node a input 1 1 1 0').replace(
            'node b relay 1 0 1 a','node b relay 1 1 2 1 a').replace(
            'node a input 1 1 1 0','source 2 2 6 3 6 17 1\nnode a input 1 1 1 0')
        page.fill('#draft',routed)
        page.click('#import')
        assert 'lacks a parent' in page.locator('#status').inner_text().lower()
        assert page.locator('#manifest').input_value()==before
        with page.expect_download() as downloaded:
            page.click('#export')
        manifest=downloaded.value.path().read_text()
        assert manifest==before
        if library:=os.environ.get('AEROSPATIAL_SDK'):
            with Graph.from_host(library,manifest,modules,deadline_ns=10**9) as graph:
                graph.push(Stamp(1,2,1,1000,1000,1001,0),position,(1,2,3))
                assert graph.read('unwired')[2]==(1,2,3)
        page.fill('#host-contract',registry.replace('aerospatial.host-graph-contract/1','invalid'))
        page.click('#use-host-contract')
        assert 'unsupported' in page.locator('#status').inner_text().lower()
        assert 'contracts matched' in page.locator('#host-status').inner_text().lower()
        assert not issues,issues
        browser.close()


if __name__=='__main__':
    check()
    check_typed()
