# Studio native device console feed

The app's Diagnostics panel offers an explicit **Start Studio console
diagnostics** control. This emits only passive counters, thermal state,
connection status, and freshness metadata, once per second. The normal
app-stop path stops this publisher. No media, location, motion commands,
app keys, persistent device identity, or camera exposure are included.
A new random stream ID distinguishes console sessions and source changes.

Collect the app's `StudioDiagnostics` local console output using the
connected device's developer console or unified log collector. Route
console text to a private ordinary file on the Studio host. Preserve
complete lines containing `AEROSPATIAL_DIAGNOSTIC `; ordinary console
prefixes are accepted. Then run:

```sh
PYTHONPATH=. python Studio/serve.py --device-log private-console.log
```

Open the printed loopback address, and select **Start diagnostics**.
The Studio host exposes only bounded metadata through its loopback API.
It never shares the raw log, stream ID or clocks. Device and host wall
clocks must be synchronized for freshness checking; wall observation
age is displayed as status only and never used as calibrated exposure.
Stream continuity also checks sequence and monotonic device uptime.
A simulated app source is visibly distinct from the live adapter.
Stopped, disconnected, stale, partial, malformed or replayed samples
do not get reported as connected. This is an observation feed, not
proof of physical capture or of clock calibration.

Run the actual console-format transport and Chromium acceptance:

```sh
PYTHONPATH=. python -m unittest ToolkitTests.Integration.test_studio_live_device -v
PYTHONPATH=. python Studio/device_live_check.py -v
swift test --filter StudioDeviceDiagnosticTests
```
