# Device diagnostic timeline

Start live diagnostics in the loopback Studio view. The history retains up to
256 distinct observations at the existing four-poll-per-second nominal view
cadence, deduplicates repeated reads, and retains observed invalid, stale,
disconnect and recovery transitions. It is a bounded timeline of the live
view's observations, not a persistent diagnostic archive or a claim that
every device log line was read. Accepted samples can display decoded-frame,
callback-failure and thermal values. Invalid or stale records cannot supply
new trusted numeric metrics. Raw identifiers and uptime values stay server side.

A host may additionally supply a private `--device-history-clock` file with:

- `stream`: the exact enrolled device console stream identifier;
- `map_sha256`: digest of the exact map bytes to associate;
- `anchors`: two measured pairs of device-monotonic nanoseconds and map
  nanoseconds, encoded as two-element string arrays in increasing order.

Use operator-controlled, owner-only calibration bytes. The viewer only
interpolates within the observed bracket and only offers map navigation when
the imported file has the exact digest. It selects an exact timestamp when
present, otherwise the nearest measured pose within the trajectory. Invalid,
replaced, unreadable, unbound and unbracketed inputs never produce navigation.
By default the timeline shows the relative age of an observation, with no
map-time or hardware-attestation claim.

```sh
audit-gate studio-diagnostic-history
```

The acceptance invokes a real Chromium browser on the loopback server and
checks malformed data, expiry, changing thermal and callback values,
recovery, and invalidation when the loaded map's bytes change.
