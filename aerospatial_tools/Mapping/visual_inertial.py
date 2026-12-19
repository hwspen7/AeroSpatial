"""Loosely coupled metric visual poses and native body-frame IMU propagation."""
from __future__ import annotations

import ctypes as c
from dataclasses import dataclass
from aerospatial_tools.native_abi import load_sdk
from threading import Lock

import numpy as np
from scipy.spatial.transform import Rotation
from aerospatial_tools.dense_mesh import rigid

D, U, P = c.c_double, c.c_uint64, c.c_void_p


class _Vec(c.Structure):
    _fields_ = [(k, D) for k in 'xyz']


class _Quat(c.Structure):
    _fields_ = [(k, D) for k in 'wxyz']


class _Pose(c.Structure):
    _fields_ = [('t', _Vec), ('r', _Quat)]


class _Noise(c.Structure):
    _fields_ = [(k, D) for k in ('accel', 'gyro', 'accel_walk', 'gyro_walk', 'max_step')]


class _State(c.Structure):
    _fields_ = [('p', _Vec), ('v', _Vec), ('q', _Quat), ('ba', _Vec), ('bg', _Vec),
                ('cov', D*225), ('time', D), ('initialized', c.c_int)]


class _Report(c.Structure):
    _fields_ = [(k, U) for k in ('predicted', 'corrected', 'time', 'outlier', 'invalid', 'resets')] + [
        ('nis', D), ('imu', U), ('camera', U), ('healthy', c.c_uint32)]


def _bind(library):
    sdk = load_sdk(library)
    signatures = {
        'create': (P, [D, _Pose, c.POINTER(D), _Noise]),
        'destroy': (None, [P]),
        'imu': (c.c_int, [P, U, D, _Vec, _Vec]),
        'clone': (P,[P]),
        'pose_timed': (c.c_int, [P, U, D, _Vec, _Quat, D, D, D]),
        'checkpoint': (c.c_int, [P, D, c.POINTER(_State)]),
        'snapshot': (c.c_int, [P, c.POINTER(_State), c.POINTER(_Report)])
    }
    for suffix, (result, arguments) in signatures.items():
        f = getattr(sdk, 'as_fusion_' + suffix)
        f.restype, f.argtypes = result, arguments
    return sdk


def _vector(value, size):
    a = np.asarray(value, dtype=float)
    if a.shape != (size,) or not np.isfinite(a).all():
        raise ValueError('invalid sensor vector')
    return a


def _transform(matrix):
    m = np.array(matrix, dtype=float, copy=True)
    if m.shape != (4, 4) or not np.array_equal(m[3], [0, 0, 0, 1]):
        raise ValueError('expected a 4x4 homogeneous transform')
    rigid(m[:3, :3], m[:3, 3])
    return m


@dataclass(frozen=True)
class Estimate:
    time_ns: int
    position_enu: tuple
    velocity_enu: tuple
    quaternion_wxyz: tuple
    covariance: np.ndarray
    predicted: int
    corrected: int
    outliers: int
    healthy: bool


class VisualInertial:
    """One metric map per filter. First camera and initial body pose are simultaneous.

    IMU times are mapped monotonic ns. The map's camera times plus camera_offset_ns
    must lie within retained IMU history. Start at rest. Position and attitude
    corrections are jointly committed after both innovation gates pass.
    """
    def __init__(self, library, mapping, *, calibration, enu_from_body, body_from_camera,
                 initial_std, noise, camera_offset_ns, position_std_m, maximum_nis,
                 rotation_std_rad=.1, maximum_time_error_ns=2_000_000):
        mapping.flush()
        if (not 0 < rotation_std_rad <= 3.15 or type(maximum_time_error_ns) is not int
                or not 0 <= maximum_time_error_ns <= 25_000_000):
            raise ValueError('invalid angular noise or time budget')
        self._time_limit = maximum_time_error_ns
        self._angular = rotation_std_rad
        first = mapping.db.execute('SELECT min(time_ns) FROM metric_poses').fetchone()[0]
        if (first is None or mapping.db.execute('SELECT calibration FROM metric_info WHERE id=1'
                ).fetchone() != (calibration,) or type(camera_offset_ns) is not int or
                not 0 < first + camera_offset_ns < 2**63 or not 0 < position_std_m <= 1000
                or not 0 < maximum_nis <= 1000):
            raise ValueError('missing anchor or invalid calibration')
        self._lock = Lock()
        self._map = mapping
        self._offset = camera_offset_ns
        self._origin = first + camera_offset_ns
        self._last_visual = first
        self._last_imu = self._origin
        self._imu = self._visual = 0
        self._std, self._gate = position_std_m, maximum_nis
        body = _transform(enu_from_body)
        camera = _transform(body_from_camera)
        self._enu_from_map = body @ camera
        self._model = camera
        x, y, z, w = Rotation.from_matrix(body[:3, :3]).as_quat()
        pose = _Pose(_Vec(*body[:3, 3]), _Quat(w, x, y, z))
        self._sdk = _bind(library)
        self._handle = self._sdk.as_fusion_create(
            0., pose, (D*5)(*_vector(initial_std, 5)), _Noise(*_vector(noise, 5)))
        if not self._handle:
            raise ValueError('invalid filter initialization')
        with mapping.db:
            mapping.db.execute("INSERT OR IGNORE INTO visual_review(time_ns,status) "
                               "SELECT time_ns,'candidate' FROM metric_poses")
            self._confirm(first, np.eye(4))

    def _confirm(self, stamp, pose):
        db = self._map.db
        r, t = pose[:3,:3], pose[:3,3]
        if not db.execute('SELECT 1 FROM metric_tracks WHERE time_ns=? LIMIT 1',(stamp,)).fetchone():
            raise ValueError('camera observations required for confirmation')
        prior = db.execute("SELECT status,x,y,z,rotation FROM visual_review WHERE time_ns=?", (stamp,)).fetchone()
        if prior[0] == 'confirmed':
            if (not np.allclose(t,prior[1:4],rtol=0,atol=1e-8) or
                    not np.allclose(r.ravel(),np.frombuffer(prior[4],'<f8'),rtol=0,atol=1e-8)):
                raise ValueError('conflicting replay requires an independent map')
            return
        if prior[0] != 'candidate':
            raise ValueError('rejected observations cannot be reintroduced')
        db.execute("UPDATE visual_review SET status='confirmed',x=?,y=?,z=?,rotation=? WHERE time_ns=?",
                   (*map(float,t),r.astype('<f8').tobytes(),stamp))
        for k,x,y,z,desc in db.execute(
                'SELECT t.id,t.x,t.y,t.z,m.descriptor FROM metric_tracks t '
                'LEFT JOIN track_features m USING(time_ns,id) '
                'WHERE t.time_ns=?',(stamp,)):
            point = r @ [x,y,z]+t
            db.execute('''INSERT INTO confirmed_points VALUES(?,?,?,?,1,?,?,?)
                ON CONFLICT(id) DO UPDATE SET
                x=x+(excluded.x-x)/(hits+1),y=y+(excluded.y-y)/(hits+1),z=z+(excluded.z-z)/(hits+1),
                hits=hits+1,last_ns=excluded.last_ns''',(k,*map(float,point),stamp,stamp,desc))

    def _check(self):
        if not self._handle:
            raise RuntimeError('filter closed')

    def imu(self, time_ns, specific_force, gyro):
        with self._lock:
            self._check()
            if type(time_ns) is not int or not self._last_imu < time_ns < 2**63:
                raise ValueError('invalid IMU time')
            status = self._sdk.as_fusion_imu(self._handle, self._imu+1, (time_ns-self._origin)*1e-9,
                                            _Vec(*_vector(specific_force, 3)), _Vec(*_vector(gyro, 3)))
            if status:
                raise ValueError('IMU gap requires reinitialization' if status == 4 else 'invalid IMU')
            self._imu += 1
            self._last_imu = time_ns

    def correct(self, camera_ns, *, body_from_camera=None, time_error_ns=0):
        """Use the registered camera pose at its measurement time. Reject double counting."""
        with self._lock:
            self._check()
            if (type(time_error_ns) is not int or not 0 <= time_error_ns <= self._time_limit):
                raise ValueError('time uncertainty exceeds budget')
            if (type(camera_ns) is not int or not self._last_visual < camera_ns < 2**63
                    or camera_ns + self._offset > self._last_imu):
                raise ValueError('invalid or duplicate camera time')
            row = self._map.db.execute('SELECT x,y,z,rotation,inliers,rms FROM metric_poses WHERE time_ns=?',
                                       (camera_ns,)).fetchone()
            if row is None or row[4] < 4 or not 0 <= row[5] <= self._map.tolerance:
                raise ValueError('unregistered or unreliable camera pose')
            pose = np.eye(4)
            pose[:3, :3] = np.frombuffer(row[3], '<f8').reshape(3, 3)
            pose[:3, 3] = row[:3]
            camera = self._model if body_from_camera is None else _transform(body_from_camera)
            body = self._enu_from_map @ _transform(pose) @ np.linalg.inv(camera)
            x,y,z,w = Rotation.from_matrix(body[:3,:3]).as_quat()
            time = (camera_ns+self._offset-self._origin)*1e-9
            trial = self._sdk.as_fusion_clone(self._handle)
            if not trial:
                raise MemoryError('cannot stage pose')
            try:
                status = self._sdk.as_fusion_pose_timed(trial, self._visual+1, time, _Vec(*body[:3,3]),
                    _Quat(w,x,y,z), max(self._std,row[5]), self._angular, self._gate)
                db = self._map.db
                if status not in (0,3):
                    raise ValueError('unavailable or inconsistent checkpoint')
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    if status == 3:
                        if not db.execute("UPDATE visual_review SET status='rejected' "
                                          "WHERE time_ns=? AND status='candidate'",(camera_ns,)).rowcount:
                            raise ValueError('conflicting replay')
                    else:
                        state = _State()
                        if not self._sdk.as_fusion_checkpoint(trial,time,c.byref(state)):
                            raise ValueError('missing corrected checkpoint')
                        corrected = np.eye(4)
                        corrected[:3,3] = [state.p.x,state.p.y,state.p.z]
                        q = state.q
                        corrected[:3,:3] = Rotation.from_quat([q.x,q.y,q.z,q.w]).as_matrix()
                        self._confirm(camera_ns,np.linalg.inv(self._enu_from_map) @ corrected @ camera)
                self._handle, trial = trial, self._handle
            finally:
                self._sdk.as_fusion_destroy(trial)
            if status:
                raise ValueError('visual outlier')
            self._last_visual = camera_ns
            self._visual += 1

    def snapshot(self):
        with self._lock:
            self._check()
            state, report = _State(), _Report()
            if not self._sdk.as_fusion_snapshot(self._handle, c.byref(state), c.byref(report)):
                raise RuntimeError('snapshot unavailable')
            return Estimate(self._last_imu, (state.p.x, state.p.y, state.p.z),
                            (state.v.x, state.v.y, state.v.z),
                            (state.q.w, state.q.x, state.q.y, state.q.z),
                            np.array(state.cov).reshape(15, 15), report.predicted,
                            report.corrected, report.outlier, bool(report.healthy))

    def close(self):
        with self._lock:
            if self._handle:
                self._sdk.as_fusion_destroy(self._handle)
                self._handle = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def __del__(self):
        if getattr(self, '_handle', None):
            self.close()
