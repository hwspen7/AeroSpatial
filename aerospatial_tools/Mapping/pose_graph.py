"""Bounded 6-DoF relative-pose graph, optimized with robust least squares.

All positions are local metric coordinates and quaternions are represented as
scipy rotation vectors. The anchor remains fixed to remove the gauge freedom.
This is a small offline pose graph, not a production global SLAM backend.
"""
from __future__ import annotations
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class RelativeEdge:
    first: str
    second: str
    translation_first_m: tuple[float, float, float]
    rotation_first_to_second: tuple[float, float, float]
    translation_std_m: float = .3
    rotation_std_radians: float = .1


@dataclass(frozen=True)
class GraphSolution:
    poses: dict[str, tuple[tuple[float, ...], tuple[float, ...]]]
    root_mean_square_normalized_residual: float
    iterations: int
    success: bool
    translation_bias_mps: tuple[float, float, float] | None = None


class PoseGraph:
    def __init__(self, *, maximum_nodes=64, maximum_edges=512):
        if not 2 <= maximum_nodes <= 1000 or not 1 <= maximum_edges <= 20000:
            raise ValueError('invalid graph capacity')
        self.nodes: dict[str, tuple[tuple[float, ...], tuple[float, ...]]] = {}
        self.edges: list[RelativeEdge] = []
        self.maximum_nodes, self.maximum_edges = maximum_nodes, maximum_edges

    def add_pose(self, identifier: str, translation_m, rotation_vector_rad):
        import numpy as np
        if type(identifier) is not str or not identifier or len(identifier) > 64 or (
            identifier in self.nodes or len(self.nodes) >= self.maximum_nodes
        ):
            raise ValueError('duplicate/invalid pose')
        t, r = np.asarray(translation_m, dtype=float), np.asarray(rotation_vector_rad, dtype=float)
        if t.shape != (3,) or r.shape != (3,) or not np.isfinite(t).all() or not np.isfinite(r).all():
            raise ValueError('invalid pose coordinates')
        self.nodes[identifier] = (tuple(t), tuple(r))

    def add_edge(self, edge: RelativeEdge):
        import numpy as np
        if edge.first == edge.second or edge.first not in self.nodes or edge.second not in self.nodes or (
            len(self.edges) >= self.maximum_edges
        ) or not (0 < edge.translation_std_m <= 1000 and 0 < edge.rotation_std_radians <= 10):
            raise ValueError('invalid relative pose constraint')
        if any(np.asarray(v).shape != (3,) or not np.isfinite(v).all()
               for v in (edge.translation_first_m, edge.rotation_first_to_second)):
            raise ValueError('invalid edge transform')
        self.edges.append(edge)

    def optimize(self, *, maximum_iterations=75, huber_scale=2.5,
                 odometry_seconds=None, bias_seed=None) -> GraphSolution:
        import numpy as np
        from scipy.optimize import least_squares
        from scipy.spatial.transform import Rotation as R
        if not self.edges or not 5 <= maximum_iterations <= 500 or not math.isfinite(huber_scale) or huber_scale <= 0:
            raise ValueError('invalid graph optimization')
        names = list(self.nodes)
        accessible = {names[0]}
        for _ in range(len(names)):
            for edge in self.edges:
                if edge.first in accessible: accessible.add(edge.second)
                if edge.second in accessible: accessible.add(edge.first)
        if len(accessible) != len(names):
            raise ValueError('disconnected pose graph')
        estimate = np.asarray([self.nodes[name][0] + self.nodes[name][1] for name in names], dtype=float)
        indices = {name: i for i, name in enumerate(names)}
        first, second = (np.asarray([indices[getattr(e, key)] for e in self.edges])
                         for key in ('first', 'second'))
        offsets = np.asarray([e.translation_first_m for e in self.edges])
        angles = R.from_rotvec(np.asarray([e.rotation_first_to_second for e in self.edges])).inv()
        position_sigma = np.asarray([e.translation_std_m for e in self.edges])
        rotation_sigma = np.asarray([e.rotation_std_radians for e in self.edges])

        node_variables = 6 * (len(names) - 1)
        use_bias = odometry_seconds is not None
        if use_bias:
            seconds = np.asarray(odometry_seconds, dtype=float)
            bias_seed = np.asarray(bias_seed, dtype=float)
            if (seconds.shape != (len(self.edges),) or not np.isfinite(seconds).all()
                    or np.any(seconds < 0.) or not np.any(seconds > 0.) or np.all(seconds > 0.)
                    or bias_seed.shape != (3,) or not np.isfinite(bias_seed).all()):
                raise ValueError('invalid anchored translation drift support')
        elif bias_seed is not None:
            raise ValueError('translation drift seed requires measured intervals')

        if len(names) <= 1000:
            from aerospatial_tools.Mapping.native_mapping import optimize_pose_graph_native
            native_sol = optimize_pose_graph_native(
                names, self.nodes, self.edges,
                maximum_nodes=self.maximum_nodes,
                maximum_edges=self.maximum_edges,
                maximum_iterations=maximum_iterations,
                huber_scale=huber_scale,
                odometry_seconds=seconds if use_bias else None,
                bias_seed=bias_seed if use_bias else None,
            )
            if native_sol is not None:
                final_poses, rms_val, n_iter, ok_flag, bias_val = native_sol
                return GraphSolution(final_poses, rms_val, n_iter, ok_flag, bias_val)

        def residual(flat):
            all_poses = np.concatenate([estimate[:1], flat[:node_variables].reshape(-1, 6)], axis=0)
            points = all_poses[:, :3]
            rotations = R.from_rotvec(all_poses[:, 3:])
            inverse = rotations[first].inv()
            spatial_delta = points[second] - points[first]
            if use_bias:
                # Receipt-duration odometry predicts a biased translation; the
                # original rotation and independently measured loops are intact.
                spatial_delta += seconds[:, None] * flat[node_variables:]
            xyz = (inverse.apply(spatial_delta) - offsets) / position_sigma[:, None]
            rotation = (angles * inverse * rotations[second]).as_rotvec() / rotation_sigma[:, None]
            return np.column_stack((xyz, rotation)).ravel()

        def robust_cost(x):
            residuals = np.abs(residual(x))
            clipped = np.minimum(residuals, huber_scale)
            return float(np.sum(clipped**2 + 2*clipped*(residuals-clipped)))

        sparsity = None
        trust_options = {}
        original = estimate[1:].ravel()
        if use_bias:
            original = np.r_[original, np.zeros(3)]
        start = original
        if len(names) > 12:
            from scipy.sparse import coo_matrix, lil_matrix
            from scipy.sparse.linalg import lsmr

            sparsity = lil_matrix((6*len(self.edges), len(original)), dtype=int)
            for i, (a, b) in enumerate(zip(first, second)):
                for j in (a, b):
                    if j:
                        sparsity[6*i:6*i+6, 6*(j-1):6*j] = 1
                if use_bias and seconds[i] > 0.:
                    sparsity[6*i:6*i+3, node_variables:] = 1
            sparsity = sparsity.tocsr()
            # In world coordinates, fixed rotations reduce translation to one
            # weighted graph incidence matrix shared by all three coordinates.
            rows = np.arange(len(first))
            left, right = first != 0, second != 0
            matrix = coo_matrix((
                np.r_[-1/position_sigma[left], 1/position_sigma[right]],
                (np.r_[rows[left], rows[right]], np.r_[first[left]-1, second[right]-1])),
                shape=(len(rows), len(names)-1)).tocsr()
            world_delta = R.from_rotvec(estimate[first, 3:]).apply(offsets)
            if use_bias:
                world_delta -= seconds[:, None] * bias_seed
            world_delta[~left] += estimate[0, :3]
            world_delta[~right] -= estimate[0, :3]
            target = world_delta / position_sigma[:, None]
            warm = estimate[1:].copy()
            for col in range(3):
                warm[:, col] = lsmr(matrix, target[:, col])[0]

            warm = warm.ravel()
            if use_bias:
                warm = np.r_[warm, bias_seed]
            if np.isfinite(warm).all() and robust_cost(warm) < robust_cost(start):
                start = warm
            # Avoid terminating the inner solve before the nonlinear
            # convergence checks near a weakly observable trajectory.
            eps = np.finfo(float).eps
            # The anchored route incidence system can remain ill-conditioned
            # past LSMR's default dimension-sized inner iteration budget.
            # Retain the caller's outer solve limit and convergence checks.
            trust_options = dict(atol=eps, btol=eps, maxiter=5*len(original))
        opt = least_squares(residual, start, loss='huber', f_scale=huber_scale,
                            max_nfev=maximum_iterations, jac_sparsity=sparsity,
                            x_scale='jac', tr_options=trust_options)
        x = np.concatenate([estimate[:1], opt.x[:node_variables].reshape(-1, 6)], axis=0)
        final = {name: (tuple(p[:3]), tuple(p[3:])) for name, p in zip(names, x)}
        rms = float(np.sqrt(np.mean(residual(opt.x)**2)))
        before, after = robust_cost(original), robust_cost(opt.x)
        return GraphSolution(final, rms, int(opt.nfev),
                             bool(opt.success and math.isfinite(rms)
                                  and math.isfinite(before) and math.isfinite(after) and after <= before),
                             tuple(map(float, opt.x[node_variables:])) if use_bias else None)
