#include "include/aerospatial_mapping.h"

#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <iomanip>
#include <iostream>
#include <vector>

int main(int argc, char **argv) {
    const long iterations = argc > 1 ? std::strtol(argv[1], nullptr, 10) : 50;
    if (iterations < 1 || iterations > 100000) {
        std::cerr << "invalid iteration count\n";
        return 2;
    }

    using clock = std::chrono::steady_clock;

    /* 1. 24-node SE(3) pose graph optimization benchmark. */
    const auto pg_start = clock::now();
    double last_rms = 0.0;
    for (long run = 0; run < iterations; ++run) {
        ASPoseGraph *graph = as_pose_graph_create(32, 64);
        if (!graph) return 3;
        for (uint32_t i = 0; i < 24; ++i) {
            const ASPoseGraphNode node{{static_cast<double>(i) * 1.05, static_cast<double>(i) * 0.02, 0.0},
                                       {0.0, 0.0, 0.01}};
            if (as_pose_graph_add_node(graph, node, nullptr) != AS_OK) return 4;
        }
        for (uint32_t i = 0; i < 23; ++i) {
            const ASPoseGraphEdge edge{i, i + 1, {1.0, 0.0, 0.0}, {0.0, 0.0, 0.0}, 0.2, 0.05, 0.0};
            if (as_pose_graph_add_edge(graph, &edge) != AS_OK) return 5;
        }
        const ASPoseGraphEdge loop{23, 0, {-23.0, 0.0, 0.0}, {0.0, 0.0, 0.0}, 0.1, 0.02, 0.0};
        if (as_pose_graph_add_edge(graph, &loop) != AS_OK) return 6;
        const ASPoseGraphOptions opts{75, 2.5, 0, {0.0, 0.0, 0.0}};
        ASPoseGraphSolution sol{};
        if (as_pose_graph_optimize(graph, &opts, &sol) != AS_OK || !sol.converged) return 7;
        last_rms = sol.rms_normalized_residual;
        as_pose_graph_destroy(graph);
    }
    const double pg_ms = std::chrono::duration<double, std::milli>(clock::now() - pg_start).count() / iterations;

    /* 2. 60-point 3D RANSAC rigid registration benchmark. */
    std::vector<double> local_pts(60 * 3);
    std::vector<double> world_pts(60 * 3);
    for (size_t i = 0; i < 60; ++i) {
        const double x = static_cast<double>(i % 10) - 4.5;
        const double y = static_cast<double>((i / 10) % 6) - 2.5;
        const double z = static_cast<double>(i % 5) * 0.4;
        local_pts[i * 3 + 0] = x;
        local_pts[i * 3 + 1] = y;
        local_pts[i * 3 + 2] = z;
        world_pts[i * 3 + 0] = -y + 2.5;
        world_pts[i * 3 + 1] = x - 1.0;
        world_pts[i * 3 + 2] = z + 0.75;
        if (i >= 52) world_pts[i * 3 + 0] += 5.0;
    }
    const auto reg_start = clock::now();
    ASRigidRegistration reg{};
    for (long run = 0; run < iterations * 10; ++run) {
        if (as_register_rigid_3d(local_pts.data(), world_pts.data(), 60, 0.05, 942, &reg, nullptr) != AS_OK) {
            return 8;
        }
    }
    const double reg_ms = std::chrono::duration<double, std::milli>(clock::now() - reg_start).count() / (iterations * 10);

    std::cout << std::setprecision(6)
              << "{\"operation\":\"native_mapping_kernel\",\"iterations\":" << iterations
              << ",\"pose_graph_24_ms\":" << pg_ms
              << ",\"pose_graph_rms\":" << last_rms
              << ",\"rigid_ransac_60_ms\":" << reg_ms
              << ",\"rigid_inliers\":" << reg.inlier_count << "}\n";
    return 0;
}
