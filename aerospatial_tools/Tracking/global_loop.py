"""Transactional reversible global metric poses and camera-local landmark observations."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import math
import numbers
import re
import sqlite3
from time import monotonic_ns

import numpy as np
from scipy.spatial.transform import Rotation

from aerospatial_tools.Mapping.loop_closure import LoopClosureValidator, MetricLoopEvidence
from aerospatial_tools.Mapping.pose_graph import PoseGraph, RelativeEdge

_ZERO = (0., 0., 0.)
_MAX_CLOCK = (1 << 63) - 1
_MAX_EDGES = 3000
_MAX_FEATURES = 5000
_SHA = re.compile(r'[a-f0-9]{64}')


@dataclass(frozen=True)
class LoopFrame:
    frame_id: str
    receipt_ns: int
    landmarks: dict[str, tuple[float, float, float]]


@dataclass(frozen=True)
class LoopVerification:
    first_image_sha256: str
    second_image_sha256: str
    association_sha256: str
    model: str
    fit_matches: int
    fit_inliers: int
    holdout_matches: int
    holdout_inliers: int
    reprojection_p95_px: float


@dataclass(frozen=True)
class LoopProof:
    edge: RelativeEdge
    calibration_id: str
    evidence_sha256: str
    source_id: str
    receipt_ns: int
    geometric_inliers: int
    geometric_inlier_ratio: float
    capture_time_uncertainty_ms: float
    verification: LoopVerification | None = None


def _integer(v):
    return type(v) is int and 0 <= v <= _MAX_CLOCK


def _id(v, maximum=64):
    return type(v) is str and 0 < len(v) <= maximum and v.isprintable()


def _finite(v):
    try:
        return isinstance(v, numbers.Real) and not isinstance(v, bool) and math.isfinite(v)
    except (OverflowError, TypeError, ValueError):
        return False


def _vec(v):
    if type(v) not in (tuple, list) or len(v) != 3 or not all(_finite(x) for x in v):
        raise ValueError('invalid vector')
    return tuple(map(float, v))


def _checked(values):
    if not np.isfinite(values).all():
        raise ValueError('nonfinite pose or map result')
    return tuple(map(float, values))


def _verification(review, inliers):
    if review is None:
        return None
    if (not isinstance(review, LoopVerification) or not _id(review.model)
            or not all(type(digest) is str and _SHA.fullmatch(digest) for digest in (
                review.first_image_sha256, review.second_image_sha256, review.association_sha256))
            or review.first_image_sha256 == review.second_image_sha256
            or not all(_integer(count) for count in (review.fit_matches, review.fit_inliers,
                                                     review.holdout_matches, review.holdout_inliers))
            or not (1 <= review.fit_inliers <= review.fit_matches
                    and 1 <= review.holdout_inliers <= review.holdout_matches)
            or review.fit_matches + review.holdout_matches > _MAX_FEATURES
            or review.fit_inliers + review.holdout_inliers < inliers
            or not _finite(review.reprojection_p95_px) or review.reprojection_p95_px < 0):
        raise ValueError('invalid bounded visual loop verification')
    return dict(asdict(review), reprojection_p95_px=float(review.reprojection_p95_px))


def _edge(e):
    if (not isinstance(e, RelativeEdge) or not _id(e.first) or not _id(e.second)
            or e.first == e.second or not _finite(e.translation_std_m)
            or not _finite(e.rotation_std_radians) or not 0 < e.translation_std_m <= 1000
            or not 0 < e.rotation_std_radians <= 10):
        raise ValueError('invalid relative edge')
    return RelativeEdge(e.first, e.second, _vec(e.translation_first_m), _vec(e.rotation_first_to_second),
                        float(e.translation_std_m), float(e.rotation_std_radians))


def _pose_after(pose, edge):
    r = Rotation.from_rotvec(pose[1])
    with np.errstate(invalid='ignore', over='ignore'):
        t = _checked(r.apply(edge.translation_first_m) + pose[0])
    return (t, _checked((r * Rotation.from_rotvec(edge.rotation_first_to_second)).as_rotvec()))


def _project(sums, landmarks, pose):
    if not landmarks:
        return
    r = Rotation.from_rotvec(pose[1])
    with np.errstate(invalid='ignore', over='ignore'):
        points = r.apply(list(landmarks.values())) + pose[0]
        for name, point in zip(landmarks, points):
            old, count = sums.get(name, (_ZERO, 0))
            sums[name] = (_checked(point + old), count+1)


def _deadline(deadline_ns):
    if deadline_ns is not None:
        if not _integer(deadline_ns):
            raise ValueError('invalid monotonic deadline')
        if monotonic_ns() >= deadline_ns:
            raise TimeoutError('loop map deadline exceeded')


def _json(state):
    return json.dumps(state, allow_nan=False, ensure_ascii=True, separators=(',', ':'))


def _sha(text):
    return sha256(text.encode('ascii')).hexdigest()


def _distance(a, b):
    """Return differences in the common first-camera metric frame."""
    with np.errstate(invalid='ignore', over='ignore'):
        delta = np.asarray(a.translation_first_m) - b.translation_first_m
    if not np.isfinite(delta).all():
        raise ValueError('nonfinite edge disagreement')
    translation = math.hypot(*delta)
    angle = (Rotation.from_rotvec(a.rotation_first_to_second).inv()
             * Rotation.from_rotvec(b.rotation_first_to_second)).magnitude()
    if not math.isfinite(translation) or not math.isfinite(angle):
        raise ValueError('nonfinite edge disagreement')
    return translation, float(angle)


class GlobalLoopMap:
    """Own one local metric map, with atomic trajectory, landmarks, and loop ledger.

    Frames and metric odometry arrive from an independently calibrated host.
    A proof must originate in a trusted geometric verifier, never a caller's
    appearance-only hypothesis. This backend enforces its evidence contract,
    durable identity, frame topology, and independent revocation policy.
    """
    def __init__(self, path, calibration_id, *, max_frames=1000, max_landmarks=20000,
                 durable_wal=False):
        if (not _id(calibration_id, 128) or type(max_frames) is not int or not 2 <= max_frames <= 1000
                or type(max_landmarks) is not int or not 1 <= max_landmarks <= 20000
                or type(durable_wal) is not bool):
            raise ValueError('invalid metric graph capacities or calibration')
        self.calibration_id = calibration_id
        self.max_frames, self.max_landmarks = max_frames, max_landmarks
        self.db = sqlite3.connect(path, timeout=0., isolation_level=None)
        try:
            if durable_wal:
                # The synchronous SDK publishes every pose. Avoid the rollback
                # journal's extra per-frame filesystem barriers while retaining
                # a FULL synchronous commit before acknowledging the frontier.
                # Fail closed if this storage cannot provide that contract.
                if self.db.execute('PRAGMA journal_mode=WAL').fetchone() != ('wal',):
                    raise sqlite3.OperationalError('loop map durable journal unavailable')
                self.db.execute('PRAGMA synchronous=FULL')
                if self.db.execute('PRAGMA synchronous').fetchone() != (2,):
                    raise sqlite3.OperationalError('loop map full synchronization unavailable')
            with self.db:
                self.db.execute('BEGIN IMMEDIATE')
                self.db.execute('CREATE TABLE IF NOT EXISTS loop_graph_state('
                                'id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT, digest TEXT)')
                empty = _json(dict(calibration=calibration_id, revision=0, epoch=0, frames=[],
                                   raw={}, trajectory={}, accumulators={}, observations=0,
                                   closures={}, latest_receipt=None))
                self.db.execute('INSERT OR IGNORE INTO loop_graph_state VALUES(1,?,?)', (empty, _sha(empty)))
                self._read()
        except BaseException:
            self.db.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        self.db.close()

    def _read(self):
        try:
            row = self.db.execute('SELECT payload,digest FROM loop_graph_state WHERE id=1').fetchone()
            if row is None or type(row[0]) is not str or _sha(row[0]) != row[1]:
                raise ValueError('checksum')
            s = json.loads(row[0])
        except (TypeError, ValueError, OverflowError) as error:
            raise ValueError('corrupt metric loop state') from error
        if s['calibration'] != self.calibration_id:
            raise ValueError('map calibration mismatch')
        if (len(s['frames']) > self.max_frames or s['observations'] > self.max_landmarks
                or len(s['closures']) + max(0, len(s['frames'])-1) > _MAX_EDGES):
            raise ValueError('existing metric loop map exceeds capacity')
        return s

    @staticmethod
    def _scene(s):
        return dict(revision=s['revision'], epoch=s['epoch'],
                    trajectory={k: (tuple(t), tuple(r)) for k, (t, r) in s['trajectory'].items()},
                    landmarks={k: _checked(np.asarray(xyz) / n)
                               for k, (xyz, n) in s['accumulators'].items()},
                    closures=s['closures'])

    def snapshot(self):
        return self._scene(self._read())

    def _write(self, change, epoch, expected_revision, deadline_ns, *, include_scene=True):
        _deadline(deadline_ns)
        if (not _integer(expected_revision) or (epoch is not None and not _integer(epoch))
                or type(include_scene) is not bool):
            raise ValueError('invalid graph epoch or revision')
        # Work against a single durable revision, but keep the writer lock
        # out of the nonlinear solve. An intervening writer wins cleanly.
        s = self._read()
        if expected_revision != s['revision'] or (epoch is not None and epoch != s['epoch']):
            raise ValueError('stale graph revision or disconnected source')
        if s['revision'] == _MAX_CLOCK:
            raise ValueError('graph revision capacity')
        change(s)
        s['revision'] += 1
        _deadline(deadline_ns)
        payload = _json(s)
        # Normalize the returned scene to precisely the persisted types.
        result = (self._scene(json.loads(payload)) if include_scene else
                  dict(revision=s["revision"], epoch=s["epoch"]))
        _deadline(deadline_ns)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            current = self._read()
            if current['revision'] != expected_revision:
                raise ValueError('stale graph revision')
            self.db.execute('UPDATE loop_graph_state SET payload=?,digest=? WHERE id=1',
                            (payload, _sha(payload)))
            _deadline(deadline_ns)
        return result

    def reconnect(self, new_epoch, *, expected_revision, deadline_ns=None):
        def change(s):
            if not _integer(new_epoch) or new_epoch <= s['epoch']:
                raise ValueError('new observation epoch required')
            s['epoch'] = new_epoch
        return self._write(change, None, expected_revision, deadline_ns)

    def append(self, frame, odometry=None, *, epoch, expected_revision, deadline_ns=None, include_scene=True):
        if not _integer(epoch):
            raise ValueError('invalid epoch')
        def change(s):
            if (not isinstance(frame, LoopFrame) or not _id(frame.frame_id) or not _integer(frame.receipt_ns)
                    or (s['latest_receipt'] is not None and frame.receipt_ns <= s['latest_receipt'])
                    or frame.frame_id in s['raw'] or type(frame.landmarks) is not dict):
                raise ValueError('invalid or stale loop frame')
            n = len(s['frames'])
            if (n >= self.max_frames or s['observations'] + len(frame.landmarks) > self.max_landmarks
                    or n + len(s['closures']) > _MAX_EDGES):
                raise ValueError('metric loop map resource capacity')
            local = {}
            for name, point in frame.landmarks.items():
                if not _id(name, 128):
                    raise ValueError('invalid landmark name')
                local[name] = _vec(point)
            if n:
                motion = _edge(odometry)
                previous = s['frames'][-1]['frame_id']
                if motion.first != previous or motion.second != frame.frame_id:
                    raise ValueError('odometry gap or inverted endpoints')
                raw = _pose_after(s['raw'][previous], motion)
                published = _pose_after(s['trajectory'][previous], motion)
            else:
                if odometry is not None:
                    raise ValueError('unexpected first odometry edge')
                motion, raw, published = None, (_ZERO, _ZERO), (_ZERO, _ZERO)
            s['frames'].append(dict(frame_id=frame.frame_id, receipt_ns=frame.receipt_ns,
                                    landmarks=local, odometry=None if motion is None else asdict(motion)))
            s['raw'][frame.frame_id] = raw
            s['trajectory'][frame.frame_id] = published
            _project(s['accumulators'], local, published)
            s['observations'] += len(local)
            s['latest_receipt'] = frame.receipt_ns
        return self._write(change, epoch, expected_revision, deadline_ns, include_scene=include_scene)

    def _check_proof(self, s, proof):
        if (not isinstance(proof, LoopProof) or proof.calibration_id != self.calibration_id
                or type(proof.evidence_sha256) is not str or not _SHA.fullmatch(proof.evidence_sha256)
                or not _id(proof.source_id, 128) or not _integer(proof.receipt_ns)
                or s['latest_receipt'] is None or proof.receipt_ns < s['latest_receipt']
                or not _integer(proof.geometric_inliers)
                or not _finite(proof.geometric_inlier_ratio) or not 0 <= proof.geometric_inlier_ratio <= 1
                or not _finite(proof.capture_time_uncertainty_ms) or proof.capture_time_uncertainty_ms < 0):
            raise ValueError('invalid or stale metric loop evidence')
        motion = _edge(proof.edge)
        indexes = {f['frame_id']: i for i, f in enumerate(s['frames'])}
        if motion.first not in indexes or motion.second not in indexes:
            raise ValueError('metric loop endpoint missing')
        probe = PoseGraph(maximum_nodes=2, maximum_edges=1)
        for name in (motion.first, motion.second):
            probe.add_pose(name, *s['raw'][name])
        measured = MetricLoopEvidence(
            motion.first, motion.second, indexes[motion.second]-indexes[motion.first],
            self.calibration_id, proof.geometric_inliers, float(proof.geometric_inlier_ratio),
            motion.translation_first_m, motion.rotation_first_to_second, motion.translation_std_m,
            motion.rotation_std_radians, float(proof.capture_time_uncertainty_ms))
        if not LoopClosureValidator().accept(measured, probe):
            raise ValueError('metric loop evidence failed geometric admission')
        known = set(s['closures'])
        known.update(value['contradiction']['evidence_sha256'] for value in s['closures'].values()
                     if value['contradiction'] is not None)
        if proof.evidence_sha256 in known:
            raise ValueError('replayed metric loop evidence')
        review = _verification(proof.verification, proof.geometric_inliers)
        evidence = asdict(proof)
        evidence['verification'] = review
        evidence.update(edge=asdict(motion), geometric_inlier_ratio=float(proof.geometric_inlier_ratio),
                        capture_time_uncertainty_ms=float(proof.capture_time_uncertainty_ms))
        return evidence

    @staticmethod
    def _solve(s, deadline_ns):
        _deadline(deadline_ns)
        active = [RelativeEdge(**r['proof']['edge']) for r in s['closures'].values() if r['active']]
        if active:
            graph = PoseGraph(maximum_nodes=1000, maximum_edges=_MAX_EDGES)
            for f in s['frames']:
                name = f['frame_id']
                graph.add_pose(name, *s['raw'][name])
                if f['odometry'] is not None:
                    graph.add_edge(RelativeEdge(**f['odometry']))
            for motion in active:
                graph.add_edge(motion)
            solution = graph.optimize()
            if not solution.success or not math.isfinite(solution.root_mean_square_normalized_residual):
                raise ValueError('global metric loop solve did not converge')
            poses = {name: (_checked(p), _checked(r)) for name, (p, r) in solution.poses.items()}
        else:
            poses = s['raw'].copy()
        _deadline(deadline_ns)
        sums = {}
        for f in s['frames']:
            _deadline(deadline_ns)
            _project(sums, f['landmarks'], poses[f['frame_id']])
        s['trajectory'], s['accumulators'] = poses, sums

    def accept(self, proof, *, epoch, expected_revision, deadline_ns=None, include_scene=True):
        if not _integer(epoch):
            raise ValueError('invalid epoch')
        def change(s):
            ledger = s['closures']
            if len(s['frames']) - 1 + len(ledger) >= _MAX_EDGES:
                raise ValueError('metric graph edge capacity')
            evidence = self._check_proof(s, proof)
            edge = evidence['edge']
            if any(row['active'] and edge['first'] == row['proof']['edge']['first']
                   and edge['second'] == row['proof']['edge']['second'] for row in ledger.values()):
                raise ValueError('duplicate active loop endpoint pair')
            ledger[proof.evidence_sha256] = dict(accepted=True, active=True, proof=evidence,
                                                accepted_revision=s['revision']+1, contradiction=None)
            s['latest_receipt'] = proof.receipt_ns
            self._solve(s, deadline_ns)
        return self._write(change, epoch, expected_revision, deadline_ns, include_scene=include_scene)

    def revoke(self, edge_id, contradiction, *, epoch, expected_revision, deadline_ns=None):
        if not _integer(epoch):
            raise ValueError('invalid epoch')
        def change(s):
            if type(edge_id) is not str or edge_id not in s['closures'] or not s['closures'][edge_id]['active']:
                raise ValueError('no active loop edge to revoke')
            row = s['closures'][edge_id]
            prior = row['proof']
            evidence = self._check_proof(s, contradiction)
            a, b = RelativeEdge(**prior['edge']), RelativeEdge(**evidence['edge'])
            if (evidence['receipt_ns'] <= prior['receipt_ns'] or evidence['source_id'] == prior['source_id']
                    or a.first != b.first or a.second != b.second
                    or b.translation_std_m > a.translation_std_m
                    or b.rotation_std_radians > a.rotation_std_radians):
                raise ValueError('contradiction is not newer independent geometry')
            t, angle = _distance(a, b)
            if (t <= 3 * math.hypot(a.translation_std_m, b.translation_std_m)
                    and angle <= 3 * math.hypot(a.rotation_std_radians, b.rotation_std_radians)):
                raise ValueError('insufficient geometric contradiction')
            row.update(active=False, contradiction=evidence, revoked_revision=s['revision']+1)
            s['latest_receipt'] = contradiction.receipt_ns
            self._solve(s, deadline_ns)
        return self._write(change, epoch, expected_revision, deadline_ns)
