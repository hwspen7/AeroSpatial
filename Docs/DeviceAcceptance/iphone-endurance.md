# iPhone endurance and durable recovery acceptance kit

Use a development-authorized physical iPhone that meets the app's deployment target, a signed build of the exact candidate, and a paired macOS/Xcode environment. Independently observe events against one reference clock and record archive digests. Read only the test app's private data with authorization. Run on battery; do not fill storage by force, delete personal data, or ignore thermal warnings. Prepare a private test directory and record exact OS and build information. See the [required physical originals](../Safety/DEVICE_TEST_READINESS.md#iphone-endurance-and-durable-recovery).

- Self-check: `aerospatial-device-kit selfcheck iphone-endurance --host-collector iphone`.
- Capture: enable session recording and **Local iPhone endurance evidence**. Copy only the independent session resource trace from its protected app container, not personal data. For one completed raw file, use Apple's documented read-only application-container export:

```sh
xcrun devicectl device copy from --device "$DEVICE_ID" --domain-type appDataContainer --domain-identifier "$BUNDLE_ID" --source "Library/Application Support/AeroSpatialEndurance/$RESOURCE_FILE" --destination "$PRIVATE_NEW_FILE"
```

See [Apple's instructions](https://developer.apple.com/documentation/xcode/interacting-with-devices-using-the-command-line) for pairing and permitted domains. `$RESOURCE_FILE` must be the `resources-…jsonl` file shown by the app. Write to a new file in the private session directory. Never treat copy time as capture time.

A restart resets the process time origin and counters. Preserve the unmodified raw files from before and after the restart; do not splice them. Have an independent witness record the device-relative and common reference timestamps of the first, middle, and last events in each fragment, with at most 2 ms uncertainty. Bind every restart boundary to both raw-trace hashes, the independent restart timestamp, before/after committed-checkpoint hashes, and the recovery record. Count only observed new records between original samples, not the restart gap.

```sh
python -m aerospatial_tools.iphone_trace_bundle --clock-review ../bench/iphone/clock-review.json --output ../bench/iphone/originals.zip --observations-output ../bench/iphone/projected-observations.json ../bench/iphone/before.jsonl ../bench/iphone/after.jsonl
```

Use the [iPhone template](../../Fixtures/passive-device-evidence-templates.json) for the private `observations.json`. Take `observations` from the actual projected array, `raw_log_sha256` from the emitted archive digest, and `raw_log_format` from the emitted format. Keep the original fragments and independent evidence of foreground return, restart, and denied storage admission. Do not substitute a simulated storage denial if a real one cannot be observed safely.

- Acceptance: at least 60 minutes on battery, 61 samples, gaps of no more than 90 seconds, and 600 distinct durable records. Thermal state must be nominal or fair. Declare battery and RSS limits in advance, at most 30 percentage points and 4096 MiB. All three failure events must return to the same checkpoint within 30 seconds, without duplicate or uncommitted publication. These checks separately establish sustained operation and fault-time consistency.
- Diagnose: `aerospatial-device-kit diagnose iphone-endurance --input ../bench/iphone/staged --trust-store trusted-witnesses.json`.
- Bundle: `aerospatial-device-kit bundle iphone-endurance --input ../bench/iphone/staged --output ../bench/iphone/evidence.zip --include-raw --device-info ../bench/iphone/device.json`.
- This session waits for the archive and reviewed observations. Use the independent signing process in the [runbook](physical-acceptance-runbook.md):

```sh
aerospatial-device-kit session iphone-endurance --commit "$REV" --source device-export --config ../bench/iphone/receipt.json --output ../bench/iphone/staged --trust-store trusted-witnesses.json --wait-seconds 6500 --input observations=observations.json --input trace=originals.zip
```
