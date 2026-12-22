"""Real browser acceptance for native device diagnostic console records."""
import os
import re
import unittest

from playwright.sync_api import expect, sync_playwright
from ToolkitTests.Integration import test_studio_live_device as device_tests


class BrowserDeviceFeed(unittest.TestCase):
    def test_live_adapter_state_does_not_imply_exposure_or_hardware_proof(self):
        fixture=device_tests.StudioLiveDeviceTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'))
            page=browser.new_page()
            errors=[]
            page.on('pageerror',lambda error:errors.append(str(error)))
            page.goto(fixture.root)
            page.get_by_role('button',name='Start diagnostics').click()
            expect(page.locator('#live-device-status')).to_have_text('Waiting for a native device sample')
            _,old=fixture.write()
            expect(page.locator('#live-device-status')).to_have_text('Device adapter connected · 7 decoded frames')
            fixture.write(connected=False)
            expect(page.locator('#live-device-status')).to_have_text(re.compile('^Device adapter disconnected'))
            fixture.write()
            expect(page.locator('#live-device-status')).to_have_text('Device adapter connected · 21 decoded frames')
            with fixture.log.open('a',encoding='utf-8') as log:
                log.write(old)
            expect(page.locator('#live-device-status')).to_have_text('Replayed or altered device sample')
            self.assertEqual(errors,[])
            browser.close()


if __name__=='__main__':
    unittest.main()
