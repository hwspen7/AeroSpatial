# Acceptance status

Frozen baseline: `a74f420b74968b249f8f7e9ebe27ddd7a14f70a7`.
States: 0 = acceptance evidence absent or failed; 1 = acceptance verified on
the candidate. For each state change append actual command output, commit
and CI/artifact links. For each unsuccessful approach log the attempted
command, actual failure and cause; describe the required external input
where applicable. A prior run is not the required clean-candidate rerun.

| Item | State | Evidence or external input |
|---|---:|---|
| Original engine and runtime regression | 1 | Candidate fff7eb6, clean Python 461/461 twice, Swift 158/158, native 41/41. |
| Session retention and recovery | 1 | Exact 38/38, including confirmed deletion, encrypted backup and restore, old source migration and damaged-source rejection. |
| Production capture synchronization | 1 | Native and installed-engine acceptance; actual production worker 4/4 with calibrated jitter, reconnect and holdout fixtures. |
| Typed host modules and graph authoring | 1 | Native graph plus relocated C graph, installed graph SDK 11/11 and browser drag/drop verified. |
| Unified hard resource budget | 0 | Exact 26/26 resource and pressure tests. Strict NPU admission refuses before loading the provider; the physical device-action cap is unverified. |
| Accelerator scheduling and observation | 1 | Exact 22/22 scheduled backends and evidence checks; strict no-authority NPU guard and real CPU fallback verified. |
| Online relocalization and map merging | 1 | 28/28, including durable independent handoff, online map merge, reopen and rollback. |
| Distributed SDK binary compatibility | 0 | Exact per-platform bundles 3/3, both ABI generations passed. GitHub denied both tag creation and the alternate draft POST. Public matrix did not run. |
| Studio and independent trajectory alignment | 1 | Exact 10/10 alignment/ingress, seven live Chromium cases, and separate map/graph browser commands. |
| Device software and binary gate interface | 1 | Exact 21/21 kit tests across Linux, Windows and macOS; all six installed commands exercised with full software fixtures, raw bundles and false physical rejection. |
| Descriptive naming | 1 | Exact clean candidate scanner zero; isolated historical rename evidence retained. |
| Clean checkout and CI | 1 | Exact fff7eb6: fresh full clean 461/461 twice, Foundation 16/16, iPhone simulator 19/19, and DJI-linked build passed. |
| DJI encoded video and passive telemetry | 0 | Software kit passes; independent physical data for three stationary link interruptions required. |
| Independent trajectory truth | 0 | Software kit passes; requires recorded capture and independently surveyed optical or RTK trail. |
| NVIDIA and Apple accelerators | 0 | Software kit passes; requires physical placement, power and thermal input on both hosts and NVIDIA pressure records. |
| AirPods attitude and reconnect | 0 | Software kit passes; requires real AirPods orientation reference, reconnect and blinded outcomes. |
| Passive stationary camera orientation | 0 | Software kit passes; requires stationary read-only physical metadata and independent angle measurement. |
| iPhone endurance and durable recovery | 0 | Software kit passes; requires actual resource logs, independent clock anchors, and a measured one-hour durable recovery scenario. |

## Session retention and recovery evidence

Commit: `c01c28366e7aff98dbf9f1cfac986a2f620dac1b`.
The acceptance state is 0 pending exact cross-platform and simulator results.
The default preview left the source untouched. All removals in tests were
performed on disposable fixtures and required an explicit session, proof of
the exact committed snapshot, and a newly created encrypted backup.

Before implementation, `python -m unittest ToolkitTests.DeveloperContracts.test_camera_retirement -v`
reported:

```text
Ran 4 tests in 8.372s
FAILED (failures=4)
error: unrecognized arguments: --delete-session state --confirm-delete
```

After implementation, the six retirement tests and combined retention,
checkpoint and migration/recovery regressions produced:

```text
Ran 6 tests in 16.023s
OK
Ran 38 tests in 57.868s
OK
```

The full Python suite, native CTest, Swift, independent regression audit and
Studio browser checks produced:

```text
Ran 338 tests in 90.127s
OK
100% tests passed out of 41
Executed 153 tests, with 0 failures (0 unexpected)
{"passed": 50, "failed": 0}
Ran 5 tests in 20.473s
OK
```

Exact remote executions: [Foundation](https://github.com/hwspen7/AeroSpatial/actions/runs/50381996214),
[iPhone simulator](https://github.com/hwspen7/AeroSpatial/actions/runs/50381996202),
[DJI compilation](https://github.com/hwspen7/AeroSpatial/actions/runs/50381996217).

The exact Foundation candidate failed before unit tests on
`python Scripts/check-layout.py`:

```text
ERROR: Overcrowded folder: ToolkitTests/DeveloperContracts has 13 files (limit 12)
```

The first local layout check used the unstaged file set. The correction moves
the retirement tests into the existing storage suite and adjusts the exact
invocation. The file limit and all test assertions are unchanged.

The Windows test reached the actual deny-sharing deletion path and reported:

```text
[WinError 32] The process cannot access the file because it is being used by another process.
```

Rollback did not close the legacy reader's Windows file handle. The updated
test requires the first denial to preserve the source and backup, also checks
the still-open handle after rollback on Windows, closes the handle explicitly,
then verifies a fresh successful backup and retirement. The implementation
maps the OS sharing failure to a precise busy error.

## Integrated candidate evidence

Source commit: `42453ccdd3f990e6c8f7e66db401c2c3b2337bfe`.
This ledger update contains no code changes. Hosted and physical gates have
their own evidence requirements. No release request or physical result was
created by this checkout.

| Command | Output |
|---|---|
| `python -m unittest discover -s ToolkitTests -v` | `Ran 398 tests in 113.478s`; `OK`; no skipped cases. |
| `ctest --test-dir build-native --output-on-failure` | `100% tests passed out of 41`. |
| `swift test` on the same Swift source tree | `Executed 154 tests, with 0 failures (0 unexpected)`. |
| `python Studio/check.py`; `python Studio/graph_check.py` | Both returned zero. |
| `python Studio/live_check.py -v`; `python Studio/device_live_check.py -v` | `Ran 6 tests` / `OK`; `Ran 1 test` / `OK`. |
| `python Scripts/Validation/check-descriptive-naming.py` | `Stage naming matches: 0`. |
| `python Scripts/check-layout.py` | `Layout OK: shallow folders, dynamic C++ registration, Python imports and Markdown links verified.` |
| Independent engine regression audit | `{"passed": 50, "failed": 0}`. |
| `python -m unittest ToolkitTests.Integration.test_durable_tracking_transition ToolkitTests.Storage.test_online_relocalization_and_merge ToolkitTests.Integration.test_production_capture_sync ToolkitTests.Storage.test_unified_resource_budget -v` | `Ran 28 tests in 7.589s`; `OK`. |
| `python -m unittest ToolkitTests.Runtime.test_sdk_publication ToolkitTests.Storage.test_sdk_release_assets -v` | `Ran 10 tests in 0.386s`; `OK`. |

The exact retention repair also exercised actual Windows and Linux
encrypted backup, removal and recovery steps. The simulated capture fixture
has known exposure truth, noise and reconnect boundaries and drives the actual
worker; the physical source must provide equivalent measured inputs. The
host kernel refusal and accelerator admission tests are separate: validation
of real device-wide memory limits, placement, power and temperature requires
qualified devices and traces. A release intake command safely refuses missing,
or differently digested, public downloads. Only hosted execution and measured
physical records can change their separate binary outcomes.

The initial fresh run of `bash Scripts/run-checks.sh` reported
`Ran 291 tests` and `FAILED (failures=3, errors=19, skipped=56)`.
The script reset the caller's Python dependency path and did not connect
the fresh shared SDK or quality probe. The corrected command preserves the
isolated dependency path, binds all probes, and fails if any required test
skips. CUDA simulation here exercises software parity only.

Corrected standard command `bash Scripts/run-checks.sh` exited 0:

```text
Stage naming matches: 0
100% tests passed out of 41
Executed 154 tests, with 0 failures (0 unexpected)
Ran 398 tests in 112.314s
OK
```

The generated session audit reported zero errors. Hosted exact-commit
acceptance remains a distinct gate.

The hosted developer suite first failed with `ModuleNotFoundError: No module
named 'cv2'` during the named camera-checkpoint cases. The job previously used
discovery, which could silently skip those cases while dependencies were
absent. The correction provisions real mapping and privacy packages and builds
the shared SDK for typed-client assertions. Required named and full suites
now fail on any skipped case; software CUDA parity is explicitly configured.

The corrected hosted commands were run locally with the real dependency set,
the built shared SDK and an explicitly labeled CUDA software simulator:

```text
developer: Ran 100 tests in 51.555s; OK
spatial: Ran 61 tests in 16.517s; OK
integration: Ran 15 tests in 0.400s; OK
```

No cases skipped. The hosted run on the exact repaired commit remains required.

## Device acquisition and kernel boundary evidence

Source commit: `b5fe6d0d85589e9af94f0304c52ce4310ed8cdf8`.
The checkout prepared fresh Python dependencies, a clean native build, and
a separate Swift module cache. The clean standard command before the
endurance writer addition and the combined follow-up returned:

```text
Stage naming matches: 0
100% tests passed out of 41
Ran 410 tests in 115.030s
OK
Ran 411 tests in 105.772s
OK
Executed 158 tests, with 0 failures (0 unexpected)
Ran 6 tests in 22.688s
OK
Ran 1 test in 2.686s
OK
{"passed": 50, "failed": 0}
```

The phone capture clock used a native recording fixture and production proof
bridge; the jittered calibrated example yielded five metric poses. The
DJI compressed callback carries feed and data; decoder presentation time
and callback arrival were inspected and lack independently measured exposure
semantics. A separate externally calibrated exposure recorder can supply
the explicit proof consumed by the worker. Actual corresponding DJI sensor
samples and clock controls are required for a physical result.

The Apple collector and negative cases passed five focused tests. On the
Linux cloud, the native sampler and Python thermal and packaging commands
exited 2 before creating files. A Mac with real profiler, thermal, and power
records is required for that physical gate.

For the budget, the real process address-space refusal, shared consumer
reservations and verified kernel-domain refusal exercised separate boundaries.
The optional hosted pressure job requires a genuine delegated Linux memory
controller, zero swap and actual kernel OOM counters. Related focused
tests returned `Ran 5 tests in 0.108s; OK`; the cloud kernel lacked the
controller mount and refused before any privileged operation. Physical device
caps require independent driver authority and cannot be derived from host
limits or reported occupancy.

The iPhone endurance recorder tests verified durable counting, trace binding,
and rejection of fabricated or simulator-tagged records. No physical trace
has been supplied. Collect the physical trace and run the documented
single-result gate on the connected device evidence.

The hosted Linux memory test ran on the exact source and reported:

```json
{"result":"verified-kernel-oom","cap_bytes":268435456,"max_delta":25,"oom_delta":1,"oom_kill_delta":2}
```

The separate witness remained live. This proves the measured Linux process
group limit. The Apple runner also compiled the native thermal sampler.
Neither result supplies a physical accelerator placement or a VRAM
allocator-pressure result.

## Verified kernel memory admission and independent recorded replay

Source commit: `551c9eb0ed8ec31d537d983b3bcf739a4b48a52b`.
The strict combined software gate finished with no skips:

```text
Ran 415 tests in 93.164s
OK
```

The NVIDIA authority tests require consistent kernel membership, effective
region caps, NVML device identity, and a pinned real CUDA context. The host
without NVIDIA authority and the simulator reject before CUDA allocation.
The real allocator pressure and independent device results remain externally
verified gates.

Official ETH Research Collection EuRoC data
([record](https://www.research-collection.ethz.ch/handle/20.500.11850/690084)):
the exact original archive member matched CRC32 `1abe6a0d` and SHA-256
`a920fe5b5e69a6ad19b32f1cfaf90ac2f59d45dfd1ca18cc9722e07684ba45fa`.
The three recorded short windows passed the 0.03 m RMSE gate. The sparse
worker check with independent trajectory ground truth ran:

```sh
python Scripts/qualification-euroc.py VERIFIED_INPUT 471 --frames 61 --stereo sparse --worker --max-rmse-m .08 --max-service-ms 250
```

```json
{"passed":true,"count":60,"total":60,"world_error_m":0.06705476230154801,"rmse_limit_m":0.08,"max_service_ms":145.7541569998284,"service_limit_ms":250.0}
```

This exercises actual archived images, synchronized IMU input, and independent
ground truth. It establishes neither target-device capture timing nor a
physical reconnection result.

## Linux distribution baseline

Exact downloaded archive and library hashes from the previous Linux package
matched. Rebuilding an old-header consumer and loading that downloaded SDK
on Debian glibc 2.41 then failed:

```text
/lib/x86_64-linux-gnu/libm.so.6: version GLIBC_2.43 not found
```

Ubuntu 22.04 and GCC 11 are now fixed for Linux release builds and the
published-binary verification leg. The binary gate reads actual ELF required
symbol versions before loading and rejects requirements above glibc 2.35,
GLIBCXX 3.4.29 and CXXABI 1.3.13. On the previous downloaded library:

```text
Downloaded pre-repair artifact rejected before load:
Linux SDK requires symbols above the supported runtime baseline:
GLIBCXX_3.4.30, GLIBC_2.38, GLIBC_2.43
```

A test compiles real ELF consumers with excessive C runtime, C++ standard
library and C++ ABI version dependencies and checks refusal. Focused SDK
release tests returned `Ran 11 tests in 0.787s` and `OK`. The older-runtime
package and downloaded-library check must be rerun before publication.

The corrected release candidate completed the strict full Python runner:

```text
Ran 416 tests in 95.861s
OK
```

Zero skips. Its exact hosted packages and independent download execution
must replace the pre-repair Linux artifacts before publication.

Ubuntu 22.04 reported `glibc 2.35` with GCC 11.4.0 but its first packaging
pass rejected the old library with:

```text
SDK release gate: Linux SDK requires symbols above the supported runtime baseline: GLIBCXX_3.4.30
```

The corrected shared C ABI embeds the matching GCC C++ runtime, hides
internal symbols, retains the shared unwinder and does not raise any
supported ELF version ceiling. The Linux package carries the unmodified
upstream GCC runtime license texts and toolchain notices. The checker
independently refuses external libstdc++ linkage and non-C ABI exports.

```text
Ran 13 tests in 0.911s
OK
```

These include actual ELF objects with excessive dependencies, an otherwise
allowed version with unwanted external runtime linkage, and GNU export
isolation. Current and historical libraries remained compatible with one
compiled old-header C client in the separate Linux LINK/ABI test. The final
hosted archive and public-download gates remain separate.

Independent Ubuntu 22.04/GCC 11.4/glibc 2.35 builds reproduced the dynamic
failure and verified the static-runtime correction with the real legacy
and current SDK source trees. Both passed the unchanged ELF version floor;
neither requires dynamic GLIBCXX or CXXABI symbols. The shared system
unwinder remains linked. Comparing the public C export sets found exactly
136 legacy and 138 current symbols with no removed or added exports
relative to their corresponding original builds, and no exported C++
templates. The same old-header client and real Python ABI probes passed
against freshly extracted local release-shaped archives. These are
unpublished verification artifacts.

The fully integrated strict software command returned:

```text
Ran 418 tests in 97.759s
OK
```

No modules or cases were skipped.

## Cross-distribution verification and hosted shell recovery

The exact Ubuntu 22.04 package run produced both release inputs using the
fixed ELF floor and static C++ runtime. Their actual downloaded ZIP and
native-library hashes were reverified. With those downloaded old headers,
the same legacy C client compiled independently on Debian glibc 2.41 and ran:

\`\`\`text
legacy-sdk-client: ABI 1.4 passed
legacy-sdk-client: ABI 1.6 passed
\`\`\`

The macOS packaging job had terminated before artifact construction with
\`sdk_link_args[@]: unbound variable\`. Its shell's nounset handling rejects
empty arrays. The corrected workflow uses positional linker arguments:
one argument on Linux and zero on Windows/macOS. Strict shell mode and the
runtime, hashes and compatibility checks are unchanged.

The portable shell check and SDK gates returned `Ran 14 tests` and `OK`.
The corrected candidate ran the complete fail-on-skip software suite:

```text
Ran 419 tests in 101.038s
OK
```

The exact macOS runner must finish the complete package step on this revision.

## Formal release request and scheduled resource admission

Packaging source: `619408ec8e1626d1a4688aebbdb0f594cdab2e02`.
The exact three-platform package jobs succeeded, including the macOS
retry after the original queued job was cancelled without steps. The same
old-header client executed against both package generations on all platforms.
Foundation passed all 16 jobs; the exact iPhone simulator logged
`Executed 19 tests, with 0 failures (0 unexpected)` and
`** TEST SUCCEEDED **`; the DJI-linked application compilation passed.
See [packaging](https://github.com/hwspen7/AeroSpatial/actions/runs/50391372441)
and [simulator output](https://github.com/hwspen7/AeroSpatial/actions/runs/50391372477/job/155469940249).

The [controlled publication run](https://github.com/hwspen7/AeroSpatial/actions/runs/50394295329)
for `12d71dc721219b1c9e681922388938b6138feeaf` passed read-only preflight and
revalidated the packages in the publishing job. The publishing job returned:

```text
SDK publication gate: GitHub API POST failed with HTTP 403
```

Both target SDK tag refs were absent after the denied call; the post-publication
download matrix did not run. The tag write is required before either a formal
release or a prerelease. A repository principal authorized to create the exact
tags and releases is required. Do not create substitute tags to evade policy.

A clean checkout of the packaging source, with newly installed dependencies
and the signed Swift release, ran `bash Scripts/run-checks.sh`:

```text
Stage naming matches: 0
100% tests passed out of 41
runtime soak passed: 3 x 25000 iterations
Executed 158 tests, with 0 failures (0 unexpected)
Ran 419 tests in 93.772s
OK
```

Both installed consumers also passed from a freshly relocated installation
through `ctest --test-dir build-consumer --output-on-failure --no-tests=error`;
they are distinct from in-tree graph and timing tests. The exact clean-browser
commands completed their graph and map flows and logged six live Studio cases
plus one device-ingress browser case with no failures. An extra invocation of
the strict Python wrapper without the documented `PYTHONPATH=.` returned
three child script import failures; the native/Swift/strict-standard result
above was produced with the standard script's exported path.

The scheduled ONNX tests first reported
`TypeError: ScheduledONNXRunner.__init__() got an unexpected keyword argument 'resource_budget'`.
The scheduler used private per-operation hints and the evidence indexer
did not pass one budget to real decoding, inference and indexing. The
production pipeline now uses one shared host budget and commits all observation
rows together. Lease release, an actual MJPEG decoder, actual ONNX CPU output,
a real late SQLite conflict and unverified device refusal are covered.

```text
PYTHONPATH=. python -m unittest ToolkitTests.Integration.test_accelerator_scheduler ToolkitTests.Integration.test_video_evidence ToolkitTests.Integration.test_onnx_inference ToolkitTests.Storage.test_unified_resource_budget -v
Ran 24 tests in 1.321s
OK
PYTHONPATH=. python Scripts/Validation/run-regression-suite.py all
Ran 422 tests in 96.850s
OK
```

The NVIDIA scheduler requires the physical device and kernel authority under
shared admission, and refuses a shared NPU request without equivalent device
memory authority. Physical accelerator allocation and placement are separate
from this software evidence. Re-run hosted verification for this exact commit
before changing the candidate's acceptance states.

## Clean qualification of the shared-resource candidate

Qualified source: `d109d32f8bec3a8ffc096c970014e0dc60b63198`.
This evidence update changes no executable source. The candidate was cloned
from the development branch and verified detached, with fresh build
directories, Python virtual environment and cache directories.

```text
bash Scripts/run-checks.sh
Stage naming matches: 0
100% tests passed out of 41
Executed 158 tests, with 0 failures (0 unexpected)
Ran 422 tests in 80.110s
OK

PYTHONPATH=. python Scripts/Validation/run-regression-suite.py all
Ran 422 tests in 82.593s
OK

ctest --test-dir consumer --output-on-failure --no-tests=error
1/2 Test #1: installed_engine ................. Passed
2/2 Test #2: installed_graph_c ................ Passed
100% tests passed out of 2
```

Both strict runs executed with zero skipped tests. The consumer build used a
relocated install tree so the two external tests exercised installed headers
and library. The browser commands `python Studio/check.py` and
`python Studio/graph_check.py` exited zero; `python Studio/live_check.py`
and `python Studio/device_live_check.py` reported six and one passing cases.

| Named software gate | Command output |
|---|---|
| Session retention and recovery | `Ran 38 tests in 41.681s`; `OK`. |
| Production capture synchronization | `Ran 4 tests in 3.559s`; `OK`; native timing and relocated engine passed. |
| Typed graph SDK and authoring | `Ran 11 tests in 0.656s`; `OK`; native graph and relocated C graph passed. |
| Unified resource admission fixture and host pressure | `Ran 21 tests in 2.736s`; `OK`. |
| Scheduling and evidence, existing software paths | `Ran 20 tests in 1.945s`; `OK`. |
| Online relocalization and map merging | `Ran 28 tests in 3.737s`; `OK`. |
| Installed SDK, pre-publication | `Ran 13 tests in 0.643s`; `OK`. |
| Studio trajectory and device-format ingress | `Ran 10 tests in 1.172s`; `OK`. |
| Device fixture and gate interface | `Ran 26 tests in 1.103s`; `OK`. |

An independent loop exercised 100 real MJPEG decode admissions, with two
competing scheduled ONNX CPU jobs each round. All 200 competing jobs were
refused, all 200 retries after decoder closure matched the actual inference
digest, and the final reservation was `[0, 0]`. No hardware result was
derived from these cases. All six CLI wrappers returned exactly stdout
`0` and exit `1` for empty evidence.

[Foundation](https://github.com/hwspen7/AeroSpatial/actions/runs/50394636564)
completed 16/16 jobs. The [iPhone simulator](https://github.com/hwspen7/AeroSpatial/actions/runs/50394636515/job/155481327846)
reported `Executed 19 tests, with 0 failures (0 unexpected)` and
`** TEST SUCCEEDED **`. The [DJI-linked application](https://github.com/hwspen7/AeroSpatial/actions/runs/50394636551)
compiled. The [Linux, Windows and macOS SDK package jobs](https://github.com/hwspen7/AeroSpatial/actions/runs/50394636735)
passed the old client against both packaged ABIs; neither public release tag
exists and the publication failure documented above remains unresolved.

The scheduling timeout path currently checks the deadline before and after
native work. A native call that never returns can therefore occupy its worker
and reservation despite an elapsed deadline. Closing this distinct code gate
requires a contained worker with verified termination/reap and no stale result
or automatic replay, tested against an actual stopped process.

## Native inference deadline supervision

The in-process scheduler could reject a returned late result, but had no
way to terminate a native call that failed to return. The containment
and binary exchange tests initially failed to import the missing worker.
The production scheduler now starts a contained process behind a request
barrier. The parent retains admitted resources through verified teardown,
requires the child's scoped authority to match, and publishes only a
generation-matched, bounded, digest-verified result within the deadline.
It does not rerun a timed-out task on another provider.

A real Linux test observed the actual scheduled worker, stopped it with
the OS signal, verified expiry, process termination and reap without
publication, then ran a genuine ONNX inference through the same scheduler
and checked that reservations returned to zero. This proves the stopped
process was removed; it does not identify the exact instruction stopped.

```text
PYTHONPATH=. python -m unittest ToolkitTests.Integration.test_accelerator_scheduler ToolkitTests.Runtime.test_contained_inference_worker ToolkitTests.Storage.test_unified_resource_budget ToolkitTests.Storage.test_geometry_dispatch -v
Ran 33 tests in 11.445s
OK

PYTHONPATH=. python Scripts/Validation/run-regression-suite.py all
Ran 431 tests in 90.349s
OK

PYTHONPATH=. python -m unittest ToolkitTests.Runtime.test_contained_inference_worker ToolkitTests.Integration.test_accelerator_scheduler -v
Ran 18 tests in 7.083s
OK
```

The full and focused suites had no skipped cases. The final focused run
also covers preservation of writable result arrays. The exact hosted
Linux/macOS/Windows containment step and complete clean gates must pass
before changing the accelerator scheduling state. No physical driver
termination or return-to-service result is claimed.

## Exact qualification of contained inference

Tested source: `33c3896577fc5983a6660a63bbd92c73cfa73182`. This
evidence-only update changes no executable source. The detached clone
used fresh build directories, a Python environment and clean caches.

```text
bash Scripts/run-checks.sh
Stage naming matches: 0
100% tests passed out of 41
Executed 158 tests, with 0 failures (0 unexpected)
Ran 431 tests in 97.007s
OK

PYTHONPATH=. python Scripts/Validation/run-regression-suite.py all
Ran 431 tests in 93.056s
OK

ctest --test-dir consumer --output-on-failure --no-tests=error
100% tests passed out of 2
```

Both strict Python runs had zero skips. Chromium map and graph commands
exited zero; all six live Studio cases and one device-ingress browser case
passed. Named retention, production synchronization, graph, resource,
scheduling, online map merge, installed SDK, Studio and device interface
suites returned `OK` with 38, 4, 11, 21, 21, 28, 13, 10 and 26 cases.
The installed engine and C graph used the separate relocated SDK consumer
directory reported above.

[Foundation CI](https://github.com/hwspen7/AeroSpatial/actions/runs/50396965956)
completed 16/16 jobs. The containment step reported `OK` with
`Ran 18 tests in 5.057s` on [Linux](https://github.com/hwspen7/AeroSpatial/actions/runs/50396965956/job/155489336232),
`Ran 18 tests in 6.439s` on [Windows](https://github.com/hwspen7/AeroSpatial/actions/runs/50396965956/job/155489336574),
and `Ran 18 tests in 8.032s` on [macOS](https://github.com/hwspen7/AeroSpatial/actions/runs/50396965956/job/155489336323).
The [iPhone simulator](https://github.com/hwspen7/AeroSpatial/actions/runs/50396965889/job/155489335163)
reported `Executed 19 tests, with 0 failures (0 unexpected)` and
`** TEST SUCCEEDED **`.

Ten independent repeats of actual stalled inference termination plus
real ONNX retry completed in 18.022 seconds with no failures. The
Linux process open-descriptor count stayed `4 -> 4`. A real CPU ONNX
worker in a disposable process also inherited a 1610612736-byte
`RLIMIT_AS`; a request falsely declaring the limit one MiB lower
was refused. The valid run returned the expected numeric output and
reservation counters `[0, 0]`.

The published SDK download matrix remains blocked at tag authorization.
A physical NPU allocator cap remains unverified. The upstream
[Qualcomm provider options](https://github.com/onnxruntime/onnxruntime-qnn/blob/main/docs/execution_providers/QNN-ExecutionProvider.md)
document VTCM sizing and I/O estimation for placement; these settings
are not treated as total device allocation authority. Physical
qualification still requires independent target-device measurements.

[DJI integration](https://github.com/hwspen7/AeroSpatial/actions/runs/50396965864/job/155497956615)
compiled the actual DJI-linked iOS application and reported
`** BUILD SUCCEEDED **`. The original DJI job and original macOS package
job were cancelled before any step executed; each was individually rerun.
The [SDK package run](https://github.com/hwspen7/AeroSpatial/actions/runs/50396965914)
completed Linux, Windows and macOS, with the real old-header consumer
passing both ABI generations on all three. These are unpublished
artifacts; the prior publication gate returned `HTTP 403` when creating
tags, and no release-based download test was recorded.

## Passive device handoff and prerelease audit

Exact software source: `fff7eb636d6a4652d22a434296c97e93b0027451`.
The source checkout used a new Python environment, build directory and cache
directories and finished with no untracked or modified source. This report
only changes evidence documents.

```text
bash Scripts/run-checks.sh
100% tests passed out of 41
Executed 158 tests, with 0 failures (0 unexpected)
Ran 461 tests in 100.896s
OK

PYTHONPATH=. python Scripts/Validation/run-regression-suite.py all
Ran 461 tests in 97.182s
OK

python -m unittest discover -s ToolkitTests/Devices -v
Ran 21 tests in 6.548s
OK

ctest --test-dir consumer --output-on-failure --no-tests=error
100% tests passed out of 2
```

The independent named reruns returned `OK`: session retention 38, production
sync 4, graph 11, resources 26, accelerator 22, online merge 28, SDK software
24, Studio 10, device validator fixtures 26. The exact native timing and graph
tests passed; the installed engine and C graph test used the separate relocated
consumer build. The map/graph Chromium commands exited zero and the live
browser commands passed six plus one tests. Naming emitted zero matches.
[Foundation CI](https://github.com/hwspen7/AeroSpatial/actions/runs/50402341703)
passed 16/16 and ran 461 Python cases without skipping. Its exact device kit
matrix ran 21/21 on [Linux](https://github.com/hwspen7/AeroSpatial/actions/runs/50402341703/job/155507744269),
[Windows](https://github.com/hwspen7/AeroSpatial/actions/runs/50402341703/job/155507744097) and
[macOS](https://github.com/hwspen7/AeroSpatial/actions/runs/50402341703/job/155507744509).
The [iPhone simulator](https://github.com/hwspen7/AeroSpatial/actions/runs/50402341540/job/155507742433)
reported `Executed 19 tests, with 0 failures (0 unexpected)` and
`** TEST SUCCEEDED **`. The [DJI app](https://github.com/hwspen7/AeroSpatial/actions/runs/50402341568)
compiled. The [SDK input build](https://github.com/hwspen7/AeroSpatial/actions/runs/50402341735)
qualified both released-format ABI sets against the old-header client on
Linux, Windows and macOS. All three outer archives and the twelve selected
asset hashes were independently checked after download.

### Installed device kit evidence

[Physical acceptance runbook](Docs/DeviceAcceptance/physical-acceptance-runbook.md)
contains the six passive configurations, prerequisites, time estimates,
exact commands and numerical rationale. Build/install the Python wheel into an
independent path and invoke its `aerospatial-device-kit` executable. Each
fully populated numerical software fixture exercised `session`, `selfcheck`,
`capture`, `gate`, `diagnose` and `bundle`; the raw bundles contained the
original bytes, explicit device fixture information, environment check and
saved numerical result. All six produced this tuple:

```text
session: stdout 0 / exit 1, complete mathematical fixture parsed
selfcheck: exit 0
capture: exit 0
gate: stdout 0 / exit 1
diagnose: result 0 / exit 1
bundle: exit 0
empty input: stdout 0 / exit 1
```

The real Ed25519 verification tests refused a forged witness, recomputed hashes
of modified files, altered candidate/source or capture identifiers, duplicate
fields, simulated origin and an unpinned key. The iPhone package verifies
original raw fragments byte-for-byte across measured clock anchors and
independent relaunch boundaries; the one-hour split software fixture exercised
62 samples and 720 observed records and remained physical 0.
`aerospatial-device-kit observe-npu --maximum-bytes 67108864 --output npu.json`
returned exit 2 with `allocation_authority:false`,
`effective_device_limit_bytes:null` and `provider_loaded:false` on this host.
The isolated NVIDIA pressure command likewise returned exit 2,
`accepted:false`, `physical_trial:false`, empty samples and
`current worker is not in the required real mounted cgroup`. It performed
no GPU allocation on this unsupported host. No actual device acceptance
was measured.

### SDK permissions and repeatable public verification

The [evidence log](Docs/Reports/SDK_PUBLICATION_EVIDENCE.md) records all three
routes and the exact negative resume test. SDK state is 0 until the public
artifacts pass the real legacy-client matrix. To close it, an authorized
repository principal must publish the verified prerelease pair described there.

1. **Normal reference and Actions settings route:** Built-in token
   `Contents: write`; the actual
   [original job](https://github.com/hwspen7/AeroSpatial/actions/runs/50394295329/job/155480317568)
   invoked `python Scripts/Validation/publish-sdk-release.py publish`.
   `POST /git/refs` returned HTTP 403 and process exit 1. That earlier client
   did not retain the response body. Authenticated
   `GET /actions/permissions/workflow` returned HTTP 403 with
   `{"message":"Resource not accessible by integration","status":"403"}`
   and advertised `administration=read`; no unobserved setting was assumed.
2. **Alternate normal draft route:** Exact
   [alternate job](https://github.com/hwspen7/AeroSpatial/actions/runs/50403169663/job/155510902219)
   invoked the same command using the draft-prerelease request.
   `POST /releases` exited 1 with HTTP 403, body
   `{"message":"Resource not accessible by integration","status":"403"}`
   and `X-Accepted-GitHub-Permissions: contents=write; contents=write,workflows=write`.
   The legacy target's workflow tree differs from the repository default in
   `core-tests.yml`, `sdk-publication.yml`, and `sdk-release-assets.yml`;
   the current binary source has no workflow-tree difference. GitHub's
   [release endpoint documentation](https://docs.github.com/en/rest/releases/releases#create-a-release)
   explains the extra Workflows permission for that target. The actual
   authorization failure is recorded without assigning an unobserved rule.
3. **Rules and protections inspection:** Authenticated
   `GET /rulesets?targets=branch%2Ctag%2Cpush&includes_parents=true&per_page=100`
   returned HTTP 200 with `[]`. The exact
   `GET /branches/refactor%2Forganized-source-layout/protection` returned
   HTTP 403 with `{"message":"Resource not accessible by integration","status":"403"}`
   and `administration=read`. No rule name was visible; denied reads are
   not evidence that branch or tag policy is absent.

**Owner action:** In GitHub Releases, publish the two prerelease tags at the
precise commits and attach each supplied set of six exact files. Use
`native-sdk-1.4.0` at `a0929f934da5e2a516437254f87556d68eeb62e2` and
`native-sdk-1.6.0` at `fff7eb636d6a4652d22a434296c97e93b0027451`.
The verified individual files are in the job artifacts linked above.

**Resume command (verified to refuse missing releases):**

```sh
curl -fsS -o /dev/null https://api.github.com/repos/hwspen7/AeroSpatial/releases/tags/native-sdk-1.4.0 && curl -fsS -o /dev/null https://api.github.com/repos/hwspen7/AeroSpatial/releases/tags/native-sdk-1.6.0 && gh workflow run sdk-publication.yml --repo hwspen7/AeroSpatial --ref refactor/organized-source-layout -f request_sha=2eb8c65a8afca9bfea921c50d32e50e07893dd92
```

Actual execution returned `curl: (22) The requested URL returned error: 404`,
exit 22, before dispatch. Separate requests returned HTTP 404 with
`{"message":"Not Found","status":"404"}` for both tags. The authorization
failure was not bypassed; publication and public binary qualification
remain unverified.

## Audit repair evidence

| Audit item | State | Evidence |
| --- | --- | --- |
| Required focused suites reject missing coverage | 1 | The exact clean `audit-gate focused-test-enforcement` run passed 3/3, including required nonzero exits for a missing SDK and missing module. |
| Retired map source refresh isolation | 1 | Exact clean map regression: 37/37. Includes preview and apply denial of retired sources, merge races, reopened catalog integrity, and an unaffected lookup. |
| Clock domain parity across observation encodings | 1 | Exact clean `swift test --filter CompactHeadTests`: 2/2; live and simulated clocks preserve parity across both encodings, and an attempted switch on the same bus is refused. |
| Studio session rotation | 1 | Exact clean `audit-gate studio-session-rotation`: 5/5 including 515 consecutive rotations and rejected stale or invalid enrollment. |
| Exact project notice in distributed SDK | 1 | Exact three-platform package workflow passed, and independent `audit-gate sdk-license-notice` verified all six archives against the respective source blobs. Pins below; not a publication or signature result. |
| macOS SDK deployment minimum | 0 | Exact hosted packaging printed `minos 13.0` for both dylibs and ran both native clients on a newer host. No actual macOS 13.0 arm64 runtime was available. |

The clean run at `f75cc53` exposed a clock test fixture error: the same native bus topic cannot change its clock domain after publishing live observations. The original run counted 3 XCTest assertions. The corrected test uses independent topic lifetimes for JSON/compact parity and asserts both encodings reject a midstream domain switch. The corrected focused Swift run passed 2/2. The public SDK resume guard returned HTTP 404 and curl exit 22; shell tracing stopped before workflow dispatch.

| Independent host clock domains | 1 | Exact clean `audit-gate host-clock-domains`: 4/4, including independent custom clocks, rejection and unchanged legacy contracts. |

### Original SDK notices: archive verification

On the hosted SDK asset run [50407432828](https://github.com/hwspen7/AeroSpatial/actions/runs/50407432828), fetched the three exact hosted ZIPs, then checked their GitHub SHA-256 digests before reading only their named SDK members. Ran `audit-gate sdk-license-notice EVIDENCE --legacy-revision LEGACY --current-revision CANDIDATE` on those real archives. Output: `status=passed verified=6`; every LICENSE SHA-256 was `10ad39b647773a2a0710b1b40ba99ce8c57a02d41e243c3337134307d13e7245`. Release verifier unit suite: 12 tests, OK. This historical artifact run does not finalize the new clean candidate.

### Minimum macOS runtime evidence

1. The two original candidate dylibs declared 26.0.0 and were rejected by the manifest verifier. The replacement macOS job [155525088691](https://github.com/hwspen7/AeroSpatial/actions/runs/50407432828/job/155525088691) printed `minos 13.0` for both fresh archives and ran both legacy ABI probes successfully on its available newer host.
2. The real `audit-gate minimum-macos-loader old new client --old old a b 4 --new new c d 6` invocation from the Linux cloud exited 1 with `Minimum macOS runtime verification requires a real macOS 13.0 arm64 host`. The gate compares the actual host product version and runs both native libraries from the pinned assets.
3. Checked the [GitHub hosted macOS image retirement notice](https://github.com/actions/runner-images/issues/13046): the macOS 13 arm64 lane is retired. No enrolled 13.0 arm64 session or permitted virtual guest is available to this workspace.

The binary floor is fixed and verified in package metadata; the oldest-host runtime item remains 0 until executed.

### Installed third-party host acceptance

| Audit item | State | Evidence |
| --- | --- | --- |
| Third-party host example | 1 | Exact installed-only headless test passed in clean checkout and Foundation: two usable maps, three refused failure generations, five native releases, and a healthy reopen. |

### Cross-platform consumer diagnosis

Foundation run [50408418998](https://github.com/hwspen7/AeroSpatial/actions/runs/50408418998), Windows job 155528414829: all 42 native tests passed; the separately installed C graph consumer then returned a nonzero status with no text. Assertion diagnostics were added without changing any assertion or test inputs so the exact failing contract is visible on rebooted CI.

The diagnostic-only Windows job [155529525392](https://github.com/hwspen7/AeroSpatial/actions/runs/50408746515/job/155529525392) passed both installed consumers; the original silent assertion line was not recovered. Separately reproduced a portability failure in the previous test: on a coarse timer the trivial copy can finish within one tick and legitimately report a zero duration. The unchanged assertion failed on an independently installed validation build with coarse clock resolution. The revised consumer still requires a positive actual duration for a deterministic nontrivial reduction, verifies the exact reduction output, and requires valid bounds and a zero-breach measurement for both the copy and reduction. Real-clock and coarse-clock installed consumer loops each passed 100 repetitions; the Windows gate now repeats the installed C fixture without accepting any failures.

## First audit batch: exact candidate evidence

Candidate: [`59647d40b2b1b913ae9863c7f7f5350c78166910`](https://github.com/hwspen7/AeroSpatial/commit/59647d40b2b1b913ae9863c7f7f5350c78166910). This ledger update changes no tested code, tests, packaging workflow or publication request.

- Fresh Linux checkout and fresh caches: `bash Scripts/run-checks.sh` exited 0, native 42/42, Swift 159/159, Python 475/475 in 122.757 seconds, zero skips. Focused command set exited 0: map 37/37, native clocks 4/4, focused enforcement 3/3, Studio rotation 5/5, installed external host 1/1, and compact clock parity 2/2. Relocated Linux consumers passed 2/2 and the installed C graph ran 100 consecutive times with no failures. The descriptive-name check found zero matches.
- [Foundation CI](https://github.com/hwspen7/AeroSpatial/actions/runs/50409018990): 16/16, including [Windows relocated consumer and 100 consecutive graph repetitions](https://github.com/hwspen7/AeroSpatial/actions/runs/50409018990/job/155530452087), [macOS native compatibility](https://github.com/hwspen7/AeroSpatial/actions/runs/50409018990/job/155530452495), and [C++/Python and independent host](https://github.com/hwspen7/AeroSpatial/actions/runs/50409018990/job/155530451948) (475 Python tests; external host: two map exports, three rejected generations, five native releases).
- [iPhone simulator](https://github.com/hwspen7/AeroSpatial/actions/runs/50409018994/job/155530451087): 19 tests, zero failures, `TEST SUCCEEDED`. [DJI linked build](https://github.com/hwspen7/AeroSpatial/actions/runs/50409018961/job/155530450776): `BUILD SUCCEEDED`. Neither is physical-device evidence.
- [SDK asset jobs](https://github.com/hwspen7/AeroSpatial/actions/runs/50409019029): Linux, Windows and macOS all passed for both ABI generations. Independently checked all three downloaded GitHub ZIP digests and ran `audit-gate sdk-license-notice EVIDENCE --legacy-revision a0929f934da5e2a516437254f87556d68eeb62e2 --current-revision 59647d40b2b1b913ae9863c7f7f5350c78166910`. Exit 0, `status=passed verified=6`; all embedded LICENSE files matched source SHA-256 `10ad39b647773a2a0710b1b40ba99ce8c57a02d41e243c3337134307d13e7245`.

| Package | Generation | Archive SHA-256 | Manifest SHA-256 |
| --- | --- | --- | --- |
| sdk-darwin-arm64 | Legacy | `7e008dc07665e3004a513185a40432c7a7e8c68b0a45ad4287708d9cd761d8d7` | `73034b7a80a7a4c4c45d9046921c29a41e37fdf0db04166f121272d44347912d` |
| sdk-linux-x86_64 | Legacy | `8de4d492b57bd130a64e2089b43fdc6fe3d3be67b61b9bdeb1c8d2f646981f72` | `6a856f0a31d2b36f9769c9501e7320cd6f2ef47f01ae298ae0dae173c034879f` |
| sdk-windows-x86_64 | Legacy | `0fb288fe4e240e0ce7d2da46c3bab9123a1231feb74e70a09bf1e65b3fc498cd` | `e9c3e980089c9a49e704906bb3b58eca199807167a27dd9e306741f38884a2f9` |
| sdk-darwin-arm64 | Candidate | `a5044ffb223976283d5cfdd87eaf422dd4f2833a25ab53e6c088710297fd854e` | `fc055588c04bc75b7f0e63b7e592bc1a9bc9d9695c1f2db523c360e2b54e08aa` |
| sdk-linux-x86_64 | Candidate | `f78a5bfbe3942029789c67f2aa8ffc97300d20348a297779b088820e1eadca87` | `123ca9e31b829c3abd3636aa72af2289b6876bc6c3dfe4ae07674d85acbe1699` |
| sdk-windows-x86_64 | Candidate | `8c2703e9c20150e4a9cff267cdd69b7938c3505849b45c3e9bd9e77966b628cf` | `a828e021a9b9ea65bc3781b303f3879a9db17ce612cb7507812759900059826f` |

| External acceptance | State | Remaining evidence |
| --- | --- | --- |
| Oldest macOS runtime | 0 | [Both exact packages](https://github.com/hwspen7/AeroSpatial/actions/runs/50409019029/job/155530451858) printed `minos 13.0`; run `audit-gate minimum-macos-loader` on actual macOS 13.0 arm64 for native runtime evidence. |
| Public SDK availability | 0 | Both public release lookups returned 404; the resume guard exited 22 without dispatch. Owner-only release; do not publish the older pre-audit attachment. These archive pins are for validation, not authorization to publish or a signature check. |

## Approved macOS scope change

The previous 13.0 qualification record remains historical. The approved desktop scope is now macOS Golden Gate 27 on Apple silicon, with a 27.0 deployment floor; the current stable patch is 27.3 per [Apple](https://support.apple.com/en-us/100100). SDK runtime evidence for the previous contract is not carried forward. This change does not authorize publication or an update to the connected Mac.

| Audit item | State | Evidence |
| --- | --- | --- |
| macOS Golden Gate SDK floor | 0 | Deployment set to 27.0; older, newer and wrong-architecture binary metadata are rejected. Both exact generations must pass the native arm64 27.0.x package gate. The official current stable patch 27.3 requires separate native evidence. No package publication authorized. |

## Desktop SDK deployment evidence

The exact macOS scope-change commit `45f7143797cb036bd235e3ae17aad4eea0158cad`
passed [Foundation CI](https://github.com/hwspen7/AeroSpatial/actions/runs/50414398133)
(16/16), [the iPhone simulator application integration step](https://github.com/hwspen7/AeroSpatial/actions/runs/50414398005),
and [the three platform SDK packaging jobs](https://github.com/hwspen7/AeroSpatial/actions/runs/50414397991).
Independently downloaded and matched all three GitHub ZIP SHA-256 digests.
The actual archiving evidence contains `os_release=27.0.1`, `os_build=26A434`,
`architecture=arm64`, `passed=true` for both SDK generations. The exact
27.3 runtime has no recorded run. iPhone deployment policy did not change.

## SDK distribution acceptance

- On exact retained artifacts from the deployment candidate, the new
  `audit-gate supported-targets` returned exit 0, `status=passed`,
  `verified_targets=3`, `verified_archives=6`, and
  `other_targets=unsupported`. After the SDK rebuild, rerun it with the
  freshly pinned archives and exact hosted logs.
- Real Linux upgrade and rollback exercised both previously pinned archives:
  selected legacy digest `8b9a1fe76fefb18170071878ad16446354e2e588991374e0cd40766cabf5d748`,
  rejected a corrupt upgrade with the legacy loader still running, selected
  current digest `c7dabcab0aa51247643a398880bb6ec068eb37c0091471f7e565b37330fd9202`,
  restored and loaded the legacy digest, and removed two managed generations.
  Third-party user data stayed byte-identical
  (`e1f990806c196a806f8c9ab70ba760cda9d0491e572b5f2ee249adfdbfe46dce`).
- The release tooling ran under real CPython 3.10.22 and 3.11.18; 28 focused
  tests passed on each. The former failure on 3.10 was an
  `AttributeError` for `hashlib.file_digest`; the corrected paths stream SHA-256.
  Both release entry points on CPython 3.9.25 rejected the interpreter with exit 2.
- Exact Linux ELF export cases matched 136 legacy and 142 current approved C
  symbols, and the native old-header client ran on both. The historical
  pre-fix Windows DLLs were rejected for importing MSVC runtime dependencies.
- Anonymous GitHub release API lookups yielded `HTTP 404` with
  `{"message":"Not Found","status":"404"}` for both tags. Actual
  `python Scripts/Distribution/resume-sdk-public-matrix.py target-support-receipt.json`
  (using the retained exact support receipt) exited 22 and printed
  `public release is absent: hwspen7/AeroSpatial/native-sdk-1.4.0 (HTTP 404); no matrix dispatched`.
  Release ownership stays with the repository owner.

### Exact hosted rejection and correction

[SDK asset run 50416197211](https://github.com/hwspen7/AeroSpatial/actions/runs/50416197211)
correctly rejected the candidate. GitHub's macOS and Windows tool caches
selected Python 3.10.11, which raised `TypeError: TarFile.extractall() got an unexpected keyword argument 'filter'`.
Linux proceeded with its patched interpreter and reproduced a provenance
`JSONDecodeError` from trying to process the unrelated TOML authors table
as a dependency array. The provenance snapshot also rejected duplicate
workflow records created before the merge index was resolved. These were
corrected by using maintained 3.11 on build hosts, retaining the separate
Linux system-floor run, parsing only recognized dependency arrays, and
rebuilding the workflow source snapshot from the resolved index. The
parsed-input focused suite ran 7/7 on CPython 3.10.22 and again on 3.12.
No extraction checks were relaxed.

### Native packaging diagnosis

In [SDK asset run 50416533376](https://github.com/hwspen7/AeroSpatial/actions/runs/50416533376),
Linux passed both archive builds, named export and lifecycle gates, and the
CPython 3.10.12 floor. The macOS receipt passed the native exports and C,
Swift, Python and old-header loads on 27.0.1. The lifecycle gate then
returned `wrong independent runtime or data changed`, because its root
compared an aliased `/var` path against the returned canonical
`/private/var` library path. Using both exact Linux release archives with
a symlinked temporary parent reproduced exit 1. Canonicalizing the
lifecycle test sandbox preserved all containment checks and returned exit 0,
`passed=true`, `removed_generations=2`, and unchanged external data
SHA-256 `e1f990806c196a806f8c9ab70ba760cda9d0491e572b5f2ee249adfdbfe46dce`.

[Windows job 155556851724](https://github.com/hwspen7/AeroSpatial/actions/runs/50416825217/job/155556851724)
built the first real DLL and rejected the provenance spelling
`KERNEL32.dll`. The PE loader resolves DLL names without case sensitivity;
the provenance reader now normalizes only Windows inputs, retains the
closed dependency rules, and rejects ambiguous or duplicate identities.
The focused mixed-case test reproduced the exact failure before the fix
and passed with all eight surrounding focused tests after it.

## Exact distribution candidate evidence

Source commit `ce0128b7d4ed734e727c49f867bfa69ee7a50cb3` on the development branch. [Foundation CI](https://github.com/hwspen7/AeroSpatial/actions/runs/50417227931) passed 16/16 (native 42/42, Swift 159/159, strict Python 509/509). [iPhone simulator](https://github.com/hwspen7/AeroSpatial/actions/runs/50417227998/job/155558250564) executed 19/19 integration tests with zero failures. [DJI SDK compile](https://github.com/hwspen7/AeroSpatial/actions/runs/50417227940) passed; no physical device result is implied.

All three package jobs in [run 50417228079](https://github.com/hwspen7/AeroSpatial/actions/runs/50417228079) and the [cross-target evidence gate](https://github.com/hwspen7/AeroSpatial/actions/runs/50417228079/job/155559425136) passed. All three downloaded CI ZIP SHA-256 digests matched the GitHub artifact metadata.

| Target | Generation | Manifest SHA-256 | Archive SHA-256 | Native library SHA-256 |
| --- | --- | --- | --- | --- |
| Linux x86_64 | Legacy | `ab72a4fd43c84c7429107eac7d91183ed33a6c7418515bb7be71dce7027850cf` | `f7d40e0c11415fb9c563dc7b7c40d7c1709b404e72ec1b8fed466faf755491f1` | `8b9a1fe76fefb18170071878ad16446354e2e588991374e0cd40766cabf5d748` |
| Linux x86_64 | Current | `dbe80683f585cb165f572a2f7bda91fbae2bedd008b957973f4685f5755c0eed` | `23be1c24f9aacc7f1f04d43e348ed80c5677b8e4edef40c5e36c291171f23481` | `c7dabcab0aa51247643a398880bb6ec068eb37c0091471f7e565b37330fd9202` |
| Windows x86_64 | Legacy | `6a7dd143f90d50210b7a458ace9c18a4ba15fb8f3fd2a4459bc2c9412da089b9` | `9a523326c82c137f85c6893fb090c78a302c3d06618a7ad16ac55a112137ebba` | `1e6d529d111d0431deb6440e5ad044acdab41618a92aa4d79717b58d3dd62598` |
| Windows x86_64 | Current | `19594a8438ccbd682020cf93e3d76fb9ee5bd05da313d112280b41a847245c02` | `ea61784152642e21ce3aeb540c4c3209f11633822713e6d70e97028b290a2c24` | `13fb14d345e77d9ae4790e0f4c50107de66c2f432f85ea6451eea2a086611266` |
| Darwin arm64 | Legacy | `e68346197d1e132ae6c1cbbea52d03c16c02f1275f658847c9c0db60f4844984` | `9bcbbaa280539635adea7df08b5b8a5759daffc8a6b517a2f113c7f3bacf33f4` | `c643c9d1c0c3926e1d8c9c20d833d6d5bda4bf29c55dc44877624e6cdc8f0531` |
| Darwin arm64 | Current | `45da972dde70db0d502b342501f0646237b31362a9df10d2487770edbef5d720` | `caf8d53253b93887b3141c248ee3efa5e3cb766351ec21abf74e43ac525fb6ea` | `3b9d52061b7dd690c77fad1be0761659f94476f9bdb2f3a7cbee2e6bd87fd743` |

Independent verifier output on those same artifacts:

```text
audit-gate supported-targets → exit 0; status=passed, verified_targets=3, verified_archives=6, other_targets=unsupported
audit-gate software-and-data-manifest → exit 0; status=passed, scope=exact-package-and-runtime-evidence, six archive receipts, software_count=39, external_asset_count=5
audit-gate sdk-license-notice → exit 0; status=passed, verified=6
audit-gate distributed-language-matrix → exit 0; source=local-unpublished-assets, verified_targets=3
Linux and macOS: installed C, Python, and Swift passed; Windows: installed C and Python passed; Windows Swift is unsupported.
audit-gate sdk-export-allowlist → exit 0 on each platform; matched 136 legacy and 142 current C exports; original C binary loaded both.
audit-gate clean-install-upgrade-rollback → exit 0 on each platform; rejected corrupt upgrade, loaded current ABI, restored old ABI, removed two generations; external data unchanged.
audit-gate documented-python-support → exit 0 on each platform and on Linux system CPython 3.10.12; two tests, zero failures or skips.
public matrix resume → HTTP 404; exit 22; no matrix dispatched
```

Exact MIT LICENSE SHA-256 across all six archives is `10ad39b647773a2a0710b1b40ba99ce8c57a02d41e243c3337134307d13e7245`. All three installation tests preserved the same external test data SHA-256 `e1f990806c196a806f8c9ab70ba760cda9d0491e572b5f2ee249adfdbfe46dce`. The exact macOS minimum run recorded Apple silicon, macOS 27.0.1, build 26A434.

The public prereleases require manual release by the owner. Do not publish the unsigned verification artifacts above. Use the exact signed packaging run when release is approved. See [signing instructions](Docs/ReleaseEngineering/SDK_SIGNING.md).

| Gap | State | Evidence |
| --- | --- | --- |
| Distributed language contract matrix | 0 | Three private package lanes passed, including compatible old-header clients. Both public tags returned HTTP 404; the public matrix did not dispatch. |
| Release signing and trust root | 0 | Independent GitHub/Sigstore trust root retrieved; missing bundle rejected with exit 1. Exact project signatures require the opt-in signing run. |
| Installation upgrade and rollback | 1 | All three exact archive lanes passed corruption rejection, native upgrade and rollback, external data preservation, and uninstall. |
| Clean Windows machine dependencies | 1 | [Clean Windows Server Core](https://github.com/hwspen7/AeroSpatial/actions/runs/50417228079/job/155559425094), native build 26100, loaded and executed both exact DLLs without development tools or a VC redistributable. This does not claim a physical desktop test. |
| Shared library export boundary | 1 | All three platforms matched the exact 136 legacy and 142 current public C exports and executed the old-header client against both binaries. |
| Release tooling Python floor | 1 | Exact package workflow passed archive/digest and startup tests on Linux CPython 3.10.12 and the three supported packaging environments. Older interpreters are refused before unsafe extraction. |
| Architecture support contract | 1 | Exactly three declared target pairs and six archives independently matched real native headers and load receipts, with all other pairs reported as unsupported. |
| Dependency and asset origins | 1 | Six exact binary inventories matched package payload and SHA-256; 39 software components, 12 repository assets, and five separately identified external assets. |

The independently downloaded Windows clean-run ZIP matched SHA-256
`52bb8eda6072601d625fd93aa1abf4a1afebe16a82cf245637d04974214280dc`.
Its report matched both manifest, archive, and DLL digests recorded above,
and the packaged native loader SHA-256
`5bbc1ba086e2e86c15cbd3b0cd321a604b20520a20e8b8403ec974186e16ba51`.
The actual Windows container image was Server Core `10.0.26100.34034`,
registry digest `sha256:ff9b3cd907a8ad1f2634cb194f9687eee3f78698a08c39abb66e9752876f3a95`.
The named `audit-gate clean-windows-loader` returned exit 0; both ABI
generations reported `status=passed`, `mode=no-devtools-or-vc-redist`,
and `windows_build=26100`.

## Sensor timing acceptance

Qualified source: `b5c8c38f6b6111ae10ec36fa9afe0f1e4379d8dc`.
[Foundation CI](https://github.com/hwspen7/AeroSpatial/actions/runs/50419749034)
passed 16/16 on this commit, including 44 native Release tests, 159 Swift
tests and 513 strict Python tests with no skips. [iPhone simulator integration](https://github.com/hwspen7/AeroSpatial/actions/runs/50419748865/job/155566804495)
ran 19/19 tests with zero failures. [DJI integration compile](https://github.com/hwspen7/AeroSpatial/actions/runs/50419748851)
passed without a hardware claim. Naming scan: zero matches.

| Gap | State | Commit and evidence |
| --- | --- | --- |
| Reconnect clock generation | 1 | `137917b`; original and dedicated native joins ran, incorrect generations and stale packets refused, new sequences accepted. Dedicated fixture repeated 100/100 in the unchanged combined native code. |
| Live exposure provenance | 1 | `f568600`; the admitted live path verifies proof from the enrolled source, rejects missing proof and blocks replay-to-live checkpoint changes. Replay emits explicit unverified status. Incremental suite 12/12; combined exposure gate 19/19. |
| Inertial timing proof | 1 | `1c4a99f`; both IMU gate cases passed, including wrong revision, clock, uncertainty and tampered time refused before commit. |
| Same-source sample clock parity | 1 | Prior code retained; exact clean `swift test --filter CompactHeadTests` passed 2/2 for clock domain, timestamp, quality and midstream-switch refusal. |
| Bounded out-of-order handling | 1 | Design `58d1750` in [design decisions](Docs/ReleaseEngineering/design-decisions.md) and [thresholds](Docs/ReleaseEngineering/thresholds.md) predates implementation `9cbbbdf`; the native reordering gate passed, with original strict mode retained and separate late/duplicate counters. |

Actual [hosted sensor contract output](https://github.com/hwspen7/AeroSpatial/actions/runs/50419749034/job/155566805574)
from the exact source checkout:

```text
{"contract":"reconnect-clock-generation","executed":2,"passed":true,"tests":["native_temporal_join","native_temporal_join_reconnect"]}
{"contract":"temporal-reordering","executed":1,"passed":true,"tests":["native_temporal_reordering"]}
exposure-clock-contract: expected=19 run=19 failures=0 errors=0 skipped=0 passed=true
imu-clock-contract: expected=2 run=2 failures=0 errors=0 skipped=0 passed=true
Ran 513 tests in 123.224s
Stage naming matches: 0
```

Independent simulated capture: the camera holdout residual was 80 ns.
The IMU fixture injected a fixed 20,000,000 ns bias and 20,000 ppb drift;
the combined camera/IMU time uncertainty was 100,822 ns against the
2,000,000 ns budget. Simulated pose deviation from the fixture's
0.08 m endpoint was 0.000130589 m. The worker rejected an out-of-generation
batch and accepted fresh input after reset. The receipt recorded
`hardware_attested=false`.

The first [Foundation run](https://github.com/hwspen7/AeroSpatial/actions/runs/50419391261)
returned exit 8 because the selected reconnect executable was missing
from the curated ThreadSanitizer build. The corrected
[ThreadSanitizer run](https://github.com/hwspen7/AeroSpatial/actions/runs/50419749034/job/155566805481)
built and executed all 12 selected cases, including the reconnect and
bounded reorder cases, with zero failures. Independently, the optional SDK
recheck initially failed to connect to the Windows Docker daemon before
loading the container. The three ordinary SDK package lanes passed and
the clean-environment job was retried; the prior release evidence remains
identified by its own exact source commit.

## Spatial estimation and map acceptance

Verified source revision: `504f62e28694e98b85226bc0db20ab65b17c24ad` (tree
`a48e8911a616bc08434a8805d677c339550e9965`). Clean Linux checkout with a fresh
native build and isolated dependencies; no field-hardware qualification is claimed.

| Contract | State | Decision evidence |
| --- | ---: | --- |
| Public reference cold start | 1 | `3ac594d`; 429/429 under the fixed independent optical gate, all original error limits and the loss/retry contract pass. The original EuRoC tracker now estimates 2,912/2,912, with its incomplete-reference rejection preserved. [Exact evidence](#public-optical-cold-start-closure). |
| Sensor combination contract | 1 | `06492ca`; 8/8, all six capability declarations, supported metric/relative execution, explicit unsupported/malformed rejection and installed capability query. No nonmetric meter position. |
| Tracking loss and online recovery | 1 | `596789e`; 8/8, distinct malformed data vs visual loss, no valid pose while lost, surveyed reacquisition and reopen, timeout/corrupt proof/refused SQLite write, catalog revocation, pinned metric mode and byte-compatible durable receipt data. |
| Committed map rollback | 1 | `818e5e1`; 13/13 in the original audit command and unified gate. Exact prior digest and source restored after reopen; stale receipt, downstream dependencies, concurrent locks, read-only, timeout, damaged revision, transaction refusal and process death exercised. |
| Large scene scale | 1 | `45b01a7`; synthetic and recorded RGB-D geometry each reached 16 sessions, 16,384 stored landmarks, 8,192 merged landmarks, 64 windows and 32,768 aggregate window entries. Actual recorded peak 96,817,152 bytes; merge 221.317 ms; known-transform map preservation error 1.75e-15 m. Five independent capacity refusals left catalog bytes unchanged. |
| Cross-calibration map interoperability | 1 | `caf8225`; 5/5, true production SQLite commit/reopen and scoped retrieval. 12 independent synthetic survey holdouts, max 4 mm vs 20 mm. Rejected incompatible, ambiguous, stale, corrupt, oversized and expired inputs without mutating map bytes. |

### Clean focused command output

```text
$ audit-gate sensor-mode-matrix
{"discovered": 8, "errors": 0, "expected": 8, "expected_failures": 0, "failures": 0, "passed": true, "run": 8, "skipped": 0}
$ audit-gate tracking-recovery
{"discovered": 8, "errors": 0, "expected": 8, "expected_failures": 0, "failures": 0, "passed": true, "run": 8, "skipped": 0}
$ audit-gate map-revision-rollback
{"discovered": 13, "errors": 0, "expected": 13, "expected_failures": 0, "failures": 0, "passed": true, "run": 13, "skipped": 0}
$ audit-gate cross-rig-map
{"discovered": 5, "errors": 0, "expected": 5, "expected_failures": 0, "failures": 0, "passed": true, "run": 5, "skipped": 0}
$ audit-gate sequence-truth-method
{"discovered": 6, "errors": 0, "expected": 6, "expected_failures": 0, "failures": 0, "passed": true, "run": 6, "skipped": 0}
$ python -m unittest ToolkitTests.Storage.test_online_relocalization_and_merge
.............
----------------------------------------------------------------------
Ran 13 tests in 2.079s

OK
```

`sequence-truth-method` is the numerical and negative-control contract test;
its success does not change the separate public archive result.

### Recorded scene capacity receipt

`audit-gate large-map --recorded-archive /path/to/redwood-apartment.zip` exited
0 for both fresh workers. [Reproduction and dataset provenance](Docs/Reports/LARGE_SCENE_SCALE.md).
Map error is coordinate preservation under a known transform on measured geometry.
The separately reported physical fragment-overlap residual is descriptive, not
a registered field-accuracy claim.

```json
{"passed": true, "recorded": {"archive_sha256": "010d20852749467cb83f9698663ae0774cdffc3758159646d2546a0295460245", "assigned_associations": true, "benchmark_frame": "deterministic fixture transform over recorded geometry", "catalog_limits": {"combined_window_work": 32768, "landmarks": 16384, "sessions": 16, "window_landmarks": 8192, "windows": 64}, "durable_snapshot": "a996df197009a050340329283ec4a5fe6dc9afa5a9d64ddafa2ac92ff77a0820", "incremental_elapsed_ns": 207716702, "landmarks": 16384, "map_max_error_m": 1.7519023829470347e-15, "map_rmse_m": 9.894766152768169e-16, "measured_fragment_overlap": {"eligible_pairs": 730, "max_residual_m": 0.019828367140281848, "mutual_pairs": 8737, "rmse_m": 0.011314629881352024, "search_radius_m": 0.02, "selected_pairs": 64}, "merge_elapsed_ns": 221317477, "merged_landmarks": 8192, "observer_frames": 12, "passed": true, "peak_rss_bytes": 96817152, "raw_vertices": [64365, 103388], "refusals": ["merged-landmarks", "window-limit", "landmarks", "sessions", "aggregate-window-work"], "reopen_elapsed_ns": 1299065, "scan_names": ["frag_115.ply", "frag_116.ply"], "sessions": 16, "shared_landmarks": 512, "source_kind": "recorded", "source_url": "https://github.com/isl-org/open3d_downloads/releases/download/20220201-data/DemoColoredICPPointClouds.zip", "thresholds": {"map_max_error_m": 1e-07, "merge_elapsed_ns": 10000000000, "peak_rss_bytes": 536870912}, "window_boundary": 64, "window_work": 32768}, "synthetic": {"catalog_limits": {"combined_window_work": 32768, "landmarks": 16384, "sessions": 16, "window_landmarks": 8192, "windows": 64}, "durable_snapshot": "10bf056e9c587278e550d97ddf177a66a3ee34a1b1e36c5144286b071c9d3af5", "incremental_elapsed_ns": 174600151, "landmarks": 16384, "map_max_error_m": 7.195067539997724e-16, "map_rmse_m": 2.4874744139974495e-16, "merge_elapsed_ns": 211749109, "merged_landmarks": 8192, "observer_frames": 12, "passed": true, "peak_rss_bytes": 92839936, "refusals": ["merged-landmarks", "window-limit", "landmarks", "sessions", "aggregate-window-work"], "reopen_elapsed_ns": 1559977, "seed": 497011, "sessions": 16, "shared_landmarks": 512, "source_kind": "synthetic", "thresholds": {"map_max_error_m": 1e-07, "merge_elapsed_ns": 10000000000, "peak_rss_bytes": 536870912}, "window_boundary": 64, "window_work": 32768}}
```

### Full public sequence receipt

`OPENBLAS_NUM_THREADS=1 audit-gate sequence-truth /path/to/V1_01_easy.zip`
exited **1**, not a skipped case. [Archive download and exact reproduction](Docs/ReleaseEngineering/public-sequence-truth.md).
The original pinned archive length is 1,149,702,102 bytes; recorded CRC and
SHA-256 matched. Source recording remained external.

- Stationary initialization refused real motion: gyro mean norm 0.08047 rad/s
  (limit 0.04) and peak accelerometer deviation 1.9009 m/s² (limit 0.60).
  No reference or window selection was used to bootstrap.
- The sensor-only moving bootstrap succeeded; full-sequence processing continued
  past loss without inventing estimates. The first failure is reproducible:
  rectified exposures 1761→1762 retain 171/192 valid optical tracks, 1762→1763
  retain 7/174 (required 12), and 1763→1764 retain 178/192. At 1762→1767,
  the 13 raw tracks do not satisfy the metric feature support gate. A healthy
  new local track does not by itself recover the pre-loss world frame.
- Independent timestamp coverage was tested for both provided measurements:
  `state_groundtruth_estimate0`: 2,871/2,912 brackets, final truth sample
  955,000,064 ns before the last exposure. Raw `vicon0`: 2,895/2,912 brackets,
  last sample 824,025,600 ns before final exposure, even before any additional
  spatial-frame calibration. Neither can supply the missing moments without
  extrapolation. No guessed reference or lowered coverage was used.

```json
{"attitude_rmse_deg": 3.1204082251782497, "checks": {"attitude": true, "coverage": false, "position": true, "relative_attitude": true, "relative_position": true}, "coverage": 0.5982142857142857, "covered_frames": 1742, "estimate_sha256_before_reference_access": "d1ef10bea99ef85f034e9e584e907d08f36d4d54ed72e6d40597d14c8b31823c", "estimated_frames": 1763, "expected_frames": 2912, "failure": null, "first_losses": [{"frame_index": 1763, "reason": "lost tracks"}, {"frame_index": 1764, "reason": "lost tracks"}, {"frame_index": 1765, "reason": "lost tracks"}, {"frame_index": 1766, "reason": "lost tracks"}, {"frame_index": 1767, "reason": "insufficient metric feature support"}, {"frame_index": 1768, "reason": "insufficient metric feature support"}, {"frame_index": 1769, "reason": "lost tracks"}, {"frame_index": 1770, "reason": "lost tracks"}, {"frame_index": 1771, "reason": "lost tracks"}, {"frame_index": 1772, "reason": "lost tracks"}, {"frame_index": 1773, "reason": "missing inertial coverage"}, {"frame_index": 1774, "reason": "missing inertial coverage"}], "gauge": "post-estimation first-frame translation and yaw only, fixed metric scale", "hardware_attested": false, "input_archive_sha256": "a920fe5b5e69a6ad19b32f1cfaf90ac2f59d45dfd1ca18cc9722e07684ba45fa", "limits": {"attitude_rmse_deg": 5.0, "coverage": 1.0, "position_rmse_m": 0.25, "relative_attitude_p95_deg": 4.0, "relative_position_p95_m": 0.15}, "loss_recovery": {"passed": true, "reason": "lost tracks", "retry_exact": true, "state_unchanged": true}, "lost_frames": 1149, "passed": false, "position_rmse_m": 0.19358783318450146, "reference_frames": 2871, "relative_attitude_p95_deg": 0.9000103524620178, "relative_pair_count": 1722, "relative_position_p95_m": 0.06099805130260139, "sequence": "Vicon Room 1 01 easy", "startup": {"accepted": true, "mode": "metric stereo/inertial motion", "stationary_failure": "inertial startup must be stationary; refusing to guess velocity or gravity"}}
```

### Complete regression and hosted checks

The earlier [macOS job](https://github.com/hwspen7/AeroSpatial/actions/runs/50421973859/job/155574265186)
caught a timing race in the existing fault injection: a small inference could
exit before process-list polling delivered the stop signal. The final source
dispatches SIGSTOP at the actual ready/request boundary and verifies the child
is stopped before it sends the production request. The original timeout, process
reaping, reservation release, no receipt and healthy retry assertions are intact.
The original evaluation and fault-injection time budgets were preserved.

```text
ctest --test-dir build-native --no-tests=error --output-on-failure
100% tests passed out of 44
python Scripts/Validation/run-regression-suite.py all
Ran 547 tests in 134.592s
OK
python Scripts/check-layout.py
Layout OK: shallow folders, dynamic C++ registration, Python imports and Markdown links verified.
python Scripts/Validation/check-descriptive-naming.py
Stage naming matches: 0
```

- [Foundation CI](https://github.com/hwspen7/AeroSpatial/actions/runs/50422375743):
  16/16 jobs passed for the exact source revision. The
  [Swift bridge job](https://github.com/hwspen7/AeroSpatial/actions/runs/50422375743/job/155575560917)
  reported `Executed 159 tests, with 0 failures (0 unexpected)`. The
  [macOS SDK job](https://github.com/hwspen7/AeroSpatial/actions/runs/50422375743/job/155575561171)
  exercised the deterministic real worker timeout and all 19 containment tests passed.
- [iPhone simulator compilation and integration](https://github.com/hwspen7/AeroSpatial/actions/runs/50422375677):
  19/19 app integration tests passed on the same source revision.

## Public optical cold-start closure

Verified source `3ac594d2df42590c2df6adbba99895ad34a2dcde`, tree `5080392ac76b5cdade1a04e4b94dd8dc9236cc3c`.
[Publisher input hashes, calibration and reproduction](Docs/ReleaseEngineering/tumvie-public-sequence.md).
No reference pose entered estimation. The sealed estimate digest was computed
before reading the optical measurements. Full coverage, metric uncertainty
checks, quality limits and the malformed-image loss/retry contract were retained.

The original loss at the exposure step was corrected by monotone luminance
compensation in the temporal tracker while preserving original stereo pixels
for independent depth checks. The later low-support tail was corrected by a
bounded reserve of spatially distributed candidates with the same disparity
and estimator constraints. Original EuRoC replay estimates all 2,912 exposures
with no losses. The original reference still has only 2,871 paired measurements,
so that input continues to reject on reference coverage. It is not the
qualifying archive.

TUM-VIE mocap-desk2 has complete independent optical reference. Startup and
batch anchors were selected using calibrated stereo evidence within the same
bounded estimator window. No frames were omitted, interpolated or filled,
and no pose score or threshold was used for anchor selection. Other corpus
trials, including EuRoC Room 1 02 medium, were not counted as a pass.

### Exact full independent qualification

```text
$ OPENBLAS_NUM_THREADS=1 audit-gate sequence-truth mocap-desk2-vi_gt_data.tar.gz --capture mocap-desk2 --camera-calibration camera-calibrationA.json --marker-calibration mocap-imu-calibrationA.json
exit 0
{"attitude_rmse_deg":0.2905880017996119,"camera_calibration_sha256":"fe69f9fc82c43a3fb3f7beac17a7177b4cc397f4c1386003020a7b7a11abcebc","checks":{"attitude":true,"coverage":true,"position":true,"relative_attitude":true,"relative_position":true},"coverage":1,"covered_frames":429,"estimate_sha256_before_reference_access":"4dac3a5d0ed51bd1ca230fe77f00009168614105f30d1703007ee9461f81875c","estimated_frames":429,"expected_frames":429,"failure":null,"first_losses":[],"hardware_attested":false,"input_archive_sha256":"621daebf66d40fbdffc1a0271d45906a2b4f4bb03fd6e872cd94432cbf298640","limits":{"attitude_rmse_deg":5,"coverage":1,"position_rmse_m":0.25,"relative_attitude_p95_deg":4,"relative_position_p95_m":0.15},"loss_recovery":{"passed":true,"reason":"lost tracks","retry_exact":true,"state_unchanged":true},"marker_calibration_sha256":"a2d59e41fc0fa034f4eda3909e434f97e34f7e0b4e1f98ceaf9e9b405917b713","passed":true,"position_rmse_m":0.018941112185844357,"reference_frames":429,"relative_attitude_p95_deg":0.28680216839187,"relative_pair_count":255,"relative_position_p95_m":0.008665823572134957,"sequence":"TUM-VIE mocap-desk2","startup":{"accepted":true,"mode":"metric stereo/inertial motion","stationary_failure":"inertial startup must be stationary; refusing to guess velocity or gravity"}}
```

### Exact original regression

```text
$ OPENBLAS_NUM_THREADS=1 audit-gate sequence-truth V1_01_easy.zip
exit 1 (independent reference coverage only)
{"attitude_rmse_deg":4.093694188631204,"checks":{"attitude":true,"coverage":false,"position":true,"relative_attitude":true,"relative_position":true},"coverage":0.9859203296703297,"covered_frames":2871,"estimate_sha256_before_reference_access":"d0f4a8e41160760fec40a09c9c6566995b4b9871d39b70d132ccac714af69007","estimated_frames":2912,"expected_frames":2912,"failure":null,"first_losses":[],"gauge":"post-estimation first-frame translation and yaw only, fixed metric scale","hardware_attested":false,"input_archive_sha256":"a920fe5b5e69a6ad19b32f1cfaf90ac2f59d45dfd1ca18cc9722e07684ba45fa","limits":{"attitude_rmse_deg":5,"coverage":1,"position_rmse_m":0.25,"relative_attitude_p95_deg":4,"relative_position_p95_m":0.15},"loss_recovery":{"passed":true,"reason":"lost tracks","retry_exact":true,"state_unchanged":true},"lost_frames":0,"passed":false,"position_rmse_m":0.24337680871078668,"reference_frames":2871,"reference_source":"publisher-vicon-imu-smoother","rejected_right_only_timestamps_ns":[],"relative_attitude_p95_deg":0.9771925956008878,"relative_pair_count":2851,"relative_position_p95_m":0.07936047930639623,"sequence":"Vicon Room 1 01 easy","startup":{"accepted":true,"mode":"metric stereo/inertial motion","stationary_failure":"inertial startup must be stationary; refusing to guess velocity or gravity"}}
```

### Same-commit clean regression

[Foundation](https://github.com/hwspen7/AeroSpatial/actions/runs/50424903302)
passed 16/16 jobs. [Native and Python output](https://github.com/hwspen7/AeroSpatial/actions/runs/50424903302/job/155583947933)
reports 44/44 native, 561 Python tests, and no required skips. The
[Swift bridge](https://github.com/hwspen7/AeroSpatial/actions/runs/50424903302/job/155583947896)
reported 159 tests and zero failures. The
[iPhone simulator](https://github.com/hwspen7/AeroSpatial/actions/runs/50424903362/job/155583947557)
reported 19 tests with zero failures and `TEST SUCCEEDED`. The same source
passed the original committed-map rollback command and the separate recorded and
synthetic scene-scale gate at the declared catalog bounds.

```text
100% tests passed out of 44
Ran 561 tests in 130.022s
OK
Stage naming matches: 0
{"discovered": 11, "errors": 0, "expected": 11, "expected_failures": 0, "failures": 0, "passed": true, "run": 11, "skipped": 0}
{"discovered": 19, "errors": 0, "expected": 19, "expected_failures": 0, "failures": 0, "passed": true, "run": 19, "skipped": 0}
{"discovered": 2, "errors": 0, "expected": 2, "expected_failures": 0, "failures": 0, "passed": true, "run": 2, "skipped": 0}
{"discovered": 8, "errors": 0, "expected": 8, "expected_failures": 0, "failures": 0, "passed": true, "run": 8, "skipped": 0}
{"discovered": 13, "errors": 0, "expected": 13, "expected_failures": 0, "failures": 0, "passed": true, "run": 13, "skipped": 0}
{"discovered": 5, "errors": 0, "expected": 5, "expected_failures": 0, "failures": 0, "passed": true, "run": 5, "skipped": 0}
{"discovered": 20, "errors": 0, "expected": 20, "expected_failures": 0, "failures": 0, "passed": true, "run": 20, "skipped": 0}
{"discovered": 3, "errors": 0, "expected": 3, "expected_failures": 0, "failures": 0, "passed": true, "run": 3, "skipped": 0}
```


## Portable runtime and transport acceptance

Exact clean tested source: `4116e0afd00a2242a30e6b692f1e8fe41e1ea54d`. The pull-request checkout tree was independently compared with the candidate tree and matched.

| Audit item | Result | Gate |
| --- | ---: | --- |
| Portable device module isolation | 1 | `audit-gate core-only-package` |
| Shared process-tree hard memory limits | 1 | `audit-gate multi-process-quotas` |
| Minimum-device performance table | 1 | `audit-gate minimum-device-workload` |
| Scheduler wall deadline before preparation | 1 | `audit-gate scheduler-wall-deadline` |
| Native benchmark performance thresholds | 1 | `audit-gate benchmark-regression` |
| Real datagrams across independent processes | 1 | `audit-gate external-network` |

### Portable SDK and scheduler

The independent Swift host links only the portable product. The optional
observation and demo products and the documented umbrella compatibility path
remain separate. All nine audit boundaries are covered by the package,
native and ingestion changes; the legacy mount alias remains at capture
intake. The host can select its own clocks and topics and exercise the same
native geometry and backpressure implementation.

```text
$ audit-gate core-only-package
exit 0
{"dependency":"AeroSpatialPortableCore","passed":true,"result":"portable-core: native geometry, two host topics, two host clocks, backpressure, loss, limits\nportable-core: host clock graph"}
$ audit-gate scheduler-wall-deadline
exit 0
{"discovered":24,"errors":0,"expected":24,"expected_failures":0,"failures":0,"passed":true,"run":24,"skipped":0}
```

Deadline coverage includes blocking model reads before temporary-directory
creation, blocked staging, stopped native execution, blocked teardown and
permission denial. The late result stays unpublished; process and resource
ownership remain attached until actual cleanup. The prior real stopped-worker
regression verifies reaping, lease release and a successful identical retry.

### Kernel process authority

The three exact-commit hosted matrix jobs independently executed the gate:
[Linux cgroup](https://github.com/hwspen7/AeroSpatial/actions/runs/50428145763/job/155594697540),
[Windows Job Object](https://github.com/hwspen7/AeroSpatial/actions/runs/50428145763/job/155594697581), and
[macOS explicit refusal](https://github.com/hwspen7/AeroSpatial/actions/runs/50428145763/job/155594697596). Linux
kernel event counters, Windows operating-system denial and retry, and macOS
fail-closed behavior are reported as different types of evidence.

```text
$ audit-gate multi-process-quotas  # Linux
exit 0
{"cap_bytes":1073741824,"events":{"max":25,"oom":1,"oom_kill":4},"group":"/aeroquotas785ae0d7ee611fa2.slice/aeroquotas785ae0d7ee611fa2-pressure.service","parent_slice_peak_bytes":1075724288,"passed":true,"result":"verified-grouped-kernel-oom","under_cap":{"allocation_authority":true,"charged_scope":"linux-cgroup-v2-host-memory","current_bytes":617619456,"group":"/aeroquotas785ae0d7ee611fa2.slice/aeroquotas785ae0d7ee611fa2-pressure.service","memory_limit_bytes":1073741824,"oom_group":1,"peak_bytes":617619456,"swap_limit_bytes":0},"workers":{"decode":{"pid":4180,"proof":{"frames":3}},"inference":{"pid":4181,"proof":{"real_cpu_onnx":true}},"map":{"pid":4182,"proof":{"reopened_poses":1}}}}
$ audit-gate multi-process-quotas  # Windows
exit 0
{"after_release":{"active_processes":2,"allocation_authority":true,"charged_scope":"windows-job-committed-memory","current_commit_bytes":67788800,"memory_limit_bytes":1073741824,"peak_bytes":1203019776,"total_processes":6},"at_denial":{"active_processes":4,"allocation_authority":true,"charged_scope":"windows-job-committed-memory","current_commit_bytes":665100288,"memory_limit_bytes":1073741824,"peak_bytes":1203019776,"total_processes":6},"at_retry":{"active_processes":2,"allocation_authority":true,"charged_scope":"windows-job-committed-memory","current_commit_bytes":605708288,"memory_limit_bytes":1073741824,"peak_bytes":1203019776,"total_processes":6},"before":{"active_processes":4,"allocation_authority":true,"charged_scope":"windows-job-committed-memory","current_commit_bytes":127180800,"memory_limit_bytes":1073741824,"peak_bytes":212086784,"total_processes":6},"denial":{"bytes":536870912,"pid":5908,"winerror":1455},"kernel_event_pid":5908,"passed":true,"retry":{"bytes":536870912,"pid":5908},"under_cap":{"active_processes":4,"allocation_authority":true,"charged_scope":"windows-job-committed-memory","current_commit_bytes":665100288,"memory_limit_bytes":1073741824,"peak_bytes":665100288,"total_processes":6},"workers":{"decode":{"pid":9192,"proof":{"frames":3}},"inference":{"pid":1928,"proof":{"real_cpu_onnx":true}},"map":{"pid":5908,"proof":{"reopened_poses":1}}}}
$ audit-gate multi-process-quotas  # macOS
exit 0
{"allocation_authority":false,"passed":true,"platform":"darwin","result":"strictly-rejected-before-launch"}
```

### Fixed minimum-device workload

Three serial invocations on the same two logical CPUs with the Linux
namespace and hard address-space fixture. The real tested software path
decodes stereo frames, estimates poses and commits them to SQLite. The power
and thermal inputs are simulated, and the physical i3 reference remains
unqualified. The fixture and the native measurement path are not interchangeable.
Earlier contended-host failures were reported by the same classifier without a
threshold change; the table below uses controlled runs at the declared card.

```text
$ audit-gate minimum-device-workload  # three serial invocations
exit 0
{"address_space_cap_bytes":2147483648,"allocation_above_cap_refused":true,"archive":null,"archive_sha256":null,"average_package_watts":24.999999895834637,"camera_hz":20,"checks":{"drops":true,"fps":true,"p95":true,"p99":true,"power":true,"rss":true,"thermal":true},"committed_pairs":120,"container_namespaces":{"ipc":"ipc:[4026532263]","mnt":"mnt:[4026532261]","pid":"pid:[4026532264]","user":"user:[4026532260]","uts":"uts:[4026532262]"},"container_pid":1,"cpu_affinity":[0,1],"dropped_frames":0,"effective_fps":20,"expected_pairs":120,"hardware_attested":false,"imu_hz":200,"native_hardware_qualified":false,"os_limits":"linux-affinity-and-rlimit-as","p95_ms":30.417832,"p99_ms":42.809599,"passed":true,"peak_rss_bytes":170225664,"physical_memory_bytes":null,"power_source":"simulated-telemetry","processor":null,"source":"resource-confined-fixture","stereo_size":[752,480],"thermal_source":"simulated-telemetry","thermal_throttle_events":0}
exit 0
{"address_space_cap_bytes":2147483648,"allocation_above_cap_refused":true,"archive":null,"archive_sha256":null,"average_package_watts":24.99999998750016,"camera_hz":20,"checks":{"drops":true,"fps":true,"p95":true,"p99":true,"power":true,"rss":true,"thermal":true},"committed_pairs":120,"container_namespaces":{"ipc":"ipc:[4026532265]","mnt":"mnt:[4026532262]","pid":"pid:[4026532266]","user":"user:[4026532261]","uts":"uts:[4026532263]"},"container_pid":1,"cpu_affinity":[0,1],"dropped_frames":0,"effective_fps":20,"expected_pairs":120,"hardware_attested":false,"imu_hz":200,"native_hardware_qualified":false,"os_limits":"linux-affinity-and-rlimit-as","p95_ms":30.553552,"p99_ms":33.659308,"passed":true,"peak_rss_bytes":170278912,"physical_memory_bytes":null,"power_source":"simulated-telemetry","processor":null,"source":"resource-confined-fixture","stereo_size":[752,480],"thermal_source":"simulated-telemetry","thermal_throttle_events":0}
exit 0
{"address_space_cap_bytes":2147483648,"allocation_above_cap_refused":true,"archive":null,"archive_sha256":null,"average_package_watts":24.999999858335027,"camera_hz":20,"checks":{"drops":true,"fps":true,"p95":true,"p99":true,"power":true,"rss":true,"thermal":true},"committed_pairs":120,"container_namespaces":{"ipc":"ipc:[4026532263]","mnt":"mnt:[4026532261]","pid":"pid:[4026532264]","user":"user:[4026532260]","uts":"uts:[4026532262]"},"container_pid":1,"cpu_affinity":[0,1],"dropped_frames":0,"effective_fps":20,"expected_pairs":120,"hardware_attested":false,"imu_hz":200,"native_hardware_qualified":false,"os_limits":"linux-affinity-and-rlimit-as","p95_ms":30.400595,"p99_ms":35.181149,"passed":true,"peak_rss_bytes":169906176,"physical_memory_bytes":null,"power_source":"simulated-telemetry","processor":null,"source":"resource-confined-fixture","stereo_size":[752,480],"thermal_source":"simulated-telemetry","thermal_throttle_events":0}
```

### Native benchmark and real process-boundary networking

Benchmark evidence contains five paired native rounds for each workload,
an independent pinned source baseline, actual upper allocation rejection
and a wall-time slowed negative for each workload.

```text
$ audit-gate benchmark-regression  # receipt reduced to the per-workload medians and negative outcomes
exit 0
{"address_space_bytes":536870912,"cpu_count":1,"passed":true,"results":{"bus-fanout":{"absolute_and_relative":true,"negative_rejections":["absolute-throughput","absolute-p95","absolute-p99","relative-throughput","relative-p95","relative-p99"],"ops_s":3517919,"p95_ns":220,"p99_ns":271,"rss":3014656},"bus-fast":{"absolute_and_relative":true,"negative_rejections":["absolute-throughput","absolute-p95","absolute-p99","relative-throughput","relative-p95","relative-p99"],"ops_s":8986157,"p95_ns":101,"p99_ns":130,"rss":2097152},"bus-indexed":{"absolute_and_relative":true,"negative_rejections":["absolute-throughput","absolute-p95","absolute-p99","relative-throughput","relative-p95","relative-p99"],"ops_s":8377128,"p95_ns":81,"p99_ns":100,"rss":2097152},"queue":{"absolute_and_relative":true,"negative_rejections":["absolute-throughput","absolute-p95","absolute-p99","relative-throughput","relative-p95","relative-p99"],"ops_s":8378843,"p95_ns":100,"p99_ns":111,"rss":1835008}},"rounds":5}
Raw benchmark stdout SHA-256: 9aae166b8cb046a6e109b597c62b998f719581118c54773d7b7099bcc166cc00
$ audit-gate external-network --recorded-archive mocap-desk2-vi_gt_data.tar.gz
exit 0
{"actual_transport":"udp-ipv4-loopback","checks":{"exact_recorded_values":true,"expected_outcomes":true,"fault_counts":true,"no_old_live":true,"old_response_rejected":true,"replay_not_live":true},"discarded_old_datagrams":2,"fault_datagrams":{"corrupted_datagrams":1,"delayed_datagrams_forwarded":2,"disconnected_requests":2,"dropped_datagrams":2,"held_datagrams":2,"oversized_datagrams":1},"injected_delay_ms":150.0,"input_archive_sha256":"621daebf66d40fbdffc1a0271d45906a2b4f4bb03fd6e872cd94432cbf298640","live_control":"synthetic host-clock samples; not captured hardware evidence","outcomes":{"corruption":{"duration_ms":0.327312,"kind":"invalid-packet"},"delay":{"duration_ms":51.168742,"kind":"timeout"},"disconnect_first":{"duration_ms":55.263674,"kind":"timeout"},"disconnect_second":{"duration_ms":56.756655,"kind":"timeout"},"drop":{"duration_ms":50.753066,"kind":"timeout"},"initial":{"duration_ms":1.102569,"kind":"live"},"old_acquisition":{"duration_ms":0.29241,"kind":"stale-pose"},"recorded_0":{"duration_ms":0.379701,"kind":"replay"},"recorded_1":{"duration_ms":0.21894,"kind":"replay"},"recorded_2":{"duration_ms":0.179229,"kind":"replay"},"recorded_3":{"duration_ms":0.187993,"kind":"replay"},"recorded_4":{"duration_ms":0.168984,"kind":"replay"},"recorded_5":{"duration_ms":0.156185,"kind":"replay"},"recorded_6":{"duration_ms":0.127512,"kind":"replay"},"recorded_7":{"duration_ms":0.131578,"kind":"replay"},"recorded_delay":{"duration_ms":50.220065,"kind":"timeout"},"recorded_drop":{"duration_ms":50.271036,"kind":"timeout"},"recover":{"duration_ms":1.413747,"kind":"live"},"recover_after_replay":{"duration_ms":0.415495,"kind":"live"},"resource_limit":{"duration_ms":0.249516,"kind":"invalid-packet"}},"passed":true,"process_ids":{"observer":24,"relay":27,"source":26},"replay_marked_live":0,"replay_poses_received":8,"request_deadline_ms":50.0,"source":"TUM-VIE mocap-desk2 publisher optical samples","timed_out_requests":6}
```

<details>
<summary>Full native benchmark stdout</summary>

```json
{"address_space_bytes": 536870912, "address_space_control": {"baseline": {"address_space_bytes": 536870912, "allocation_denied": true, "cpu_count": 1}, "candidate": {"address_space_bytes": 536870912, "allocation_denied": true, "cpu_count": 1}}, "baseline_revision": "7e1c86670652ae451160eccad84fa3cef25c3c5a", "compiler": "c++ (Debian 14.2.0-19) 14.2.0", "cpu": 8, "cpu_count": 1, "limits": {"max_tail_ns": 250000, "min_throughput_ops_s": 20000, "relative_tail": 1.5, "relative_throughput": 0.8, "tail_noise_ns": 2500}, "machine": "x86_64", "max_rss_bytes": 67108864, "os_release": "6.18.64", "passed": true, "rounds": 5, "workloads": {"bus-fanout": {"baseline": [{"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 280, "p99_ns": 391, "payload_peak_bytes": 1049600, "peak_rss_bytes": 3014656, "samples": 50000, "throughput_ops_s": 3732842.54915}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 210, "p99_ns": 260, "payload_peak_bytes": 1049600, "peak_rss_bytes": 3014656, "samples": 50000, "throughput_ops_s": 4692841.7738}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 291, "p99_ns": 370, "payload_peak_bytes": 1049600, "peak_rss_bytes": 3014656, "samples": 50000, "throughput_ops_s": 3311101.4942}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 211, "p99_ns": 270, "payload_peak_bytes": 1049600, "peak_rss_bytes": 3014656, "samples": 50000, "throughput_ops_s": 4428521.05731}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 201, "p99_ns": 241, "payload_peak_bytes": 1049600, "peak_rss_bytes": 3014656, "samples": 50000, "throughput_ops_s": 4822277.37836}], "candidate": [{"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 220, "p99_ns": 271, "payload_peak_bytes": 1049600, "peak_rss_bytes": 3014656, "samples": 50000, "throughput_ops_s": 3517918.51797}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 211, "p99_ns": 270, "payload_peak_bytes": 1049600, "peak_rss_bytes": 3014656, "samples": 50000, "throughput_ops_s": 4528462.10891}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 361, "p99_ns": 431, "payload_peak_bytes": 1049600, "peak_rss_bytes": 3014656, "samples": 50000, "throughput_ops_s": 3296640.40695}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 381, "p99_ns": 441, "payload_peak_bytes": 1049600, "peak_rss_bytes": 3014656, "samples": 50000, "throughput_ops_s": 3208168.76764}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 220, "p99_ns": 271, "payload_peak_bytes": 1049600, "peak_rss_bytes": 3014656, "samples": 50000, "throughput_ops_s": 4386101.49702}], "comparison": {"candidate_tail_budget_ratio": {"p95": 0.08145131432802666, "p99": 0.09886902590295513}, "candidate_throughput_ratio": 0.9424234940664883, "failures": []}, "negative_control": [{"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 1073155, "p99_ns": 1103040, "payload_peak_bytes": 1049600, "peak_rss_bytes": 3018752, "samples": 50000, "throughput_ops_s": 14008.0785357}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 1072713, "p99_ns": 1102028, "payload_peak_bytes": 1049600, "peak_rss_bytes": 3014656, "samples": 50000, "throughput_ops_s": 14520.337032}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 1071833, "p99_ns": 1101097, "payload_peak_bytes": 1049600, "peak_rss_bytes": 3018752, "samples": 50000, "throughput_ops_s": 14430.2747622}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 1072773, "p99_ns": 1104272, "payload_peak_bytes": 1049600, "peak_rss_bytes": 3018752, "samples": 50000, "throughput_ops_s": 14264.5533506}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 1071483, "p99_ns": 1100174, "payload_peak_bytes": 1049600, "peak_rss_bytes": 3014656, "samples": 50000, "throughput_ops_s": 14574.1304477}], "negative_detected": true, "negative_rejections": ["absolute-throughput", "absolute-p95", "absolute-p99", "relative-throughput", "relative-p95", "relative-p99"]}, "bus-fast": {"baseline": [{"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 101, "p99_ns": 130, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 8091441.05167}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 100, "p99_ns": 110, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 8925398.13077}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 71, "p99_ns": 90, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 10769159.1957}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 71, "p99_ns": 100, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 9583809.64867}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 110, "p99_ns": 130, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 8360028.29702}], "candidate": [{"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 120, "p99_ns": 140, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 8160439.46251}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 120, "p99_ns": 140, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 8208728.9325}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 80, "p99_ns": 100, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 8986156.64596}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 71, "p99_ns": 90, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 10410316.3737}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 101, "p99_ns": 130, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 9681286.24795}], "comparison": {"candidate_tail_budget_ratio": {"p95": 0.03869731800766284, "p99": 0.049429657794676805}, "candidate_throughput_ratio": 1.0085273328198763, "failures": []}, "negative_control": [{"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 1072334, "p99_ns": 1102569, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 14484.5669879}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 1071893, "p99_ns": 1100046, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 14564.3278849}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 1069609, "p99_ns": 1097212, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 14446.7751574}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 1070301, "p99_ns": 1097191, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 14409.4014714}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 1072103, "p99_ns": 1097412, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 14470.9982181}], "negative_detected": true, "negative_rejections": ["absolute-throughput", "absolute-p95", "absolute-p99", "relative-throughput", "relative-p95", "relative-p99"]}, "bus-indexed": {"baseline": [{"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 121, "p99_ns": 140, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 7074270.07328}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 121, "p99_ns": 140, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 7065979.2882}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 81, "p99_ns": 100, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 8822622.75753}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 81, "p99_ns": 100, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 9512103.29535}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 81, "p99_ns": 100, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 9445141.39093}], "candidate": [{"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 121, "p99_ns": 140, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 7146952.34655}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 130, "p99_ns": 141, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 7115670.20007}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 81, "p99_ns": 100, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 9346928.25354}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 81, "p99_ns": 100, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 8377127.56003}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 81, "p99_ns": 90, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 9506977.64624}], "comparison": {"candidate_tail_budget_ratio": {"p95": 0.031383184812088336, "p99": 0.038461538461538464}, "candidate_throughput_ratio": 1.0070324168587619, "failures": []}, "negative_control": [{"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 1070551, "p99_ns": 1097772, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 14485.7873073}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 1069740, "p99_ns": 1094898, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 14560.7917461}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 1070591, "p99_ns": 1101388, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 14236.8565587}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 1073586, "p99_ns": 1103692, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 14365.8151073}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 1073615, "p99_ns": 1102909, "payload_peak_bytes": 8200, "peak_rss_bytes": 2097152, "samples": 50000, "throughput_ops_s": 14240.6702969}], "negative_detected": true, "negative_rejections": ["absolute-throughput", "absolute-p95", "absolute-p99", "relative-throughput", "relative-p95", "relative-p99"]}, "queue": {"baseline": [{"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 90, "p99_ns": 100, "payload_peak_bytes": 1024, "peak_rss_bytes": 1835008, "samples": 50000, "throughput_ops_s": 9104740.0187}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 100, "p99_ns": 111, "payload_peak_bytes": 1024, "peak_rss_bytes": 1835008, "samples": 50000, "throughput_ops_s": 8284051.5109}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 91, "p99_ns": 110, "payload_peak_bytes": 1024, "peak_rss_bytes": 1835008, "samples": 50000, "throughput_ops_s": 8787743.13708}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 100, "p99_ns": 110, "payload_peak_bytes": 1024, "peak_rss_bytes": 1835008, "samples": 50000, "throughput_ops_s": 8879978.91538}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 90, "p99_ns": 100, "payload_peak_bytes": 1024, "peak_rss_bytes": 1835008, "samples": 50000, "throughput_ops_s": 9278744.62297}], "candidate": [{"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 91, "p99_ns": 110, "payload_peak_bytes": 1024, "peak_rss_bytes": 1835008, "samples": 50000, "throughput_ops_s": 8517080.83527}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 110, "p99_ns": 130, "payload_peak_bytes": 1024, "peak_rss_bytes": 1835008, "samples": 50000, "throughput_ops_s": 7850580.22068}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 100, "p99_ns": 111, "payload_peak_bytes": 1024, "peak_rss_bytes": 1835008, "samples": 50000, "throughput_ops_s": 8378843.01919}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 110, "p99_ns": 120, "payload_peak_bytes": 1024, "peak_rss_bytes": 1835008, "samples": 50000, "throughput_ops_s": 7718395.87035}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 91, "p99_ns": 100, "payload_peak_bytes": 1024, "peak_rss_bytes": 1835008, "samples": 50000, "throughput_ops_s": 8936996.14333}], "comparison": {"candidate_tail_budget_ratio": {"p95": 0.0385951370127364, "p99": 0.04252873563218391}, "candidate_throughput_ratio": 0.9476739986889692, "failures": []}, "negative_control": [{"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 1071612, "p99_ns": 1097883, "payload_peak_bytes": 1024, "peak_rss_bytes": 1835008, "samples": 50000, "throughput_ops_s": 14375.9625244}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 1071022, "p99_ns": 1088228, "payload_peak_bytes": 1024, "peak_rss_bytes": 1835008, "samples": 50000, "throughput_ops_s": 14631.5816964}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 1072053, "p99_ns": 1100316, "payload_peak_bytes": 1024, "peak_rss_bytes": 1835008, "samples": 50000, "throughput_ops_s": 14288.7028373}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 1075429, "p99_ns": 1105484, "payload_peak_bytes": 1024, "peak_rss_bytes": 1835008, "samples": 50000, "throughput_ops_s": 14170.5548425}, {"address_space_bytes": 536870912, "cpu_count": 1, "p95_ns": 1074147, "p99_ns": 1104533, "payload_peak_bytes": 1024, "peak_rss_bytes": 1835008, "samples": 50000, "throughput_ops_s": 13998.1463498}], "negative_detected": true, "negative_rejections": ["absolute-throughput", "absolute-p95", "absolute-p99", "relative-throughput", "relative-p95", "relative-p99"]}}}
```

</details>

The UDP test uses independent producer, relay and observer processes on
loopback. The pinned publisher poses retain original timestamps and replay
provenance; fresh synthetic probes exercise live recovery. Datagram loss,
delay, disconnection, corruption, oversized messages and delayed data after
reconnect were actually injected.

### Same-source clean regressions

[Foundation CI 16/16](https://github.com/hwspen7/AeroSpatial/actions/runs/50428145763) and
[iPhone simulator 19/19](https://github.com/hwspen7/AeroSpatial/actions/runs/50428145772) passed on the exact source above.

```text
100% tests passed out of 44
Ran 601 tests in 166.499s

OK
Executed 161 tests, with 0 failures (0 unexpected)
Stage naming matches: 0
```


## Application privacy, governance, and Studio acceptance

Exact clean tested source: `4eab77bc35e357c28fb47ecdc1fdbb3190d3de74`. The pull-request checkout tree
was compared with the development candidate and matched.

| Audit item | Result | Gate |
| --- | ---: | --- |
| Application session retention | 1 | `audit-gate app-retention` |
| Allowlisted fields and classifications in shared records | 1 | `audit-gate safe-export-schema` |
| Host access, keys and recovery | 1 | `audit-gate host-data-policy` |
| Video and data governance inventory | 1 | `audit-gate governance-inventory` |
| Host regional policy | 1 | `audit-gate regional-policy` |
| Studio external host diagnostics | 1 | `audit-gate studio-external-source` |
| Studio bounded diagnostic history | 1 | `audit-gate studio-diagnostic-history` |
| Studio continuous session rotation | 1 | `audit-gate studio-session-rotation` |
| Studio host coordinate import | 1 | `audit-gate studio-host-coordinate-import` |


### Exact gate results

```text
$ audit-gate app-retention
exit 0
{"passed": true, "tests": ["testCorruptOrUnwritableBackupDoesNotRetireSource", "testDiskFullAndInterruptedPublicationLeaveSourceAndRestartCanRetry", "testPreviewExcludesActiveAndRequiresUnchangedPlan", "testSeparateBackupRoundTripAndUnsafeDestinationFailsClosed"]}
$ audit-gate safe-export-schema
exit 0
{"discovered": 7, "errors": 0, "expected": 7, "expected_failures": 0, "failures": 0, "passed": true, "run": 7, "skipped": 0}
$ audit-gate host-data-policy
exit 0
{"discovered": 3, "errors": 0, "expected": 3, "expected_failures": 0, "failures": 0, "passed": true, "run": 3, "skipped": 0}
$ audit-gate governance-inventory
exit 0
{"discovered": 111, "documented": true, "drift": [], "missing": [], "passed": true, "platform_contract": true, "registered": 111, "stale": []}
$ audit-gate regional-policy
exit 0
{"discovered": 4, "errors": 0, "expected": 4, "expected_failures": 0, "failures": 0, "passed": true, "run": 4, "skipped": 0}
$ audit-gate studio-external-source
exit 0
{"discovered": 5, "errors": 0, "expected": 5, "expected_failures": 0, "failures": 0, "passed": true, "run": 5, "skipped": 0}
$ audit-gate studio-diagnostic-history
exit 0
{"discovered": 4, "errors": 0, "expected": 4, "expected_failures": 0, "failures": 0, "passed": true, "run": 4, "skipped": 0}
$ audit-gate studio-session-rotation
exit 0
{"discovered": 5, "errors": 0, "expected": 5, "expected_failures": 0, "failures": 0, "passed": true, "run": 5, "skipped": 0}
$ audit-gate studio-host-coordinate-import
exit 0
{"browser": "Chromium", "exact_report_binding": true, "landmarks": 2, "negative_imports": 9, "passed": true, "poses": 2}
```

Application preview left source data unchanged. Actual retirement followed
an explicit confirmation and a verified durable backup; active recordings,
denied host grants, unusable or full destinations, and interrupted
publication were exercised without deleting the affected source.
Swift and Python used the same sharing fixture: original files and opaque
classes stay private, unknown classifications are replaced, and existing
destination files cannot be overwritten. The SDK host facade uses host
access/audit/key callbacks with authenticated encryption, rotation and
backup recovery. The iOS application uses its platform protected storage
and separate read, write, share and confirmed backup decisions.

The governance inventory reconciles source declarations, native transport
bindings, application callbacks, loopback routes and browser export
bindings. Managed regional calls denied unknown or missing grants before
I/O and recorded the decision. Legacy unmanaged local entrypoints remain
distinct. No legal compliance or physical-device outcome is inferred.

Chromium executed independent source isolation, bounded per-source
diagnostic history, injected corruption/expiry/reconnect, map clock
linkage and strict host coordinate validation. Session rotation was
already marked 1 and its implementation was left in place. The exact
rerun again reached the 515th enrolled session and refused older replays.

Cross-binding Swift fixture result: `Executed 5 tests, with 0 failures (0 unexpected)`.

### Same-source full regression

[Foundation CI 16/16](https://github.com/hwspen7/AeroSpatial/actions/runs/50429924016) and
[iPhone simulator 23/23](https://github.com/hwspen7/AeroSpatial/actions/runs/50429924059)
passed. The simulator log includes the new retention, denied backup,
denied recorder and explicit sharing cases. This is simulator evidence.

```text
Test Case '-[AeroSpatialTests.AppRetentionIntegrationTests testModelPreviewConfirmationAndRestoreUseRealDurableArchives]' passed (1.488 seconds).
Test Case '-[AeroSpatialTests.AppRetentionIntegrationTests testHostDeniedBackupCannotArchiveOrRemoveOriginal]' passed (0.142 seconds).
Test Case '-[AeroSpatialTests.SessionHostPolicyTests testDeniedRecordingDoesNotCreateAnActiveSession]' passed (0.001 seconds).
Test Case '-[AeroSpatialTests.SessionHostPolicyTests testBackupIsDeniedAndSharingRequiresAnExplicitRequest]' passed (0.001 seconds).
100% tests passed out of 44
Ran 621 tests in 149.078s

OK
Executed 166 tests, with 0 failures (0 unexpected)
Stage naming matches: 0
```

## Exact developer tooling and repository audit receipts

Tested source: [e0882bb191cb6997482fa6042c66e5cc37d4f11d](https://github.com/hwspen7/AeroSpatial/commit/e0882bb191cb6997482fa6042c66e5cc37d4f11d). The audit record
changes documentation only. The [Foundation run](https://github.com/hwspen7/AeroSpatial/actions/runs/50440420417) passed 17/17.
The [iPhone simulator](https://github.com/hwspen7/AeroSpatial/actions/runs/50440420562/job/155635102127) executed 23/23 and
[DJI SDK integration compiled](https://github.com/hwspen7/AeroSpatial/actions/runs/50440420504). The [SDK asset verification](https://github.com/hwspen7/AeroSpatial/actions/runs/50440420432)
passed five validation jobs; the release-signing step was not invoked.
No publication or physical qualification was performed.

| Required command | Result | Exact evidence |
| --- | :---: | --- |
| `audit-gate focused-test-enforcement` | 1 | [Linux clean 9/9](https://github.com/hwspen7/AeroSpatial/actions/runs/50440420417/job/155635101648); no skipped case passes, and missing SDK/dependency controls exit nonzero. |
| `audit-gate documented-quickstart` and published regression entry points | 1 | [Linux](https://github.com/hwspen7/AeroSpatial/actions/runs/50440420417/job/155635101648), [macOS](https://github.com/hwspen7/AeroSpatial/actions/runs/50440420417/job/155635101593), [Windows](https://github.com/hwspen7/AeroSpatial/actions/runs/50440420417/job/155635101400); dependency-free replay yields 64 records; locked Python reports 664/664 on all three. |
| `audit-gate windows-checks-isolation` | 1 | [Windows](https://github.com/hwspen7/AeroSpatial/actions/runs/50440420417/job/155635101400); two concurrent invocations, two independent workspaces, and earlier sentinel bytes retained. |
| `audit-gate installed-import-identity` | 1 | [Linux](https://github.com/hwspen7/AeroSpatial/actions/runs/50440420417/job/155635101673), [macOS](https://github.com/hwspen7/AeroSpatial/actions/runs/50440420417/job/155635101593), [Windows](https://github.com/hwspen7/AeroSpatial/actions/runs/50440420417/job/155635101504); each clean wheel gets 1/1, with legacy aliases and canonical imports sharing object and exception identity. |
| `audit-gate documented-editable-install` | 1 | Linux/macOS shell and Windows PowerShell each install from the correct root and run both CLI help commands from outside the checkout. |
| `pwsh -File Scripts/Run-Checks.ps1` | 1 | [Windows native regression](https://github.com/hwspen7/AeroSpatial/actions/runs/50440420417/job/155635101400); 44/44 C++, 664/664 Python; missing SDK and empty dependency environment fail independently. |
| `audit-gate dependency-reproducibility` | 1 | Linux, macOS, and Windows emitted installed dependency and SDK component receipts; the same hash-only lock and browser manifest were used. |
| `audit-gate camera-service-boundaries` | 1 | [Exact named gate](https://github.com/hwspen7/AeroSpatial/actions/runs/50440420417/job/155635101648) executed all 44, zero skips; the full regressions also exercise the named cases. |

The following are the command return values and result records from the linked
logs. Path-independent dependency and device results retain their native fields.

```text
python Scripts/Validation/check-descriptive-naming.py
Stage naming matches: 0
python Scripts/check-layout.py
Layout OK: shallow folders, dynamic C++ registration, Python imports and Markdown links verified.
audit-gate focused-test-enforcement  -> 0
{"discovered":9,"errors":0,"expected":9,"expected_failures":0,"failures":0,"passed":true,"run":9,"skipped":0}
audit-gate documented-quickstart  -> 0
{"demo_records":64,"extras_installed_in_demo":false,"installed_mapping_demo_passed":true,"lock":"Scripts/Dependencies/runtime.lock","passed":true,"platform":"Linux","strict_failures":0,"strict_skips":0,"strict_tests":664}
bash Scripts/run-checks.sh  -> 0 on Linux and macOS
Native: 100% tests passed out of 44
Swift: 167 tests, 0 failures
Linux strict Python: {"discovered":664,"errors":0,"expected":664,"expected_failures":0,"failures":0,"passed":true,"run":664,"skipped":0}
macOS strict Python: {"discovered":664,"errors":0,"expected":664,"expected_failures":0,"failures":0,"passed":true,"run":664,"skipped":0}
pwsh -File Scripts/Run-Checks.ps1  -> 0
Native: 100% tests passed out of 44
Windows strict Python: {"discovered":664,"errors":0,"expected":664,"expected_failures":0,"failures":0,"passed":true,"run":664,"skipped":0}
Windows preflight negative output:
missing required artifact AEROSPATIAL_SDK
cannot load required dependency numpy: No module named 'numpy'
audit-gate windows-checks-isolation  -> 0
{"concurrent_invocations":2,"isolated_workspaces":2,"passed":true,"platform":"win32","retained_sha256":"43b5ef1777251fad18b14b8188a9182e286b2ee2ddb30b1b1c5da456010d97fe"}
audit-gate documented-editable-install  -> 0 on Linux, macOS, Windows
{"cli_help":{"aerospatial":"usage: aerospatial [-h]","aerospatial-device-kit":"usage: aerospatial-device-kit [-h]"},"documented_shell":"sh","editable_root":true,"invoked_off_checkout":true,"passed":true,"platform":"Linux","python":"3.11.18"}
{"cli_help":{"aerospatial":"usage: aerospatial [-h]","aerospatial-device-kit":"usage: aerospatial-device-kit [-h]"},"documented_shell":"sh","editable_root":true,"invoked_off_checkout":true,"passed":true,"platform":"Darwin","python":"3.11.9"}
{"cli_help":{"aerospatial":"usage: aerospatial [-h]","aerospatial-device-kit":"usage: aerospatial-device-kit [-h]"},"documented_shell":"powershell","editable_root":true,"invoked_off_checkout":true,"passed":true,"platform":"Windows","python":"3.11.9"}
audit-gate installed-import-identity  -> 0 on Linux, macOS, Windows
{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0}
{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0}
{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0}
audit-gate dependency-reproducibility  -> 0 on Linux, macOS, Windows
{"browser_manifest_sha256":"d70d76f8d6962534df5511563dc88340e0e88d47482d525e2dbee2430f9a403a","build_backend":{"setuptools":"84.2.1"},"lock_sha256":"be9f54c7876ac0c12e8e1a49703caa0ebb487a108bc977e9d3ec3c5d05344799","passed":true,"platform":"Linux","python":"3.11.18","resolved":{"cffi":{"sha256":"34e261f78cb6ceaaa36f42f2613f4380d94d9c759a9c73c769ee6e0247364632","version":"2.1.1","wheel":"cffi-2.1.1-cp311-cp311-manylinux2014_x86_64.manylinux_2_17_x86_64.whl"},"cryptography":{"sha256":"17805e0fa1d90997b0841d4091e7f96b333af9ad5807f6dfee3ea2e630f5ed54","version":"51.0.1","wheel":"cryptography-51.0.1-cp311-abi3-manylinux_2_34_x86_64.whl"},"flatbuffers":{"sha256":"d66fbef33012bcb895eed8254f91ced8c3d5ef4ed6019ae3fe96195edd53e6b3","version":"26.12.11","wheel":"flatbuffers-26.12.11-py3-none-any.whl"},"greenlet":{"sha256":"1c20ea32a73d17b9b60e3371240e17b0068120c98a5ec01a224a7dd8c89733ba","version":"3.5.6","wheel":"greenlet-3.5.6-cp311-cp311-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl"},"llvmlite":{"sha256":"a6ffde00d4be8772a24e3e8b3af6bf86a79e7cf066d944ef56136b3957d707dc","version":"0.50.0","wheel":"llvmlite-0.50.0-cp311-cp311-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl"},"ml-dtypes":{"sha256":"d214c910cabaf80aa1ee37b0f25131e20d7a6474182e5293a68985b0421299da","version":"0.7.0","wheel":"ml_dtypes-0.7.0-cp311-cp311-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl"},"numba":{"sha256":"58fe7a3810261cf13797d8aa94c018cfe91e1e8adf634df60eb60ef834f9367b","version":"0.68.1","wheel":"numba-0.68.1-cp311-cp311-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl"},"numpy":{"sha256":"89cd468399cfd2504718f0ba50e410dca55a170b61a02ad92bb18c8a65186e93","version":"2.4.6","wheel":"numpy-2.4.6-cp311-cp311-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl"},"onnx":{"sha256":"38fcfadcb9ad00b88f881d5cf97579d85c9ebd2e9445a4e71702f9c5cdda441a","version":"1.24.0","wheel":"onnx-1.24.0-cp311-cp311-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl"},"onnxruntime":{"sha256":"5a34fc4dfeb5a7b4a74c95dcba1e773d722abda720b474edf1b0c419dc6d163d","version":"1.32.0","wheel":"onnxruntime-1.32.0-cp311-cp311-manylinux_2_28_x86_64.whl"},"opencv-python-headless":{"sha256":"7d387d4a64abe0c737440d38b5a90822f9bbcc10c8ce06a35904d6ecf7a2fb30","version":"5.1.0.95","wheel":"opencv_python_headless-5.1.0.95-cp37-abi3-manylinux_2_28_x86_64.whl"},"packaging":{"sha256":"81383611a09c1bc0b08b76e0fd5829d7c6824c65b27a6aee339da133f4233ea2","version":"26.4","wheel":"packaging-26.4-py3-none-any.whl"},"playwright":{"sha256":"e7914239af3b60589b8f6c19ee6fb04a9d65ee094d1be30e7e839f5e71440aa7","version":"1.66.1","wheel":"playwright-1.66.1-py3-none-manylinux1_x86_64.whl"},"protobuf":{"sha256":"bd78ca54d30a0569dafd4230d20891906145c06a98343e83bf71b186fca81417","version":"7.37.1","wheel":"protobuf-7.37.1-cp310-abi3-manylinux2014_x86_64.whl"},"psutil":{"sha256":"076a2d2f923fd4821644f5ba89f059523da90dc9014e85f8e45a5774ca5bc6f9","version":"7.2.2","wheel":"psutil-7.2.2-cp36-abi3-manylinux2010_x86_64.manylinux_2_12_x86_64.manylinux_2_28_x86_64.whl"},"pycparser":{"sha256":"a076f3f489b39b43ed13563a1dafe42447445bec2e294154ec5c57fcdda4c85e","version":"3.12","wheel":"pycparser-3.12-py3-none-any.whl"},"pyyaml":{"sha256":"de71486f7196b2a0300b1df9688baefd98f4795ef18d9b67d0b284a62bec6fae","version":"6.0.5","wheel":"pyyaml-6.0.5-cp311-cp311-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl"},"scipy":{"sha256":"43af8d1f3bea642559019edfe64e9b11192a8978efbd1539d7bc2aaa23d92de4","version":"1.17.1","wheel":"scipy-1.17.1-cp311-cp311-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl"},"setuptools":{"sha256":"ca140b45d5325a9478f880e351484f62fef15f336462e449ca0c03c873d589c2","version":"84.2.1","wheel":"setuptools-84.2.1-py3-none-any.whl"},"wheel":{"sha256":"3217dcc807155e45db462d7ef2431f5ddda0d7273b700d05a67b271ceb1287ab","version":"0.48.0","wheel":"wheel-0.48.0-py3-none-any.whl"}},"reviewed_write_workflow_actions":{"actions/attest":"1e69f48acb82d1966a394da916b4c1698aa569d6","actions/checkout":"11d5960a326750d5838078e36cf38b85af677262","actions/download-artifact":"d3f86a106a0bac45b974a628896c90dbdf5c8093","actions/setup-python":"a26af69be951a213d495a4c3e4e4022e16d87065","actions/upload-artifact":"ea165f8d65b6e75b540449e92b4886f43607fa02"},"toolchain_sha256":"ec49cabf14b0b7db896c8f947ab8b676f9155f92d728fe2b8145107b85fdce13"}
{"browser_manifest_sha256":"d70d76f8d6962534df5511563dc88340e0e88d47482d525e2dbee2430f9a403a","build_backend":{"setuptools":"84.2.1"},"lock_sha256":"be9f54c7876ac0c12e8e1a49703caa0ebb487a108bc977e9d3ec3c5d05344799","passed":true,"platform":"Darwin","python":"3.11.9","resolved":{"cffi":{"sha256":"398aff33cee2767e3e781d2554c54bd0dff386bb437581e0d8011fde1a942ec1","version":"2.1.1","wheel":"cffi-2.1.1-cp311-cp311-macosx_11_0_arm64.whl"},"cryptography":{"sha256":"bd30acaa76c9f3a0037cb2a9250558bf207b98b9fc97dc1322654986f8a789c2","version":"51.0.1","wheel":"cryptography-51.0.1-cp311-abi3-macosx_11_0_arm64.whl"},"flatbuffers":{"sha256":"d66fbef33012bcb895eed8254f91ced8c3d5ef4ed6019ae3fe96195edd53e6b3","version":"26.12.11","wheel":"flatbuffers-26.12.11-py3-none-any.whl"},"greenlet":{"sha256":"a6a4b98a9132e0f45c9fc245a63894cfd8c45fb7a0d6bffc5eab3ec327cf7324","version":"3.5.6","wheel":"greenlet-3.5.6-cp311-cp311-macosx_11_0_universal2.whl"},"llvmlite":{"sha256":"818b3d4845ac8e126e23cb500867570d0602a42a43e67b14acec31f046e03130","version":"0.50.0","wheel":"llvmlite-0.50.0-cp311-cp311-macosx_12_0_arm64.whl"},"ml-dtypes":{"sha256":"8b50c4b98e4bfde3b86fa8a623658ff5fca13c42d936f8223ad8bcf82d6fa400","version":"0.7.0","wheel":"ml_dtypes-0.7.0-cp311-cp311-macosx_10_9_universal2.whl"},"numba":{"sha256":"fb83f1043e53753503d303036065990ff48fe0ef901e897153f57b2aec12c38d","version":"0.68.1","wheel":"numba-0.68.1-cp311-cp311-macosx_12_0_arm64.whl"},"numpy":{"sha256":"4cfe66903cc32a9921a6733d96b19bb6abf310397581bbad89c228f5abaf0ee8","version":"2.4.6","wheel":"numpy-2.4.6-cp311-cp311-macosx_14_0_arm64.whl"},"onnx":{"sha256":"df5ab32fdb51b0b0f3479a1c89b0ababf958c985d0531d1bfb68b5cea5a6f8ec","version":"1.24.0","wheel":"onnx-1.24.0-cp311-cp311-macosx_13_0_universal2.whl"},"onnxruntime":{"sha256":"366b9e53d07812cc5c92822cecf7563b76a8a0f32ba3bb8dd232a206ac3bcb6c","version":"1.32.0","wheel":"onnxruntime-1.32.0-cp311-cp311-macosx_14_0_arm64.whl"},"opencv-python-headless":{"sha256":"512f5c704eeedd0c550cf2daca42e4312f6d30bb047680f1563c661eb9ee7e82","version":"5.1.0.95","wheel":"opencv_python_headless-5.1.0.95-cp37-abi3-macosx_15_0_arm64.whl"},"packaging":{"sha256":"81383611a09c1bc0b08b76e0fd5829d7c6824c65b27a6aee339da133f4233ea2","version":"26.4","wheel":"packaging-26.4-py3-none-any.whl"},"playwright":{"sha256":"b39d82771387f78de4e8af24663dfe2f521951c0438e2d99288e0a4d4c7585a3","version":"1.66.1","wheel":"playwright-1.66.1-py3-none-macosx_11_0_arm64.whl"},"protobuf":{"sha256":"e68478a816f168492354ee05fea56fd114ecf3d19014a9e8bd2afb15ecb82713","version":"7.37.1","wheel":"protobuf-7.37.1-cp310-abi3-macosx_10_9_universal2.whl"},"psutil":{"sha256":"1a7b04c10f32cc88ab39cbf606e117fd74721c831c98a27dc04578deb0c16979","version":"7.2.2","wheel":"psutil-7.2.2-cp36-abi3-macosx_11_0_arm64.whl"},"pycparser":{"sha256":"a076f3f489b39b43ed13563a1dafe42447445bec2e294154ec5c57fcdda4c85e","version":"3.12","wheel":"pycparser-3.12-py3-none-any.whl"},"pyyaml":{"sha256":"20923b6b33608f3d296a1ad81f123046fd7a75bdc0fd2e6f5e91919e501dff54","version":"6.0.5","wheel":"pyyaml-6.0.5-cp311-cp311-macosx_11_0_arm64.whl"},"scipy":{"sha256":"a3472cfbca0a54177d0faa68f697d8ba4c80bbdc19908c3465556d9f7efce9ee","version":"1.17.1","wheel":"scipy-1.17.1-cp311-cp311-macosx_14_0_arm64.whl"},"setuptools":{"sha256":"ca140b45d5325a9478f880e351484f62fef15f336462e449ca0c03c873d589c2","version":"84.2.1","wheel":"setuptools-84.2.1-py3-none-any.whl"},"wheel":{"sha256":"3217dcc807155e45db462d7ef2431f5ddda0d7273b700d05a67b271ceb1287ab","version":"0.48.0","wheel":"wheel-0.48.0-py3-none-any.whl"}},"reviewed_write_workflow_actions":{"actions/attest":"1e69f48acb82d1966a394da916b4c1698aa569d6","actions/checkout":"11d5960a326750d5838078e36cf38b85af677262","actions/download-artifact":"d3f86a106a0bac45b974a628896c90dbdf5c8093","actions/setup-python":"a26af69be951a213d495a4c3e4e4022e16d87065","actions/upload-artifact":"ea165f8d65b6e75b540449e92b4886f43607fa02"},"toolchain_sha256":"ec49cabf14b0b7db896c8f947ab8b676f9155f92d728fe2b8145107b85fdce13"}
{"browser_manifest_sha256":"d70d76f8d6962534df5511563dc88340e0e88d47482d525e2dbee2430f9a403a","build_backend":{"setuptools":"84.2.1"},"lock_sha256":"93a6a0342db53e71d66318416267e3274e225f8754b948d29eef7cd67e735dd4","passed":true,"platform":"Windows","python":"3.11.9","resolved":{"cffi":{"sha256":"42f6930c31dc7f50732c9ae793c2786c7b6b044195967bbdde40bb9be81c4cc0","version":"2.1.1","wheel":"cffi-2.1.1-cp311-cp311-win_amd64.whl"},"cryptography":{"sha256":"4cff43c6fde29acf0466adca952a9be5832e08fc4486d2e2bc500578b15c4854","version":"51.0.1","wheel":"cryptography-51.0.1-cp311-abi3-win_amd64.whl"},"flatbuffers":{"sha256":"d66fbef33012bcb895eed8254f91ced8c3d5ef4ed6019ae3fe96195edd53e6b3","version":"26.12.11","wheel":"flatbuffers-26.12.11-py3-none-any.whl"},"greenlet":{"sha256":"a6b4ff33f7e011bbaa148238d131c4fd4f8afbab3c104ddfbdb2b12b74ff7016","version":"3.5.6","wheel":"greenlet-3.5.6-cp311-cp311-win_amd64.whl"},"llvmlite":{"sha256":"ffe46ef508df226e54b5fe1f7bf11122e5297bcdbb3902cc5b670a429d56ff47","version":"0.50.0","wheel":"llvmlite-0.50.0-cp311-cp311-win_amd64.whl"},"ml-dtypes":{"sha256":"15fa56d3b2b31fce16c13935ff8693f95c42620fe0f81e93d1f2cdee19425540","version":"0.7.0","wheel":"ml_dtypes-0.7.0-cp311-cp311-win_amd64.whl"},"numba":{"sha256":"e5a2d544d8a2da45f9cc5856ed794c31f133ada51ef7a734a9b7cd4596e1887f","version":"0.68.1","wheel":"numba-0.68.1-cp311-cp311-win_amd64.whl"},"numpy":{"sha256":"1e254a00cdf42b1e4d5b3d68d33af63268d41340d8885df2ab6470f2e1500147","version":"2.4.6","wheel":"numpy-2.4.6-cp311-cp311-win_amd64.whl"},"onnx":{"sha256":"0601720a2bc010885f2cf375478fd0f249fa1c8f27e4d8b826da26cc3e5f6d12","version":"1.24.0","wheel":"onnx-1.24.0-cp311-cp311-win_amd64.whl"},"onnxruntime":{"sha256":"d7e0c45cc5f456ad7805e6dd256a7662736cda9c2fd17becae194eb3c2f6df72","version":"1.32.0","wheel":"onnxruntime-1.32.0-cp311-cp311-win_amd64.whl"},"opencv-python-headless":{"sha256":"2fd11ce2e88feb28869ad5762a31546ce0062e7c55c130c425ccd3918a19e4fa","version":"5.1.0.95","wheel":"opencv_python_headless-5.1.0.95-cp37-abi3-win_amd64.whl"},"packaging":{"sha256":"81383611a09c1bc0b08b76e0fd5829d7c6824c65b27a6aee339da133f4233ea2","version":"26.4","wheel":"packaging-26.4-py3-none-any.whl"},"playwright":{"sha256":"da81808829484d9986f571d8cf85781d12e9d747e44a77c2bc2abd5ae13e31db","version":"1.66.1","wheel":"playwright-1.66.1-py3-none-win_amd64.whl"},"protobuf":{"sha256":"95e9203bdda228df098d4edee78602d00d31939189cddebd488e2c3990834cc8","version":"7.37.1","wheel":"protobuf-7.37.1-cp310-abi3-win_amd64.whl"},"psutil":{"sha256":"eb7e81434c8d223ec4a219b5fc1c47d0417b12be7ea866e24fb5ad6e84b3d988","version":"7.2.2","wheel":"psutil-7.2.2-cp37-abi3-win_amd64.whl"},"pycparser":{"sha256":"a076f3f489b39b43ed13563a1dafe42447445bec2e294154ec5c57fcdda4c85e","version":"3.12","wheel":"pycparser-3.12-py3-none-any.whl"},"pyyaml":{"sha256":"7a96540ef91a14000deb0c261d0cd4e4c8c68615bcee32fbfbcdf3a61cee7b89","version":"6.0.5","wheel":"pyyaml-6.0.5-cp311-cp311-win_amd64.whl"},"scipy":{"sha256":"d30e57c72013c2a4fe441c2fcb8e77b14e152ad48b5464858e07e2ad9fbfceff","version":"1.17.1","wheel":"scipy-1.17.1-cp311-cp311-win_amd64.whl"},"setuptools":{"sha256":"ca140b45d5325a9478f880e351484f62fef15f336462e449ca0c03c873d589c2","version":"84.2.1","wheel":"setuptools-84.2.1-py3-none-any.whl"},"wheel":{"sha256":"3217dcc807155e45db462d7ef2431f5ddda0d7273b700d05a67b271ceb1287ab","version":"0.48.0","wheel":"wheel-0.48.0-py3-none-any.whl"}},"reviewed_write_workflow_actions":{"actions/attest":"1e69f48acb82d1966a394da916b4c1698aa569d6","actions/checkout":"11d5960a326750d5838078e36cf38b85af677262","actions/download-artifact":"d3f86a106a0bac45b974a628896c90dbdf5c8093","actions/setup-python":"a26af69be951a213d495a4c3e4e4022e16d87065","actions/upload-artifact":"ea165f8d65b6e75b540449e92b4886f43607fa02"},"toolchain_sha256":"fa42971ab89001ae81e36d0a634cece49fd0031c9201d8fa041ef84545517089"}
audit-gate camera-service-boundaries  -> 0
{"discovered":44,"errors":0,"expected":44,"expected_failures":0,"failures":0,"passed":true,"run":44,"skipped":0}
xcodebuild iPhone simulator integration  -> 0
Executed 23 tests, with 0 failures
```

### Full audit evidence and remaining external inputs

- [Packaged architecture verifier](https://github.com/hwspen7/AeroSpatial/actions/runs/50440420432/job/155635949462):
  `status=passed`, `verified_targets=3`, `verified_archives=6`.
  [macOS native load](https://github.com/hwspen7/AeroSpatial/actions/runs/50440420432/job/155635101536) reports macOS 27.0.1 arm64;
  both Mach-O files report `minos 27.0`. The [clean Windows loader](https://github.com/hwspen7/AeroSpatial/actions/runs/50440420432/job/155635949468)
  reports Server Core build 26100 and `status=passed` for each ABI without
  development tooling or the VC redistributable.
- [Private network replay](https://github.com/hwspen7/AeroSpatial/actions/runs/50440420417/job/155635101742):
  `audit-gate external-network` exited 0, the links used distinct kernel
  network stacks `4026532307` and `4026532362`, and the log shows eight
  original optical samples delivered, two old datagrams rejected, six
  expected timeouts, and no replay classified live. The two virtual hosts
  share the runner clock; there was no independent hardware clock exercise.
- [Minimum desktop fixture](https://github.com/hwspen7/AeroSpatial/actions/runs/50440420417/job/155635101610): all three
  scheduled trials completed the fixed workload on block storage with
  zero drops. The original real-device claim remains 0 until the defined
  hardware workload produces measured package power and thermal evidence.

```text
audit-gate minimum-device-workload  -> 0, 0, 0
{"committed_pairs":120,"dropped_frames":0,"effective_fps":20,"hardware_attested":false,"p95_ms":22.929407,"p99_ms":27.073699,"peak_rss_bytes":171819008,"power_source":"simulated-telemetry","thermal_source":"simulated-telemetry"}
{"committed_pairs":120,"dropped_frames":0,"effective_fps":20,"hardware_attested":false,"p95_ms":22.82861,"p99_ms":27.048232,"peak_rss_bytes":172077056,"power_source":"simulated-telemetry","thermal_source":"simulated-telemetry"}
{"committed_pairs":120,"dropped_frames":0,"effective_fps":20,"hardware_attested":false,"p95_ms":22.644974,"p99_ms":22.886506,"peak_rss_bytes":171716608,"power_source":"simulated-telemetry","thermal_source":"simulated-telemetry"}
audit-gate external-network  -> 0
{"actual_transport":"udp-ipv4-private-veth","checks":{"exact_recorded_values":true,"expected_outcomes":true,"fault_counts":true,"no_old_live":true,"old_response_rejected":true,"replay_not_live":true},"discarded_old_datagrams":2,"independently_clocked_hosts":false,"input_archive_sha256":"621daebf66d40fbdffc1a0271d45906a2b4f4bb03fd6e872cd94432cbf298640","observer_network_namespace":[5,4026532362],"passed":true,"replay_marked_live":0,"replay_poses_received":8,"source_network_namespace":[5,4026532307],"timed_out_requests":6}
python -m aerospatial_tools.npu_memory_authority --maximum-bytes 67108864  -> 2
{"allocation_authority":false,"kernel_device_memory_controller":"unavailable","provider_loaded":false}
GET /releases/tags/native-sdk-1.4.0  -> 404
GET /releases/tags/native-sdk-1.6.0  -> 404
```

Each original row and the 16-category review are recorded in the
[final gap audit](Docs/Reports/project-gap-audit.md#final-re-audit).

## Passive engine capability acceptance

Exact tested source: [`42c06baf1483a897f319e6743baf4f59a5f56a87`](https://github.com/hwspen7/AeroSpatial/commit/42c06baf1483a897f319e6743baf4f59a5f56a87).
The scorecard was frozen at [ae6e5c7](https://github.com/hwspen7/AeroSpatial/commit/ae6e5c7d0a65e1904fcbf4a9708b6be74c37e7cb)
after the [threshold commit](https://github.com/hwspen7/AeroSpatial/commit/6678d5504f908a5c8fb0d3613f1cc313104967e5).
No frozen gate or acceptance threshold was widened. The candidate was run from a clean checkout and a new hash-locked dependency environment. Repository naming reported zero hits.

### Frozen scorecard gates

| Gate | 0 or 1 | Evidence |
| --- | :---: | --- |
| installed-interface-identity | 1 | Exit 0; 1/1 executed, 0 skipped. |
| camera-service-contract | 1 | Exit 0; 44/44 executed, 0 skipped. |
| host-sensor-contract | 1 | Exit 0; 8/8 executed, 0 skipped. |
| durable-host-example | 1 | Exit 0; 1/1 executed, 0 skipped. |
| required-suite-enforcement | 1 | Exit 0; 9/9 executed, 0 skipped. |
| independent-clock-ownership | 1 | Exit 0; 1/1 executed, 0 skipped. |
| telemetry-joint-observation | 1 | Exit 0; 1/1 executed, 0 skipped. |
| telemetry-delay-and-faults | 1 | Exit 0; 1/1 executed, 0 skipped. |
| telemetry-receipt-and-recovery | 1 | Exit 0; 1/1 executed, 0 skipped. |
| telemetry-innovation-mutation | 1 | Baseline passed; 1 assertion failure after the source mutation. No import failure or skip. |
| telemetry-clock-mutation | 1 | Baseline passed; 1 assertion failure after the source mutation. No import failure or skip. |
| telemetry-order-mutation | 1 | Baseline passed; 1 assertion failure after the source mutation. No import failure or skip. |
| tracked-visual-suppression | 1 | Exit 0; 8/8 executed, 0 skipped. |
| visual-weak-texture | 1 | Exit 0; 4/4 executed, 0 skipped. |
| visual-parser-bounds | 1 | Exit 0; 3/3 executed, 0 skipped. |
| independent-public-method | 1 | Exit 0; 20/20 executed, 0 skipped. |
| consumer-video-without-exposure | 1 | Exit 0; 1/1 executed, 0 skipped. |
| camera-imu-input-quality | 1 | Exit 0; 20/20 executed, 0 skipped. |
| loop-reduces-residual | 1 | Exit 0; 1/1 executed, 0 skipped. |
| invalid-loop-rollback | 1 | Exit 0; 1/1 executed, 0 skipped. |
| optimizer-error-isolation | 1 | Exit 0; 1/1 executed, 0 skipped. |
| loop-baseline-preservation | 1 | Exit 0; 1/1 executed, 0 skipped. |
| optimizer-stale-results | 1 | Exit 0; 1/1 executed, 0 skipped. |
| map-transaction-rollback | 1 | Exit 0; 13/13 executed, 0 skipped. |
| surveyed-cross-rig-alignment | 1 | Exit 0; 5/5 executed, 0 skipped. |
| metric-map-closure | 1 | Exit 0; 1/1 executed, 0 skipped. |
| map-catalog-ambiguity | 1 | Exit 0; 1/1 executed, 0 skipped. |
| map-false-place-rejection | 1 | Exit 0; 1/1 executed, 0 skipped. |
| map-capacity-and-archive-rejection | 1 | Exit 0; 2/2 executed, 0 skipped. |
| map-registration-holdout | 1 | Exit 0; 1/1 executed, 0 skipped. |
| clock-offset-and-jitter | 1 | Exit 0; 1/1 executed, 0 skipped. |
| clock-step-and-ambiguity | 1 | Exit 0; 1/1 executed, 0 skipped. |
| clock-excitation-mutation | 1 | Baseline passed; 1 assertion failure after the source mutation. No import failure or skip. |
| clock-confidence-mutation | 1 | Baseline passed; 1 assertion failure after the source mutation. No import failure or skip. |
| clock-discontinuity-mutation | 1 | Baseline passed; 1 assertion failure after the source mutation. No import failure or skip. |
| inertial-clock-compatibility | 1 | Exit 0; 2/2 executed, 0 skipped. |
| moving-extrinsic-solves-body-orientation | 1 | Exit 0; 1/1 executed, 0 skipped. |
| moving-extrinsic-gap-and-reconnect | 1 | Exit 0; 1/1 executed, 0 skipped. |
| mount-staleness-mutation | 1 | Baseline passed; 1 assertion failure after the source mutation. No import failure or skip. |
| mount-calibration-mutation | 1 | Baseline passed; 1 assertion failure after the source mutation. No import failure or skip. |
| mount-uncertainty-mutation | 1 | Baseline passed; 1 assertion failure after the source mutation. No import failure or skip. |
| bounded-work-on-deadline | 1 | Exit 0; 25/25 executed, 0 skipped. |

### Exact regression and public-source replay evidence

| Command or evidence | 0 or 1 | Result |
| --- | :---: | --- |
| [Foundation CI](https://github.com/hwspen7/AeroSpatial/actions/runs/50451080229) | 1 | 17/17 jobs at the exact source. |
| [iPhone simulator](https://github.com/hwspen7/AeroSpatial/actions/runs/50451080219/job/155669126508) | 1 | 23/23, zero failures, `TEST SUCCEEDED`. |
| [DJI SDK compile](https://github.com/hwspen7/AeroSpatial/actions/runs/50451080241) | 1 | Exact linked iOS compile. |
| [Unsigned SDK asset validation](https://github.com/hwspen7/AeroSpatial/actions/runs/50451080226) | 1 | Exact asset workflow passed; signing and publication were not run. |
| `ctest --test-dir BUILD --output-on-failure` | 1 | 44/44. Native fuzz smoke and three 25,000-iteration resource soaks passed. |
| `python Scripts/Validation/run-regression-suite.py all` | 1 | 679/679, with zero failures, errors, or skips. The same count is in the hosted [Linux](https://github.com/hwspen7/AeroSpatial/actions/runs/50451080229/job/155669126869), [Windows](https://github.com/hwspen7/AeroSpatial/actions/runs/50451080229/job/155669127005), and [macOS](https://github.com/hwspen7/AeroSpatial/actions/runs/50451080229/job/155669127170) logs. The published POSIX entry also ran 168 Swift tests. |
| `audit-gate strict-tests --expected-count 15 ToolkitTests.Observation.test_consumer_observations ToolkitTests.Observation.test_consumer_recording ToolkitTests.Observation.test_capability_score` | 1 | 15/15, zero skips. |
| `audit-gate governance-inventory` | 1 | 116/116, with no missing, stale, or drifted registrations. |
| `python Scripts/Validation/check-descriptive-naming.py` | 1 | Stage naming matches: 0. Layout and tracked English-text checks passed. |
| [Block-backed minimum workload](https://github.com/hwspen7/AeroSpatial/actions/runs/50451080229/job/155669127031) | 1 | 120/120 durable records in each of three trials. p99: 23.867291, 23.607061, and 24.900898 ms against 150 ms; zero late. Software fixture, not physical hardware qualification. |
| EuRoC full re-encoded H.264 and synthetic telemetry-callback replay | 1 | 2912/2912 decoded frames. No callback was represented as a verified exposure; lost or degraded visual observations remained labeled. |
| EuRoC recorded-motion telemetry fixture | 1 | 28,712 reference rows drove 2,872 fixed-grid observations, including 145 injected omissions. ENU RMSE was 0.231, 0.226, and 0.260 m under the declared fixture, with no hardware claim. |
| Original EuRoC independent reference gate | 0 | 2912 estimates and 2871 independent matches. The original reference lacks coverage for 41 frames. The coverage gate and entire input were retained. |
| Independent TUM-VIE optical gate | 1 | 429/429 with 0.01894 m position RMSE and 0.29059 degrees attitude RMSE. The blank-frame fault left state unchanged and the exact retry passed. |
| Physical DJI flight acceptance | 0 | No physical DJI flight recording supplied for this batch. The [private capture and replay procedure](Docs/DeviceAcceptance/consumer-capture.md) is ready. |

The EuRoC original archive digest is
`a920fe5b5e69a6ad19b32f1cfaf90ac2f59d45dfd1ca18cc9722e07684ba45fa`.
The [ETH publisher record](https://doi.org/10.3929/ethz-b-000690084) states In Copyright - Non-Commercial Use Permitted.
The [TUM-VIE publisher](https://cvg.cit.tum.de/data/datasets/visual-inertial-event-dataset)
publishes the optical capture under CC BY 4.0. Its mocap-desk2 archive digest is
`621daebf66d40fbdffc1a0271d45906a2b4f4bb03fd6e872cd94432cbf298640`.

```sh
OPENBLAS_NUM_THREADS=1 audit-gate sequence-truth /path/to/V1_01_easy.zip
OPENBLAS_NUM_THREADS=1 audit-gate sequence-truth /path/to/mocap-desk2-vi_gt_data.tar.gz --capture mocap-desk2 --camera-calibration /path/to/camera-calibrationA.json --marker-calibration /path/to/mocap-imu-calibrationA.json
audit-gate capability-score
```

### Retained failure evidence and corrections

- Uncut H.264 replay first failed in the native OpenCV essential-matrix polynomial solver on degenerate matches. The solver now refuses unsupported geometry without terminating replay or fabricating a pose. The same sealed recording ran through the end.
- The first full local run reported one governance registration failure for the new capture-manifest entry. The capture boundary and responsibility were registered; the original check and its failure behavior were retained.
- The drifting-offset fixture first reported 160.0 ms against a 174.5 ms report-epoch offset, outside its declared interval. The report-epoch and uncertainty correction produced 174.111449 ms, sigma 8.647731 ms, and a 16.946023 ms confidence half-width. The 25 ms half-width cap remained unchanged.
- Two earlier hosted first trials accumulated 268.423 ms and 330.009 ms in the durable-commit segment, respectively. p99 was 247.810 ms with eight late slots on the [first run](https://github.com/hwspen7/AeroSpatial/actions/runs/50450162602/job/155666241989), and 303.013 ms with 14 late on the [second run](https://github.com/hwspen7/AeroSpatial/actions/runs/50450642049/job/155667749545). The other trials passed, and the unchanged worker also passed three block-backed ext4 trials on a separate host. The exact green workflow finishes setup filesystem writeback before starting the experiment; all three original timed trials and FULL durability remain in force.

```text
Python full regression: {"discovered":679,"errors":0,"expected":679,"expected_failures":0,"failures":0,"passed":true,"run":679,"skipped":0}
Targeted observations: {"discovered":15,"errors":0,"expected":15,"expected_failures":0,"failures":0,"passed":true,"run":15,"skipped":0}
Governance inventory: {"discovered":116,"documented":true,"drift":[],"missing":[],"passed":true,"platform_contract":true,"registered":116,"stale":[]}
Stage naming matches: 0
```

### Capability score command output

```json
{"categories":[{"category":"Runtime architecture","gates":[{"evidence":{"error":null,"exit_code":0,"result":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0}},"gate":"installed-interface-identity","status":1},{"evidence":{"error":null,"exit_code":0,"result":{"discovered":44,"errors":0,"expected":44,"expected_failures":0,"failures":0,"passed":true,"run":44,"skipped":0}},"gate":"camera-service-contract","status":1},{"evidence":{"error":null,"exit_code":0,"result":{"discovered":8,"errors":0,"expected":8,"expected_failures":0,"failures":0,"passed":true,"run":8,"skipped":0}},"gate":"host-sensor-contract","status":1},{"evidence":{"error":null,"exit_code":0,"result":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0}},"gate":"durable-host-example","status":1},{"evidence":{"error":null,"exit_code":0,"result":{"discovered":9,"errors":0,"expected":9,"expected_failures":0,"failures":0,"passed":true,"run":9,"skipped":0}},"gate":"required-suite-enforcement","status":1},{"evidence":{"error":null,"exit_code":0,"result":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0}},"gate":"independent-clock-ownership","status":1}],"passed":6,"score":15,"total":6,"weight":15},{"category":"Fusion and telemetry observations","gates":[{"evidence":{"error":null,"exit_code":0,"result":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0}},"gate":"telemetry-joint-observation","status":1},{"evidence":{"error":null,"exit_code":0,"result":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0}},"gate":"telemetry-delay-and-faults","status":1},{"evidence":{"error":null,"exit_code":0,"result":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0}},"gate":"telemetry-receipt-and-recovery","status":1},{"evidence":{"baseline":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0},"baseline_passed":true,"error":null,"failures":1,"injection":{"from":"INNOVATION_SIGMA = 3","to":"INNOVATION_SIGMA = float(\"inf\")"},"module":"consumer_fusion","mutant":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":1,"passed":false,"run":1,"skipped":0},"mutant_red":true,"mutation":"telemetry-innovation"},"gate":"telemetry-innovation-mutation","status":1},{"evidence":{"baseline":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0},"baseline_passed":true,"error":null,"failures":1,"injection":{"from":"effective_ns = sample.receipt_ns - round(m.delay_s * SECOND)","to":"effective_ns = sample.receipt_ns"},"module":"consumer_fusion","mutant":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":1,"passed":false,"run":1,"skipped":0},"mutant_red":true,"mutation":"telemetry-clock"},"gate":"telemetry-clock-mutation","status":1},{"evidence":{"baseline":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0},"baseline_passed":true,"error":null,"failures":1,"injection":{"from":"sample.sequence <= self._sequence or","to":"False or"},"module":"consumer_fusion","mutant":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":1,"passed":false,"run":1,"skipped":0},"mutant_red":true,"mutation":"telemetry-order"},"gate":"telemetry-order-mutation","status":1}],"passed":6,"score":20,"total":6,"weight":20},{"category":"Visual frontend and degradation","gates":[{"evidence":{"error":null,"exit_code":0,"result":{"discovered":8,"errors":0,"expected":8,"expected_failures":0,"failures":0,"passed":true,"run":8,"skipped":0}},"gate":"tracked-visual-suppression","status":1},{"evidence":{"error":null,"exit_code":0,"result":{"discovered":4,"errors":0,"expected":4,"expected_failures":0,"failures":0,"passed":true,"run":4,"skipped":0}},"gate":"visual-weak-texture","status":1},{"evidence":{"error":null,"exit_code":0,"result":{"discovered":3,"errors":0,"expected":3,"expected_failures":0,"failures":0,"passed":true,"run":3,"skipped":0}},"gate":"visual-parser-bounds","status":1},{"evidence":{"error":null,"exit_code":0,"result":{"discovered":20,"errors":0,"expected":20,"expected_failures":0,"failures":0,"passed":true,"run":20,"skipped":0}},"gate":"independent-public-method","status":1},{"evidence":{"error":null,"exit_code":0,"result":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0}},"gate":"consumer-video-without-exposure","status":1},{"evidence":{"error":null,"exit_code":0,"result":{"discovered":20,"errors":0,"expected":20,"expected_failures":0,"failures":0,"passed":true,"run":20,"skipped":0}},"gate":"camera-imu-input-quality","status":1}],"passed":6,"score":20,"total":6,"weight":20},{"category":"Backend optimization and loop closure","gates":[{"evidence":{"error":null,"exit_code":0,"result":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0}},"gate":"loop-reduces-residual","status":1},{"evidence":{"error":null,"exit_code":0,"result":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0}},"gate":"invalid-loop-rollback","status":1},{"evidence":{"error":null,"exit_code":0,"result":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0}},"gate":"optimizer-error-isolation","status":1},{"evidence":{"error":null,"exit_code":0,"result":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0}},"gate":"loop-baseline-preservation","status":1},{"evidence":{"error":null,"exit_code":0,"result":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0}},"gate":"optimizer-stale-results","status":1},{"evidence":{"error":null,"exit_code":0,"result":{"discovered":13,"errors":0,"expected":13,"expected_failures":0,"failures":0,"passed":true,"run":13,"skipped":0}},"gate":"map-transaction-rollback","status":1}],"passed":6,"score":15,"total":6,"weight":15},{"category":"Mapping and geospatial alignment","gates":[{"evidence":{"error":null,"exit_code":0,"result":{"discovered":5,"errors":0,"expected":5,"expected_failures":0,"failures":0,"passed":true,"run":5,"skipped":0}},"gate":"surveyed-cross-rig-alignment","status":1},{"evidence":{"error":null,"exit_code":0,"result":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0}},"gate":"metric-map-closure","status":1},{"evidence":{"error":null,"exit_code":0,"result":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0}},"gate":"map-catalog-ambiguity","status":1},{"evidence":{"error":null,"exit_code":0,"result":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0}},"gate":"map-false-place-rejection","status":1},{"evidence":{"error":null,"exit_code":0,"result":{"discovered":2,"errors":0,"expected":2,"expected_failures":0,"failures":0,"passed":true,"run":2,"skipped":0}},"gate":"map-capacity-and-archive-rejection","status":1},{"evidence":{"error":null,"exit_code":0,"result":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0}},"gate":"map-registration-holdout","status":1}],"passed":6,"score":15,"total":6,"weight":15},{"category":"Calibration and time offset","gates":[{"evidence":{"error":null,"exit_code":0,"result":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0}},"gate":"clock-offset-and-jitter","status":1},{"evidence":{"error":null,"exit_code":0,"result":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0}},"gate":"clock-step-and-ambiguity","status":1},{"evidence":{"baseline":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0},"baseline_passed":true,"error":null,"failures":1,"injection":{"from":"if np.sqrt(np.mean(y*y)) <= NOISE:","to":"if False:"},"module":"callback_alignment","mutant":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":1,"passed":false,"run":1,"skipped":0},"mutant_red":true,"mutation":"clock-excitation"},"gate":"clock-excitation-mutation","status":1},{"evidence":{"baseline":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0},"baseline_passed":true,"error":null,"failures":1,"injection":{"from":"if np.min(objectives[outer])-objectives[best] <= CHI_SQUARE:","to":"if False:"},"module":"callback_alignment","mutant":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":1,"passed":false,"run":1,"skipped":0},"mutant_red":true,"mutation":"clock-confidence"},"gate":"clock-confidence-mutation","status":1},{"evidence":{"baseline":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0},"baseline_passed":true,"error":null,"failures":1,"injection":{"from":"if self._last is not None and any(abs(current-prior) >= PERIOD\n                                          for prior in (self._last, *recent)):","to":"if False:"},"module":"callback_alignment","mutant":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":1,"passed":false,"run":1,"skipped":0},"mutant_red":true,"mutation":"clock-discontinuity"},"gate":"clock-discontinuity-mutation","status":1},{"evidence":{"error":null,"exit_code":0,"result":{"discovered":2,"errors":0,"expected":2,"expected_failures":0,"failures":0,"passed":true,"run":2,"skipped":0}},"gate":"inertial-clock-compatibility","status":1}],"passed":6,"score":10,"total":6,"weight":10},{"category":"Robustness and graceful degradation","gates":[{"evidence":{"error":null,"exit_code":0,"result":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0}},"gate":"moving-extrinsic-solves-body-orientation","status":1},{"evidence":{"error":null,"exit_code":0,"result":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0}},"gate":"moving-extrinsic-gap-and-reconnect","status":1},{"evidence":{"baseline":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0},"baseline_passed":true,"error":null,"failures":1,"injection":{"from":"if last-first > MAX_BRACKET_NS or now_ns-(first+self._delay) > MAX_AGE_NS:","to":"if now_ns-(first+self._delay) > MAX_AGE_NS:"},"module":"moving_mount","mutant":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":1,"passed":false,"run":1,"skipped":0},"mutant_red":true,"mutation":"mount-staleness"},"gate":"mount-staleness-mutation","status":1},{"evidence":{"baseline":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0},"baseline_passed":true,"error":null,"failures":1,"injection":{"from":"body_from_camera = self._body_from_mount @ relative @ self._mount_from_camera","to":"body_from_camera = relative"},"module":"moving_mount","mutant":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":1,"passed":false,"run":1,"skipped":0},"mutant_red":true,"mutation":"mount-calibration"},"gate":"mount-calibration-mutation","status":1},{"evidence":{"baseline":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":0,"passed":true,"run":1,"skipped":0},"baseline_passed":true,"error":null,"failures":1,"injection":{"from":"if sigma > self._maximum_sigma:","to":"if False:"},"module":"moving_mount","mutant":{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failures":1,"passed":false,"run":1,"skipped":0},"mutant_red":true,"mutation":"mount-uncertainty"},"gate":"mount-uncertainty-mutation","status":1},{"evidence":{"error":null,"exit_code":0,"result":{"discovered":25,"errors":0,"expected":25,"expected_failures":0,"failures":0,"passed":true,"run":25,"skipped":0}},"gate":"bounded-work-on-deadline","status":1}],"passed":6,"score":5,"total":6,"weight":5}],"maximum":100,"passed":true,"total_score":100}
```

## Aerial optical frontend acceptance

Exact source: [`fea8d9c92a373322524fcec67da33f3945f25fd0`](https://github.com/hwspen7/AeroSpatial/commit/fea8d9c92a373322524fcec67da33f3945f25fd0). The source ran from a clean checkout with locked Python dependencies and a clean Release build. The original scorecard commands, expected outputs and weights stayed frozen.

The limits were committed before implementation at [`e0d5b6d`](https://github.com/hwspen7/AeroSpatial/commit/e0d5b6dcc06afbb82d900df0ce962bf2156efb70) and [`bd5310d`](https://github.com/hwspen7/AeroSpatial/commit/bd5310d7d69f3fedab8ee6739a0cef76e8af480a). The compressed replay implementation is [`54455a2`](https://github.com/hwspen7/AeroSpatial/commit/54455a2e489d79b482b8d1d5fe226a1f63e55d23), the rolling readout is [`afde2b7`](https://github.com/hwspen7/AeroSpatial/commit/afde2b7284f8b22be17c8eee9f866eaae94df170), and surveyed ground displacement is [`728f57e`](https://github.com/hwspen7/AeroSpatial/commit/728f57ec08d2ba175e42464c5b3f7223646c2ccc).

| Gate | 0 or 1 | Evidence |
| --- | :---: | --- |
| H.264 bitrate, keyframe interval and receipt jitter | 1 | Four independently probed real libx264 targets plus raw baseline passed; injected receipts span 68–92 ms. |
| Rolling-shutter compensation and refusal | 1 | Four tests. For either scan direction, RMS fell from 8.687639324 px to below 0.000000001 px. Translation residual was 0.408869037 px against a 1.457385901 px bound. Both injections went red. |
| Certified ground scale and planar observability | 1 | Eight tests. A 120 m camera height fixture measured 0.008917301 m horizontal displacement error against a 0.15 m budget. Inadmissible baselines and uncertified ground produce no metre displacement. |
| Weak texture, rapid motion, lighting change and moving objects | 1 | Eight raw/encoded cases passed; measured coverage and errors follow. |
| Passive timeout, reconnect and optional height | 1 | 17/17 targeted tests. Rejection preserves exact retry; obsolete row-readout is refused; surveyed scale recovers after one missing height. |
| [Foundation CI](https://github.com/hwspen7/AeroSpatial/actions/runs/50453991217) | 1 | 17/17 exact jobs; published Linux, Windows and macOS entries passed. |
| [iPhone simulator](https://github.com/hwspen7/AeroSpatial/actions/runs/50453991230/job/155678325639) | 1 | 23/23, zero failures, `TEST SUCCEEDED`. |
| [DJI SDK compilation](https://github.com/hwspen7/AeroSpatial/actions/runs/50453991224) | 1 | Exact linked iOS compilation. |
| [Unsigned SDK assets](https://github.com/hwspen7/AeroSpatial/actions/runs/50453991352) | 1 | Three packaging environments; no signature or public release was produced. |
| Python and native regression | 1 | 704/704 Python with zero errors/failures/skips; native CTest 44/44. |
| Repository naming and English | 1 | Entire tracked tree passed; naming matches: 0. |
| Full public EuRoC H.264 replay integrity | 1 | 2912/2912 decoded frames, 2911 attempted pairs, 570 accepted. Independent pose reference opened after freezing estimates. |
| Original full EuRoC independent coverage | 0 | 2871/2912 reference frames; 41 absent in the archive. Input and frozen coverage rule unchanged. |
| Independent TUM-VIE optical accuracy | 1 | 429/429; 0.01894 m position RMSE, 0.29059 degrees attitude RMSE; blank-frame rollback and exact retry passed. |
| Physical DJI flight | 0 | No physical recording supplied. [Passive capture and field verification](Docs/DeviceAcceptance/consumer-capture.md) are available. |

### Independent replay measurements

Position is measured as a unit-baseline direction chord, without metres. Angle is the geodesic attitude error. Rejected pairs contribute to coverage. Feature success is the median fraction of surviving visual associations.

| Scenario | Target / measured kbit/s; GOP | Accepted pairs | Pair coverage floor | Feature success | Position p95 | Attitude p95 (deg) | 0 or 1 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | :---: |
| compression | Raw | 29/30 | 75% | 86.93% | 0.1272 | 0.5526 | 1 |
| compression | 150 / 196.790; 5 | 26/30 | 75% | 71.61% | 0.5575 | 1.4250 | 1 |
| compression | 150 / 173.151; 20 | 28/30 | 75% | 81.57% | 0.3137 | 0.7804 | 1 |
| compression | 600 / 771.597; 5 | 30/30 | 75% | 87.08% | 0.1644 | 0.4127 | 1 |
| compression | 600 / 674.870; 20 | 30/30 | 75% | 87.76% | 0.1712 | 0.6577 | 1 |
| weak-texture | Raw | 21/30 | 25% | 61.52% | 0.2934 | 0.9978 | 1 |
| weak-texture | 150 / 173.440; 5 | 17/30 | 25% | 66.71% | 0.3483 | 1.0820 | 1 |
| rapid-motion | Raw | 30/30 | 50% | 70.31% | 0.1222 | 0.6471 | 1 |
| rapid-motion | 150 / 195.943; 5 | 30/30 | 50% | 63.88% | 0.3113 | 1.5141 | 1 |
| lighting-change | Raw | 30/30 | 75% | 83.45% | 0.2535 | 0.9829 | 1 |
| lighting-change | 150 / 192.599; 5 | 24/30 | 75% | 66.79% | 0.3124 | 1.2865 | 1 |
| moving-objects | Raw | 28/30 | 75% | 82.31% | 0.2527 | 0.6785 | 1 |
| moving-objects | 150 / 202.452; 5 | 26/30 | 75% | 73.02% | 0.5545 | 1.5167 | 1 |

The frozen ceilings are position median 0.52 and p95 1.00, and attitude median 3 degrees and p95 6 degrees. A metric result requires independently certified ground datum, height, attitude, usable parallax and a characterized shutter. Takeoff-relative altitude alone supplies no ground datum. For embedded hosts, `PassiveCameraEngine.frame` accepts a synchronized `GroundConstraint` and a calibrated `ReadoutConstraint`; retain shutter calibration and orientation source epoch with the frame. The default consumer replay has no verified exposure or shutter metadata, so its optical displacement is never published in metres.

### Clean checkout command output

```text
python Scripts/check-layout.py
Layout OK: shallow folders, dynamic C++ registration, Python imports, Markdown links and English text checks verified.
python Scripts/Validation/check-descriptive-naming.py
Stage naming matches: 0
python Scripts/Distribution/check-software-and-data-manifest.py
{"asset_count": 13, "binary_evidence": [], "external_asset_count": 5, "platform_count": 4, "software_count": 41}
python -m aerospatial_tools.Validation.audit_gate governance-inventory
{"discovered": 116, "documented": true, "drift": [], "missing": [], "passed": true, "platform_contract": true, "registered": 116, "stale": []}
ctest --test-dir BUILD --output-on-failure
100% tests passed out of 44
python Scripts/Validation/run-regression-suite.py all
{"discovered":704,"errors":0,"expected":704,"expected_failures":0,"failures":0,"passed":true,"run":704,"skipped":0}
Hosted exact iPhone simulator: Executed 23 tests, with 0 failures (0 unexpected).
Hosted exact iPhone simulator: ** TEST SUCCEEDED **
python -m aerospatial_tools.Validation.audit_gate strict-tests --expected-count 17 ToolkitTests.Observation.test_aerial_frontend ToolkitTests.Observation.test_consumer_observations ToolkitTests.Observation.test_consumer_recording
{"discovered": 17, "errors": 0, "expected": 17, "expected_failures": 0, "failures": 0, "passed": true, "run": 17, "skipped": 0}
```

### Public source and full-sequence commands

The [ETH publisher](https://doi.org/10.3929/ethz-b-000690084) lists [non-commercial use rights](https://rightsstatements.org/page/InC-NC/1.0/). The [TUM-VIE publisher](https://cvg.cit.tum.de/data/datasets/visual-inertial-event-dataset) lists CC BY 4.0. Original archives and re-encoded footage remain outside the repository. FFmpeg and libx264 are build-time test tools outside the SDK.
In the public stress recording at 150,771 bit/s, median reference movement was 0.02374 m and pair coverage was 19.58%. Accepted pairs had 3.712 degrees p95 attitude error and 1.8894 p95 unit-baseline position error. That public position diagnostic is outside the synthetic ceiling; successful transport therefore does not certify public trajectory accuracy or physical DJI performance.

```sh
set -eu
export OPENBLAS_NUM_THREADS=1
w="$(mktemp -d)"
curl -fL --retry 3 https://www.research-collection.ethz.ch/server/api/core/bitstreams/02ecda9a-298f-498b-970c-b7c44334d880/content -o "$w/vicon_room1.zip"
(cd "$w" && echo "5ce06b405827e453a82523d3ca9c2fd0  vicon_room1.zip" | md5sum -c -)
unzip -p "$w/vicon_room1.zip" vicon_room1/V1_01_easy/V1_01_easy.zip > "$w/V1_01_easy.zip"
(cd "$w" && echo "a920fe5b5e69a6ad19b32f1cfaf90ac2f59d45dfd1ca18cc9722e07684ba45fa  V1_01_easy.zip" | sha256sum -c -)
python -m aerospatial_tools.Validation.audit_gate aerial-video-robustness
python -m aerospatial_tools.VisualQualification.public_aerial_replay "$w/V1_01_easy.zip"
# The original independent-coverage gate records zero for the missing reference.
if python -m aerospatial_tools.Validation.audit_gate sequence-truth "$w/V1_01_easy.zip"; then exit 1; else test "$?" = 1; fi
t=https://tumevent-vi.vision.in.tum.de
curl -fL --retry 3 "$t/mocap-desk2/mocap-desk2-vi_gt_data.tar.gz" -o "$w/mocap-desk2-vi_gt_data.tar.gz"
curl -fL --retry 3 "$t/camera-calibrationA.json" -o "$w/camera-calibrationA.json"
curl -fL --retry 3 "$t/mocap-imu-calibrationA.json" -o "$w/mocap-imu-calibrationA.json"
cat <<'SHA256' | (cd "$w" && sha256sum -c -)
621daebf66d40fbdffc1a0271d45906a2b4f4bb03fd6e872cd94432cbf298640  mocap-desk2-vi_gt_data.tar.gz
fe69f9fc82c43a3fb3f7beac17a7177b4cc397f4c1386003020a7b7a11abcebc  camera-calibrationA.json
a2d59e41fc0fa034f4eda3909e434f97e34f7e0b4e1f98ceaf9e9b405917b713  mocap-imu-calibrationA.json
SHA256
python -m aerospatial_tools.Validation.audit_gate sequence-truth "$w/mocap-desk2-vi_gt_data.tar.gz" --capture mocap-desk2 --camera-calibration "$w/camera-calibrationA.json" --marker-calibration "$w/mocap-imu-calibrationA.json"
```

```json
{"accepted_pairs": 570, "accepted_pairs_missing_reference": 0, "attempted_pairs": 2911, "attitude_error_deg": {"median": 1.2906913619666227, "p95": 3.7124499351695244, "rmse": 2.0971653828488}, "bitstream_sha256": "53220ac020b75ec0cde6cc4abd7bd14deba84a333b1384a7ebdb0b4f1a0ef00e", "codec": "h264", "container_presentation_timestamps": "constant rate for codec packing; original acquisition frontier retained separately", "decoded_frames": 2912, "estimate_sha256_before_reference_access": "aaa2d60fea9938863619056639754068ce704dde50e827270b30e9916956ae4d", "feature_tracking_success_rate": {"median": 0.5345454545454545, "p95": 0.9804943392965171, "rmse": 0.5859742790044737}, "hardware_attested": false, "host_receipt": "synthetic 80 ms bounded \u00b112 ms jitter on publisher exposure frontier", "image_source": "left camera rectified with publisher calibration", "independent_reference_complete": false, "inlier_fraction": {"median": 0.41073512252042005, "p95": 0.9522801606359195, "rmse": 0.5255998304962263}, "input_archive_sha256": "a920fe5b5e69a6ad19b32f1cfaf90ac2f59d45dfd1ca18cc9722e07684ba45fa", "keyframe_interval_frames": 5, "keyframes": 583, "measured_bitrate_bps": 150771, "missing_reference_frame_indices": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 2892, 2893, 2894, 2895, 2896, 2897, 2898, 2899, 2900, 2901, 2902, 2903, 2904, 2905, 2906, 2907, 2908, 2909, 2910, 2911], "pairs_without_reference_translation_baseline": 0, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "publisher_reference_baseline_m": {"median": 0.023743522545462026, "p95": 0.03978038218302798, "rmse": 0.026378348125286135}, "publisher_url": "https://doi.org/10.3929/ethz-b-000690084", "reference_frames": 2871, "reference_pairs_missing": 41, "reference_pairs_scored": 570, "reference_source": "publisher Vicon/IMU smoother; unopened by tracker", "rejections": {"lost:no-distributed-majority": 958, "planar:unconstrained-homography": 766, "rotation-only:translation-below-pixel-observability": 617}, "relative_position_error_unit_baseline": {"median": 0.7682686724129169, "p95": 1.8894142867742936, "rmse": 1.0311471133646668}, "replay_integrity": true, "rights": "In Copyright \u2013 Non-Commercial Use Permitted", "source": "Vicon Room 1 01 easy", "source_frames": 2912, "source_timestamp_first_ns": "1403715273262142976", "source_timestamp_frontier_sha256": "6c42419d6ecedda7900bd0e6f786debe726f790f8cb8139de3c3d680a42d00c9", "source_timestamp_last_ns": "1403715418812143104", "target_bitrate_bps": 150000, "tracking_success_rate": 0.19580900034352455, "translation_pairs_scored": 570}
{"attitude_rmse_deg": 4.09369417287735, "checks": {"attitude": true, "coverage": false, "position": true, "relative_attitude": true, "relative_position": true}, "coverage": 0.9859203296703297, "covered_frames": 2871, "estimate_sha256_before_reference_access": "516b2e1d7024861e57fd5216bc01a2b61bf50766886e88fb1a287e68dde3cf21", "estimated_frames": 2912, "expected_frames": 2912, "failure": null, "first_losses": [], "gauge": "post-estimation first-frame translation and yaw only, fixed metric scale", "hardware_attested": false, "input_archive_sha256": "a920fe5b5e69a6ad19b32f1cfaf90ac2f59d45dfd1ca18cc9722e07684ba45fa", "limits": {"attitude_rmse_deg": 5.0, "coverage": 1.0, "position_rmse_m": 0.25, "relative_attitude_p95_deg": 4.0, "relative_position_p95_m": 0.15}, "loss_recovery": {"passed": true, "reason": "lost tracks", "retry_exact": true, "state_unchanged": true}, "lost_frames": 0, "passed": false, "position_rmse_m": 0.2433768067461738, "reference_frames": 2871, "reference_source": "publisher-vicon-imu-smoother", "rejected_right_only_timestamps_ns": [], "relative_attitude_p95_deg": 0.977192595431135, "relative_pair_count": 2851, "relative_position_p95_m": 0.07936047931004264, "sequence": "Vicon Room 1 01 easy", "startup": {"accepted": true, "mode": "metric stereo/inertial motion", "stationary_failure": "inertial startup must be stationary; refusing to guess velocity or gravity"}}
{"attitude_rmse_deg": 0.2905879992004828, "camera_calibration_sha256": "fe69f9fc82c43a3fb3f7beac17a7177b4cc397f4c1386003020a7b7a11abcebc", "checks": {"attitude": true, "coverage": true, "position": true, "relative_attitude": true, "relative_position": true}, "coverage": 1.0, "covered_frames": 429, "estimate_sha256_before_reference_access": "b2ad483715afe6b0e0cfee3e4f34c5082364e6f5b4b1e47aac51edd7890b0403", "estimated_frames": 429, "expected_frames": 429, "failure": null, "first_losses": [], "hardware_attested": false, "input_archive_sha256": "621daebf66d40fbdffc1a0271d45906a2b4f4bb03fd6e872cd94432cbf298640", "limits": {"attitude_rmse_deg": 5.0, "coverage": 1.0, "position_rmse_m": 0.25, "relative_attitude_p95_deg": 4.0, "relative_position_p95_m": 0.15}, "loss_recovery": {"passed": true, "reason": "lost tracks", "retry_exact": true, "state_unchanged": true}, "marker_calibration_sha256": "a2d59e41fc0fa034f4eda3909e434f97e34f7e0b4e1f98ceaf9e9b405917b713", "passed": true, "position_rmse_m": 0.018941112659107966, "reference_frames": 429, "relative_attitude_p95_deg": 0.2868021684036487, "relative_pair_count": 255, "relative_position_p95_m": 0.00866582357141125, "sequence": "TUM-VIE mocap-desk2", "startup": {"accepted": true, "mode": "metric stereo/inertial motion", "stationary_failure": "inertial startup must be stationary; refusing to guess velocity or gravity"}}
```

### Retained failures and corrections

- Raw periodic tracks incorrectly supported a nonplanar solution. The reciprocal patch check rejects the aliases. A wider cheirality-only trial reached 1.9315 for the weak-texture p95 position chord. The frozen rejection survived, and a bounded independent essential hypothesis improved the result.
- The original asset build rejected the stale workflow-input inventory with `workflow input declarations differ`; the first clean full local run logged seven related failures. All codec installation commands and both test-only components are now recorded. The original checks stayed enabled.
- An expired first observation returned `initial` rather than `timeout`; a missing preceding height caused an `invalid` result even when a valid optical pair arrived. Tests failed before correction; the same receipt can now be retried and height acquisition does not stall the optical path.

### Frozen capability gate results

| Gate | 0 or 1 | Evidence |
| --- | :---: | --- |
| installed-interface-identity | 1 | Exit 0; 1/1 executed; 0 skipped. |
| camera-service-contract | 1 | Exit 0; 44/44 executed; 0 skipped. |
| host-sensor-contract | 1 | Exit 0; 8/8 executed; 0 skipped. |
| durable-host-example | 1 | Exit 0; 1/1 executed; 0 skipped. |
| required-suite-enforcement | 1 | Exit 0; 9/9 executed; 0 skipped. |
| independent-clock-ownership | 1 | Exit 0; 1/1 executed; 0 skipped. |
| telemetry-joint-observation | 1 | Exit 0; 1/1 executed; 0 skipped. |
| telemetry-delay-and-faults | 1 | Exit 0; 1/1 executed; 0 skipped. |
| telemetry-receipt-and-recovery | 1 | Exit 0; 1/1 executed; 0 skipped. |
| telemetry-innovation-mutation | 1 | Baseline green; 1 assertion failure after explicit source mutation; zero errors or skips. |
| telemetry-clock-mutation | 1 | Baseline green; 1 assertion failure after explicit source mutation; zero errors or skips. |
| telemetry-order-mutation | 1 | Baseline green; 1 assertion failure after explicit source mutation; zero errors or skips. |
| tracked-visual-suppression | 1 | Exit 0; 8/8 executed; 0 skipped. |
| visual-weak-texture | 1 | Exit 0; 4/4 executed; 0 skipped. |
| visual-parser-bounds | 1 | Exit 0; 3/3 executed; 0 skipped. |
| independent-public-method | 1 | Exit 0; 20/20 executed; 0 skipped. |
| consumer-video-without-exposure | 1 | Exit 0; 1/1 executed; 0 skipped. |
| camera-imu-input-quality | 1 | Exit 0; 20/20 executed; 0 skipped. |
| aerial-coded-motion-matrix | 1 | Exit 0; 13/13 executed; 0 skipped. |
| aerial-geometric-observability | 1 | Exit 0; 4/4 executed; 0 skipped. |
| coded-fixture-provenance | 1 | Exit 0; 6/6 executed; 0 skipped. |
| loop-reduces-residual | 1 | Exit 0; 1/1 executed; 0 skipped. |
| invalid-loop-rollback | 1 | Exit 0; 1/1 executed; 0 skipped. |
| optimizer-error-isolation | 1 | Exit 0; 1/1 executed; 0 skipped. |
| loop-baseline-preservation | 1 | Exit 0; 1/1 executed; 0 skipped. |
| optimizer-stale-results | 1 | Exit 0; 1/1 executed; 0 skipped. |
| map-transaction-rollback | 1 | Exit 0; 13/13 executed; 0 skipped. |
| surveyed-cross-rig-alignment | 1 | Exit 0; 5/5 executed; 0 skipped. |
| metric-map-closure | 1 | Exit 0; 1/1 executed; 0 skipped. |
| map-catalog-ambiguity | 1 | Exit 0; 1/1 executed; 0 skipped. |
| map-false-place-rejection | 1 | Exit 0; 1/1 executed; 0 skipped. |
| map-capacity-and-archive-rejection | 1 | Exit 0; 2/2 executed; 0 skipped. |
| map-registration-holdout | 1 | Exit 0; 1/1 executed; 0 skipped. |
| certified-low-parallax-ground-scale | 1 | Exit 0; 8/8 executed; 0 skipped. |
| uncertified-plane-fault | 1 | Baseline green; 1 assertion failure after explicit source mutation; zero errors or skips. |
| clock-offset-and-jitter | 1 | Exit 0; 1/1 executed; 0 skipped. |
| clock-step-and-ambiguity | 1 | Exit 0; 1/1 executed; 0 skipped. |
| clock-excitation-mutation | 1 | Baseline green; 1 assertion failure after explicit source mutation; zero errors or skips. |
| clock-confidence-mutation | 1 | Baseline green; 1 assertion failure after explicit source mutation; zero errors or skips. |
| clock-discontinuity-mutation | 1 | Baseline green; 1 assertion failure after explicit source mutation; zero errors or skips. |
| inertial-clock-compatibility | 1 | Exit 0; 2/2 executed; 0 skipped. |
| calibrated-row-scan | 1 | Exit 0; 4/4 executed; 0 skipped. |
| rolling-scan-direction-fault | 1 | Baseline green; 1 assertion failure after explicit source mutation; zero errors or skips. |
| moving-extrinsic-solves-body-orientation | 1 | Exit 0; 1/1 executed; 0 skipped. |
| moving-extrinsic-gap-and-reconnect | 1 | Exit 0; 1/1 executed; 0 skipped. |
| mount-staleness-mutation | 1 | Baseline green; 1 assertion failure after explicit source mutation; zero errors or skips. |
| mount-calibration-mutation | 1 | Baseline green; 1 assertion failure after explicit source mutation; zero errors or skips. |
| mount-uncertainty-mutation | 1 | Baseline green; 1 assertion failure after explicit source mutation; zero errors or skips. |
| bounded-work-on-deadline | 1 | Exit 0; 25/25 executed; 0 skipped. |
| rolling-residual-budget-fault | 1 | Baseline green; 1 assertion failure after explicit source mutation; zero errors or skips. |

Command: `python -m aerospatial_tools.Validation.audit_gate capability-score`.
Score: 100/100; 50/50 gates. All 12 isolated source faults went red (24% of gates).

```json
{"categories": [{"category": "Runtime architecture", "gates": [{"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "installed-interface-identity", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 44, "errors": 0, "expected": 44, "expected_failures": 0, "failures": 0, "passed": true, "run": 44, "skipped": 0}}, "gate": "camera-service-contract", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 8, "errors": 0, "expected": 8, "expected_failures": 0, "failures": 0, "passed": true, "run": 8, "skipped": 0}}, "gate": "host-sensor-contract", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "durable-host-example", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 9, "errors": 0, "expected": 9, "expected_failures": 0, "failures": 0, "passed": true, "run": 9, "skipped": 0}}, "gate": "required-suite-enforcement", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "independent-clock-ownership", "status": 1}], "passed": 6, "score": 15.0, "total": 6, "weight": 15}, {"category": "Fusion and telemetry observations", "gates": [{"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "telemetry-joint-observation", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "telemetry-delay-and-faults", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "telemetry-receipt-and-recovery", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "INNOVATION_SIGMA = 3", "to": "INNOVATION_SIGMA = float(\"inf\")"}, "module": "consumer_fusion", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "telemetry-innovation"}, "gate": "telemetry-innovation-mutation", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "effective_ns = sample.receipt_ns - round(m.delay_s * SECOND)", "to": "effective_ns = sample.receipt_ns"}, "module": "consumer_fusion", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "telemetry-clock"}, "gate": "telemetry-clock-mutation", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "sample.sequence <= self._sequence or", "to": "False or"}, "module": "consumer_fusion", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "telemetry-order"}, "gate": "telemetry-order-mutation", "status": 1}], "passed": 6, "score": 20.0, "total": 6, "weight": 20}, {"category": "Visual frontend and degradation", "gates": [{"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 8, "errors": 0, "expected": 8, "expected_failures": 0, "failures": 0, "passed": true, "run": 8, "skipped": 0}}, "gate": "tracked-visual-suppression", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 4, "errors": 0, "expected": 4, "expected_failures": 0, "failures": 0, "passed": true, "run": 4, "skipped": 0}}, "gate": "visual-weak-texture", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 3, "errors": 0, "expected": 3, "expected_failures": 0, "failures": 0, "passed": true, "run": 3, "skipped": 0}}, "gate": "visual-parser-bounds", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 20, "errors": 0, "expected": 20, "expected_failures": 0, "failures": 0, "passed": true, "run": 20, "skipped": 0}}, "gate": "independent-public-method", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "consumer-video-without-exposure", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 20, "errors": 0, "expected": 20, "expected_failures": 0, "failures": 0, "passed": true, "run": 20, "skipped": 0}}, "gate": "camera-imu-input-quality", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"cases": [{"accepted_pairs": 29, "attitude_error_deg": {"median": 0.0824712917908779, "p95": 0.5526050634267281, "rmse": 0.22691462509724664}, "checks": {"attitude": true, "position": true, "tracking_success": true}, "expected_pairs": 30, "frames": 31, "minimum_tracking_success_rate": 0.75, "passed": true, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "receipt_delay_ns_max": 92000000, "receipt_delay_ns_min": 68000000, "rejections": {"unconstrained-homography": 1}, "relative_position_error_unit_baseline": {"median": 0.043068797170983095, "p95": 0.1272027984718665, "rmse": 0.0659164283750789}, "scenario": "compression", "stream": "raw", "track_quality": {"candidate_tracks": {"median": 1032.5, "p95": 1112.1, "rmse": 1030.1192325810316}, "feature_tracking_success_rate": {"median": 0.8692903868031854, "p95": 0.936756844567666, "rmse": 0.8718548052691235}, "inlier_fraction": {"median": 0.95964844268065, "p95": 0.9912353404133347, "rmse": 0.9286012480138978}, "inlier_tracks": {"median": 990.5, "p95": 1087.75, "rmse": 956.399567823686}, "occupied_cells": {"median": 24.0, "p95": 24.0, "rmse": 24.0}}, "tracking_success_rate": 0.9666666666666667}, {"accepted_pairs": 26, "attitude_error_deg": {"median": 0.37224757760222854, "p95": 1.4249615055813527, "rmse": 0.7039870628799787}, "bitstream_sha256": "22bf774f3109fb030bcdb0e1a52cfdd9505db7a588edfc6509f75c82236618ac", "checks": {"attitude": true, "position": true, "tracking_success": true}, "codec": "h264", "delta_from_raw": {"attitude_error_deg_median": 0.2897762858113506, "feature_tracking_success_rate_median": -0.15323979906179153, "pair_tracking_success_rate": -0.09999999999999998, "relative_position_error_unit_baseline_median": 0.11362164180066624}, "expected_pairs": 30, "frames": 31, "keyframe_indices": [0, 5, 10, 15, 20, 25, 30], "keyframe_interval_frames": 5, "measured_bitrate_bps": 196790, "minimum_tracking_success_rate": 0.75, "passed": true, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "receipt_delay_ns_max": 92000000, "receipt_delay_ns_min": 68000000, "rejections": {"no-distributed-majority": 4}, "relative_position_error_unit_baseline": {"median": 0.15669043897164933, "p95": 0.557450030775822, "rmse": 0.28496001993670345}, "scenario": "compression", "stream": "h264", "target_bitrate_bps": 150000, "track_quality": {"candidate_tracks": {"median": 856.0, "p95": 1096.4, "rmse": 838.8134476747497}, "feature_tracking_success_rate": {"median": 0.7160505877413939, "p95": 0.9136666666666666, "rmse": 0.7023117299358871}, "inlier_fraction": {"median": 0.6899019917245248, "p95": 0.8746774430942776, "rmse": 0.6755462790130119}, "inlier_tracks": {"median": 581.5, "p95": 847.4999999999998, "rmse": 579.9447962234567}, "occupied_cells": {"median": 24.0, "p95": 24.0, "rmse": 21.87007087322764}}, "tracking_success_rate": 0.8666666666666667}, {"accepted_pairs": 28, "attitude_error_deg": {"median": 0.3052987933447271, "p95": 0.7804069998023534, "rmse": 0.4215098670092709}, "bitstream_sha256": "cfdbe671955c19ce465d2d8709ef57158ece0ed65284587b20ae96a7d15c9c74", "checks": {"attitude": true, "position": true, "tracking_success": true}, "codec": "h264", "delta_from_raw": {"attitude_error_deg_median": 0.2228275015538492, "feature_tracking_success_rate_median": -0.053610781906134775, "pair_tracking_success_rate": -0.033333333333333326, "relative_position_error_unit_baseline_median": 0.08875318495936148}, "expected_pairs": 30, "frames": 31, "keyframe_indices": [0, 20], "keyframe_interval_frames": 20, "measured_bitrate_bps": 173151, "minimum_tracking_success_rate": 0.75, "passed": true, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "receipt_delay_ns_max": 92000000, "receipt_delay_ns_min": 68000000, "rejections": {"no-distributed-majority": 2}, "relative_position_error_unit_baseline": {"median": 0.13182198213034457, "p95": 0.3136750133416612, "rmse": 0.17600945759368614}, "scenario": "compression", "stream": "h264", "target_bitrate_bps": 150000, "track_quality": {"candidate_tracks": {"median": 978.0, "p95": 1082.1499999999999, "rmse": 968.0930223898941}, "feature_tracking_success_rate": {"median": 0.8156796048970506, "p95": 0.9017916666666667, "rmse": 0.8077046640667701}, "inlier_fraction": {"median": 0.7943549540347293, "p95": 0.9496732995214527, "rmse": 0.7797041427605441}, "inlier_tracks": {"median": 790.5, "p95": 1002.65, "rmse": 759.7382005226099}, "occupied_cells": {"median": 24.0, "p95": 24.0, "rmse": 23.29162939770423}}, "tracking_success_rate": 0.9333333333333333}, {"accepted_pairs": 30, "attitude_error_deg": {"median": 0.16353308619420331, "p95": 0.4126817225725994, "rmse": 0.23225814578979076}, "bitstream_sha256": "57702146608fc703198c8197ee1882d75142dee2dfccf1410eed9d5f99ac54c6", "checks": {"attitude": true, "position": true, "tracking_success": true}, "codec": "h264", "delta_from_raw": {"attitude_error_deg_median": 0.08106179440332542, "feature_tracking_success_rate_median": 0.0015429465301479706, "pair_tracking_success_rate": 0.033333333333333326, "relative_position_error_unit_baseline_median": 0.029794766557516936}, "expected_pairs": 30, "frames": 31, "keyframe_indices": [0, 5, 10, 15, 20, 25, 30], "keyframe_interval_frames": 5, "measured_bitrate_bps": 771597, "minimum_tracking_success_rate": 0.75, "passed": true, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "receipt_delay_ns_max": 92000000, "receipt_delay_ns_min": 68000000, "rejections": {}, "relative_position_error_unit_baseline": {"median": 0.07286356372850003, "p95": 0.1644117866795963, "rmse": 0.09394245793727171}, "scenario": "compression", "stream": "h264", "target_bitrate_bps": 600000, "track_quality": {"candidate_tracks": {"median": 1042.0, "p95": 1120.95, "rmse": 1043.5419333532634}, "feature_tracking_success_rate": {"median": 0.8708333333333333, "p95": 0.9344740408673895, "rmse": 0.8744016955872118}, "inlier_fraction": {"median": 0.9553555774962399, "p95": 0.9914881853801591, "rmse": 0.9140711814390186}, "inlier_tracks": {"median": 992.0, "p95": 1089.6, "rmse": 956.3644702727094}, "occupied_cells": {"median": 24.0, "p95": 24.0, "rmse": 24.0}}, "tracking_success_rate": 1.0}, {"accepted_pairs": 30, "attitude_error_deg": {"median": 0.14510354755803997, "p95": 0.6576830741530515, "rmse": 0.2835072213160869}, "bitstream_sha256": "645eecd0813077a1acb9421b8dfa719ebb5c68b93f8e23d5251924ca026cdb87", "checks": {"attitude": true, "position": true, "tracking_success": true}, "codec": "h264", "delta_from_raw": {"attitude_error_deg_median": 0.06263225576716208, "feature_tracking_success_rate_median": 0.008329764967472286, "pair_tracking_success_rate": 0.033333333333333326, "relative_position_error_unit_baseline_median": 0.01822794571377989}, "expected_pairs": 30, "frames": 31, "keyframe_indices": [0, 20], "keyframe_interval_frames": 20, "measured_bitrate_bps": 674870, "minimum_tracking_success_rate": 0.75, "passed": true, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "receipt_delay_ns_max": 92000000, "receipt_delay_ns_min": 68000000, "rejections": {}, "relative_position_error_unit_baseline": {"median": 0.061296742884762986, "p95": 0.1711846590352709, "rmse": 0.0943390000823939}, "scenario": "compression", "stream": "h264", "target_bitrate_bps": 600000, "track_quality": {"candidate_tracks": {"median": 1049.0, "p95": 1122.1, "rmse": 1049.9923174322118}, "feature_tracking_success_rate": {"median": 0.8776201517706577, "p95": 0.9362916666666666, "rmse": 0.8776782958420171}, "inlier_fraction": {"median": 0.9371944224712411, "p95": 0.9833686258544008, "rmse": 0.8784379581492591}, "inlier_tracks": {"median": 961.0, "p95": 1093.3, "rmse": 924.5224352785243}, "occupied_cells": {"median": 24.0, "p95": 24.0, "rmse": 24.0}}, "tracking_success_rate": 1.0}, {"accepted_pairs": 21, "attitude_error_deg": {"median": 0.23411346319916404, "p95": 0.9977918605446967, "rmse": 0.5198050753904842}, "checks": {"attitude": true, "position": true, "tracking_success": true}, "expected_pairs": 30, "frames": 31, "minimum_tracking_success_rate": 0.25, "passed": true, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "receipt_delay_ns_max": 92000000, "receipt_delay_ns_min": 68000000, "rejections": {"unconstrained-homography": 9}, "relative_position_error_unit_baseline": {"median": 0.09226051539152769, "p95": 0.2933669289111239, "rmse": 0.1487317514002113}, "scenario": "weak-texture", "stream": "raw", "track_quality": {"candidate_tracks": {"median": 150.5, "p95": 195.75, "rmse": 156.58416267298554}, "feature_tracking_success_rate": {"median": 0.6152088597387237, "p95": 0.7627171314741036, "rmse": 0.6128950986715348}, "inlier_fraction": {"median": 0.8598102234465871, "p95": 0.995, "rmse": 0.8410414435114856}, "inlier_tracks": {"median": 125.5, "p95": 183.49999999999997, "rmse": 131.78656987720714}, "occupied_cells": {"median": 9.0, "p95": 13.549999999999997, "rmse": 9.266426855410161}}, "tracking_success_rate": 0.7}, {"accepted_pairs": 17, "attitude_error_deg": {"median": 0.33656336361190264, "p95": 1.0820085708328864, "rmse": 0.6511372092503471}, "bitstream_sha256": "a8668dcc0cc79727159007d1c6b9d8cb3d37603777c69c2ba717ede5837e7390", "checks": {"attitude": true, "position": true, "tracking_success": true}, "codec": "h264", "delta_from_raw": {"attitude_error_deg_median": 0.1024499004127386, "feature_tracking_success_rate_median": 0.05190989926780332, "pair_tracking_success_rate": -0.1333333333333333, "relative_position_error_unit_baseline_median": 0.04808831714163456}, "expected_pairs": 30, "frames": 31, "keyframe_indices": [0, 5, 10, 15, 20, 25, 30], "keyframe_interval_frames": 5, "measured_bitrate_bps": 173440, "minimum_tracking_success_rate": 0.25, "passed": true, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "receipt_delay_ns_max": 92000000, "receipt_delay_ns_min": 68000000, "rejections": {"no-distributed-majority": 1, "unconstrained-homography": 12}, "relative_position_error_unit_baseline": {"median": 0.14034883253316224, "p95": 0.348308509774977, "rmse": 0.2078441402599152}, "scenario": "weak-texture", "stream": "h264", "target_bitrate_bps": 150000, "track_quality": {"candidate_tracks": {"median": 170.0, "p95": 205.55, "rmse": 170.0665555990752}, "feature_tracking_success_rate": {"median": 0.6671187590065271, "p95": 0.8489055101900774, "rmse": 0.6750448238859633}, "inlier_fraction": {"median": 0.8636935112104491, "p95": 0.9976439790575916, "rmse": 0.8562134683526191}, "inlier_tracks": {"median": 147.0, "p95": 202.64999999999998, "rmse": 149.8821759471975}, "occupied_cells": {"median": 9.0, "p95": 15.0, "rmse": 9.826834010334492}}, "tracking_success_rate": 0.5666666666666667}, {"accepted_pairs": 30, "attitude_error_deg": {"median": 0.24338296548505753, "p95": 0.6470513645283513, "rmse": 0.3276675476535379}, "checks": {"attitude": true, "position": true, "tracking_success": true}, "expected_pairs": 30, "frames": 31, "minimum_tracking_success_rate": 0.5, "passed": true, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "receipt_delay_ns_max": 92000000, "receipt_delay_ns_min": 68000000, "rejections": {}, "relative_position_error_unit_baseline": {"median": 0.07195385608090084, "p95": 0.1222204377025938, "rmse": 0.08437127542797088}, "scenario": "rapid-motion", "stream": "raw", "track_quality": {"candidate_tracks": {"median": 840.5, "p95": 974.1, "rmse": 849.6669543611387}, "feature_tracking_success_rate": {"median": 0.703106608492915, "p95": 0.8164674599831508, "rmse": 0.7169442100553374}, "inlier_fraction": {"median": 0.9624778931052984, "p95": 0.9857207520301083, "rmse": 0.949959821381131}, "inlier_tracks": {"median": 798.5, "p95": 952.65, "rmse": 810.1936394056258}, "occupied_cells": {"median": 24.0, "p95": 24.0, "rmse": 23.676993052328246}}, "tracking_success_rate": 1.0}, {"accepted_pairs": 30, "attitude_error_deg": {"median": 0.43650179199027256, "p95": 1.5141463439456304, "rmse": 0.7117909273205726}, "bitstream_sha256": "c243b98b3ec0c0bac819f5722b52e2b4ba3a52702b21c40acc5dd84763b7a7f1", "checks": {"attitude": true, "position": true, "tracking_success": true}, "codec": "h264", "delta_from_raw": {"attitude_error_deg_median": 0.19311882650521503, "feature_tracking_success_rate_median": -0.06428390155779184, "pair_tracking_success_rate": 0.0, "relative_position_error_unit_baseline_median": 0.07011800156946534}, "expected_pairs": 30, "frames": 31, "keyframe_indices": [0, 5, 10, 15, 20, 25, 30], "keyframe_interval_frames": 5, "measured_bitrate_bps": 195943, "minimum_tracking_success_rate": 0.5, "passed": true, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "receipt_delay_ns_max": 92000000, "receipt_delay_ns_min": 68000000, "rejections": {}, "relative_position_error_unit_baseline": {"median": 0.14207185765036617, "p95": 0.31132893006517515, "rmse": 0.1809460292687693}, "scenario": "rapid-motion", "stream": "h264", "target_bitrate_bps": 150000, "track_quality": {"candidate_tracks": {"median": 764.0, "p95": 932.0, "rmse": 743.6949195290589}, "feature_tracking_success_rate": {"median": 0.6388227069351231, "p95": 0.7766666666666666, "rmse": 0.6211675810504608}, "inlier_fraction": {"median": 0.6799878778296045, "p95": 0.8210528414755732, "rmse": 0.6940872607827383}, "inlier_tracks": {"median": 517.5, "p95": 733.9, "rmse": 527.9457358479184}, "occupied_cells": {"median": 24.0, "p95": 24.0, "rmse": 23.1069974971508}}, "tracking_success_rate": 1.0}, {"accepted_pairs": 30, "attitude_error_deg": {"median": 0.3221180196502408, "p95": 0.9828501286801588, "rmse": 0.4696314269413581}, "checks": {"attitude": true, "position": true, "tracking_success": true}, "expected_pairs": 30, "frames": 31, "minimum_tracking_success_rate": 0.75, "passed": true, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "receipt_delay_ns_max": 92000000, "receipt_delay_ns_min": 68000000, "rejections": {}, "relative_position_error_unit_baseline": {"median": 0.08534756254560508, "p95": 0.25349512474343766, "rmse": 0.12624432062701593}, "scenario": "lighting-change", "stream": "raw", "track_quality": {"candidate_tracks": {"median": 981.0, "p95": 1071.5, "rmse": 959.2098136834645}, "feature_tracking_success_rate": {"median": 0.8345328817386396, "p95": 0.9146466793805449, "rmse": 0.8122687686593203}, "inlier_fraction": {"median": 0.9139818904825358, "p95": 0.9726117378266457, "rmse": 0.896134951203607}, "inlier_tracks": {"median": 892.5, "p95": 1020.85, "rmse": 867.952878905301}, "occupied_cells": {"median": 24.0, "p95": 24.0, "rmse": 23.934633205183378}}, "tracking_success_rate": 1.0}, {"accepted_pairs": 24, "attitude_error_deg": {"median": 0.38779935247082664, "p95": 1.2864757590653932, "rmse": 0.665392755597822}, "bitstream_sha256": "476127f2f384558137406707c3a2afc514735ee31342671637f0b440d988057d", "checks": {"attitude": true, "position": true, "tracking_success": true}, "codec": "h264", "delta_from_raw": {"attitude_error_deg_median": 0.06568133282058586, "feature_tracking_success_rate_median": -0.16661621507197288, "pair_tracking_success_rate": -0.19999999999999996, "relative_position_error_unit_baseline_median": 0.06266327551065598}, "expected_pairs": 30, "frames": 31, "keyframe_indices": [0, 5, 10, 15, 20, 25, 30], "keyframe_interval_frames": 5, "measured_bitrate_bps": 192599, "minimum_tracking_success_rate": 0.75, "passed": true, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "receipt_delay_ns_max": 92000000, "receipt_delay_ns_min": 68000000, "rejections": {"no-distributed-majority": 5, "translation-below-pixel-observability": 1}, "relative_position_error_unit_baseline": {"median": 0.14801083805626106, "p95": 0.31239290016948784, "rmse": 0.18479374575235957}, "scenario": "lighting-change", "stream": "h264", "target_bitrate_bps": 150000, "track_quality": {"candidate_tracks": {"median": 801.5, "p95": 1014.3999999999999, "rmse": 778.6696989096212}, "feature_tracking_success_rate": {"median": 0.6679166666666667, "p95": 0.8582064297800338, "rmse": 0.6518861416845263}, "inlier_fraction": {"median": 0.6167511590623511, "p95": 0.8531545619273002, "rmse": 0.614262636951176}, "inlier_tracks": {"median": 475.0, "p95": 844.3499999999993, "rmse": 506.07907814227343}, "occupied_cells": {"median": 24.0, "p95": 24.0, "rmse": 21.854061407436376}}, "tracking_success_rate": 0.8}, {"accepted_pairs": 28, "attitude_error_deg": {"median": 0.1622148393798556, "p95": 0.6785023337022369, "rmse": 0.3515344306551603}, "checks": {"attitude": true, "position": true, "tracking_success": true}, "expected_pairs": 30, "frames": 31, "minimum_tracking_success_rate": 0.75, "passed": true, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "receipt_delay_ns_max": 92000000, "receipt_delay_ns_min": 68000000, "rejections": {"unconstrained-homography": 2}, "relative_position_error_unit_baseline": {"median": 0.06058984541698253, "p95": 0.25270960767955003, "rmse": 0.11556546830513252}, "scenario": "moving-objects", "stream": "raw", "track_quality": {"candidate_tracks": {"median": 960.5, "p95": 1043.75, "rmse": 945.8766304333774}, "feature_tracking_success_rate": {"median": 0.823118111530295, "p95": 0.8729043288310728, "rmse": 0.8114766673359032}, "inlier_fraction": {"median": 0.9233725548130317, "p95": 0.9726400800732538, "rmse": 0.8948740942415736}, "inlier_tracks": {"median": 883.5, "p95": 985.05, "rmse": 846.9793189131991}, "occupied_cells": {"median": 23.0, "p95": 24.0, "rmse": 23.116372264407463}}, "tracking_success_rate": 0.9333333333333333}, {"accepted_pairs": 26, "attitude_error_deg": {"median": 0.49530361659574934, "p95": 1.516660537534191, "rmse": 0.9026870056936075}, "bitstream_sha256": "0bf9d52dad995ce9b353dadfbce8bc08fb4573009c204844f5a9cd752df3731b", "checks": {"attitude": true, "position": true, "tracking_success": true}, "codec": "h264", "delta_from_raw": {"attitude_error_deg_median": 0.33308877721589375, "feature_tracking_success_rate_median": -0.09291708203669458, "pair_tracking_success_rate": -0.06666666666666665, "relative_position_error_unit_baseline_median": 0.09290973396503724}, "expected_pairs": 30, "frames": 31, "keyframe_indices": [0, 5, 10, 15, 20, 25, 30], "keyframe_interval_frames": 5, "measured_bitrate_bps": 202452, "minimum_tracking_success_rate": 0.75, "passed": true, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "receipt_delay_ns_max": 92000000, "receipt_delay_ns_min": 68000000, "rejections": {"no-distributed-majority": 2, "translation-below-pixel-observability": 1, "unconstrained-homography": 1}, "relative_position_error_unit_baseline": {"median": 0.15349957938201977, "p95": 0.5544969048748479, "rmse": 0.2553061821128189}, "scenario": "moving-objects", "stream": "h264", "target_bitrate_bps": 150000, "track_quality": {"candidate_tracks": {"median": 875.5, "p95": 1058.1, "rmse": 818.3745678681207}, "feature_tracking_success_rate": {"median": 0.7302010294936004, "p95": 0.8817499999999999, "rmse": 0.6832213832342764}, "inlier_fraction": {"median": 0.7121715846233843, "p95": 0.8755636906475757, "rmse": 0.7137078162839299}, "inlier_tracks": {"median": 604.0, "p95": 821.9999999999999, "rmse": 598.6057968312703}, "occupied_cells": {"median": 23.0, "p95": 24.0, "rmse": 21.52982427548663}}, "tracking_success_rate": 0.8666666666666667}], "discovered": 13, "errors": 0, "expected": 13, "expected_failures": 0, "failures": 0, "hardware_attested": false, "passed": true, "reference": "deterministic ray-projected passive camera scenes; independent analytic poses", "run": 13, "skipped": 0, "toolchain": {"ffmpeg": "ffmpeg version 7.1.6-0+deb13u1 Copyright (c) 2000-2026 the FFmpeg developers", "numpy": "2.5.5", "opencv": "5.1.0"}}}, "gate": "aerial-coded-motion-matrix", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 4, "errors": 0, "expected": 4, "expected_failures": 0, "failures": 0, "passed": true, "run": 4, "skipped": 0}}, "gate": "aerial-geometric-observability", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 6, "errors": 0, "expected": 6, "expected_failures": 0, "failures": 0, "passed": true, "run": 6, "skipped": 0}}, "gate": "coded-fixture-provenance", "status": 1}], "passed": 9, "score": 20.0, "total": 9, "weight": 20}, {"category": "Backend optimization and loop closure", "gates": [{"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "loop-reduces-residual", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "invalid-loop-rollback", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "optimizer-error-isolation", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "loop-baseline-preservation", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "optimizer-stale-results", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 13, "errors": 0, "expected": 13, "expected_failures": 0, "failures": 0, "passed": true, "run": 13, "skipped": 0}}, "gate": "map-transaction-rollback", "status": 1}], "passed": 6, "score": 15.0, "total": 6, "weight": 15}, {"category": "Mapping and geospatial alignment", "gates": [{"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 5, "errors": 0, "expected": 5, "expected_failures": 0, "failures": 0, "passed": true, "run": 5, "skipped": 0}}, "gate": "surveyed-cross-rig-alignment", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "metric-map-closure", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "map-catalog-ambiguity", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "map-false-place-rejection", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 2, "errors": 0, "expected": 2, "expected_failures": 0, "failures": 0, "passed": true, "run": 2, "skipped": 0}}, "gate": "map-capacity-and-archive-rejection", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "map-registration-holdout", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 8, "errors": 0, "expected": 8, "expected_failures": 0, "failures": 0, "passed": true, "run": 8, "skipped": 0}}, "gate": "certified-low-parallax-ground-scale", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "if h.plane_certified is not True or not isinstance(h.datum, str) or not h.datum.strip():", "to": "if not isinstance(h.datum, str) or not h.datum.strip():"}, "module": "ground_scale", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "ground-reference-certification"}, "gate": "uncertified-plane-fault", "status": 1}], "passed": 8, "score": 15.0, "total": 8, "weight": 15}, {"category": "Calibration and time offset", "gates": [{"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "clock-offset-and-jitter", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "clock-step-and-ambiguity", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "if np.sqrt(np.mean(y*y)) <= NOISE:", "to": "if False:"}, "module": "callback_alignment", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "clock-excitation"}, "gate": "clock-excitation-mutation", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "if np.min(objectives[outer])-objectives[best] <= CHI_SQUARE:", "to": "if False:"}, "module": "callback_alignment", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "clock-confidence"}, "gate": "clock-confidence-mutation", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "if self._last is not None and any(abs(current-prior) >= PERIOD\n                                          for prior in (self._last, *recent)):", "to": "if False:"}, "module": "callback_alignment", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "clock-discontinuity"}, "gate": "clock-discontinuity-mutation", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 2, "errors": 0, "expected": 2, "expected_failures": 0, "failures": 0, "passed": true, "run": 2, "skipped": 0}}, "gate": "inertial-clock-compatibility", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 4, "errors": 0, "expected": 4, "expected_failures": 0, "failures": 0, "passed": true, "run": 4, "skipped": 0}}, "gate": "calibrated-row-scan", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "line_offsets = -line_offsets", "to": "line_offsets = line_offsets"}, "module": "rolling_shutter", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "rolling-scan-direction"}, "gate": "rolling-scan-direction-fault", "status": 1}], "passed": 8, "score": 10.0, "total": 8, "weight": 10}, {"category": "Robustness and graceful degradation", "gates": [{"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "moving-extrinsic-solves-body-orientation", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "moving-extrinsic-gap-and-reconnect", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "if last-first > MAX_BRACKET_NS or now_ns-(first+self._delay) > MAX_AGE_NS:", "to": "if now_ns-(first+self._delay) > MAX_AGE_NS:"}, "module": "moving_mount", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "mount-staleness"}, "gate": "mount-staleness-mutation", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "body_from_camera = self._body_from_mount @ relative @ self._mount_from_camera", "to": "body_from_camera = relative"}, "module": "moving_mount", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "mount-calibration"}, "gate": "mount-calibration-mutation", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "if sigma > self._maximum_sigma:", "to": "if False:"}, "module": "moving_mount", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "mount-uncertainty"}, "gate": "mount-uncertainty-mutation", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 25, "errors": 0, "expected": 25, "expected_failures": 0, "failures": 0, "passed": true, "run": 25, "skipped": 0}}, "gate": "bounded-work-on-deadline", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "if not math.isfinite(bound) or bound > max_residual_px:", "to": "if not math.isfinite(bound):"}, "module": "rolling_shutter", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "rolling-residual-budget"}, "gate": "rolling-residual-budget-fault", "status": 1}], "passed": 7, "score": 5.0, "total": 7, "weight": 5}], "maximum": 100, "passed": true, "total_score": 100.0}
```

## Verified visual loop retrieval and reversible global mapping

Exact source: [`50a002cf3d639092c186522453ccd8ea602dcdca`](https://github.com/hwspen7/AeroSpatial/commit/50a002cf3d639092c186522453ccd8ea602dcdca). A fresh checkout, hash-locked runtime, empty bytecode cache and clean Release build were used. The development branch was updated without modifying the default branch. All fifty pre-existing capability rows and their original expectations remained frozen.

| Gate | 0 or 1 | Evidence |
| --- | :---: | --- |
| Visual place retrieval and verification | 1 | Four of four genuine independently labeled synthetic revisits were retrieved (100%); reprojection p95 was 0.7776 to 0.9012 px. Each verified return retained holdout and spatial support, frame identity, calibration, both image digests and the association digest. |
| Repetitive farm, water and roof textures | 1 | Zero false accepts over three appearance-positive hard negatives. Removing the periodic-image guard made all three assertions fail. |
| Metric graph and map publication | 1 | Accepted calibrated rigid geometry changed both the fixed-gauge trajectory and world landmarks. Monocular projective evidence did not publish a metric constraint. |
| Independent revocation and rollback | 1 | Reopened SQLite retained the evidence ledger. Independent contradiction removed only its constraint and matched counterfactual trajectory and landmarks exactly while preserving later observations and another active closure. |
| Long-route drift | 1 | 3,200 m and 161 knots, four accepted constraints. Terminal error 32.000 m to 0.000006075 m; trajectory RMSE 18.50405 m to 2.00029 m, against 4 m. Map RMSE 18.50405 m to 2.00029 m. Controlled fixture, without physical accuracy claims. |
| Loop source fault injection | 1 | Epipolar residual bypass, repetitive-image guard removal, counterfeit metric proof admission and retained revoked edge each triggered a failure in their named unchanged negative test. |
| Passive capture and embedded session | 1 | Receipt order, reconnect, deadline, stale generation, failed index publication and exact retry passed. The embedded metric branch retained its verified observation on reopen. |
| Public EuRoC medium revisit relevance | 1 | Verified 1,710 publisher reference poses and queried 86 keyframes. One of three genuine returns was accepted and none of 57 purely negative queries was accepted. No metric edge was fabricated. |
| Original EuRoC easy strict revisit relevance | 0 | No eligible positive returns under the preregistered reference definition; five appearance overlaps were outside that definition and one was indeterminate. None supplied a metric loop. Forty-one non-keyframe and keyframe references are absent in the original full exposure frontier. |
| Recorded-source splice full-run diagnostic | 0 | 125/143 true projective returns. The unchanged original pass contributes all 5 labelled false overlaps; the simulated return has zero labelled false accepts. Missing truth remains missing. |
| DJI physical flight | 0 | No physical recording was supplied. Passive acquisition and qualification commands are below. |
| Fresh native and Python regression | 1 | CTest 44/44, Python 722/722, without failures, errors or skips. |
| [Foundation CI](https://github.com/hwspen7/AeroSpatial/actions/runs/50497010942) | 1 | 17/17 jobs passed at the exact code commit. |
| [iPhone simulator](https://github.com/hwspen7/AeroSpatial/actions/runs/50497010930/job/155811826251) | 1 | 23/23 on iPhone 16 Pro; zero failures and `TEST SUCCEEDED`. |
| [DJI SDK compile](https://github.com/hwspen7/AeroSpatial/actions/runs/50497010974) | 1 | Exact linked iOS compilation, no hardware claim. |
| [Unsigned release asset verification](https://github.com/hwspen7/AeroSpatial/actions/runs/50497010958) | 1 | Exact supported packaging and loader checks. No signing or publication was run. |
| Naming and English text | 1 | Zero descriptive naming matches; entire tracked language and layout scan passed. |

### Evidence bindings and reproduction

The public medium accepted pair has logical endpoints 4 and 85, trace `91bc57beddba5b43b6010edae5186223b674319d6b1864e1b97dbe19dfea090f`. The views are 81 seconds apart; independent Vicon reference gives 0.01334757 m and 0.26851149 degrees, after freezing image decisions. This measures the reference geometry, not metre accuracy from the monocular matcher. With trusted calibrated depth the integrated embedded test instead exercises metric translation and durable revocation. Ordinary DJI video with uncertain exposure exports the appearance result without inventing depth, raw sensors, or a metric correction.

The [ETH publisher](https://doi.org/10.3929/ethz-b-000690084) identifies the [non-commercial use rights](https://rightsstatements.org/page/InC-NC/1.0/). Only checksums and evidence are recorded here; there is no copy of the source imagery.

```sh
set -eu
work="$(mktemp -d)"
curl -fL --retry 3 https://www.research-collection.ethz.ch/server/api/core/bitstreams/02ecda9a-298f-498b-970c-b7c44334d880/content -o "$work/vicon_room1.zip"
(cd "$work" && echo "5ce06b405827e453a82523d3ca9c2fd0  vicon_room1.zip" | md5sum -c -)
unzip -p "$work/vicon_room1.zip" vicon_room1/V1_02_medium/V1_02_medium.zip > "$work/V1_02_medium.zip"
unzip -p "$work/vicon_room1.zip" vicon_room1/V1_01_easy/V1_01_easy.zip > "$work/V1_01_easy.zip"
(cd "$work" && echo "0cf5d44baf7aac5d6d705dfb6c5abdd097139bc95aa252dc0c00c66d479ebfc2  V1_02_medium.zip" | sha256sum -c -)
(cd "$work" && echo "a920fe5b5e69a6ad19b32f1cfaf90ac2f59d45dfd1ca18cc9722e07684ba45fa  V1_01_easy.zip" | sha256sum -c -)
export OPENBLAS_NUM_THREADS=1
python -m aerospatial_tools.VisualQualification.long_route
python -m aerospatial_tools.VisualQualification.public_revisit "$work/V1_02_medium.zip"
if python -m aerospatial_tools.VisualQualification.public_revisit "$work/V1_01_easy.zip"; then exit 2; else test "$?" = 1; fi
if python -m aerospatial_tools.VisualQualification.public_revisit "$work/V1_01_easy.zip" --recorded-splice; then exit 2; else test "$?" = 1; fi
python -m aerospatial_tools.Validation.audit_gate capability-score
```

For private DJI recordings use the unchanged [capture and field procedure](Docs/DeviceAcceptance/consumer-capture.md). Setting `place_calibration_id` (a stable calibration ID) enables appearance quality and loop diagnostics in the existing capture replay; optionally choose `place_keyframe_interval_ns`. A host with registered metric odometry and synchronized calibrated depth can use `LoopMappingSession.observe`, inspect the atomic results with `snapshot`, and submit an independent later `LoopProof` through `revoke`.

### Retained failure evidence

- Reciprocal descriptors alone accepted all three repeated scenes because octave sampling made repeated image patches look individually distinctive. Image-domain period checking made all three fixtures reject. The initial period test also treated the broad central lobe of a non-repeating smooth feature as a second peak; a connected-component test retained the same frozen correlation and displacement thresholds and rejected only a disconnected peak.
- The first 161-knot optimization exhausted the unchanged 75-evaluation budget. A weighted translation warm start with scaling lowered the objective but still exhausted the budget. Using finite-precision-conditioned sparse solves converged without changing the acceptance or iteration limit; exact with/without drift is below.
- The original public replay used raw exposure indices as keyframe ordinals, splitting verified views of one stationary place into artificial candidate groups. The keyframe-order regression is red on that path. Using admitted ordinals preserves the independent timestamps and 20-second eligibility and earns the original medium acceptance; the original easy diagnostic still records zero.
- The first isolated local regression invoked script subprocesses before installing the project itself. Two existing accelerator-entry tests failed to import the package. The same exact SHA was checked out afresh and installed with `python -m pip install --no-deps --no-build-isolation -e .`; both targeted tests and the full suite then passed.
- A staged place result was previously able to request a correction after index publication was refused. The counterexample is red before the fix. On refusal the valid independent odometry remains, while no loop edge enters the ledger.

### Exact command output

```text
python Scripts/check-layout.py
Layout OK: shallow folders, dynamic C++ registration, Python imports, Markdown links and English text checks verified.
python Scripts/Validation/check-descriptive-naming.py
Stage naming matches: 0
ctest --test-dir BUILD --output-on-failure
100% tests passed out of 44
python Scripts/Validation/run-regression-suite.py all
{"discovered": 722, "errors": 0, "expected": 722, "expected_failures": 0, "failures": 0, "passed": true, "run": 722, "skipped": 0}
strict loop observation, evidence and drift suite
{"discovered": 18, "errors": 0, "expected": 18, "expected_failures": 0, "failures": 0, "passed": true, "run": 18, "skipped": 0}
Hosted exact iPhone simulator: Executed 23 tests, with 0 failures (0 unexpected).
Hosted exact iPhone simulator: ** TEST SUCCEEDED **
```

Long-route and public medium raw JSON, followed by the unchanged adverse easy and recorded-splice summaries. The summary keeps exact denominators and hashes while omitting the per-keyframe decision list.

```json
{"hard_negative_fpr":0,"negatives":[{"accepted":false,"candidates":1,"reason":"repetitive-image-domain","scene":"field","status":"ambiguous"},{"accepted":false,"candidates":1,"reason":"repetitive-image-domain","scene":"water","status":"ambiguous"},{"accepted":false,"candidates":1,"reason":"repetitive-image-domain","scene":"roof","status":"ambiguous"}],"positive_recall":1,"positives":[{"p95_px":0.9011624875043371,"status":"projective","trace":"ab659dba6f001f5b1089aee85059df440f45a33bb04213677af32e3d7ecb3840"},{"p95_px":0.8403102130324313,"status":"projective","trace":"eaa05dff011d906bf8d905569ab0ef64ef93521cfd99a7daf12493ca5704c627"},{"p95_px":0.7776404511354726,"status":"projective","trace":"b5a8055d3c31c58d05acf74cd29bbb59759bb2a78b20da616215c090dc460a2a"},{"p95_px":0.8158020664579658,"status":"projective","trace":"537c3111ee52f1e975b97511cfc3a6b6bf82375e53fc47b918e8d63a181e8e10"}],"rigid_proof":{"expected_m":[-0.24,0.16,0],"fit":[244,280],"holdout":[237,280],"measured_m":[-0.2409555929567407,0.1621763871092192,0],"p95_px":0.8554619752804836}}
{"accepted_closures": 4, "checks": {"complete_closures": true, "global_rmse": true, "injection": true, "landmark_rmse": true, "odometry_control": true, "same_gauge": true, "terminal": true}, "closure_landmark_rmse_m": 2.0002852473313455, "closure_rmse_m": 2.000285247824333, "closure_terminal_error_m": 6.074756396250719e-06, "distance_m": 3200.0, "gauge": [0.0, 0.0, 0.0], "hardware_attested": false, "knots": 161, "odometry_landmark_rmse_m": 18.504053609952155, "odometry_rmse_m": 18.504053609952155, "odometry_terminal_error_m": 31.999999999999236, "passed": true}
{"accepted_false": 0, "accepted_indeterminate": 0, "accepted_missing_reference": 0, "accepted_temporal_ineligible": 0, "accepted_true": 1, "decisions": [{"disposition": "no-nonlocal-appearance-candidate", "keyframe_sequence": 0, "model": null, "old": null, "query": 0, "source_exposure_ns": 1403715523912143104, "source_index": 0, "trace": null}, {"disposition": "no-nonlocal-appearance-candidate", "keyframe_sequence": 1, "model": null, "old": null, "query": 1, "source_exposure_ns": 1403715524912143104, "source_index": 20, "trace": null}, {"disposition": "no-nonlocal-appearance-candidate", "keyframe_sequence": 2, "model": null, "old": null, "query": 2, "source_exposure_ns": 1403715525912143104, "source_index": 40, "trace": null}, {"disposition": "no-nonlocal-appearance-candidate", "keyframe_sequence": 3, "model": null, "old": null, "query": 3, "source_exposure_ns": 1403715526912143104, "source_index": 60, "trace": null}, {"disposition": "no-nonlocal-appearance-candidate", "keyframe_sequence": 4, "model": null, "old": null, "query": 4, "source_exposure_ns": 1403715527912143104, "source_index": 80, "trace": null}, {"disposition": "no-nonlocal-appearance-candidate", "keyframe_sequence": 5, "model": null, "old": null, "query": 5, "source_exposure_ns": 1403715528912143104, "source_index": 100, "trace": null}, {"disposition": "no-nonlocal-appearance-candidate", "keyframe_sequence": 6, "model": null, "old": null, "query": 6, "source_exposure_ns": 1403715529912143104, "source_index": 120, "trace": null}, {"disposition": "no-nonlocal-appearance-candidate", "keyframe_sequence": 7, "model": null, "old": null, "query": 7, "source_exposure_ns": 1403715530912143104, "source_index": 140, "trace": null}, {"disposition": "no-nonlocal-appearance-candidate", "keyframe_sequence": 8, "model": null, "old": null, "query": 8, "source_exposure_ns": 1403715531912143104, "source_index": 160, "trace": null}, {"disposition": "no-nonlocal-appearance-candidate", "keyframe_sequence": 9, "model": null, "old": null, "query": 9, "source_exposure_ns": 1403715532912143104, "source_index": 180, "trace": null}, {"disposition": "no-nonlocal-appearance-candidate", "keyframe_sequence": 10, "model": null, "old": null, "query": 10, "source_exposure_ns": 1403715533912143104, "source_index": 200, "trace": null}, {"disposition": "no-nonlocal-appearance-candidate", "keyframe_sequence": 11, "model": null, "old": null, "query": 11, "source_exposure_ns": 1403715534912143104, "source_index": 220, "trace": null}, {"disposition": "no-nonlocal-appearance-candidate", "keyframe_sequence": 12, "model": null, "old": null, "query": 12, "source_exposure_ns": 1403715535912143104, "source_index": 240, "trace": null}, {"disposition": "no-nonlocal-appearance-candidate", "keyframe_sequence": 13, "model": null, "old": null, "query": 13, "source_exposure_ns": 1403715536912143104, "source_index": 260, "trace": null}, {"disposition": "no-nonlocal-appearance-candidate", "keyframe_sequence": 14, "model": null, "old": null, "query": 14, "source_exposure_ns": 1403715537912143104, "source_index": 280, "trace": null}, {"disposition": "no-nonlocal-appearance-candidate", "keyframe_sequence": 15, "model": null, "old": null, "query": 15, "source_exposure_ns": 1403715538912143104, "source_index": 300, "trace": null}, {"disposition": "no-nonlocal-appearance-candidate", "keyframe_sequence": 16, "model": null, "old": null, "query": 16, "source_exposure_ns": 1403715539912143104, "source_index": 320, "trace": null}, {"disposition": "no-nonlocal-appearance-candidate", "keyframe_sequence": 17, "model": null, "old": null, "query": 17, "source_exposure_ns": 1403715540912143104, "source_index": 340, "trace": null}, {"disposition": "no-nonlocal-appearance-candidate", "keyframe_sequence": 18, "model": null, "old": null, "query": 18, "source_exposure_ns": 1403715541912143104, "source_index": 360, "trace": null}, {"disposition": "no-nonlocal-appearance-candidate", "keyframe_sequence": 19, "model": null, "old": null, "query": 19, "source_exposure_ns": 1403715542912143104, "source_index": 380, "trace": null}, {"disposition": "no-nonlocal-appearance-candidate", "keyframe_sequence": 20, "model": null, "old": null, "query": 20, "source_exposure_ns": 1403715543912143104, "source_index": 400, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 21, "model": null, "old": null, "query": 21, "source_exposure_ns": 1403715544912143104, "source_index": 420, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 22, "model": null, "old": null, "query": 22, "source_exposure_ns": 1403715545912143104, "source_index": 440, "trace": null}, {"disposition": "no-nonlocal-appearance-candidate", "keyframe_sequence": 23, "model": null, "old": null, "query": 23, "source_exposure_ns": 1403715546912143104, "source_index": 460, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 24, "model": null, "old": null, "query": 24, "source_exposure_ns": 1403715547912143104, "source_index": 480, "trace": null}, {"disposition": "repetitive-image-domain", "keyframe_sequence": 25, "model": null, "old": null, "query": 25, "source_exposure_ns": 1403715548912143104, "source_index": 500, "trace": null}, {"disposition": "repetitive-image-domain", "keyframe_sequence": 26, "model": null, "old": null, "query": 26, "source_exposure_ns": 1403715549912143104, "source_index": 520, "trace": null}, {"disposition": "repetitive-image-domain", "keyframe_sequence": 27, "model": null, "old": null, "query": 27, "source_exposure_ns": 1403715550912143104, "source_index": 540, "trace": null}, {"disposition": "repetitive-image-domain", "keyframe_sequence": 28, "model": null, "old": null, "query": 28, "source_exposure_ns": 1403715551912143104, "source_index": 560, "trace": null}, {"disposition": "repetitive-image-domain", "keyframe_sequence": 29, "model": null, "old": null, "query": 29, "source_exposure_ns": 1403715552912143104, "source_index": 580, "trace": null}, {"disposition": "repetitive-image-domain", "keyframe_sequence": 30, "model": null, "old": null, "query": 30, "source_exposure_ns": 1403715553912143104, "source_index": 600, "trace": null}, {"disposition": "repetitive-image-domain", "keyframe_sequence": 31, "model": null, "old": null, "query": 31, "source_exposure_ns": 1403715554912143104, "source_index": 620, "trace": null}, {"disposition": "repetitive-image-domain", "keyframe_sequence": 32, "model": null, "old": null, "query": 32, "source_exposure_ns": 1403715555912143104, "source_index": 640, "trace": null}, {"disposition": "repetitive-image-domain", "keyframe_sequence": 33, "model": null, "old": null, "query": 33, "source_exposure_ns": 1403715556912143104, "source_index": 660, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 34, "model": null, "old": null, "query": 34, "source_exposure_ns": 1403715557912143104, "source_index": 680, "trace": null}, {"disposition": "repetitive-image-domain", "keyframe_sequence": 35, "model": null, "old": null, "query": 35, "source_exposure_ns": 1403715558912143104, "source_index": 700, "trace": null}, {"disposition": "repetitive-image-domain", "keyframe_sequence": 36, "model": null, "old": null, "query": 36, "source_exposure_ns": 1403715559912143104, "source_index": 720, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 37, "model": null, "old": null, "query": 37, "source_exposure_ns": 1403715560912143104, "source_index": 740, "trace": null}, {"disposition": "repetitive-image-domain", "keyframe_sequence": 38, "model": null, "old": null, "query": 38, "source_exposure_ns": 1403715561912143104, "source_index": 760, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 39, "model": null, "old": null, "query": 39, "source_exposure_ns": 1403715562912143104, "source_index": 780, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 40, "model": null, "old": null, "query": 40, "source_exposure_ns": 1403715563912143104, "source_index": 800, "trace": null}, {"disposition": "repetitive-image-domain", "keyframe_sequence": 41, "model": null, "old": null, "query": 41, "source_exposure_ns": 1403715564912143104, "source_index": 820, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 42, "model": null, "old": null, "query": 42, "source_exposure_ns": 1403715565912143104, "source_index": 840, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 43, "model": null, "old": null, "query": 43, "source_exposure_ns": 1403715566912143104, "source_index": 860, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 44, "model": null, "old": null, "query": 44, "source_exposure_ns": 1403715567912143104, "source_index": 880, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 45, "model": null, "old": null, "query": 45, "source_exposure_ns": 1403715568912143104, "source_index": 900, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 46, "model": null, "old": null, "query": 46, "source_exposure_ns": 1403715569912143104, "source_index": 920, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 47, "model": null, "old": null, "query": 47, "source_exposure_ns": 1403715570912143104, "source_index": 940, "trace": null}, {"disposition": "repetitive-image-domain", "keyframe_sequence": 48, "model": null, "old": null, "query": 48, "source_exposure_ns": 1403715571912143104, "source_index": 960, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 49, "model": null, "old": null, "query": 49, "source_exposure_ns": 1403715572912143104, "source_index": 980, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 50, "model": null, "old": null, "query": 50, "source_exposure_ns": 1403715573912143104, "source_index": 1000, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 51, "model": null, "old": null, "query": 51, "source_exposure_ns": 1403715574912143104, "source_index": 1020, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 52, "model": null, "old": null, "query": 52, "source_exposure_ns": 1403715575912143104, "source_index": 1040, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 53, "model": null, "old": null, "query": 53, "source_exposure_ns": 1403715576912143104, "source_index": 1060, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 54, "model": null, "old": null, "query": 54, "source_exposure_ns": 1403715577912143104, "source_index": 1080, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 55, "model": null, "old": null, "query": 55, "source_exposure_ns": 1403715578912143104, "source_index": 1100, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 56, "model": null, "old": null, "query": 56, "source_exposure_ns": 1403715579912143104, "source_index": 1120, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 57, "model": null, "old": null, "query": 57, "source_exposure_ns": 1403715580912143104, "source_index": 1140, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 58, "model": null, "old": null, "query": 58, "source_exposure_ns": 1403715581912143104, "source_index": 1160, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 59, "model": null, "old": null, "query": 59, "source_exposure_ns": 1403715582912143104, "source_index": 1180, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 60, "model": null, "old": null, "query": 60, "source_exposure_ns": 1403715583912143104, "source_index": 1200, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 61, "model": null, "old": null, "query": 61, "source_exposure_ns": 1403715584912143104, "source_index": 1220, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 62, "model": null, "old": null, "query": 62, "source_exposure_ns": 1403715585912143104, "source_index": 1240, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 63, "model": null, "old": null, "query": 63, "source_exposure_ns": 1403715586912143104, "source_index": 1260, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 64, "model": null, "old": null, "query": 64, "source_exposure_ns": 1403715587912143104, "source_index": 1280, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 65, "model": null, "old": null, "query": 65, "source_exposure_ns": 1403715588912143104, "source_index": 1300, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 66, "model": null, "old": null, "query": 66, "source_exposure_ns": 1403715589912143104, "source_index": 1320, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 67, "model": null, "old": null, "query": 67, "source_exposure_ns": 1403715590912143104, "source_index": 1340, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 68, "model": null, "old": null, "query": 68, "source_exposure_ns": 1403715591912143104, "source_index": 1360, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 69, "model": null, "old": null, "query": 69, "source_exposure_ns": 1403715592912143104, "source_index": 1380, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 70, "model": null, "old": null, "query": 70, "source_exposure_ns": 1403715593912143104, "source_index": 1400, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 71, "model": null, "old": null, "query": 71, "source_exposure_ns": 1403715594912143104, "source_index": 1420, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 72, "model": null, "old": null, "query": 72, "source_exposure_ns": 1403715595912143104, "source_index": 1440, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 73, "model": null, "old": null, "query": 73, "source_exposure_ns": 1403715596912143104, "source_index": 1460, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 74, "model": null, "old": null, "query": 74, "source_exposure_ns": 1403715597912143104, "source_index": 1480, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 75, "model": null, "old": null, "query": 75, "source_exposure_ns": 1403715598912143104, "source_index": 1500, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 76, "model": null, "old": null, "query": 76, "source_exposure_ns": 1403715599912143104, "source_index": 1520, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 77, "model": null, "old": null, "query": 77, "source_exposure_ns": 1403715600912143104, "source_index": 1540, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 78, "model": null, "old": null, "query": 78, "source_exposure_ns": 1403715601912143104, "source_index": 1560, "trace": null}, {"disposition": "geometric-verification-failed", "keyframe_sequence": 79, "model": null, "old": null, "query": 79, "source_exposure_ns": 1403715602912143104, "source_index": 1580, "trace": null}, {"disposition": "repetitive-image-domain", "keyframe_sequence": 80, "model": null, "old": null, "query": 80, "source_exposure_ns": 1403715603912143104, "source_index": 1600, "trace": null}, {"disposition": "repetitive-image-domain", "keyframe_sequence": 81, "model": null, "old": null, "query": 81, "source_exposure_ns": 1403715604912143104, "source_index": 1620, "trace": null}, {"disposition": "repetitive-image-domain", "keyframe_sequence": 82, "model": null, "old": null, "query": 82, "source_exposure_ns": 1403715605912143104, "source_index": 1640, "trace": null}, {"disposition": "repetitive-image-domain", "keyframe_sequence": 83, "model": null, "old": null, "query": 83, "source_exposure_ns": 1403715606912143104, "source_index": 1660, "trace": null}, {"disposition": "repetitive-image-domain", "keyframe_sequence": 84, "model": null, "old": null, "query": 84, "source_exposure_ns": 1403715607912143104, "source_index": 1680, "trace": null}, {"disposition": "verified-independent-geometry", "keyframe_sequence": 85, "model": "projective", "old": 4, "query": 85, "source_exposure_ns": 1403715608912143104, "source_index": 1700, "trace": "91bc57beddba5b43b6010edae5186223b674319d6b1864e1b97dbe19dfea090f"}], "decisions_sha256_before_reference": "a9646d423ac722609953f721deaddaf8dfde68d624c1e3207cb30b17dac6dbc5", "diagnostic_passed": true, "false_positive_rate_negative_only_queries": 0.0, "false_share_of_labelled_acceptances": 0.0, "hardware_attested": false, "negative_only_queries": 57, "outcomes": {"ambiguous:repetitive-image-domain": 19, "lost:no-nonlocal-appearance-candidate": 22, "projective:verified-independent-geometry": 1, "rejected:geometric-verification-failed": 44}, "processed_observations": 86, "published_frames": 1710, "published_reference_frames": 1710, "publisher": "https://doi.org/10.3929/ethz-b-000690084", "queries_scored": 86, "recall": 0.3333333333333333, "recorded_splice": false, "reference_eligible_positive_queries": 3, "reference_sample_count": 86, "rights": "In Copyright - Non-Commercial Use Permitted", "sampled_exposure_ids": [1403715523912143104, 1403715524912143104, 1403715525912143104, 1403715526912143104, 1403715527912143104, 1403715528912143104, 1403715529912143104, 1403715530912143104, 1403715531912143104, 1403715532912143104, 1403715533912143104, 1403715534912143104, 1403715535912143104, 1403715536912143104, 1403715537912143104, 1403715538912143104, 1403715539912143104, 1403715540912143104, 1403715541912143104, 1403715542912143104, 1403715543912143104, 1403715544912143104, 1403715545912143104, 1403715546912143104, 1403715547912143104, 1403715548912143104, 1403715549912143104, 1403715550912143104, 1403715551912143104, 1403715552912143104, 1403715553912143104, 1403715554912143104, 1403715555912143104, 1403715556912143104, 1403715557912143104, 1403715558912143104, 1403715559912143104, 1403715560912143104, 1403715561912143104, 1403715562912143104, 1403715563912143104, 1403715564912143104, 1403715565912143104, 1403715566912143104, 1403715567912143104, 1403715568912143104, 1403715569912143104, 1403715570912143104, 1403715571912143104, 1403715572912143104, 1403715573912143104, 1403715574912143104, 1403715575912143104, 1403715576912143104, 1403715577912143104, 1403715578912143104, 1403715579912143104, 1403715580912143104, 1403715581912143104, 1403715582912143104, 1403715583912143104, 1403715584912143104, 1403715585912143104, 1403715586912143104, 1403715587912143104, 1403715588912143104, 1403715589912143104, 1403715590912143104, 1403715591912143104, 1403715592912143104, 1403715593912143104, 1403715594912143104, 1403715595912143104, 1403715596912143104, 1403715597912143104, 1403715598912143104, 1403715599912143104, 1403715600912143104, 1403715601912143104, 1403715602912143104, 1403715603912143104, 1403715604912143104, 1403715605912143104, 1403715606912143104, 1403715607912143104, 1403715608912143104], "sampled_frames": 86, "source": "Vicon Room 1 02 medium", "source_sha256": "0cf5d44baf7aac5d6d705dfb6c5abdd097139bc95aa252dc0c00c66d479ebfc2"}
{"accepted_false":5,"accepted_indeterminate":1,"accepted_missing_reference":0,"accepted_temporal_ineligible":0,"accepted_true":0,"decisions_sha256_before_reference":"78edb2ac4d81043682a1438c675f8f86f85be6dce14ddaf4a6d458ce1ceccfd2","diagnostic_passed":false,"false_positive_rate_negative_only_queries":null,"false_share_of_labelled_acceptances":1.0,"hardware_attested":false,"negative_only_queries":0,"outcomes":{"ambiguous:multiple-nonlocal-verified-places":1,"ambiguous:repetitive-image-domain":42,"lost:no-nonlocal-appearance-candidate":22,"projective:verified-independent-geometry":6,"rejected:geometric-verification-failed":75},"processed_observations":146,"published_frames":2912,"published_reference_frames":2871,"publisher":"https://doi.org/10.3929/ethz-b-000690084","queries_scored":146,"recall":null,"recorded_splice":false,"reference_eligible_positive_queries":0,"reference_sample_count":143,"rights":"In Copyright - Non-Commercial Use Permitted","sampled_frames":146,"source":"Vicon Room 1 01 easy","source_sha256":"a920fe5b5e69a6ad19b32f1cfaf90ac2f59d45dfd1ca18cc9722e07684ba45fa"}
{"accepted_false":5,"accepted_indeterminate":1,"accepted_missing_reference":3,"accepted_temporal_ineligible":0,"accepted_true":125,"decisions_sha256_before_reference":"5381a1bbd8871d0bd4573a9a8941148e0ef90bee6dd92b8e742fa0637b0deea6","diagnostic_passed":false,"false_positive_rate_negative_only_queries":null,"false_share_of_labelled_acceptances":0.038461538461538464,"hardware_attested":false,"negative_only_queries":0,"outcomes":{"ambiguous:multiple-nonlocal-verified-places":12,"ambiguous:repetitive-image-domain":48,"lost:no-nonlocal-appearance-candidate":22,"projective:verified-independent-geometry":134,"rejected:geometric-verification-failed":76},"processed_observations":292,"published_frames":2912,"published_reference_frames":2871,"publisher":"https://doi.org/10.3929/ethz-b-000690084","queries_scored":292,"recall":0.8741258741258742,"recorded_splice":true,"reference_eligible_positive_queries":143,"reference_sample_count":286,"rights":"In Copyright - Non-Commercial Use Permitted","sampled_frames":146,"source":"Vicon Room 1 01 easy","source_sha256":"a920fe5b5e69a6ad19b32f1cfaf90ac2f59d45dfd1ca18cc9722e07684ba45fa"}
```

### Capability score gate evidence

| Gate | 0 or 1 | Evidence |
| --- | :---: | --- |
| installed-interface-identity | 1 | Exit 0; 1/1; 0 skipped. |
| camera-service-contract | 1 | Exit 0; 44/44; 0 skipped. |
| host-sensor-contract | 1 | Exit 0; 8/8; 0 skipped. |
| durable-host-example | 1 | Exit 0; 1/1; 0 skipped. |
| required-suite-enforcement | 1 | Exit 0; 9/9; 0 skipped. |
| independent-clock-ownership | 1 | Exit 0; 1/1; 0 skipped. |
| telemetry-joint-observation | 1 | Exit 0; 1/1; 0 skipped. |
| telemetry-delay-and-faults | 1 | Exit 0; 1/1; 0 skipped. |
| telemetry-receipt-and-recovery | 1 | Exit 0; 1/1; 0 skipped. |
| telemetry-innovation-mutation | 1 | Baseline green; 1 assertion failure after the identified source change; zero skips or execution errors. |
| telemetry-clock-mutation | 1 | Baseline green; 1 assertion failure after the identified source change; zero skips or execution errors. |
| telemetry-order-mutation | 1 | Baseline green; 1 assertion failure after the identified source change; zero skips or execution errors. |
| tracked-visual-suppression | 1 | Exit 0; 8/8; 0 skipped. |
| visual-weak-texture | 1 | Exit 0; 4/4; 0 skipped. |
| visual-parser-bounds | 1 | Exit 0; 3/3; 0 skipped. |
| independent-public-method | 1 | Exit 0; 20/20; 0 skipped. |
| consumer-video-without-exposure | 1 | Exit 0; 1/1; 0 skipped. |
| camera-imu-input-quality | 1 | Exit 0; 20/20; 0 skipped. |
| aerial-coded-motion-matrix | 1 | Exit 0; 13/13; 0 skipped. |
| aerial-geometric-observability | 1 | Exit 0; 4/4; 0 skipped. |
| coded-fixture-provenance | 1 | Exit 0; 6/6; 0 skipped. |
| visual-place-retrieval | 1 | Exit 0; 6/6; 0 skipped. |
| public-revisit-truth-isolation | 1 | Exit 0; 3/3; 0 skipped. |
| loop-repetitive-appearance | 1 | Baseline green; 3 assertion failure after the identified source change; zero skips or execution errors. |
| loop-permuted-geometry | 1 | Baseline green; 1 assertion failure after the identified source change; zero skips or execution errors. |
| loop-reduces-residual | 1 | Exit 0; 1/1; 0 skipped. |
| invalid-loop-rollback | 1 | Exit 0; 1/1; 0 skipped. |
| optimizer-error-isolation | 1 | Exit 0; 1/1; 0 skipped. |
| loop-baseline-preservation | 1 | Exit 0; 1/1; 0 skipped. |
| optimizer-stale-results | 1 | Exit 0; 1/1; 0 skipped. |
| map-transaction-rollback | 1 | Exit 0; 13/13; 0 skipped. |
| durable-loop-and-revocation | 1 | Exit 0; 4/4; 0 skipped. |
| fixed-origin-long-route-drift | 1 | Exit 0; 1/1; 0 skipped. |
| loop-counterfeit-proof | 1 | Baseline green; 1 assertion failure after the identified source change; zero skips or execution errors. |
| loop-retained-revocation | 1 | Baseline green; 1 assertion failure after the identified source change; zero skips or execution errors. |
| surveyed-cross-rig-alignment | 1 | Exit 0; 5/5; 0 skipped. |
| metric-map-closure | 1 | Exit 0; 1/1; 0 skipped. |
| map-catalog-ambiguity | 1 | Exit 0; 1/1; 0 skipped. |
| map-false-place-rejection | 1 | Exit 0; 1/1; 0 skipped. |
| map-capacity-and-archive-rejection | 1 | Exit 0; 2/2; 0 skipped. |
| map-registration-holdout | 1 | Exit 0; 1/1; 0 skipped. |
| certified-low-parallax-ground-scale | 1 | Exit 0; 8/8; 0 skipped. |
| uncertified-plane-fault | 1 | Baseline green; 1 assertion failure after the identified source change; zero skips or execution errors. |
| passive-and-embedded-closure-session | 1 | Exit 0; 4/4; 0 skipped. |
| clock-offset-and-jitter | 1 | Exit 0; 1/1; 0 skipped. |
| clock-step-and-ambiguity | 1 | Exit 0; 1/1; 0 skipped. |
| clock-excitation-mutation | 1 | Baseline green; 1 assertion failure after the identified source change; zero skips or execution errors. |
| clock-confidence-mutation | 1 | Baseline green; 1 assertion failure after the identified source change; zero skips or execution errors. |
| clock-discontinuity-mutation | 1 | Baseline green; 1 assertion failure after the identified source change; zero skips or execution errors. |
| inertial-clock-compatibility | 1 | Exit 0; 2/2; 0 skipped. |
| calibrated-row-scan | 1 | Exit 0; 4/4; 0 skipped. |
| rolling-scan-direction-fault | 1 | Baseline green; 1 assertion failure after the identified source change; zero skips or execution errors. |
| moving-extrinsic-solves-body-orientation | 1 | Exit 0; 1/1; 0 skipped. |
| moving-extrinsic-gap-and-reconnect | 1 | Exit 0; 1/1; 0 skipped. |
| mount-staleness-mutation | 1 | Baseline green; 1 assertion failure after the identified source change; zero skips or execution errors. |
| mount-calibration-mutation | 1 | Baseline green; 1 assertion failure after the identified source change; zero skips or execution errors. |
| mount-uncertainty-mutation | 1 | Baseline green; 1 assertion failure after the identified source change; zero skips or execution errors. |
| bounded-work-on-deadline | 1 | Exit 0; 25/25; 0 skipped. |
| rolling-residual-budget-fault | 1 | Baseline green; 1 assertion failure after the identified source change; zero skips or execution errors. |

Command: `python -m aerospatial_tools.Validation.audit_gate capability-score`.
59/59 gates, 100/100. Sixteen controlled source mutations turned their negative assertions red.

```json
{"categories": [{"category": "Runtime architecture", "gates": [{"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "installed-interface-identity", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 44, "errors": 0, "expected": 44, "expected_failures": 0, "failures": 0, "passed": true, "run": 44, "skipped": 0}}, "gate": "camera-service-contract", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 8, "errors": 0, "expected": 8, "expected_failures": 0, "failures": 0, "passed": true, "run": 8, "skipped": 0}}, "gate": "host-sensor-contract", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "durable-host-example", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 9, "errors": 0, "expected": 9, "expected_failures": 0, "failures": 0, "passed": true, "run": 9, "skipped": 0}}, "gate": "required-suite-enforcement", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "independent-clock-ownership", "status": 1}], "passed": 6, "score": 15.0, "total": 6, "weight": 15}, {"category": "Fusion and telemetry observations", "gates": [{"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "telemetry-joint-observation", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "telemetry-delay-and-faults", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "telemetry-receipt-and-recovery", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "INNOVATION_SIGMA = 3", "to": "INNOVATION_SIGMA = float(\"inf\")"}, "module": "consumer_fusion", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "telemetry-innovation"}, "gate": "telemetry-innovation-mutation", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "effective_ns = sample.receipt_ns - round(m.delay_s * SECOND)", "to": "effective_ns = sample.receipt_ns"}, "module": "consumer_fusion", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "telemetry-clock"}, "gate": "telemetry-clock-mutation", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "sample.sequence <= self._sequence or", "to": "False or"}, "module": "consumer_fusion", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "telemetry-order"}, "gate": "telemetry-order-mutation", "status": 1}], "passed": 6, "score": 20.0, "total": 6, "weight": 20}, {"category": "Visual frontend and degradation", "gates": [{"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 8, "errors": 0, "expected": 8, "expected_failures": 0, "failures": 0, "passed": true, "run": 8, "skipped": 0}}, "gate": "tracked-visual-suppression", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 4, "errors": 0, "expected": 4, "expected_failures": 0, "failures": 0, "passed": true, "run": 4, "skipped": 0}}, "gate": "visual-weak-texture", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 3, "errors": 0, "expected": 3, "expected_failures": 0, "failures": 0, "passed": true, "run": 3, "skipped": 0}}, "gate": "visual-parser-bounds", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 20, "errors": 0, "expected": 20, "expected_failures": 0, "failures": 0, "passed": true, "run": 20, "skipped": 0}}, "gate": "independent-public-method", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "consumer-video-without-exposure", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 20, "errors": 0, "expected": 20, "expected_failures": 0, "failures": 0, "passed": true, "run": 20, "skipped": 0}}, "gate": "camera-imu-input-quality", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"cases": [{"accepted_pairs": 29, "attitude_error_deg": {"median": 0.0824712917908779, "p95": 0.5526050634267281, "rmse": 0.22691462509724664}, "checks": {"attitude": true, "position": true, "tracking_success": true}, "expected_pairs": 30, "frames": 31, "minimum_tracking_success_rate": 0.75, "passed": true, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "receipt_delay_ns_max": 92000000, "receipt_delay_ns_min": 68000000, "rejections": {"unconstrained-homography": 1}, "relative_position_error_unit_baseline": {"median": 0.043068797170983095, "p95": 0.1272027984718665, "rmse": 0.0659164283750789}, "scenario": "compression", "stream": "raw", "track_quality": {"candidate_tracks": {"median": 1032.5, "p95": 1112.1, "rmse": 1030.1192325810316}, "feature_tracking_success_rate": {"median": 0.8692903868031854, "p95": 0.936756844567666, "rmse": 0.8718548052691235}, "inlier_fraction": {"median": 0.95964844268065, "p95": 0.9912353404133347, "rmse": 0.9286012480138978}, "inlier_tracks": {"median": 990.5, "p95": 1087.75, "rmse": 956.399567823686}, "occupied_cells": {"median": 24.0, "p95": 24.0, "rmse": 24.0}}, "tracking_success_rate": 0.9666666666666667}, {"accepted_pairs": 26, "attitude_error_deg": {"median": 0.37224757760222854, "p95": 1.4249615055813527, "rmse": 0.7039870628799787}, "bitstream_sha256": "22bf774f3109fb030bcdb0e1a52cfdd9505db7a588edfc6509f75c82236618ac", "checks": {"attitude": true, "position": true, "tracking_success": true}, "codec": "h264", "delta_from_raw": {"attitude_error_deg_median": 0.2897762858113506, "feature_tracking_success_rate_median": -0.15323979906179153, "pair_tracking_success_rate": -0.09999999999999998, "relative_position_error_unit_baseline_median": 0.11362164180066624}, "expected_pairs": 30, "frames": 31, "keyframe_indices": [0, 5, 10, 15, 20, 25, 30], "keyframe_interval_frames": 5, "measured_bitrate_bps": 196790, "minimum_tracking_success_rate": 0.75, "passed": true, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "receipt_delay_ns_max": 92000000, "receipt_delay_ns_min": 68000000, "rejections": {"no-distributed-majority": 4}, "relative_position_error_unit_baseline": {"median": 0.15669043897164933, "p95": 0.557450030775822, "rmse": 0.28496001993670345}, "scenario": "compression", "stream": "h264", "target_bitrate_bps": 150000, "track_quality": {"candidate_tracks": {"median": 856.0, "p95": 1096.4, "rmse": 838.8134476747497}, "feature_tracking_success_rate": {"median": 0.7160505877413939, "p95": 0.9136666666666666, "rmse": 0.7023117299358871}, "inlier_fraction": {"median": 0.6899019917245248, "p95": 0.8746774430942776, "rmse": 0.6755462790130119}, "inlier_tracks": {"median": 581.5, "p95": 847.4999999999998, "rmse": 579.9447962234567}, "occupied_cells": {"median": 24.0, "p95": 24.0, "rmse": 21.87007087322764}}, "tracking_success_rate": 0.8666666666666667}, {"accepted_pairs": 28, "attitude_error_deg": {"median": 0.3052987933447271, "p95": 0.7804069998023534, "rmse": 0.4215098670092709}, "bitstream_sha256": "cfdbe671955c19ce465d2d8709ef57158ece0ed65284587b20ae96a7d15c9c74", "checks": {"attitude": true, "position": true, "tracking_success": true}, "codec": "h264", "delta_from_raw": {"attitude_error_deg_median": 0.2228275015538492, "feature_tracking_success_rate_median": -0.053610781906134775, "pair_tracking_success_rate": -0.033333333333333326, "relative_position_error_unit_baseline_median": 0.08875318495936148}, "expected_pairs": 30, "frames": 31, "keyframe_indices": [0, 20], "keyframe_interval_frames": 20, "measured_bitrate_bps": 173151, "minimum_tracking_success_rate": 0.75, "passed": true, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "receipt_delay_ns_max": 92000000, "receipt_delay_ns_min": 68000000, "rejections": {"no-distributed-majority": 2}, "relative_position_error_unit_baseline": {"median": 0.13182198213034457, "p95": 0.3136750133416612, "rmse": 0.17600945759368614}, "scenario": "compression", "stream": "h264", "target_bitrate_bps": 150000, "track_quality": {"candidate_tracks": {"median": 978.0, "p95": 1082.1499999999999, "rmse": 968.0930223898941}, "feature_tracking_success_rate": {"median": 0.8156796048970506, "p95": 0.9017916666666667, "rmse": 0.8077046640667701}, "inlier_fraction": {"median": 0.7943549540347293, "p95": 0.9496732995214527, "rmse": 0.7797041427605441}, "inlier_tracks": {"median": 790.5, "p95": 1002.65, "rmse": 759.7382005226099}, "occupied_cells": {"median": 24.0, "p95": 24.0, "rmse": 23.29162939770423}}, "tracking_success_rate": 0.9333333333333333}, {"accepted_pairs": 30, "attitude_error_deg": {"median": 0.16353308619420331, "p95": 0.4126817225725994, "rmse": 0.23225814578979076}, "bitstream_sha256": "57702146608fc703198c8197ee1882d75142dee2dfccf1410eed9d5f99ac54c6", "checks": {"attitude": true, "position": true, "tracking_success": true}, "codec": "h264", "delta_from_raw": {"attitude_error_deg_median": 0.08106179440332542, "feature_tracking_success_rate_median": 0.0015429465301479706, "pair_tracking_success_rate": 0.033333333333333326, "relative_position_error_unit_baseline_median": 0.029794766557516936}, "expected_pairs": 30, "frames": 31, "keyframe_indices": [0, 5, 10, 15, 20, 25, 30], "keyframe_interval_frames": 5, "measured_bitrate_bps": 771597, "minimum_tracking_success_rate": 0.75, "passed": true, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "receipt_delay_ns_max": 92000000, "receipt_delay_ns_min": 68000000, "rejections": {}, "relative_position_error_unit_baseline": {"median": 0.07286356372850003, "p95": 0.1644117866795963, "rmse": 0.09394245793727171}, "scenario": "compression", "stream": "h264", "target_bitrate_bps": 600000, "track_quality": {"candidate_tracks": {"median": 1042.0, "p95": 1120.95, "rmse": 1043.5419333532634}, "feature_tracking_success_rate": {"median": 0.8708333333333333, "p95": 0.9344740408673895, "rmse": 0.8744016955872118}, "inlier_fraction": {"median": 0.9553555774962399, "p95": 0.9914881853801591, "rmse": 0.9140711814390186}, "inlier_tracks": {"median": 992.0, "p95": 1089.6, "rmse": 956.3644702727094}, "occupied_cells": {"median": 24.0, "p95": 24.0, "rmse": 24.0}}, "tracking_success_rate": 1.0}, {"accepted_pairs": 30, "attitude_error_deg": {"median": 0.14510354755803997, "p95": 0.6576830741530515, "rmse": 0.2835072213160869}, "bitstream_sha256": "645eecd0813077a1acb9421b8dfa719ebb5c68b93f8e23d5251924ca026cdb87", "checks": {"attitude": true, "position": true, "tracking_success": true}, "codec": "h264", "delta_from_raw": {"attitude_error_deg_median": 0.06263225576716208, "feature_tracking_success_rate_median": 0.008329764967472286, "pair_tracking_success_rate": 0.033333333333333326, "relative_position_error_unit_baseline_median": 0.01822794571377989}, "expected_pairs": 30, "frames": 31, "keyframe_indices": [0, 20], "keyframe_interval_frames": 20, "measured_bitrate_bps": 674870, "minimum_tracking_success_rate": 0.75, "passed": true, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "receipt_delay_ns_max": 92000000, "receipt_delay_ns_min": 68000000, "rejections": {}, "relative_position_error_unit_baseline": {"median": 0.061296742884762986, "p95": 0.1711846590352709, "rmse": 0.0943390000823939}, "scenario": "compression", "stream": "h264", "target_bitrate_bps": 600000, "track_quality": {"candidate_tracks": {"median": 1049.0, "p95": 1122.1, "rmse": 1049.9923174322118}, "feature_tracking_success_rate": {"median": 0.8776201517706577, "p95": 0.9362916666666666, "rmse": 0.8776782958420171}, "inlier_fraction": {"median": 0.9371944224712411, "p95": 0.9833686258544008, "rmse": 0.8784379581492591}, "inlier_tracks": {"median": 961.0, "p95": 1093.3, "rmse": 924.5224352785243}, "occupied_cells": {"median": 24.0, "p95": 24.0, "rmse": 24.0}}, "tracking_success_rate": 1.0}, {"accepted_pairs": 21, "attitude_error_deg": {"median": 0.23411346319916404, "p95": 0.9977918605446967, "rmse": 0.5198050753904842}, "checks": {"attitude": true, "position": true, "tracking_success": true}, "expected_pairs": 30, "frames": 31, "minimum_tracking_success_rate": 0.25, "passed": true, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "receipt_delay_ns_max": 92000000, "receipt_delay_ns_min": 68000000, "rejections": {"unconstrained-homography": 9}, "relative_position_error_unit_baseline": {"median": 0.09226051539152769, "p95": 0.2933669289111239, "rmse": 0.1487317514002113}, "scenario": "weak-texture", "stream": "raw", "track_quality": {"candidate_tracks": {"median": 150.5, "p95": 195.75, "rmse": 156.58416267298554}, "feature_tracking_success_rate": {"median": 0.6152088597387237, "p95": 0.7627171314741036, "rmse": 0.6128950986715348}, "inlier_fraction": {"median": 0.8598102234465871, "p95": 0.995, "rmse": 0.8410414435114856}, "inlier_tracks": {"median": 125.5, "p95": 183.49999999999997, "rmse": 131.78656987720714}, "occupied_cells": {"median": 9.0, "p95": 13.549999999999997, "rmse": 9.266426855410161}}, "tracking_success_rate": 0.7}, {"accepted_pairs": 17, "attitude_error_deg": {"median": 0.33656336361190264, "p95": 1.0820085708328864, "rmse": 0.6511372092503471}, "bitstream_sha256": "a8668dcc0cc79727159007d1c6b9d8cb3d37603777c69c2ba717ede5837e7390", "checks": {"attitude": true, "position": true, "tracking_success": true}, "codec": "h264", "delta_from_raw": {"attitude_error_deg_median": 0.1024499004127386, "feature_tracking_success_rate_median": 0.05190989926780332, "pair_tracking_success_rate": -0.1333333333333333, "relative_position_error_unit_baseline_median": 0.04808831714163456}, "expected_pairs": 30, "frames": 31, "keyframe_indices": [0, 5, 10, 15, 20, 25, 30], "keyframe_interval_frames": 5, "measured_bitrate_bps": 173440, "minimum_tracking_success_rate": 0.25, "passed": true, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "receipt_delay_ns_max": 92000000, "receipt_delay_ns_min": 68000000, "rejections": {"no-distributed-majority": 1, "unconstrained-homography": 12}, "relative_position_error_unit_baseline": {"median": 0.14034883253316224, "p95": 0.348308509774977, "rmse": 0.2078441402599152}, "scenario": "weak-texture", "stream": "h264", "target_bitrate_bps": 150000, "track_quality": {"candidate_tracks": {"median": 170.0, "p95": 205.55, "rmse": 170.0665555990752}, "feature_tracking_success_rate": {"median": 0.6671187590065271, "p95": 0.8489055101900774, "rmse": 0.6750448238859633}, "inlier_fraction": {"median": 0.8636935112104491, "p95": 0.9976439790575916, "rmse": 0.8562134683526191}, "inlier_tracks": {"median": 147.0, "p95": 202.64999999999998, "rmse": 149.8821759471975}, "occupied_cells": {"median": 9.0, "p95": 15.0, "rmse": 9.826834010334492}}, "tracking_success_rate": 0.5666666666666667}, {"accepted_pairs": 30, "attitude_error_deg": {"median": 0.24338296548505753, "p95": 0.6470513645283513, "rmse": 0.3276675476535379}, "checks": {"attitude": true, "position": true, "tracking_success": true}, "expected_pairs": 30, "frames": 31, "minimum_tracking_success_rate": 0.5, "passed": true, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "receipt_delay_ns_max": 92000000, "receipt_delay_ns_min": 68000000, "rejections": {}, "relative_position_error_unit_baseline": {"median": 0.07195385608090084, "p95": 0.1222204377025938, "rmse": 0.08437127542797088}, "scenario": "rapid-motion", "stream": "raw", "track_quality": {"candidate_tracks": {"median": 840.5, "p95": 974.1, "rmse": 849.6669543611387}, "feature_tracking_success_rate": {"median": 0.703106608492915, "p95": 0.8164674599831508, "rmse": 0.7169442100553374}, "inlier_fraction": {"median": 0.9624778931052984, "p95": 0.9857207520301083, "rmse": 0.949959821381131}, "inlier_tracks": {"median": 798.5, "p95": 952.65, "rmse": 810.1936394056258}, "occupied_cells": {"median": 24.0, "p95": 24.0, "rmse": 23.676993052328246}}, "tracking_success_rate": 1.0}, {"accepted_pairs": 30, "attitude_error_deg": {"median": 0.43650179199027256, "p95": 1.5141463439456304, "rmse": 0.7117909273205726}, "bitstream_sha256": "c243b98b3ec0c0bac819f5722b52e2b4ba3a52702b21c40acc5dd84763b7a7f1", "checks": {"attitude": true, "position": true, "tracking_success": true}, "codec": "h264", "delta_from_raw": {"attitude_error_deg_median": 0.19311882650521503, "feature_tracking_success_rate_median": -0.06428390155779184, "pair_tracking_success_rate": 0.0, "relative_position_error_unit_baseline_median": 0.07011800156946534}, "expected_pairs": 30, "frames": 31, "keyframe_indices": [0, 5, 10, 15, 20, 25, 30], "keyframe_interval_frames": 5, "measured_bitrate_bps": 195943, "minimum_tracking_success_rate": 0.5, "passed": true, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "receipt_delay_ns_max": 92000000, "receipt_delay_ns_min": 68000000, "rejections": {}, "relative_position_error_unit_baseline": {"median": 0.14207185765036617, "p95": 0.31132893006517515, "rmse": 0.1809460292687693}, "scenario": "rapid-motion", "stream": "h264", "target_bitrate_bps": 150000, "track_quality": {"candidate_tracks": {"median": 764.0, "p95": 932.0, "rmse": 743.6949195290589}, "feature_tracking_success_rate": {"median": 0.6388227069351231, "p95": 0.7766666666666666, "rmse": 0.6211675810504608}, "inlier_fraction": {"median": 0.6799878778296045, "p95": 0.8210528414755732, "rmse": 0.6940872607827383}, "inlier_tracks": {"median": 517.5, "p95": 733.9, "rmse": 527.9457358479184}, "occupied_cells": {"median": 24.0, "p95": 24.0, "rmse": 23.1069974971508}}, "tracking_success_rate": 1.0}, {"accepted_pairs": 30, "attitude_error_deg": {"median": 0.3221180196502408, "p95": 0.9828501286801588, "rmse": 0.4696314269413581}, "checks": {"attitude": true, "position": true, "tracking_success": true}, "expected_pairs": 30, "frames": 31, "minimum_tracking_success_rate": 0.75, "passed": true, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "receipt_delay_ns_max": 92000000, "receipt_delay_ns_min": 68000000, "rejections": {}, "relative_position_error_unit_baseline": {"median": 0.08534756254560508, "p95": 0.25349512474343766, "rmse": 0.12624432062701593}, "scenario": "lighting-change", "stream": "raw", "track_quality": {"candidate_tracks": {"median": 981.0, "p95": 1071.5, "rmse": 959.2098136834645}, "feature_tracking_success_rate": {"median": 0.8345328817386396, "p95": 0.9146466793805449, "rmse": 0.8122687686593203}, "inlier_fraction": {"median": 0.9139818904825358, "p95": 0.9726117378266457, "rmse": 0.896134951203607}, "inlier_tracks": {"median": 892.5, "p95": 1020.85, "rmse": 867.952878905301}, "occupied_cells": {"median": 24.0, "p95": 24.0, "rmse": 23.934633205183378}}, "tracking_success_rate": 1.0}, {"accepted_pairs": 24, "attitude_error_deg": {"median": 0.38779935247082664, "p95": 1.2864757590653932, "rmse": 0.665392755597822}, "bitstream_sha256": "476127f2f384558137406707c3a2afc514735ee31342671637f0b440d988057d", "checks": {"attitude": true, "position": true, "tracking_success": true}, "codec": "h264", "delta_from_raw": {"attitude_error_deg_median": 0.06568133282058586, "feature_tracking_success_rate_median": -0.16661621507197288, "pair_tracking_success_rate": -0.19999999999999996, "relative_position_error_unit_baseline_median": 0.06266327551065598}, "expected_pairs": 30, "frames": 31, "keyframe_indices": [0, 5, 10, 15, 20, 25, 30], "keyframe_interval_frames": 5, "measured_bitrate_bps": 192599, "minimum_tracking_success_rate": 0.75, "passed": true, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "receipt_delay_ns_max": 92000000, "receipt_delay_ns_min": 68000000, "rejections": {"no-distributed-majority": 5, "translation-below-pixel-observability": 1}, "relative_position_error_unit_baseline": {"median": 0.14801083805626106, "p95": 0.31239290016948784, "rmse": 0.18479374575235957}, "scenario": "lighting-change", "stream": "h264", "target_bitrate_bps": 150000, "track_quality": {"candidate_tracks": {"median": 801.5, "p95": 1014.3999999999999, "rmse": 778.6696989096212}, "feature_tracking_success_rate": {"median": 0.6679166666666667, "p95": 0.8582064297800338, "rmse": 0.6518861416845263}, "inlier_fraction": {"median": 0.6167511590623511, "p95": 0.8531545619273002, "rmse": 0.614262636951176}, "inlier_tracks": {"median": 475.0, "p95": 844.3499999999993, "rmse": 506.07907814227343}, "occupied_cells": {"median": 24.0, "p95": 24.0, "rmse": 21.854061407436376}}, "tracking_success_rate": 0.8}, {"accepted_pairs": 28, "attitude_error_deg": {"median": 0.1622148393798556, "p95": 0.6785023337022369, "rmse": 0.3515344306551603}, "checks": {"attitude": true, "position": true, "tracking_success": true}, "expected_pairs": 30, "frames": 31, "minimum_tracking_success_rate": 0.75, "passed": true, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "receipt_delay_ns_max": 92000000, "receipt_delay_ns_min": 68000000, "rejections": {"unconstrained-homography": 2}, "relative_position_error_unit_baseline": {"median": 0.06058984541698253, "p95": 0.25270960767955003, "rmse": 0.11556546830513252}, "scenario": "moving-objects", "stream": "raw", "track_quality": {"candidate_tracks": {"median": 960.5, "p95": 1043.75, "rmse": 945.8766304333774}, "feature_tracking_success_rate": {"median": 0.823118111530295, "p95": 0.8729043288310728, "rmse": 0.8114766673359032}, "inlier_fraction": {"median": 0.9233725548130317, "p95": 0.9726400800732538, "rmse": 0.8948740942415736}, "inlier_tracks": {"median": 883.5, "p95": 985.05, "rmse": 846.9793189131991}, "occupied_cells": {"median": 23.0, "p95": 24.0, "rmse": 23.116372264407463}}, "tracking_success_rate": 0.9333333333333333}, {"accepted_pairs": 26, "attitude_error_deg": {"median": 0.49530361659574934, "p95": 1.516660537534191, "rmse": 0.9026870056936075}, "bitstream_sha256": "0bf9d52dad995ce9b353dadfbce8bc08fb4573009c204844f5a9cd752df3731b", "checks": {"attitude": true, "position": true, "tracking_success": true}, "codec": "h264", "delta_from_raw": {"attitude_error_deg_median": 0.33308877721589375, "feature_tracking_success_rate_median": -0.09291708203669458, "pair_tracking_success_rate": -0.06666666666666665, "relative_position_error_unit_baseline_median": 0.09290973396503724}, "expected_pairs": 30, "frames": 31, "keyframe_indices": [0, 5, 10, 15, 20, 25, 30], "keyframe_interval_frames": 5, "measured_bitrate_bps": 202452, "minimum_tracking_success_rate": 0.75, "passed": true, "position_reference": "camera-relative translation chord on unit baseline; no metric scale", "receipt_delay_ns_max": 92000000, "receipt_delay_ns_min": 68000000, "rejections": {"no-distributed-majority": 2, "translation-below-pixel-observability": 1, "unconstrained-homography": 1}, "relative_position_error_unit_baseline": {"median": 0.15349957938201977, "p95": 0.5544969048748479, "rmse": 0.2553061821128189}, "scenario": "moving-objects", "stream": "h264", "target_bitrate_bps": 150000, "track_quality": {"candidate_tracks": {"median": 875.5, "p95": 1058.1, "rmse": 818.3745678681207}, "feature_tracking_success_rate": {"median": 0.7302010294936004, "p95": 0.8817499999999999, "rmse": 0.6832213832342764}, "inlier_fraction": {"median": 0.7121715846233843, "p95": 0.8755636906475757, "rmse": 0.7137078162839299}, "inlier_tracks": {"median": 604.0, "p95": 821.9999999999999, "rmse": 598.6057968312703}, "occupied_cells": {"median": 23.0, "p95": 24.0, "rmse": 21.52982427548663}}, "tracking_success_rate": 0.8666666666666667}], "discovered": 13, "errors": 0, "expected": 13, "expected_failures": 0, "failures": 0, "hardware_attested": false, "passed": true, "reference": "deterministic ray-projected passive camera scenes; independent analytic poses", "run": 13, "skipped": 0, "toolchain": {"ffmpeg": "ffmpeg version 7.1.6-0+deb13u1 Copyright (c) 2000-2026 the FFmpeg developers", "numpy": "2.5.5", "opencv": "5.1.0"}}}, "gate": "aerial-coded-motion-matrix", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 4, "errors": 0, "expected": 4, "expected_failures": 0, "failures": 0, "passed": true, "run": 4, "skipped": 0}}, "gate": "aerial-geometric-observability", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 6, "errors": 0, "expected": 6, "expected_failures": 0, "failures": 0, "passed": true, "run": 6, "skipped": 0}}, "gate": "coded-fixture-provenance", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 6, "errors": 0, "expected": 6, "expected_failures": 0, "failures": 0, "passed": true, "run": 6, "skipped": 0}}, "gate": "visual-place-retrieval", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 3, "errors": 0, "expected": 3, "expected_failures": 0, "failures": 0, "passed": true, "run": 3, "skipped": 0}}, "gate": "public-revisit-truth-isolation", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 3, "injection": {"from": "if first.repetitive or second.repetitive:", "to": "if False:"}, "module": "VisualFrontend.place_recognition", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 3, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "loop-repetitive-appearance"}, "gate": "loop-repetitive-appearance", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "            err = _epipolar_errors(a[train], b[train], a, b, first.intrinsics)", "to": "            err = np.zeros(len(a), dtype=np.float64)"}, "module": "VisualFrontend.place_recognition", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "loop-permuted-geometry"}, "gate": "loop-permuted-geometry", "status": 1}], "passed": 13, "score": 20.0, "total": 13, "weight": 20}, {"category": "Backend optimization and loop closure", "gates": [{"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "loop-reduces-residual", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "invalid-loop-rollback", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "optimizer-error-isolation", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "loop-baseline-preservation", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "optimizer-stale-results", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 13, "errors": 0, "expected": 13, "expected_failures": 0, "failures": 0, "passed": true, "run": 13, "skipped": 0}}, "gate": "map-transaction-rollback", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 4, "errors": 0, "expected": 4, "expected_failures": 0, "failures": 0, "passed": true, "run": 4, "skipped": 0}}, "gate": "durable-loop-and-revocation", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "fixed-origin-long-route-drift", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "if not LoopClosureValidator().accept(measured, probe):", "to": "if False:"}, "module": "Tracking.global_loop", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "loop-counterfeit-proof"}, "gate": "loop-counterfeit-proof", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "row.update(active=False, contradiction=evidence,", "to": "row.update(active=True, contradiction=evidence,"}, "module": "Tracking.global_loop", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "loop-retained-revocation"}, "gate": "loop-retained-revocation", "status": 1}], "passed": 10, "score": 15.0, "total": 10, "weight": 15}, {"category": "Mapping and geospatial alignment", "gates": [{"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 5, "errors": 0, "expected": 5, "expected_failures": 0, "failures": 0, "passed": true, "run": 5, "skipped": 0}}, "gate": "surveyed-cross-rig-alignment", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "metric-map-closure", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "map-catalog-ambiguity", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "map-false-place-rejection", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 2, "errors": 0, "expected": 2, "expected_failures": 0, "failures": 0, "passed": true, "run": 2, "skipped": 0}}, "gate": "map-capacity-and-archive-rejection", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "map-registration-holdout", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 8, "errors": 0, "expected": 8, "expected_failures": 0, "failures": 0, "passed": true, "run": 8, "skipped": 0}}, "gate": "certified-low-parallax-ground-scale", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "if h.plane_certified is not True or not isinstance(h.datum, str) or not h.datum.strip():", "to": "if not isinstance(h.datum, str) or not h.datum.strip():"}, "module": "ground_scale", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "ground-reference-certification"}, "gate": "uncertified-plane-fault", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 4, "errors": 0, "expected": 4, "expected_failures": 0, "failures": 0, "passed": true, "run": 4, "skipped": 0}}, "gate": "passive-and-embedded-closure-session", "status": 1}], "passed": 9, "score": 15.0, "total": 9, "weight": 15}, {"category": "Calibration and time offset", "gates": [{"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "clock-offset-and-jitter", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "clock-step-and-ambiguity", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "if np.sqrt(np.mean(y*y)) <= NOISE:", "to": "if False:"}, "module": "callback_alignment", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "clock-excitation"}, "gate": "clock-excitation-mutation", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "if np.min(objectives[outer])-objectives[best] <= CHI_SQUARE:", "to": "if False:"}, "module": "callback_alignment", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "clock-confidence"}, "gate": "clock-confidence-mutation", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "if self._last is not None and any(abs(current-prior) >= PERIOD\n                                          for prior in (self._last, *recent)):", "to": "if False:"}, "module": "callback_alignment", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "clock-discontinuity"}, "gate": "clock-discontinuity-mutation", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 2, "errors": 0, "expected": 2, "expected_failures": 0, "failures": 0, "passed": true, "run": 2, "skipped": 0}}, "gate": "inertial-clock-compatibility", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 4, "errors": 0, "expected": 4, "expected_failures": 0, "failures": 0, "passed": true, "run": 4, "skipped": 0}}, "gate": "calibrated-row-scan", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "line_offsets = -line_offsets", "to": "line_offsets = line_offsets"}, "module": "rolling_shutter", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "rolling-scan-direction"}, "gate": "rolling-scan-direction-fault", "status": 1}], "passed": 8, "score": 10.0, "total": 8, "weight": 10}, {"category": "Robustness and graceful degradation", "gates": [{"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "moving-extrinsic-solves-body-orientation", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}}, "gate": "moving-extrinsic-gap-and-reconnect", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "if last-first > MAX_BRACKET_NS or now_ns-(first+self._delay) > MAX_AGE_NS:", "to": "if now_ns-(first+self._delay) > MAX_AGE_NS:"}, "module": "moving_mount", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "mount-staleness"}, "gate": "mount-staleness-mutation", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "body_from_camera = self._body_from_mount @ relative @ self._mount_from_camera", "to": "body_from_camera = relative"}, "module": "moving_mount", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "mount-calibration"}, "gate": "mount-calibration-mutation", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "if sigma > self._maximum_sigma:", "to": "if False:"}, "module": "moving_mount", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "mount-uncertainty"}, "gate": "mount-uncertainty-mutation", "status": 1}, {"evidence": {"error": null, "exit_code": 0, "result": {"discovered": 25, "errors": 0, "expected": 25, "expected_failures": 0, "failures": 0, "passed": true, "run": 25, "skipped": 0}}, "gate": "bounded-work-on-deadline", "status": 1}, {"evidence": {"baseline": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 0, "passed": true, "run": 1, "skipped": 0}, "baseline_passed": true, "error": null, "failures": 1, "injection": {"from": "if not math.isfinite(bound) or bound > max_residual_px:", "to": "if not math.isfinite(bound):"}, "module": "rolling_shutter", "mutant": {"discovered": 1, "errors": 0, "expected": 1, "expected_failures": 0, "failures": 1, "passed": false, "run": 1, "skipped": 0}, "mutant_red": true, "mutation": "rolling-residual-budget"}, "gate": "rolling-residual-budget-fault", "status": 1}], "passed": 7, "score": 5.0, "total": 7, "weight": 5}], "maximum": 100, "passed": true, "total_score": 100.0}
```
## Verified full EuRoC stereo and inertial replay

Source commit `619348879d59550de19467aa52059847ac7480e9`. The estimator
uses bidirectional stereo depth checks, a bounded spatial reserve, and
independent cross-exposure depth support before retrying a rejected fit.
When the online-style anchor schedule loses exposures, the offline
qualification may replay the complete sensor sequence with bounded metric
anchors. It keeps one coherent trajectory, preserves every already accepted
source exposure, and opens the reference only after sealing the selected
estimate. The input archives, source frontiers, and all accuracy and timing
limits are retained.

### Reference availability in the original Easy capture

The original [ETH Research Collection deposit](https://doi.org/10.3929/ethz-b-000690084)
contains both the original ASL archive and the original ROS bag. The
ASL export has 2,871 matching state-reference poses for 2,912 exposures
under the frozen 20 ms interpolation bound. Its raw independent Vicon
export supplies 2,895 brackets. It ends at `1403715417988117504` ns, 824,025,600 ns
before the last camera exposure. The 17 absent optical measurements cover
camera indices 2895 through 2911 inclusive; the first and last of those
exposures are `1403715418012143104` and `1403715418812143104` ns.

The original ROS bag was independently scanned in full from the same
publisher deposit. Its nested SHA-256 is
`6dc6192fac63dd0a05ba745548b41fe8cae14724168a98865a81d37e681bbc81`.
It also contains 2,912 exposures per camera and 14,629 raw Vicon records.
The final optical header timestamp is `1403715417988117476` ns, while the
final camera header is `1403715418812143000` ns. Neither the secondary IMU
topic nor motor-speed telemetry provides an independent optical pose.
The [OpenVINS correction](https://docs.openvins.com/gs-datasets.html)
uses the camera rig's IMU and ends near the same raw optical boundary; its
published corrected last sample is `1403715417.96214` seconds. The alternate
OpenVINS original export gives the same 2,871 brackets as the publisher's
smoothed reference. No interpolation beyond the observed optical interval,
sensor-derived replacement labels, or cropped replay was used.

### Retained adverse trials

| Full Medium trial | Accepted exposures | Position RMSE | Orientation RMSE | Result |
| --- | ---: | ---: | ---: | ---: |
| Original primary batch schedule | 1,699/1,710 | 0.2752 m | 5.3048 deg | 0 |
| Existing eligible-anchor schedule with the original solve | 1,705/1,710 | 0.3328 m | 5.1333 deg | 0 |
| Spatial reserve and primary batch schedule | 1,701/1,710 | 0.2863 m | 5.1421 deg | 0 |
| Spatial reserve at the configured maximum feature cap | 1,701/1,710 | 0.3039 m | 5.8667 deg | 0 |
| Cross-exposure depth support and primary batch schedule | 1,707/1,710 | 0.2803 m | 4.6483 deg | 0 |
| Cross-exposure depth support and speculative next-exposure confirmation | 1,709/1,710 | 0.2005 m | 3.4833 deg | 0 |

The raw failures remained visible. The primary replay lost exposures
93, 101–106, 1490–1492, and 1676; the rejected fit near exposure 101 showed
conflicting stereo geometry and inertial residuals. A same-window refit with
corroborated binocular measurements restored that group. An isolated
lookahead experiment still lost exposure 1489 and was not selected.

### Reproduction

Use the original inner ZIP files no matter where the two archives were
downloaded. Their pinned digests and rights are listed in
[the public data contract](Docs/ReleaseEngineering/public-sequence-truth.md)
and [the frozen thresholds](Docs/ReleaseEngineering/thresholds.md).

```sh
export OPENBLAS_NUM_THREADS=1
audit-gate sequence-truth /path/to/V1_01_easy.zip
audit-gate sequence-truth /path/to/V1_02_medium.zip
audit-gate strict-tests --expected-count 9 ToolkitTests.Mapping.test_stereo_visual_reserve ToolkitTests.Mapping.test_stereo_anchor_replay
python -m aerospatial_tools.VisualQualification.public_revisit /path/to/V1_01_easy.zip
python -m aerospatial_tools.VisualQualification.public_revisit /path/to/V1_02_medium.zip
python -m aerospatial_tools.VisualQualification.public_aerial_replay /path/to/V1_01_easy.zip
python Scripts/Validation/run-regression-suite.py all
audit-gate capability-score
```

The consensus-bypass mutant admitted all 12 intentionally damaged anchor
depths; its required test failed with exit 1. The exposure-frontier bypass
mutant admitted a retry with a changed source timestamp; its required test
failed with exit 1. Mutations were restricted to fresh temporary copies.

### Exact acceptance results

| Gate | Status | Evidence |
| --- | ---: | --- |
| Medium full stereo/IMU trajectory | 1 | 1,710/1,710 poses and independently measured optical references; 0.206282 m / 3.357491 deg RMSE; 0.093677 m / 1.977527 deg relative p95; exact rollback/retry. |
| Original Easy full estimator output | 1 | 2,912/2,912 original exposures estimated, without reference access; 0.236717 m and 3.983424 deg RMSE on the 2,871 publisher reference poses. |
| Original Easy independent full reference | 0 | The legacy state-reference stream supplies 2,871/2,912 brackets; independent raw Vicon supplies 2,895/2,912. Both publisher encodings end before the final 17 camera exposures. |
| Original Easy strict revisit relevance | 0 | No eligible positives under the existing labels. Five negative and one indeterminate projective overlaps; no metric edge. Independent raw optical rescoring also found no eligible positives. |
| Easy simulated recorded revisit | 0 | 125 verified simulated returns; five retained negative overlaps from the original portion and three accepted returns with unresolved reference. No metric edge. |
| Medium public revisit relevance | 1 | One of three labelled returns accepted and no accepted false match over 57 purely negative queries. The accepted image overlap is projective, not a metric pose constraint. |
| Easy H.264 full transport replay | 1 | 2,912/2,912 decoded frames and 2,911/2,911 pair evaluations; same pinned bitstream digest. |
| Easy H.264 full translation evidence | 0 | 570/2,911 accepted pairs, 41 unavailable reference comparisons, and 1.889414 unit-baseline relative translation p95 among accepted pairs. |
| Previously qualified TUM-VIE optical sequence | 1 | 429/429 estimates and references; 0.018941 m / 0.290588 deg RMSE. |
| Stereo recovery and failure isolation | 1 | 9/9 focused tests and both adverse source mutations red. |
| Clean Python and native regression | 1 | 731/731 Python, no skips; 44/44 native; naming hits: 0. |
| Foundation CI | 0 | [Exact source run](https://github.com/hwspen7/AeroSpatial/actions/runs/50515156566): the macOS regression reported one inference teardown test failure on the initial attempt. |
| iPhone simulator | 1 | [Exact source run](https://github.com/hwspen7/AeroSpatial/actions/runs/50515156504): success; iPhone 16 Pro, iOS 18.5, 23 tests, no failures. |

The H.264 replay used the unchanged decoder, frontend, reference reader and
score code from branch baseline `72516bb`; the raw output above remains a
transport result, not a metric-accuracy qualification or device result.

```text
$ audit-gate sequence-truth /path/to/V1_01_easy.zip
exit 1
{"attitude_rmse_deg": 3.9834243289899094, "checks": {"attitude": true, "coverage": false, "position": true, "relative_attitude": true, "relative_position": true}, "coverage": 0.9859203296703297, "covered_frames": 2871, "estimate_sha256_before_reference_access": "a2f8dfb43c6dec846c93c84768b86fb920c55b4c53b0e3671d1e2acf0847a152", "estimated_frames": 2912, "expected_frames": 2912, "failure": null, "first_losses": [], "gauge": "post-estimation first-frame translation and yaw only, fixed metric scale", "hardware_attested": false, "input_archive_sha256": "a920fe5b5e69a6ad19b32f1cfaf90ac2f59d45dfd1ca18cc9722e07684ba45fa", "limits": {"attitude_rmse_deg": 5.0, "coverage": 1.0, "position_rmse_m": 0.25, "relative_attitude_p95_deg": 4.0, "relative_position_p95_m": 0.15}, "loss_recovery": {"passed": true, "reason": "lost tracks", "retry_exact": true, "state_unchanged": true}, "lost_frames": 0, "passed": false, "position_rmse_m": 0.2367172618146986, "reference_frames": 2871, "reference_source": "publisher-vicon-imu-smoother", "rejected_right_only_timestamps_ns": [], "relative_attitude_p95_deg": 0.9760206608474947, "relative_pair_count": 2851, "relative_position_p95_m": 0.07923451269765021, "sequence": "Vicon Room 1 01 easy", "startup": {"accepted": true, "metric_anchor_replay_used": false, "mode": "metric stereo/inertial motion", "stationary_failure": "inertial startup must be stationary; refusing to guess velocity or gravity"}}
$ audit-gate sequence-truth /path/to/V1_02_medium.zip
exit 0
{"attitude_rmse_deg": 3.3574911347146927, "checks": {"attitude": true, "coverage": true, "position": true, "relative_attitude": true, "relative_position": true}, "coverage": 1.0, "covered_frames": 1710, "estimate_sha256_before_reference_access": "9cf474fb8d05684016e363794c1ecb50c77acf075622da66a68fe879babc9fe5", "estimated_frames": 1710, "expected_frames": 1710, "failure": null, "first_losses": [], "gauge": "post-estimation first-frame translation and yaw only, fixed metric scale", "hardware_attested": false, "input_archive_sha256": "0cf5d44baf7aac5d6d705dfb6c5abdd097139bc95aa252dc0c00c66d479ebfc2", "limits": {"attitude_rmse_deg": 5.0, "coverage": 1.0, "position_rmse_m": 0.25, "relative_attitude_p95_deg": 4.0, "relative_position_p95_m": 0.15}, "loss_recovery": {"passed": true, "reason": "lost tracks", "retry_exact": true, "state_unchanged": true}, "lost_frames": 0, "passed": true, "position_rmse_m": 0.20628202201889892, "reference_frames": 1710, "reference_source": "raw-vicon", "rejected_right_only_timestamps_ns": ["1403715609412143104"], "relative_attitude_p95_deg": 1.9775273778283642, "relative_pair_count": 1690, "relative_position_p95_m": 0.09367689697013315, "sequence": "Vicon Room 1 02 medium", "startup": {"accepted": true, "metric_anchor_replay_used": true, "mode": "metric stereo/inertial motion", "stationary_failure": "inertial startup must be stationary; refusing to guess velocity or gravity"}}
$ audit-gate sequence-truth /path/to/mocap-desk2-vi_gt_data.tar.gz --capture mocap-desk2 --camera-calibration /path/to/camera-calibrationA.json --marker-calibration /path/to/mocap-imu-calibrationA.json
exit 0
{"attitude_rmse_deg": 0.2905879992004828, "camera_calibration_sha256": "fe69f9fc82c43a3fb3f7beac17a7177b4cc397f4c1386003020a7b7a11abcebc", "checks": {"attitude": true, "coverage": true, "position": true, "relative_attitude": true, "relative_position": true}, "coverage": 1.0, "covered_frames": 429, "estimate_sha256_before_reference_access": "b2ad483715afe6b0e0cfee3e4f34c5082364e6f5b4b1e47aac51edd7890b0403", "estimated_frames": 429, "expected_frames": 429, "failure": null, "first_losses": [], "hardware_attested": false, "input_archive_sha256": "621daebf66d40fbdffc1a0271d45906a2b4f4bb03fd6e872cd94432cbf298640", "limits": {"attitude_rmse_deg": 5.0, "coverage": 1.0, "position_rmse_m": 0.25, "relative_attitude_p95_deg": 4.0, "relative_position_p95_m": 0.15}, "loss_recovery": {"passed": true, "reason": "lost tracks", "retry_exact": true, "state_unchanged": true}, "marker_calibration_sha256": "a2d59e41fc0fa034f4eda3909e434f97e34f7e0b4e1f98ceaf9e9b405917b713", "passed": true, "position_rmse_m": 0.018941112659107966, "reference_frames": 429, "relative_attitude_p95_deg": 0.2868021684036487, "relative_pair_count": 255, "relative_position_p95_m": 0.00866582357141125, "sequence": "TUM-VIE mocap-desk2", "startup": {"accepted": true, "mode": "metric stereo/inertial motion", "stationary_failure": "inertial startup must be stationary; refusing to guess velocity or gravity"}}
$ audit-gate strict-tests --expected-count 9 ToolkitTests.Mapping.test_stereo_visual_reserve ToolkitTests.Mapping.test_stereo_anchor_replay
{"discovered": 9, "errors": 0, "expected": 9, "expected_failures": 0, "failures": 0, "passed": true, "run": 9, "skipped": 0}
$ python Scripts/Validation/run-regression-suite.py all
{"discovered": 731, "errors": 0, "expected": 731, "expected_failures": 0, "failures": 0, "passed": true, "run": 731, "skipped": 0}
$ ctest --test-dir BUILD --output-on-failure
100% tests passed out of 44
$ python Scripts/Validation/check-descriptive-naming.py
Stage naming matches: 0
$ audit-gate capability-score
{"categories": [{"category": "Runtime architecture", "passed": 6, "score": 15.0, "total": 6, "weight": 15}, {"category": "Fusion and telemetry observations", "passed": 6, "score": 20.0, "total": 6, "weight": 20}, {"category": "Visual frontend and degradation", "passed": 13, "score": 20.0, "total": 13, "weight": 20}, {"category": "Backend optimization and loop closure", "passed": 10, "score": 15.0, "total": 10, "weight": 15}, {"category": "Mapping and geospatial alignment", "passed": 9, "score": 15.0, "total": 9, "weight": 15}, {"category": "Calibration and time offset", "passed": 8, "score": 10.0, "total": 8, "weight": 10}, {"category": "Robustness and graceful degradation", "passed": 7, "score": 5.0, "total": 7, "weight": 5}], "injected_faults_red": 16, "maximum": 100, "passed": true, "total_score": 100.0}
```

Hosted macOS initial result: `731` tests ran, no skips, one failure. The
[exact job log](https://github.com/hwspen7/AeroSpatial/actions/runs/50515156566/job/155867885528)
records `test_live_scheduler_terminates_unresponsive_child_without_publishing`
at line 240: `(12582912, 0) != (0, 0)` after
`scheduled ONNX work exceeded its observed deadline`. The test and
contained inference implementation are unchanged by the EuRoC commits.
The local clean native-enabled Linux run passed all 731 tests. A job-only
rerun request received HTTP 403 while the entire workflow was still running;
the hosted Foundation result is not credited on the initial attempt.

## Suspended inference worker verification

Source commit: `c4eacfc6d442a0c7f7c0e6db27b20c39146677f8`. The original
EuRoC verification revision's [job-only macOS rerun](https://github.com/hwspen7/AeroSpatial/actions/runs/50515156566/job/155874689154)
passed the full 731-test Python regression, then reproduced the same
teardown assertion in the isolated 21-test suite: the request had timed
out, but its reservation was still `(12582912, 0)`. This was a repeat
failure, not a missing dependency or a waived test.

The contained request now observes the kernel state of its owned POSIX
worker during bounded pipe waits. A verified stopped worker immediately
enters the existing termination and reaping path. An unavailable probe or
normally sleeping worker retains the original transport deadline. Neither
the public deadline nor the cancellation reserve changed. The budget and
capsule remain owned until verified exit. No acceptance test was removed
or weakened.

The pre-fix liveness suite ran three tests and failed two: the actual
stopped child and the controlled stopped-state path waited for
`inference worker deadline expired` instead of identifying the stop.
After the fix, ignoring the observed stop in a temporary source copy
again failed the targeted assertion (one failure, exit 1).

```text
audit-gate strict-tests --expected-count 24 ToolkitTests.RuntimeSafety.test_inference_worker_liveness ToolkitTests.Integration.test_accelerator_scheduler ToolkitTests.Runtime.test_contained_inference_worker
{"discovered":24,"errors":0,"expected":24,"expected_failures":0,"failures":0,"passed":true,"run":24,"skipped":0}
audit-gate scheduler-wall-deadline
{"discovered":25,"errors":0,"expected":25,"expected_failures":0,"failures":0,"passed":true,"run":25,"skipped":0}
Real stopped ONNX process and recovery: 10 runs, zero skips or failures.
python Scripts/Validation/run-regression-suite.py all
{"discovered":734,"errors":0,"expected":734,"expected_failures":0,"failures":0,"passed":true,"run":734,"skipped":0}
ctest --test-dir BUILD --output-on-failure
100% tests passed out of 44
audit-gate capability-score
{"total_score":100.0,"maximum":100,"passed":true,"gates":59,"mutations_red":16}
python Scripts/Validation/check-descriptive-naming.py
Stage naming matches: 0
```

The full Linux regression used a fresh checkout, hash-locked Python
dependencies, and fresh native targets. The [exact Foundation CI](https://github.com/hwspen7/AeroSpatial/actions/runs/50518638717)
and [exact iPhone simulator](https://github.com/hwspen7/AeroSpatial/actions/runs/50518638713)
were still running at this receipt. Foundation CI remains 0 here until
the hosted outcome is verified. This change does not supply an NPU
allocator authority or the original Easy capture's missing optical truth.

Hosted outcome for the same source: **Foundation CI 17/17** and
**iPhone simulator 23/23**, both 1. The
[macOS job](https://github.com/hwspen7/AeroSpatial/actions/runs/50518638717/job/155878760645)
checked out `c4eacfc`. Its full Python regression ran 734 tests, and
`test_live_scheduler_terminates_unresponsive_child_without_publishing`
passed there and again in the separate 21-test contained inference suite.
The [iPhone job](https://github.com/hwspen7/AeroSpatial/actions/runs/50518638713/job/155878759738)
checked out the same source and printed `Executed 23 tests, with 0 failures
(0 unexpected)` and `** TEST SUCCEEDED **` for iPhone 16 Pro on iOS 18.5.
The initial and repeated macOS failures on the previous source remain
recorded above.

## Original Easy raw optical comparison

The complete publisher-pinned `V1_01_easy` input was replayed at
`ac9e4e1b92e2284df2cb7957f694d39c657d8a62`. All 2,912 original exposures
produced estimates. Before opening either reference stream, the estimator
sealed the timestamp and pose arrays as SHA-256
`a2f8dfb43c6dec846c93c84768b86fb920c55b4c53b0e3671d1e2acf0847a152`.
Both rows below use the same sealed estimate. The raw optical comparison uses
the publisher marker calibration, the existing reference interpolation
bound, and the existing first-paired-pose translation/yaw gauge; no scale
fit, extrapolation, frame cropping, or ground-truth-assisted estimation
was used. The original source frontier remains the coverage denominator.

| Reference | Covered original exposures | Position RMSE | Attitude RMSE | Relative position p95 | Relative attitude p95 | Full-frontier verdict |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Raw Vicon | 2,895/2,912 | 0.205953 m | 3.430066 deg | 0.046947 m | 1.165167 deg | 0 |
| Publisher Vicon/IMU state reference | 2,871/2,912 | 0.236717 m | 3.983424 deg | 0.079235 m | 0.976021 deg | 0 |

All four diagnostic error values were inside the existing limits
(0.25 m, 5 deg, 0.15 m, and 4 deg). The raw Vicon comparison has measurements
for indices 0 through 2894 inclusive and none for 2895 through 2911;
the publisher state reference brackets indices 21 through 2891.
The exact loss/retry probe still passed. Neither comparison changes
the frozen gate or its full-coverage result. The separately qualified
Medium capture remains the complete independent EuRoC benchmark;
Easy's coded translation and strict revisit rows are unchanged.

### Scoped acceptance for Easy

| Acceptance scope | State | Evidence |
| --- | ---: | --- |
| Easy raw-Vicon verified interval | 1 | Original exposures 0–2894 all have independent optical matches and sealed estimates. Position RMSE 0.205953 m, attitude RMSE 3.430066 deg, relative position p95 0.046947 m, and relative attitude p95 1.165167 deg all satisfy the unchanged error limits. |
| Easy original full-frontier independent coverage | 0 | Estimates exist for all 2,912 exposures. The final 17 lack independent Vicon measurements, and are not included in the interval claim. |

The scoped pass records the owner's interpretation of the measured interval.
It does not replace the frozen full-frontier contract, define a per-frame
zero-error requirement, or change the separate strict revisit and coded
translation results. Medium remains the EuRoC full-frontier acceptance
benchmark with 1,710 independently scored exposures.

## Surveyed site, host observations and durable route acceptance

Exact code and governance source `7b870455dea63c0cdddecc8632fef9cb8525f7e7`. The existing passive camera, recorder, capture and fusion interfaces remain compatible. Evidence below comes from a fresh checkout, fresh native targets, and a hash-locked dependency environment.

| Local engineering gate | State | Evidence |
| --- | ---: | --- |
| Geographic site alignment | 1 | Forward/inverse WGS 84 ENU and explicit ellipsoid/orthometric height; independent IOGP/PROJ control errors 0.171, 0.300, 0.231 mm. Synthetic independent holdout maximum 6.2806e-9 m against 0.02 m. |
| Pose stream and metric map interchange | 1 | Typed reasons, quality, covariance and separate clocks; actual installed H.264 capture/replay emitted six validated pose records; durable surveyed map export/import and bounded corrupted-input rejection passed. |
| Optional GNSS, pressure and magnetic observations | 1 | Common estimator with calibrated noise and delay; analytic position RMSE 0.021570 m versus 1.598468 m without raw updates, positive covariance, and negative controls. |
| Durable long-route map scale | 1 | Incremental commits, merge and reopen measured in separate processes on both workloads within fixed budgets; all landmarks retained. |

| Workload | Unique poses | Route length | Incremental commit p99 / peak RSS | Reopen / peak RSS | Merge / peak RSS | Reopened landmarks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Analytic route | 161 | 3200.000 m | 3.158 ms / 62.29 MiB | 8.723 ms / 61.43 MiB | 17.273 ms / 77.86 MiB | 2592, 0 missing |
| Recorded optical route with analytic landmarks | 1710 | 75.602 m | 5.272 ms / 64.63 MiB | 91.688 ms / 65.33 MiB | 58.163 ms / 79.32 MiB | 5472, 0 missing |

Pinned public input: [ETH EuRoC Medium archive](https://doi.org/10.3929/ethz-b-000690084), SHA-256 `0cf5d44baf7aac5d6d705dfb6c5abdd097139bc95aa252dc0c00c66d479ebfc2`, In Copyright - Non-Commercial Use Permitted. The map route uses the original recorded optical motion and analytic landmarks; its maximum geometry error is a fixture correctness check, not a real-scene or physical flight accuracy claim.

The original recorder rejected geographic events and could not publish opt-in pose output. The 800-landmark baseline issued 800 indexed SQL selects; the batched path required four with unchanged recovered pose. Skipping holdout validation in an isolated checkout made the contradictory survey assertion fail. Rehashing a map with oversized control counts originally passed; the regression now rejects it using the existing admission limit. Full integration initially ran 770 tests with one existing governance inventory assertion failing because five actual new boundaries were not registered. The revised inventory verifies all 121 without changing the detector.

The raw-input simulation does not represent DJI hardware availability. Consumer DJI SDK use remains on the fused callback path. Site alignment declares WGS 84 and explicit vertical datum/geoid; the fixture independent data and survey residuals are kept separate from simulated geometry. The installed H.264 replay labels clocks as replay-projected and exposes loss reasons without inventing exposure timing.

### Exact acceptance commands and outputs

```text
$ audit-gate strict-tests --expected-count 36 ToolkitTests.EngineHost.test_site_recording ToolkitTests.Algorithms.test_site_geodesy ToolkitTests.Observation.test_raw_measurements ToolkitTests.Observation.test_engine_output ToolkitTests.LoopClosure.test_map_exchange ToolkitTests.Mapping.test_long_route_scale
{"discovered":36,"errors":0,"expected":36,"expected_failures":0,"failures":0,"passed":true,"run":36,"skipped":0}
$ audit-gate governance-inventory
{"discovered":121,"documented":true,"drift":[],"missing":[],"passed":true,"platform_contract":true,"registered":121,"stale":[]}
$ OPENBLAS_NUM_THREADS=1 python -m aerospatial_tools.MapQualification.long_route_scale --recorded-archive /path/to/V1_02_medium.zip
{"analytic":{"limits":{"commit_max_ns":1000000000,"commit_p99_ns":150000000,"map_error_m":1e-7,"merge_ns":10000000000,"peak_rss_bytes":536870912,"reopen_ns":1000000000},"passed":true,"phases":{"incremental":{"commit_max_ns":5544463,"commit_p99_ns":3158208,"committed_observations":181,"elapsed_ns":473328245,"passed":true,"peak_rss_bytes":65310720,"peak_rss_counter":"linux-vm-hwm","pid":210,"refusals":["stale","nonfinite","disconnected","capacity"]},"merge":{"added_landmarks":1088,"common_landmarks":384,"elapsed_ns":17273194,"passed":true,"peak_rss_bytes":81641472,"peak_rss_counter":"linux-vm-hwm","pid":227,"refusals":["timeout","corrupt-registration","stale-snapshot","capacity"],"snapshot":"5e110a50eb858975b0d004bde3c34fdb09a3e9352768aabef6004343cddcd913"},"reopen":{"elapsed_ns":8723332,"max_map_error_m":4.824010174284328e-12,"max_one_m_axis_error_m":2.5823253078262514e-14,"max_position_error_m":4.835001851585869e-12,"missing_landmarks":0,"passed":true,"peak_rss_bytes":64417792,"peak_rss_counter":"linux-vm-hwm","pid":252,"snapshot":"5e110a50eb858975b0d004bde3c34fdb09a3e9352768aabef6004343cddcd913","verified_frames":161,"verified_landmarks":2592}},"source":{"catalog_cell_m":100,"distance_m":3200,"frames":161,"hardware_attested":false,"kind":"analytic-motion-analytic-geometry"}},"passed":true,"recorded":{"limits":{"commit_max_ns":1000000000,"commit_p99_ns":150000000,"map_error_m":1e-7,"merge_ns":10000000000,"peak_rss_bytes":536870912,"reopen_ns":1000000000},"passed":true,"phases":{"incremental":{"commit_max_ns":38659884,"commit_p99_ns":5271602,"committed_observations":1890,"elapsed_ns":4968968878,"passed":true,"peak_rss_bytes":67768320,"peak_rss_counter":"linux-vm-hwm","pid":281,"refusals":["stale","nonfinite","disconnected","capacity"]},"merge":{"added_landmarks":2400,"common_landmarks":672,"elapsed_ns":58162977,"passed":true,"peak_rss_bytes":83177472,"peak_rss_counter":"linux-vm-hwm","pid":372,"refusals":["timeout","corrupt-registration","stale-snapshot","capacity"],"snapshot":"b7620226d4592bfd3c563dc39b64aed3b6575d1e009e0a47408d291c9530390c"},"reopen":{"elapsed_ns":91688245,"max_map_error_m":1.9455418026387906e-12,"max_one_m_axis_error_m":5.849640731836706e-13,"max_position_error_m":1.887536433910743e-12,"missing_landmarks":0,"passed":true,"peak_rss_bytes":68505600,"peak_rss_counter":"linux-vm-hwm","pid":401,"snapshot":"b7620226d4592bfd3c563dc39b64aed3b6575d1e009e0a47408d291c9530390c","verified_frames":1710,"verified_landmarks":5472}},"source":{"archive_sha256":"0cf5d44baf7aac5d6d705dfb6c5abdd097139bc95aa252dc0c00c66d479ebfc2","catalog_cell_m":9,"dataset":"EuRoC MAV Vicon Room 1 02 medium","distance_m":75.60170191017171,"frames":1710,"hardware_attested":false,"kind":"recorded-optical-motion-analytic-geometry","rights":"In Copyright - Non-Commercial Use Permitted"}}}
$ OPENBLAS_NUM_THREADS=1 audit-gate sequence-truth /path/to/V1_02_medium.zip
{"attitude_rmse_deg":3.3574911347146927,"checks":{"attitude":true,"coverage":true,"position":true,"relative_attitude":true,"relative_position":true},"coverage":1,"covered_frames":1710,"estimate_sha256_before_reference_access":"9cf474fb8d05684016e363794c1ecb50c77acf075622da66a68fe879babc9fe5","estimated_frames":1710,"expected_frames":1710,"failure":null,"first_losses":[],"gauge":"post-estimation first-frame translation and yaw only, fixed metric scale","hardware_attested":false,"input_archive_sha256":"0cf5d44baf7aac5d6d705dfb6c5abdd097139bc95aa252dc0c00c66d479ebfc2","limits":{"attitude_rmse_deg":5,"coverage":1,"position_rmse_m":0.25,"relative_attitude_p95_deg":4,"relative_position_p95_m":0.15},"loss_recovery":{"passed":true,"reason":"lost tracks","retry_exact":true,"state_unchanged":true},"lost_frames":0,"passed":true,"position_rmse_m":0.20628202201889892,"reference_frames":1710,"reference_source":"raw-vicon","rejected_right_only_timestamps_ns":["1403715609412143104"],"relative_attitude_p95_deg":1.9775273778283642,"relative_pair_count":1690,"relative_position_p95_m":0.09367689697013315,"sequence":"Vicon Room 1 02 medium","startup":{"accepted":true,"metric_anchor_replay_used":true,"mode":"metric stereo/inertial motion","stationary_failure":"inertial startup must be stationary; refusing to guess velocity or gravity"}}
$ python Scripts/Validation/run-regression-suite.py all
{"discovered":770,"errors":0,"expected":770,"expected_failures":0,"failures":0,"passed":true,"run":770,"skipped":0}
$ ctest --test-dir BUILD --output-on-failure
100% tests passed out of 44
$ python Scripts/Validation/check-descriptive-naming.py
Stage naming matches: 0
$ audit-gate capability-score
{"categories":[{"category":"Runtime architecture","passed":8,"score":15,"total":8,"weight":15},{"category":"Fusion and telemetry observations","passed":7,"score":20,"total":7,"weight":20},{"category":"Visual frontend and degradation","passed":13,"score":20,"total":13,"weight":20},{"category":"Backend optimization and loop closure","passed":10,"score":15,"total":10,"weight":15},{"category":"Mapping and geospatial alignment","passed":12,"score":15,"total":12,"weight":15},{"category":"Calibration and time offset","passed":8,"score":10,"total":8,"weight":10},{"category":"Robustness and graceful degradation","passed":7,"score":5,"total":7,"weight":5}],"gates":65,"maximum":100,"mutations_red":16,"passed":true,"total_score":100}
```

Standalone installed H.264 capture and replay outputs:

```json
{"events_sha256":"2cf721db54a68cee537d627063e64d708083871cf688acb8d6f852878e27b48d","frames":6,"records":18,"video_sha256":"5945066abdf1c966ee72c7ed46c9ff5cece1c8e90862309da3f4425221d288ec"}
{"dispositions":{"accepted":12,"initial":1,"lost":5},"evidence_kind":"passive-host-replay","exposure_verified_frames":0,"frames":6,"hardware_attested":false,"pose_clock":"replay-projected-host","pose_output_records":6,"records":18,"site_reference":{"axes":["east","north","up"],"frame_id":"surveyed-site","horizontal_datum":"WGS84","origin":{"ellipsoidal_height_m":100,"geoid_undulation_m":null,"latitude_deg":40,"longitude_deg":-83,"reported_height_m":100,"vertical_datum":"ellipsoid","vertical_reference":null},"unit":"m"}}
```

### Exact hosted verification

- [iPhone simulator](https://github.com/hwspen7/AeroSpatial/actions/runs/50523697335/job/155894464307): verified checkout of `7b87045`, 23/23 tests, zero failures, `** TEST SUCCEEDED **`.
- [Foundation CI](https://github.com/hwspen7/AeroSpatial/actions/runs/50523697341): still running at this local receipt; no hosted Foundation pass is credited here.

### Hosted closure for the surveyed site and durable map batch

The exact source `7b870455dea63c0cdddecc8632fef9cb8525f7e7` completed
[Foundation CI 17/17](https://github.com/hwspen7/AeroSpatial/actions/runs/50523697341)
and [iPhone simulator 23/23](https://github.com/hwspen7/AeroSpatial/actions/runs/50523697335/job/155894464307).
The [Linux source job](https://github.com/hwspen7/AeroSpatial/actions/runs/50523697341/job/155894464970)
checked out that exact SHA and reported 770 Python tests, 44 CTest cases,
and zero descriptive-naming hits in both direct and documented clean entry
points. Its capability score was 100/100 with all 65 gates passed.
The [macOS source job](https://github.com/hwspen7/AeroSpatial/actions/runs/50523697341/job/155894464957)
checked out the same SHA, ran all 770 tests, and also passed the separate
21-case contained inference suite including the stopped worker assertion.
The iPhone job checked out that SHA and reported 23 tests, zero failures
and `** TEST SUCCEEDED **`.

| Batch gate | State |
| --- | ---: |
| Surveyed geographic alignment | 1 |
| Pose stream and metric map interchange | 1 |
| Optional independent physical input models | 1 |
| Long-route durable map scale | 1 |

The four software gates use the exact analytic and recorded observations
reported above. They do not change the physical device acceptance registers.


## Installed visual SDK and final capability evaluation

Exact tested source: [`b3e3795554958f6de6715bb103edcc2ddbb888b0`](https://github.com/hwspen7/AeroSpatial/commit/b3e3795554958f6de6715bb103edcc2ddbb888b0).
The report uses an unmodified checkout, a new native build and fresh
hash-locked Python environment, and the pinned independently scored public
recording. The [publisher's EuRoC archive](https://doi.org/10.3929/ethz-b-000690084)
is marked In Copyright - Non-Commercial Use Permitted; the pinned inner
Medium ZIP is `0cf5d44baf7aac5d6d705dfb6c5abdd097139bc95aa252dc0c00c66d479ebfc2`.
No reference imagery accompanies the SDK. The worker runs with its own pinned runtime in a separate
empty root without access to a source checkout, system Python, developer
executables, Python package directories, or network.

| Engineering gate | State | Evidence |
| --- | ---: | --- |
| Online visual SDK from a C host with no system Python | 1 | Extracted archive and shipped C header/archive only; 72 admitted metric frames, actual poses and maps, relocalization, joint bundle adjustment, seven refusal/recovery cases. |
| Checked consumer platform observability and evidence boundary | 1 | Executed 19/19 tests with zero skips; the mutated claim checker produced one targeted assertion failure. |
| Final software capability evaluation | 1 | 69/69 passed, 18/18 isolated faults caused an actual assertion failure, and all required exact regression runs succeeded. |

The depth pipeline reported 2,216 landmarks. The
synchronized inertial routes each admitted 2
map keyframes while outputting every pose. The passive decoded consumer
route reported no verified exposure and supplied no unsupported metric
map. The independently instrumented workflows do not imply that a DJI
consumer SDK exports raw input.

| Exact local C package workload | Frames | End-to-end pose p95 | Max pose elapsed |
| --- | ---: | ---: | ---: |
| Aligned depth | 24 | 67.005098 ms | 138.715365 ms |
| Depth and IMU | 24 | 100.864708 ms | 118.586818 ms |
| Stereo and IMU | 24 | 107.525062 ms | 124.969012 ms |

Unchanged pose limit: 150 ms p95, one second per request; startup and
map operations have independent allowance. The archive SHA-256 is
`b3a16dd0c9fb254ea62400629d2aebd55cc70eb5880c87b355be2fa1a3397314`; its manifest retains all four exact
wheel digests and 23 verified upstream
notices. The [distribution run](https://github.com/hwspen7/AeroSpatial/actions/runs/50528480892/job/155909402466) qualifies its own
exact-source Linux artifact; its three p95 values were
39.959856, 33.046765, and
79.282327 ms. Its archive digest is
`a445c8d823d71600224d474cc6fd5ead96c0c313a5e237ae685c5c0d6f7f668e` ([uploaded exact artifact](https://github.com/hwspen7/AeroSpatial/actions/runs/50528480892/artifacts/17326281147)). The base SDK ABI compatibility matrix
and public signing/availability registers remain separate.

### Exact reproduced output

```text
$ python Scripts/Distribution/build-visual-sdk.py "$ARCHIVE" --python-archive "$PINNED_CPYTHON_ARCHIVE" --wheelhouse "$PINNED_WHEELS"
$ AEROSPATIAL_VISUAL_SDK_BUNDLE="$ARCHIVE" audit-gate installed-visual-sdk
# The gate runs: python Scripts/Distribution/qualify-visual-sdk.py "$ARCHIVE" --expected-revision "$(git rev-parse HEAD)"
{"discovered":1,"errors":0,"expected":1,"expected_failures":0,"failure":null,"failures":0,"package":{"archive_sha256":"b3a16dd0c9fb254ea62400629d2aebd55cc70eb5880c87b355be2fa1a3397314","depth_imu":{"frames":24,"map_keyframes":2,"max_error_m":0.000232468,"pose_max_ms":118.586818,"pose_p95_ms":100.864708},"frames":24,"inertial_bundle_adjustment":true,"isolation":"networkless-empty-chroot","negative_controls":["timeout","disconnect","capacity","stale","nonfinite","truncated","oversized"],"no_system_python":true,"passed":true,"passive_no_exposure":true,"platform_libraries":["/lib/x86_64-linux-gnu/libc.so.6","/lib/x86_64-linux-gnu/libcrypt.so.1","/lib/x86_64-linux-gnu/libdl.so.2","/lib/x86_64-linux-gnu/libgcc_s.so.1","/lib/x86_64-linux-gnu/libm.so.6","/lib/x86_64-linux-gnu/libpthread.so.0","/lib/x86_64-linux-gnu/librt.so.1","/lib/x86_64-linux-gnu/libstdc++.so.6","/lib/x86_64-linux-gnu/libutil.so.1","/lib/x86_64-linux-gnu/libz.so.1","/lib64/ld-linux-x86-64.so.2"],"point_count":2216,"pose_max_ms":138.715365,"pose_p95_ms":67.005098,"relocalized":true,"source":"b3e3795554958f6de6715bb103edcc2ddbb888b0","stereo_imu":{"frames":24,"map_keyframes":2,"max_error_m":9.6085e-05,"pose_max_ms":124.969012,"pose_p95_ms":107.525062},"verified_upstream_notices":23,"wheel_hashes":{"numpy-2.4.6-cp311-cp311-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl":"89cd468399cfd2504718f0ba50e410dca55a170b61a02ad92bb18c8a65186e93","opencv_python_headless-5.1.0.95-cp37-abi3-manylinux_2_28_x86_64.whl":"7d387d4a64abe0c737440d38b5a90822f9bbcc10c8ce06a35904d6ecf7a2fb30","psutil-7.2.2-cp36-abi3-manylinux2010_x86_64.manylinux_2_12_x86_64.manylinux_2_28_x86_64.whl":"076a2d2f923fd4821644f5ba89f059523da90dc9014e85f8e45a5774ca5bc6f9","scipy-1.17.1-cp311-cp311-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl":"43af8d1f3bea642559019edfe64e9b11192a8978efbd1539d7bc2aaa23d92de4"}},"passed":true,"run":1,"skipped":0}
$ audit-gate platform-boundary
{"discovered":19,"errors":0,"expected":19,"expected_failures":0,"failures":0,"passed":true,"run":19,"skipped":0}
$ audit-gate governance-inventory
{"discovered":121,"documented":true,"drift":[],"missing":[],"passed":true,"platform_contract":true,"registered":121,"stale":[]}
$ python Scripts/Validation/run-regression-suite.py all
{"discovered":787,"errors":0,"expected":787,"expected_failures":0,"failures":0,"passed":true,"run":787,"skipped":0}
$ ctest --test-dir BUILD --output-on-failure
100% tests passed, 0 tests failed out of 44
$ python Scripts/Validation/check-descriptive-naming.py
Stage naming matches: 0
$ OPENBLAS_NUM_THREADS=1 audit-gate sequence-truth /path/to/V1_02_medium.zip
{"attitude_rmse_deg":3.3574911255847346,"checks":{"attitude":true,"coverage":true,"position":true,"relative_attitude":true,"relative_position":true},"coverage":1.0,"covered_frames":1710,"estimate_sha256_before_reference_access":"ed908c98f97dd2b76db6d9587d5fa47317742acb7d5a65e55a4670231fd69d93","estimated_frames":1710,"expected_frames":1710,"failure":null,"first_losses":[],"gauge":"post-estimation first-frame translation and yaw only, fixed metric scale","hardware_attested":false,"input_archive_sha256":"0cf5d44baf7aac5d6d705dfb6c5abdd097139bc95aa252dc0c00c66d479ebfc2","limits":{"attitude_rmse_deg":5.0,"coverage":1.0,"position_rmse_m":0.25,"relative_attitude_p95_deg":4.0,"relative_position_p95_m":0.15},"loss_recovery":{"passed":true,"reason":"lost tracks","retry_exact":true,"state_unchanged":true},"lost_frames":0,"passed":true,"position_rmse_m":0.2062820217128173,"reference_frames":1710,"reference_source":"raw-vicon","rejected_right_only_timestamps_ns":["1403715609412143104"],"relative_attitude_p95_deg":1.9775273795872412,"relative_pair_count":1690,"relative_position_p95_m":0.09367689695223044,"sequence":"Vicon Room 1 02 medium","startup":{"accepted":true,"metric_anchor_replay_used":true,"mode":"metric stereo/inertial motion","stationary_failure":"inertial startup must be stationary; refusing to guess velocity or gravity"}}
$ AEROSPATIAL_VISUAL_SDK_BUNDLE="$ARCHIVE" audit-gate capability-score
{"categories":[{"category":"Runtime architecture","passed":11,"score":15.0,"total":11,"weight":15},{"category":"Fusion and telemetry observations","passed":7,"score":20.0,"total":7,"weight":20},{"category":"Visual frontend and degradation","passed":14,"score":20.0,"total":14,"weight":20},{"category":"Backend optimization and loop closure","passed":10,"score":15.0,"total":10,"weight":15},{"category":"Mapping and geospatial alignment","passed":12,"score":15.0,"total":12,"weight":15},{"category":"Calibration and time offset","passed":8,"score":10.0,"total":8,"weight":10},{"category":"Robustness and graceful degradation","passed":7,"score":5.0,"total":7,"weight":5}],"gates":69,"gates_passed":69,"maximum":100,"mutations":18,"mutations_red":18,"passed":true,"total_score":100.0}
```

The [Foundation CI run](https://github.com/hwspen7/AeroSpatial/actions/runs/50528480937) completed 17/17
jobs at the exact pinned source. On its generic parity runner the
frozen score also reached 100/100; its installed
RGB-D, depth/IMU, and stereo/IMU p95 values were
36.325460, 34.596435,
and 72.866447 ms. The
[iPhone simulator run](https://github.com/hwspen7/AeroSpatial/actions/runs/50528480880/job/155909402159)
completed 23/23, zero failures, with
`** TEST SUCCEEDED **`. The same-source
[Windows](https://github.com/hwspen7/AeroSpatial/actions/runs/50528480937/job/155909402821) and
[macOS](https://github.com/hwspen7/AeroSpatial/actions/runs/50528480937/job/155909402727) clean regressions
each ran 787 tests without failures or skips. The Linux SDK visual artifact is separate
from physical device and flight verification.

### Retained findings and independent failure controls

The initial isolated package reached calibrated input and failed with
`invalid calibrated frame clock or image`. The worker was sending the
extrinsic where the production frame expected the calibrated image.
The corrected path supplies independent calibrated inputs and uses the
production joint solver, including for stereo.

After wiring both inertial paths, recording a full map keyframe at every
frame measured 550.264 ms depth/IMU p95 and 468.177 ms stereo/IMU p95.
The existing one-second keyframe cadence kept each pose but enrolled map
features only at actual keyframes. The subsequent C measure still exposed
179.934 ms p95 on the depth/IMU path because a live pose acknowledgement
materialized complete map state and did lazy solver loading. Moving solver
setup to configuration and publishing only committed revision identity
on the pose path leaves the explicit map read unchanged. These attempts
used the same 150 ms rule. The source guard proving a stale receipt has
its own negative mutation.

The first inventory implementation rejected the installed SciPy wheel
because its older metadata did not carry the modern license-file field.
The verifier now checks the actual original license payload in the pinned
distribution. The initial full regression also rejected unregistered new
workflow input declarations; adding those actual SDK build and qualifier
commands to the reviewed origin inventory restored the existing checks
without broadening the detector. Candidate `d0785a9` passed local and
release-host package qualification but the
[Foundation parity job](https://github.com/hwspen7/AeroSpatial/actions/runs/50527352549/job/155905867041)
reported `warm C host pose latency exceeded the frozen budget`, leaving
the installed package gate at 0 on that run. The corrective storage
diagnosis applied 40 ms ahead of each real SQLite storage sync in a
controlled 24-frame software run. FULL rollback journaling produced 104
sync calls and a 210.502358 ms p95. FULL write-ahead journaling produced
37 calls and a 113.944814 ms p95. Both runs retained all 24 poses and
2,180 landmarks; neither is a measurement of the hosted disk.
The deployed depth worker requires FULL mode and checks that SQLite
enabled WAL. Acknowledgements follow the real committed write and
the C probe verifies the live journal and exact reopen after process
loss. The [SQLite WAL documentation](https://www.sqlite.org/wal.html)
describes the reduced sync chain and per-commit sync in FULL mode. The
generic Foundation runner, fixture, deadline and predicates remain unchanged.

Visual pipeline numeric budgets were committed at `9aaab2c` before
implementation `1287cc5`. The inherited map-keyframe cadence was recorded
at `a387078` before implementation `5c1cc59`. The [assertion and threshold
review](Docs/Capability/ASSERTION_REVIEW.md) records historical ancestry,
actual negative conditions, and unchanged external and physical rows.
The original EuRoC Easy frontier still lacks independent measurements for
its last 17 original exposures; the separate published Medium archive
is independently scored here without substituting or fabricating truth.

| Scored gate | State | Executed evidence |
| --- | ---: | --- |
| installed-interface-identity | 1 | Exit 0; 1/1 executed, zero failures/errors/skips. |
| camera-service-contract | 1 | Exit 0; 44/44 executed, zero failures/errors/skips. |
| host-sensor-contract | 1 | Exit 0; 8/8 executed, zero failures/errors/skips. |
| durable-host-example | 1 | Exit 0; 1/1 executed, zero failures/errors/skips. |
| required-suite-enforcement | 1 | Exit 0; 9/9 executed, zero failures/errors/skips. |
| independent-clock-ownership | 1 | Exit 0; 1/1 executed, zero failures/errors/skips. |
| passive-pose-interchange | 1 | Exit 0; 6/6 executed, zero failures/errors/skips. |
| sealed-site-host-recording | 1 | Exit 0; 6/6 executed, zero failures/errors/skips. |
| supported-platform-boundary | 1 | Exit 0; 19/19 executed, zero failures/errors/skips. |
| fused-data-provenance-fault | 1 | Baseline 1/1 green; targeted mutant exit 1 with 1 assertion failure(s), zero errors/skips. |
| isolated-installed-visual-sdk | 1 | Exit 0; 1/1 executed, zero failures/errors/skips. |
| telemetry-joint-observation | 1 | Exit 0; 1/1 executed, zero failures/errors/skips. |
| telemetry-delay-and-faults | 1 | Exit 0; 1/1 executed, zero failures/errors/skips. |
| telemetry-receipt-and-recovery | 1 | Exit 0; 1/1 executed, zero failures/errors/skips. |
| telemetry-innovation-mutation | 1 | Baseline 1/1 green; targeted mutant exit 1 with 1 assertion failure(s), zero errors/skips. |
| telemetry-clock-mutation | 1 | Baseline 1/1 green; targeted mutant exit 1 with 1 assertion failure(s), zero errors/skips. |
| telemetry-order-mutation | 1 | Baseline 1/1 green; targeted mutant exit 1 with 1 assertion failure(s), zero errors/skips. |
| independent-raw-observations | 1 | Exit 0; 8/8 executed, zero failures/errors/skips. |
| tracked-visual-suppression | 1 | Exit 0; 8/8 executed, zero failures/errors/skips. |
| visual-weak-texture | 1 | Exit 0; 4/4 executed, zero failures/errors/skips. |
| visual-parser-bounds | 1 | Exit 0; 3/3 executed, zero failures/errors/skips. |
| independent-public-method | 1 | Exit 0; 20/20 executed, zero failures/errors/skips. |
| consumer-video-without-exposure | 1 | Exit 0; 1/1 executed, zero failures/errors/skips. |
| camera-imu-input-quality | 1 | Exit 0; 20/20 executed, zero failures/errors/skips. |
| aerial-coded-motion-matrix | 1 | Exit 0; 13/13 executed, zero failures/errors/skips. |
| aerial-geometric-observability | 1 | Exit 0; 4/4 executed, zero failures/errors/skips. |
| coded-fixture-provenance | 1 | Exit 0; 6/6 executed, zero failures/errors/skips. |
| visual-place-retrieval | 1 | Exit 0; 6/6 executed, zero failures/errors/skips. |
| public-revisit-truth-isolation | 1 | Exit 0; 3/3 executed, zero failures/errors/skips. |
| loop-repetitive-appearance | 1 | Baseline 1/1 green; targeted mutant exit 1 with 3 assertion failure(s), zero errors/skips. |
| loop-permuted-geometry | 1 | Baseline 1/1 green; targeted mutant exit 1 with 1 assertion failure(s), zero errors/skips. |
| ordered-visual-worker-fault | 1 | Baseline 1/1 green; targeted mutant exit 1 with 1 assertion failure(s), zero errors/skips. |
| loop-reduces-residual | 1 | Exit 0; 1/1 executed, zero failures/errors/skips. |
| invalid-loop-rollback | 1 | Exit 0; 1/1 executed, zero failures/errors/skips. |
| optimizer-error-isolation | 1 | Exit 0; 1/1 executed, zero failures/errors/skips. |
| loop-baseline-preservation | 1 | Exit 0; 1/1 executed, zero failures/errors/skips. |
| optimizer-stale-results | 1 | Exit 0; 1/1 executed, zero failures/errors/skips. |
| map-transaction-rollback | 1 | Exit 0; 13/13 executed, zero failures/errors/skips. |
| durable-loop-and-revocation | 1 | Exit 0; 4/4 executed, zero failures/errors/skips. |
| fixed-origin-long-route-drift | 1 | Exit 0; 1/1 executed, zero failures/errors/skips. |
| loop-counterfeit-proof | 1 | Baseline 1/1 green; targeted mutant exit 1 with 1 assertion failure(s), zero errors/skips. |
| loop-retained-revocation | 1 | Baseline 1/1 green; targeted mutant exit 1 with 1 assertion failure(s), zero errors/skips. |
| surveyed-cross-rig-alignment | 1 | Exit 0; 5/5 executed, zero failures/errors/skips. |
| metric-map-closure | 1 | Exit 0; 1/1 executed, zero failures/errors/skips. |
| map-catalog-ambiguity | 1 | Exit 0; 1/1 executed, zero failures/errors/skips. |
| map-false-place-rejection | 1 | Exit 0; 1/1 executed, zero failures/errors/skips. |
| map-capacity-and-archive-rejection | 1 | Exit 0; 2/2 executed, zero failures/errors/skips. |
| map-registration-holdout | 1 | Exit 0; 1/1 executed, zero failures/errors/skips. |
| certified-low-parallax-ground-scale | 1 | Exit 0; 8/8 executed, zero failures/errors/skips. |
| uncertified-plane-fault | 1 | Baseline 1/1 green; targeted mutant exit 1 with 1 assertion failure(s), zero errors/skips. |
| passive-and-embedded-closure-session | 1 | Exit 0; 4/4 executed, zero failures/errors/skips. |
| surveyed-geodetic-site-controls | 1 | Exit 0; 7/7 executed, zero failures/errors/skips. |
| durable-metric-map-interchange | 1 | Exit 0; 6/6 executed, zero failures/errors/skips. |
| bounded-durable-route-workload | 1 | Exit 0; 3/3 executed, zero failures/errors/skips. |
| clock-offset-and-jitter | 1 | Exit 0; 1/1 executed, zero failures/errors/skips. |
| clock-step-and-ambiguity | 1 | Exit 0; 1/1 executed, zero failures/errors/skips. |
| clock-excitation-mutation | 1 | Baseline 1/1 green; targeted mutant exit 1 with 1 assertion failure(s), zero errors/skips. |
| clock-confidence-mutation | 1 | Baseline 1/1 green; targeted mutant exit 1 with 1 assertion failure(s), zero errors/skips. |
| clock-discontinuity-mutation | 1 | Baseline 1/1 green; targeted mutant exit 1 with 1 assertion failure(s), zero errors/skips. |
| inertial-clock-compatibility | 1 | Exit 0; 2/2 executed, zero failures/errors/skips. |
| calibrated-row-scan | 1 | Exit 0; 4/4 executed, zero failures/errors/skips. |
| rolling-scan-direction-fault | 1 | Baseline 1/1 green; targeted mutant exit 1 with 1 assertion failure(s), zero errors/skips. |
| moving-extrinsic-solves-body-orientation | 1 | Exit 0; 1/1 executed, zero failures/errors/skips. |
| moving-extrinsic-gap-and-reconnect | 1 | Exit 0; 1/1 executed, zero failures/errors/skips. |
| mount-staleness-mutation | 1 | Baseline 1/1 green; targeted mutant exit 1 with 1 assertion failure(s), zero errors/skips. |
| mount-calibration-mutation | 1 | Baseline 1/1 green; targeted mutant exit 1 with 1 assertion failure(s), zero errors/skips. |
| mount-uncertainty-mutation | 1 | Baseline 1/1 green; targeted mutant exit 1 with 1 assertion failure(s), zero errors/skips. |
| bounded-work-on-deadline | 1 | Exit 0; 25/25 executed, zero failures/errors/skips. |
| rolling-residual-budget-fault | 1 | Baseline 1/1 green; targeted mutant exit 1 with 1 assertion failure(s), zero errors/skips. |
