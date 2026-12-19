"""Causal fixed-gauge long-route drift and map consistency benchmark."""

import hashlib
import json
import math

import numpy as np


def _route():
    positions = [(0., 0., 0.)]
    for _ in range(4):
        for direction in ((1, 0), (0, 1), (-1, 0), (0, -1)):
            for _ in range(10):
                x, y, z = positions[-1]
                positions.append((x + direction[0] * 20, y + direction[1] * 20, z))
    return np.asarray(positions)


def _error(estimate, truth):
    d = np.linalg.norm(estimate - truth, axis=1)
    return float(d[-1]), float(np.sqrt(np.mean(d ** 2)))


def qualify():
    """Run two identical mapping jobs; only verified loop admission differs."""
    from aerospatial_tools.Tracking.global_loop import GlobalLoopMap, LoopFrame, LoopProof
    from aerospatial_tools.Mapping.pose_graph import RelativeEdge

    poses = _route()
    station = np.array([0., 0., 10.])
    radius = .2
    loop_sigma = radius / 5.
    attitude_sigma = math.radians(5.)
    frames = [LoopFrame(f"knot-{i}", (i + 1) * 1_000_000_000,
                        {f"landmark-{i}": tuple(station)})
              for i in range(len(poses))]
    zero = (0., 0., 0.)
    odom = [None]
    for i, t in enumerate(np.diff(poses, axis=0), start=1):
        measured = t + (radius, 0., 0.)
        odom.append(RelativeEdge(frames[i - 1].frame_id, frames[i].frame_id,
                                 tuple(measured), zero, radius, attitude_sigma))
    controls = {}
    for enable in (False, True):
        graph = GlobalLoopMap(":memory:", "survey-fixture")
        state = graph.snapshot()
        for i, (frame, edge) in enumerate(zip(frames, odom)):
            state = graph.append(frame, edge, epoch=state["epoch"],
                                 expected_revision=state["revision"])
            if enable and i and i % 40 == 0:
                relative = RelativeEdge(frames[0].frame_id, frame.frame_id, zero, zero,
                                        loop_sigma, attitude_sigma)
                # Independent same-station geometry here represents an oracle
                # measurement fixture, never field or appearance evidence.
                truth = {"station": poses[i].tolist(), "reference": poses[0].tolist(),
                         "frame": frame.frame_id, "passage": i}
                digest = hashlib.sha256(json.dumps(truth, sort_keys=True).encode()).hexdigest()
                proof = LoopProof(relative, "survey-fixture", digest, "independent-survey",
                                  frame.receipt_ns, 20, 1., 0.)
                state = graph.accept(proof, epoch=state["epoch"],
                                     expected_revision=state["revision"])
        controls[enable] = state

    def trajectory(state):
        return np.asarray([state["trajectory"][f.frame_id][0] for f in frames])

    def landmarks(state):
        return np.asarray([state["landmarks"][f"landmark-{i}"] for i in range(len(frames))])

    baseline, corrected = controls[False], controls[True]
    baseline_traj, corrected_traj = trajectory(baseline), trajectory(corrected)
    last_without, rmse_without = _error(baseline_traj, poses)
    last_with, rmse_with = _error(corrected_traj, poses)
    _, lm_without = _error(landmarks(baseline), poses + station)
    _, lm_with = _error(landmarks(corrected), poses + station)
    closures = len(corrected["closures"])
    same_gauge = np.array_equal(baseline_traj[0], poses[0]) and np.array_equal(corrected_traj[0], poses[0])
    checks = {"injection": last_without >= 30., "terminal": last_with <= 4.,
              "global_rmse": rmse_with <= 4., "landmark_rmse": lm_with <= 4.,
              "same_gauge": bool(same_gauge), "complete_closures": closures == 4,
              "odometry_control": not baseline["closures"]}
    return {"passed": all(checks.values()), "checks": checks, "knots": len(poses),
            "distance_m": float(np.linalg.norm(np.diff(poses, axis=0), axis=1).sum()),
            "accepted_closures": closures, "odometry_terminal_error_m": last_without,
            "closure_terminal_error_m": last_with, "odometry_rmse_m": rmse_without,
            "closure_rmse_m": rmse_with, "odometry_landmark_rmse_m": lm_without,
            "closure_landmark_rmse_m": lm_with, "gauge": corrected_traj[0].tolist(),
            "hardware_attested": False}


def main():
    result = qualify()
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
