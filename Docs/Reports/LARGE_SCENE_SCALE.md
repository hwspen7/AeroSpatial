# Passive scene-scale acceptance

This gate measures actual offline catalog capacity, incremental observer writes,
durable two-session merge and reopen on both exact seeded geometry and geometry
from real RGB-D acquisition. It neither qualifies blind feature matching nor
certifies a site survey or physical-device performance.

Install the mapping extras, download the external corpus outside this source
tree, and run from the repository root:

```sh
python -m pip install '.[mapping]'
curl -fL 'https://github.com/isl-org/open3d_downloads/releases/download/20220201-data/DemoColoredICPPointClouds.zip' -o /tmp/redwood-apartment.zip
sha256sum /tmp/redwood-apartment.zip
# 010d20852749467cb83f9698663ae0774cdffc3758159646d2546a0295460245
audit-gate large-map --recorded-archive /tmp/redwood-apartment.zip
# Direct entry: python -m aerospatial_tools.Validation.audit_gate large-map --recorded-archive /tmp/redwood-apartment.zip
```

The file is pinned and verified again before decoding. Credit: [Open3D apartment
point-cloud samples](https://www.open3d.org/docs/0.15.1/tutorial/data/index.html),
from [Indoor LiDAR–RGBD](https://redwood-data.org/indoor_lidar_rgbd/), and Jaesik Park,
Qian-Yi Zhou, and Vladlen Koltun, *Colored Point Cloud Registration Revisited*
(ICCV, 2017). The [dataset license](https://redwood-data.org/indoor_lidar_rgbd/license.html)
permits attributed use. The data are not redistributed here. The living-room
ICP tutorial fixture is not a substitute: the Augmented ICL-NUIM living-room
corpus is rendered rather than physically recorded.

Both workloads run real foreground batches, confirmed descriptors, SQLite
transactions, bounded OpenCV matching, and a durable merge. The recorded
scenario uses 64,365 and 103,388 measured vertices from fragments 115 and 116.
An exact known coordinate change and shared fragment-115 subset supply the
reproducible merge oracle; fixture association labels are deliberately not
detector output. Separately reserve 64 independently acquired paired vertices
from the two source fragments outside the merge sets. Report the residual
of these near correspondences under the publisher's coarse identity
initialization, using the publisher tutorial's 20 mm neighbor radius; distinguish
the raw fragment populations, mutual pairs, radius-eligible pairs and 64
selected pairs. This selected residual is descriptive and does not decide the
acceptance result or qualify independent field registration. The merged-union error measures how faithfully the union keeps and
transforms the selected measured coordinates, not the physical instrument error.

At the boundaries require 16 sessions, 16,384 stored landmarks, 8,192 landmarks
in the merged output, 64 active search windows and 32,768 aggregate halo work.
Isolate the excess case for each limit, preserving byte-identical SQLite
catalogs on refusal, and verify source files, reopened union identity and
database integrity. The per-output merge cap rejection uses the same case one
below the exact output count; the separate full landmarks, sessions, windows
and halo tests exceed their limits without relying on one another. Fixed
workstation gates per fresh process: 512 MiB peak resident bytes and 10 seconds
for the actual merge, an engineering budget rather than a supported-device SLA;
coordinate preservation has a fixed 0.1 micrometer numerical tolerance.
Report wall time separately for incremental writes and open/revalidation. The
peak is the actual process high-water from the OS, including native allocations,
and not an allocation cap or a dashboard sample.
