# AirPods orientation and reconnect acceptance kit

Use AirPods that support app head-motion tracking, a physical iPhone, and Bluetooth and app permissions. Use a signed test build, an independent angle reference, an observer for the blind listening test, and a common host monotonic clock. Keep the fixture stationary and the volume comfortable. Record the actual device and iOS version in the device information file. See the [runbook](physical-acceptance-runbook.md).

- Self-check: `aerospatial-device-kit selfcheck airpods`. Begin once the physical devices are paired and motion readings are visible.
- Capture: record orientation continuously and export `orientation.json` and the original `headset.log`. Observe three actual disconnect, mute, reconnect, and fresh-data cycles. Test left, right, front, back, up, and down in a blind listening trial. Populate the `airpods` entry in the [local template](../../Fixtures/passive-device-evidence-templates.json) with actual measurements.
- Acceptance: 120 seconds, at least 61 samples, gaps of at most 2 seconds, and error at most 5°. Require at least three reconnects; mute within 2 seconds for at least 1 second, resume within 10 seconds only after fresh orientation, and emit no stale cues. Require at least three trials per direction and at least 80% accuracy in each. Per-direction thresholds prevent averages from hiding vertical errors.
- Diagnose: `aerospatial-device-kit diagnose airpods --input ../bench/airpods/staged --trust-store trusted-witnesses.json`.
- Bundle: `aerospatial-device-kit bundle airpods --input ../bench/airpods/staged --output ../bench/airpods/evidence.zip --include-raw --device-info ../bench/airpods/device.json`.

```sh
aerospatial-device-kit session airpods --commit "$REV" --source device-export --config ../bench/airpods/receipt.json --output ../bench/airpods/staged --trust-store trusted-witnesses.json --wait-seconds 1500 --input observations=orientation.json --input trace=headset.log
```
