# Studio independent reference calibration

Use a passive camera on a civilian test rig and a separate survey or optical
instrument. Keep raw coordinates and tracks private. Record independent
surveyed reference and map coordinates against separate markers; reserve holdout
markers before fitting. Use an independently measured clock relationship and
separate holdout timing observations. Do not align controls by copying or
fitting any part of the estimated or reference trajectory.

Generate a Studio report with the existing metric map export:

```sh
PYTHONPATH=. python -m aerospatial_tools.trajectory_review scene.json independent-reference.json \
  --registration calibration.json > review.json
```

Open the same scene and report in Studio. The linked sliders select only
poses of the digest-matching export. The first divergence remains visible
in the browser; surveyed alignment does not fit it away. The report records
the map/reference/calibration SHA-256 values and geometric and clock
holdout residuals. Its hardware attestation flag stays false.

The independent reference uses `metric: true`, `units: "m"`,
`role: "independent-reference"`, `producer_id`, `capture_id`,
`shared_frame_id`, `clock_id` and positive integer `clock_uncertainty_ns`.
Each trajectory row holds `time` (decimal-string clock nanoseconds) and
`xyz` (meters). There is no extrapolation outside calibration anchors.

Calibration fields:

- `schema: "aerospatial.independent-trajectory-registration/1"`,
  `fit_source: "surveyed-control-points"`, `units: "m"`,
  `map_sha256`, `reference_sha256`, `capture_id`,
  `reference_frame_id`, `target_frame_id`, `estimate_producer_id`
  and `survey_producer_id`. All three producers are distinct.
- `fit_controls`: at least four noncoplanar surveyed markers comprising
  `id`, `reference_xyz` and `map_xyz`. Each point and marker is globally
  distinct. Fit only a proper rigid transform, with no scale or reflection.
- `held_out_controls`: at least three separate, noncollinear surveyed
  controls with the same format. The maximum residual on fit and withheld
  markers must both be within 3 cm.
- `reference_clock`, `target_clock`, `target_clock_uncertainty_ns`,
  and integer `drift_bound_ppm` (0–500). `clock_anchors` has two ordered
  calibration points of `reference_ns`, `target_ns` (decimal strings),
  and `uncertainty_ns` (integer). `clock_holdout` has at least three
  independent ordered interior points with the same fields. Combined
  timing uncertainty plus matching skew cannot exceed 5 ms.

A reported error compares observations under the supplied independent
calibration. Date, device identities, or a passing numerical fit alone do not
prove the provenance of physical measurements. Nothing commands a device.
