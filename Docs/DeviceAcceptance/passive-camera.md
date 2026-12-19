# Passive fixed-camera orientation acceptance kit

Use a physical device running the current signed build with read-only orientation metadata enabled. The fixed camera must have no powered output. Use an independent digital inclinometer or static optical reference on the same axis and monotonic timeline. Do not use the app as the reference. The operator needs read-only export access; see the [runbook](physical-acceptance-runbook.md).

- Self-check: `aerospatial-device-kit selfcheck passive-camera`. If the model offers no read-only angle metadata, do not unlock output.
- Capture: export actual `orientation.json` and `camera.log` to the private `camera` directory. Use the `passive-camera` entry in the [template](../../Fixtures/passive-device-evidence-templates.json). The session waits for both exports and keeps host receipt time separate from the original monotonic clock.
- Acceptance: hold the same static orientation for at least 30 consecutive seconds, obtain at least 31 independent samples no more than 1 second apart, and require absolute error at most 5°. Require zero stale observations and zero output events. The duration and count prevent a snapshot from substituting for sustained validity; the angle limit is for static agreement, not motor performance.
- Diagnose: `aerospatial-device-kit diagnose passive-camera --input ../bench/camera/staged --trust-store trusted-witnesses.json`.
- Bundle: `aerospatial-device-kit bundle passive-camera --input ../bench/camera/staged --output ../bench/camera/evidence.zip --include-raw --device-info ../bench/camera/device.json`.

```sh
aerospatial-device-kit session passive-camera --commit "$REV" --source device-export --config ../bench/camera/receipt.json --output ../bench/camera/staged --trust-store trusted-witnesses.json --wait-seconds 300 --input observations=orientation.json --input trace=camera.log
```
