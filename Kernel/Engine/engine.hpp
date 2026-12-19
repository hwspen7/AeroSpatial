#pragma once
#include "aerospatial_runtime.h"
#include <array>
#include <cstdint>
#include <functional>
#include <memory>
#include <optional>
#include <string>
#include <vector>

namespace aerospatial {
// Host configures before use; each consumer snapshots membership or validates
// before construction. Registering an ID does not calibrate that clock.
class ClockDomains {
public:
    bool contains(uint32_t id) const noexcept {
        if (id==0) return false;
        for (size_t i=0; i<count_; ++i) if (ids_[i]==id) return true;
        return false;
    }
    bool add(uint32_t id) noexcept {
        if (!id || count_==ids_.size() || contains(id)) return false;
        ids_[count_++]=id;
        return true;
    }
    // Stage the entire host allowlist; never partially register invalid input.
    bool add(const uint32_t* ids,size_t count) noexcept {
        if ((!ids && count) || count>ids_.size()-count_) return false;
        auto checked=*this;
        for (size_t i=0; i<count; ++i) if (!checked.add(ids[i])) return false;
        *this=checked;
        return true;
    }
private:
    std::array<uint32_t,AS_CLOCK_DOMAIN_CAPACITY> ids_{AS_CLOCK_COMPAT_OBSERVATION,AS_CLOCK_COMPAT_REFERENCE,AS_CLOCK_COMPAT_TELEMETRY};
    size_t count_=3;
};
// Numeric tags are part of the native graph manifest v1.
enum class Kind : uint32_t { imu=1, position=2, pose=3, head=4, cue=5, features=6 };
enum class Backend { cpu, gpu, npu };
// Body-to-local ENU rotation (unit wxyz) and local translation in meters.
enum class PoseFrame { localENU, unspecified };
enum class PositionUnit { meters, unspecified };
struct Sample {
    Kind kind{};
    uint32_t size{};
    std::array<double, 16> values{};
    PoseFrame frame = PoseFrame::localENU;
    PositionUnit unit = PositionUnit::meters;
};
// Semantic schema for typed edges. Frame IDs come from the host's frame
// registry. An exact match is required; the graph never converts implicitly.
enum class SignalUnit : uint32_t { meters=0, pose_m_wxyz=1, specific_force_and_rate=2,
                                   degrees=3, radians=4, cue_deg_m=5, descriptor=6 };
struct PortSchema {
    Kind kind{};
    uint32_t components{};
    SignalUnit unit{};
    uint32_t frame_id{};
    uint32_t version{};
};
bool validSample(const Sample& sample) noexcept;
bool validPort(const PortSchema& schema) noexcept;
bool samePort(const PortSchema& left, const PortSchema& right) noexcept;
bool matchesPort(const PortSchema& schema, const Sample& sample) noexcept;
struct Stamp {
    uint32_t stream{}, domain{};
    uint64_t sequence{}, source_ns{}, mapped_ns{}, arrival_ns{}, uncertainty_ns{};
};
struct Observation {
    Stamp stamp;
    Sample sample;
    uint64_t estimate_ns{}; // State epoch, distinct from source measurement time.
};
struct Device {
    uint32_t stream{}, domain{};
    Kind kind{};
    std::function<bool()> open;
    std::function<bool(Observation&)> read; // nonblocking, false means no sample
    std::function<void()> close;
    std::optional<PortSchema> port{};
};
struct Inputs {
    const Observation& source;
    const Sample* const* parents;
    size_t count;
};
// process must stage mutations until the whole route succeeds. All hooks
// must own their captures. Late callbacks may finish after a deadline/stop.
struct Transaction {
    virtual void finish(bool commit) noexcept = 0;
    virtual uint64_t epoch() const noexcept { return 0; }
    virtual ~Transaction() = default;
};
struct Module {
    std::string name;
    std::vector<std::string> parents;
    std::function<bool(const Inputs&, Sample&)> process;
    std::function<bool()> start{};
    std::function<void()> stop{};
    uint32_t abi = 1;
    Backend backend = Backend::cpu;
    // Non-CPU implementations must probe their own linked backend at startup.
    std::function<bool(Backend)> available{};
    // Empty inherits the intersection of parent routes, or all streams at a root.
    std::vector<uint32_t> streams{};
    // Bind allocates per-engine state and replaces execution hooks only.
    std::function<void(Module&)> bind{};
    std::shared_ptr<Transaction> transaction{};
    std::optional<PortSchema> source_port{};
    std::optional<PortSchema> output_port{};
    // Empty preserves a legacy dynamic edge. A typed consumer requires a
    // declared output on every parent and exact positional compatibility.
    std::vector<PortSchema> parent_ports{};
};
struct Limits {
    uint32_t workers = 2;
    uint64_t payload_bytes = 65536;
    uint64_t max_age_ns = 200000000, uncertainty_ns = 5000000, jump_ns = 10000000;
    uint64_t deadline_ns = 20000000;
};
struct Report {
    uint64_t completed{}, rejected{}, failed{}, busy{};
    ASRuntimeReport latency{};
    ASResourceReport memory{};
};
enum class Result { ok, stopped, invalid, clock, busy, failed, empty, deadline };

// One in-flight observation, parallel independent nodes per level. A busy producer
// gets explicit backpressure. No plugin can mutate the source or another output.
// Hooks must not reenter the engine. All borrowed inputs expire on callback return.
class Engine {
public:
    // Optional shared budget is retained, so bus, pools and graph can share a limit.
    explicit Engine(Limits limits = {}, ASResourceGovernor* shared = nullptr);
    Engine(Limits limits, ASResourceGovernor* shared, const ClockDomains& clocks);
    ~Engine();
    Engine(const Engine&) = delete;
    Engine& operator=(const Engine&) = delete;
    bool attach(Device);
    bool add(Module);
    bool start();
    void stop();
    Result push(const Observation&);
    Result poll(uint32_t stream);
    bool latest(const std::string& node, Observation&) const;
    bool latestAt(const std::string&, Observation&, uint64_t now_ns, uint64_t max_age_ns) const;
    bool lastSuccess(const std::string&, Observation&) const; // Historical only
    Report report() const;
    bool profile(const std::string& node, ASRuntimeReport&) const;
private:
    struct State;
    std::shared_ptr<State> state;
};
} // namespace aerospatial
