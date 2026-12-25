"""Optional C ABI bridge for the C++17 Kernel/Mapping subsystem.

Loads libaerospatial_sdk when available and advertises AS_NATIVE_FEATURE_MAPPING_KERNEL.
All callers retain an identical pure-Python fallback when no native library is present.
"""
from __future__ import annotations

import ctypes as c
import os
from pathlib import Path
import platform

from aerospatial_tools.native_abi import load_sdk

AS_NATIVE_FEATURE_MAPPING_KERNEL = 1 << 10
AS_OK = 0
AS_INVALID_ARGUMENT = 1
AS_OUTLIER_REJECTED = 3

_CACHED_PATH: str | None = None
_CACHED_LIB: object | None = None


class ASVector3(c.Structure):
    _fields_ = [("x", c.c_double), ("y", c.c_double), ("z", c.c_double)]


class ASSparseLandmark(c.Structure):
    _fields_ = [
        ("id", c.c_uint64),
        ("xyz_m", ASVector3),
        ("standard_deviation_m", c.c_double),
        ("clock_domain", c.c_uint32),
        ("timestamp_ns", c.c_uint64),
    ]


class ASSparseMapStats(c.Structure):
    _fields_ = [
        ("landmark_count", c.c_uint32),
        ("keyframe_count", c.c_uint32),
        ("occupied_cells", c.c_uint32),
        ("cell_size_m", c.c_double),
    ]


class ASPoseGraphNode(c.Structure):
    _fields_ = [
        ("translation_m", ASVector3),
        ("rotation_vector_rad", ASVector3),
    ]


class ASPoseGraphEdge(c.Structure):
    _fields_ = [
        ("first_node", c.c_uint32),
        ("second_node", c.c_uint32),
        ("translation_first_m", ASVector3),
        ("rotation_first_to_second_rad", ASVector3),
        ("translation_std_m", c.c_double),
        ("rotation_std_rad", c.c_double),
        ("odometry_seconds", c.c_double),
    ]


class ASPoseGraphOptions(c.Structure):
    _fields_ = [
        ("maximum_iterations", c.c_uint32),
        ("huber_scale", c.c_double),
        ("estimate_translation_bias", c.c_int),
        ("bias_seed_mps", ASVector3),
    ]


class ASPoseGraphSolution(c.Structure):
    _fields_ = [
        ("rms_normalized_residual", c.c_double),
        ("initial_robust_cost", c.c_double),
        ("final_robust_cost", c.c_double),
        ("iterations", c.c_uint32),
        ("converged", c.c_int),
        ("translation_bias_mps", ASVector3),
    ]


class ASLoopClosurePolicy(c.Structure):
    _fields_ = [
        ("minimum_inliers", c.c_uint32),
        ("minimum_inlier_ratio", c.c_double),
        ("minimum_frame_separation", c.c_uint32),
        ("maximum_time_uncertainty_ms", c.c_double),
    ]


class ASLoopEvidence(c.Structure):
    _fields_ = [
        ("first_node", c.c_uint32),
        ("second_node", c.c_uint32),
        ("frame_separation", c.c_uint32),
        ("geometric_inliers", c.c_uint32),
        ("geometric_inlier_ratio", c.c_double),
        ("translation_first_m", ASVector3),
        ("rotation_first_to_second_rad", ASVector3),
        ("position_std_m", c.c_double),
        ("angle_std_rad", c.c_double),
        ("capture_time_uncertainty_ms", c.c_double),
    ]


class ASTriangulationPolicy(c.Structure):
    _fields_ = [
        ("maximum_reprojection_error_px", c.c_double),
        ("minimum_parallax_deg", c.c_double),
    ]



class ASRigidTransform(c.Structure):
    _fields_ = [
        ("rotation_row_major", c.c_double * 9),
        ("translation_m", ASVector3),
    ]


class ASRigidRegistration(c.Structure):
    _fields_ = [
        ("transform", ASRigidTransform),
        ("inlier_count", c.c_uint32),
        ("rms_error_m", c.c_double),
    ]



class ASImuPreintegration(c.Structure):
    _fields_ = [
        ("delta_position_m", c.c_double * 3),
        ("delta_velocity_mps", c.c_double * 3),
        ("delta_rotation_rad", c.c_double * 3),
        ("jacobian_bias", c.c_double * 54),
        ("duration_s", c.c_double),
        ("sample_count", c.c_uint32),
    ]



class ASVisualSupportPolicy(c.Structure):
    _fields_ = [
        ("image_width", c.c_uint32),
        ("image_height", c.c_uint32),
        ("grid_columns", c.c_uint32),
        ("grid_rows", c.c_uint32),
        ("minimum_inliers", c.c_uint32),
        ("minimum_cells", c.c_uint32),
    ]


class ASVisualSupportReport(c.Structure):
    _fields_ = [
        ("inlier_count", c.c_uint32),
        ("occupied_cells_first", c.c_uint32),
        ("occupied_cells_second", c.c_uint32),
        ("occupied_cells", c.c_uint32),
        ("median_parallax_px", c.c_double),
        ("acceptable", c.c_int),
    ]


class ASTriangulatedPoint(c.Structure):
    _fields_ = [
        ("xyz_m", ASVector3),
        ("source_index", c.c_uint32),
        ("parallax_deg", c.c_double),
        ("reprojection_error_px", c.c_double),
    ]


def _bind_symbols(lib):
    lib.as_sparse_map_create.argtypes = [c.c_uint32, c.c_uint32, c.c_double]
    lib.as_sparse_map_create.restype = c.c_void_p
    lib.as_sparse_map_destroy.argtypes = [c.c_void_p]
    lib.as_sparse_map_destroy.restype = None
    lib.as_sparse_map_insert_landmark.argtypes = [c.c_void_p, c.POINTER(ASSparseLandmark)]
    lib.as_sparse_map_insert_landmark.restype = c.c_int
    lib.as_sparse_map_insert_keyframe.argtypes = [
        c.c_void_p, c.c_uint64, c.c_uint64, c.c_uint32, c.POINTER(c.c_uint64), c.c_size_t
    ]
    lib.as_sparse_map_insert_keyframe.restype = c.c_int
    lib.as_sparse_map_nearby.argtypes = [
        c.c_void_p, ASVector3, c.c_double, c.POINTER(ASSparseLandmark), c.c_size_t, c.POINTER(c.c_size_t)
    ]
    lib.as_sparse_map_nearby.restype = c.c_int
    lib.as_sparse_map_stats.argtypes = [c.c_void_p, c.POINTER(ASSparseMapStats)]
    lib.as_sparse_map_stats.restype = c.c_int

    lib.as_pose_graph_create.argtypes = [c.c_uint32, c.c_uint32]
    lib.as_pose_graph_create.restype = c.c_void_p
    lib.as_pose_graph_destroy.argtypes = [c.c_void_p]
    lib.as_pose_graph_destroy.restype = None
    lib.as_pose_graph_add_node.argtypes = [c.c_void_p, ASPoseGraphNode, c.POINTER(c.c_uint32)]
    lib.as_pose_graph_add_node.restype = c.c_int
    lib.as_pose_graph_add_edge.argtypes = [c.c_void_p, c.POINTER(ASPoseGraphEdge)]
    lib.as_pose_graph_add_edge.restype = c.c_int
    lib.as_pose_graph_accept_loop.argtypes = [
        c.c_void_p, c.POINTER(ASLoopClosurePolicy), c.POINTER(ASLoopEvidence)
    ]
    lib.as_pose_graph_accept_loop.restype = c.c_int
    lib.as_pose_graph_optimize.argtypes = [
        c.c_void_p, c.POINTER(ASPoseGraphOptions), c.POINTER(ASPoseGraphSolution)
    ]
    lib.as_pose_graph_optimize.restype = c.c_int
    lib.as_pose_graph_get_node.argtypes = [c.c_void_p, c.c_uint32, c.POINTER(ASPoseGraphNode)]
    lib.as_pose_graph_get_node.restype = c.c_int
    lib.as_pose_graph_node_count.argtypes = [c.c_void_p]
    lib.as_pose_graph_node_count.restype = c.c_uint32
    lib.as_pose_graph_edge_count.argtypes = [c.c_void_p]
    lib.as_pose_graph_edge_count.restype = c.c_uint32

    lib.as_triangulate_observations.argtypes = [
        c.POINTER(c.c_double),
        c.POINTER(c.c_double),
        c.c_size_t,
        c.POINTER(c.c_double),
        c.POINTER(c.c_double),
        c.POINTER(ASTriangulationPolicy),
        c.POINTER(ASTriangulatedPoint),
        c.c_size_t,
        c.POINTER(c.c_size_t),
    ]
    lib.as_triangulate_observations.restype = c.c_int

    lib.as_fit_rigid_3d.argtypes = [
        c.POINTER(c.c_double), c.POINTER(c.c_double), c.c_size_t, c.POINTER(ASRigidTransform)
    ]
    lib.as_fit_rigid_3d.restype = c.c_int
    lib.as_register_rigid_3d.argtypes = [
        c.POINTER(c.c_double),
        c.POINTER(c.c_double),
        c.c_size_t,
        c.c_double,
        c.c_uint64,
        c.POINTER(ASRigidRegistration),
        c.POINTER(c.c_uint8),
    ]
    lib.as_register_rigid_3d.restype = c.c_int

    lib.as_imu_preintegrate.argtypes = [
        c.POINTER(c.c_int64),
        c.POINTER(c.c_double),
        c.c_size_t,
        c.c_int64,
        c.c_int64,
        c.POINTER(c.c_double),
        c.POINTER(ASImuPreintegration),
    ]
    lib.as_imu_preintegrate.restype = c.c_int

    lib.as_visual_spatial_support.argtypes = [
        c.POINTER(c.c_double),
        c.POINTER(c.c_double),
        c.POINTER(c.c_uint8),
        c.c_size_t,
        c.POINTER(ASVisualSupportPolicy),
        c.POINTER(ASVisualSupportReport),
    ]
    lib.as_visual_spatial_support.restype = c.c_int
    return lib


def _default_sdk_candidates() -> list[Path]:
    env_path = os.environ.get("AEROSPATIAL_SDK")
    if env_path:
        return [Path(env_path)]
    lib_name = {
        "Windows": "aerospatial_sdk.dll",
        "Darwin": "libaerospatial_sdk.dylib",
    }.get(platform.system(), "libaerospatial_sdk.so")
    repo_root = Path(__file__).resolve().parents[2]
    return [repo_root / "build-native" / lib_name]


def load_mapping_sdk(path: str | Path | None = None):
    """Return a bound ctypes CDLL with AS_NATIVE_FEATURE_MAPPING_KERNEL, or None."""
    global _CACHED_PATH, _CACHED_LIB
    if os.environ.get("AEROSPATIAL_DISABLE_NATIVE_MAPPING") == "1" and path is None:
        return None
    candidates = [Path(path)] if path is not None else _default_sdk_candidates()
    for candidate in candidates:
        resolved = str(candidate)
        if _CACHED_LIB is not None and _CACHED_PATH == resolved:
            return _CACHED_LIB
        if not candidate.is_file():
            continue
        try:
            lib = load_sdk(candidate, features=AS_NATIVE_FEATURE_MAPPING_KERNEL)
            _bind_symbols(lib)
            _CACHED_PATH = resolved
            _CACHED_LIB = lib
            return lib
        except (OSError, RuntimeError, AttributeError):
            if path is not None:
                raise
            continue
    return None


def triangulate_observations_native(
    first_points,
    second_points,
    projection_first,
    projection_second,
    *,
    maximum_reprojection_error: float = 2.0,
    minimum_parallax_degrees: float = 1.0,
    sdk=None,
):
    import numpy as np

    lib = sdk if sdk is not None else load_mapping_sdk()
    if lib is None:
        return None
    first_arr = np.ascontiguousarray(first_points, dtype=np.float64)
    second_arr = np.ascontiguousarray(second_points, dtype=np.float64)
    proj_a = np.ascontiguousarray(projection_first, dtype=np.float64).reshape(12)
    proj_b = np.ascontiguousarray(projection_second, dtype=np.float64).reshape(12)
    count = len(first_arr)
    policy = ASTriangulationPolicy(
        maximum_reprojection_error_px=float(maximum_reprojection_error),
        minimum_parallax_deg=float(minimum_parallax_degrees),
    )
    out_buf = (ASTriangulatedPoint * count)()
    accepted = c.c_size_t(0)
    status = lib.as_triangulate_observations(
        first_arr.ctypes.data_as(c.POINTER(c.c_double)),
        second_arr.ctypes.data_as(c.POINTER(c.c_double)),
        count,
        proj_a.ctypes.data_as(c.POINTER(c.c_double)),
        proj_b.ctypes.data_as(c.POINTER(c.c_double)),
        c.byref(policy),
        out_buf,
        count,
        c.byref(accepted),
    )
    if status != AS_OK:
        raise ValueError("invalid triangulation inputs")
    n_ok = int(accepted.value)
    if n_ok == 0:
        return np.empty((0, 3), dtype=np.float64), tuple()
    xyz = np.empty((n_ok, 3), dtype=np.float64)
    indices = []
    for idx in range(n_ok):
        item = out_buf[idx]
        xyz[idx, 0] = item.xyz_m.x
        xyz[idx, 1] = item.xyz_m.y
        xyz[idx, 2] = item.xyz_m.z
        indices.append(int(item.source_index))
    return xyz, tuple(indices)


def optimize_pose_graph_native(
    names,
    nodes_dict,
    edges,
    *,
    maximum_nodes: int,
    maximum_edges: int,
    maximum_iterations: int = 75,
    huber_scale: float = 2.5,
    odometry_seconds=None,
    bias_seed=None,
    sdk=None,
):
    lib = sdk if sdk is not None else load_mapping_sdk()
    if lib is None:
        return None
    handle = lib.as_pose_graph_create(int(maximum_nodes), int(maximum_edges))
    if not handle:
        raise ValueError("invalid graph capacity")
    try:
        index_by_name = {}
        for name in names:
            t_vec, r_vec = nodes_dict[name]
            node = ASPoseGraphNode(
                translation_m=ASVector3(float(t_vec[0]), float(t_vec[1]), float(t_vec[2])),
                rotation_vector_rad=ASVector3(float(r_vec[0]), float(r_vec[1]), float(r_vec[2])),
            )
            assigned = c.c_uint32(0)
            if lib.as_pose_graph_add_node(handle, node, c.byref(assigned)) != AS_OK:
                raise ValueError("invalid pose coordinates")
            index_by_name[name] = int(assigned.value)

        use_bias = odometry_seconds is not None
        for idx, edge in enumerate(edges):
            dt = float(odometry_seconds[idx]) if use_bias else 0.0
            c_edge = ASPoseGraphEdge(
                first_node=index_by_name[edge.first],
                second_node=index_by_name[edge.second],
                translation_first_m=ASVector3(
                    float(edge.translation_first_m[0]),
                    float(edge.translation_first_m[1]),
                    float(edge.translation_first_m[2]),
                ),
                rotation_first_to_second_rad=ASVector3(
                    float(edge.rotation_first_to_second[0]),
                    float(edge.rotation_first_to_second[1]),
                    float(edge.rotation_first_to_second[2]),
                ),
                translation_std_m=float(edge.translation_std_m),
                rotation_std_rad=float(edge.rotation_std_radians),
                odometry_seconds=dt,
            )
            if lib.as_pose_graph_add_edge(handle, c.byref(c_edge)) != AS_OK:
                raise ValueError("invalid relative pose constraint")

        seed_vec = ASVector3(0.0, 0.0, 0.0)
        if use_bias:
            seed_vec = ASVector3(float(bias_seed[0]), float(bias_seed[1]), float(bias_seed[2]))
        opts = ASPoseGraphOptions(
            maximum_iterations=int(maximum_iterations),
            huber_scale=float(huber_scale),
            estimate_translation_bias=1 if use_bias else 0,
            bias_seed_mps=seed_vec,
        )
        sol = ASPoseGraphSolution()
        if lib.as_pose_graph_optimize(handle, c.byref(opts), c.byref(sol)) != AS_OK:
            raise ValueError("disconnected or invalid pose graph")

        poses = {}
        out_node = ASPoseGraphNode()
        for name, idx in index_by_name.items():
            if lib.as_pose_graph_get_node(handle, idx, c.byref(out_node)) != AS_OK:
                raise ValueError("failed to read optimized node")
            poses[name] = (
                (out_node.translation_m.x, out_node.translation_m.y, out_node.translation_m.z),
                (
                    out_node.rotation_vector_rad.x,
                    out_node.rotation_vector_rad.y,
                    out_node.rotation_vector_rad.z,
                ),
            )
        bias_out = (
            (sol.translation_bias_mps.x, sol.translation_bias_mps.y, sol.translation_bias_mps.z)
            if use_bias
            else None
        )
        return poses, float(sol.rms_normalized_residual), int(sol.iterations), bool(sol.converged), bias_out
    finally:
        lib.as_pose_graph_destroy(handle)


def register_rigid_3d_native(local_xyz, world_xyz, tolerance_m: float, *, seed: int = 942, sdk=None):
    import numpy as np

    lib = sdk if sdk is not None else load_mapping_sdk()
    if lib is None:
        return None
    loc = np.ascontiguousarray(local_xyz, dtype=np.float64)
    wld = np.ascontiguousarray(world_xyz, dtype=np.float64)
    if loc.ndim != 2 or loc.shape[1] != 3 or wld.shape != loc.shape or len(loc) < 4:
        raise ValueError("insufficient geometric consensus")
    count = len(loc)
    reg = ASRigidRegistration()
    mask_buf = np.empty(count, dtype=np.uint8)
    status = lib.as_register_rigid_3d(
        loc.ctypes.data_as(c.POINTER(c.c_double)),
        wld.ctypes.data_as(c.POINTER(c.c_double)),
        count,
        float(tolerance_m),
        int(seed),
        c.byref(reg),
        mask_buf.ctypes.data_as(c.POINTER(c.c_uint8)),
    )
    if status == AS_OUTLIER_REJECTED:
        raise ValueError("insufficient geometric consensus")
    if status != AS_OK:
        raise ValueError("invalid registration inputs")
    rot = np.array(list(reg.transform.rotation_row_major), dtype=np.float64).reshape(3, 3)
    trans = np.array(
        [reg.transform.translation_m.x, reg.transform.translation_m.y, reg.transform.translation_m.z],
        dtype=np.float64,
    )
    return rot, trans, mask_buf.astype(bool), float(reg.rms_error_m)


def imu_preintegrate_native(stamps, imu, start: int, end: int, bias, *, sdk=None):
    import numpy as np

    lib = sdk if sdk is not None else load_mapping_sdk()
    if lib is None:
        return None
    ts = np.ascontiguousarray(stamps, dtype=np.int64)
    samples = np.ascontiguousarray(imu, dtype=np.float64)
    bias_arr = np.ascontiguousarray(bias, dtype=np.float64)
    if ts.ndim != 1 or samples.ndim != 2 or samples.shape != (len(ts), 6) or bias_arr.shape != (6,):
        raise ValueError("invalid inertial measurements")
    out = ASImuPreintegration()
    status = lib.as_imu_preintegrate(
        ts.ctypes.data_as(c.POINTER(c.c_int64)),
        samples.ctypes.data_as(c.POINTER(c.c_double)),
        len(ts),
        int(start),
        int(end),
        bias_arr.ctypes.data_as(c.POINTER(c.c_double)),
        c.byref(out),
    )
    if status != AS_OK:
        raise ValueError("missing or invalid inertial coverage")
    base = np.array(
        list(out.delta_position_m) + list(out.delta_velocity_mps) + list(out.delta_rotation_rad),
        dtype=np.float64,
    )
    jac = np.array(list(out.jacobian_bias), dtype=np.float64).reshape(9, 6)
    return base, jac, float(out.duration_s)


def visual_spatial_support_native(
    first_uv,
    second_uv,
    inlier_mask,
    shape,
    *,
    columns: int = 6,
    rows: int = 4,
    minimum_inliers: int = 25,
    minimum_cells: int = 6,
    sdk=None,
):
    import numpy as np

    lib = sdk if sdk is not None else load_mapping_sdk()
    if lib is None:
        return None
    a = np.ascontiguousarray(first_uv, dtype=np.float64)
    b = np.ascontiguousarray(second_uv, dtype=np.float64)
    mask = np.ascontiguousarray(inlier_mask, dtype=np.uint8).ravel()
    if len(a) == 0 or len(a) != len(b) or len(mask) != len(a):
        return None
    height, width = int(shape[0]), int(shape[1])
    policy = ASVisualSupportPolicy(
        image_width=width,
        image_height=height,
        grid_columns=int(columns),
        grid_rows=int(rows),
        minimum_inliers=int(minimum_inliers),
        minimum_cells=int(minimum_cells),
    )
    report = ASVisualSupportReport()
    status = lib.as_visual_spatial_support(
        a.ctypes.data_as(c.POINTER(c.c_double)),
        b.ctypes.data_as(c.POINTER(c.c_double)),
        mask.ctypes.data_as(c.POINTER(c.c_uint8)),
        len(a),
        c.byref(policy),
        c.byref(report),
    )
    if status != AS_OK:
        return None
    return int(report.inlier_count), int(report.occupied_cells), bool(report.acceptable)
