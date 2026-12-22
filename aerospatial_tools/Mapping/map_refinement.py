"""Re-estimate relative constraints from independent camera-frame observations."""
from __future__ import annotations

from dataclasses import dataclass
import numpy as np
from scipy.spatial.transform import Rotation

from aerospatial_tools.pose_graph import PoseGraph, RelativeEdge
from aerospatial_tools.metric_slam import _register


@dataclass(frozen=True)
class Refinement:
    frames: int
    loops: int
    before_m: float
    after_m: float
    iterations: int
    covisibility: int


def refine(db, tolerance):
    """Run on an isolated map snapshot. No write on insufficient overlap."""
    poses = db.execute('SELECT time_ns,x,y,z,rotation FROM metric_poses ORDER BY time_ns LIMIT 1001').fetchall()
    if len(poses) < 4:
        return None
    if len(poses) > 1000:
        raise ValueError('global graph capacity exceeded')
    graph = PoseGraph(maximum_nodes=1000, maximum_edges=3000)
    observations, history, loops, edges = {}, {}, [], []
    initial = {}
    for index, (stamp, x, y, z, blob) in enumerate(poses):
        name = str(stamp)
        r = Rotation.from_matrix(np.frombuffer(blob, '<f8').reshape(3, 3).copy())
        initial[name] = np.array([x, y, z]), r
        graph.add_pose(name, (x, y, z), r.as_rotvec())
        local = dict((k, (a, b, c)) for k, a, b, c in db.execute(
            'SELECT id,x,y,z FROM metric_tracks WHERE time_ns=? ORDER BY id', (stamp,)))
        if not local:
            raise ValueError('historical camera observations missing')
        observations[name] = local
        counts, absent = {}, set()
        for key in local:
            # Earliest and latest visibility bound work even for long tracks.
            first, last = history.get(key, (index, index))
            for i in {first, last} - {index}:
                counts[i] = counts.get(i, 0) + 1
            if index-last >= 3:
                absent.add(key)
            history[key] = (first, index)
        if not index:
            continue
        # Connect to the most recent reliable pose, then an independent old view.
        near = sorted((i for i in counts if counts[i] >= 4), reverse=True)
        far = sorted((i for i in counts if index-i >= 3 and counts[i] >= 6),
                     key=lambda i: (-counts[i], i))
        linked = None
        for revisit, candidates in ((False, near), (True, far)):
            for i in candidates[:8]:
                if i == linked:
                    continue
                other = str(poses[i][0])
                shared = sorted(local.keys() & observations[other].keys())
                a = np.asarray([local[k] for k in shared])
                b = np.asarray([observations[other][k] for k in shared])
                try:
                    rotation, delta, mask, rms = _register(a, b, tolerance)
                except ValueError:
                    continue
                if revisit and (mask.sum() < 6 or mask.mean() < .75 or rms > tolerance * .65):
                    continue
                t0, r0 = initial[other]
                t1, r1 = initial[name]
                measured = Rotation.from_matrix(rotation)
                mismatch = np.linalg.norm(r0.inv().apply(t1-t0) - delta)
                angle = (measured.inv() * r0.inv() * r1).magnitude()
                if mismatch > 4*tolerance or angle > .35:
                    continue
                edge = RelativeEdge(other, name, tuple(delta), tuple(measured.as_rotvec()),
                                    max(tolerance/4, rms), .025)
                graph.add_edge(edge)
                edges.append(edge)
                if (revisit and sum(k in absent for k, ok in zip(shared, mask) if ok) >= 6
                        and any(np.linalg.norm(initial[str(p[0])][0]-t0) >
                                np.linalg.norm(delta) + tolerance for p in poses[i+1:index])):
                    loops.append(edge)
                linked = i
                break
            if linked is None:
                return None
    far_edges = len(edges) - len(poses) + 1
    if not far_edges:
        return None

    def error(transforms):
        distances = []
        for edge in edges:
            ta, ra = transforms[edge.first]
            tb, rb = transforms[edge.second]
            distances.append(np.linalg.norm(ra.inv().apply(tb-ta) - edge.translation_first_m))
        return float(np.sqrt(np.mean(np.square(distances))))

    result = graph.optimize()
    if not result.success or not np.isfinite(result.root_mean_square_normalized_residual):
        raise ValueError('pose graph failed to converge')
    optimized = {key: (np.asarray(t), Rotation.from_rotvec(r)) for key, (t, r) in result.poses.items()}
    before, after = error(initial), error(optimized)
    if not np.isfinite(after) or after > before + 1e-8:
        return None
    sums = {}
    for name, (t, r) in optimized.items():
        t0, r0 = initial[name]
        if np.linalg.norm(t-t0) > 4*tolerance or (r0.inv()*r).magnitude() > .35:
            raise ValueError('unsafe pose graph displacement')
        local = observations[name]
        world = r.apply(list(local.values())) + t
        for key, point in zip(local, world):
            if key not in sums:
                sums[key] = np.zeros(3)
            sums[key] += point
        db.execute('UPDATE metric_poses SET x=?,y=?,z=?,rotation=? WHERE time_ns=?',
                   (*map(float, t), r.as_matrix().astype('<f8').tobytes(), int(name)))
    db.executemany('UPDATE metric_points SET x=?/hits,y=?/hits,z=?/hits WHERE id=?',
                   ((*map(float, point), key) for key, point in sums.items()))
    return Refinement(len(poses), len(loops), before, after, result.iterations, far_edges - len(loops))
