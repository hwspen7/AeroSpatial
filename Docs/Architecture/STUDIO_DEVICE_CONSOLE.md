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
PYTHONPATH=. python -m aerospatial_tools.Validation.audit_gate strict-tests --expected-count 5 ToolkitTests.Integration.test_studio_live_device
PYTHONPATH=. python Studio/Checks/device_live_check.py -v
audit-gate strict-swift --expected-count 1 --filter StudioDeviceDiagnosticTests
```

## Trusted session rotation for a continuously running viewer

The default viewer tracks up to 512 retired console stream IDs and refuses
previously unseen streams once the history is full. The viewer labels this
state as requiring trusted enrollment. It keeps rejecting old stream IDs
instead of silently discarding replay protection.

For a long-running integration, start the viewer with an independent local
enrollment file:

```sh
PYTHONPATH=. python Studio/serve.py --device-log private-console.log --device-session own/session.json
```

The integration operator must obtain the **fresh** stream UUID and the first
sample's `observed_unix_ms` directly from the intended producer's trusted
local console, not from an incoming or shared log. Create or replace the small
enrollment file atomically in a directory writable only by the operator;
on POSIX both the directory and file should be owner-only, and Studio enforces
owner-only access to the file itself. On Windows apply an owner-only file
ACL. Reserve write permission to this file for the trusted collector/operator,
never the producer of an untrusted log. Example enrollment for generation 1
(values are illustrative):

```json
{"generation":1,"stream":"67ac6d20-e888-4e18-87b0-aa5bddcbb582","start_unix_ms":1797595200000}
```

On every deliberate transition, increase `generation`, use a newly generated
producer stream ID, and use a start wall time strictly after the previous
stream's last sample. Never reuse a producer ID or roll back enrollment.
The viewer reads the file on each poll, without restarting. Missing, invalid
or unreadable enrollment fails closed; the viewer does not revert to trusting
unenrolled logs. Rotated sessions retain one active enrollment and one latest
record rather than an accumulating retired UUID list. The viewer rejects an
earlier generation while running, any other stream ID, older-than-enrollment
records, and rewrites of an accepted sequence. Process restart loads the
operator's current enrollment; no per-sample watermark is saved across viewer
restarts. Enrollment pins the connection history a trusted operator selected,
not cryptographic authentication of individual diagnostic samples. Continued
freshness and physical evidence must be evaluated separately.
