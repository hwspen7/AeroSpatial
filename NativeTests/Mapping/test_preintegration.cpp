#include "test_common.h"
#include "aerospatial_mapping.h"

#include <cmath>
#include <cstdint>

int main() {
    /* Constant specific force (1.0, 0.0, 0.0) m/s^2 and zero gyro over 0.2 s (20 steps @ 100 Hz). */
    constexpr size_t kCount = 21;
    int64_t stamps[kCount];
    double imu[kCount * 6];
    for (size_t i = 0; i < kCount; ++i) {
        stamps[i] = 1000000000LL + static_cast<int64_t>(i) * 10000000LL;
        imu[i * 6 + 0] = 1.0;
        imu[i * 6 + 1] = 0.0;
        imu[i * 6 + 2] = 0.0;
        imu[i * 6 + 3] = 0.0;
        imu[i * 6 + 4] = 0.0;
        imu[i * 6 + 5] = 0.0;
    }

    const double zero_bias[6] = {0.0, 0.0, 0.0, 0.0, 0.0, 0.0};
    ASImuPreintegration result{};
    REQUIRE(as_imu_preintegrate(stamps, imu, kCount, stamps[0], stamps[kCount - 1], zero_bias, &result) == AS_OK);
    REQUIRE(result.sample_count == 20);
    REQUIRE(std::abs(result.duration_s - 0.2) < 1e-12);
    /* Analytic: dx = 0.5 * a * t^2 = 0.02 m, dv = a * t = 0.2 m/s, drot = 0. */
    REQUIRE(std::abs(result.delta_position_m[0] - 0.02) < 1e-9);
    REQUIRE(std::abs(result.delta_velocity_mps[0] - 0.2) < 1e-9);
    REQUIRE(std::abs(result.delta_rotation_rad[2]) < 1e-12);
    /* Jacobian d(pos_x)/d(ba_x) = -0.5 * t^2 = -0.02, d(vel_x)/d(ba_x) = -t = -0.2. */
    REQUIRE(std::abs(result.jacobian_bias[0 * 6 + 0] - (-0.02)) < 1e-6);
    REQUIRE(std::abs(result.jacobian_bias[3 * 6 + 0] - (-0.2)) < 1e-6);
    /* Jacobian d(rot_z)/d(bg_z) = -t = -0.2. */
    REQUIRE(std::abs(result.jacobian_bias[8 * 6 + 5] - (-0.2)) < 1e-6);

    /* Reject excessive inertial gap (> 50 ms). */
    stamps[10] += 60000000LL;
    for (size_t i = 11; i < kCount; ++i) stamps[i] += 60000000LL;
    REQUIRE(as_imu_preintegrate(stamps, imu, kCount, stamps[0], stamps[kCount - 1], zero_bias, &result) == AS_INVALID_ARGUMENT);

    return 0;
}
