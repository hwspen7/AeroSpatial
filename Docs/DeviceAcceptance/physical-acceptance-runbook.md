# Physical device acceptance runbook

Use only attended, civilian, passive test benches. Remove DJI propellers and keep flight and physical outputs disabled. Do not send control, position, or rotation commands. Use a comfortable listening volume. Stop iPhone tests on a thermal warning, while charging, or if battery or storage capacity is too low. Every physical gate starts at 0; fixtures, simulators, and signature format tests cannot change it.

## Suggested order

| Order | Kit | Equipment and access | Time to reserve |
|---|---|---|---:|
| First | [Fixed camera orientation](passive-camera.md) | Passive metadata, independent digital inclinometer, and read access | 5–10 minutes |
| Next | [AirPods orientation and reconnect](airpods.md) | Physical iPhone, compatible AirPods, independent angle reference, blind-test observer, and Bluetooth access | 15–25 minutes |
| Next | [DJI video and telemetry](video-reconnect.md) | Stationary DJI with propellers removed, compatible remote, an independently authorized passive collector, and read access | 15–30 minutes |
| Next | [Independent trajectory ground truth](field-track.md) | Ground rig, independent optical measurement or survey-grade RTK, and a measured shared clock | 20–40 minutes |
| Next | [Acceleration, power, and allocation limits](accelerator.md) | NVIDIA host, Apple Silicon, real drivers, independent execution and power records; separate NPU allocation read access | 20–35 minutes per platform |
| Last | [iPhone endurance and durable recovery](iphone-endurance.md) | Test iPhone, signed app, paired Mac/Xcode, independent clock and checkpoint witness | 75–100 minutes |

See each kit for equipment, permissions, capture, acceptance, and diagnostics. Time reservations are bench estimates, not product thresholds. The machine-readable thresholds are in [device_profiles.json](../../aerospatial_tools/Devices/device_profiles.json); do not change them to pass. The original gates are in [acceptance-criteria.md](../../acceptance-criteria.md).

## One-time preparation

In a clean checkout of the tested commit, use Python 3.10 or newer. Install the cryptographic dependency when checking signed acceptance records:

```sh
python -m pip install '.[privacy]'
aerospatial-device-kit selfcheck
```

The repository does not ship an iPhone App. Where a gate needs an instrumented phone, use an independently authorized host and record its build provenance. Record real model, OS, driver, and SDK versions; do not guess unknown versions. Keep files in a private directory outside the repository, such as `../bench/camera/`. `REV` is the exact commit. On Windows, run the examples in Git Bash or substitute actual values for paths and variables in PowerShell.

```sh
REV=$(git rev-parse HEAD)
```

The independent witness controls their own Ed25519 key. The recipient verifies their public key and identity via a separate trusted channel before creating a local trust registry. Do not trust a key supplied inside the tested archive. A witness without a key may use system OpenSSL to create an encrypted private key and export the public key:

```sh
openssl genpkey -algorithm ED25519 -aes-256-cbc -out witness-private.pem
openssl pkey -in witness-private.pem -pubout -out witness-public.pem
python -m aerospatial_tools.Devices.physical_attestation trust-entry --witness bench-witness --public-key witness-public.pem > trusted-witnesses.json
```

After the exports are ready, the witness checks the actual device, independent reference, clock calibration, and recorded events, then signs with their private key. The output filename in this example must match the capture command's requested filename:

```sh
python -m aerospatial_tools.Devices.physical_attestation sign --config ../bench/camera/receipt.json --witness bench-witness --private-key witness-private.pem --output ../bench/camera/receipt-independent-review.json
```

The signature binds the commit, field capture ID, source, and SHA-256 of each raw record. Forged signatures, changed sources or records, absent independent review, empty evidence, and declared simulation are rejected. A signature identifies the reviewer of the bytes; it does not prove a trusted witness told the truth. Use genuinely independent witnesses. Do not share app secrets, private keys, serial numbers, bystander footage, or precise geolocation.

## Start one capture and acceptance session per test

The `aerospatial-device-kit session ...` command in each kit is the entry point. It checks prerequisites, waits for device or instrument exports, records a receipt with host receipt time, waits for an independent signature, snapshots the raw bytes with pinned hashes, runs the existing gate, and retains the detailed result. Receipt time is never used as exposure, instrument sample time, or app monotonic time. A bench operator or instrument still handles real reconnects, civilian measurement positions, blind listening, and device connection. The command does not control the equipment. Some instruments require their own export workflow for candidate, reference, or registration JSON. An absent actual export fails explicitly.

Start the exporter as described in the kit and have the independent witness sign when given the configuration path. Use fresh filenames and a new output directory; do not overwrite. Gate stdout is exactly `1` or `0`. Failure, missing input, simulation, or untrusted records yield `0` and a nonzero exit. Diagnostics go to stderr. To verify each step separately, use each kit's own paths and configuration with:

```sh
aerospatial-device-kit selfcheck PROFILE --config CONFIG --trust-store trusted-witnesses.json
aerospatial-device-kit capture PROFILE --config CONFIG --output NEW_STAGE
aerospatial-device-kit gate PROFILE --input NEW_STAGE --trust-store trusted-witnesses.json --save-report
aerospatial-device-kit diagnose PROFILE --input NEW_STAGE --trust-store trusted-witnesses.json
aerospatial-device-kit bundle PROFILE --input NEW_STAGE --output NEW_ZIP --include-raw --device-info DEVICE_INFO.json
```

Populate the redacted `DEVICE_INFO.json` on site with `model`, `os_version`, and `driver_version`. If a phone has no separate driver version, say it is supplied by the current iOS build rather than inventing one. The complete ZIP includes original records, original signature, digests, self-check and acceptance output, and device information. Raw records are included only with `--include-raw`; review privacy before sharing. `diagnose` reports actual observations and expected thresholds, leaving unavailable values empty.
