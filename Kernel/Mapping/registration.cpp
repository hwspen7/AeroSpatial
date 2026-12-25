#include "include/aerospatial_mapping.h"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <vector>

namespace {

constexpr size_t kMaxRegistrationPoints = 100000;
constexpr int kRansacTrials = 65;

/* Symmetric 3x3 Jacobi eigendecomposition: A = V diag(vals) V^T. */
void jacobi_eigen_3x3(double mat[3][3], double eigvals[3], double eigvecs[3][3]) noexcept {
    for (int i = 0; i < 3; ++i) {
        for (int j = 0; j < 3; ++j) {
            eigvecs[i][j] = (i == j) ? 1.0 : 0.0;
        }
    }
    for (int sweep = 0; sweep < 32; ++sweep) {
        double max_off = 0.0;
        int row_a = 0;
        int row_b = 1;
        for (int i = 0; i < 3; ++i) {
            for (int j = i + 1; j < 3; ++j) {
                const double val = std::abs(mat[i][j]);
                if (val > max_off) {
                    max_off = val;
                    row_a = i;
                    row_b = j;
                }
            }
        }
        if (max_off < 1e-15) break;

        const double diag_a = mat[row_a][row_a];
        const double diag_b = mat[row_b][row_b];
        const double off = mat[row_a][row_b];
        const double tau = (diag_b - diag_a) / (2.0 * off);
        const double tangent = (tau >= 0.0)
            ? (1.0 / (tau + std::sqrt(1.0 + tau * tau)))
            : (-1.0 / (-tau + std::sqrt(1.0 + tau * tau)));
        const double cosine = 1.0 / std::sqrt(1.0 + tangent * tangent);
        const double sine = tangent * cosine;

        mat[row_a][row_a] = diag_a - tangent * off;
        mat[row_b][row_b] = diag_b + tangent * off;
        mat[row_a][row_b] = 0.0;
        mat[row_b][row_a] = 0.0;

        for (int k = 0; k < 3; ++k) {
            if (k == row_a || k == row_b) continue;
            const double ak = mat[row_a][k];
            const double bk = mat[row_b][k];
            mat[row_a][k] = mat[k][row_a] = cosine * ak - sine * bk;
            mat[row_b][k] = mat[k][row_b] = sine * ak + cosine * bk;
        }
        for (int k = 0; k < 3; ++k) {
            const double va = eigvecs[k][row_a];
            const double vb = eigvecs[k][row_b];
            eigvecs[k][row_a] = cosine * va - sine * vb;
            eigvecs[k][row_b] = sine * va + cosine * vb;
        }
    }
    for (int i = 0; i < 3; ++i) {
        eigvals[i] = mat[i][i];
    }
    /* Sort eigenvalues descending along with columns of eigvecs. */
    for (int i = 0; i < 2; ++i) {
        int best = i;
        for (int j = i + 1; j < 3; ++j) {
            if (eigvals[j] > eigvals[best]) best = j;
        }
        if (best != i) {
            std::swap(eigvals[i], eigvals[best]);
            for (int r = 0; r < 3; ++r) {
                std::swap(eigvecs[r][i], eigvecs[r][best]);
            }
        }
    }
}

double det3(const double mat[9]) noexcept {
    return mat[0] * (mat[4] * mat[8] - mat[5] * mat[7]) -
           mat[1] * (mat[3] * mat[8] - mat[5] * mat[6]) +
           mat[2] * (mat[3] * mat[7] - mat[4] * mat[6]);
}

/* Kabsch 3D rigid fit on an indexed subset of point correspondences. */
bool fit_subset(const double *local_xyz,
                const double *world_xyz,
                const size_t *indices,
                size_t subset_count,
                ASRigidTransform &out) noexcept {
    if (subset_count < 3) return false;
    double mean_local[3] = {0.0, 0.0, 0.0};
    double mean_world[3] = {0.0, 0.0, 0.0};
    for (size_t k = 0; k < subset_count; ++k) {
        const size_t idx = indices ? indices[k] : k;
        const double *loc = local_xyz + idx * 3;
        const double *wld = world_xyz + idx * 3;
        mean_local[0] += loc[0];
        mean_local[1] += loc[1];
        mean_local[2] += loc[2];
        mean_world[0] += wld[0];
        mean_world[1] += wld[1];
        mean_world[2] += wld[2];
    }
    const double inv_n = 1.0 / static_cast<double>(subset_count);
    for (int d = 0; d < 3; ++d) {
        mean_local[d] *= inv_n;
        mean_world[d] *= inv_n;
    }

    /* Cross-covariance H = sum (local_i - mean_local) (world_i - mean_world)^T. */
    double cov[3][3] = {};
    for (size_t k = 0; k < subset_count; ++k) {
        const size_t idx = indices ? indices[k] : k;
        const double dl[3] = {
            local_xyz[idx * 3 + 0] - mean_local[0],
            local_xyz[idx * 3 + 1] - mean_local[1],
            local_xyz[idx * 3 + 2] - mean_local[2]
        };
        const double dw[3] = {
            world_xyz[idx * 3 + 0] - mean_world[0],
            world_xyz[idx * 3 + 1] - mean_world[1],
            world_xyz[idx * 3 + 2] - mean_world[2]
        };
        for (int r = 0; r < 3; ++r) {
            for (int c = 0; c < 3; ++c) {
                cov[r][c] += dl[r] * dw[c];
            }
        }
    }

    /* Compute right singular vectors V via eigendecomposition of H^T H. */
    double hth[3][3] = {};
    for (int r = 0; r < 3; ++r) {
        for (int c = 0; c < 3; ++c) {
            double acc = 0.0;
            for (int k = 0; k < 3; ++k) {
                acc += cov[k][r] * cov[k][c];
            }
            hth[r][c] = acc;
        }
    }
    double eigvals[3] = {};
    double mat_v[3][3] = {};
    jacobi_eigen_3x3(hth, eigvals, mat_v);

    const double sing_first = std::sqrt(std::max(0.0, eigvals[0]));
    const double sing_second = std::sqrt(std::max(0.0, eigvals[1]));
    if (!std::isfinite(sing_first) || !std::isfinite(sing_second) ||
        sing_second < std::max(1e-9, sing_first * 1e-6)) {
        return false;
    }

    bool exact_identity = true;
    for (size_t k = 0; k < subset_count; ++k) {
        const size_t idx = indices ? indices[k] : k;
        if (local_xyz[idx * 3 + 0] != world_xyz[idx * 3 + 0] ||
            local_xyz[idx * 3 + 1] != world_xyz[idx * 3 + 1] ||
            local_xyz[idx * 3 + 2] != world_xyz[idx * 3 + 2]) {
            exact_identity = false;
            break;
        }
    }
    if (exact_identity) {
        for (int i = 0; i < 9; ++i) out.rotation_row_major[i] = 0.0;
        out.rotation_row_major[0] = 1.0;
        out.rotation_row_major[4] = 1.0;
        out.rotation_row_major[8] = 1.0;
        out.translation_m = ASVector3{0.0, 0.0, 0.0};
        return true;
    }

    /* Compute U columns: u_j = H v_j / sigma_j for j = 0, 1; u_2 = u_0 x u_1. */
    double mat_u[3][3] = {};
    for (int col = 0; col < 2; ++col) {
        const double sigma = (col == 0) ? sing_first : sing_second;
        for (int r = 0; r < 3; ++r) {
            double acc = 0.0;
            for (int k = 0; k < 3; ++k) {
                acc += cov[r][k] * mat_v[k][col];
            }
            mat_u[r][col] = acc / sigma;
        }
    }
    /* Ensure right-handed orthonormal U_2 = U_0 x U_1, and check V determinant sign. */
    mat_u[0][2] = mat_u[1][0] * mat_u[2][1] - mat_u[2][0] * mat_u[1][1];
    mat_u[1][2] = mat_u[2][0] * mat_u[0][1] - mat_u[0][0] * mat_u[2][1];
    mat_u[2][2] = mat_u[0][0] * mat_u[1][1] - mat_u[1][0] * mat_u[0][1];

    /* Ensure det(V) > 0 by flipping V's third column if needed. */
    double v_flat[9] = {
        mat_v[0][0], mat_v[0][1], mat_v[0][2],
        mat_v[1][0], mat_v[1][1], mat_v[1][2],
        mat_v[2][0], mat_v[2][1], mat_v[2][2]
    };
    if (det3(v_flat) < 0.0) {
        mat_v[0][2] = -mat_v[0][2];
        mat_v[1][2] = -mat_v[1][2];
        mat_v[2][2] = -mat_v[2][2];
    }

    /* Rotation R = V * U^T (proper rotation with det(R) = +1). */
    for (int r = 0; r < 3; ++r) {
        for (int c = 0; c < 3; ++c) {
            out.rotation_row_major[r * 3 + c] =
                mat_v[r][0] * mat_u[c][0] +
                mat_v[r][1] * mat_u[c][1] +
                mat_v[r][2] * mat_u[c][2];
        }
    }
    if (det3(out.rotation_row_major) < 0.0) {
        return false;
    }

    const double *rot = out.rotation_row_major;
    out.translation_m.x = mean_world[0] - (rot[0] * mean_local[0] + rot[1] * mean_local[1] + rot[2] * mean_local[2]);
    out.translation_m.y = mean_world[1] - (rot[3] * mean_local[0] + rot[4] * mean_local[1] + rot[5] * mean_local[2]);
    out.translation_m.z = mean_world[2] - (rot[6] * mean_local[0] + rot[7] * mean_local[1] + rot[8] * mean_local[2]);

    for (int i = 0; i < 9; ++i) {
        if (!std::isfinite(out.rotation_row_major[i])) return false;
    }
    return std::isfinite(out.translation_m.x) &&
           std::isfinite(out.translation_m.y) &&
           std::isfinite(out.translation_m.z);
}

uint64_t next_rand(uint64_t &state) noexcept {
    state ^= state << 13;
    state ^= state >> 7;
    state ^= state << 17;
    return state;
}

}  // namespace

extern "C" {

ASStatus as_fit_rigid_3d(const double *local_xyz,
                         const double *world_xyz,
                         size_t count,
                         ASRigidTransform *transform_out) {
    if (!local_xyz || !world_xyz || !transform_out || count < 3 || count > kMaxRegistrationPoints) {
        return AS_INVALID_ARGUMENT;
    }
    for (size_t i = 0; i < count * 3; ++i) {
        if (!std::isfinite(local_xyz[i]) || !std::isfinite(world_xyz[i])) {
            return AS_INVALID_ARGUMENT;
        }
    }
    ASRigidTransform candidate{};
    if (!fit_subset(local_xyz, world_xyz, nullptr, count, candidate)) {
        return AS_OUTLIER_REJECTED;
    }
    *transform_out = candidate;
    return AS_OK;
}

ASStatus as_register_rigid_3d(const double *local_xyz,
                              const double *world_xyz,
                              size_t count,
                              double tolerance_m,
                              uint64_t seed,
                              ASRigidRegistration *result_out,
                              uint8_t *inlier_mask_out) {
    if (!local_xyz || !world_xyz || !result_out || count < 4 || count > kMaxRegistrationPoints ||
        !std::isfinite(tolerance_m) || tolerance_m <= 0.0) {
        return AS_INVALID_ARGUMENT;
    }
    for (size_t i = 0; i < count * 3; ++i) {
        if (!std::isfinite(local_xyz[i]) || !std::isfinite(world_xyz[i])) {
            return AS_INVALID_ARGUMENT;
        }
    }

    const size_t minimum_inliers = std::max<size_t>(
        4, static_cast<size_t>(std::ceil(0.6 * static_cast<double>(count))));
    uint64_t rng_state = seed ? seed : 942ULL;

    std::vector<uint8_t> best_mask;
    std::vector<uint8_t> trial_mask;
    std::vector<size_t> inlier_indices;
    try {
        best_mask.assign(count, 0);
        trial_mask.assign(count, 0);
        inlier_indices.reserve(count);
    } catch (...) {
        return AS_INVALID_ARGUMENT;
    }

    size_t best_inliers = 0;
    double best_error_sum = 0.0;
    bool has_best = false;

    for (int trial = 0; trial < kRansacTrials; ++trial) {
        ASRigidTransform hyp{};
        bool ok = false;
        if (trial == 0) {
            ok = fit_subset(local_xyz, world_xyz, nullptr, count, hyp);
        } else {
            size_t picked[3];
            picked[0] = static_cast<size_t>(next_rand(rng_state) % count);
            do {
                picked[1] = static_cast<size_t>(next_rand(rng_state) % count);
            } while (picked[1] == picked[0]);
            do {
                picked[2] = static_cast<size_t>(next_rand(rng_state) % count);
            } while (picked[2] == picked[0] || picked[2] == picked[1]);
            ok = fit_subset(local_xyz, world_xyz, picked, 3, hyp);
        }
        if (!ok) continue;

        size_t inlier_count = 0;
        double err_sum = 0.0;
        const double *rot = hyp.rotation_row_major;
        for (size_t i = 0; i < count; ++i) {
            const double lx = local_xyz[i * 3 + 0];
            const double ly = local_xyz[i * 3 + 1];
            const double lz = local_xyz[i * 3 + 2];
            const double rx = rot[0] * lx + rot[1] * ly + rot[2] * lz + hyp.translation_m.x - world_xyz[i * 3 + 0];
            const double ry = rot[3] * lx + rot[4] * ly + rot[5] * lz + hyp.translation_m.y - world_xyz[i * 3 + 1];
            const double rz = rot[6] * lx + rot[7] * ly + rot[8] * lz + hyp.translation_m.z - world_xyz[i * 3 + 2];
            const double dist = std::sqrt(rx * rx + ry * ry + rz * rz);
            if (dist <= tolerance_m) {
                trial_mask[i] = 1;
                ++inlier_count;
                err_sum += dist;
            } else {
                trial_mask[i] = 0;
            }
        }
        if (!has_best || inlier_count > best_inliers ||
            (inlier_count == best_inliers && err_sum < best_error_sum)) {
            has_best = true;
            best_inliers = inlier_count;
            best_error_sum = err_sum;
            best_mask = trial_mask;
        }
        if (inlier_count == count) break;
    }

    if (!has_best || best_inliers < minimum_inliers) {
        return AS_OUTLIER_REJECTED;
    }

    ASRigidTransform final_tf{};
    double rms_sq_sum = 0.0;
    size_t final_inliers = 0;

    for (int pass = 0; pass < 2; ++pass) {
        inlier_indices.clear();
        for (size_t i = 0; i < count; ++i) {
            if (best_mask[i]) inlier_indices.push_back(i);
        }
        if (inlier_indices.size() < minimum_inliers ||
            !fit_subset(local_xyz, world_xyz, inlier_indices.data(), inlier_indices.size(), final_tf)) {
            return AS_OUTLIER_REJECTED;
        }
        final_inliers = 0;
        rms_sq_sum = 0.0;
        const double *rot = final_tf.rotation_row_major;
        for (size_t i = 0; i < count; ++i) {
            const double lx = local_xyz[i * 3 + 0];
            const double ly = local_xyz[i * 3 + 1];
            const double lz = local_xyz[i * 3 + 2];
            const double rx = rot[0] * lx + rot[1] * ly + rot[2] * lz + final_tf.translation_m.x - world_xyz[i * 3 + 0];
            const double ry = rot[3] * lx + rot[4] * ly + rot[5] * lz + final_tf.translation_m.y - world_xyz[i * 3 + 1];
            const double rz = rot[6] * lx + rot[7] * ly + rot[8] * lz + final_tf.translation_m.z - world_xyz[i * 3 + 2];
            const double dist_sq = rx * rx + ry * ry + rz * rz;
            if (std::sqrt(dist_sq) <= tolerance_m) {
                best_mask[i] = 1;
                ++final_inliers;
                rms_sq_sum += dist_sq;
            } else {
                best_mask[i] = 0;
            }
        }
        if (final_inliers < minimum_inliers) {
            return AS_OUTLIER_REJECTED;
        }
    }

    if (inlier_mask_out) {
        for (size_t i = 0; i < count; ++i) {
            inlier_mask_out[i] = best_mask[i];
        }
    }
    result_out->transform = final_tf;
    result_out->inlier_count = static_cast<uint32_t>(final_inliers);
    result_out->rms_error_m = std::sqrt(rms_sq_sum / static_cast<double>(final_inliers));
    return AS_OK;
}

}  // extern "C"
