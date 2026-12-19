# Studio external host diagnostics

Launch the loopback-only Studio with separate, explicitly enrolled snapshots:

```sh
python Studio/serve.py --host-source rig=/private/rig.json --host-source scanner=/private/scanner.json
```

An external producer atomically replaces its own snapshot (temporary file
in the same directory, then rename). Use private owner-only files on POSIX
and a private ACL on Windows; no symlink, hardlink or shared writer. The
server accepts up to 16 independently named sources and at most 4 MiB
per snapshot. Operator-assigned source names and explicitly shared coordinate frame names
are public. Do not put private names in either field.

```json
{"schema":"aerospatial.host-diagnostics/1","generation":1,"sequence":1,"observed_unix_ms":1710000000000,"connected":true,"decoded_frames":12,"callback_failures":0,"thermal_level":1}
```

Supply the actual Unix timestamp from the publishing host and synchronize
its clock with the Studio host. Each generation and sequence starts at
a positive integer. Within a generation advance the sequence and timestamp
at each publication; the current snapshot may be polled repeatedly.
A reconnect advances the generation and timestamp and starts a new sequence.
Within one generation the minimum 5 ms between accepted snapshots follows
the existing 200 Hz inertial input ceiling; publish aggregates, not raw samples.
An old generation or conflicting sequence is rejected for that source.
The compatibility enrollment above stores the frontier in process memory.
After restart, enroll only trusted producers' current snapshots in that mode.
Absent/private-file failures, corruption, rate violations, stale data and
explicit disconnect each have distinct states.

To enforce the same policy across service restarts, create one private
directory per source on a local POSIX filesystem with directory fsync and
advisory locking. Initialize the frontier once when the source is first
enrolled, then launch Studio with both bindings:

```sh
mkdir -m 700 /operator-private/rig-frontier
python Studio/serve.py --host-source rig=/private/rig.json \
  --host-frontier rig=/operator-private/rig-frontier/current.json --initialize-host-frontier
python Studio/serve.py --host-source rig=/private/rig.json \
  --host-frontier rig=/operator-private/rig-frontier/current.json
```

Initialization refuses to replace an existing frontier. A missing,
unwritable, corrupt, wrongly bound, or untrusted file fails closed for that
source; Studio never silently falls back to memory. Identical latest bytes
remain pollable while fresh, and older/conflicting snapshots remain rejected.
State is atomically replaced under a cross-process lock and file and directory
sync. Enroll a stable snapshot location and keep the frontier directory
under control of the Studio operator, not the snapshot producer. Protect state
against deletion and rollback; the integrity check detects storage corruption,
not an authorized operator restoring an old valid state file. This option is
explicitly unavailable on Windows. Verify with `audit-gate studio-host-replay-frontier`.

An optional `map` field contains the standard Studio map with frame
`first-sensor-meters` and keys `schema`, `frame`, `points`, and
`trajectory`, or a `host-coordinates` map with the same declaration used
for file import. A host declaration uses m, cm or mm, distinct source and
target frames, a proper orthonormal rotation, and meter translation.
The service rejects invalid converted geometry before exposure; Studio
normalizes to target-frame meters and retains the public declaration for
annotations. A trajectory review binds to the exact redacted map response
bytes, not the private producer snapshot. The producer must opt in to sending coordinates and map
timestamps; an accepted map appears under the corresponding source.
The server validates all geometry, replaces landmark IDs with local row
numbers, and drops labels. It never publishes filenames, private status
timestamps, raw records or source stream contents. It serves maps only for
current connected sources. Opening a map in Studio imports a separate
editable local copy, not the producer's file.

`GET /api/external-sources` returns `aerospatial.studio-host-sources/1` and
isolated source summaries. `GET /api/external-map/<name>` returns the public
map or 404. Run `audit-gate studio-external-source` with Playwright and
Chromium installed; it requires real Chromium interaction, not mocked DOM.

Each enrolled source has its own bounded diagnostic timeline. The server
keeps the same 256-observation cap as the native-device view, includes
allowlisted counters only for accepted observations, and records failure
or reconnect transitions without affecting a peer's timeline. Operator
wall clocks are used for freshness, not map-time linkage.
