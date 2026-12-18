# Apple accelerator collection

On the Apple Silicon Mac, open Instruments and record the **Core ML**
template during the exact same model and input workload used to measure
latency. The [Xcode Instruments release notes](https://developer.apple.com/documentation/xcode-release-notes/xcode-14-release-notes)
identify the Core ML and Neural Engine instruments. For each target
placement, separately retain the CPU-only and accelerated benchmark JSON
reports and the original system power recording from the same run. Use
the Mac's installed `man powermetrics` and the available power samplers
or a suitable independent calibrated instrument. Keep the raw files
local. Do not change device thermal or power controls for measurement.

During the recording, run the sampler in a second terminal:

```sh
python Scripts/Validation/collect-apple-accelerator.py thermal \
  --seconds 600 --interval 2 --output local-thermal.jsonl
```

This reads Apple's
[Foundation thermal state](https://developer.apple.com/documentation/foundation/processinfo/thermalstate-swift.enum)
with monotonic timestamps. It preserves a serious/critical observation
and stops early with a failing exit status. This is the system thermal
state, not a temperature or model execution-placement sensor.

After stopping Instruments, package the read-only evidence:

```sh
python Scripts/Validation/collect-apple-accelerator.py bundle \
  --trace workload.trace --thermal local-thermal.jsonl --power original-power-readings.raw \
  --cpu cpu.json --accelerated accelerated.json --output apple-evidence.tar.gz
```

The command runs Apple's native `xctrace export`, verifies that a
recorded table inventory can be read, and includes the original trace,
its exported inventory, both benchmark reports, thermal samples, and
the independent power file. It prints exact package and input digests.
It intentionally reports zero hardware qualification: a Core ML table,
compute-unit policy, or accompanying power file alone cannot prove
workload placement or calibrated consumption. Review the actual Core ML
and corresponding Neural Engine/GPU track and independently verify the power
and thermal intervals, then record the measured values in the device
acceptance profile and run the published evidence gate on that profile,
the two reports and the exact package. Keep local recordings and exact
input/device identities private.
