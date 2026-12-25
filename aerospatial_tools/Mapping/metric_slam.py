"""Incremental landmark SLAM in the first sensor's metric frame.

Requires matched 3-D observations or aligned, undistorted RGB-D. This module
does not guess depth, global coordinates, or calibration from monocular RGB.
One writer per database. A transaction commits an entire registration or none.
"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import multiprocessing
import __main__
from dataclasses import dataclass
import math
import sqlite3
from time import perf_counter_ns

import numpy as np

from aerospatial_tools.process_memory import budget_allocation, check_host_budgets, resident_memory_guard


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
    from aerospatial_tools.Mapping.native_mapping import register_rigid_3d_native
    native_reg = register_rigid_3d_native(local, world, tolerance)
    if native_reg is not None:
        return native_reg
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


# Reuse the relocalization input width and stay below portable SQLite bind
# limits. The caller supplies a stable order; IN does not promise row order.
def _ordered_landmark_rows(db, table, ids, columns):
    rows = {}
    for begin in range(0, len(ids), 256):
        keys = ids[begin:begin + 256]
        parameters = ','.join('?' for _ in keys)
        rows.update((row[0], row[1:]) for row in db.execute(
            f'SELECT id,{columns} FROM {table} WHERE id IN ({parameters})', keys))
    return {k: rows[k] for k in ids if k in rows}


def _deadline_stamp(deadline_ns):
    if deadline_ns is not None:
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ValueError("invalid metric observation deadline")
        if perf_counter_ns() >= deadline_ns:
            raise TimeoutError("metric observation deadline before commit")


class MetricMap:
    def __init__(self, path, calibration, *, tolerance_m=.08, max_points=20000, max_frames=2000,
                 loop_interval=0, max_rss_bytes=None, rss_scope='process',
                 resource_budget=None, resource_workspace_bytes=None, durable_wal=False):
        if (type(durable_wal) is not bool or not isinstance(calibration, str) or not 1 <= len(calibration) <= 128 or
                type(max_points) is not int or not 4 <= max_points <= 100000 or
                type(max_frames) is not int or not 1 <= max_frames <= 10000 or
                type(loop_interval) is not int or not 0 <= loop_interval <= 1000 or
                (loop_interval and max_frames > 1000) or
                not .0001 <= tolerance_m <= 2):
            raise ValueError('invalid calibration or bounds')
        self._rss = resident_memory_guard(max_rss_bytes,rss_scope)
        self._resources,self._workspace=resource_budget,resource_workspace_bytes
        budget_allocation(self._resources,'mapping',self._workspace)
        self._check_rss()
        self.loop_interval = loop_interval
        self._last_refinement = None
        # A spawned worker avoids competing for the foreground interpreter.
        # In-memory and embedded clients without importable main use a thread.
        self._process = (resource_budget is None and bool(loop_interval) and str(path) != ':memory:' and
                         not str(getattr(__main__, '__file__', None) or '<').startswith('<') and
                         hasattr(sqlite3.Connection, 'serialize'))
        self._executor = (ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context('spawn'))
                          if self._process else ThreadPoolExecutor(max_workers=1,thread_name_prefix='map-solver'))
        self._job = None
        self._dirty = False
        self.coalesced = 0
        self.discarded = 0
        self.refinement_failures = 0
        self.last_refinement_error = None
        self._unreported_refinement_error = None
        self.tolerance = tolerance_m
        self.max_points, self.max_frames = max_points, max_frames
        self.db = sqlite3.connect(path)
        try:
            if durable_wal:
                # Same ordered WAL and FULL acknowledgement as the durable
                # pose writer. The caller owns all SQLite companion files.
                if self.db.execute("PRAGMA journal_mode=WAL").fetchone() != ("wal",):
                    raise sqlite3.OperationalError("metric map durable journal unavailable")
                self.db.execute("PRAGMA synchronous=FULL")
                if self.db.execute("PRAGMA synchronous").fetchone() != (2,):
                    raise sqlite3.OperationalError("metric map full synchronization unavailable")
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
                _capacity(self.db, max_points, max_frames)
                self.db.execute("CREATE TABLE IF NOT EXISTS track_features(time_ns INTEGER,id TEXT,descriptor BLOB,"
                                "PRIMARY KEY(time_ns,id)) WITHOUT ROWID")
                self.db.execute("CREATE TABLE IF NOT EXISTS visual_review(time_ns INTEGER PRIMARY KEY, status TEXT, x REAL,y REAL,z REAL,rotation BLOB)")
                self.db.execute("CREATE TABLE IF NOT EXISTS confirmed_points AS SELECT * FROM metric_points WHERE 0")
                self.db.execute("CREATE UNIQUE INDEX IF NOT EXISTS confirmed_id ON confirmed_points(id)")
                self._check_rss()
        except Exception:
            self.db.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, exc_type, *_):
        try:
            if exc_type is None:
                self.flush()
        finally:
            self._executor.shutdown()
            lease=getattr(self,'_job_lease',None)
            if lease is not None:
                self._job_lease=None
                self._job=None
                lease.__exit__(None,None,None)
            self.db.close()

    def _check_rss(self):
        check_host_budgets(self._rss,self._resources)

    @property
    def reviewing(self):
        return bool(self.db.execute("SELECT 1 FROM visual_review LIMIT 1").fetchone())

    def observe(self, time_ns, points, *, descriptors=None):
        """Stable point IDs with coordinates in the current sensor frame, meters."""
        with budget_allocation(self._resources,'mapping registration',self._workspace):
            return self._observe(time_ns,points,descriptors=descriptors)

    def _observe(self,time_ns,points,*,descriptors=None,deadline_ns=None):
        _deadline_stamp(deadline_ns)
        self._check_rss()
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
        self._collect(wait=False)
        reviewing = self.reviewing
        reference = 'confirmed_points' if reviewing else 'metric_points'
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            count, last = self.db.execute('SELECT count(*),max(time_ns) FROM metric_poses').fetchone()
            if count >= self.max_frames or last is not None and time_ns <= last:
                raise ValueError('out of order or full trajectory')
            total = self.db.execute('SELECT count(*) FROM metric_points').fetchone()[0]
            known = _ordered_landmark_rows(self.db, reference, ids, 'x,y,z,hits')
            new = len(ids) - len(known)
            existing = set()
            if reviewing:
                existing = set(_ordered_landmark_rows(
                    self.db, 'metric_points', [k for k in ids if k not in known], 'hits'))
            if total + new - len(existing) > self.max_points:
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
                    if k in existing:
                        self.db.execute('UPDATE metric_points SET hits=hits+1,last_ns=? WHERE id=?', (time_ns,k))
                        continue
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
            self.db.executemany("INSERT INTO track_features VALUES(?,?,?)",
                                ((time_ns,k,d) for k,d in descriptors.items() if k not in known or k in accepted))
            if reviewing:
                self.db.execute("INSERT INTO visual_review(time_ns,status) VALUES(?,'candidate')", (time_ns,))
            self._check_rss()  # Still reversible, including pose, tracks and descriptors.
            _deadline_stamp(deadline_ns)
        if self.loop_interval and (count+1) % self.loop_interval == 0:
            self._schedule_safely()
        return Registration(time_ns, r, t, len(accepted), rejected, new, rms)

    def relocalize(self, time_ns, points, *, calibration):
        """Read-only pose recovery from known metric landmark correspondences.

        This is not descriptor search. The caller supplies independently
        associated landmark IDs and reviews the result before starting a segment.
        """
        if (type(time_ns) is not int or not 0 < time_ns < 2**63 or not isinstance(points, dict)
                or not 6 <= len(points) <= 256
                or any(type(k) is not str or not 1 <= len(k) <= 128 for k in points)
                or self.db.in_transaction):
            raise ValueError('invalid relocalization observation')
        order = sorted(points)
        xyz = np.asarray([points[k] for k in order], dtype=float)
        if xyz.shape != (len(order), 3) or not np.isfinite(xyz).all() or np.abs(xyz).max() > 100000:
            raise ValueError('invalid relocalization metric points')
        self.db.execute('BEGIN')
        try:
            if self.db.execute('SELECT calibration FROM metric_info WHERE id=1').fetchone()[0] != calibration:
                raise ValueError('relocalization calibration mismatch')
            table = 'confirmed_points' if self.reviewing else 'metric_points'
            placeholder = ','.join('?' for _ in order)
            reference = {k:(x,y,z) for k,x,y,z in self.db.execute(
                f'SELECT id,x,y,z FROM {table} WHERE id IN ({placeholder})',order)}
        finally:
            self.db.rollback()   # Release the read snapshot without changing it.
        matched = [i for i,k in enumerate(order) if k in reference]
        minimum = max(6,math.ceil(.70*len(order)))
        if len(matched) < minimum:
            raise ValueError('insufficient known relocalization landmarks')
        world = np.asarray([reference[order[i]] for i in matched])
        if not np.isfinite(world).all() or np.abs(world).max() > 1e7:
            raise ValueError('invalid stored relocalization geometry')
        rotation,position,mask,rms = _register(xyz[matched],world,self.tolerance)
        inliers = int(mask.sum())
        if inliers < minimum:
            raise ValueError('insufficient relocalization consensus')
        return Registration(time_ns,rotation,position,inliers,len(order)-inliers,0,rms)

    def relocalize_features(self, time_ns, points, descriptors, *, calibration, bounds=None):
        """Recover a read-only metric pose from descriptor-bearing local 3D points.

        In reviewed maps only independently confirmed observations are eligible.
        A host may narrow the search using externally trusted world-frame bounds;
        omitting bounds considers the whole map or refuses an over-capacity set.
        This function never writes map data or changes the live tracker.
        """
        from aerospatial_tools.landmark_search import recover_features
        return recover_features(self.db,time_ns,points,descriptors,calibration=calibration,
                                bounds=bounds,tolerance=self.tolerance)

    def relocalize_rgbd(self, time_ns, gray, depth_m, intrinsics, *, calibration, bounds=None):
        """Recover a read-only pose from a calibrated aligned grayscale/depth pair."""
        from aerospatial_tools.landmark_search import rgbd_features
        points, descriptors=rgbd_features(gray,depth_m,intrinsics)
        return self.relocalize_features(time_ns,points,descriptors,calibration=calibration,bounds=bounds)

    def _version(self):
        return self.db.total_changes, self.db.execute('PRAGMA data_version').fetchone()[0]

    def _record_refinement_error(self, exc):
        self.refinement_failures += 1
        self.last_refinement_error = f'{type(exc).__name__}: {exc}'[:240]
        category = type(exc) if isinstance(exc, sqlite3.Error) else ValueError
        self._unreported_refinement_error = category, self.last_refinement_error

    def _schedule_safely(self):
        try:
            self._schedule()
        except Exception as exc:
            # This is not an observation failure: the foreground transaction
            # has already committed. Do not send its producer a false NACK.
            self._record_refinement_error(exc)

    def _schedule(self):
        if self._job:
            self.coalesced += 1
            self._dirty = True
            return
        if self.db.in_transaction:
            raise ValueError('cannot snapshot uncommitted map')
        self._check_rss()
        version = self._version()
        rss_options = {} if self._rss is None else {'max_rss_bytes':self._rss.limit_bytes}
        if self._rss is not None and self._rss.scope=='process-peak':
            rss_options['rss_scope']='process-peak'
        lease=budget_allocation(self._resources,'mapping optimization',self._workspace)
        lease.__enter__()
        snapshot=None
        try:
            snapshot = sqlite3.connect(':memory:', check_same_thread=False)
            self.db.backup(snapshot)
            if self._process:
                data = snapshot.serialize()
                # A self-contained backup has no external WAL pages.
                if data[18:20] == b'\x02\x02':
                    data = data[:18]+b'\x01\x01'+data[20:]
                snapshot.close()
                self._check_rss()
                self._job = version, self._executor.submit(_solve_image, data, self.tolerance, **rss_options)
            else:
                self._check_rss()
                if self._resources is not None:
                    rss_options['resource_budget']=self._resources
                self._job = version, self._executor.submit(_solve, snapshot, self.tolerance, **rss_options)
            if self._resources is not None:
                # Keep the workspace charged until publication or abandonment,
                # including the allocation held by the completed future.
                self._job_lease=lease
            else:
                lease.__exit__(None,None,None)
        except BaseException:
            if snapshot is not None:
                snapshot.close()
            lease.__exit__(None,None,None)
            raise

    def _collect(self, wait):
        if not self._job:
            return
        version, job = self._job
        if not wait and not job.done():
            return
        self._job = None
        lease=getattr(self,'_job_lease',None)
        self._job_lease=None
        dirty, self._dirty = self._dirty, False
        try:
            result, poses, points = job.result()
            self._check_rss()
            with self.db:
                self.db.execute('BEGIN IMMEDIATE')
                if version != self._version():
                    self.discarded += 1
                    dirty = True
                elif result:
                    self.db.executemany('UPDATE metric_poses SET x=?,y=?,z=?,rotation=? WHERE time_ns=?',poses)
                    self.db.executemany('UPDATE metric_points SET x=?,y=?,z=? WHERE id=?',points)
                    self._check_rss()
        except Exception as exc:
            self._record_refinement_error(exc)
            return
        finally:
            if lease is not None:
                lease.__exit__(None,None,None)
        if dirty:
            self._schedule_safely()
        else:
            self._last_refinement = result

    def flush(self):
        """Drain the worker; explicitly report background failure once."""
        while self._job:
            self._collect(wait=True)
        if self._unreported_refinement_error is not None:
            (category, message), self._unreported_refinement_error = self._unreported_refinement_error, None
            raise category('map refinement failed: ' + message)
        return self._last_refinement

    @property
    def last_refinement(self):
        return self.flush()

    def optimize(self):
        self.flush()
        self._schedule_safely()
        return self.flush()

    def rgbd(self, time_ns, gray, depth_m, intrinsics, *, deadline_ns=None):
        """Associate ORB descriptors with stored points using mutual Hamming matches."""
        with budget_allocation(self._resources,'mapping feature extraction',self._workspace):
            return self._rgbd(time_ns,gray,depth_m,intrinsics,deadline_ns=deadline_ns)

    def _rgbd(self,time_ns,gray,depth_m,intrinsics,*,deadline_ns=None):
        _deadline_stamp(deadline_ns)
        self._check_rss()
        import cv2
        from aerospatial_tools.landmark_search import rgbd_features
        xyz, features=rgbd_features(gray,depth_m,intrinsics)
        table = 'confirmed_points' if self.reviewing else 'metric_points'
        reference = self.db.execute("SELECT id,CASE WHEN typeof(descriptor)='blob' AND length(descriptor)=32 "
                                    f"THEN descriptor END FROM {table} WHERE descriptor IS NOT NULL "
                                    'ORDER BY hits DESC,last_ns DESC,id LIMIT 8192').fetchall()
        if any(row[1] is None for row in reference):
            raise ValueError('invalid stored tracking descriptor')
        matches = {}
        if reference:
            train = np.frombuffer(b''.join(row[1] for row in reference), dtype=np.uint8).reshape(-1, 32)
            for match in cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True).match(features, train):
                if match.distance <= 40:
                    matches[match.queryIdx] = reference[match.trainIdx][0]
        points, descriptors = {}, {}
        for index, point in enumerate(xyz):
            name = matches.get(index, f'rgbd-{time_ns}-{index}')
            points[name] = point
            descriptors[name] = features[index].tobytes()
        return self._observe(time_ns, points, descriptors=descriptors, deadline_ns=deadline_ns)

    def scene(self):
        """Read a bounded snapshot. Timestamps are decimal strings for JavaScript."""
        return read_scene(self.db, self.max_points, self.max_frames)


def _solve_image(data, tolerance, *, max_rss_bytes=None, rss_scope='process'):
    guard=resident_memory_guard(max_rss_bytes,rss_scope)
    if guard is not None:
        guard.check()
    db = sqlite3.connect(':memory:')
    try:
        db.deserialize(data)
    except BaseException:
        db.close()
        raise
    return _solve(db,tolerance,max_rss_bytes=max_rss_bytes,rss_scope=rss_scope)


def _solve(db, tolerance, *, max_rss_bytes=None, rss_scope='process', resource_budget=None):
    try:
        guard=resident_memory_guard(max_rss_bytes,rss_scope)
        check_host_budgets(guard,resource_budget)
        from aerospatial_tools.map_refinement import refine
        result = refine(db,tolerance)
        if result is None:
            check_host_budgets(guard,resource_budget)
            return None, (), ()
        poses=db.execute('SELECT x,y,z,rotation,time_ns FROM metric_poses').fetchall()
        points=db.execute('SELECT x,y,z,id FROM metric_points').fetchall()
        check_host_budgets(guard,resource_budget)
        return result,poses,points
    finally:
        db.close()


def _capacity(db, points, frames):
    if (db.execute('SELECT count(*) FROM metric_points').fetchone()[0] > points or
            db.execute('SELECT count(*) FROM metric_poses').fetchone()[0] > frames):
        raise ValueError('existing map exceeds requested capacity')


def read_scene(db, max_points=100000, max_frames=10000, *, visual_only=False):
    """Read from an open connection, including read-only SQLite snapshots."""
    _capacity(db, max_points, max_frames)
    confirmed = (not visual_only and db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='visual_review'").fetchone()
        and db.execute('SELECT 1 FROM visual_review LIMIT 1').fetchone())
    table = 'confirmed_points' if confirmed else 'metric_points'
    query = ("SELECT v.time_ns,v.x,v.y,v.z,v.rotation,p.inliers,p.rejected,p.added,p.rms "
             "FROM visual_review v JOIN metric_poses p USING(time_ns) WHERE v.status='confirmed'"
             if confirmed else "SELECT * FROM metric_poses")
    points = [dict(id=k, xyz=[x, y, z], hits=n, first=str(first), last=str(last))
              for k, x, y, z, n, first, last in db.execute(
                  f'SELECT id,x,y,z,hits,first_ns,last_ns FROM {table} ORDER BY id LIMIT ?',
                  (max_points,))]
    trajectory = [dict(time=str(t), xyz=[x, y, z], rotation=np.frombuffer(r, '<f8').tolist(),
                       inliers=n, rejected=bad, added=added, rms=rms)
                  for t, x, y, z, r, n, bad, added, rms in db.execute(
                      query+' ORDER BY time_ns LIMIT ?', (max_frames,))]
    return dict(schema=1, product='fusion-confirmed' if confirmed else 'independent-visual', frame='first-sensor-meters', points=points, trajectory=trajectory)
