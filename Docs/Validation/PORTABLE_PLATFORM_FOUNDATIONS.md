# Portable developer and spatial foundation checks

This pass preserves existing runtime and spatial regressions. It does not supersede target
hardware acceptance or show that every platform requirement is complete.

| Audit item | Delivered and checked in this pass | Still open |
|---|---|---|
| Sensor synchronization | Native TemporalJoin: default one-to-one, optional bracketed linear IMU alignment for unequal rates, explicit watermark, bounded queues, and original source stamps. The passive position policy accepts only a provably past observation within the configured freshness window. The installed native bus adapter requires explicit mapped clock provenance and rejects estimated receipt timestamps and stale data across discontinuities. | Wiring each hardware producer and its calibrated clock mapping into the app; device-specific availability and timing validation. |
| Typed data flow | Opt-in typed source and parent/output edges: kind, component count, units, frame ID, and version. Startup rejects mismatches; runtime rejects a broken producer. A versioned graph manifest canonicalizes source/route order and resolves typed modules by host registry name and version. Test covers real push/poll, startup rollback, maximum-size DAG and invalid configuration. | Native hosts can register trusted stateless callbacks and author offline manifests with the Studio graph editor. Python/Swift custom callbacks and the release compatibility matrix remain open under SDK distribution. No implicit unit conversion or execution from imported graphical drafts. |
| Resource budgets | Join buffers can reserve their fixed numeric observation payload from the same resource governor used by the core. App bus payloads and opt-in luma recording share one logical native budget. The recorder charges retained padded NV12 planes and its packed scratch before admitting work and releases on success or rejection. Optional current-RSS admission covers host camera, map writes and refinement, offline OpenCV and CPU ONNX calls. | Process-tree/kernel caps, GPU/NPU memory, device decoder/inference buffers and device-driver pools are not covered by the host guard. |
| Heterogeneous compute | Host startup backend selection can explicitly fall back to an interface-compatible CPU implementation when a GPU/NPU probe is unavailable. Tests cover failure, thrown probes, incompatible contracts and unavailable CPU. The engine does not switch an already-running task silently. Passive dense mesh now chooses CPU or physical CUDA before each projection and reports frame counts and reasons. Simulator parity is deliberately not accelerator admission. | Real GPU profiling and thermal/power evidence, Apple NPU scheduling and assignment verification, and device-specific admission beyond CUDA geometry. |
| Online relocalization | A reopened map supports known-landmark recovery and automatic read-only RGB-D search. A durable catalog partitions verified maps into overlapping cells, preserves independent session frames, and refuses ambiguous cross-session results. Held-out verification for named-session alignment and same-frame snapshot refresh/landmark change preview are supported. The camera worker provides read-only candidates, exact re-verification, and a read-only map-frame transform anchored to an accepted RGB-D tracking batch. | Accepted live tracking handoff, graph-wide alignment, online map merging, and field accuracy. |
| Session recovery | Camera worker supports explicit segment reset and opt-in single-session durable restoration, including an acknowledgement committed before transmission. A precommit admission budget rolls back expired staged writes and resets without losing an acknowledgement after a durable commit. Read-only session discovery and exact-token resume are verified; newly created checkpoints can additionally seal imagery and replies with an explicit key. Read-only age/count retention preview protects unverified and explicitly pinned sessions. Verified legacy-to-encrypted copies and recovery from an independently held intact backup preserve the exact committed generation without overwriting either file. Tests cover process kill, write contention, lost replies, key/record validation, and depth/stereo recovery parity. | Approved retention enforcement and audit history; device/volume qualification and recovery without an intact backup are not established. |
| SDK distribution | C, Python and Swift support the typed host registry and one shared, calibrated IMU bracket policy. An external installed consumer verifies ABI 1.5; a previously built 1.4 C consumer also runs with 1.5 on Linux x86-64. | Actual released binaries and cross-platform distribution qualification. |
| Studio | Studio includes offline graph authoring, exact-export trajectory linkage and read-only live camera reply status. It retains unmatched rows; it no longer lets a stale, partial or disconnected feed look current. | Per-node profiling, actual device sources, and independent external frame registration still require separate evidence. |

### Passive bus ingestion and clock trust

The native SDK host can subscribe to an actual SpatialBus stream with
`TemporalBusIngress`. See `Examples/Consumer/main.cpp` for a real retained
wire event, a known-clock mapping and a typed join. The installed consumer
test is independent of the in-tree native test. Hosts with other formats
provide a typed decoder and clock mapper; neither may replace the source
identity assigned by the bus. The arrival tick stays distinct from mapped
measurement time. Estimated, stale and simulated events are refused on
this path, not promoted to calibrated measurements. The binary head codec
in the example is not an implicit decoder for the app's JSON payloads.

A full join queue preserves one decoded value for retry without holding a
bus lease. A deferral crossing a continuity reset is discarded, and a
reported gap, bad record or closed subscription invalidates buffered joins.
The host drains all sources before advancing a closed watermark; the SDK
does not infer exposure time or provision a hardware clock. Low-rate
position may be held only inside the timestamp uncertainty and freshness
bounds; the original measured source stamp is never overwritten.

### Host resident-memory admission

```sh
python -m aerospatial_tools.camera_stream initial.npz inbox --checkpoint private/session.sqlite3 \
  --max-rss-mib 512 --ready-event
python -m aerospatial_tools.Validation.audit_gate strict-tests --expected-count 15 ToolkitTests.Storage.test_process_memory_budget
```

The Python guard measures **current process resident bytes**, including
native library pages visible in RSS, not Python object size, peak RSS, or
virtual address space. It is optional in the camera CLI; mapping, video and
inference hosts can provide the same `max_rss_bytes` to `MetricMap`,
`VideoFileSource` and `VerifiedONNXRunner`. Install the matching `mapping`
or `vision` extra for the process reader. If the OS measurement is not
available, an enabled guard fails closed. Metric refinement applies the
threshold inside its child solver too; that local guard stays per-process.

A rejected trial never replaces the accepted camera anchor. The last durable
check runs after the SQL row is staged but before commit. An over-budget map
transaction rolls back together with its pose and associated tracks. Final
durable commit, once initiated, is not converted into a rejected reply.
Real decoder and CPU inference tests pin actual pages, reject under pressure
and retry. The guard is cooperative: an allocation can overshoot between
checks. It cannot bound kernel/driver memory, actual VRAM, or mobile power.

For hosts that own decoder, inference or mapping subprocesses, use
`--rss-scope tree --max-rss-mib 512` on the live camera worker or
`rss_scope="tree", max_rss_bytes=...` on the supported Python classes.
The opt-in sums actual current RSS for the current process and its bounded
visible descendant set. It compares membership and process identities on
both sides of the measurement and fails closed on unresolved churn,
unavailable measurements or excessive descendants. A separate map solver
also keeps its individual pre/post checks. The tree sum is conservative:
shared pages can be counted twice, a detached process is not included,
and a short peak between admission checks can be missed. It is not a
kernel-enforced process-tree cap or an accelerator memory claim.

`--rss-scope process-peak --max-rss-mib 512` explicitly uses the maximum
of current RSS and the host's resident high-water estimate. Linux reads
[procfs VmHWM](https://docs.kernel.org/6.17/filesystems/proc.html) in KiB,
macOS uses [getrusage](https://github.com/apple/darwin-xnu/blob/main/bsd/man/man2/getrusage.2)
in bytes, and Windows uses
[PeakWorkingSetSize](https://learn.microsoft.com/windows/win32/api/psapi/ns-psapi-process_memory_counters)
in bytes via psutil. The OS counters are estimates, not exact identical
measurements; on Linux small differences across consecutive reads are possible.
Use `rss_scope="process-peak"` for offline video, inference, and map APIs.
This can reject a result after memory was allocated and released entirely
between admission checks. An already committed camera reply remains valid;
an over-budget subsequent request cannot advance its checkpoint. The
measurement is a lifetime, approximate process high-water mark and does
not reset after a rejection. Use a clean worker at a verified durable
checkpoint after investigating the breach. A process map optimizer applies
the threshold independently before deserializing and after solving.
This scope deliberately does not sum separate process peaks, promise
kernel enforcement, measure GPU/NPU memory, or silently substitute a value
when platform telemetry is unavailable. The default remains current process
RSS; use tree scope separately for current descendant coverage.

### CPU/CUDA scheduling and device qualification

Dense mesh supports `--backend cpu|auto|cuda` and an optional
`--max-cuda-mib` workspace bound. `auto` may use CPU for small batches,
missing physical CUDA, or inadequate workspace/headroom. Explicit CUDA
refuses those conditions rather than silently using CPU. Use `--backend-report` for a JSON report of actual backend counts and dispatch reasons.
Without it the CLI keeps its human-readable summary. A CUDA execution error
does not rerun on CPU and publish a wrongly labelled result. The dispatch
lock serializes this process's admissions only; free memory is a sample,
not a quota across other processes and not a power metric.

On a CUDA-equipped host with the `cuda` extra installed and the simulator
disabled, run the independent transform and depth-projection fixture:

```sh
PYTHONPATH=. python Scripts/qualification-backend.py --backend cuda --points 262144 --repeats 100
```

The maximum allowed numerical error is `1e-8 m`, and the invalid-depth
mask must match. The report gives combined host p95 (including preflight and
copies, excluding warm-up), sampled free VRAM, and the actual backend.
`--max-p95-ms` adds the operator's acceptance target. Exit 3
(`not-tested`) cannot qualify a missing device or simulator. `--backend cpu`
tests the fixture without claiming any physical accelerator. Independently
record the GPU UUID, temperature and power before/during a sustained run
using real device tools; the script explicitly marks them unmeasured.
Apple NPU use requires a separate Core ML compute-device trace on the target;
allowing an accelerator does not prove a model actually ran there.

## Software acceptance vs. hardware qualification

The software tests cover the listed contracts and fault cases. They can pass
without a paired phone or aircraft. This does not promote synthetic device
events to hardware evidence. Open software scope in the table stays open
even if all existing tests are green.

## Host integration semantics

For typed edges the host supplies a nonzero physical frame-registry ID and a
nonzero schema version. Identical frame **labels** are not a calibration,
and the application must not assign the same registry ID to different
physical coordinate frames. Unannotated legacy graph edges retain their old
behavior; a typed consumer cannot connect to an untyped producer. Existing C consumers need no code changes; negotiate the added feature before opting into the graph interface.

### Native declarative graph

Include `graph_config.hpp` from the installed C++ SDK. Supply an explicit
host registry of trusted factories indexed by implementation key and version.
A factory returns a fresh typed module; only Engine lifecycle hooks may open
resources or launch work. No paths, dynamic loading or code execution are
resolved from manifest text. The host supplies either push-only observations
or a complete set of device adapters with matching ports and clock domains.

```text
AeroSpatialGraph 1
source 7 2 4 3 3 1 1
node orient local-cue 1 1 7 0
```

Each source line contains stream, clock domain, sample kind, component count,
unit, frame ID and schema version. V1 numbers use the published `Kind`
and `SignalUnit` enum values. Each node line contains the instance name,
registry key and version, followed by stream count and IDs and then parent
count and names. A zero stream count inherits the parent routes, or all
sources for a root. A parent list is ordered and matches the registry's
required port order. Records are ASCII, one space between fields, every
line LF-terminated. The format is bounded (256 KiB, 64 nodes and sources).
Unrecognized, duplicate or incompatible entries are rejected; no device
or module starts before route validation. Serialization sorts sources,
nodes and stream lists while preserving parent order. Use installed
`Examples/Consumer` as a runnable example.

### Versioned C and cross-language graph API

With ABI major 1 and feature bit `AS_NATIVE_FEATURE_TYPED_GRAPH`, include
`aerospatial_graph.h` or use `aerospatial_tools.graph_sdk.Graph` against
the installed shared library. Swift package consumers can use
`NativeTypedGraph`. The portable registry supports typed copy from a source,
or typed copy from one parent; the host Native C++ registry still supports
custom algorithm factories. A copy preserves port, units, frame and source
timestamp. Unknown operations, schemas, clock records and excess buffer sizes
fail without publishing a current result. Reading historical data is explicit.
The C ABI reports result codes and never calls foreign callbacks. Call close
only once and after other C operations finish. Free the input manifest and
registry after open returns.

See `Examples/Consumer/graph_c.c` for a clean installed-library C consumer
and the Python and Swift tests for equivalent operations. The addition does
not change any prior C structure or function signature.

TemporalJoin is an intake primitive, not automatic graph fusion. Create it with
one anchor port first and up to 15 other expected ports. Each producer
must already have mapped source time to the configured reference clock. Its
sequence, source time, and mapped time must increase on that port. Cross-stream
arrival order may differ. The caller advances a watermark only after delivering
all eligible data through that time; a later item below or equal to that mark
is rejected. The default policy consumes each original observation at most
once. Explicit `JoinPolicy::linear_imu` on a secondary IMU port may reuse its
two adjacent original measurements across camera anchors. A bracket requires
consecutive sequences and enough timing margin for both endpoint and anchor
uncertainty; there is no extrapolation, quaternion interpolation or borrowed
timestamp. An exact measured sample remains an unmodified observation. A
derived sample is stored separately with both original provenance stamps;
the temporal bound does not claim value accuracy. The emitted uncertainty
bound is relative to the anchor, not an
all-pairs bound. Unmatched anchors are counted. The queue cannot borrow more
space than its configured capacity. A join can be replayed with explicit
watermarks. It does not substitute for data association or establish clock
mapping. The installed consumer demonstrates using joined observations as
inputs to a downstream typed graph.

When the producer has a fresh externally calibrated initial pose and IMU
state, it may start the camera worker with `--allow-explicit-reset` and send
`reset:<basename>.npz`. The file follows the initialization schema. A valid
reset increments `segment` and starts a distinct first-camera coordinate
frame. A stale, late, malformed or disabled reset leaves the old segment
untouched. Do not splice two segments as one metric trajectory without an
independent coordinate transform. Software reset alone does not prove a physical-device pose. `MetricMap.relocalize` can evaluate an independently
associated metric landmark set against a reopened map without writing poses
or landmarks. In a fusion-reviewed map it uses confirmed landmarks only. Test
results require robust spatial consensus and an unchanged revision; they do
not establish that descriptor candidates were correctly identified in the field.

### Offline automatic relocalization

```sh
python -m aerospatial_tools.landmark_search map.sqlite3 observation.npz \
   --calibration rig-id --time-ns 123456789000
```

The archive contains numeric `luma` (uint8 grayscale), `depth_m` (aligned
floating optical-axis depth in metres), and `intrinsics` (fx, fy, cx, cy for
the same undistorted frame). The command opens the map read-only and returns a
candidate 6-DoF transform in the map's original first-sensor frame. It does
not insert a pose, accept pending landmarks, or reset a live tracker. The
host API also accepts depth-valid 3D points with ORB descriptors.
Revisited landmarks require at least two observations; if the map has fusion
review, only confirmed landmarks qualify. Descriptor association requires a
unique mutual match with a distance margin in both directions. Geometric
verification requires robust consensus and support on two metric axes. A
concurrent map revision invalidates the candidate.

Global search refuses more than 8,192 eligible reference descriptors rather
than silently excluding possible duplicates. A caller with independent world
bounds may supply `--bounds X0 Y0 Z0 X1 Y1 Z1`; do not use unverified bounds to
force a match. The software tests cover rotated/translated scenes, similar
false matches, repeated visual words, partial occlusion with real ORB
extraction on generated images and capacity, not field drift or a guarantee
against visually and geometrically indistinguishable locations.

### Candidate-only camera worker integration

With `--relocalization-catalog saved.sqlite3`, the camera worker accepts
`locate:probe.npz`. The local archive must contain exactly `luma`, registered
`depth_m`, pinhole `intrinsics`, the active `calibration`, the scalar
`clock_domain=host-monotonic` and integer `exposure_ns`, `receipt_ns`,
`uncertainty_ns`. Only an actual calibrated exposure in the worker's host clock
is allowed; receipt time is not a substitute. The exposure interval must follow
the last accepted capture; timestamp uncertainty may be at most 2 ms. The
age limit `--relocalization-max-age-ms` (default 2000) applies both before
and after the real geometry solve. On success the worker reports a candidate
pose in the named catalog frame, not in the active tracking frame.

`verify-locate:<candidate_token>:probe.npz` repeats real feature extraction and
catalog matching. It only confirms a fresh exact match to the prior result,
including the input arrays, calibration-visible catalog search set, segment,
and last accepted exposure. A token is a fingerprint, not authorization.
The verification is point-in-time, not an atomic lock across the catalog and
checkpoint. Neither operation advances the estimator, clears tracking, or
writes the camera checkpoint. There is no automatic transition into the map
frame: safe acceptance still requires independently verified frame and camera
to IMU transforms, plus pose/velocity/bias initialization. Online map merging
and target-device tracking are separate gaps.

### Accepted-anchor coordinate projection

With the same catalog option, `map-anchor` uses the RGB-D image and depth
retained from the most recent successfully accepted tracking batch, with its
original timing and calibration. No new input archive or external pose can be
substituted. A startup/reset image by itself, a stale or future exposure,
stereo-only input, and any ambiguous catalog result cannot yield a projection.
`verify-map-anchor:<anchor_token>` computes the match again; an old token cannot
verify after a different accepted anchor, a changed calibration-visible
catalog, or a worker restart. Rejected camera batches do not move the anchor.

A verified response has a source segment, target frame and session, catalog
snapshot, anchor exposure, and monotonic expiration. The transform is
`map_from_anchor_camera @ inverse(first_sensor_from_anchor_camera)`.
Left-multiply a matching same-worker, same-segment accepted
`first-sensor-meters` camera pose to render its coordinates in the named map
frame. This is an explicitly separate, point-in-time view, not a new tracked
pose or a live guarantee. Do not carry it across a reconnect or catalog
change; obtain a new verified view for a new batch rather than reusing a
previous verification. The worker does not retain this transform, rewrite
pose results, update checkpoints, or change bias, velocity, or tracking state.
Automatic estimator handoff and online map merging remain separate.

### Cross-session submap catalog

```sh
python -m aerospatial_tools.submap_catalog add saved.sqlite3 first-map.sqlite3 \
    --session session-01 --frame survey-frame-01 --calibration rig-id --cell-m 3
python -m aerospatial_tools.submap_catalog query saved.sqlite3 observation.npz \
    --calibration rig-id --time-ns 123456789000
```

The host supplies an independent session and coordinate-frame ID for each
explicitly imported map. The private catalog snapshots verified landmark
coordinates and descriptors, not raw images or mutable links to source maps.
Import does not change the source map; a later map change does not implicitly
replace the imported snapshot. Use a new session for independent frames; a verified
update of the same session can use the explicit snapshot refresh below.
The catalog atomically rejects duplicates, incompatible calibration metadata,
unverified data, and imports over its workload budget. On POSIX use a private
file (the CLI creates mode 0600); storage is not encrypted by this tool.

The implementation automatically divides each snapshot into metric cells,
uses neighboring cells as overlap, and returns exactly one candidate only if
all plausible results are consistent in the same session and coordinate
frame. An unresolved strong alias can also block selection. Do not treat two
session frames as interchangeable. The catalog search does not implicitly align or merge maps,
control a device, or commit a tracking reset. Software tests cover reopen
without original map files, exact and noisy recovery, ambiguous scenes both
within and across sessions, corrupted snapshots, capacity and concurrent
revision changes. Field qualification remains separate.

### Offline alignment of two session frames

```sh
python -m aerospatial_tools.submap_alignment catalog.sqlite3 --source first --target second
```

The output is a rigid metric transform `target_from_source` acting on
homogeneous column vectors. It includes both session/frame IDs, snapshot checksums,
calibration, consensus and held-out residual evidence. It only compares the two
named snapshots with the same calibration, at most 8,192 verified landmarks per
snapshot. It rejects insufficient overlap, strong repetitive evidence, scene
geometry that does not fit a rigid transform, and a catalog revision during
validation. Holdout pairs are selected independently of point geometry and are not
used for the initial fit. No map, tracker, or catalog is modified. This is not
automatic inter-session relocalization, a global frame graph, or a field accuracy
claim; an operator must select the expected overlapping pair.

### Preview and publish an updated snapshot in the same frame

```sh
python -m aerospatial_tools.submap_refresh inspect catalog.sqlite3 --session first
python -m aerospatial_tools.submap_refresh refresh catalog.sqlite3 updated.sqlite3 \
  --session first --frame first-frame --expected-sha CURRENT_SNAPSHOT
```

Preview reports stationary, displaced (matched points at least 0.12 m apart),
indeterminate and unmatched landmarks. An unmatched point is not evidence that
anything disappeared. Verification requires shared matches for at least 40% of both snapshots,
majority stationary geometry, unique descriptor support and consistent frame orientation; changes of calibration,
downgrades from reviewed geometry, and ambiguous alignments are rejected.
Use a full updated verified snapshot, not a partial scan. To publish the exact
preview, repeat the command with `--apply --expect-next-sha NEXT_SNAPSHOT`. This
binds replacement to the reviewed input and refuses a newer catalog snapshot
rather than overwriting it. Other sessions and the source database are unchanged.
This is not a live merge, object-change classifier or audit history.

### Optional recoverable camera session

Start the same trusted local worker with `--checkpoint private/session.sqlite3
--ready-event` and use a different checkpoint for each independent capture.
If a committed checkpoint exists, it replaces `initial.npz` at startup and the
ready event includes `checkpoint_generation` and `last_committed` so the host
can reconcile a reply lost after the durable commit. Do not resend old
requests to recover their replies; the last committed reply is the recovery
record, and old exposures still reject. A failed write does not replace the
in-memory state. A stale concurrent writer must restart. The worker rejects a
corrupt or foreign SQLite file instead of falling back to a new origin.
To locate a preserved session without creating or modifying any database:

```sh
python -m aerospatial_tools.camera_sessions private
python -m aerospatial_tools.camera_stream initial.npz inbox --ready-event \
  --checkpoint private/chosen.sqlite3 --expected-checkpoint GENERATION:SHA256
```

Discovery examines only bounded, direct regular `.sqlite3` files in the
explicit private directory. It verifies checksums and anchor consistency,
labels unavailable/empty sessions, and returns metadata, not stored imagery
or the complete pose reply. It never guesses which session you intended.
Choose one and use its reported snapshot token. The worker refuses a stale
token or a missing file without falling back to a fresh session. This is
discovery and selection, not repair or encryption.

For a read-only retention preview, specify max age, a minimum number of
newest verified sessions to retain, and any session IDs to protect:

```sh
python -m aerospatial_tools.camera_retention private --max-age-days 30 \
  --keep-latest 3 --protect important --as-of 2026-12-18T15:00:00Z
```

Omit `--as-of` for the current wall clock. Use `--key-file` to inspect
encrypted sessions; locked, unavailable, busy or changed databases are held
rather than recommended for review. Age is based on the main file's
modification time, not capture time. Copies can change that timestamp.
The report protects all ties at the keep-count boundary and includes the
observed size of each main file, not space reclaimable or a guarantee that a
writer is inactive. A preview by itself does not authorize deletion.

To retire **one** inspected session, stop checkpoint writers in the private
source directory, obtain its exact token from the session inventory, then run:

```sh
python -m aerospatial_tools.camera_retention private-sessions --max-age-days 30 --keep-latest 3 \
  --delete-session session-01 --confirm-delete --expected-checkpoint EXACT_TOKEN \
  --backup private-archives/session-01.sqlite3 --backup-key-file archive-key.bin
```

This explicit operation refuses protected, live, stale, unreadable and
out-of-policy checkpoints. It creates a new encrypted backup, commits and
flushes it, reopens it, compares generation, payload and acknowledgement,
then removes the source. It never overwrites an existing backup. The
persistent hidden lease coordinates this application’s writers; do not
remove the lease, edit the SQLite file in another program, or share the
directory with other writers during retirement. If interrupted, inspect
the source and any backup before retrying with a new backup path.
An unreadable primary must be retained and recovered into a new destination
using a verified backup; if no intact backup exists, recovery is unavailable.
Store the backup key securely and separately.

The default legacy mode stores the last anchor, calibration and pose in
a private but **unencrypted** local database. New databases can opt into
authenticated encryption with the `privacy` extra and a separate private file
containing exactly 32 random bytes. On POSIX, create a fresh key without
replacing an existing key:

```sh
(umask 077; python -c 'import os,sys; open(sys.argv[1],"xb").write(os.urandom(32))' /private/key.bin)
python -m aerospatial_tools.camera_stream initial.npz inbox --ready-event \
  --checkpoint private/new-encrypted.sqlite3 --checkpoint-key-file /private/key.bin
python -m aerospatial_tools.camera_sessions private --key-file /private/key.bin
```

Image/pose and acknowledgement content are sealed before SQLite sees them,
including rollback journal writes. Filename, generation, record size and
other container metadata are not hidden. The key is not stored in SQLite;
losing it makes the record unreadable. Keep the key apart from database
backups and protect it with the platform's file access controls. Missing
or wrong keys do not fall back to plaintext. An existing plaintext database
is not converted or erased in place, and other files (including original
input imagery, logs and old backups) are not encrypted by this feature.
For safe migration, stop the checkpoint writer, inspect its token, and
preview a verified copy to a new path. For real recovery, put the backup
on a different volume, then use that verified healthy file as the source.

```sh
python -m aerospatial_tools.camera_transfer private/legacy.sqlite3 private/sealed.sqlite3 \
  --expected-checkpoint GENERATION:SHA256 --target-key-file /private/key.bin
```

Repeat with `--publish` to write a staged AES-GCM copy, reopen it and
verify the identical acknowledgement and state, then publish it without
overwriting an existing path. For an encrypted source add
`--source-key-file`. Use the returned target token for pinned resume.
Copy the encrypted backup and hold its key separately; this cannot recover
lost data from a physically unreadable volume if no intact copy exists.
The source is left untouched, so switching back to it is reversible.
Publication is atomic on filesystems supporting same-volume hard links;
a reported unverified directory sync is not proof of power-loss durability.

Apply your usual retention policy separately. The database is not an
archive of all images. Do not enable it on network filesystems. Filesystem
flush latency is not bounded, so the CLI rejects combining this option
with `--max-service-ms`. For durable operation, add `--max-precommit-ms 250`
to bound admission from request dispatch through archive loading, estimation,
checkpoint encoding and writes staged in SQLite. If the budget is exhausted
while the write is still reversible, the write rolls back and the estimator,
anchor, generation and segment remain unchanged. The budget is cooperative:
it does not interrupt an in-progress operation or bound the final filesystem
sync or the pipe write. Once the final commit succeeds, report acceptance
regardless of elapsed time; after a lost reply, trust `last_committed`. The
same admission rule applies to explicit anchor resets. Automatic application
of catalog candidates and cross-session coordinate alignment are separate
work; an explicit reset is not evidence of coordinate continuity.

For already-aligned metric poses, put the independently established common
physical frame ID in each JSON's `shared_frame_id`, then run:

```sh
python -m aerospatial_tools.trajectory_review estimate.json reference.json --max-skew-ns 0 --divergence-m .1 > review.json
```

Each pose uses integer nanoseconds encoded as a decimal string in `time`,
an `xyz` triple in metres, and optionally a nonnegative `latency_ms`.
Unmatched measurements are not hidden by interpolation or reference reuse.
For nonzero skew tolerance the earliest feasible ordered pair maximizes
coverage rather than minimizing timestamp skew. A skew value is returned for
every matched pair.
No implicit registration, rescaling or time shift is performed. In
`Studio/index.html`, select **Open review report** to load the JSON. The plot
uses sample order, not uniform clock intervals; individual rows show the exact
nanosecond timestamp, error, and latency. Opening a report does not change the
loaded map. All processing stays local.

### Studio: live camera status and bound trajectory review

Start the existing camera worker with its reply stream directed to a private
local NDJSON file. In another shell run `python Studio/serve.py camera-replies.ndjson`,
then open the printed loopback URL and start diagnostics. The status endpoint
serves only bounded reply metadata: current/partial/stale/unavailable, latest
status, segment, batch size, and elapsed wall time since the log update. Raw
camera matrices, names, and arbitrary files are never served. Log update age is
not sensor latency, independent trajectory evidence, a durable checkpoint
identity, or per-node profiling. No commands can be sent to the worker from
Studio. The direct file-open workflow has no polling.

For an explicit read-only storage check, start Studio with the worker's
checkpoint and, if encrypted, its private key:
`PYTHONPATH=. python Studio/serve.py camera-replies.ndjson --checkpoint private.sqlite3
--checkpoint-key-file private.key`. Omit the key option for a legacy plaintext
checkpoint. **Verify camera commit** compares the latest complete accepted reply
with the exact acknowledgement in the checked SQLite snapshot. A changed,
partial, superseded, or nonmatching reply cannot produce a match. The browser
receives only an outcome label, not the checkpoint, pose, token, path, or key.
This is an on-demand storage check, not a freshness guarantee, authenticated
log provenance, reference alignment, or live tracking accuracy.

To link a review to an exported map, run
`python -m aerospatial_tools.trajectory_review scene.json aligned-reference.json
--map-frame-id survey-01 > bound-review.json`. Use a reference already
independently registered into the map's coordinate frame; this command
does not derive or attest the transform. Loading the exact scene bytes and
bound review couples both sliders. A same-timestamp but different map and
legacy unbound reports do not drive the map selection. The graph editor
continues to edit and export drafts, without executing them.

### Read-only retention backup confirmation

An age/count preview is not evidence that an old checkpoint can be restored.
After separately publishing an encrypted backup, repeat the retention policy
and verify the exact source token from the local session inventory:

```sh
python -m aerospatial_tools.camera_retention private-sessions --max-age-days 30 --keep-latest 3 \
  --verify-session session-01 --expected-checkpoint EXACT_TOKEN \
  --backup private-archives/session-01.sqlite3 --backup-key-file archive-key.bin
```

Use `--key-file` when the **source** is encrypted. The check opens both
files read-only, verifies eligibility twice, refuses live sidecars and aliases,
validates both resume states, and compares generation, decrypted state and
acknowledgement. An old backup with the right filename is not enough. Separate
filesystem status is informational; it cannot prove separate hardware.
No documents are removed or rewritten, and a successful check grants no
retirement authorization. A retained and separately verified offline copy
and controlled key storage are still needed for device-loss protection.

### Measured exposure sidecar for an actual app clip

The app's current ASLUMA01 exporter retains **receipt time**, not physical
camera exposure. Keep that distinction for DJI callback data. When a separate
calibrated capture instrument can provide normalized sensor-clock readings,
use the production camera replay CLI and an explicit proof:

```sh
python -m aerospatial_tools.camera_replay clip.asluma calibrated.npz output --capture-clock clock.json
```

The JSON schema `aerospatial.camera-capture-clock/1` contains:

- `clip_sha256` of the exact clip bytes, `calibration` equal to the sensor
  archive ID, `clock_domain: "host-monotonic"`, a non-host `source_clock`,
  `source_kind: "measured-exposure"`, `capture_id`, and a positive
  integer `generation`.
- Two ordered `timing_anchors` and one or more independent `holdout`
  observations: each records decimal-string `source_ns`, decimal-string
  `host_ns`, and measured positive integer `uncertainty_ns`. Supply an
  independently determined integer `drift_bound_ppm` (0–500). Never create
  anchors by substituting the received frame time for an exposure.
- One row in `frames` for each clip record, with decimal-string `receipt_ns`
  and `source_ns`, integer `sequence`, and matching `capture_id`,
  `generation`, and `source_clock`. A discontinuous or replaced stream
  must not be paired with the old proof.

Replay checks the exact bytes it parses, monotonic continuous pairing,
integer timestamp mapping, held-out timing observations, uncertainty, and
that every uncertainty interval precedes receipt and does not overlap the
prior exposure. It keeps original source, mapped exposure and receipt time
separate in the output. The proof validates consistency, not who measured
the clocks or whether a real camera offered the required source timestamp.
The legacy no-proof path remains compatible and does not receive the new
provenance label. With no measured exposure data or raw synchronized IMU,
physical metric capture remains unqualified.

### Typed Studio graph authoring

A trusted Python host can export inert descriptions of registered modules
using `aerospatial_tools.graph_sdk.export_host_contract(modules)` and encode
the result as JSON. It exports only name/version, source or ordered parent
input types, and output type. It never imports a module or serializes/executes
a callback. In Studio Graph, open **Validate with a host's typed contract**,
paste the JSON, and apply it.

With a contract selected, dragging between incompatible units, frame IDs,
versions or port kinds leaves the last graph unchanged. Source routing and
default routes are checked like the installed graph host; an incomplete
draft can still be edited but cannot be downloaded as a validated graph.
The final manifest stays in the existing native V1 format. Clearing the
metadata restores the previous structural-only editor; the real native
host always has the final word on available modules, resources and startup
hooks. The browser smoke exercises invalid routes/edges and, when run
with an installed SDK, executes the graph exported by the browser with
trusted host test modules.

### Optional observed CUDA residency admission

`dense_mesh --max-cuda-observed-mib` and `Scripts/qualification-backend.py
--max-cuda-observed-mib` opt in to an observed occupancy budget, separate from the
estimated per-operation workspace budget. This uses the active Numba CUDA
context's reported total/free bytes and device identity
([context memory API](https://nvidia.github.io/numba-cuda/reference/host.html),
[device UUID](https://nvidia.github.io/numba-cuda/user/device-management.html)).
The scope is the **active CUDA memory domain**, not one process's private memory.
It can include other workloads.

Before launch, subtract free from total and check whether the resulting
occupancy plus estimated workspace fits the declared budget. Unknown identity
or accounting does not admit CUDA; `auto` may select CPU before launch, while
explicit CUDA refuses. After CUDA runs, a missing or changed device sample,
or an over-budget sample, rejects the result rather than rerunning through CPU.
Reports expose only observed bytes, not device identifiers, and only when the
option is selected. The recorded maximum is the largest before/after sample,
not a peak during the kernel. This is not a hard driver cap, a reservation
against other clients, per-PID accounting, thermal/power evidence, or proof of
NPU execution. A physical device qualification remains separate.

### Read-only aligned two-session map view

Run `python -m aerospatial_tools.submap_alignment catalog.db --source source
--target target` to inspect the measured transform and both immutable
snapshot digests. The opt-in `--aligned-view --source-snapshot SOURCE_SHA
--target-snapshot TARGET_SHA` produces an inert JSON view in the **named
target coordinate frame** with archive provenance. It re-verifies alignment
and refuses stale snapshots, repeated/ambiguous descriptors, and any unique
feature pair whose transformed positions disagree beyond the duplicate
tolerance. Target coordinates are preserved exactly. Unmatched source geometry
is transformed but kept distinct, even if a different target landmark happens
to be very close. The result contains no raw feature descriptors and grants no
tracking or reset authorization. Source maps and catalog remain untouched.
Cross-session live acceptance and online map updates still require their own
verified estimator continuity, bootstrap and authorization policy.

### Installed binary continuity matrix

The `Installed SDK compatibility` jobs in Foundation CI build pinned ABI 1.4
source and the exact current revision separately on Linux, Windows and macOS.
The candidate job verifies the checkout against the PR head revision, not
a synthetic merge product.
On each runner it builds one independent executable against the older SDK
headers, without linking to either artifact at build time. The same executable
then opens each **explicit absolute library path**, checks the actual reported
ABI, and exercises old typed C graph operations on both. The Python
feature gate runs independently against each installed library, preserving the
older behavior when newer features are unavailable. Logs report the source
revisions, selected artifacts and digests. This is an installed development
build matrix, not a release or a claim about untested platform jobs.

For a distributed SDK, obtain the shared library's expected SHA-256 from an
independent trusted release record. Use a private, trusted extracted install
tree with `--pinned-install-tree MINOR TRUSTED_SHA256 PREFIX`, or use
`--pinned-artifact MINOR TRUSTED_SHA256 PATH` for a specific library. The probe refuses
mismatched bytes before loading native code, exercises the real ABI, and
checks the digest and observed file identity again after the probes and
optional legacy client. This is not release signing or safe execution of
untrusted libraries, and it cannot attest a concurrently writable directory.
Development build outputs and a checksum computed only from those same
outputs are not published-release evidence. On each supported desktop
runner, CI also stages the current installed SDK as a time-limited build
artifact, extracts it into a fresh directory, and reruns the pinned
artifact and same legacy consumer checks before upload. The archive digest,
exact source revision, platform/architecture and unpacked ABI report
travel with the archive. These are not production releases.

### Live native graph attempt profiling

A trusted SDK host can write bounded, local, newline-terminated profiler
snapshots with `json.dumps(graph.profile_report(("source", "fusion")))`
using actual registered node names. The report reads worker measurements
from the native graph's counters under the SDK's normal synchronization.
It does not run borrowed modules, create an output, or mark a timed-out
result accepted. Counts are **attempts**, and p95/p99 are histogram upper
bounds, not exact percentiles or capture-to-display timing.

Run `python Studio/serve.py --graph-log private-graph-profile.jsonl` (or
provide both a camera log and that optional flag), then use Start diagnostics.
Only validated node identifiers and bounded decimal counter strings are served.
The loopback endpoint rejects malformed reports, never serves the raw file,
and removes records from the live view after the freshness limit. Graph
attempts and camera replies have independent freshness; neither establishes
physical device timing by itself.
