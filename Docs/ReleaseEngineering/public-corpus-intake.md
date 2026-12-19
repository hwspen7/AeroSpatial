# Public stereo/IMU corpus intake

Full-trajectory qualification requires an independent six-degree-of-freedom
reference that brackets every camera exposure. Before scoring any trajectory,
verify exact upstream archive bytes, check both complete camera streams
against their image manifests, and validate finite reference poses and unit
quaternions. An exact optical pose counts directly; an interpolated pose needs
two independent samples no more than 20 ms apart. No extrapolated, filled,
trimmed, onboard-IMU-derived or inferred observations count. Passing this
preflight would only qualify the input, not the engine or its estimated
trajectory. It does not replace the [pinned trajectory qualification](public-sequence-truth.md).

The official [TUM VI paper](https://cvg.cit.tum.de/_media/spezial/bib/schubert2018vidataset.pdf#page=6)
identifies the room captures as recorded inside the independent optical
motion-capture space. That description alone does not imply a valid
20 ms bracket for every frame. Timestamp inventory from the publisher's
[TUM VI calibrated exports](https://cdn2.vision.in.tum.de/tumvi/exported/euroc/512_16/):
the camera streams agree, but every room recording has uncovered exposures.

| Recording | Stereo exposures | Valid reference brackets | Missing first / last | Oversized interior |
|---|---:|---:|---:|---:|
| room1 | 2821 | 2756 | 0 / 0 | 65 |
| room2 | 2882 | 2573 | 0 / 1 | 308 |
| room3 | 2821 | 2525 | 0 / 0 | 296 |
| room4 | 2228 | 2172 | 1 / 0 | 55 |
| room5 | 2847 | 2829 | 1 / 0 | 17 |
| room6 | 2636 | 2540 | 19 / 0 | 77 |

Rooms other than room6 were assessed from bounded original TAR ranges
containing the official camera timestamps and independent reference tables;
those partial reads are not claims to have pinned or validated every image.
For room6 the **entire** 1,598,576,640-byte publisher TAR was independently
hashed before qualification. Its exact digest is
`3183e404e1d24bb8cea29ab6e4e69a69a5f88a68dac6c2ab7f67b6ac86d62827`.
Run the extraction-free preflight from the repository root:

```sh
python Scripts/Validation/check-public-stereo-corpus.py /path/to/dataset-room6_512_16.tar
```

The entire archive confirmed 2,636 matching stereo exposures and IMU
brackets, 15,244 valid independent six-degree poses, and identical pose
rows in the two publisher optical-pose exports. The first camera exposure
was `1520621014586874379` ns; the first delivered optical pose was
`1520621015527175707` ns. The final camera exposure
`1520621146341014958` ns was bracketed. The command exits 1 because
only 2,540 exposures are independently bracketed. It never launches an
estimator or reports trajectory accuracy. No dataset content is distributed
by this repository.
