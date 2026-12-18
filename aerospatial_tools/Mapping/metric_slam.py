"""Incremental landmark SLAM in the first sensor's metric frame.

Requires matched 3-D observations or aligned, undistorted RGB-D. This module
does not guess depth, global coordinates, or calibration from monocular RGB.
One writer per database. A transaction commits an entire registration or none.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import sqlite3

import numpy as np


@dataclass(frozen=True)
class Registration:
    timestamp_ns: int
    rotation: np.ndarray
    position: np.ndarray
    inliers: int
    rejected: int
    added: int
    rms_m: float


def _fit(local, world):
    a, b = local.mean(axis=0), world.mean(axis=0)
    u, singular, vt = np.linalg.svd((local-a).T @ (world-b))
    if singular[1] < max(1e-9, singular[0] * 1e-6):
        raise ValueError('collinear or coincident landmarks')
    sign = -1 if np.linalg.det(vt.T @ u.T) < 0 else 1
    rotation = vt.T @ np.diag([1, 1, sign]) @ u.T
    return rotation, b - rotation @ a


def _register(local, world, tolerance):
    # Repeatable minimal-set hypotheses, followed by two inlier-only refits.
    rng = np.random.default_rng(942)
    best = None
    for trial in range(65):
        subset = slice(None) if trial == 0 else rng.choice(len(local), 3, replace=False)
        try:
            r, t = _fit(local[subset], world[subset])
        except ValueError:
            continue
        error = np.linalg.norm(local @ r.T + t - world, axis=1)
        mask = error <= tolerance
        score = (int(mask.sum()), -float(error[mask].sum()))
        if best is None or score > best[0]:
            best = score, mask
        if mask.all():
            break
    minimum = max(4, math.ceil(0.6 * len(local)))
    if best is None or best[0][0] < minimum:
        raise ValueError('insufficient geometric consensus')
    mask = best[1]
    for _ in range(2):
        r, t = _fit(local[mask], world[mask])
        error = np.linalg.norm(local @ r.T + t - world, axis=1)
        mask = error <= tolerance
        if mask.sum() < minimum:
            raise ValueError('unstable registration')
    return r, t, mask, float(np.sqrt(np.mean(error[mask]**2)))


class MetricMap:
    def __init__(self, path, calibration, *, tolerance_m=.08, max_points=20000, max_frames=2000,
                 loop_interval=0):
        if (not isinstance(calibration, str) or not 1 <= len(calibration) <= 128 or
                type(max_points) is not int or not 4 <= max_points <= 100000 or
                type(max_frames) is not int or not 1 <= max_frames <= 10000 or
                type(loop_interval) is not int or not 0 <= loop_interval <= 1000 or
                (loop_interval and max_frames > 1000) or
                not .0001 <= tolerance_m <= 2):
            raise ValueError('invalid calibration or bounds')
        self.loop_interval = loop_interval
        self.last_refinement = None
        self.tolerance = tolerance_m
        self.max_points, self.max_frames = max_points, max_frames
        self.db = sqlite3.connect(path)
        try:
            with self.db:
                self.db.execute('CREATE TABLE IF NOT EXISTS metric_info(id INTEGER PRIMARY KEY, calibration TEXT)')
                self.db.execute('INSERT OR IGNORE INTO metric_info VALUES(1,?)', (calibration,))
                if self.db.execute('SELECT calibration FROM metric_info WHERE id=1').fetchone()[0] != calibration:
                    raise ValueError('calibration mismatch')
                self.db.execute('''CREATE TABLE IF NOT EXISTS metric_points(
                    id TEXT PRIMARY KEY, x REAL, y REAL, z REAL, hits INTEGER,
                    first_ns INTEGER, last_ns INTEGER, descriptor BLOB)''')
                self.db.execute('''CREATE TABLE IF NOT EXISTS metric_poses(
                    time_ns INTEGER PRIMARY KEY, x REAL, y REAL, z REAL, rotation BLOB,
                    inliers INTEGER, rejected INTEGER, added INTEGER, rms REAL)''')
                self.db.execute('''CREATE TABLE IF NOT EXISTS metric_tracks(
                    time_ns INTEGER, id TEXT, x REAL, y REAL, z REAL,
                    PRIMARY KEY(time_ns,id)) WITHOUT ROWID''')
        except Exception:
            self.db.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.db.close()

    def observe(self, time_ns, points, *, descriptors=None):
        """Stable point IDs with coordinates in the current sensor frame, meters."""
        if (type(time_ns) is not int or not 0 < time_ns < 2**63 or
                not isinstance(points, dict) or not 4 <= len(points) <= 2048 or
                any(type(k) is not str or not 1 <= len(k) <= 128 for k in points)):
            raise ValueError('invalid observation')
        ids = sorted(points)
        xyz = np.asarray([points[k] for k in ids], dtype=float)
        if xyz.shape != (len(ids), 3) or not np.isfinite(xyz).all() or np.abs(xyz).max() > 100000:
            raise ValueError('invalid metric coordinates')
        descriptors = {} if descriptors is None else descriptors
        if (not isinstance(descriptors, dict) or
                any(k not in points or type(v) is not bytes or len(v) != 32
                    for k, v in descriptors.items())):
            raise ValueError('invalid descriptors')
        refinement = None
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            count, last = self.db.execute('SELECT count(*),max(time_ns) FROM metric_poses').fetchone()
            if count >= self.max_frames or last is not None and time_ns <= last:
                raise ValueError('out of order or full trajectory')
            total = self.db.execute('SELECT count(*) FROM metric_points').fetchone()[0]
            known = {}
            for k in ids:
                row = self.db.execute('SELECT x,y,z,hits FROM metric_points WHERE id=?', (k,)).fetchone()
                if row is not None:
                    known[k] = row
            new = len(ids) - len(known)
            if total + new > self.max_points:
                raise ValueError('landmark capacity exceeded')
            if count:
                if len(known) < 4:
                    raise ValueError('tracking lost')
                local = np.asarray([points[k] for k in known], dtype=float)
                world = np.asarray([row[:3] for row in known.values()])
                r, t, mask, rms = _register(local, world, self.tolerance)
                accepted = {k for k, ok in zip(known, mask) if ok}
            else:
                _fit(xyz, xyz)  # reject degenerate first frame
                r, t, accepted, rms = np.eye(3), np.zeros(3), set(), 0.
            transformed = xyz @ r.T + t
            for k, p in zip(ids, transformed):
                if k not in known:
                    self.db.execute('INSERT INTO metric_points VALUES(?,?,?,?,1,?,?,?)',
                                    (k, *map(float, p), time_ns, time_ns, descriptors.get(k)))
                elif k in accepted:
                    previous = np.asarray(known[k][:3])
                    estimate = previous + (p - previous) / (known[k][3]+1)
                    self.db.execute('UPDATE metric_points SET x=?,y=?,z=?,hits=hits+1,last_ns=? WHERE id=?',
                                    (*map(float, estimate), time_ns, k))
            rejected = len(known) - len(accepted)
            self.db.execute('INSERT INTO metric_poses VALUES(?,?,?,?,?,?,?,?,?)',
                            (time_ns, *map(float, t), r.astype('<f8').tobytes(),
                             len(accepted), rejected, new, rms))
            self.db.executemany('INSERT INTO metric_tracks VALUES(?,?,?,?,?)',
                ((time_ns, k, *map(float, v)) for k, v in zip(ids, xyz)
                 if k not in known or k in accepted))
            if self.loop_interval and (count+1) % self.loop_interval == 0:
                from aerospatial_tools.map_refinement import refine
                refinement = refine(self.db, self.tolerance)
                if refinement:
                    x, y, z, blob = self.db.execute(
                        'SELECT x,y,z,rotation FROM metric_poses WHERE time_ns=?', (time_ns,)).fetchone()
                    r, t = np.frombuffer(blob, '<f8').reshape(3, 3).copy(), np.array([x, y, z])
        if refinement:
            self.last_refinement = refinement
        return Registration(time_ns, r, t, len(accepted), rejected, new, rms)

    def optimize(self):
        """Refine historical poses and landmarks together, or leave the map intact."""
        from aerospatial_tools.map_refinement import refine
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            result = refine(self.db, self.tolerance)
        self.last_refinement = result
        return result

    def rgbd(self, time_ns, gray, depth_m, intrinsics):
        """Associate ORB descriptors with stored points using mutual Hamming matches."""
        import cv2
        if (type(gray) is not np.ndarray or gray.ndim != 2 or gray.dtype != np.uint8 or
                not 1 <= gray.size <= 4096*2160 or type(depth_m) is not np.ndarray or
                depth_m.shape != gray.shape or depth_m.dtype.kind != 'f'):
            raise ValueError('aligned grayscale and metric depth required')
        fx, fy, cx, cy = intrinsics
        if not all(math.isfinite(x) for x in intrinsics) or min(fx, fy) <= 0:
            raise ValueError('invalid pinhole calibration')
        keys, features = cv2.ORB_create(nfeatures=768).detectAndCompute(gray, None)
        if features is None:
            raise ValueError('no descriptors')
        reference = self.db.execute('SELECT id,descriptor FROM metric_points WHERE descriptor IS NOT NULL '
                                    'ORDER BY hits DESC,last_ns DESC,id LIMIT 8192').fetchall()
        matches = {}
        if reference:
            train = np.frombuffer(b''.join(row[1] for row in reference), dtype=np.uint8).reshape(-1, 32)
            for match in cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True).match(features, train):
                if match.distance <= 40:
                    matches[match.queryIdx] = reference[match.trainIdx][0]
        points, descriptors = {}, {}
        for index, key in enumerate(keys):
            x, y = key.pt
            z = float(depth_m[round(y), round(x)])
            if not .05 <= z <= 100:
                continue
            name = matches.get(index, f'rgbd-{time_ns}-{index}')
            points[name] = ((x-cx)*z/fx, (y-cy)*z/fy, z)
            descriptors[name] = features[index].tobytes()
        return self.observe(time_ns, points, descriptors=descriptors)

    def scene(self):
        """Read a bounded snapshot. Timestamps are decimal strings for JavaScript."""
        return read_scene(self.db, self.max_points, self.max_frames)


def read_scene(db, max_points=100000, max_frames=10000):
    """Read from an open connection, including read-only SQLite snapshots."""
    points = [dict(id=k, xyz=[x, y, z], hits=n, first=str(first), last=str(last))
              for k, x, y, z, n, first, last in db.execute(
                  'SELECT id,x,y,z,hits,first_ns,last_ns FROM metric_points ORDER BY id LIMIT ?',
                  (max_points,))]
    trajectory = [dict(time=str(t), xyz=[x, y, z], rotation=np.frombuffer(r, '<f8').tolist(),
                       inliers=n, rejected=bad, added=added, rms=rms)
                  for t, x, y, z, r, n, bad, added, rms in db.execute(
                      'SELECT * FROM metric_poses ORDER BY time_ns LIMIT ?', (max_frames,))]
    return dict(schema=1, frame='first-sensor-meters', points=points, trajectory=trajectory)
