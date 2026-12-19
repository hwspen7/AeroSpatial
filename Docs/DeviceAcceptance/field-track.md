# Independent trajectory ground-truth acceptance kit

Use a civilian handheld or stationary ground rig, a surveyed positioning reference or survey-grade RTK or optical tracker, a calibrated common reference clock, and known distance and coordinate units. The operator must be able to read and export from both devices. Use independent data sources; do not fit the reference to the candidate trajectory. Record the actual systems and instrument firmware.

- Self-check: `aerospatial-device-kit selfcheck field-track`.
- Capture: using common coordinate calibration and a monotonic timeline, export `candidate.json`, the independent `reference.json`, and `registration.json` with held-out control points. Use the [ground-truth template](../../Fixtures/field-track-evidence-template.json). Do not change exposure or recorded instrument timestamps, and do not substitute write time for measurement time.
- Acceptance: at least 20 seconds and 100 matches, at least 95% coverage on each side, a maximum gap of 0.5 seconds, and at least 1 m of reference motion. Combined clock and pairing error must be at most 5 ms. RMSE must be at most 0.10 m, p95 at most 0.15 m, and maximum absolute error at most 0.30 m. Require three or more held-out control points with p95 at most 0.03 m. Continuous sampling and held-out checks separately test representativeness and registration error.
- Diagnose: `aerospatial-device-kit diagnose field-track --input ../bench/trajectory/staged --trust-store trusted-witnesses.json`.
- Bundle: `aerospatial-device-kit bundle field-track --input ../bench/trajectory/staged --output ../bench/trajectory/evidence.zip --include-raw --device-info ../bench/trajectory/device.json`.

```sh
aerospatial-device-kit session field-track --commit "$REV" --source instrument-export --config ../bench/trajectory/receipt.json --output ../bench/trajectory/staged --trust-store trusted-witnesses.json --wait-seconds 1800 --input candidate=candidate.json --input reference=reference.json --input registration=registration.json
```
