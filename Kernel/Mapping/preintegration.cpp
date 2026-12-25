#include "include/aerospatial_mapping.h"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>

namespace {

constexpr size_t kMaxImuBuffer = 200000;
constexpr size_t kMaxUsedIntervals = 512;
constexpr int64_t kMaxSpanNs = 500000000LL;
constexpr int64_t kMaxGapNs = 50000000LL;
constexpr double kBiasStep = 1e-5;
constexpr double kPi = 3.14159265358979323846;

struct Quat {
    double x;
    double y;
    double z;
    double w;
};

Quat rotvec_to_quat(double rx, double ry, double rz) noexcept {
    const double angle_sq = rx * rx + ry * ry + rz * rz;
    const double angle = std::sqrt(angle_sq);
    double half_scale = 0.0;
    double cos_half = 1.0;
    if (angle < 1e-8) {
        half_scale = 0.5 - angle_sq / 48.0;
        cos_half = 1.0 - angle_sq / 8.0;
    } else {
        const double half = 0.5 * angle;
        half_scale = std::sin(half) / angle;
        cos_half = std::cos(half);
    }
    return Quat{rx * half_scale, ry * half_scale, rz * half_scale, cos_half};
}

Quat quat_mul(const Quat &lhs, const Quat &rhs) noexcept {
    return Quat{
        lhs.w * rhs.x + lhs.x * rhs.w + lhs.y * rhs.z - lhs.z * rhs.y,
        lhs.w * rhs.y - lhs.x * rhs.z + lhs.y * rhs.w + lhs.z * rhs.x,
        lhs.w * rhs.z + lhs.x * rhs.y - lhs.y * rhs.x + lhs.z * rhs.w,
        lhs.w * rhs.w - lhs.x * rhs.x - lhs.y * rhs.y - lhs.z * rhs.z
    };
}

void quat_rotate(const Quat &q, double vx, double vy, double vz,
                 double &ox, double &oy, double &oz) noexcept {
    const double tx = 2.0 * (q.y * vz - q.z * vy);
    const double ty = 2.0 * (q.z * vx - q.x * vz);
    const double tz = 2.0 * (q.x * vy - q.y * vx);
    ox = vx + q.w * tx + (q.y * tz - q.z * ty);
    oy = vy + q.w * ty + (q.z * tx - q.x * tz);
    oz = vz + q.w * tz + (q.x * ty - q.y * tx);
}

void quat_to_rotvec(Quat q, double out[3]) noexcept {
    const double norm = std::sqrt(q.x * q.x + q.y * q.y + q.z * q.z + q.w * q.w);
    if (norm > 0.0) {
        q.x /= norm;
        q.y /= norm;
        q.z /= norm;
        q.w /= norm;
    }
    if (q.w < 0.0) {
        q.x = -q.x;
        q.y = -q.y;
        q.z = -q.z;
        q.w = -q.w;
    }
    const double sin_half = std::sqrt(q.x * q.x + q.y * q.y + q.z * q.z);
    const double angle = 2.0 * std::atan2(sin_half, q.w);
    if (sin_half < 1e-10) {
        out[0] = 2.0 * q.x;
        out[1] = 2.0 * q.y;
        out[2] = 2.0 * q.z;
    } else {
        const double scale = angle / sin_half;
        out[0] = q.x * scale;
        out[1] = q.y * scale;
        out[2] = q.z * scale;
    }
    (void)kPi;
}

void integrate_single(const int64_t *timestamps_ns,
                      const double *imu_samples,
                      const size_t *used_indices,
                      const double *step_seconds,
                      size_t used_count,
                      const double bias[6],
                      double state_out[9]) noexcept {
    (void)timestamps_ns;
    Quat orient{0.0, 0.0, 0.0, 1.0};
    double pos_x = 0.0, pos_y = 0.0, pos_z = 0.0;
    double vel_x = 0.0, vel_y = 0.0, vel_z = 0.0;

    for (size_t k = 0; k < used_count; ++k) {
        const size_t sample_idx = used_indices[k] + 1;
        const double *row = imu_samples + sample_idx * 6;
        const double dt = step_seconds[k];

        const double ax = row[0] - bias[0];
        const double ay = row[1] - bias[1];
        const double az = row[2] - bias[2];
        const double gx = row[3] - bias[3];
        const double gy = row[4] - bias[4];
        const double gz = row[5] - bias[5];

        const Quat half_q = rotvec_to_quat(0.5 * gx * dt, 0.5 * gy * dt, 0.5 * gz * dt);
        const Quat full_q = rotvec_to_quat(gx * dt, gy * dt, gz * dt);
        const Quat mid_q = quat_mul(orient, half_q);
        orient = quat_mul(orient, full_q);

        double acc_x = 0.0, acc_y = 0.0, acc_z = 0.0;
        quat_rotate(mid_q, ax, ay, az, acc_x, acc_y, acc_z);

        const double dv_x = acc_x * dt;
        const double dv_y = acc_y * dt;
        const double dv_z = acc_z * dt;

        pos_x += (vel_x + 0.5 * dv_x) * dt;
        pos_y += (vel_y + 0.5 * dv_y) * dt;
        pos_z += (vel_z + 0.5 * dv_z) * dt;

        vel_x += dv_x;
        vel_y += dv_y;
        vel_z += dv_z;
    }

    state_out[0] = pos_x;
    state_out[1] = pos_y;
    state_out[2] = pos_z;
    state_out[3] = vel_x;
    state_out[4] = vel_y;
    state_out[5] = vel_z;
    quat_to_rotvec(orient, state_out + 6);
}

}  // namespace

extern "C" {

ASStatus as_imu_preintegrate(const int64_t *timestamps_ns,
                             const double *imu_samples,
                             size_t count,
                             int64_t start_ns,
                             int64_t end_ns,
                             const double bias[6],
                             ASImuPreintegration *out) {
    if (!timestamps_ns || !imu_samples || !bias || !out ||
        count < 2 || count > kMaxImuBuffer) {
        return AS_INVALID_ARGUMENT;
    }
    for (int i = 0; i < 6; ++i) {
        if (!std::isfinite(bias[i])) return AS_INVALID_ARGUMENT;
    }
    if (timestamps_ns[0] <= 0 || timestamps_ns[0] > start_ns ||
        timestamps_ns[count - 1] < end_ns || end_ns <= start_ns ||
        (end_ns - start_ns) > kMaxSpanNs) {
        return AS_INVALID_ARGUMENT;
    }

    size_t used_indices[kMaxUsedIntervals];
    double step_seconds[kMaxUsedIntervals];
    size_t used_count = 0;

    for (size_t i = 0; i + 1 < count; ++i) {
        const int64_t t_left = timestamps_ns[i];
        const int64_t t_right = timestamps_ns[i + 1];
        if (t_right <= t_left) {
            return AS_OUT_OF_ORDER;
        }
        const int64_t clamped_end = std::min(t_right, end_ns);
        const int64_t clamped_start = std::max(t_left, start_ns);
        if (clamped_end > clamped_start) {
            if ((t_right - t_left) > kMaxGapNs || used_count >= kMaxUsedIntervals) {
                return AS_INVALID_ARGUMENT;
            }
            const double *row = imu_samples + (i + 1) * 6;
            for (int k = 0; k < 6; ++k) {
                if (!std::isfinite(row[k])) return AS_INVALID_ARGUMENT;
            }
            used_indices[used_count] = i;
            step_seconds[used_count] = static_cast<double>(clamped_end - clamped_start) * 1e-9;
            ++used_count;
        }
    }
    if (used_count == 0) {
        return AS_INVALID_ARGUMENT;
    }

    double base_state[9] = {};
    integrate_single(timestamps_ns, imu_samples, used_indices, step_seconds, used_count, bias, base_state);

    for (int k = 0; k < 3; ++k) {
        out->delta_position_m[k] = base_state[k];
        out->delta_velocity_mps[k] = base_state[3 + k];
        out->delta_rotation_rad[k] = base_state[6 + k];
    }

    double perturbed_bias[6];
    for (int col = 0; col < 6; ++col) {
        for (int j = 0; j < 6; ++j) perturbed_bias[j] = bias[j];
        perturbed_bias[col] += kBiasStep;
        double pert_state[9] = {};
        integrate_single(timestamps_ns, imu_samples, used_indices, step_seconds, used_count,
                         perturbed_bias, pert_state);
        for (int row = 0; row < 9; ++row) {
            out->jacobian_bias[row * 6 + col] = (pert_state[row] - base_state[row]) / kBiasStep;
        }
    }

    out->duration_s = static_cast<double>(end_ns - start_ns) * 1e-9;
    out->sample_count = static_cast<uint32_t>(used_count);
    return AS_OK;
}

}  // extern "C"
