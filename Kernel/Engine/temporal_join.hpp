#pragma once
#include "engine.hpp"
#include "aerospatial_bus.h"

namespace aerospatial {
enum class JoinPolicy { nearest_once, linear_imu, causal_position };
struct JoinPort {
    uint32_t stream{}, domain{};
    PortSchema schema{};
    JoinPolicy policy = JoinPolicy::nearest_once;
    // Zero: preserve strict monotonic admission for this source. Nonzero:
    // permit one nominal sample period of mapped event-time reordering.
    uint32_t nominal_rate_hz{};
};
struct JoinLimits {
    uint32_t capacity_per_port = 16;
    uint32_t reference_clock_id = 1;
    uint64_t window_ns = 20'000'000;
    uint64_t max_age_ns = 200'000'000;
};
enum class JoinOffer { accepted, invalid, late, regression, full, discontinuity, duplicate };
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
struct JoinPortReorderStats {
    uint32_t stream{};
    uint64_t duplicates{}, late{};
};
struct JoinStats {
    uint64_t accepted{}, invalid{}, late{}, regressions{}, full{}, joined{}, dropped_anchors{}, expired{};
    size_t queued{}, high_water{};
    uint64_t duplicates{};
    std::array<JoinPortReorderStats, 16> reorder_ports{};
};

// Bounded alignment before a processing graph. Default is one-to-one.
// Optional linear_imu ports may reuse measured endpoints, only for IMU
// channels; a missing bracket is not extrapolated and angles are not blended.
// Causal position reuses a demonstrably past metered observation within the
// same configured skew bound; it preserves the original measured timestamp.
// Port zero is the anchor. Input domains must already be mapped into the
// specified reference clock. push() and next() serialize on one local mutex.
// The producer must advance the watermark only after delivering all eligible
// data through that time: later observations at/below it are rejected.
// With an opted-in port, next() instead receives a monotonic event-time
// frontier; the closed watermark reported in a batch trails it by the
// longest configured reorder period. Stalled frontiers do not imply closure.
class TemporalJoin {
public:
    explicit TemporalJoin(std::vector<JoinPort>, JoinLimits limits = {}, ASResourceGovernor* shared = nullptr);
    TemporalJoin(std::vector<JoinPort>, JoinLimits, ASResourceGovernor*, const ClockDomains&);
    ~TemporalJoin();
    TemporalJoin(const TemporalJoin&) = delete;
    TemporalJoin& operator=(const TemporalJoin&) = delete;
    JoinOffer push(const Observation&, const PortSchema& declared, uint32_t reference_clock_id);
    JoinNext next(uint64_t watermark_ns, JoinBatch&);
    JoinStats stats() const;
    void discardBuffered();  // Invalidate joins across an upstream discontinuity.
    uint64_t continuity() const;
    JoinOffer pushInContinuity(const Observation&,const PortSchema&,uint32_t reference_clock_id,
                               uint64_t expected_continuity);

    // Generation starts at one per source. Hosts must keep the generation
    // assigned when the observation is acquired, never read the latest one
    // at the point of delivery to retag an old observation.
    std::optional<uint64_t> sourceGeneration(uint32_t stream) const;
    // Commit a reconnect after the replacement source clock is calibrated
    // into the same reference epoch. The supplied cutover cannot precede the
    // closed watermark or latest admitted time for this stream. Failure
    // leaves generations, timing bounds and pending observations unchanged.
    std::optional<uint64_t> restartSource(uint32_t stream,uint32_t domain,
        uint64_t expected_generation,uint32_t reference_clock_id,uint64_t cutover_ns);
    // Once a source restarts, the legacy untagged push methods reject it.
    // Optional whole-join continuity also guards retained transport work.
    JoinOffer pushInGeneration(const Observation&,const PortSchema&,uint32_t reference_clock_id,
        uint64_t source_generation,std::optional<uint64_t> expected_continuity=std::nullopt);
private:
    friend class TemporalBusIngress;
    JoinOffer pushImpl(const Observation&,const PortSchema&,uint32_t,std::optional<uint64_t>,
                       std::optional<uint64_t> source_generation=std::nullopt);
    bool discardForSource(uint32_t stream,uint64_t source_generation,uint64_t expected_continuity);
    struct State;
    std::unique_ptr<State> state_;
};
// Passive host adapter. The transport header supplies source identity and
// event time. A calibrated mapper, not the receipt time, supplies event time
// in the chosen reference clock. The decoder cannot replace that identity.
struct MappedBusClock { uint32_t reference_clock_id; uint64_t mapped_ns, uncertainty_ns; };
enum class BusIngressResult { accepted, empty, full, closed, invalid, discontinuity, late, regression, duplicate };
class TemporalBusIngress {
public:
    using ClockMap = std::function<std::optional<MappedBusClock>(const ASBusHeader&)>;
    using Decoder = std::function<bool(const ASBusHeader&,const void*,size_t,Sample&)>;
    // Single caller per adapter. Drain inputs before advancing the join watermark.
    // Bound to the source generation at construction; after restart create a
    // new adapter on a fresh topic/bus with the replacement clock mapper.
    // Bind the adapter before starting its producer: reconnected adapters
    // intentionally ignore everything retained before they subscribed.
    TemporalBusIngress(ASBus*,TemporalJoin&,JoinPort,uint32_t wire_kind,size_t max_payload,
                       ClockMap,Decoder);
    BusIngressResult poll(uint64_t reference_arrival_ns);
private:
    TemporalJoin& join_;
    JoinPort port_;
    uint32_t wire_kind_;
    size_t max_payload_;
    ClockMap map_;
    Decoder decode_;
    uint64_t source_generation_{};
    std::unique_ptr<ASBusSubscription,decltype(&as_bus_unsubscribe)> subscription_{nullptr,as_bus_unsubscribe};
    struct Pending { Observation ob; uint32_t reference; uint64_t continuity; };
    std::optional<Pending> pending_;
};

bool decodeHeadBusSample(const ASBusHeader&,const void*,size_t,Sample&) noexcept;
} // namespace aerospatial
