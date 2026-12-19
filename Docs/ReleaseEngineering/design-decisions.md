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

## Cross-calibration map interoperability

**Problem.** Imported metric maps may come from different calibrated rigs, while a calibration identifier alone does not prove that coordinates or descriptors are interchangeable.

**Options.** Allow candidate matching by calibration family or an operator-supplied rigid matrix; or allow only explicitly selected session pairs with a host-pinned independent survey, compatible coordinate and descriptor semantics, and separately validated geometric overlap. Family matching simplifies discovery but authorizes unrelated sessions and cannot detect honest-but-wrong registration; a naked matrix cannot establish accuracy. A directed independent proof requires more acquisition effort and must be renewed after either map changes.

**Decision.** Keep legacy APIs and same-calibration behavior unchanged. Use an additive, directed evidence contract with calibrated XYZ in meters, right-handed axes, matching descriptor semantics, exact source and target session/frame/calibration identities and checksummed snapshots. A trusted host pins the digest of independent survey evidence; the engine verifies its binding and arithmetic, not the identity of the survey operator. Fit the rigid transform using disjoint survey controls and verify independent holdout before comparing it against a separately derived map transform. Accept a pose only in the named target frame; never silently search other foreign rigs. The atomic merge retains the trusted evidence digest and preserves the target geometry/calibration.

**Verification.** Test persisted two-rig maps for alignment, targeted retrieval, durable merged geometry and legacy non-opt-in behavior; verify that calibration, handedness, descriptor, stale-snapshot, alias, geometric and held-out survey failures cause no catalog mutation.
## Explicit calibrated tracking recovery

- **Problem:** An unreadable or miscalibrated packet is not spatial tracking
  loss. A fresh valid packet may establish that visual geometry is lost, and
  a stale anchor cannot bridge prolonged occlusion reliably.
- **Alternatives:** (1) Retry the old anchor indefinitely; this preserves
  convenience but cannot bridge a scene discontinuity or guarantee a truthful
  pose. (2) Restart from a supplied pose on every outage; this trusts the
  producer to pick a pose and silently loses the prior coordinate contract.
  (3) Latch visual loss and validate an independent map-based bootstrap.
- **Decision:** Use (3). Keep the previous committed anchor as history but
  publish no live pose while lost. Explicit reacquisition locates fresh
  calibrated images against a pinned catalog and requires a fresh inertial
  solve to agree with the map before atomically committing the replacement.
  Only the host can nominate a surveyed gravity-aligned catalog frame.
  Unrelated or ambiguous map frames, contradictory estimates, malformed input,
  timeouts and failed writes cannot commit a recovery. There is no pose output
  during admission. The existing reset remains an explicit separate segment;
  existing uninterrupted request and checkpoint formats remain readable.
- **Verification:** `audit-gate tracking-recovery` runs real image tracking,
  occlusion, registration, post-recovery VIO and checkpoint reopen. It also
  covers excluded target frame, map ambiguity, malformed packets, lost-state
  suppression, deadlines and rejected storage writes.
