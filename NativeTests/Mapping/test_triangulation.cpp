#include "test_common.h"
#include "aerospatial_mapping.h"

#include <cmath>
#include <cstddef>

int main() {
    /* Stereo camera pair: fx=fy=500, cx=320, cy=240, baseline 1.0 m along +X. */
    const double proj_first[12] = {
        500.0, 0.0, 320.0, 0.0,
        0.0, 500.0, 240.0, 0.0,
        0.0,   0.0,   1.0, 0.0
    };
    const double proj_second[12] = {
        500.0, 0.0, 320.0, -500.0,
        0.0, 500.0, 240.0,    0.0,
        0.0,   0.0,   1.0,    0.0
    };

    /* True 3D points:
       0: (0.5, -0.4, 5.0) -> valid, good parallax (~11.4 deg)
       1: (0.0,  0.0, 500.0) -> rejected by minimum parallax (0.11 deg < 1.0 deg)
       2: corrupted observation -> rejected by reprojection gate
       3: (-1.0, 0.8, 8.0) -> valid */
    const double first_uv[8] = {
        500.0 * 0.5 / 5.0 + 320.0,  500.0 * (-0.4) / 5.0 + 240.0,
        320.0,                       240.0,
        370.0,                       200.0,
        500.0 * (-1.0) / 8.0 + 320.0, 500.0 * 0.8 / 8.0 + 240.0
    };
    const double second_uv[8] = {
        500.0 * (0.5 - 1.0) / 5.0 + 320.0,  500.0 * (-0.4) / 5.0 + 240.0,
        500.0 * (-1.0) / 500.0 + 320.0,      240.0,
        290.0,                               290.0,
        500.0 * (-1.0 - 1.0) / 8.0 + 320.0,  500.0 * 0.8 / 8.0 + 240.0
    };

    const ASTriangulationPolicy policy{2.0, 1.0};
    ASTriangulatedPoint out[4] = {};
    size_t accepted = 0;

    REQUIRE(as_triangulate_observations(
        first_uv, second_uv, 4, proj_first, proj_second, &policy, out, 4, &accepted) == AS_OK);
    REQUIRE(accepted == 2);
    REQUIRE(out[0].source_index == 0);
    REQUIRE(std::abs(out[0].xyz_m.x - 0.5) < 1e-6);
    REQUIRE(std::abs(out[0].xyz_m.y - (-0.4)) < 1e-6);
    REQUIRE(std::abs(out[0].xyz_m.z - 5.0) < 1e-6);
    REQUIRE(out[0].reprojection_error_px < 1e-6);
    REQUIRE(out[0].parallax_deg > 10.0);

    REQUIRE(out[1].source_index == 3);
    REQUIRE(std::abs(out[1].xyz_m.x - (-1.0)) < 1e-6);
    REQUIRE(std::abs(out[1].xyz_m.y - 0.8) < 1e-6);
    REQUIRE(std::abs(out[1].xyz_m.z - 8.0) < 1e-6);

    /* Identical projection matrices (zero baseline) must yield 0 accepted points cleanly. */
    REQUIRE(as_triangulate_observations(
        first_uv, first_uv, 4, proj_first, proj_first, &policy, out, 4, &accepted) == AS_OK);
    REQUIRE(accepted == 0);

    /* Invalid policy rejected. */
    const ASTriangulationPolicy bad_policy{0.0, 1.0};
    REQUIRE(as_triangulate_observations(
        first_uv, second_uv, 4, proj_first, proj_second, &bad_policy, out, 4, &accepted) == AS_INVALID_ARGUMENT);

    return 0;
}
