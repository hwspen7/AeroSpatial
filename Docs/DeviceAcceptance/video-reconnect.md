# DJI encoded video and passive telemetry acceptance kit

Use a stationary DJI Mavic Air 2 with propellers removed, a compatible remote controller, a physical iPhone, and a registered, signed app. The pinned DJI iOS SDK dependency is in the [Podfile](../../Podfile). Obtain developer pairing and app run permission. Only read passive telemetry and video; do not send control commands or enable outputs. See [bench preparation](../Safety/DEVICE_TEST_READINESS.md).

- Self-check: `aerospatial-device-kit selfcheck video-reconnect`. Use a signed build with the same SDK and confirm that read-only video and telemetry are visible.
- Capture: record three actual disconnect and reconnect cycles. Export `reconnect.log` from a single clock and use the [witness template](../../Fixtures/reconnect-evidence-template.json) to create `review.json`. The original record must distinguish fresh keyframes and telemetry from stale publications.
- Acceptance: 3–12 reconnects and at least 30 actually observed frames. Clear stale state within 2 seconds and keep it cleared for at least 1 second; refresh within 10 seconds of reconnect with zero stale messages. A keyframe must precede acceptance of fresh video. These thresholds check recovery and stale-message isolation, not device link latency.
- Diagnose: `aerospatial-device-kit diagnose video-reconnect --input ../bench/dji/staged --trust-store trusted-witnesses.json`.
- Bundle: `aerospatial-device-kit bundle video-reconnect --input ../bench/dji/staged --output ../bench/dji/evidence.zip --include-raw --device-info ../bench/dji/device.json`.

```sh
aerospatial-device-kit session video-reconnect --commit "$REV" --source device-export --config ../bench/dji/receipt.json --output ../bench/dji/staged --trust-store trusted-witnesses.json --wait-seconds 1500 --input review=review.json --input trace=reconnect.log
```
