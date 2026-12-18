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
PYTHONPATH=. OPENBLAS_NUM_THREADS=1 python -m unittest \
  ToolkitTests.Storage.test_online_relocalization_and_merge -v
```
