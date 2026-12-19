# Online metric catalog merge

This command commits a two-session geometry union to an existing catalog.
It changes the target's active landmark map, keeps the source's stored
geometry unchanged under its original identifier, and records lineage in
the same durable SQLite transaction. Subsequent localization queries see
the committed target and omit the retired source from active hypotheses.
The source remains inspectable by exact snapshot. This command does not
change a live estimator, velocity, biases, or external hardware.

Prepare an independently surveyed registration from a passive rig. Fit and
holdout references must be distinct, spatially distributed and unavailable
to descriptor matching. Save JSON with keys `schema` (value
`aerospatial.independent-map-registration/1`), `units` (value `meters`),
`source_frame`, `target_frame`, `source_snapshot`, `target_snapshot`,
and `references`. Each reference has a unique `id`, `role` (`fit` or
`holdout`), and three-coordinate `source` and `target` vectors. Supply
at least eight noncoplanar controls per partition. The registration
digest pins exact externally obtained bytes; the application checks the
geometry, not who performed the survey. Keep the survey and exact catalog
private.

```sh
python -m aerospatial_tools.online_map_merge private-catalog.db \
  --source survey-east --target survey-west \
  --source-snapshot EXACT_SOURCE_HASH --target-snapshot EXACT_TARGET_HASH \
  --registration private-survey.json --registration-sha256 EXACT_SURVEY_HASH
```

A surveyed transform must agree with separately matched catalog geometry.
The gate rejects duplicate controls, ambiguous descriptors, inconsistent
landmarks, exhausted capacity, stale digests, replays, busy writers and
expired deadlines. It preserves target coordinates and descriptors for
shared landmarks and transforms the unmatched source geometry into the
target frame. Failures before commit preserve both original sessions.

Verify the dependency-installed implementation with:

```sh
PYTHONPATH=. OPENBLAS_NUM_THREADS=1 python -m aerospatial_tools.Validation.audit_gate strict-tests --expected-count 13 \
  ToolkitTests.Storage.test_online_relocalization_and_merge
```

## Reusing a map with another calibrated sensor

A host can opt in to a **directed** survey between two imported metric maps.
Use the same registration format above with schema
`aerospatial.cross-rig-map-registration`, and include:

- `source_session` and `target_session`: the exact catalog session IDs;
- `source_calibration` and `target_calibration`: the exact, different calibration IDs;
- `handedness`: `right`;
- `descriptors`: `aerospatial-binary-landmarks`.

The independent references use the two named right-handed metric map frames.
Store the digest in trusted host configuration only after verifying the survey
source, units, axes, calibration identities, and descriptor semantics.
Do not generate the references from points used to fit either map.
A digest alongside an untrusted survey is not evidence of its origin.
Refresh the evidence after a snapshot changes; evidence cannot be reversed
simply by swapping session names.

Inspect the surveyed transform and independent holdout errors:

```sh
python -m aerospatial_tools.submap_alignment private-catalog.db \
  --source survey-east --target survey-west \
  --registration private-survey.json --registration-sha256 EXACT_SURVEY_HASH
```

To localize into the named target from a query captured with the source
calibration, use the catalog query entry point:

```sh
python -m aerospatial_tools.submap_catalog query private-catalog.db frame.npz \
  --time-ns CAPTURE_TIME_NS --calibration EXACT_SOURCE_CALIBRATION \
  --cross-rig-source survey-east --cross-rig-target survey-west \
  --registration private-survey.json --registration-sha256 EXACT_SURVEY_HASH
```

The search considers only the requested target and reports results in its
frame. The merge command accepts the same cross-rig registration contract
and makes the target union durable after all independent checks pass.
After merge, the original survey is stale and the retired source is not
searchable; ordinary queries using the target calibration see the union.
Neither inspection nor retrieval changes the catalog or live estimator.

Run `audit-gate cross-rig-map` to exercise the two-calibration workflow and
rejected-provenance, ambiguous-descriptor and stale-evidence cases. The gate
returns exit 0 only if every case ran and passed.
