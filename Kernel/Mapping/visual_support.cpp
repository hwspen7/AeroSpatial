#include "include/aerospatial_mapping.h"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <vector>

namespace {

constexpr size_t kMaxVisualPairs = 20000;
constexpr uint32_t kMaxGridAxis = 64;

uint32_t occupied_grid_cells(const double *uv,
                             const uint8_t *mask,
                             size_t count,
                             uint32_t width,
                             uint32_t height,
                             uint32_t columns,
                             uint32_t rows) noexcept {
    uint64_t used_cols = 0;
    uint64_t used_rows = 0;
    uint8_t cells[kMaxGridAxis * kMaxGridAxis] = {};
    uint32_t unique_cells = 0;

    for (size_t i = 0; i < count; ++i) {
        if (mask && !mask[i]) continue;
        const double ux = uv[i * 2 + 0];
        const double uy = uv[i * 2 + 1];
        int64_t col = static_cast<int64_t>(std::floor(ux * static_cast<double>(columns) / static_cast<double>(width)));
        int64_t row = static_cast<int64_t>(std::floor(uy * static_cast<double>(rows) / static_cast<double>(height)));
        col = std::max<int64_t>(0, std::min<int64_t>(static_cast<int64_t>(columns) - 1, col));
        row = std::max<int64_t>(0, std::min<int64_t>(static_cast<int64_t>(rows) - 1, row));

        used_cols |= (uint64_t{1} << static_cast<uint32_t>(col));
        used_rows |= (uint64_t{1} << static_cast<uint32_t>(row));
        const size_t cell_idx = static_cast<size_t>(row) * columns + static_cast<size_t>(col);
        if (!cells[cell_idx]) {
            cells[cell_idx] = 1;
            ++unique_cells;
        }
    }

    auto popcount64 = [](uint64_t bits) noexcept -> uint32_t {
        uint32_t total = 0;
        while (bits) {
            bits &= (bits - 1);
            ++total;
        }
        return total;
    };

    if (popcount64(used_cols) < 2 || popcount64(used_rows) < 2) {
        return 0;
    }
    return unique_cells;
}

}  // namespace

extern "C" {

ASStatus as_visual_spatial_support(const double *first_uv,
                                   const double *second_uv,
                                   const uint8_t *inlier_mask,
                                   size_t count,
                                   const ASVisualSupportPolicy *policy,
                                   ASVisualSupportReport *report_out) {
    if (!first_uv || !second_uv || !policy || !report_out ||
        count == 0 || count > kMaxVisualPairs ||
        policy->image_width == 0 || policy->image_height == 0 ||
        policy->grid_columns < 2 || policy->grid_columns > kMaxGridAxis ||
        policy->grid_rows < 2 || policy->grid_rows > kMaxGridAxis) {
        return AS_INVALID_ARGUMENT;
    }
    for (size_t i = 0; i < count * 2; ++i) {
        if (!std::isfinite(first_uv[i]) || !std::isfinite(second_uv[i])) {
            return AS_INVALID_ARGUMENT;
        }
    }

    std::vector<double> parallax_vals;
    try {
        parallax_vals.reserve(count);
    } catch (...) {
        return AS_INVALID_ARGUMENT;
    }

    uint32_t inliers = 0;
    for (size_t i = 0; i < count; ++i) {
        if (inlier_mask && !inlier_mask[i]) continue;
        ++inliers;
        const double dx = second_uv[i * 2 + 0] - first_uv[i * 2 + 0];
        const double dy = second_uv[i * 2 + 1] - first_uv[i * 2 + 1];
        parallax_vals.push_back(std::sqrt(dx * dx + dy * dy));
    }

    const uint32_t cells_first = occupied_grid_cells(
        first_uv, inlier_mask, count, policy->image_width, policy->image_height,
        policy->grid_columns, policy->grid_rows);
    const uint32_t cells_second = occupied_grid_cells(
        second_uv, inlier_mask, count, policy->image_width, policy->image_height,
        policy->grid_columns, policy->grid_rows);
    const uint32_t min_cells = std::min(cells_first, cells_second);

    double median_parallax = 0.0;
    if (!parallax_vals.empty()) {
        std::sort(parallax_vals.begin(), parallax_vals.end());
        const size_t mid = parallax_vals.size() / 2;
        if (parallax_vals.size() % 2 == 1) {
            median_parallax = parallax_vals[mid];
        } else {
            median_parallax = 0.5 * (parallax_vals[mid - 1] + parallax_vals[mid]);
        }
    }

    const bool ok = (inliers >= policy->minimum_inliers) &&
                    (static_cast<size_t>(inliers) * 2 > count) &&
                    (min_cells >= policy->minimum_cells);

    report_out->inlier_count = inliers;
    report_out->occupied_cells_first = cells_first;
    report_out->occupied_cells_second = cells_second;
    report_out->occupied_cells = min_cells;
    report_out->median_parallax_px = median_parallax;
    report_out->acceptable = ok ? 1 : 0;
    return AS_OK;
}

}  // extern "C"
