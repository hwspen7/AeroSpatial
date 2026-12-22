#pragma once
#include "modules.hpp"
#include <algorithm>
#include <chrono>
#include <mutex>

int as_clock_preview(ASClockQuality*, uint32_t, uint64_t, uint64_t, uint64_t, uint64_t);

namespace aerospatial::detail {
// Caller supplies the steady clock so timeout/retry can be checked without
// depending on OS scheduling delays or sleeping in tests.
class CueState {
public:
    static constexpr uint64_t deadline_ns = 20'000'000;

    explicit operator bool() const { return bool(clock_) && bool(metrics_); }

    template<class Now>
    bool step(uint64_t sequence, uint64_t time, uint64_t receipt, uint64_t uncertainty,
              const double* ypr, const double* target, double* output, Now now) {
        if (!ypr || !target || !output || !*this) return false;
        std::lock_guard<std::mutex> lock(mutex_);
        if (sequence <= last_ || as_clock_preview(clock_.get(), AS_CLOCK_COMPAT_REFERENCE, time, time,
                                                  receipt, uncertainty) != AS_CLOCK_ACCEPTED) return false;

        const auto begin = now();
        Sample cue{};
        const bool solved = directionValue(ypr, {target[0], target[1], target[2]}, cue);
        const auto elapsed = std::chrono::duration_cast<std::chrono::nanoseconds>(now() - begin).count();
        if (elapsed < 0) return false;
        as_runtime_metrics_record(metrics_.get(), static_cast<uint64_t>(elapsed));
        if (!solved || static_cast<uint64_t>(elapsed) > deadline_ns) return false;

        ASClockReport observed{};
        if (as_clock_quality_observe(clock_.get(), AS_CLOCK_COMPAT_REFERENCE, time, time, receipt, uncertainty,
                                    &observed) != AS_CLOCK_ACCEPTED) return false;
        last_ = sequence;
        std::copy_n(cue.values.begin(), 3, output);
        return true;
    }

    bool report(ASRuntimeReport* output) const {
        return output && metrics_ && as_runtime_metrics_report(metrics_.get(), output);
    }
private:
    std::mutex mutex_;
    std::unique_ptr<ASClockQuality, decltype(&as_clock_quality_destroy)>
        clock_{as_clock_quality_create(400'000'000, 5'000'000, 10'000'000), as_clock_quality_destroy};
    std::unique_ptr<ASRuntimeMetrics, decltype(&as_runtime_metrics_destroy)>
        metrics_{as_runtime_metrics_create(deadline_ns), as_runtime_metrics_destroy};
    uint64_t last_ = 0;
};
} // namespace aerospatial::detail
