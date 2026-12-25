#include "test_common.h"
#include "aerospatial_mapping.h"

#include <cmath>
#include <cstdint>

int main() {
    /* 30 well-distributed matches across a 640x480 frame with 6x4 grid and ~4 px parallax. */
    constexpr size_t kCount = 30;
    double first_uv[kCount * 2];
    double second_uv[kCount * 2];
    uint8_t mask[kCount];

    for (size_t i = 0; i < kCount; ++i) {
        const size_t col = i % 6;
        const size_t row = (i / 6) % 4;
        first_uv[i * 2 + 0] = static_cast<double>(col) * 100.0 + 40.0;
        first_uv[i * 2 + 1] = static_cast<double>(row) * 110.0 + 40.0;
        second_uv[i * 2 + 0] = first_uv[i * 2 + 0] + 3.0;
        second_uv[i * 2 + 1] = first_uv[i * 2 + 1] + 4.0;
        mask[i] = 1;
    }

    const ASVisualSupportPolicy policy{640, 480, 6, 4, 25, 6};
    ASVisualSupportReport report{};
    REQUIRE(as_visual_spatial_support(first_uv, second_uv, mask, kCount, &policy, &report) == AS_OK);
    REQUIRE(report.acceptable == 1);
    REQUIRE(report.inlier_count == 30);
    REQUIRE(report.occupied_cells >= 20);
    REQUIRE(std::abs(report.median_parallax_px - 5.0) < 1e-9);

    /* Collapse all points into one single row: must fail spatial spread gate (0 cells). */
    for (size_t i = 0; i < kCount; ++i) {
        first_uv[i * 2 + 1] = 50.0;
    }
    REQUIRE(as_visual_spatial_support(first_uv, second_uv, mask, kCount, &policy, &report) == AS_OK);
    REQUIRE(report.occupied_cells_first == 0);
    REQUIRE(report.occupied_cells == 0);
    REQUIRE(report.acceptable == 0);

    return 0;
}
