#include "include/aerospatial_mapping.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <mutex>
#include <new>
#include <queue>
#include <vector>

namespace {

constexpr uint32_t kMinNodes = 2;
constexpr uint32_t kMaxNodes = 1000;
constexpr uint32_t kMinEdges = 1;
constexpr uint32_t kMaxEdges = 20000;
constexpr size_t kDenseNodeThreshold = 32;
constexpr double kPi = 3.14159265358979323846;

struct Mat3 {
    double m[9];
};

bool is_finite_vec(const ASVector3 &vec) noexcept {
    return std::isfinite(vec.x) && std::isfinite(vec.y) && std::isfinite(vec.z);
}

Mat3 rotvec_to_matrix(const ASVector3 &rotvec) noexcept {
    const double theta_sq = rotvec.x * rotvec.x + rotvec.y * rotvec.y + rotvec.z * rotvec.z;
    const double theta = std::sqrt(theta_sq);
    double coeff_a = 0.0;
    double coeff_b = 0.0;
    if (theta < 1e-8) {
        coeff_a = 1.0 - theta_sq / 6.0 + (theta_sq * theta_sq) / 120.0;
        coeff_b = 0.5 - theta_sq / 24.0 + (theta_sq * theta_sq) / 720.0;
    } else {
        coeff_a = std::sin(theta) / theta;
        coeff_b = (1.0 - std::cos(theta)) / theta_sq;
    }
    const double wx = rotvec.x;
    const double wy = rotvec.y;
    const double wz = rotvec.z;
    Mat3 out{};
    out.m[0] = 1.0 - coeff_b * (wy * wy + wz * wz);
    out.m[1] = -coeff_a * wz + coeff_b * wx * wy;
    out.m[2] = coeff_a * wy + coeff_b * wx * wz;
    out.m[3] = coeff_a * wz + coeff_b * wx * wy;
    out.m[4] = 1.0 - coeff_b * (wx * wx + wz * wz);
    out.m[5] = -coeff_a * wx + coeff_b * wy * wz;
    out.m[6] = -coeff_a * wy + coeff_b * wx * wz;
    out.m[7] = coeff_a * wx + coeff_b * wy * wz;
    out.m[8] = 1.0 - coeff_b * (wx * wx + wy * wy);
    return out;
}

ASVector3 matrix_to_rotvec(const Mat3 &rot) noexcept {
    const double trace = rot.m[0] + rot.m[4] + rot.m[8];
    const double cos_angle = std::max(-1.0, std::min(1.0, 0.5 * (trace - 1.0)));
    const double rx = rot.m[7] - rot.m[5];
    const double ry = rot.m[2] - rot.m[6];
    const double rz = rot.m[3] - rot.m[1];
    const double sin_norm = 0.5 * std::sqrt(rx * rx + ry * ry + rz * rz);
    const double theta = std::atan2(sin_norm, cos_angle);

    if (theta < 1e-8) {
        const double scale = 0.5 * (1.0 + (theta * theta) / 6.0);
        return ASVector3{scale * rx, scale * ry, scale * rz};
    }
    if (kPi - theta < 1e-4) {
        double axis_x = std::sqrt(std::max(0.0, 0.5 * (rot.m[0] + 1.0)));
        double axis_y = std::sqrt(std::max(0.0, 0.5 * (rot.m[4] + 1.0)));
        double axis_z = std::sqrt(std::max(0.0, 0.5 * (rot.m[8] + 1.0)));
        if (axis_x >= axis_y && axis_x >= axis_z) {
            if (rx < 0.0) axis_x = -axis_x;
            axis_y = (rot.m[1] + rot.m[3]) / (4.0 * axis_x);
            axis_z = (rot.m[2] + rot.m[6]) / (4.0 * axis_x);
        } else if (axis_y >= axis_x && axis_y >= axis_z) {
            if (ry < 0.0) axis_y = -axis_y;
            axis_x = (rot.m[1] + rot.m[3]) / (4.0 * axis_y);
            axis_z = (rot.m[5] + rot.m[7]) / (4.0 * axis_y);
        } else {
            if (rz < 0.0) axis_z = -axis_z;
            axis_x = (rot.m[2] + rot.m[6]) / (4.0 * axis_z);
            axis_y = (rot.m[5] + rot.m[7]) / (4.0 * axis_z);
        }
        const double norm = std::sqrt(axis_x * axis_x + axis_y * axis_y + axis_z * axis_z);
        if (norm > 1e-12) {
            const double scale = theta / norm;
            return ASVector3{scale * axis_x, scale * axis_y, scale * axis_z};
        }
    }
    const double scale = theta / (2.0 * sin_norm);
    return ASVector3{scale * rx, scale * ry, scale * rz};
}

Mat3 transpose_mat3(const Mat3 &mat) noexcept {
    return Mat3{{
        mat.m[0], mat.m[3], mat.m[6],
        mat.m[1], mat.m[4], mat.m[7],
        mat.m[2], mat.m[5], mat.m[8]
    }};
}

Mat3 multiply_mat3(const Mat3 &lhs, const Mat3 &rhs) noexcept {
    Mat3 out{};
    for (int r = 0; r < 3; ++r) {
        for (int c = 0; c < 3; ++c) {
            out.m[r * 3 + c] = lhs.m[r * 3 + 0] * rhs.m[0 * 3 + c] +
                               lhs.m[r * 3 + 1] * rhs.m[1 * 3 + c] +
                               lhs.m[r * 3 + 2] * rhs.m[2 * 3 + c];
        }
    }
    return out;
}

ASVector3 apply_transpose_mat3(const Mat3 &mat, const ASVector3 &vec) noexcept {
    return ASVector3{
        mat.m[0] * vec.x + mat.m[3] * vec.y + mat.m[6] * vec.z,
        mat.m[1] * vec.x + mat.m[4] * vec.y + mat.m[7] * vec.z,
        mat.m[2] * vec.x + mat.m[5] * vec.y + mat.m[8] * vec.z
    };
}

void edge_residual(const ASPoseGraphNode &node_first,
                   const ASPoseGraphNode &node_second,
                   const ASPoseGraphEdge &edge,
                   const Mat3 &edge_rot_inv,
                   bool use_bias,
                   const ASVector3 &bias_mps,
                   double out_res[6]) noexcept {
    const Mat3 rot_first = rotvec_to_matrix(node_first.rotation_vector_rad);
    const Mat3 rot_second = rotvec_to_matrix(node_second.rotation_vector_rad);
    ASVector3 spatial_delta{
        node_second.translation_m.x - node_first.translation_m.x,
        node_second.translation_m.y - node_first.translation_m.y,
        node_second.translation_m.z - node_first.translation_m.z
    };
    if (use_bias && edge.odometry_seconds > 0.0) {
        spatial_delta.x += edge.odometry_seconds * bias_mps.x;
        spatial_delta.y += edge.odometry_seconds * bias_mps.y;
        spatial_delta.z += edge.odometry_seconds * bias_mps.z;
    }
    const ASVector3 local_delta = apply_transpose_mat3(rot_first, spatial_delta);
    out_res[0] = (local_delta.x - edge.translation_first_m.x) / edge.translation_std_m;
    out_res[1] = (local_delta.y - edge.translation_first_m.y) / edge.translation_std_m;
    out_res[2] = (local_delta.z - edge.translation_first_m.z) / edge.translation_std_m;

    const Mat3 rel_rot = multiply_mat3(transpose_mat3(rot_first), rot_second);
    const Mat3 err_rot = multiply_mat3(edge_rot_inv, rel_rot);
    const ASVector3 rot_err = matrix_to_rotvec(err_rot);
    out_res[3] = rot_err.x / edge.rotation_std_rad;
    out_res[4] = rot_err.y / edge.rotation_std_rad;
    out_res[5] = rot_err.z / edge.rotation_std_rad;
}

double huber_weight(double abs_r, double scale) noexcept {
    if (abs_r <= scale) return 1.0;
    return scale / abs_r;
}

double huber_loss(double abs_r, double scale) noexcept {
    if (abs_r <= scale) return abs_r * abs_r;
    return scale * scale + 2.0 * scale * (abs_r - scale);
}

bool cholesky_factor(double *mat, size_t dim) noexcept {
    for (size_t i = 0; i < dim; ++i) {
        for (size_t j = 0; j <= i; ++j) {
            double sum = mat[i * dim + j];
            for (size_t k = 0; k < j; ++k) {
                sum -= mat[i * dim + k] * mat[j * dim + k];
            }
            if (i == j) {
                if (!std::isfinite(sum) || sum <= 1e-18) return false;
                mat[i * dim + j] = std::sqrt(sum);
            } else {
                mat[i * dim + j] = sum / mat[j * dim + j];
            }
        }
    }
    return true;
}

void cholesky_solve_factored(const double *chol, double *rhs, size_t dim) noexcept {
    for (size_t i = 0; i < dim; ++i) {
        double sum = rhs[i];
        for (size_t k = 0; k < i; ++k) {
            sum -= chol[i * dim + k] * rhs[k];
        }
        rhs[i] = sum / chol[i * dim + i];
    }
    for (size_t idx = dim; idx > 0; --idx) {
        const size_t i = idx - 1;
        double sum = rhs[i];
        for (size_t k = i + 1; k < dim; ++k) {
            sum -= chol[k * dim + i] * rhs[k];
        }
        rhs[i] = sum / chol[i * dim + i];
    }
}

bool solve_spd_cholesky(std::vector<double> &mat, std::vector<double> &rhs, size_t dim) noexcept {
    if (!cholesky_factor(mat.data(), dim)) return false;
    cholesky_solve_factored(mat.data(), rhs.data(), dim);
    return true;
}

struct EdgeJacobian {
    size_t col_indices[15];
    size_t active_cols = 0;
    double weights[6];
    double jac[6][15];
};

bool solve_sparse_pcg(const std::vector<EdgeJacobian> &edge_jacs,
                      const std::vector<double> &node_blocks,
                      const double bias_block[9],
                      const std::vector<double> &diag_entries,
                      const std::vector<double> &gradient,
                      size_t node_count,
                      bool use_bias,
                      double lambda,
                      std::vector<double> &step_out) {
    const size_t free_nodes = node_count - 1;
    const size_t node_vars = 6 * free_nodes;
    const size_t total_vars = node_vars + (use_bias ? 3 : 0);

    /* Factorize 6x6 diagonal blocks (and 3x3 bias block) for Block-Jacobi preconditioning. */
    std::vector<double> chol_nodes = node_blocks;
    for (size_t n = 0; n < free_nodes; ++n) {
        double *blk = chol_nodes.data() + n * 36;
        for (size_t d = 0; d < 6; ++d) {
            const double diag = std::max(blk[d * 6 + d], 1.0);
            blk[d * 6 + d] += lambda * diag;
        }
        if (!cholesky_factor(blk, 6)) return false;
    }
    double chol_bias[9] = {};
    if (use_bias) {
        for (int i = 0; i < 9; ++i) chol_bias[i] = bias_block[i];
        for (int d = 0; d < 3; ++d) {
            const double diag = std::max(chol_bias[d * 3 + d], 1.0);
            chol_bias[d * 3 + d] += lambda * diag;
        }
        if (!cholesky_factor(chol_bias, 3)) return false;
    }

    auto apply_precond = [&](const std::vector<double> &in_vec, std::vector<double> &out_vec) {
        std::copy(in_vec.begin(), in_vec.end(), out_vec.begin());
        for (size_t n = 0; n < free_nodes; ++n) {
            cholesky_solve_factored(chol_nodes.data() + n * 36, out_vec.data() + n * 6, 6);
        }
        if (use_bias) {
            cholesky_solve_factored(chol_bias, out_vec.data() + node_vars, 3);
        }
    };

    auto apply_hessian = [&](const std::vector<double> &vec, std::vector<double> &out_vec) {
        for (size_t i = 0; i < total_vars; ++i) {
            out_vec[i] = lambda * std::max(diag_entries[i], 1.0) * vec[i];
        }
        for (const auto &ej : edge_jacs) {
            double tmp[6] = {0.0, 0.0, 0.0, 0.0, 0.0, 0.0};
            for (size_t a = 0; a < ej.active_cols; ++a) {
                const double val = vec[ej.col_indices[a]];
                for (int r = 0; r < 6; ++r) {
                    tmp[r] += ej.jac[r][a] * val;
                }
            }
            for (int r = 0; r < 6; ++r) tmp[r] *= ej.weights[r];
            for (size_t a = 0; a < ej.active_cols; ++a) {
                double acc = 0.0;
                for (int r = 0; r < 6; ++r) {
                    acc += ej.jac[r][a] * tmp[r];
                }
                out_vec[ej.col_indices[a]] += acc;
            }
        }
    };

    step_out.assign(total_vars, 0.0);
    std::vector<double> residual(total_vars);
    double rhs_norm_sq = 0.0;
    for (size_t i = 0; i < total_vars; ++i) {
        residual[i] = -gradient[i];
        rhs_norm_sq += residual[i] * residual[i];
    }
    if (rhs_norm_sq < 1e-24) return true;

    std::vector<double> z_vec(total_vars);
    apply_precond(residual, z_vec);
    std::vector<double> direction = z_vec;
    std::vector<double> mat_dir(total_vars);

    double rz_old = 0.0;
    for (size_t i = 0; i < total_vars; ++i) rz_old += residual[i] * z_vec[i];
    if (!std::isfinite(rz_old) || rz_old <= 0.0) return false;

    const size_t max_cg_iters = std::min<size_t>(std::max<size_t>(total_vars * 2, 64), 300);
    const double tol_sq = 1e-10 * rhs_norm_sq;

    for (size_t iter = 0; iter < max_cg_iters; ++iter) {
        apply_hessian(direction, mat_dir);
        double denom = 0.0;
        for (size_t i = 0; i < total_vars; ++i) denom += direction[i] * mat_dir[i];
        if (!std::isfinite(denom) || denom <= 1e-24) break;

        const double alpha = rz_old / denom;
        double res_norm_sq = 0.0;
        for (size_t i = 0; i < total_vars; ++i) {
            step_out[i] += alpha * direction[i];
            residual[i] -= alpha * mat_dir[i];
            res_norm_sq += residual[i] * residual[i];
        }
        if (!std::isfinite(res_norm_sq)) return false;
        if (res_norm_sq <= tol_sq) break;

        apply_precond(residual, z_vec);
        double rz_new = 0.0;
        for (size_t i = 0; i < total_vars; ++i) rz_new += residual[i] * z_vec[i];
        if (!std::isfinite(rz_new) || rz_new <= 0.0) break;

        const double beta = rz_new / rz_old;
        for (size_t i = 0; i < total_vars; ++i) {
            direction[i] = z_vec[i] + beta * direction[i];
        }
        rz_old = rz_new;
    }
    return true;
}


ASVector3 apply_mat3_warm(const Mat3 &mat, const ASVector3 &vec) noexcept {
    return ASVector3{
        mat.m[0] * vec.x + mat.m[1] * vec.y + mat.m[2] * vec.z,
        mat.m[3] * vec.x + mat.m[4] * vec.y + mat.m[5] * vec.z,
        mat.m[6] * vec.x + mat.m[7] * vec.y + mat.m[8] * vec.z
    };
}

/* Matrix-free CG warm start on the anchored weighted translation Laplacian. */
void warm_start_translations(const std::vector<ASPoseGraphEdge> &edges,
                             std::vector<ASPoseGraphNode> &nodes,
                             bool use_bias,
                             const ASVector3 &bias_seed) {
    const size_t node_count = nodes.size();
    const size_t free_nodes = node_count - 1;
    std::vector<double> rhs_x(free_nodes, 0.0);
    std::vector<double> rhs_y(free_nodes, 0.0);
    std::vector<double> rhs_z(free_nodes, 0.0);
    std::vector<double> diag(free_nodes, 0.0);

    for (const auto &edge : edges) {
        const double inv_var = 1.0 / (edge.translation_std_m * edge.translation_std_m);
        const Mat3 rot_first = rotvec_to_matrix(nodes[edge.first_node].rotation_vector_rad);
        ASVector3 world_delta = apply_mat3_warm(rot_first, edge.translation_first_m);
        if (use_bias && edge.odometry_seconds > 0.0) {
            world_delta.x -= edge.odometry_seconds * bias_seed.x;
            world_delta.y -= edge.odometry_seconds * bias_seed.y;
            world_delta.z -= edge.odometry_seconds * bias_seed.z;
        }
        if (edge.first_node == 0) {
            world_delta.x += nodes[0].translation_m.x;
            world_delta.y += nodes[0].translation_m.y;
            world_delta.z += nodes[0].translation_m.z;
        }
        if (edge.second_node == 0) {
            world_delta.x -= nodes[0].translation_m.x;
            world_delta.y -= nodes[0].translation_m.y;
            world_delta.z -= nodes[0].translation_m.z;
        }
        if (edge.first_node > 0) {
            const size_t idx = edge.first_node - 1;
            diag[idx] += inv_var;
            rhs_x[idx] -= world_delta.x * inv_var;
            rhs_y[idx] -= world_delta.y * inv_var;
            rhs_z[idx] -= world_delta.z * inv_var;
        }
        if (edge.second_node > 0) {
            const size_t idx = edge.second_node - 1;
            diag[idx] += inv_var;
            rhs_x[idx] += world_delta.x * inv_var;
            rhs_y[idx] += world_delta.y * inv_var;
            rhs_z[idx] += world_delta.z * inv_var;
        }
    }

    auto solve_axis = [&](const std::vector<double> &rhs, int axis) {
        std::vector<double> sol(free_nodes);
        for (size_t i = 0; i < free_nodes; ++i) {
            const auto &tr = nodes[i + 1].translation_m;
            sol[i] = (axis == 0) ? tr.x : ((axis == 1) ? tr.y : tr.z);
        }
        auto apply_lap = [&](const std::vector<double> &in_v, std::vector<double> &out_v) {
            std::fill(out_v.begin(), out_v.end(), 0.0);
            for (const auto &edge : edges) {
                const double inv_var = 1.0 / (edge.translation_std_m * edge.translation_std_m);
                const double val_a = edge.first_node > 0 ? in_v[edge.first_node - 1] : 0.0;
                const double val_b = edge.second_node > 0 ? in_v[edge.second_node - 1] : 0.0;
                const double diff = (val_b - val_a) * inv_var;
                if (edge.first_node > 0) out_v[edge.first_node - 1] -= diff;
                if (edge.second_node > 0) out_v[edge.second_node - 1] += diff;
            }
        };
        std::vector<double> lap_x(free_nodes);
        apply_lap(sol, lap_x);
        std::vector<double> res(free_nodes);
        std::vector<double> z_vec(free_nodes);
        double rhs_sq = 0.0;
        double rz_old = 0.0;
        for (size_t i = 0; i < free_nodes; ++i) {
            res[i] = rhs[i] - lap_x[i];
            rhs_sq += rhs[i] * rhs[i];
            z_vec[i] = res[i] / std::max(diag[i], 1e-12);
            rz_old += res[i] * z_vec[i];
        }
        if (!std::isfinite(rz_old) || rz_old <= 1e-24) return;
        std::vector<double> dir = z_vec;
        std::vector<double> mat_dir(free_nodes);
        const size_t max_it = std::min<size_t>(free_nodes * 2 + 20, 400);
        const double tol_sq = 1e-12 * std::max(rhs_sq, 1.0);
        for (size_t it = 0; it < max_it; ++it) {
            apply_lap(dir, mat_dir);
            double denom = 0.0;
            for (size_t i = 0; i < free_nodes; ++i) denom += dir[i] * mat_dir[i];
            if (!std::isfinite(denom) || denom <= 1e-24) break;
            const double alpha = rz_old / denom;
            double res_sq = 0.0;
            for (size_t i = 0; i < free_nodes; ++i) {
                sol[i] += alpha * dir[i];
                res[i] -= alpha * mat_dir[i];
                res_sq += res[i] * res[i];
            }
            if (!std::isfinite(res_sq) || res_sq <= tol_sq) break;
            double rz_new = 0.0;
            for (size_t i = 0; i < free_nodes; ++i) {
                z_vec[i] = res[i] / std::max(diag[i], 1e-12);
                rz_new += res[i] * z_vec[i];
            }
            if (!std::isfinite(rz_new) || rz_new <= 0.0) break;
            const double beta = rz_new / rz_old;
            for (size_t i = 0; i < free_nodes; ++i) dir[i] = z_vec[i] + beta * dir[i];
            rz_old = rz_new;
        }
        for (size_t i = 0; i < free_nodes; ++i) {
            if (!std::isfinite(sol[i])) return;
        }
        for (size_t i = 0; i < free_nodes; ++i) {
            if (axis == 0) nodes[i + 1].translation_m.x = sol[i];
            else if (axis == 1) nodes[i + 1].translation_m.y = sol[i];
            else nodes[i + 1].translation_m.z = sol[i];
        }
    };

    solve_axis(rhs_x, 0);
    solve_axis(rhs_y, 1);
    solve_axis(rhs_z, 2);
}

}  // namespace

struct ASPoseGraph {
    mutable std::mutex lock;
    uint32_t maximum_nodes = 0;
    uint32_t maximum_edges = 0;
    std::vector<ASPoseGraphNode> nodes;
    std::vector<ASPoseGraphEdge> edges;
};

extern "C" {

ASPoseGraph *as_pose_graph_create(uint32_t maximum_nodes, uint32_t maximum_edges) {
    if (maximum_nodes < kMinNodes || maximum_nodes > kMaxNodes ||
        maximum_edges < kMinEdges || maximum_edges > kMaxEdges) {
        return nullptr;
    }
    auto *graph = new (std::nothrow) ASPoseGraph();
    if (!graph) return nullptr;
    graph->maximum_nodes = maximum_nodes;
    graph->maximum_edges = maximum_edges;
    return graph;
}

void as_pose_graph_destroy(ASPoseGraph *graph) {
    delete graph;
}

ASStatus as_pose_graph_add_node(ASPoseGraph *graph,
                                ASPoseGraphNode initial_pose,
                                uint32_t *node_index_out) {
    if (!graph || !is_finite_vec(initial_pose.translation_m) ||
        !is_finite_vec(initial_pose.rotation_vector_rad)) {
        return AS_INVALID_ARGUMENT;
    }
    std::lock_guard<std::mutex> guard(graph->lock);
    if (graph->nodes.size() >= graph->maximum_nodes) {
        return AS_INVALID_ARGUMENT;
    }
    try {
        const uint32_t assigned = static_cast<uint32_t>(graph->nodes.size());
        graph->nodes.push_back(initial_pose);
        if (node_index_out) *node_index_out = assigned;
    } catch (...) {
        return AS_INVALID_ARGUMENT;
    }
    return AS_OK;
}

ASStatus as_pose_graph_add_edge(ASPoseGraph *graph, const ASPoseGraphEdge *edge) {
    if (!graph || !edge) return AS_INVALID_ARGUMENT;
    if (edge->first_node == edge->second_node ||
        !is_finite_vec(edge->translation_first_m) ||
        !is_finite_vec(edge->rotation_first_to_second_rad) ||
        !std::isfinite(edge->translation_std_m) || edge->translation_std_m <= 0.0 ||
        edge->translation_std_m > 1000.0 ||
        !std::isfinite(edge->rotation_std_rad) || edge->rotation_std_rad <= 0.0 ||
        edge->rotation_std_rad > 10.0 ||
        !std::isfinite(edge->odometry_seconds) || edge->odometry_seconds < 0.0) {
        return AS_INVALID_ARGUMENT;
    }
    std::lock_guard<std::mutex> guard(graph->lock);
    if (edge->first_node >= graph->nodes.size() ||
        edge->second_node >= graph->nodes.size() ||
        graph->edges.size() >= graph->maximum_edges) {
        return AS_INVALID_ARGUMENT;
    }
    try {
        graph->edges.push_back(*edge);
    } catch (...) {
        return AS_INVALID_ARGUMENT;
    }
    return AS_OK;
}

ASStatus as_pose_graph_accept_loop(ASPoseGraph *graph,
                                   const ASLoopClosurePolicy *policy,
                                   const ASLoopEvidence *evidence) {
    if (!graph || !policy || !evidence) return AS_INVALID_ARGUMENT;
    if (policy->minimum_inliers < 8 ||
        !std::isfinite(policy->minimum_inlier_ratio) ||
        policy->minimum_inlier_ratio <= 0.0 || policy->minimum_inlier_ratio > 1.0 ||
        policy->minimum_frame_separation < 1 ||
        !std::isfinite(policy->maximum_time_uncertainty_ms) ||
        policy->maximum_time_uncertainty_ms <= 0.0 ||
        policy->maximum_time_uncertainty_ms > 1000.0) {
        return AS_INVALID_ARGUMENT;
    }
    if (evidence->first_node == evidence->second_node ||
        evidence->geometric_inliers < policy->minimum_inliers ||
        !std::isfinite(evidence->geometric_inlier_ratio) ||
        evidence->geometric_inlier_ratio < policy->minimum_inlier_ratio ||
        evidence->frame_separation < policy->minimum_frame_separation ||
        !std::isfinite(evidence->capture_time_uncertainty_ms) ||
        evidence->capture_time_uncertainty_ms > policy->maximum_time_uncertainty_ms ||
        !std::isfinite(evidence->position_std_m) || evidence->position_std_m <= 0.0 ||
        evidence->position_std_m > 100.0 ||
        !std::isfinite(evidence->angle_std_rad) || evidence->angle_std_rad <= 0.0 ||
        evidence->angle_std_rad > 3.0) {
        return AS_OUTLIER_REJECTED;
    }
    const ASPoseGraphEdge edge{
        evidence->first_node,
        evidence->second_node,
        evidence->translation_first_m,
        evidence->rotation_first_to_second_rad,
        evidence->position_std_m,
        evidence->angle_std_rad,
        0.0
    };
    return as_pose_graph_add_edge(graph, &edge);
}

ASStatus as_pose_graph_optimize(ASPoseGraph *graph,
                                const ASPoseGraphOptions *options,
                                ASPoseGraphSolution *solution_out) {
    if (!graph || !options || !solution_out) return AS_INVALID_ARGUMENT;
    if (options->maximum_iterations < 5 || options->maximum_iterations > 500 ||
        !std::isfinite(options->huber_scale) || options->huber_scale <= 0.0) {
        return AS_INVALID_ARGUMENT;
    }
    const bool use_bias = options->estimate_translation_bias != 0;
    if (use_bias && !is_finite_vec(options->bias_seed_mps)) {
        return AS_INVALID_ARGUMENT;
    }

    std::lock_guard<std::mutex> guard(graph->lock);
    const size_t node_count = graph->nodes.size();
    const size_t edge_count = graph->edges.size();
    if (node_count < 2 || edge_count == 0) {
        return AS_INVALID_ARGUMENT;
    }

    if (use_bias) {
        bool has_positive = false;
        bool has_zero = false;
        for (const auto &edge : graph->edges) {
            if (edge.odometry_seconds > 0.0) has_positive = true;
            else has_zero = true;
        }
        if (!has_positive || !has_zero) {
            return AS_INVALID_ARGUMENT;
        }
    }

    /* Verify connectivity from anchor node 0. */
    std::vector<std::vector<uint32_t>> adjacency(node_count);
    for (const auto &edge : graph->edges) {
        adjacency[edge.first_node].push_back(edge.second_node);
        adjacency[edge.second_node].push_back(edge.first_node);
    }
    std::vector<uint8_t> visited(node_count, 0);
    std::queue<uint32_t> bfs;
    visited[0] = 1;
    bfs.push(0);
    size_t visited_count = 1;
    while (!bfs.empty()) {
        const uint32_t cur = bfs.front();
        bfs.pop();
        for (uint32_t nxt : adjacency[cur]) {
            if (!visited[nxt]) {
                visited[nxt] = 1;
                ++visited_count;
                bfs.push(nxt);
            }
        }
    }
    if (visited_count != node_count) {
        return AS_INVALID_ARGUMENT;
    }

    std::vector<Mat3> edge_rot_inv(edge_count);
    for (size_t e = 0; e < edge_count; ++e) {
        edge_rot_inv[e] = transpose_mat3(rotvec_to_matrix(graph->edges[e].rotation_first_to_second_rad));
    }

    const size_t free_nodes = node_count - 1;
    const size_t node_vars = 6 * free_nodes;
    const size_t total_vars = node_vars + (use_bias ? 3 : 0);
    const bool use_dense = (node_count <= kDenseNodeThreshold);

    std::vector<ASPoseGraphNode> state = graph->nodes;
    ASVector3 bias_mps = use_bias ? options->bias_seed_mps : ASVector3{0.0, 0.0, 0.0};

    auto evaluate_cost = [&](const std::vector<ASPoseGraphNode> &nodes,
                             const ASVector3 &bias_val,
                             double &rms_out) -> double {
        double cost = 0.0;
        double sum_sq = 0.0;
        double res[6];
        for (size_t e = 0; e < edge_count; ++e) {
            const auto &edge = graph->edges[e];
            edge_residual(nodes[edge.first_node], nodes[edge.second_node],
                          edge, edge_rot_inv[e], use_bias, bias_val, res);
            for (int k = 0; k < 6; ++k) {
                sum_sq += res[k] * res[k];
                cost += huber_loss(std::abs(res[k]), options->huber_scale);
            }
        }
        rms_out = std::sqrt(sum_sq / static_cast<double>(edge_count * 6));
        return cost;
    };

    double initial_rms = 0.0;
    const double original_cost = evaluate_cost(state, ASVector3{0.0, 0.0, 0.0}, initial_rms);
    double current_rms = initial_rms;
    double current_cost = use_bias ? evaluate_cost(state, bias_mps, current_rms) : original_cost;
    if (use_bias && (!std::isfinite(current_cost) || current_cost > original_cost)) {
        bias_mps = ASVector3{0.0, 0.0, 0.0};
        current_cost = original_cost;
        current_rms = initial_rms;
    }
    if (node_count > 12) {
        std::vector<ASPoseGraphNode> warm = state;
        warm_start_translations(graph->edges, warm, use_bias, bias_mps);
        double warm_rms = 0.0;
        const double warm_cost = evaluate_cost(warm, bias_mps, warm_rms);
        if (std::isfinite(warm_cost) && warm_cost < current_cost) {
            state = std::move(warm);
            current_cost = warm_cost;
            current_rms = warm_rms;
        }
    }

    auto set_param = [](ASPoseGraphNode &node, int idx, double val) noexcept {
        if (idx == 0) node.translation_m.x = val;
        else if (idx == 1) node.translation_m.y = val;
        else if (idx == 2) node.translation_m.z = val;
        else if (idx == 3) node.rotation_vector_rad.x = val;
        else if (idx == 4) node.rotation_vector_rad.y = val;
        else node.rotation_vector_rad.z = val;
    };
    auto get_param = [](const ASPoseGraphNode &node, int idx) noexcept -> double {
        if (idx == 0) return node.translation_m.x;
        if (idx == 1) return node.translation_m.y;
        if (idx == 2) return node.translation_m.z;
        if (idx == 3) return node.rotation_vector_rad.x;
        if (idx == 4) return node.rotation_vector_rad.y;
        return node.rotation_vector_rad.z;
    };

    double lambda = 1e-3;
    uint32_t iterations_done = 0;
    bool converged = false;
    const double fd_step = 1e-6;

    std::vector<double> gradient;
    std::vector<double> step_vec;
    std::vector<double> hessian;
    std::vector<double> system_mat;
    std::vector<EdgeJacobian> edge_jacs;
    std::vector<double> node_blocks;
    std::vector<double> diag_entries;

    try {
        gradient.resize(total_vars);
        step_vec.resize(total_vars);
        if (use_dense) {
            hessian.resize(total_vars * total_vars);
            system_mat.resize(total_vars * total_vars);
        } else {
            edge_jacs.resize(edge_count);
            node_blocks.resize(free_nodes * 36);
            diag_entries.resize(total_vars);
        }
    } catch (...) {
        return AS_INVALID_ARGUMENT;
    }

    for (uint32_t iter = 0; iter < options->maximum_iterations; ++iter) {
        std::fill(gradient.begin(), gradient.end(), 0.0);
        double bias_block[9] = {};
        if (use_dense) {
            std::fill(hessian.begin(), hessian.end(), 0.0);
        } else {
            std::fill(node_blocks.begin(), node_blocks.end(), 0.0);
            std::fill(diag_entries.begin(), diag_entries.end(), 0.0);
        }

        for (size_t e = 0; e < edge_count; ++e) {
            const auto &edge = graph->edges[e];
            double res_base[6];
            edge_residual(state[edge.first_node], state[edge.second_node],
                          edge, edge_rot_inv[e], use_bias, bias_mps, res_base);

            EdgeJacobian local_ej{};
            for (int r = 0; r < 6; ++r) {
                local_ej.weights[r] = huber_weight(std::abs(res_base[r]), options->huber_scale);
            }

            auto add_node_jacobian = [&](uint32_t node_idx, bool is_first) {
                if (node_idx == 0) return;
                const size_t base_col = 6 * (node_idx - 1);
                ASPoseGraphNode probe = state[node_idx];
                for (int k = 0; k < 6; ++k) {
                    const double orig = get_param(probe, k);
                    double res_plus[6];
                    double res_minus[6];
                    set_param(probe, k, orig + fd_step);
                    if (is_first) {
                        edge_residual(probe, state[edge.second_node], edge, edge_rot_inv[e], use_bias, bias_mps, res_plus);
                    } else {
                        edge_residual(state[edge.first_node], probe, edge, edge_rot_inv[e], use_bias, bias_mps, res_plus);
                    }
                    set_param(probe, k, orig - fd_step);
                    if (is_first) {
                        edge_residual(probe, state[edge.second_node], edge, edge_rot_inv[e], use_bias, bias_mps, res_minus);
                    } else {
                        edge_residual(state[edge.first_node], probe, edge, edge_rot_inv[e], use_bias, bias_mps, res_minus);
                    }
                    set_param(probe, k, orig);
                    local_ej.col_indices[local_ej.active_cols] = base_col + static_cast<size_t>(k);
                    for (int r = 0; r < 6; ++r) {
                        local_ej.jac[r][local_ej.active_cols] = (res_plus[r] - res_minus[r]) / (2.0 * fd_step);
                    }
                    ++local_ej.active_cols;
                }
            };

            add_node_jacobian(edge.first_node, true);
            add_node_jacobian(edge.second_node, false);

            if (use_bias && edge.odometry_seconds > 0.0) {
                const Mat3 rot_first = rotvec_to_matrix(state[edge.first_node].rotation_vector_rad);
                const double factor = edge.odometry_seconds / edge.translation_std_m;
                for (int k = 0; k < 3; ++k) {
                    local_ej.col_indices[local_ej.active_cols] = node_vars + static_cast<size_t>(k);
                    local_ej.jac[0][local_ej.active_cols] = rot_first.m[k * 3 + 0] * factor;
                    local_ej.jac[1][local_ej.active_cols] = rot_first.m[k * 3 + 1] * factor;
                    local_ej.jac[2][local_ej.active_cols] = rot_first.m[k * 3 + 2] * factor;
                    local_ej.jac[3][local_ej.active_cols] = 0.0;
                    local_ej.jac[4][local_ej.active_cols] = 0.0;
                    local_ej.jac[5][local_ej.active_cols] = 0.0;
                    ++local_ej.active_cols;
                }
            }

            for (size_t a = 0; a < local_ej.active_cols; ++a) {
                const size_t ca = local_ej.col_indices[a];
                double g_acc = 0.0;
                for (int r = 0; r < 6; ++r) {
                    g_acc += local_ej.jac[r][a] * local_ej.weights[r] * res_base[r];
                }
                gradient[ca] += g_acc;

                if (use_dense) {
                    for (size_t b = a; b < local_ej.active_cols; ++b) {
                        const size_t cb = local_ej.col_indices[b];
                        double h_acc = 0.0;
                        for (int r = 0; r < 6; ++r) {
                            h_acc += local_ej.jac[r][a] * local_ej.weights[r] * local_ej.jac[r][b];
                        }
                        hessian[ca * total_vars + cb] += h_acc;
                        if (ca != cb) {
                            hessian[cb * total_vars + ca] += h_acc;
                        }
                    }
                } else {
                    for (size_t b = a; b < local_ej.active_cols; ++b) {
                        const size_t cb = local_ej.col_indices[b];
                        if (ca == cb) {
                            double d_acc = 0.0;
                            for (int r = 0; r < 6; ++r) {
                                d_acc += local_ej.jac[r][a] * local_ej.weights[r] * local_ej.jac[r][a];
                            }
                            diag_entries[ca] += d_acc;
                        }
                        if (ca < node_vars && cb < node_vars && (ca / 6) == (cb / 6)) {
                            const size_t blk_idx = ca / 6;
                            const size_t la = ca % 6;
                            const size_t lb = cb % 6;
                            double h_acc = 0.0;
                            for (int r = 0; r < 6; ++r) {
                                h_acc += local_ej.jac[r][a] * local_ej.weights[r] * local_ej.jac[r][b];
                            }
                            node_blocks[blk_idx * 36 + la * 6 + lb] += h_acc;
                            if (la != lb) {
                                node_blocks[blk_idx * 36 + lb * 6 + la] += h_acc;
                            }
                        } else if (ca >= node_vars && cb >= node_vars) {
                            const size_t la = ca - node_vars;
                            const size_t lb = cb - node_vars;
                            double h_acc = 0.0;
                            for (int r = 0; r < 6; ++r) {
                                h_acc += local_ej.jac[r][a] * local_ej.weights[r] * local_ej.jac[r][b];
                            }
                            bias_block[la * 3 + lb] += h_acc;
                            if (la != lb) {
                                bias_block[lb * 3 + la] += h_acc;
                            }
                        }
                    }
                }
            }
            if (!use_dense) {
                edge_jacs[e] = local_ej;
            }
        }

        double grad_inf = 0.0;
        for (double val : gradient) {
            grad_inf = std::max(grad_inf, std::abs(val));
        }
        if (grad_inf < 1e-8) {
            converged = true;
            break;
        }

        bool step_accepted = false;
        for (int attempt = 0; attempt < 8; ++attempt) {
            bool solved = false;
            if (use_dense) {
                std::copy(hessian.begin(), hessian.end(), system_mat.begin());
                for (size_t i = 0; i < total_vars; ++i) {
                    const double diag = std::max(system_mat[i * total_vars + i], 1.0);
                    system_mat[i * total_vars + i] += lambda * diag;
                    step_vec[i] = -gradient[i];
                }
                solved = solve_spd_cholesky(system_mat, step_vec, total_vars);
            } else {
                solved = solve_sparse_pcg(edge_jacs, node_blocks, bias_block, diag_entries,
                                          gradient, node_count, use_bias, lambda, step_vec);
            }
            if (!solved) {
                lambda = std::min(lambda * 10.0, 1e9);
                continue;
            }

            std::vector<ASPoseGraphNode> candidate = state;
            for (size_t n = 1; n < node_count; ++n) {
                const size_t base = 6 * (n - 1);
                candidate[n].translation_m.x += step_vec[base + 0];
                candidate[n].translation_m.y += step_vec[base + 1];
                candidate[n].translation_m.z += step_vec[base + 2];
                candidate[n].rotation_vector_rad.x += step_vec[base + 3];
                candidate[n].rotation_vector_rad.y += step_vec[base + 4];
                candidate[n].rotation_vector_rad.z += step_vec[base + 5];
            }
            ASVector3 candidate_bias = bias_mps;
            if (use_bias) {
                candidate_bias.x += step_vec[node_vars + 0];
                candidate_bias.y += step_vec[node_vars + 1];
                candidate_bias.z += step_vec[node_vars + 2];
            }

            double cand_rms = 0.0;
            const double cand_cost = evaluate_cost(candidate, candidate_bias, cand_rms);
            if (std::isfinite(cand_cost) && cand_cost <= current_cost + 1e-12) {
                const double improvement = current_cost - cand_cost;
                double step_norm = 0.0;
                for (double val : step_vec) step_norm += val * val;
                step_norm = std::sqrt(step_norm);

                state = std::move(candidate);
                bias_mps = candidate_bias;
                current_cost = cand_cost;
                current_rms = cand_rms;
                lambda = std::max(lambda * 0.3, 1e-9);
                step_accepted = true;
                ++iterations_done;

                if (step_norm < 1e-8 || improvement < 1e-10 * std::max(1.0, current_cost)) {
                    converged = true;
                }
                break;
            }
            lambda = std::min(lambda * 10.0, 1e9);
        }

        if (converged || !step_accepted) {
            if (!step_accepted && grad_inf < 1e-4) converged = true;
            break;
        }
    }

    const bool ok = std::isfinite(current_rms) && std::isfinite(original_cost) &&
                    std::isfinite(current_cost) && current_cost <= original_cost + 1e-9;
    if (ok) {
        graph->nodes = std::move(state);
    }

    solution_out->rms_normalized_residual = current_rms;
    solution_out->initial_robust_cost = original_cost;
    solution_out->final_robust_cost = current_cost;
    solution_out->iterations = iterations_done;
    solution_out->converged = (ok && (converged || current_cost < original_cost)) ? 1 : 0;
    solution_out->translation_bias_mps = bias_mps;
    return AS_OK;
}

ASStatus as_pose_graph_get_node(const ASPoseGraph *graph,
                                uint32_t node_index,
                                ASPoseGraphNode *pose_out) {
    if (!graph || !pose_out) return AS_INVALID_ARGUMENT;
    std::lock_guard<std::mutex> guard(graph->lock);
    if (node_index >= graph->nodes.size()) return AS_INVALID_ARGUMENT;
    *pose_out = graph->nodes[node_index];
    return AS_OK;
}

uint32_t as_pose_graph_node_count(const ASPoseGraph *graph) {
    if (!graph) return 0;
    std::lock_guard<std::mutex> guard(graph->lock);
    return static_cast<uint32_t>(graph->nodes.size());
}

uint32_t as_pose_graph_edge_count(const ASPoseGraph *graph) {
    if (!graph) return 0;
    std::lock_guard<std::mutex> guard(graph->lock);
    return static_cast<uint32_t>(graph->edges.size());
}

}  // extern "C"
