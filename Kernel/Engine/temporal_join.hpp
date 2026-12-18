#pragma once
#include "engine.hpp"

namespace aerospatial {
enum class JoinPolicy { nearest_once, linear_imu };
struct JoinPort {
    uint32_t stream{}, domain{};
    PortSchema schema{};
    JoinPolicy policy = JoinPolicy::nearest_once;
};
struct JoinLimits {
    uint32_t capacity_per_port = 16;
    uint32_t reference_clock_id = 1;
    uint64_t window_ns = 20'000'000;
    uint64_t max_age_ns = 200'000'000;
};
enum class JoinOffer { accepted, invalid, late, regression, full };
enum class JoinNext { joined, empty, invalid_watermark };
struct JoinInterpolation {
    // The corresponding observations[] entry is the unmodified lower endpoint.
    // A derived value is not a source Observation and has no synthetic stamp.
    Observation upper{};
    Sample at_anchor{};
};
struct JoinBatch {
    uint64_t anchor_ns{}, watermark_ns{}, worst_bound_ns{};
    uint32_t reference_clock_id{};
    size_t count{};
    std::array<Observation, 16> observations{};
    std::array<std::optional<JoinInterpolation>, 16> interpolated{};
};
struct JoinStats {
    uint64_t accepted{}, invalid{}, late{}, regressions{}, full{}, joined{}, dropped_anchors{}, expired{};
    size_t queued{}, high_water{};
};

// Bounded alignment before a processing graph. Default is one-to-one.
// Optional linear_imu ports may reuse measured endpoints, only for IMU
// channels; a missing bracket is not extrapolated and angles are not blended.
// Port zero is the anchor. Input domains must already be mapped into the
// specified reference clock. push() and next() serialize on one local mutex.
// The producer must advance the watermark only after delivering all eligible
// data through that time: later observations at/below it are rejected.
class TemporalJoin {
public:
    explicit TemporalJoin(std::vector<JoinPort>, JoinLimits limits = {}, ASResourceGovernor* shared = nullptr);
    ~TemporalJoin();
    TemporalJoin(const TemporalJoin&) = delete;
    TemporalJoin& operator=(const TemporalJoin&) = delete;
    JoinOffer push(const Observation&, const PortSchema& declared, uint32_t reference_clock_id);
    JoinNext next(uint64_t watermark_ns, JoinBatch&);
    JoinStats stats() const;
private:
    struct State;
    std::unique_ptr<State> state_;
};
} // namespace aerospatial
