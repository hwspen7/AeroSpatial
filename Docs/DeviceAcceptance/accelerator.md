# Physical acceleration, power, and allocation-limit acceptance kit

Prepare one evidence bundle on NVIDIA and another on Apple Silicon. Each CPU comparison must be on the same device as its accelerated run. Match model and input and require the real driver, an independent execution trace, and power and thermal records. NVIDIA requires `.[cuda]`, the CUDA driver, `nvidia-smi`, and Nsight Systems. A hard VRAM cap additionally requires a trusted administrator to prepare a dedicated single-process `dmem` leaf on Linux 6.14 or newer, a CUDA 13.4 or newer driver, exclusive process mode, and no display workload. Do not run the probe as administrator; it does not configure drivers, groups, or power. Apple requires Apple Silicon, macOS, full Xcode/Instruments, and independent power instrumentation. Compare Core ML CPU and intended accelerator modes on that same device. See [Apple capture](../Safety/APPLE_ACCELERATOR_CAPTURE.md) and [resource admission](../Development/RESOURCE_ADMISSION.md).

## Self-check and physical capture

```sh
aerospatial-device-kit selfcheck accelerator --host-collector nvidia
aerospatial-device-kit selfcheck accelerator --host-collector apple
```

On NVIDIA, use `observe-nvidia` to record actual power and temperature concurrently with an independent CUDA execution trace for the same workload. Freeze the CPU and CUDA inputs, then keep `cpu.json` and `accelerated.json` per the [physical comparison procedure](../Safety/DEVICE_TEST_READINESS.md#nvidia-and-apple-acceleration-power-and-thermal-evidence). In `profile.json`, set `device_uuid` to the same UUID used in the VRAM test.

```sh
aerospatial-device-kit observe-nvidia --device "$GPU_UUID" --output ../bench/accelerator/nvidia-telemetry.json --seconds 600
aerospatial-device-kit observe-npu --maximum-bytes 67108864 --output ../bench/accelerator/npu-authority.json
```

Have an external supervisor start the probe directly in the dedicated group, or have the sole shell already in the group replace itself with `exec`. Do not leave a wrapper parent in the group:

```sh
exec python -m aerospatial_tools.Devices.nvidia_memory_pressure --group "$DEDICATED_GROUP" --device "$GPU_UUID" --maximum-bytes "$DEVICE_CAP_BYTES" --output ../bench/accelerator/pressure.json
```

The VRAM trial runs only when the driver and Linux kernel independently report the same finite cap, the group is dedicated to a single process, no display process is using the device, and independently measured device-wide free memory is sufficient. It allocates, touches, and frees 4 MiB, then requests 4 MiB over the effective cap and requires an explicit driver out-of-memory error without an out-of-bounds write. Missing device, authorization, isolation, or counters cause rejection before allocation. Have an administrator prepare the supported environment, dedicated group, and cap on a controlled bench. Do not force the test on a shared or production machine or one holding personal data. See [NVIDIA memory partitioning](https://docs.nvidia.com/deploy/mps/latest/mpsv3-memory-partitioning.html).

NPU checks are separate from GPU performance qualification. The probe reads independently checkable device endpoints and controller metadata without loading inference or allocating memory. QNN exits nonzero when no driver allocation cap can be independently verified. Host Linux and GPU caps are not NPU caps. `allocation_authority` and `effective_device_limit_bytes` report actual observations. Supply the JSON as the optional `npu_authority` input; observing an endpoint or configuration field does not qualify the NPU.

On Apple, use `aerospatial-device-kit observe-apple thermal --output PATH`, an Instruments Core ML trace, and measured rather than estimated power; follow [Apple capture and format](../Safety/APPLE_ACCELERATOR_CAPTURE.md). Keep instrument originals and witness records. `trace.bin` is the actual raw archive bound to the `profile.json` digest. Do not reuse NVIDIA pressure evidence or substitute CPU execution for an Apple accelerator.

## Session and acceptance

Run separately on each platform with distinct directories and capture IDs. Add `--input pressure=pressure.json` on NVIDIA. If the NPU probe ran, optionally add `--input npu_authority=npu-authority.json`; this input does not qualify an NPU without a hard cap.

```sh
aerospatial-device-kit session accelerator --commit "$REV" --source instrument-export --config ../bench/accelerator/receipt.json --output ../bench/accelerator/staged --trust-store trusted-witnesses.json --wait-seconds 2400 --input profile=profile.json --input cpu=cpu.json --input accelerated=accelerated.json --input trace=trace.bin
```

Require at least 600 seconds of same-workload power and thermal evidence, at least 60 power observations, and at least 100 timings per backend. Measured p95 must beat the same-device CPU baseline and meet declared accuracy. Independent power must be within its registered limit. NVIDIA must stay within temperature limits with no throttling; Apple thermal state must be nominal or fair. These are separate checks of sustained operation, tail latency, accuracy, and execution placement. Configuration hints and CPU fallback are insufficient.

- Diagnose: `aerospatial-device-kit diagnose accelerator --input ../bench/accelerator/staged --trust-store trusted-witnesses.json`.
- Bundle: `aerospatial-device-kit bundle accelerator --input ../bench/accelerator/staged --output ../bench/accelerator/evidence.zip --include-raw --device-info ../bench/accelerator/device.json`.
