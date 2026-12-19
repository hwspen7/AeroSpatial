"""Read pinned real Redwood apartment survey excerpts without extraction."""
from hashlib import sha256
from io import BytesIO
import os
import stat
from zipfile import ZipFile

import numpy as np
from scipy.spatial import cKDTree

ARCHIVE_SHA256 = "010d20852749467cb83f9698663ae0774cdffc3758159646d2546a0295460245"
ARCHIVE_SOURCE = ("https://github.com/isl-org/open3d_downloads/releases/download/"
                  "20220201-data/DemoColoredICPPointClouds.zip")
SCANS = ("frag_115.ply", "frag_116.ply")
PAIR_CAP_M = .020


def points(raw):
    header, separator, data = raw.partition(b"end_header\n")
    if not separator or len(header)>512 or not header.startswith(b"ply\nformat binary_little_endian 1.0\n"):
        raise ValueError("unexpected recorded PLY format")
    fields=header.splitlines()
    count=int(next(line.split()[-1] for line in fields if line.startswith(b"element vertex ")))
    expected=[b"property float "+k for k in (b"x",b"y",b"z",b"nx",b"ny",b"nz")]
    expected += [b"property uchar "+k for k in (b"red",b"green",b"blue")]
    if not 60_000<=count<=110_000 or len(data)<count*27 or fields[3:12]!=expected:
        raise ValueError("unexpected recorded PLY point layout")
    cloud=np.frombuffer(data,dtype=[("xyz","<f4",(3,)),("rest","V15")],count=count)["xyz"].astype(float)
    if not np.isfinite(cloud).all():
        raise ValueError("invalid recorded metric geometry")
    return cloud


def recorded_inputs(path, source_size, target_size, overlap):
    flags=os.O_RDONLY | getattr(os,"O_BINARY",0) | getattr(os,"O_NONBLOCK",0) | getattr(os,"O_NOFOLLOW",0)
    with os.fdopen(os.open(path,flags),"rb") as reader:
        info=os.fstat(reader.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=10_000_000:
            raise ValueError("recorded archive must be a bounded regular file")
        raw=reader.read(10_000_001)
    if sha256(raw).hexdigest()!=ARCHIVE_SHA256:
        raise ValueError(f"recorded archive SHA256 must equal {ARCHIVE_SHA256}")
    with ZipFile(BytesIO(raw)) as archive:
        a,b=(points(archive.read(name)) for name in SCANS)

    # Publisher-provided coarse common framing is identity; do not call that
    # independently surveyed registration. Reserve separate observed paired
    # records on its overlapping surface, using the published 20 mm radius.
    dist,ib=cKDTree(b).query(a,workers=1)
    _,ia=cKDTree(a).query(b,workers=1)
    mutual=ia[ib]==np.arange(len(a))
    near=np.flatnonzero(mutual & (dist<=PAIR_CAP_M))
    if len(near)<64:
        raise ValueError("insufficient repeat observed geometry in recorded archive")
    holds=near[np.linspace(0,len(near)-1,64,dtype=int)]
    def select(cloud, omit, count):
        remaining=np.flatnonzero(~np.isin(np.arange(len(cloud)),omit))
        return cloud[remaining[np.linspace(0,len(remaining)-1,count,dtype=int)]]

    # Use measured geometry from distinct fragments in both maps. A shared
    # segment of fragment 115 with fixture labels supplies exact map overlap.
    # Apply an a priori frame change so this tests nontrivial merge transforms
    # without treating the publisher's coarse framing as precise field truth.
    a_rows=select(a,holds,source_size)
    shared=np.linspace(0,len(a_rows)-1,overlap,dtype=int)
    rest=np.flatnonzero(~np.isin(np.arange(len(a_rows)),shared))
    a_rows=a_rows[np.r_[shared,rest]]
    b_rows=select(b,ib[holds],target_size-overlap)
    r=np.array([[0.,-1.,0.],[1.,0.,0.],[0.,0.,1.]])
    shift=np.array([3.,.1,.2])
    b_rows=np.vstack([a_rows[:overlap],b_rows])@r.T+shift
    details=dict(source_kind="recorded",source_url=ARCHIVE_SOURCE,archive_sha256=ARCHIVE_SHA256,
                 scan_names=list(SCANS),raw_vertices=[len(a),len(b)],assigned_associations=True,
                 benchmark_frame="deterministic fixture transform over recorded geometry",
                 measured_fragment_overlap=dict(selected_pairs=len(holds), mutual_pairs=int(mutual.sum()),
                                                eligible_pairs=len(near), search_radius_m=PAIR_CAP_M,
                                                max_residual_m=float(dist[holds].max()),
                                                rmse_m=float(np.sqrt(np.mean(dist[holds]**2)))))
    return a_rows,b_rows,r,shift,details
