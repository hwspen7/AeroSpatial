#include "include/aerospatial_mapping.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <limits>
#include <mutex>
#include <new>
#include <unordered_map>
#include <unordered_set>
#include <vector>

namespace {

constexpr uint32_t kMinLandmarks = 1;
constexpr uint32_t kMaxLandmarks = 100000;
constexpr uint32_t kMinKeyframes = 1;
constexpr uint32_t kMaxKeyframes = 10000;
constexpr double kMinCellSize = 0.01;
constexpr double kMaxCellSize = 10000.0;
constexpr uint64_t kMaxVoxelScanCells = 100000;

struct CellKey {
    int64_t ix;
    int64_t iy;
    int64_t iz;
    bool operator==(const CellKey &other) const noexcept {
        return ix == other.ix && iy == other.iy && iz == other.iz;
    }
};

struct CellHash {
    size_t operator()(const CellKey &key) const noexcept {
        uint64_t hash_val = static_cast<uint64_t>(key.ix) * 73856093ULL;
        hash_val ^= static_cast<uint64_t>(key.iy) * 19349663ULL;
        hash_val ^= static_cast<uint64_t>(key.iz) * 83492791ULL;
        return static_cast<size_t>(hash_val);
    }
};

bool is_finite_vec(const ASVector3 &vec) noexcept {
    return std::isfinite(vec.x) && std::isfinite(vec.y) && std::isfinite(vec.z);
}

CellKey cell_of(const ASVector3 &pos, double cell_size) noexcept {
    return CellKey{
        static_cast<int64_t>(std::floor(pos.x / cell_size)),
        static_cast<int64_t>(std::floor(pos.y / cell_size)),
        static_cast<int64_t>(std::floor(pos.z / cell_size))
    };
}

}  // namespace

struct ASSparseMap {
    mutable std::mutex lock;
    uint32_t maximum_landmarks = 0;
    uint32_t maximum_keyframes = 0;
    double cell_size_m = 5.0;
    std::unordered_map<uint64_t, ASSparseLandmark> landmarks;
    std::unordered_map<CellKey, std::vector<uint64_t>, CellHash> cells;
    std::unordered_set<uint64_t> keyframes;
};

extern "C" {

ASSparseMap *as_sparse_map_create(uint32_t maximum_landmarks,
                                  uint32_t maximum_keyframes,
                                  double cell_size_m) {
    if (maximum_landmarks < kMinLandmarks || maximum_landmarks > kMaxLandmarks ||
        maximum_keyframes < kMinKeyframes || maximum_keyframes > kMaxKeyframes ||
        !std::isfinite(cell_size_m) || cell_size_m < kMinCellSize ||
        cell_size_m > kMaxCellSize) {
        return nullptr;
    }
    auto *map = new (std::nothrow) ASSparseMap();
    if (!map) return nullptr;
    map->maximum_landmarks = maximum_landmarks;
    map->maximum_keyframes = maximum_keyframes;
    map->cell_size_m = cell_size_m;
    return map;
}

void as_sparse_map_destroy(ASSparseMap *map) {
    delete map;
}

ASStatus as_sparse_map_insert_landmark(ASSparseMap *map,
                                       const ASSparseLandmark *landmark) {
    if (!map || !landmark) return AS_INVALID_ARGUMENT;
    if (!is_finite_vec(landmark->xyz_m) ||
        !std::isfinite(landmark->standard_deviation_m) ||
        landmark->standard_deviation_m <= 0.0 ||
        landmark->clock_domain == 0) {
        return AS_INVALID_ARGUMENT;
    }
    std::lock_guard<std::mutex> guard(map->lock);
    if (map->landmarks.size() >= map->maximum_landmarks ||
        map->landmarks.find(landmark->id) != map->landmarks.end()) {
        return AS_INVALID_ARGUMENT;
    }
    try {
        const CellKey key = cell_of(landmark->xyz_m, map->cell_size_m);
        map->landmarks.emplace(landmark->id, *landmark);
        map->cells[key].push_back(landmark->id);
    } catch (...) {
        map->landmarks.erase(landmark->id);
        return AS_INVALID_ARGUMENT;
    }
    return AS_OK;
}

ASStatus as_sparse_map_insert_keyframe(ASSparseMap *map,
                                       uint64_t keyframe_id,
                                       uint64_t timestamp_ns,
                                       uint32_t clock_domain,
                                       const uint64_t *landmark_ids,
                                       size_t landmark_count) {
    (void)timestamp_ns;
    if (!map || clock_domain == 0 || (landmark_count > 0 && !landmark_ids)) {
        return AS_INVALID_ARGUMENT;
    }
    std::lock_guard<std::mutex> guard(map->lock);
    if (map->keyframes.size() >= map->maximum_keyframes ||
        map->keyframes.find(keyframe_id) != map->keyframes.end()) {
        return AS_INVALID_ARGUMENT;
    }
    try {
        std::unordered_set<uint64_t> seen;
        seen.reserve(landmark_count);
        for (size_t idx = 0; idx < landmark_count; ++idx) {
            const uint64_t lid = landmark_ids[idx];
            if (!seen.insert(lid).second) {
                return AS_INVALID_ARGUMENT;
            }
            const auto found = map->landmarks.find(lid);
            if (found == map->landmarks.end()) {
                return AS_INVALID_ARGUMENT;
            }
            if (found->second.clock_domain != clock_domain) {
                return AS_INVALID_ARGUMENT;
            }
        }
        map->keyframes.insert(keyframe_id);
    } catch (...) {
        return AS_INVALID_ARGUMENT;
    }
    return AS_OK;
}

ASStatus as_sparse_map_nearby(const ASSparseMap *map,
                              ASVector3 center_m,
                              double radius_m,
                              ASSparseLandmark *results,
                              size_t capacity,
                              size_t *count_out) {
    if (!map || !count_out || !is_finite_vec(center_m) ||
        !std::isfinite(radius_m) || radius_m <= 0.0 ||
        capacity == 0 || capacity > 1000 || !results) {
        return AS_INVALID_ARGUMENT;
    }
    *count_out = 0;

    std::lock_guard<std::mutex> guard(map->lock);
    const ASVector3 low_corner{center_m.x - radius_m, center_m.y - radius_m, center_m.z - radius_m};
    const ASVector3 high_corner{center_m.x + radius_m, center_m.y + radius_m, center_m.z + radius_m};
    if (!is_finite_vec(low_corner) || !is_finite_vec(high_corner)) {
        return AS_INVALID_ARGUMENT;
    }

    const CellKey low = cell_of(low_corner, map->cell_size_m);
    const CellKey high = cell_of(high_corner, map->cell_size_m);
    const uint64_t span_x = static_cast<uint64_t>(high.ix - low.ix + 1);
    const uint64_t span_y = static_cast<uint64_t>(high.iy - low.iy + 1);
    const uint64_t span_z = static_cast<uint64_t>(high.iz - low.iz + 1);

    bool use_grid = false;
    if (span_x <= kMaxVoxelScanCells && span_y <= kMaxVoxelScanCells && span_z <= kMaxVoxelScanCells) {
        const uint64_t xy = span_x * span_y;
        if (xy <= kMaxVoxelScanCells && xy * span_z <= kMaxVoxelScanCells) {
            use_grid = true;
        }
    }

    const double radius_sq = radius_m * radius_m;
    struct Candidate {
        double dist_sq;
        ASSparseLandmark landmark;
    };
    std::vector<Candidate> matches;

    auto consider = [&](const ASSparseLandmark &lm) {
        const double dx = lm.xyz_m.x - center_m.x;
        const double dy = lm.xyz_m.y - center_m.y;
        const double dz = lm.xyz_m.z - center_m.z;
        const double dist_sq = dx * dx + dy * dy + dz * dz;
        if (dist_sq <= radius_sq) {
            matches.push_back(Candidate{dist_sq, lm});
        }
    };

    try {
        if (use_grid) {
            for (int64_t ix = low.ix; ix <= high.ix; ++ix) {
                for (int64_t iy = low.iy; iy <= high.iy; ++iy) {
                    for (int64_t iz = low.iz; iz <= high.iz; ++iz) {
                        const auto cell_it = map->cells.find(CellKey{ix, iy, iz});
                        if (cell_it == map->cells.end()) continue;
                        for (uint64_t lid : cell_it->second) {
                            const auto lm_it = map->landmarks.find(lid);
                            if (lm_it != map->landmarks.end()) {
                                consider(lm_it->second);
                            }
                        }
                    }
                }
            }
        } else {
            matches.reserve(std::min<size_t>(map->landmarks.size(), capacity * 2));
            for (const auto &entry : map->landmarks) {
                consider(entry.second);
            }
        }
    } catch (...) {
        return AS_INVALID_ARGUMENT;
    }

    std::sort(matches.begin(), matches.end(), [](const Candidate &lhs, const Candidate &rhs) {
        if (lhs.dist_sq != rhs.dist_sq) return lhs.dist_sq < rhs.dist_sq;
        return lhs.landmark.id < rhs.landmark.id;
    });

    const size_t emitted = std::min(matches.size(), capacity);
    for (size_t idx = 0; idx < emitted; ++idx) {
        results[idx] = matches[idx].landmark;
    }
    *count_out = emitted;
    return AS_OK;
}

ASStatus as_sparse_map_stats(const ASSparseMap *map, ASSparseMapStats *out) {
    if (!map || !out) return AS_INVALID_ARGUMENT;
    std::lock_guard<std::mutex> guard(map->lock);
    out->landmark_count = static_cast<uint32_t>(map->landmarks.size());
    out->keyframe_count = static_cast<uint32_t>(map->keyframes.size());
    out->occupied_cells = static_cast<uint32_t>(map->cells.size());
    out->cell_size_m = map->cell_size_m;
    return AS_OK;
}

}  // extern "C"
