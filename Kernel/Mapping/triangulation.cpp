#include "include/aerospatial_mapping.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>

namespace {

constexpr double kPi = 3.14159265358979323846;
constexpr size_t kMaxObservations = 20000;

bool all_finite(const double *values, size_t count) noexcept {
    for (size_t idx = 0; idx < count; ++idx) {
        if (!std::isfinite(values[idx])) return false;
    }
    return true;
}

/* Compute the right singular vector corresponding to the smallest singular value
   of a rows x 4 matrix using symmetric Jacobi eigendecomposition of M^T M. */
bool smallest_right_singular_4(const double *matrix, size_t rows, double out_vec[4]) noexcept {
    double gram[4][4] = {};
    for (size_t r = 0; r < rows; ++r) {
        const double *row = matrix + r * 4;
        for (size_t i = 0; i < 4; ++i) {
            for (size_t j = i; j < 4; ++j) {
                gram[i][j] += row[i] * row[j];
            }
        }
    }
    for (size_t i = 0; i < 4; ++i) {
        for (size_t j = 0; j < i; ++j) {
            gram[i][j] = gram[j][i];
        }
    }

    double eigvecs[4][4] = {
        {1.0, 0.0, 0.0, 0.0},
        {0.0, 1.0, 0.0, 0.0},
        {0.0, 0.0, 1.0, 0.0},
        {0.0, 0.0, 0.0, 1.0}
    };

    for (int sweep = 0; sweep < 32; ++sweep) {
        double max_off = 0.0;
        size_t pivot_a = 0;
        size_t pivot_b = 1;
        for (size_t i = 0; i < 4; ++i) {
            for (size_t j = i + 1; j < 4; ++j) {
                const double val = std::abs(gram[i][j]);
                if (val > max_off) {
                    max_off = val;
                    pivot_a = i;
                    pivot_b = j;
                }
            }
        }
        if (max_off < 1e-15) break;

        const double diag_a = gram[pivot_a][pivot_a];
        const double diag_b = gram[pivot_b][pivot_b];
        const double off = gram[pivot_a][pivot_b];
        const double tau = (diag_b - diag_a) / (2.0 * off);
        const double tangent = (tau >= 0.0)
            ? (1.0 / (tau + std::sqrt(1.0 + tau * tau)))
            : (-1.0 / (-tau + std::sqrt(1.0 + tau * tau)));
        const double cosine = 1.0 / std::sqrt(1.0 + tangent * tangent);
        const double sine = tangent * cosine;

        gram[pivot_a][pivot_a] = diag_a - tangent * off;
        gram[pivot_b][pivot_b] = diag_b + tangent * off;
        gram[pivot_a][pivot_b] = 0.0;
        gram[pivot_b][pivot_a] = 0.0;

        for (size_t k = 0; k < 4; ++k) {
            if (k == pivot_a || k == pivot_b) continue;
            const double ak = gram[pivot_a][k];
            const double bk = gram[pivot_b][k];
            gram[pivot_a][k] = gram[k][pivot_a] = cosine * ak - sine * bk;
            gram[pivot_b][k] = gram[k][pivot_b] = sine * ak + cosine * bk;
        }
        for (size_t k = 0; k < 4; ++k) {
            const double va = eigvecs[k][pivot_a];
            const double vb = eigvecs[k][pivot_b];
            eigvecs[k][pivot_a] = cosine * va - sine * vb;
            eigvecs[k][pivot_b] = sine * va + cosine * vb;
        }
    }

    size_t best_col = 0;
    double best_val = gram[0][0];
    for (size_t col = 1; col < 4; ++col) {
        if (gram[col][col] < best_val) {
            best_val = gram[col][col];
            best_col = col;
        }
    }
    for (size_t r = 0; r < 4; ++r) {
        out_vec[r] = eigvecs[r][best_col];
        if (!std::isfinite(out_vec[r])) return false;
    }
    return true;
}

void project_point(const double proj[12], const ASVector3 &xyz, double out[3]) noexcept {
    out[0] = proj[0] * xyz.x + proj[1] * xyz.y + proj[2] * xyz.z + proj[3];
    out[1] = proj[4] * xyz.x + proj[5] * xyz.y + proj[6] * xyz.z + proj[7];
    out[2] = proj[8] * xyz.x + proj[9] * xyz.y + proj[10] * xyz.z + proj[11];
}

void normalize_row(double row[4]) noexcept {
    const double norm = std::sqrt(row[0] * row[0] + row[1] * row[1] +
                                  row[2] * row[2] + row[3] * row[3]);
    if (norm > 1e-15) {
        row[0] /= norm;
        row[1] /= norm;
        row[2] /= norm;
        row[3] /= norm;
    }
}

}  // namespace

extern "C" {

ASStatus as_triangulate_observations(const double *first_uv,
                                     const double *second_uv,
                                     size_t count,
                                     const double projection_first[12],
                                     const double projection_second[12],
                                     const ASTriangulationPolicy *policy,
                                     ASTriangulatedPoint *results,
                                     size_t capacity,
                                     size_t *accepted_count_out) {
    if (!first_uv || !second_uv || !projection_first || !projection_second ||
        !policy || !accepted_count_out || count == 0 || count > kMaxObservations ||
        (capacity > 0 && !results)) {
        return AS_INVALID_ARGUMENT;
    }
    *accepted_count_out = 0;

    if (!all_finite(projection_first, 12) || !all_finite(projection_second, 12) ||
        !all_finite(first_uv, count * 2) || !all_finite(second_uv, count * 2) ||
        !std::isfinite(policy->maximum_reprojection_error_px) ||
        policy->maximum_reprojection_error_px <= 0.0 ||
        !std::isfinite(policy->minimum_parallax_deg) ||
        policy->minimum_parallax_deg < 0.01 ||
        policy->minimum_parallax_deg >= 90.0) {
        return AS_INVALID_ARGUMENT;
    }

    double hom_center_first[4] = {};
    double hom_center_second[4] = {};
    if (!smallest_right_singular_4(projection_first, 3, hom_center_first) ||
        !smallest_right_singular_4(projection_second, 3, hom_center_second)) {
        return AS_OK;
    }
    if (std::abs(hom_center_first[3]) < 1e-12 || std::abs(hom_center_second[3]) < 1e-12) {
        return AS_OK;
    }

    const ASVector3 center_first{
        hom_center_first[0] / hom_center_first[3],
        hom_center_first[1] / hom_center_first[3],
        hom_center_first[2] / hom_center_first[3]
    };
    const ASVector3 center_second{
        hom_center_second[0] / hom_center_second[3],
        hom_center_second[1] / hom_center_second[3],
        hom_center_second[2] / hom_center_second[3]
    };

    const double base_dx = center_second.x - center_first.x;
    const double base_dy = center_second.y - center_first.y;
    const double base_dz = center_second.z - center_first.z;
    if (std::sqrt(base_dx * base_dx + base_dy * base_dy + base_dz * base_dz) < 1e-8) {
        return AS_OK;
    }

    size_t accepted = 0;
    for (size_t idx = 0; idx < count; ++idx) {
        const double u_first = first_uv[idx * 2];
        const double v_first = first_uv[idx * 2 + 1];
        const double u_second = second_uv[idx * 2];
        const double v_second = second_uv[idx * 2 + 1];

        double design[16];
        for (size_t col = 0; col < 4; ++col) {
            design[0 * 4 + col] = u_first * projection_first[8 + col] - projection_first[0 + col];
            design[1 * 4 + col] = v_first * projection_first[8 + col] - projection_first[4 + col];
            design[2 * 4 + col] = u_second * projection_second[8 + col] - projection_second[0 + col];
            design[3 * 4 + col] = v_second * projection_second[8 + col] - projection_second[4 + col];
        }
        normalize_row(design + 0);
        normalize_row(design + 4);
        normalize_row(design + 8);
        normalize_row(design + 12);

        double hom_xyz[4] = {};
        if (!smallest_right_singular_4(design, 4, hom_xyz)) continue;
        if (std::abs(hom_xyz[3]) <= 1e-10) continue;

        const ASVector3 xyz{
            hom_xyz[0] / hom_xyz[3],
            hom_xyz[1] / hom_xyz[3],
            hom_xyz[2] / hom_xyz[3]
        };
        if (!std::isfinite(xyz.x) || !std::isfinite(xyz.y) || !std::isfinite(xyz.z)) continue;

        double q_first[3] = {};
        double q_second[3] = {};
        project_point(projection_first, xyz, q_first);
        project_point(projection_second, xyz, q_second);
        if (q_first[2] <= 0.0 || q_second[2] <= 0.0) continue;

        const double rx_a = xyz.x - center_first.x;
        const double ry_a = xyz.y - center_first.y;
        const double rz_a = xyz.z - center_first.z;
        const double rx_b = xyz.x - center_second.x;
        const double ry_b = xyz.y - center_second.y;
        const double rz_b = xyz.z - center_second.z;
        const double norm_a = std::sqrt(rx_a * rx_a + ry_a * ry_a + rz_a * rz_a);
        const double norm_b = std::sqrt(rx_b * rx_b + ry_b * ry_b + rz_b * rz_b);
        if (norm_a <= 1e-12 || norm_b <= 1e-12) continue;

        double cos_angle = (rx_a * rx_b + ry_a * ry_b + rz_a * rz_b) / (norm_a * norm_b);
        cos_angle = std::max(-1.0, std::min(1.0, cos_angle));
        const double parallax_deg = std::acos(cos_angle) * (180.0 / kPi);
        if (parallax_deg < policy->minimum_parallax_deg) continue;

        const double err_u_a = q_first[0] / q_first[2] - u_first;
        const double err_v_a = q_first[1] / q_first[2] - v_first;
        const double err_u_b = q_second[0] / q_second[2] - u_second;
        const double err_v_b = q_second[1] / q_second[2] - v_second;
        const double reproj_a = std::sqrt(err_u_a * err_u_a + err_v_a * err_v_a);
        const double reproj_b = std::sqrt(err_u_b * err_u_b + err_v_b * err_v_b);
        const double max_reproj = std::max(reproj_a, reproj_b);
        if (max_reproj > policy->maximum_reprojection_error_px) continue;

        if (accepted < capacity) {
            results[accepted] = ASTriangulatedPoint{
                xyz,
                static_cast<uint32_t>(idx),
                parallax_deg,
                max_reproj
            };
        }
        ++accepted;
    }

    *accepted_count_out = accepted;
    return AS_OK;
}

}  // extern "C"
