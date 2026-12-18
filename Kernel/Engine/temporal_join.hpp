#pragma once
#include "engine.hpp"

namespace aerospatial {
struct JoinPort {
    uint32_t stream{}, domain{};
    PortSchema schema{};
};
struct JoinLimits {
    uint32_t capacity_per_port = 16;
    uint32_t reference_clock_id = 1;
    uint64_t window_ns = 20'000'000;
    uint64_t max_age_ns = 200'000'000;
};
enum class JoinOffer { accepted, invalid, late, regression, full };
enum class JoinNext { joined, empty, invalid_watermark };
struct JoinBatch {
    uint64_t anchor_ns{}, watermark_ns{}, worst_bound_ns{};
    uint32_t reference_clock_id{};
    size_t count{};
    std::array<Observation, 16> observations{};
};
struct JoinStats {
    uint64_t accepted{}, invalid{}, late{}, regressions{}, full{}, joined{}, dropped_anchors{}, expired{};
    size_t queued{}, high_water{};
};

// Bounded one-to-one nearest-neighbor alignment before a processing graph.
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
