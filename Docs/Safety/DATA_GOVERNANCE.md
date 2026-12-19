# Data governance and privacy

AeroSpatial supports an **optional passive DJI encoded-video callback** when
the iOS build includes the compatible DJI SDK and the operator enables
the source. Its fragments use **receipt time, not exposure proof**. A
supported decoder can derive local frames. A build without DJI support
does not install that callback. No microphone recording is provided.
There is **no automatic remote upload** of recordings. Sensitive files
can contain coordinates, route geometry, viewing direction, timestamps,
identifiers and visual details; local storage alone is not encryption.

| Boundary | Data and destination | Responsibility |
| --- | --- | --- |
| iOS device observations | DJI encoded fragments and passive telemetry, optional head pose/location, and local decoded video pixels; not flight control | operator opt-in, device OS permissions, and deployment host authorization |
| In-process observation | Receipt clocks, head/aircraft/phone observations, decoding and local model inputs; temporary memory and bus | Host selects inputs and downstream subscribers; preserve timestamps and restrict access |
| App local recording | Segment recorder, explicitly enabled luma capture and endurance logs are separate local destinations | Keep recording off unless authorized, review app-container access and retention |
| External/offline intake | Calibrated camera/IMU batches, file replay, device-kit import, and installed host adapters | Host reviews provenance and permission; replay is not a physical verification |
| Local storage | Observations, optional perception metadata, maps, SQLite, logs and authorized snapshots | Host manages storage security, retention, deletion and authorized backups |
| Local export | Sanitized JSONL, luma evidence, scenes/PLY, diagnostic bundles and archive/export commands | Host authorization before preparing an export; review file contents and scope before disclosure |
| Distribution and sharing | Studio serving, transport subscribers, device evidence movement and manual sharing | Destination operator owns authorization, platform permissions, consent and onward disclosure; transport permissions do not grant broader entitlement |
| Build-only dependency transport | CI downloads a reviewed public toolchain archive via HTTPS and verifies its pinned digest before extraction | Maintainers approve endpoints and digests; no captured sensor data or host dataset is uploaded |

The [source inventory](governance-inventory.json) maps each discovered
capture/record/transport/export entrypoint to a flow and identifies who
owns the authorization. Run `audit-gate governance-inventory` from a
source checkout after changing those surfaces. The scanner reconciles
declarations and platform bindings; it does not perform legal review or
certify OS consent. A host must review data captured through arbitrary
user-provided plugins separately.

Optional regional policy hooks enforce a host-provided decision matrix,
not law. See [host integration](regional-policy.md).
`sanitize INPUT OUTPUT` writes a new recording without overwriting input or
output. Swift and Python default to named fields and fixed classification
allowlists; unknown event and source labels become `other`. Sessions
receive new random identifiers, wall time and uptime are rebased, and
notes and unlisted fields are dropped. Default numeric fields are yaw,
pitch, roll, gimbal pitch, battery percent and target pitch, with bounded
relative head timing for command-age diagnostics. Swift hosts may opt in
to a different named field schema; the classification policy still applies.
Review even allowed values before sharing. Session logs and SQLite stores
are excluded by repository ignore rules where configured, but manual
archives and staging require review. A digest checks accidental corruption;
use authorized file access controls and encryption where required.

Studio serves only loopback routes. Enrollment selects host sources and which
summaries and maps can be shown. Device history retains bounded allowlisted
metrics; the clock-binding file stays on the server. Browser downloads are
operator-initiated local exports. The inventory also reconciles browser
download bindings and each loopback route with its destination policy.
App retention requires an authorized read for preview and an explicit
authorized backup before any source retirement.

## Host-managed publication and recovery

The encrypted host store invokes authorization and approval audits before
changing a record. It flushes the encrypted stage, atomically publishes
within the destination directory, and synchronizes the parent on POSIX.
Windows requests native write-through rename. Create, restore, and export
do not replace a competing destination; rotation atomically replaces the
existing generation. This requires a filesystem with the applicable
durability primitive. Tests inject process death and sync failures;
they do not claim physical power-loss qualification.

A pre-publication error means no record was published. A
`PublicationSyncError` means the new name was visible but its durability
could not be confirmed. Do not blindly retry it as a denied operation.
A `CommittedReceiptError` means rotation committed and the separate
host audit callback did not confirm its terminal receipt. The exception
carries the event so the host can reconcile or replay it idempotently;
the engine does not undo an already durable rotation.

An approval records a publication identifier derived from the authenticated
ciphertext. After restart, an authorized host can use
`recover_publication(subject)` to authenticate the current generation and
correlate its identifier with an unresolved approval. An older approval
cannot be reconciled this way after another generation supersedes it.
The host must retain applicable keys and decide when to retire them, persist
its audit events, and serialize writers. Neither approval nor presence of an
encrypted temporary artifact is proof of commit. After a process interruption,
the host may clean residual encrypted stages once writers are stopped.
