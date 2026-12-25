#include "test_common.h"
#include "aerospatial_mapping.h"

#include <cmath>
#include <cstdint>

namespace {

double norm_diff(ASVector3 lhs, ASVector3 rhs) {
    const double dx = lhs.x - rhs.x;
    const double dy = lhs.y - rhs.y;
    const double dz = lhs.z - rhs.z;
    return std::sqrt(dx * dx + dy * dy + dz * dz);
}

void test_square_loop_closure() {
    ASPoseGraph *graph = as_pose_graph_create(16, 64);
    REQUIRE(graph != nullptr);

    /* 4-node square with accumulated drift on nodes 1..3, closed back to node 0. */
    const ASPoseGraphNode initial_nodes[4] = {
        {{0.0, 0.0, 0.0}, {0.0, 0.0, 0.0}},
        {{10.4, 0.3, -0.1}, {0.0, 0.0, 0.02}},
        {{10.6, 10.5, 0.2}, {0.0, 0.0, -0.02}},
        {{0.5, 10.6, 0.4}, {0.0, 0.0, 0.03}}
    };
    uint32_t ids[4] = {};
    for (int idx = 0; idx < 4; ++idx) {
        REQUIRE(as_pose_graph_add_node(graph, initial_nodes[idx], &ids[idx]) == AS_OK);
        REQUIRE(ids[idx] == static_cast<uint32_t>(idx));
    }

    const ASPoseGraphEdge edges[3] = {
        {0, 1, {10.0, 0.0, 0.0}, {0.0, 0.0, 0.0}, 0.2, 0.05, 0.0},
        {1, 2, {0.0, 10.0, 0.0}, {0.0, 0.0, 0.0}, 0.2, 0.05, 0.0},
        {2, 3, {-10.0, 0.0, 0.0}, {0.0, 0.0, 0.0}, 0.2, 0.05, 0.0}
    };
    for (const auto &edge : edges) {
        REQUIRE(as_pose_graph_add_edge(graph, &edge) == AS_OK);
    }

    const ASLoopClosurePolicy policy{20, 0.65, 10, 25.0};
    ASLoopEvidence bad_loop{3, 0, 5, 25, 0.80, {0.0, -10.0, 0.0}, {0.0, 0.0, 0.0}, 0.1, 0.03, 5.0};
    REQUIRE(as_pose_graph_accept_loop(graph, &policy, &bad_loop) == AS_OUTLIER_REJECTED);

    ASLoopEvidence good_loop{3, 0, 15, 32, 0.85, {0.0, -10.0, 0.0}, {0.0, 0.0, 0.0}, 0.1, 0.03, 5.0};
    REQUIRE(as_pose_graph_accept_loop(graph, &policy, &good_loop) == AS_OK);
    REQUIRE(as_pose_graph_edge_count(graph) == 4);

    const ASPoseGraphOptions opts{75, 2.5, 0, {0.0, 0.0, 0.0}};
    ASPoseGraphSolution sol{};
    REQUIRE(as_pose_graph_optimize(graph, &opts, &sol) == AS_OK);
    REQUIRE(sol.converged == 1);
    REQUIRE(sol.final_robust_cost < sol.initial_robust_cost);
    REQUIRE(sol.rms_normalized_residual < 1e-4);

    ASPoseGraphNode anchor{};
    ASPoseGraphNode corner_a{};
    ASPoseGraphNode corner_b{};
    ASPoseGraphNode corner_c{};
    REQUIRE(as_pose_graph_get_node(graph, 0, &anchor) == AS_OK);
    REQUIRE(as_pose_graph_get_node(graph, 1, &corner_a) == AS_OK);
    REQUIRE(as_pose_graph_get_node(graph, 2, &corner_b) == AS_OK);
    REQUIRE(as_pose_graph_get_node(graph, 3, &corner_c) == AS_OK);

    REQUIRE(norm_diff(anchor.translation_m, {0.0, 0.0, 0.0}) < 1e-12);
    REQUIRE(norm_diff(corner_a.translation_m, {10.0, 0.0, 0.0}) < 1e-3);
    REQUIRE(norm_diff(corner_b.translation_m, {10.0, 10.0, 0.0}) < 1e-3);
    REQUIRE(norm_diff(corner_c.translation_m, {0.0, 10.0, 0.0}) < 1e-3);

    as_pose_graph_destroy(graph);
}

void test_anchored_translation_bias_recovery() {
    ASPoseGraph *graph = as_pose_graph_create(16, 64);
    REQUIRE(graph != nullptr);

    /* True positions: 0 -> (5,0,0) -> (10,0,0), with 2s per odom step and true bias (0.25, -0.1, 0) m/s. */
    const ASPoseGraphNode init_nodes[3] = {
        {{0.0, 0.0, 0.0}, {0.0, 0.0, 0.0}},
        {{4.5, 0.2, 0.0}, {0.0, 0.0, 0.0}},
        {{9.0, 0.4, 0.0}, {0.0, 0.0, 0.0}}
    };
    for (int idx = 0; idx < 3; ++idx) {
        REQUIRE(as_pose_graph_add_node(graph, init_nodes[idx], nullptr) == AS_OK);
    }
    /* Biased odometry edges: true_delta + dt * bias = (5.5, -0.2, 0) */
    const ASPoseGraphEdge odom_first{0, 1, {5.5, -0.2, 0.0}, {0.0, 0.0, 0.0}, 0.1, 0.02, 2.0};
    const ASPoseGraphEdge odom_second{1, 2, {5.5, -0.2, 0.0}, {0.0, 0.0, 0.0}, 0.1, 0.02, 2.0};
    /* Independent loop edge (odometry_seconds == 0) tying node 0 to node 2 at true (10, 0, 0). */
    const ASPoseGraphEdge anchor_loop{0, 2, {10.0, 0.0, 0.0}, {0.0, 0.0, 0.0}, 0.05, 0.02, 0.0};

    REQUIRE(as_pose_graph_add_edge(graph, &odom_first) == AS_OK);
    REQUIRE(as_pose_graph_add_edge(graph, &odom_second) == AS_OK);
    REQUIRE(as_pose_graph_add_edge(graph, &anchor_loop) == AS_OK);

    const ASPoseGraphOptions opts{75, 2.5, 1, {0.2, -0.05, 0.0}};
    ASPoseGraphSolution sol{};
    REQUIRE(as_pose_graph_optimize(graph, &opts, &sol) == AS_OK);
    REQUIRE(sol.converged == 1);
    REQUIRE(std::abs(sol.translation_bias_mps.x - 0.25) < 1e-3);
    REQUIRE(std::abs(sol.translation_bias_mps.y - (-0.1)) < 1e-3);
    REQUIRE(std::abs(sol.translation_bias_mps.z) < 1e-3);

    as_pose_graph_destroy(graph);
}

void test_disconnected_graph_rejected() {
    ASPoseGraph *graph = as_pose_graph_create(8, 16);
    REQUIRE(graph != nullptr);
    const ASPoseGraphNode origin{{0.0, 0.0, 0.0}, {0.0, 0.0, 0.0}};
    REQUIRE(as_pose_graph_add_node(graph, origin, nullptr) == AS_OK);
    REQUIRE(as_pose_graph_add_node(graph, origin, nullptr) == AS_OK);
    REQUIRE(as_pose_graph_add_node(graph, origin, nullptr) == AS_OK);
    const ASPoseGraphEdge edge{0, 1, {1.0, 0.0, 0.0}, {0.0, 0.0, 0.0}, 0.2, 0.1, 0.0};
    REQUIRE(as_pose_graph_add_edge(graph, &edge) == AS_OK);

    const ASPoseGraphOptions opts{50, 2.5, 0, {0.0, 0.0, 0.0}};
    ASPoseGraphSolution sol{};
    REQUIRE(as_pose_graph_optimize(graph, &opts, &sol) == AS_INVALID_ARGUMENT);
    as_pose_graph_destroy(graph);
}


void test_large_sparse_pcg_loop() {
    constexpr uint32_t kNodes = 100;
    ASPoseGraph *graph = as_pose_graph_create(kNodes, kNodes + 4);
    REQUIRE(graph != nullptr);

    /* 100-node linear corridor with accumulated drift + loop closure back to anchor 0. */
    for (uint32_t i = 0; i < kNodes; ++i) {
        const double drift = 0.015 * static_cast<double>(i);
        const ASPoseGraphNode node{
            {static_cast<double>(i) + drift, 0.5 * drift, 0.0},
            {0.0, 0.0, 0.0}
        };
        REQUIRE(as_pose_graph_add_node(graph, node, nullptr) == AS_OK);
    }
    for (uint32_t i = 0; i + 1 < kNodes; ++i) {
        const ASPoseGraphEdge edge{i, i + 1, {1.0, 0.0, 0.0}, {0.0, 0.0, 0.0}, 0.2, 0.05, 0.0};
        REQUIRE(as_pose_graph_add_edge(graph, &edge) == AS_OK);
    }
    /* Close last node to anchor 0 at exact offset -(kNodes - 1). */
    const ASPoseGraphEdge loop_edge{
        kNodes - 1, 0, {-static_cast<double>(kNodes - 1), 0.0, 0.0}, {0.0, 0.0, 0.0}, 0.1, 0.02, 0.0
    };
    REQUIRE(as_pose_graph_add_edge(graph, &loop_edge) == AS_OK);

    const ASPoseGraphOptions opts{80, 2.5, 0, {0.0, 0.0, 0.0}};
    ASPoseGraphSolution sol{};
    REQUIRE(as_pose_graph_optimize(graph, &opts, &sol) == AS_OK);
    REQUIRE(sol.converged == 1);
    REQUIRE(sol.final_robust_cost < sol.initial_robust_cost);
    REQUIRE(sol.rms_normalized_residual < 1e-3);

    ASPoseGraphNode end_node{};
    REQUIRE(as_pose_graph_get_node(graph, kNodes - 1, &end_node) == AS_OK);
    REQUIRE(norm_diff(end_node.translation_m, {static_cast<double>(kNodes - 1), 0.0, 0.0}) < 1e-2);
    as_pose_graph_destroy(graph);
}

}  // namespace

int main() {
    test_square_loop_closure();
    test_anchored_translation_bias_recovery();
    test_disconnected_graph_rejected();
    test_large_sparse_pcg_loop();
    return 0;
}
