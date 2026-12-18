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

For Linux, a supervisor may set a finite hard and soft process address-space
limit before starting the worker. Construct the budget with
`hard_address_space_bytes` to require that the kernel already enforces a
limit at or below the requested value. This mode fails closed if the limit
is missing, too large, unsupported or mutable beyond the policy. It bounds
the process virtual address space, not the RSS of a process tree. Budgeted
mapping uses an in-process optimizer so it cannot escape the accounting by
spawning a child. Native allocators can still report failure; an OS memory
kill is not a recoverable status from inside that process.

Optional CUDA admission requires both an explicit device workspace limit
and a separate observed device occupancy ceiling. Physical CUDA driver
measurements include other work in the current device accounting domain.
Automatic dispatch can use CPU when no verified CUDA allocation can be
admitted; a CUDA result whose post-execution measurement fails is rejected.
The kernel process address-space option with a device reservation is
rejected because the process limit has no authority over VRAM. Non-Linux
hard enforcement, strict process-tree grouping, NPU driver memory and true
hardware device cap qualification require separate evidence.

```sh
PYTHONPATH=. OPENBLAS_NUM_THREADS=1 python -m unittest \
  ToolkitTests.Storage.test_unified_resource_budget \
  ToolkitTests.Storage.test_process_memory_budget \
  ToolkitTests.Storage.test_geometry_dispatch -v
```
