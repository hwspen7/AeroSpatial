"""Browser contract for bounded diagnostics and exact map-time linkage."""
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import time
import unittest
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright
from Studio import serve


class BrowserDiagnosticTimeline(unittest.TestCase):
    def test_live_failures_heat_disconnect_and_map_matching(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            log = root/"device.log"
            log.touch()
            stream = str(uuid4())
            epoch = (time.time_ns()//1_000_000)-1000
            mapfile = root/"calibrated-map.json"
            scene = dict(schema=1, frame="first-sensor-meters",
                         points=[dict(id="A", first="1000", last="2000", hits=1, xyz=[2, 3, 4])],
                         trajectory=[dict(time=str(i), xyz=[i/1000,0,0], rms=0, inliers=3,
                                          rejected=0, added=1) for i in (1000, 1500, 2000)])
            raw = json.dumps(scene).encode()
            mapfile.write_bytes(raw)
            binding = root/"map-clock.json"
            binding.write_text(json.dumps(dict(stream=stream, map_sha256=sha256(raw).hexdigest(),
                anchors=[["100", "1000"], ["300", "2000"]])))
            binding.chmod(0o600)
            server = serve.listen(None, device_log=log, device_history_clock=binding, port=0, stale_after=8.)
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            def write(seq, **values):
                row = dict(schema="aerospatial.device-diagnostics/1", stream=stream, sequence=seq,
                           observed_unix_ms=epoch+seq, device_uptime_ns=str(100*seq),
                           source="device-adapter", connected=True, decoded_frames=3,
                           callback_failures=0, thermal_level=0,
                           includes_exposure_time=False, hardware_attested=False)
                row.update(values)
                with log.open("a",encoding="utf-8") as output:
                    output.write("AEROSPATIAL_DIAGNOSTIC "+json.dumps(row)+"\n")
                return row
            try:
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
                    page=browser.new_page()
                    errors=[]
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    page.goto(f"http://127.0.0.1:{server.server_port}/")
                    page.locator("#file").set_input_files(mapfile)
                    page.get_by_role("button",name="Start diagnostics").click()
                    expect(page.locator("#live-history")).to_contain_text("Waiting for a native device sample")
                    write(1)
                    expect(page.locator("#live-history")).to_contain_text("0 callback failures")
                    write(2, callback_failures=4, thermal_level=3)
                    expect(page.locator("#live-history")).to_contain_text("4 callback failures · thermal Critical")
                    linked=page.get_by_role("button",name="Select map pose at 1500 ns")
                    expect(linked).to_be_enabled()
                    linked.click()
                    expect(page.locator("#step")).to_have_value("1")
                    write(3, observed_unix_ms=epoch-10_000)
                    expect(page.locator("#live-history")).to_contain_text("Stale device sample")
                    write(4, hardware_attested=True)
                    expect(page.locator("#live-history")).to_contain_text("Invalid device log")
                    write(5, connected=False)
                    expect(page.locator("#live-history")).to_contain_text("Device adapter disconnected")
                    write(6, decoded_frames=30)
                    expect(page.locator("#live-device-status")).to_contain_text("30 decoded frames")
                    expect(page.locator("#live-history")).to_contain_text("4 callback failures")
                    self.assertNotIn(stream,page.locator("#live-history").inner_text())
                    mapfile.write_bytes(raw+b"\n")
                    page.locator("#file").set_input_files(mapfile)
                    expect(page.get_by_role("button",name="Select map pose at 1500 ns")).to_have_count(0)
                    self.assertEqual(errors,[])
                    browser.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join(3)


if __name__ == "__main__":
    unittest.main()
