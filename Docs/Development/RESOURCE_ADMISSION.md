# Shared memory admission

Create one `ResourceBudget` for colocated video decoding, ONNX inference,
camera processing, mapping and geometry. Pass it as `resource_budget` and
declare a positive per-operation `resource_workspace_bytes` for each
consumer. A reservation covers the operation's lifetime: a decode iterator
holds its lease until exhaustion or close, a camera worker holds its lease
until it stops, and an optimizer holds a separate lease through collection.
Close generators and context-managed objects when leaving early. Use the
same budget instance for all cooperating threads; independent processes and
instances do not share reservation counters.

Admission serializes the sum of outstanding host and device workspace
allowances. A configured host RSS sample is also checked at admission and
again before the consumer publishes a result, including before camera and
mapping transactions commit. The RSS admission check conservatively adds
outstanding host allowances; some allocated pages may be counted twice.
Workspace declarations are charged reservations, not actual library heap
allocations or hard controls.

Supply the same budget to `ScheduledONNXRunner` and
`index_video_evidence`. The runner uses its declared
`host_workspace_bytes` for conversion, model loading, execution and result
checks. The pipeline independently declares `decode_workspace_bytes` and
`index_workspace_bytes`, charges each lane while it is active, and rolls
back all writes from a recording on any error. A configured runner using
a different budget is rejected before decoding. For shared CUDA inference
the scheduler requires verified NVIDIA kernel authority, pins the exact
CUDA device ordinal, and rechecks accounting before publication. The
provider arena setting is not treated as a hard limit. The scheduler rejects
QNN/HTP before provider initialization without a verified device allocation
authority, even if the caller did not supply a shared budget. A CPU fallback
still requires explicit scheduler policy and shared host admission when a
budget was supplied.

Scheduled inference starts a contained native worker per submission. Its
absolute deadline includes startup, model loading, native calls and result
validation; timed-out work never triggers an automatic CPU rerun. On Linux
and macOS the supervisor owns a separate process group; on Windows the
worker cannot receive its request until it joins a kill-on-close Job
Object. The parent retains host and admitted device reservations and
private exchange files until the worker has been reaped. If the operating
system cannot promptly terminate a worker, the scheduler refuses reuse
while a background cleanup retains those reservations. Child startup time
counts against the configured deadline; neither a process-level deadline
nor a provider placement receipt qualifies accelerator throughput or
driver recovery on a physical device.

For Linux, a supervisor may set a finite hard and soft process address-space
limit before starting the worker. Construct the budget with
`hard_address_space_bytes` to require that the kernel already enforces a
limit at or below the requested value. This mode fails closed if the limit
is missing, too large, unsupported or mutable beyond the policy. It bounds
the process virtual address space, not the RSS of a process tree. Budgeted
mapping uses an in-process optimizer so it cannot escape the accounting by
spawning a child. Native allocators can still report failure; an OS memory
kill is not a recoverable status from inside that process.

Optional CUDA admission requires an explicit device workspace limit and a
separate observed device occupancy ceiling or the NVIDIA kernel authority
described below. Physical device-level measurements may include other
work in the current device accounting domain. Automatic dispatch can use
CPU when ordinary observed CUDA admission fails; loss of an explicitly
requested kernel authority refuses CUDA admission, and failed checks after
execution reject the result. Host hard limits have no authority over VRAM.
Pairing a host hard limit with a device budget requires separate device
authority. Non-Linux hard enforcement, NPU driver memory and actual device
cap qualification require separate evidence.

```sh
PYTHONPATH=. OPENBLAS_NUM_THREADS=1 python -m aerospatial_tools.Validation.audit_gate strict-tests --expected-count 42 \
  ToolkitTests.Storage.test_unified_resource_budget \
  ToolkitTests.Storage.test_process_memory_budget \
  ToolkitTests.Storage.test_geometry_dispatch \
  ToolkitTests.Integration.test_accelerator_scheduler
```

## Linux jobs managed by an external allocator

Production can select `ResourceBudget(..., hard_group_path=NAME,
hard_group_memory_bytes=LIMIT)` instead of the kernel address-space
option. This checks mounted cgroup-v2 kernel membership by device and inode,
matches the worker process to the explicitly named non-root group, and
requires a finite `memory.max` no greater than policy, zero
`memory.swap.max`, and grouped OOM handling. It checks the same rule at
admission and publication and charges pending host workspace against the
kernel group counter. It never creates a cgroup, changes a limit, moves a
process, or grabs resources from a neighboring group.

Inspect a preconfigured worker from inside that exact job:

```sh
python -m aerospatial_tools.cgroup_budget /jobs/reconstruction.scope --max-mib 512
```

For acceptance on an isolated delegated machine, launch the integration
test in a fresh capped job through its external supervisor. Set
`AEROSPATIAL_TEST_CGROUP` and `AEROSPATIAL_TEST_CGROUP_CAP_BYTES` to the
actual named job and policy. A separate supervisor outside the group must
verify an over-limit allocation is refused or killed and record the
job's real `memory.events`. Never run the pressure fixture in a shared
production job. Ordinary checkouts verify that unsupported or unauthorized
contexts fail closed; those tests do not simulate a successful kernel cap.

[Linux kernel documentation](https://docs.kernel.org/admin-guide/cgroup-v2.html)
defines `memory.max` as the cgroup bound but notes temporary usage
overruns and OOM exclusions. The status describes cgroup-charged host
memory, not a byte-by-byte RSS guarantee, protected HugeTLB regions, or
device memory. The supervisor must create a dedicated domain, keep the
worker inside it, and retain authority over its limits.

[NVIDIA's MPS client control](https://docs.nvidia.com/deploy/mps/latest/appendix-environment-variables.html#cuda-mps-pinned-device-mem-limit)
can constrain CUDA API allocations per cooperating client on supported
hardware. Environment variables, observed occupancy, and system RAM
caps are not substitutes for a verified device allocator limit. On
supported Linux and driver combinations the
[NVIDIA device-memory controller](https://docs.nvidia.com/dynamo/v1.6.1/many-model-serving/per-gpu-compute-and-memory-limits-with-mps)
offers a per-device cgroup hard limit. It must be provisioned by the
operator using NVIDIA's driver interface and verified against the
physical GPU and the actual workload. The job verifier above deliberately
does not claim this device capability or NPU limits.

### Optional hosted-runner kernel pressure qualification

In a trusted job **only** on a disposable GitHub-hosted Linux runner, an
optional workflow step can run:

```sh
python -m aerospatial_tools.cgroup_pressure --hosted-ci
```

The command requires GitHub-hosted runner identity, the normal unified kernel
mount and a working systemd supervisor. It starts a fresh temporary slice
and two units under a randomly generated identity. Both units run under the
unprivileged runner UID; the system service manager provisions only these
test units. The pressure unit uses
[MemoryMax and MemorySwapMax](https://www.freedesktop.org/software/systemd/man/latest/systemd.resource-control)
and [OOMPolicy=kill](https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html#OOMPolicy=).
The fixture first touches 144 MiB in one real worker and records that the
kernel counted it below the 256 MiB cap. It then attempts to touch another
144 MiB while that worker remains alive. An independent witness stays alive
in the same private slice but outside the limited service. The supervisor
requires a terminal `oom-kill` result, increasing hierarchical
`memory.events` counters, and at least two kernel kill events. The command
cleans up only its own timed units. Missing controller support, an ordinary
timeout, or inconsistent evidence fails rather than substituting a simulated
result. Do not enable this on a self-hosted or shared production machine.

### NVIDIA device-kernel authority for ordinary CUDA geometry

A trusted supervisor can preconfigure a real Linux dmem cgroup for an
exact non-MIG NVIDIA GPU. Select that pre-existing authority through
`ResourceBudget(..., hard_device_group_path=GROUP, hard_device_uuid=GPU_UUID,
hard_device_bytes=MAXIMUM)` and provide a distinct device workspace amount.
The application does not configure the driver or write any cgroup setting.
The unprivileged worker must not be able to alter the authoritative cgroup
directories, controls or membership. Its live process membership is
corroborated from the actual mounted kernel hierarchy, and only the exact
region associated with the NVML-reported physical PCI address is accepted.
The NVIDIA driver's exact-byte query must agree with the leaf `dmem.max`;
finite ancestor caps and current ancestor charges further constrain
admission. The work must use the pinned physical CUDA context and the driver
must report cap-aware memory for that context. Changed identity or loss of
authority prevents publication. Host authority, logical workspace and
sampled residency remain separate.

This applies only to ordinary device allocations in the selected NVIDIA
CUDA geometry route. It does not guarantee managed/UVM memory, vGPU, MIG,
NPU or arbitrary external CUDA libraries. Use a dedicated unprivileged
worker, configured by the operator before the first CUDA context, with the
trusted NVIDIA driver in a system library directory. The module refuses
driver overrides from the worker's environment. Unsupported driver
versions, incomplete controller hierarchies, editable paths, missing
physical proof and unexpected settings all fail closed. See
[NVIDIA's limits and affected memory queries](https://docs.nvidia.com/deploy/mps/latest/mpsv3-memory-partitioning.html),
[NVML's exact-byte query contract](https://docs.nvidia.com/deploy/nvml-api/latest/api/structnvmlGetMemoryLimits__v1__t.html)
and the [kernel DMEM controller](https://docs.kernel.org/admin-guide/cgroup-v2.html#dmem).

For an operator-provisioned physical test worker, set
`AEROSPATIAL_TEST_DMEM_GROUP`, `AEROSPATIAL_TEST_DMEM_UUID` and
`AEROSPATIAL_TEST_DMEM_CAP_BYTES` to the actual policy and run
`python -m aerospatial_tools.Validation.audit_gate strict-tests --expected-count 4 ToolkitTests.Algorithms.test_device_memory_domain`.
That mode verifies authoritative reads and exercises a real below-limit
CUDA transform. Separately retain real CUDA allocation refusal under
controlled physical pressure before claiming hardware qualification. An
ordinary checkout validates refusal on an unprovisioned job.

### Qualcomm HTP allocation authority

The supported QNN Execution Provider does not expose an independently
verifiable, enforceable total-device allocation limit through the documented
interfaces used by this application. Qualcomm's SDK differentiates reserved
VTCM, file-read buffers, and profiling of the DSP heap; none establishes a
kernel-verified bound covering the provider's VTCM, DSP heap and shared DMA
allocations together. See the
[Qualcomm HTP SDK documentation](https://docs.qualcomm.com/bundle/publicresource/topics/80-63442-10/htp_backend.html)
and
[ONNX Runtime QNN provider options](https://onnxruntime.ai/docs/execution-providers/QNN-ExecutionProvider.html#ep-provider-options).
Do not promote a budget hint, provider profiling, a host cgroup limit, an
unrelated device controller, or a user-supplied environment value to NPU
allocator authority.

Inspect the actual host without importing ORT or starting an inference session:

```sh
python -m aerospatial_tools.npu_memory_authority --maximum-bytes 67108864
```

The command always reports the requested limit and whether an actual hard
allocator bound was found. It emits one JSON object and exits with code 2
when a requested bound is unverified. On Linux it corroborates a visible
FastRPC compute transport against the real kernel sysfs mount and reports
whether the kernel device-memory controller is visible. Visibility alone
can never grant authority. Other platforms report that those Linux
interfaces are not inspectable. A strict NPU request with no authority
does not start a model worker; in mixed preferences the worker enforces the
same rule before loading the provider and may select a separately admitted
CPU path only when the caller permitted it.

## Strict cross-process jobs

For a trusted decoder/inference/mapping host and its descendants, launch
the whole workload under one operating-system authority. The host can keep
using `ResourceBudget` for per-process early rejection, but those reservations
are not synchronized between independent workers and are not the hard cap.

On Linux, an operator starts the entire workload in a dedicated, named
cgroup with `memory.max` at or below the declared bytes, `memory.swap.max=0`
and grouped OOM. Start the unprivileged workload without supervisor or
migration privileges. The verifier checks real kernel membership, maximum,
swap, OOM policy, current and peak charges. It refuses a mount that does not
corroborate real process membership or exposes writable migration/limit
controls to the workload. The existing per-process cgroup checker is
unchanged. For a managed Linux job, use the same named group for all workers:

```sh
python -m aerospatial_tools.Memory.process_tree --linux-group "$JOB" --max-bytes 1073741824 --inspect
python -m aerospatial_tools.Memory.process_tree --linux-group "$JOB" --max-bytes 1073741824 python -m my_host
```

The wrapper replaces itself with the workload after admission. Linux
continues to enforce the job ceiling and the external supervisor owns
lifecycle and termination; the wrapper never joins a neighboring group.
Linux kernel charges include cache and can exceed the ceiling transiently
during reclaim; grouped OOM is the enforcement action. RSS, huge pages not
charged by the memory controller, and accelerator memory are separate.

On Windows, launch the same workload with no Linux group argument:

```powershell
python -m aerospatial_tools.Memory.process_tree --max-bytes 1073741824 python -m my_host
```

The supervisor creates a single unnamed [Windows Job Object](https://learn.microsoft.com/windows/win32/procthread/job-objects)
with the requested [job-wide committed-memory limit](https://learn.microsoft.com/windows/win32/api/winnt/ns-winnt-jobobject_extended_limit_information),
no breakaway, and kill-on-close. It starts the workload suspended, proves
inclusion and exact applied policy, and then resumes it. Descendants inherit
the bound, including workers with their own compatible nested cleanup jobs.
The host can query the cap, peak charge and active process totals. The job
handle is not inherited. On macOS and systems without an equivalent verified
tree authority, strict launch exits 2 before executing the supplied command.
Single-process address-space limits, sample-based RSS, container labels and
task monitors are not substitutes for either verified controller. Neither
launcher is a security sandbox: use only trusted, non-privileged workload
code that does not ask an external broker to launch out-of-tree work.

The regression uses one GiB job charge and two overlapping attempts of half
that cap. Each half is individually admissible; together they consume the
entire cap before the actual decoder, inference host and map processes'
baseline costs. The below-cap phase must obtain an MJPEG decode, an actual
scheduled ONNX numerical result and a durable map reopen in distinct living
processes. Qualification requires a real grouped Linux OOM with a surviving
out-of-job witness, or a real Windows aggregate commit refusal and successful
retry after releasing the first charge. It refuses to turn a missing
controller, absent witness or ordinary timeout into a positive result.
The Linux fixture runs only on a disposable, approved GitHub-hosted runner.
The Darwin lane tests the intentional strict refusal.
