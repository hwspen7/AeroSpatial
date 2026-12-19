"""WGS 84 site frames and independently checked metric map ties."""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations, islice
import math
from numbers import Real
import re

from aerospatial_tools.frames import A, E2, ecef

_MINOR_RADIUS_M = A * math.sqrt(1 - E2)
_MAX_HEIGHT_M = 10_000_000
_MIN_HEIGHT_M = -_MINOR_RADIUS_M / 2
_COORDINATE_BOUND_M = 2 * (A + _MAX_HEIGHT_M)
_SITE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,63}\Z")
_MAX_CONTROLS = 256
_MIN_SPREAD_M = .06
_SURVEY_ERROR_LIMIT_M = .02


def _number(value):
    try:
        return isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(value)
    except OverflowError:
        return False


def _identity(value):
    if not isinstance(value, str) or _SITE_ID.fullmatch(value) is None:
        raise ValueError("invalid explicit coordinate frame or control identity")
    return value


def _angles(latitude_deg, longitude_deg):
    if (not _number(latitude_deg) or not -90 <= latitude_deg <= 90
            or not _number(longitude_deg) or not -180 <= longitude_deg <= 180):
        raise ValueError("invalid WGS 84 latitude or longitude")
    return math.radians(latitude_deg), math.radians(longitude_deg)


def _xyz(values):
    try:
        if isinstance(values, (str, bytes, dict)) or len(values) != 3:
            raise ValueError("invalid metric coordinate")
        coordinates = tuple(islice(values, 4))
    except TypeError as error:
        raise ValueError("invalid metric coordinate") from error
    if len(coordinates) != 3 or not all(_number(x) and abs(x) <= _COORDINATE_BOUND_M for x in coordinates):
        raise ValueError("invalid or out-of-range metric coordinate")
    return tuple(map(float, coordinates))


def _dot(a, b):
    return math.fsum(x * y for x, y in zip(a, b))


@dataclass(frozen=True)
class GeodeticPoint:
    """WGS 84 latitude and longitude, with an explicitly typed vertical measurement.

    The default vertical type names WGS 84 ellipsoidal height, not sea level.
    An orthometric observation must supply its vertical reference and signed
    point-specific geoid undulation, h = H + N.
    """

    latitude_deg: float
    longitude_deg: float
    height_m: float
    vertical_datum: str = "ellipsoid"
    vertical_reference: str | None = None
    geoid_undulation_m: float | None = None
    horizontal_datum: str = "WGS84"

    def __post_init__(self):
        if self.horizontal_datum != "WGS84":
            raise ValueError("unsupported horizontal datum; supply WGS 84")
        _angles(self.latitude_deg, self.longitude_deg)
        if not _number(self.height_m) or abs(self.height_m) > _MAX_HEIGHT_M:
            raise ValueError("invalid reported height")
        if self.vertical_datum == "ellipsoid":
            if self.vertical_reference is not None or self.geoid_undulation_m is not None:
                raise ValueError("ellipsoidal heights do not use a geoid correction")
        elif self.vertical_datum == "orthometric":
            if (not isinstance(self.vertical_reference, str)
                    or not 1 <= len(self.vertical_reference) <= 64
                    or self.vertical_reference.strip() != self.vertical_reference
                    or not self.vertical_reference.isprintable()
                    or not _number(self.geoid_undulation_m)
                    or abs(self.geoid_undulation_m) > _MAX_HEIGHT_M):
                raise ValueError("orthometric height needs a named datum and observed geoid undulation")
        else:
            raise ValueError("unsupported vertical datum")
        if not _MIN_HEIGHT_M <= self.ellipsoidal_height_m <= _MAX_HEIGHT_M:
            raise ValueError("ellipsoidal height outside the reversible geodetic domain")

    @property
    def ellipsoidal_height_m(self):
        correction = 0.0 if self.geoid_undulation_m is None else self.geoid_undulation_m
        return float(self.height_m) + float(correction)


@dataclass(frozen=True)
class LocalSite:
    """A named, fixed right-handed ENU frame, anchored on WGS 84."""

    origin: GeodeticPoint
    frame_id: str
    _origin_ecef: tuple = field(init=False, repr=False)
    _basis: tuple = field(init=False, repr=False)

    def __post_init__(self):
        _identity(self.frame_id)
        if not isinstance(self.origin, GeodeticPoint):
            raise ValueError("explicit geodetic origin is required")
        phi, lam = _angles(self.origin.latitude_deg, self.origin.longitude_deg)
        s, c, a, b = math.sin(phi), math.cos(phi), math.sin(lam), math.cos(lam)
        object.__setattr__(self, "_origin_ecef", ecef(self.origin.latitude_deg, self.origin.longitude_deg,
                                                    self.origin.ellipsoidal_height_m))
        object.__setattr__(self, "_basis", ((-a, b, 0.), (-s * b, -s * a, c), (c * b, c * a, s)))

    def _project(self, coordinates):
        delta = tuple(x - y for x, y in zip(coordinates, self._origin_ecef))
        return tuple(_dot(row, delta) for row in self._basis)

    def to_enu(self, point):
        if not isinstance(point, GeodeticPoint):
            raise ValueError("explicit geodetic observation is required")
        return self._project(ecef(point.latitude_deg, point.longitude_deg, point.ellipsoidal_height_m))

    def horizontal_enu(self, latitude_deg, longitude_deg, *, up_m=None):
        """Project a horizontal fix. Optional Up is already measured in this site's frame.

        Without local Up, project to the anchor-height shell and return no
        vertical result. With Up, intersect the geodetic normal line with
        the measured Up plane. Never interpret local Up as ellipsoidal height.
        """
        phi, lam = _angles(latitude_deg, longitude_deg)
        if up_m is None:
            return self._project(ecef(latitude_deg, longitude_deg, self.origin.ellipsoidal_height_m))[:2]
        if not _number(up_m) or abs(up_m) > _COORDINATE_BOUND_M:
            raise ValueError("invalid site Up observation")
        normal = (math.cos(phi) * math.cos(lam), math.cos(phi) * math.sin(lam), math.sin(phi))
        projection = _dot(self._basis[2], normal)
        if projection <= 0:
            raise ValueError("geographic fix does not face the surveyed site")
        surface = self._project(ecef(latitude_deg, longitude_deg, 0.))
        height = (up_m - surface[2]) / projection
        if not _MIN_HEIGHT_M <= height <= _MAX_HEIGHT_M:
            raise ValueError("site Up and geographic fix are incompatible")
        return tuple(surface[i] + height * _dot(self._basis[i], normal) for i in range(2))

    def from_enu(self, enu_m):
        east, north, up = _xyz(enu_m)
        x, y, z = (math.fsum((self._origin_ecef[i], self._basis[0][i] * east,
                             self._basis[1][i] * north, self._basis[2][i] * up))
                   for i in range(3))
        radius = math.hypot(x, y)
        if math.hypot(radius, z) < _MINOR_RADIUS_M / 2:
            raise ValueError("inverse geodetic position lies in the ambiguous deep interior")
        if radius <= math.ulp(A):
            return GeodeticPoint(math.copysign(90., z), self.origin.longitude_deg, abs(z) - _MINOR_RADIUS_M)
        lon = math.atan2(y, x)
        lat = math.atan2(z, radius * (1 - E2))
        for _ in range(16):
            sine = math.sin(lat)
            prime_radius = A / math.sqrt(1 - E2 * sine * sine)
            updated = math.atan2(z + E2 * prime_radius * sine, radius)
            if abs(updated - lat) <= math.ulp(lat):
                lat = updated
                break
            lat = updated
        sine, cosine = math.sin(lat), math.cos(lat)
        height = math.fsum((radius * cosine, z * sine, -A * math.sqrt(1 - E2 * sine * sine)))
        return GeodeticPoint(math.degrees(lat), math.degrees(lon), height)

    def geojson_coordinate(self, enu_m):
        point = self.from_enu(enu_m)
        return (point.longitude_deg, point.latitude_deg, point.ellipsoidal_height_m)

    def metadata(self):
        return dict(frame_id=self.frame_id, horizontal_datum="WGS84", axes=("east", "north", "up"), unit="m",
                    origin=dict(latitude_deg=float(self.origin.latitude_deg),
                                longitude_deg=float(self.origin.longitude_deg),
                                ellipsoidal_height_m=self.origin.ellipsoidal_height_m,
                                reported_height_m=float(self.origin.height_m),
                                vertical_datum=self.origin.vertical_datum,
                                vertical_reference=self.origin.vertical_reference,
                                geoid_undulation_m=(None if self.origin.geoid_undulation_m is None
                                                     else float(self.origin.geoid_undulation_m))))


@dataclass(frozen=True)
class SurveyControl:
    control_id: str
    map_xyz_m: tuple
    geodetic: GeodeticPoint

    def __post_init__(self):
        _identity(self.control_id)
        object.__setattr__(self, "map_xyz_m", _xyz(self.map_xyz_m))
        if not isinstance(self.geodetic, GeodeticPoint):
            raise ValueError("survey control requires independent geodetic coordinates")


_ALIGNMENT_FACTORY = object()


@dataclass(frozen=True, init=False)
class SiteAlignment:
    site: LocalSite
    map_frame_id: str
    site_from_map: tuple
    training_controls: int
    holdout_controls: int
    training_rmse_m: float
    training_max_m: float
    holdout_rmse_m: float
    holdout_max_m: float
    tolerance_m: float

    def __init__(self, *, _factory=None, **measured):
        if _factory is not _ALIGNMENT_FACTORY or set(measured) != set(self.__dataclass_fields__):
            raise ValueError("site alignment requires verified training and held-out survey controls")
        for key, value in measured.items():
            object.__setattr__(self, key, value)

    def to_enu(self, map_xyz):
        homogeneous = (*_xyz(map_xyz), 1.)
        return _xyz(tuple(_dot(row, homogeneous) for row in self.site_from_map[:3]))

    def to_geodetic(self, map_xyz):
        return self.site.from_enu(self.to_enu(map_xyz))

    def geojson_coordinate(self, map_xyz):
        return self.site.geojson_coordinate(self.to_enu(map_xyz))

    def metadata(self):
        return {**vars(self), "site": self.site.metadata()}


def align_map_to_site(site, map_frame_id, controls, holdouts, *, tolerance_m=_SURVEY_ERROR_LIMIT_M):
    """Fit only training controls; accept only if independent holdouts corroborate the map tie."""
    import numpy as np

    _identity(map_frame_id)
    if (not isinstance(site, LocalSite) or map_frame_id == site.frame_id
            or not _number(tolerance_m) or not 0 < tolerance_m <= _SURVEY_ERROR_LIMIT_M):
        raise ValueError("invalid site alignment frame or survey residual budget")
    if (not isinstance(controls, (tuple, list)) or not isinstance(holdouts, (tuple, list))
            or not 3 <= len(controls) or not 3 <= len(holdouts)
            or len(controls) + len(holdouts) > _MAX_CONTROLS):
        raise ValueError("insufficient or oversized training and holdout surveys")
    samples = (*controls, *holdouts)
    if not all(isinstance(row, SurveyControl) for row in samples):
        raise ValueError("explicit identified survey controls are required")
    local = [row.map_xyz_m for row in samples]
    enu = [site.to_enu(row.geodetic) for row in samples]
    if (len({row.control_id for row in samples}) != len(samples)
            or any(math.dist(a, b) <= tolerance_m for points in (local, enu)
                   for a, b in combinations(points, 2))):
        raise ValueError("repeated or indistinguishable survey controls cannot validate a map tie")
    x, y = np.asarray(local), np.asarray(enu)
    count = len(controls)
    for cloud in (x[:count], y[:count], x[count:], y[count:]):
        spread = np.linalg.svd(cloud - cloud.mean(axis=0), compute_uv=False) / math.sqrt(len(cloud))
        if spread[1] < _MIN_SPREAD_M:
            raise ValueError("survey controls lack independent two-axis spatial spread")
    center_x, center_y = x[:count].mean(axis=0), y[:count].mean(axis=0)
    left, _, right = np.linalg.svd((x[:count] - center_x).T @ (y[:count] - center_y))
    hand = -1. if np.linalg.det(right.T @ left.T) < 0 else 1.
    rotation = right.T @ np.diag([1., 1., hand]) @ left.T
    shift = center_y - rotation @ center_x
    errors = np.linalg.norm(x @ rotation.T + shift - y, axis=1)

    def assess(group, label):
        rms, maximum = float(np.sqrt(np.mean(group * group))), float(np.max(group))
        if not math.isfinite(rms) or not math.isfinite(maximum) or maximum > tolerance_m:
            raise ValueError(f"{label} survey residual exceeds the declared limit")
        return rms, maximum

    train_rms, train_max = assess(errors[:count], "training")
    holdout_rms, holdout_max = assess(errors[count:], "holdout")
    matrix = np.eye(4)
    matrix[:3, :3], matrix[:3, 3] = rotation, shift
    return SiteAlignment(_factory=_ALIGNMENT_FACTORY, site=site, map_frame_id=map_frame_id,
                         site_from_map=tuple(map(tuple, matrix.tolist())), training_controls=count,
                         holdout_controls=len(holdouts), training_rmse_m=train_rms, training_max_m=train_max,
                         holdout_rmse_m=holdout_rms, holdout_max_m=holdout_max, tolerance_m=float(tolerance_m))
