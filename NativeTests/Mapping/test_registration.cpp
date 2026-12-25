#include "test_common.h"
#include "aerospatial_mapping.h"

#include <cmath>
#include <cstdint>

int main() {
    /* Known 90-degree yaw rotation around Z + translation (2.5, -1.0, 0.75). */
    const double true_rot[9] = {
        0.0, -1.0, 0.0,
        1.0,  0.0, 0.0,
        0.0,  0.0, 1.0
    };
    const ASVector3 true_t{2.5, -1.0, 0.75};

    const double local_pts[10 * 3] = {
        0.0, 0.0, 0.0,
        1.0, 0.0, 0.0,
        0.0, 2.0, 0.0,
        0.0, 0.0, 1.5,
        1.5, 1.2, 0.5,
        -1.0, 0.8, 1.1,
        2.0, -0.5, 0.3,
        -0.5, -1.5, 0.9,
        0.7, 1.8, -0.4,
        -1.2, -0.7, 1.6
    };
    double world_pts[10 * 3] = {};
    for (int i = 0; i < 10; ++i) {
        const double lx = local_pts[i * 3 + 0];
        const double ly = local_pts[i * 3 + 1];
        const double lz = local_pts[i * 3 + 2];
        world_pts[i * 3 + 0] = true_rot[0] * lx + true_rot[1] * ly + true_rot[2] * lz + true_t.x;
        world_pts[i * 3 + 1] = true_rot[3] * lx + true_rot[4] * ly + true_rot[5] * lz + true_t.y;
        world_pts[i * 3 + 2] = true_rot[6] * lx + true_rot[7] * ly + true_rot[8] * lz + true_t.z;
    }

    /* 1. Exact Kabsch fit on clean points. */
    ASRigidTransform exact_tf{};
    REQUIRE(as_fit_rigid_3d(local_pts, world_pts, 10, &exact_tf) == AS_OK);
    for (int i = 0; i < 9; ++i) {
        REQUIRE(std::abs(exact_tf.rotation_row_major[i] - true_rot[i]) < 1e-6);
    }
    REQUIRE(std::abs(exact_tf.translation_m.x - true_t.x) < 1e-6);
    REQUIRE(std::abs(exact_tf.translation_m.y - true_t.y) < 1e-6);
    REQUIRE(std::abs(exact_tf.translation_m.z - true_t.z) < 1e-6);

    /* 2. RANSAC registration with 2 gross outliers out of 10 (80% inliers >= 60%). */
    world_pts[8 * 3 + 0] += 5.0;
    world_pts[9 * 3 + 2] -= 4.0;
    ASRigidRegistration reg{};
    uint8_t mask[10] = {};
    REQUIRE(as_register_rigid_3d(local_pts, world_pts, 10, 0.05, 942, &reg, mask) == AS_OK);
    REQUIRE(reg.inlier_count == 8);
    REQUIRE(reg.rms_error_m < 1e-6);
    for (int i = 0; i < 8; ++i) REQUIRE(mask[i] == 1);
    REQUIRE(mask[8] == 0);
    REQUIRE(mask[9] == 0);
    for (int i = 0; i < 9; ++i) {
        REQUIRE(std::abs(reg.transform.rotation_row_major[i] - true_rot[i]) < 1e-6);
    }

    /* 3. Collinear points rejected by Kabsch fit. */
    const double collinear[4 * 3] = {
        0.0, 0.0, 0.0,
        1.0, 0.0, 0.0,
        2.0, 0.0, 0.0,
        3.0, 0.0, 0.0
    };
    REQUIRE(as_fit_rigid_3d(collinear, collinear, 4, &exact_tf) == AS_OUTLIER_REJECTED);

    /* 4. Excessive outliers (5/10 = 50% < 60%) rejected by RANSAC consensus gate. */
    world_pts[5 * 3 + 1] += 6.0;
    world_pts[6 * 3 + 0] -= 7.0;
    world_pts[7 * 3 + 2] += 8.0;
    REQUIRE(as_register_rigid_3d(local_pts, world_pts, 10, 0.05, 942, &reg, mask) == AS_OUTLIER_REJECTED);

    /* 5. Identical non-degenerate point clouds yield exact identity with zero rounding drift. */
    ASRigidTransform id_tf{};
    REQUIRE(as_fit_rigid_3d(local_pts, local_pts, 10, &id_tf) == AS_OK);
    REQUIRE(id_tf.rotation_row_major[0] == 1.0 && id_tf.rotation_row_major[4] == 1.0 &&
            id_tf.rotation_row_major[8] == 1.0);
    REQUIRE(id_tf.rotation_row_major[1] == 0.0 && id_tf.rotation_row_major[2] == 0.0 &&
            id_tf.rotation_row_major[3] == 0.0 && id_tf.rotation_row_major[5] == 0.0 &&
            id_tf.rotation_row_major[6] == 0.0 && id_tf.rotation_row_major[7] == 0.0);
    REQUIRE(id_tf.translation_m.x == 0.0 && id_tf.translation_m.y == 0.0 && id_tf.translation_m.z == 0.0);

    ASRigidRegistration id_reg{};
    REQUIRE(as_register_rigid_3d(local_pts, local_pts, 10, 0.05, 942, &id_reg, mask) == AS_OK);
    REQUIRE(id_reg.inlier_count == 10);
    REQUIRE(id_reg.rms_error_m == 0.0);
    REQUIRE(id_reg.transform.translation_m.x == 0.0 &&
            id_reg.transform.translation_m.y == 0.0 &&
            id_reg.transform.translation_m.z == 0.0);

    return 0;
}
