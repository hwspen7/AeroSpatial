# Software and data origins

[The machine-readable inventory](software-and-data-manifest.json) records the
declared source, version constraint or resolution policy, evidence for license
terms, and distribution boundary of the desktop SDK and iPhone app. Development
and test tools are separate from packaged SDK content. A runner image label or a
minimum Python requirement is a declaration, not a resolved dependency version.
Source-level license notices are not a legal opinion about an arbitrary wheel,
third-party dependency tree, or customer deployment.

| Target | In the project SDK | Supplied outside the SDK |
| --- | --- | --- |
| Linux x86_64 | AeroSpatial MIT notice, shared and static project libraries, and the GCC 11 C++ runtime linked into the shared SDK with the two GCC license notices and toolchain copyright document | glibc and dynamically imported GCC runtime from the host; libstdc++ must not be a separate shared-library import of the published SDK |
| Windows x86_64 | AeroSpatial MIT notice and project SDK binaries/headers | Windows system/UCRT and the Microsoft-supported x64 Visual C++ Redistributable; the SDK does not ship Microsoft's installer or DLLs |
| macOS arm64 | AeroSpatial MIT notice and project SDK libraries/headers | System libraries provided by macOS 27 or newer within that supported major line; presentation of a linker floor does not certify a running target |
| iPhone arm64 | Source application built separately, not a desktop SDK archive | Device/Apple frameworks; opt-in CocoaPods lane fetches the pinned DJI Mobile SDK separately. A successful compile does not authorize redistribution of an app with that binary embedded |

Optional Python extras, inference backends, vendor SDKs, CUDA driver/runtime
and external model weights are not in the base desktop SDK install. Merely
listing a version or digest does not authorize redistribution. Operator data
from EuRoC ASL, other supplied model files and real device/reference evidence
is not included; follow the upstream terms, require a distinct authorization
record before any redistribution and keep private captures local. The example
model entry binds only its catalog fields, not verified model publisher rights.
Repository fixtures have individual SHA-256 entries; the encoded six-frame
fixture has its documented original generation source.

## Verification

Run the source inventory check from the repository root:

```sh
python Scripts/Distribution/check-software-and-data-manifest.py
python -m aerospatial_tools.Validation.audit_gate strict-tests --expected-count 7 ToolkitTests.Provenance.test_software_and_data_manifest
# The Linux job also requires actual GCC and readelf:
python -m aerospatial_tools.Validation.audit_gate strict-tests --expected-count 1 ToolkitTests.Provenance.software_origin_elf_probe
```

A source-only report intentionally has an empty `binary_evidence` array. In each
desktop SDK release build, run the next command **after installing the licenses
but before bundling**, once per ABI generation with its actual CMake build
directory and install prefix. Pass the legacy source checkout with
`--license-source` for the legacy generation. The target identifiers are
`linux-x86_64`, `windows-x86_64` and `darwin-arm64`.

```sh
python Scripts/Distribution/check-software-and-data-manifest.py \
  --inspect-install "$target" "$install_prefix" "$cmake_build"
```

This reads dynamic imports from the actual library (GNU `readelf`, GNU or LLVM
`objdump`, or Apple `otool`), rejects unclassified and ambiguously declared
components, records the observed compiler/CMake versions and SDK SHA-256,
checks notices, and hashes the members against the CMake install ledger
and expected notice paths. It does not load the library; keep the independent
installed runtime and platform ABI checks mandatory. Bind the JSON to the
exact archive via the matching library digest in the release asset manifest,
and retain the exact archive/manifest digests produced by the release workflow.
No dynamic-import report is produced for the iPhone source application.

When adding or updating an input, review the supplier and resolved payload,
update the corresponding evidence record and workflow-input inventory, and
review intended distribution separately. Do not convert an unverified vendor
license or raw data provenance into a project license.


## Linux visual companion archive

The process-backed companion is a separate payload from the desktop ABI
archives above. It includes the exact pinned
[CPython standalone distribution](https://github.com/astral-sh/python-build-standalone),
plus the hash-locked builds of
[NumPy](https://github.com/numpy/numpy/blob/main/LICENSE.txt),
[SciPy](https://github.com/scipy/scipy/blob/main/LICENSE.txt),
[OpenCV headless](https://github.com/opencv/opencv-python/blob/4.x/README.md#licensing),
and [psutil](https://github.com/giampaolo/psutil/blob/master/LICENSE).
The archived interpreter notices and installed distribution license files,
including the wheel vendors' third-party notices, remain with the payload.
The downloadable bytes and exact source revision are identified in the
visual artifact receipt; the separate SDK archive signing workflow does
not silently attest this companion. No recorded EuRoC or DJI data, models,
inference backends, or vendor device SDKs are copied into the companion.
The qualification imports no system Python and lists the host ELF closure.
