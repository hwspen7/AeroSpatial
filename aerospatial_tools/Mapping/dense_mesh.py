"""Bounded multi-view RGB-D surface fusion. Supply poses after loop refinement."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from itertools import zip_longest
from pathlib import Path
import sqlite3

import numpy as np


def rigid(rotation, translation):
    r, t = (np.ascontiguousarray(a, dtype=np.float64) for a in (rotation, translation))
    if (r.shape != (3, 3) or t.shape != (3,) or not np.isfinite(t).all()
            or np.abs(t).max() > 1e6 or not np.isfinite(r).all()
            or not np.allclose(r.T @ r, np.eye(3), atol=1e-7, rtol=0)
            or np.linalg.det(r) <= 0):
        raise ValueError('proper rigid transform required')
    return r, t


def _accelerated(*args, **kwargs):
    try:
        from aerospatial_tools.cuda_geometry import transform
    except ImportError as exc:
        raise RuntimeError('install CUDA geometry dependencies') from exc
    return transform(*args, **kwargs)


def transform_points(points, rotation, translation, *, backend='cpu'):
    """Reusable batched XYZ transform, meters. No implicit backend substitution."""
    r, t = rigid(rotation, translation)
    p = np.ascontiguousarray(points, dtype=np.float64)
    if (backend not in ('cpu', 'cuda') or p.ndim != 2 or p.shape[1] != 3 or
            not 1 <= len(p) <= 1048576 or not np.isfinite(p).all() or np.abs(p).max() > 1e6):
        raise ValueError('invalid XYZ batch or backend')
    return p @ r.T + t if backend == 'cpu' else _accelerated(p, r, t)


def _projection_inputs(depth, intrinsics, rotation, translation, step):
    r, t = rigid(rotation, translation)
    k = np.ascontiguousarray(intrinsics, dtype=np.float64)
    if (type(step) is not int or not 1 <= step <= 64 or
            k.shape != (4,) or not np.isfinite(k).all() or min(k[:2]) < 1 or np.abs(k).max() > 1e6
            or not isinstance(depth, np.ndarray) or depth.dtype.kind != 'f' or depth.ndim != 2
            or min(depth.shape) < 2 or depth.size > 4096*2160):
        raise ValueError('invalid depth, intrinsics or step')
    sampled = depth[::step, ::step]
    if min(sampled.shape) < 2 or sampled.size > 1048576:
        raise ValueError('adjust sampling step for projected point budget')
    return np.ascontiguousarray(sampled, dtype=np.float64), k, r, t


def _project_prepared(z,k,r,t,step,backend):
    if backend == 'cuda':
        return _accelerated(None, r, t, depth=z, calibration=k, step=step)
    z = np.where((z >= .05) & (z <= 100.), z, np.nan)
    v, u = np.indices(z.shape)
    p = np.column_stack((((u*step-k[2])*z/k[0]).ravel(), ((v*step-k[3])*z/k[1]).ravel(), z.ravel()))
    return p @ r.T + t

def project(depth, intrinsics, rotation, translation, *, step=1, backend='cpu'):
    """Direct kernel for explicit backend and simulator parity checks."""
    if backend not in ('cpu','cuda'):
        raise ValueError('invalid projection backend')
    return _project_prepared(*_projection_inputs(depth,intrinsics,rotation,translation,step),step,backend)


@dataclass(frozen=True)
class Mesh:
    vertices: np.ndarray
    faces: np.ndarray
    hits: np.ndarray
    backend_frames: tuple[tuple[str,int], ...] = ()
    dispatch_reasons: tuple[tuple[str,int], ...] = ()
    maximum_sampled_cuda_used_bytes: int | None = None

    def save(self, path):
        with Path(path).open('x', encoding='ascii') as out:
            out.write('ply\nformat ascii 1.0\ncomment first-sensor-meters\n')
            out.write(f'element vertex {len(self.vertices)}\nproperty double x\nproperty double y\n')
            out.write(f'property double z\nproperty uint hits\nelement face {len(self.faces)}\n')
            out.write('property list uchar int vertex_indices\nend_header\n')
            for (x, y, z), n in zip(self.vertices, self.hits):
                out.write(f'{x:.12g} {y:.12g} {z:.12g} {n}\n')
            for a, b, c in self.faces:
                out.write(f'3 {a} {b} {c}\n')


def reconstruct(scene, frames, intrinsics, *, voxel_m=.025, max_jump_m=.12, step=2,
                backend='cpu', max_vertices=500000, max_faces=1000000,
                maximum_cuda_bytes=64*1024**2, maximum_cuda_observed_bytes=None):
    """Join every (nanosecond timestamp, depth) to the exact registered pose."""
    if (scene.get('schema') != 1 or scene.get('frame') != 'first-sensor-meters'
            or not 1 <= len(scene['trajectory']) <= 10000 or not .0001 <= voxel_m <= 1
            or not .001 <= max_jump_m <= 10 or type(max_vertices) is not int
            or type(max_faces) is not int or not 3 <= max_vertices <= 2000000
            or not 1 <= max_faces <= 4000000):
        raise ValueError('invalid scene or mesh budget')
    from aerospatial_tools.geometry_dispatch import dispatch_project
    voxels, sums, counts, faces = {}, [], [], {}
    backends, reasons = {}, {}
    cuda_used = None
    last, shape = 0, None
    for pose, frame in zip_longest(scene['trajectory'], frames):
        if pose is None or frame is None:
            raise ValueError('missing or extra depth frame')
        stamp, depth = frame
        if type(stamp) is not int or stamp <= last or str(stamp) != pose['time']:
            raise ValueError('depth and pose times disagree')
        last = stamp
        outcome = dispatch_project(depth,intrinsics,np.reshape(pose['rotation'],(3,3)),pose['xyz'],
                                   step=step,preference=backend,maximum_cuda_bytes=maximum_cuda_bytes,
                                   maximum_cuda_observed_bytes=maximum_cuda_observed_bytes)
        if outcome.cuda_observed_used_after_bytes is not None:
            cuda_used=max(cuda_used or 0,outcome.cuda_observed_used_before_bytes,outcome.cuda_observed_used_after_bytes)
        points=outcome.points
        backends[outcome.backend]=backends.get(outcome.backend,0)+1
        reasons[outcome.reason]=reasons.get(outcome.reason,0)+1
        if shape is not None and depth.shape != shape:
            raise ValueError('resolution changed without recalibration')
        shape = depth.shape
        z = depth[::step, ::step]
        valid = np.isfinite(points).all(axis=1)
        keys, inverse = np.unique(np.rint(points[valid]/voxel_m).astype(np.int64),
                                  axis=0, return_inverse=True)
        inverse = inverse.reshape(-1)
        local_sums = np.zeros((len(keys), 3))
        np.add.at(local_sums, inverse, points[valid])
        local_counts = np.bincount(inverse, minlength=len(keys))
        indices = np.empty(len(keys), dtype=np.int64)
        for i, key in enumerate(map(tuple, keys)):
            if key not in voxels:
                if len(voxels) >= max_vertices:
                    raise ValueError('vertex budget exceeded')
                voxels[key] = len(voxels)
                sums.append(np.zeros(3))
                counts.append(0)
            j = voxels[key]
            indices[i] = j
            sums[j] += local_sums[i]
            counts[j] += int(local_counts[i])
        grid = np.full(z.shape, -1, dtype=np.int64)
        grid.ravel()[valid] = indices[inverse]
        # Test every native pixel in a decimated cell, including its perimeter.
        covered = None
        if step > 1:
            cells = np.lib.stride_tricks.sliding_window_view(depth, (step+1, step+1))[::step, ::step]
            lo = cells.min(axis=(-1,-2)).ravel()
            hi = cells.max(axis=(-1,-2)).ravel()
            covered = (lo >= .05) & (hi <= 100) & (hi <= lo + max_jump_m)
        # Counterclockwise as seen from the camera. Do not bridge holes or depth jumps.
        for offsets in (((0, 0), (1, 0), (0, 1)), ((0, 1), (1, 0), (1, 1))):
            def corners(array):
                h, w = array.shape
                return np.stack([array[y:y+h-1, x:x+w-1] for y, x in offsets], axis=-1).reshape(-1, 3)
            triangles = corners(grid)
            use = (triangles >= 0).all(axis=1)
            if covered is not None:
                use &= covered
            triangles = triangles[use][np.ptp(corners(z)[use], axis=1) <= max_jump_m]
            for tri in map(tuple, triangles):
                key = tuple(sorted(tri))
                if key[0] < key[1] < key[2]:
                    faces.setdefault(key, tri)
                    if len(faces) > max_faces:
                        raise ValueError('face budget exceeded')
    if not faces:
        raise ValueError('no connected surface')
    hits = np.asarray(counts)
    vertices = np.asarray(sums)/hits[:, None]
    triangles = np.asarray(list(faces.values()))
    a, b, c = vertices[triangles].transpose(1, 0, 2)
    triangles = triangles[np.linalg.norm(np.cross(b-a, c-a), axis=1) > 1e-12]
    if not len(triangles):
        raise ValueError('degenerate surface')
    return Mesh(vertices,triangles,hits,tuple(sorted(backends.items())),tuple(sorted(reasons.items())),cuda_used)


def main():
    import json
    from aerospatial_tools.metric_slam import read_scene
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', type=Path)
    parser.add_argument('depth_directory', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--calibration', required=True)
    parser.add_argument('--intrinsics', type=float, nargs=4, required=True)
    parser.add_argument('--backend', choices=['cpu','auto','cuda'], default='cpu')
    parser.add_argument('--max-cuda-mib',type=int,default=64)
    parser.add_argument('--max-cuda-observed-mib',type=int,help='optional observed CUDA device occupancy budget')
    parser.add_argument('--backend-report',action='store_true',help='emit a JSON backend and mesh report')
    parser.add_argument('--step', type=int, default=2)
    parser.add_argument('--voxel', type=float, default=.025)
    parser.add_argument('--max-jump', type=float, default=.12)
    args = parser.parse_args()
    if not 1<=args.max_cuda_mib<=65536:
        parser.error('CUDA workspace limit must be between 1 and 65536 MiB')
    if args.max_cuda_observed_mib is not None and not 1<=args.max_cuda_observed_mib<=1048576:
        parser.error('CUDA observed residency budget must be between 1 and 1048576 MiB')
    observed=None if args.max_cuda_observed_mib is None else args.max_cuda_observed_mib*1024**2
    db = sqlite3.connect(args.database.resolve().as_uri() + '?mode=ro', uri=True)
    try:
        db.execute('BEGIN')
        if db.execute('SELECT calibration FROM metric_info WHERE id=1').fetchone() != (args.calibration,):
            raise ValueError('map calibration mismatch')
        scene = read_scene(db)
    finally:
        db.close()

    def frames():
        for pose in scene['trajectory']:
            stamp = int(pose['time'])
            path = args.depth_directory / f'{stamp}.npy'
            yield stamp, np.load(path, allow_pickle=False, mmap_mode='r')

    mesh = reconstruct(scene, frames(), args.intrinsics, step=args.step, backend=args.backend,
                       voxel_m=args.voxel,max_jump_m=args.max_jump,maximum_cuda_bytes=args.max_cuda_mib*1024**2,
                       maximum_cuda_observed_bytes=observed)
    mesh.save(args.output)
    if args.backend_report:
        report=dict(requested=args.backend,backend_frames=dict(mesh.backend_frames),
                    dispatch_reasons=dict(mesh.dispatch_reasons),
                    vertices=len(mesh.vertices),faces=len(mesh.faces))
        if observed is not None:
            report.update(cuda_observed_residency_limit_bytes=observed,
                          maximum_sampled_cuda_used_bytes=mesh.maximum_sampled_cuda_used_bytes)
        print(json.dumps(report,allow_nan=False))
    else:
        actual=mesh.backend_frames[0][0] if len(mesh.backend_frames)==1 else 'mixed'
        print(f'{actual} {len(mesh.vertices)} vertices {len(mesh.faces)} faces')


if __name__ == '__main__':
    main()
