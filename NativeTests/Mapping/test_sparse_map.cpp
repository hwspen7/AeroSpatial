#include "test_common.h"
#include "aerospatial_mapping.h"
#include "aerospatial_runtime.h"

#include <cmath>
#include <cstdint>
#include <limits>

int main() {
    ASNativeAbiInfo abi{};
    REQUIRE(as_native_abi_info(&abi, sizeof(abi)));
    REQUIRE((abi.feature_bits & AS_NATIVE_FEATURE_MAPPING_KERNEL) != 0);

    REQUIRE(as_sparse_map_create(0, 10, 5.0) == nullptr);
    REQUIRE(as_sparse_map_create(10, 0, 5.0) == nullptr);
    REQUIRE(as_sparse_map_create(10, 10, 0.0) == nullptr);
    REQUIRE(as_sparse_map_create(10, 10, std::numeric_limits<double>::quiet_NaN()) == nullptr);

    ASSparseMap *map = as_sparse_map_create(4, 4, 2.0);
    REQUIRE(map != nullptr);

    const ASSparseLandmark lm_first{101, {0.0, 0.0, 0.0}, 0.1, 1, 1000};
    const ASSparseLandmark lm_second{102, {1.0, 0.0, 0.0}, 0.2, 1, 1001};
    const ASSparseLandmark lm_tie{100, {-1.0, 0.0, 0.0}, 0.2, 1, 1002};
    const ASSparseLandmark lm_other_domain{103, {10.0, 0.0, 0.0}, 0.2, 2, 1003};

    REQUIRE(as_sparse_map_insert_landmark(map, &lm_first) == AS_OK);
    REQUIRE(as_sparse_map_insert_landmark(map, &lm_first) == AS_INVALID_ARGUMENT);
    REQUIRE(as_sparse_map_insert_landmark(map, &lm_second) == AS_OK);
    REQUIRE(as_sparse_map_insert_landmark(map, &lm_tie) == AS_OK);
    REQUIRE(as_sparse_map_insert_landmark(map, &lm_other_domain) == AS_OK);

    /* Capacity reached (4). */
    const ASSparseLandmark lm_overflow{104, {2.0, 0.0, 0.0}, 0.2, 1, 1004};
    REQUIRE(as_sparse_map_insert_landmark(map, &lm_overflow) == AS_INVALID_ARGUMENT);

    /* Invalid landmark fields rejected. */
    const ASSparseLandmark bad_std{105, {0.0, 0.0, 0.0}, 0.0, 1, 1005};
    REQUIRE(as_sparse_map_insert_landmark(map, &bad_std) == AS_INVALID_ARGUMENT);

    /* Valid keyframe in clock domain 1. */
    const uint64_t obs_valid[2] = {101, 102};
    REQUIRE(as_sparse_map_insert_keyframe(map, 1, 2000, 1, obs_valid, 2) == AS_OK);
    /* Duplicate keyframe ID rejected. */
    REQUIRE(as_sparse_map_insert_keyframe(map, 1, 2001, 1, obs_valid, 2) == AS_INVALID_ARGUMENT);
    /* Cross-clock-domain observation rejected without alignment. */
    const uint64_t obs_cross[2] = {101, 103};
    REQUIRE(as_sparse_map_insert_keyframe(map, 2, 2002, 1, obs_cross, 2) == AS_INVALID_ARGUMENT);
    /* Duplicate landmark ID inside one keyframe rejected. */
    const uint64_t obs_dup[2] = {101, 101};
    REQUIRE(as_sparse_map_insert_keyframe(map, 3, 2003, 1, obs_dup, 2) == AS_INVALID_ARGUMENT);

    /* Nearby spatial query with deterministic distance + ID tie-breaking. */
    ASSparseLandmark found[8] = {};
    size_t count = 0;
    REQUIRE(as_sparse_map_nearby(map, {0.0, 0.0, 0.0}, 1.5, found, 8, &count) == AS_OK);
    REQUIRE(count == 3);
    REQUIRE(found[0].id == 101);
    REQUIRE(found[1].id == 100);
    REQUIRE(found[2].id == 102);

    /* Huge radius falls back safely to linear scan without giant voxel allocation. */
    REQUIRE(as_sparse_map_nearby(map, {0.0, 0.0, 0.0}, 50000.0, found, 8, &count) == AS_OK);
    REQUIRE(count == 4);

    ASSparseMapStats stats{};
    REQUIRE(as_sparse_map_stats(map, &stats) == AS_OK);
    REQUIRE(stats.landmark_count == 4);
    REQUIRE(stats.keyframe_count == 1);
    REQUIRE(stats.occupied_cells >= 2);
    REQUIRE(std::abs(stats.cell_size_m - 2.0) < 1e-12);

    as_sparse_map_destroy(map);
    return 0;
}
