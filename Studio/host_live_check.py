"""Acceptance of external Studio enrollment in a real Chromium browser."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import time
import unittest

from playwright.sync_api import expect, sync_playwright

from Studio.serve import listen


class HostStudioBrowser(unittest.TestCase):
    def test_two_hosts_map_privacy_corruption_and_disconnect(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            a, b = root / "private-alpha.json", root / "private-beta.json"

            def publish(path, sequence=1, **updates):
                record = dict(schema="aerospatial.host-diagnostics/1", generation=1,
                              sequence=sequence, observed_unix_ms=time.time_ns()//1_000_000,
                              connected=True, decoded_frames=12, callback_failures=2, thermal_level=1)
                record.update(updates)
                staged = path.with_suffix(".tmp")
                staged.write_text(json.dumps(record))
                staged.chmod(0o600)
                staged.replace(path)

            scene = dict(schema=1, frame="first-sensor-meters",
                         points=[dict(id="private device", label="private label", xyz=[0, 1, 2],
                                      first="10", last="11", hits=2)],
                         trajectory=[dict(xyz=[0, 0, 0], time="10", inliers=1,
                                          rms=.01, rejected=0, added=1)])
            publish(a, map=scene)
            publish(b)
            with listen(None, host_sources=[("still-rig", a), ("scanner", b)], port=0,
                        stale_after=30) as server:
                thread = Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    with sync_playwright() as pw:
                        browser = pw.chromium.launch(executable_path=os.getenv("AEROSPATIAL_CHROMIUM"))
                        page = browser.new_page()
                        url = f"http://127.0.0.1:{server.server_port}"
                        page.goto(url)
                        page.get_by_text("External host diagnostics").click()
                        page.get_by_role("button", name="Watch sources").click()
                        rig, scanner = page.locator('[data-host="still-rig"]'), page.locator('[data-host="scanner"]')
                        expect(rig).to_contain_text("current")
                        expect(scanner).to_contain_text("current")
                        rig.get_by_role("button", name="Open host map").click()
                        expect(page.locator("#source")).to_have_text("still-rig · host map")
                        redacted = page.request.get(url + "/api/external-map/still-rig").text()
                        self.assertNotIn("private", redacted)
                        a.write_text('{"unclosed":')
                        publish(b, sequence=2, connected=False, callback_failures=15, thermal_level=3)
                        expect(rig).to_contain_text("invalid")
                        expect(scanner).to_contain_text("disconnected")
                        rig.get_by_text("Diagnostic history", exact=True).click()
                        scanner.get_by_text("Diagnostic history", exact=True).click()
                        rig_history = rig.get_by_role("list", name="still-rig diagnostic history")
                        scanner_history = scanner.get_by_role("list", name="scanner diagnostic history")
                        expect(rig_history).to_contain_text("Invalid")
                        expect(rig_history).not_to_contain_text("15 callback failures")
                        expect(scanner_history).to_contain_text("15 callback failures · thermal Critical")
                        expect(scanner_history).not_to_contain_text("Invalid")
                        self.assertEqual(page.request.get(url + "/api/external-map/still-rig").status, 404)
                        publish(a, sequence=2, map=scene)
                        expect(rig).to_contain_text("current")
                        expect(scanner).to_contain_text("disconnected")
                finally:
                    server.shutdown()
                    thread.join()
