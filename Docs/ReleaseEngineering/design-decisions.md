# Design decisions

## Architecture support contract

**Problem.** A source build, simulation, or hosted runner label alone cannot prove that a packaged SDK is usable on that platform. Third-party hosts need to know which packages have executable evidence.

**Options.** Declare the platforms supported by the compiler and add targets as requests arrive; or list exact platform and architecture pairs from packages with two-generation native runtime reports bound to the same archive and manifest digests.

**Decision.** Require the evidence-bound allowlist. Every unlisted pair is unsupported. Existing filenames, manifest fields, and release check remain available; the support check adds a required evidence guard. Scope OS versions and optional bindings separately. A metadata deployment minimum proves the linker floor, while a native runtime report proves only the tested OS.

**Tradeoff.** The unselected compiler-based model would offer preview targets sooner but silently expand the commitment to unbuilt packages and untested runtimes. The selected model requires an actual hosted log and artifact pair to add a target.

**Verification.** Rebuild both SDK generations in the three existing hosted package lanes. Match platform manifests, archive bytes, and runtime report for each lane; refuse missing, extra, duplicate, mismatched and failing entries. A public matrix repeats checks on the downloaded bytes.

## Bounded temporal reordering

- Sort by mapped event time inside the existing fixed-capacity per-port vector. This keeps nearest/bracket/causal behavior and one memory budget; insertion costs at most the configured 64 records. A global closure uses the largest opted-in period, trading bounded additional event-time latency for comparability across rates.
- Add separate per-stream heaps and explicitly flush per-stream watermarks before matching. Heaps improve insertion for larger unbounded queues, but introduce duplicate buffers and independent flush/reset semantics and require a watermark per adapter. At 64 entries the additional state and memory would outweigh the simpler vector's insertion cost.

Choose the first. The existing join memory and global record-capacity contract remains. No allocation beyond the pre-reserved records is needed.

### Invariants

For active reordering, the host supplies its monotonically non-decreasing mapped event-time frontier after polling sources; the closed watermark is `max(0, frontier - max(port periods))`. Do not call this a wall-time SLA when the frontier stops advancing. The additional closed-event-time lag is exactly the largest period, plus the existing alignment window for anchor release. Strict mode with no opted-in ports is unchanged, including its original direct closed-watermark meaning. Reject mapped event times at or before closure, and reject samples more than their own port period behind that port's highest admitted mapped time; future samples are neither matched prematurely nor used as interpolation endpoints beyond closure.

A sample already seen and still retained in the open reorder set is a duplicate (same stream sequence and timestamps). A sample on the closed side without an exact retained record is late. Conflicting order across sequence, source clock and mapped clock is a regression, even inside a window; late and duplicate diagnostics have separate per-stream and aggregate counters. Pre-existing gap validations apply unchanged. No out-of-order admission may overwrite a queued sample or advance maxima on a failed insertion. Test valid permutations, deadline equality and adjacent swap, duplicate versus conflict versus too late, independently configured ports, strict legacy, unequal periods and monotonic closure, capacity pressure and cleanup.
