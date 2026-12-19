# Backup TUM-VIE optical trajectory qualification

This optional corpus does not replace the original pinned EuRoC gate.
The [TUM-VIE publisher page](https://cvg.cit.tum.de/data/datasets/visual-inertial-event-dataset)
includes images, IMU and independent motion-capture pose files. All three
files for each run are pinned by SHA-256 in the adapter. The paper's
[temporal calibration section](https://cvai.cit.tum.de/_media/spezial/bib/klenk2021tumvie.pdf#page=6)
states that delivered optical poses are already corrected to the main
clock. Use the published timestamps as-is; never refit a time offset from
the estimate or arbitrarily reset each stream's origin.

| Recording | Exact stereo / inertial / optical coverage | Longest optical bracket |
|---|---:|---:|
| mocap-6dof | 390/390 | 8.334 ms |
| mocap-desk2 | 429/429 | 8.334 ms |

Use the publisher archive for the chosen recording. Use camera-calibrationB
and mocap-imu-calibrationB with mocap-6dof; use variant A of both files with
mocap-desk2.

```sh
OPENBLAS_NUM_THREADS=1 PYTHONPATH=. python Scripts/Validation/qualify-tumvie-sequence.py mocap-6dof /path/to/mocap-6dof-vi_gt_data.tar.gz /path/to/camera-calibrationB.json /path/to/mocap-imu-calibrationB.json
```

The adapter uses the published Kannala–Brandt intrinsics with calibrated
fisheye rectification, fixed sensor-to-camera transform and physical stereo
baseline. All original timed images, including the publisher's start-of-run
alternation between long and short exposure, remain in the frame frontier.
Only camera and inertial inputs are staged for the estimate. Once the
trajectory has been sealed, use the independently calibrated
`T_imu_marker` inverse to obtain the optical reference camera poses; raw
OptiTrack world coordinates already use an up axis. There is no extra tilt,
scale, trajectory fitting, or temporal correction. Scoring uses the
unchanged [public trajectory thresholds](thresholds.md).

Complete bracket coverage is an input property, not an estimated result.
Without actual full coverage and passing accuracy and rollback checks, the
command exits 1 and reports the measured failure. The raw data are not
redistributed in the repository.

In alternate-exposure conditions, cold-start geometry may use either of
the two previous measured stereo exposures as a metric anchor, within
120 ms (two cells at the published 20 Hz with bounded timestamp jitter).
Every bootstrap observation still needs its own validated PnP measurement.
The TUM-VIE adapter prefers windows up to the existing five-frame solver
cap, checking by calibrated stereo/temporal geometry that a nonfinal batch
endpoint can support the next exposure. It tries shorter windows if needed.
Every interior observation is solved and counted; there is no blind hold,
prediction-only pose, interpolation or reference supplied to the estimator.

Unified acceptance from the source checkout:

```sh
OPENBLAS_NUM_THREADS=1 audit-gate sequence-truth /path/to/mocap-desk2-vi_gt_data.tar.gz --capture mocap-desk2 --camera-calibration /path/to/camera-calibrationA.json --marker-calibration /path/to/mocap-calibrationA.json
```
