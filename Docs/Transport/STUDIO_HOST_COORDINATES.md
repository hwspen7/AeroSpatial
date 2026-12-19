# Studio imports for a surveyed host frame

The legacy `first-sensor-meters` scene remains supported unchanged. A host that
knows a rigid survey transform can import a normal scene envelope with
`frame: "host-coordinates"` and this additional exact declaration:

```json
{
  "source_frame": "survey-grid",
  "target_frame": "local-map-North",
  "unit": "cm",
  "rotation": [[0, -1, 0], [1, 0, 0], [0, 0, 1]],
  "translation_m": [10, 20, 30]
}
```

Put that object under `coordinates`. Landmarks and trajectory positions use the
same declared source unit. Studio renders the target in meters:
`target = rotation × (unit_to_meters × source) + translation_m`.
Trajectory RMS is converted by the same unit factor; timestamps never change.
Supported source units are `m`, `cm`, and `mm`. The frames must be distinct
explicit identities, using letters, digits, `_`, `.`, `:`, or `-`.
Rows must be orthonormal and the determinant must be +1 to within the
established rotation acceptance tolerance of (10^{-6})
(see the core uncertainty rotation validation). The existing source and
output coordinate envelopes, file limit, landmark capacity and trajectory
capacity still apply. The viewer checks format and rigid-transform validity;
the host still supplies independently measured physical registration.

Generate a trajectory review using the unchanged original scene bytes and a
reference already expressed in the target frame:

```sh
python -m aerospatial_tools.trajectory_review scene.json independent.json --map-frame-id local-map-North
```

Studio links a review only when the SHA-256 of the imported file, its entire
ordered trajectory timestamp sequence, and (for a host scene) its target
frame agree. A foreign review can still be inspected without linking it.
The annotated download keeps the original coordinate declaration and raw
geometry; its changed bytes require a fresh review binding. Rejected imports
leave the active map, report link and playhead intact.

Run `audit-gate studio-host-coordinate-import` with Playwright and Chromium.
The browser gate checks exact metric coordinates, annotated export, exact-byte
and target-frame association, invalid units, reflection, scaling, malformed
translation, capacity and interrupted reads.
