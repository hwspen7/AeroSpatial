# Cold-start trajectory accuracy against public reference

Open the [ETH Research Collection record](https://doi.org/10.3929/ethz-b-000690084).
From its original `vicon_room1.zip`, extract **only**
`vicon_room1/V1_01_easy/V1_01_easy.zip` without rewriting the nested archive.
The nested file is 1,149,702,102 bytes. Its ZIP CRC is `1abe6a0d`, and
its SHA-256 is
`a920fe5b5e69a6ad19b32f1cfaf90ac2f59d45dfd1ca18cc9722e07684ba45fa`.
The qualifier pins its bytes and does not fetch or redistribute the dataset.

```sh
python -m pip install '.[mapping]' 'PyYAML>=6'
OPENBLAS_NUM_THREADS=1 PYTHONPATH=. python -m aerospatial_tools.Validation.audit_gate sequence-truth /path/to/V1_01_easy.zip
```

The input is the complete sequence, not a known good window. A 400 ms
stationary-start IMU observation fixes roll/pitch and initializes gyro bias;
zero velocity and local translation follow the stationary condition.
When stationary startup is rejected, a separate moving-start path derives
metric poses between adjacent stereo views during the first 1.5 seconds.
It uses calibrated disparities plus inlier-checked camera reprojection,
then fits initial velocity and gravity against double-integrated,
orientation-corrected accelerometer readings. Interleaved visual rows are
held out from the linear fit. The algorithm refuses unobservable,
non-metric or inconsistent fits rather than assuming zero motion.
Neither the estimator nor the tracking-loss probe reads independent reference
samples. Only after sealing the estimated timestamps and poses by digest
does the script open and read the independent trajectory. It fixes the
unobservable translation and yaw gauges at the first paired pose during
scoring; it does not fit the rest of the trajectory, align tilt, fit scale,
or revise estimates.

The [acceptance thresholds](thresholds.md) require every source camera frame
to have an estimate and independent reference coverage. The gate reports
separate position, attitude, and one-second relative translation/rotation
drift checks, as well as exact frame counts and a blank-image loss/retry
check. Grouped tracking failures may be retried per exposure against the
unchanged anchor. The gate does not synthesize missing poses, and a lost
frame or missing reference blocks a pass, even with good scored errors
elsewhere. Recorded inputs are offline evidence, not sensor hardware
acceptance.

## Complete independent optical qualification

The same ETH deposit contains
`vicon_room1/V1_02_medium/V1_02_medium.zip`. The nested archive is
668,079,368 bytes; its ZIP CRC-32 is `369b3afd` and SHA-256 is
`0cf5d44baf7aac5d6d705dfb6c5abdd097139bc95aa252dc0c00c66d479ebfc2`.
The publisher permits non-commercial use; this repository does not
redistribute the recording or reference. With the downloaded
`vicon_room1.zip`, extract and validate the unmodified inner archive:

```sh
unzip -p vicon_room1.zip vicon_room1/V1_02_medium/V1_02_medium.zip > V1_02_medium.zip
echo '0cf5d44baf7aac5d6d705dfb6c5abdd097139bc95aa252dc0c00c66d479ebfc2  V1_02_medium.zip' | sha256sum -c -
OPENBLAS_NUM_THREADS=1 audit-gate sequence-truth V1_02_medium.zip
```

The metric pose frontier is all 1,710 original left exposures and their
exact stereo counterparts. The sole right-only exposure is reported and
provides no pose. The reference is the publisher's raw optical Vicon
measurement, transformed by the published marker-to-body and camera
calibrations, not the alternate IMU-derived state trajectory. The Easy
command remains supported and retains its original strict coverage check.
The independent result for one recording cannot waive another recording's
missing reference or admit unsupported exposures.
