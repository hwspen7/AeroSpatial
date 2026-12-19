"""Public capabilities and input contract for the camera pose SDK routes."""

from dataclasses import dataclass


@dataclass(frozen=True)
class _Mode:
    name: str
    camera: str
    imu: bool
    replay: str | None = None
    stream: str | None = None


_MODES = (
    _Mode('monocular','monocular',False,replay='relative-edges'),
    _Mode('monocular-imu','monocular',True),
    _Mode('stereo','stereo',False),
    _Mode('stereo-imu','stereo',True,replay='metric-trajectory',stream='metric-poses'),
    _Mode('depth','depth',False),
    _Mode('depth-imu','depth',True,replay='metric-trajectory',stream='metric-poses'),
)
_STEREO_FIELDS = frozenset(('right_luma','right_exposure_ns','right_uncertainty_ns','stereo_baseline_m'))
_IMU_FIELDS = frozenset(('imu','imu_ns'))
_ROUTES = ('replay','stream')


class SensorModeError(ValueError):
    """The requested camera pose mode is unknown, unsupported or contradicted by the input."""

    def __init__(self, code, detail):
        self.code=code
        super().__init__(f'{code}: {detail}')


def _route(output):
    return dict(supported=output is not None,output=output,
                position_unit='meters' if output in ('metric-trajectory','metric-poses') else None,
                python_extra='mapping' if output is not None else None)


def sensor_capabilities():
    """Return a fresh JSON-ready table; no optional geometry modules are loaded."""
    return dict(schema='aerospatial.camera-pose-capabilities/1',
                modes=[dict(name=m.name,camera=m.camera,imu=m.imu,
                            routes={r:_route(getattr(m,r)) for r in _ROUTES}) for m in _MODES])


def require_mode(name, route):
    """Return the declared output contract or raise a public, typed mode error."""
    if route not in _ROUTES:
        raise ValueError('unknown camera pose route')
    selected=next((m for m in _MODES if m.name==name),None) if type(name) is str else None
    if selected is None:
        raise SensorModeError('unknown-sensor-mode','query aerospatial sensor-modes')
    output=getattr(selected,route)
    if output is None:
        raise SensorModeError('unsupported-sensor-mode',f'{name} does not support the {route} route')
    return _route(output)


def infer_input_mode(fields, *, anchor_with_expected_imu=False):
    """Identify the combination from file members, not from a declared scale."""
    fields=set(fields)
    stereo=bool(_STEREO_FIELDS & fields)
    depth='depth_m' in fields
    if stereo and depth:
        raise SensorModeError('sensor-mode-input-mismatch','provide exactly one camera depth source')
    inertial=_IMU_FIELDS & fields
    if inertial and inertial!=_IMU_FIELDS:
        raise SensorModeError('sensor-mode-input-mismatch','IMU timestamps and samples must be supplied together')
    camera='stereo' if stereo else 'depth' if depth else 'monocular'
    return camera+('-imu' if inertial or anchor_with_expected_imu else '')


def match_mode(expected, actual):
    if expected!=actual:
        raise SensorModeError('sensor-mode-input-mismatch',f'expected {expected}; received {actual}')
