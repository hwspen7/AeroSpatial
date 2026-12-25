"""Bounded metric landmarks and traceable keyframe observations.

No landmark is assigned an absolute GPS coordinate without measured anchoring.
"""
from __future__ import annotations
from dataclasses import dataclass
import math
from collections import defaultdict
from itertools import product


@dataclass(frozen=True)
class Landmark:
    identifier: str
    xyz_m: tuple[float, float, float]
    standard_deviation_m: float
    source_frame: str
    clock_domain: int
    timestamp_ns: int


@dataclass(frozen=True)
class Keyframe:
    identifier: str
    timestamp_ns: int
    clock_domain: int
    calibration_id: str
    observed_landmarks: tuple[str, ...]


class SparseSpatialMap:
    def __init__(self, *, maximum_landmarks=10000, maximum_keyframes=1000, cell_size_m=5.0):
        if not 1 <= maximum_landmarks <= 100000 or not 1 <= maximum_keyframes <= 10000 or not math.isfinite(cell_size_m) or not .01 <= cell_size_m <= 10000:
            raise ValueError('invalid map budget')
        self.maximum_landmarks = maximum_landmarks
        self.maximum_keyframes = maximum_keyframes
        self.cell_size_m = float(cell_size_m)
        self._cells: dict[tuple[int, int, int], set[str]] = defaultdict(set)
        self.landmarks: dict[str, Landmark] = {}
        self.keyframes: dict[str, Keyframe] = {}
        self._native_lib = None
        self._native_handle = None
        self._id_to_native: dict[str, int] = {}
        self._native_to_id: dict[int, str] = {}
        self._next_native_id = 1
        self._next_kf_native_id = 1
        from aerospatial_tools.Mapping.native_mapping import load_mapping_sdk
        lib = load_mapping_sdk()
        if lib is not None:
            handle = lib.as_sparse_map_create(
                int(maximum_landmarks), int(maximum_keyframes), float(cell_size_m)
            )
            if handle:
                self._native_lib = lib
                self._native_handle = handle

    def __del__(self):
        handle = getattr(self, '_native_handle', None)
        lib = getattr(self, '_native_lib', None)
        if handle and lib is not None:
            self._native_handle = None
            lib.as_sparse_map_destroy(handle)

    def insert_landmark(self, point: Landmark) -> None:
        if (point.identifier in self.landmarks or len(self.landmarks) >= self.maximum_landmarks or
            not point.identifier or len(point.identifier) > 128 or not point.source_frame or
            len(point.xyz_m) != 3 or any(not math.isfinite(x) for x in point.xyz_m) or
            not math.isfinite(point.standard_deviation_m) or point.standard_deviation_m <= 0 or
            type(point.timestamp_ns) is not int or point.timestamp_ns < 0 or
            type(point.clock_domain) is not int or point.clock_domain <= 0):
            raise ValueError('invalid/duplicate landmark')
        if self._native_handle is not None:
            import ctypes as c
            from aerospatial_tools.Mapping.native_mapping import AS_OK, ASSparseLandmark, ASVector3
            nid = self._next_native_id
            lm = ASSparseLandmark(
                id=nid,
                xyz_m=ASVector3(float(point.xyz_m[0]), float(point.xyz_m[1]), float(point.xyz_m[2])),
                standard_deviation_m=float(point.standard_deviation_m),
                clock_domain=int(point.clock_domain),
                timestamp_ns=int(point.timestamp_ns),
            )
            if self._native_lib.as_sparse_map_insert_landmark(self._native_handle, c.byref(lm)) != AS_OK:
                raise ValueError('invalid/duplicate landmark')
            self._id_to_native[point.identifier] = nid
            self._native_to_id[nid] = point.identifier
            self._next_native_id += 1
        self.landmarks[point.identifier] = point
        self._cells[self._cell(point.xyz_m)].add(point.identifier)

    def insert_keyframe(self, frame: Keyframe) -> None:
        if (not frame.identifier or frame.identifier in self.keyframes or
            len(self.keyframes) >= self.maximum_keyframes or not frame.calibration_id or
            type(frame.timestamp_ns) is not int or frame.timestamp_ns < 0 or
            type(frame.clock_domain) is not int or frame.clock_domain <= 0 or
            len(set(frame.observed_landmarks)) != len(frame.observed_landmarks) or
            any(identifier not in self.landmarks for identifier in frame.observed_landmarks)):
            raise ValueError('invalid/unknown keyframe evidence')
        if any(self.landmarks[x].clock_domain != frame.clock_domain for x in frame.observed_landmarks):
            raise ValueError('clock domains differ without explicit alignment')
        if self._native_handle is not None:
            import ctypes as c
            from aerospatial_tools.Mapping.native_mapping import AS_OK
            kf_id = self._next_kf_native_id
            obs_nids = [self._id_to_native[x] for x in frame.observed_landmarks]
            arr_type = c.c_uint64 * len(obs_nids)
            arr = arr_type(*obs_nids)
            if self._native_lib.as_sparse_map_insert_keyframe(
                self._native_handle, kf_id, int(frame.timestamp_ns), int(frame.clock_domain), arr, len(obs_nids)
            ) != AS_OK:
                raise ValueError('invalid/unknown keyframe evidence')
            self._next_kf_native_id += 1
        self.keyframes[frame.identifier] = frame

    def _cell(self, position):
        return tuple(math.floor(x/self.cell_size_m) for x in position)

    def nearby(self, xyz_m, radius_m: float, *, maximum_results=50) -> tuple[Landmark, ...]:
        if (len(xyz_m) != 3 or any(not math.isfinite(x) for x in xyz_m) or
            not math.isfinite(radius_m) or radius_m <= 0 or not 1 <= maximum_results <= 1000):
            raise ValueError('invalid spatial query')
        if self._native_handle is not None:
            import ctypes as c
            from aerospatial_tools.Mapping.native_mapping import AS_OK, ASSparseLandmark, ASVector3
            cap = min(max(len(self.landmarks), maximum_results), 1000)
            buf = (ASSparseLandmark * cap)()
            found_count = c.c_size_t(0)
            status = self._native_lib.as_sparse_map_nearby(
                self._native_handle,
                ASVector3(float(xyz_m[0]), float(xyz_m[1]), float(xyz_m[2])),
                float(radius_m),
                buf,
                cap,
                c.byref(found_count),
            )
            if status != AS_OK:
                raise ValueError('invalid spatial query')
            raw = [self.landmarks[self._native_to_id[int(buf[idx].id)]] for idx in range(int(found_count.value))]
            raw.sort(key=lambda pt: (sum((a - b) ** 2 for a, b in zip(pt.xyz_m, xyz_m)), pt.identifier))
            return tuple(raw[:maximum_results])
        low = self._cell([x-radius_m for x in xyz_m])
        high = self._cell([x+radius_m for x in xyz_m])
        counts = [hi-lo+1 for lo,hi in zip(low,high)]
        # Never allocate a gigantic voxel neighborhood for an enormous search radius.
        if math.prod(counts) <= 100000:
            identifiers = (identifier for cell in product(*(range(a,b+1) for a,b in zip(low, high)))
                           for identifier in self._cells.get(cell, ()))
            candidates = (self.landmarks[identifier] for identifier in identifiers)
        else:
            candidates = self.landmarks.values()
        distance = sorted(((sum((x-y)**2 for x, y in zip(point.xyz_m, xyz_m)), point)
                           for point in candidates), key=lambda pair: (pair[0], pair[1].identifier))
        return tuple(item for square, item in distance if square <= radius_m * radius_m)[:maximum_results]
