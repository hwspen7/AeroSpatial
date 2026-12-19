#include "aerospatial_bus.h"
#include "aerospatial_work_queue.h"

#include <algorithm>
#include <array>
#include <cerrno>
#include <charconv>
#include <chrono>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string>
#include <string_view>
#include <thread>
#include <vector>
#include <sched.h>
#include <sys/mman.h>
#include <sys/resource.h>

namespace {
using Clock = std::chrono::steady_clock;
constexpr uint64_t warmup = 1024;
constexpr uint64_t samples = 50000;
constexpr rlim_t address_space = 512u << 20;
constexpr uint64_t bus_payload_budget = 64u << 20;

void require(bool satisfied, const char *what) {
    if (!satisfied) throw std::runtime_error(what);
}

int pin_cpu(std::string_view text) {
    int cpu = -1;
    const auto parsed = std::from_chars(text.data(), text.data() + text.size(), cpu);
    require(parsed.ec == std::errc{} && parsed.ptr == text.data() + text.size()
            && cpu >= 0 && cpu < CPU_SETSIZE, "invalid CPU index");
    cpu_set_t requested{}, effective{};
    CPU_SET(cpu, &requested);
    require(sched_setaffinity(0, sizeof(requested), &requested) == 0
            && sched_getaffinity(0, sizeof(effective), &effective) == 0
            && CPU_COUNT(&effective) == 1 && CPU_ISSET(cpu, &effective),
            "CPU affinity unavailable");
    const rlimit limits{address_space, address_space};
    rlimit observed{};
    require(setrlimit(RLIMIT_AS, &limits) == 0 && getrlimit(RLIMIT_AS, &observed) == 0
            && observed.rlim_cur == address_space && observed.rlim_max == address_space,
            "hard address-space constraint unavailable");
    return CPU_COUNT(&effective);
}

uint64_t resident_peak() {
    // VmHWM is for this exec's address space, unlike ru_maxrss which may retain
    // the Python launcher's pre-exec high-water mark.
    std::ifstream status("/proc/self/status");
    for (std::string field; status >> field;) {
        if (field == "VmHWM:") {
            uint64_t size = 0;
            std::string unit;
            status >> size >> unit;
            require(size > 0 && size < address_space && unit == "kB", "invalid VmHWM");
            return size * 1024;
        }
        std::string unused;
        std::getline(status, unused);
    }
    throw std::runtime_error("missing VmHWM");
}

struct Run {
    uint64_t p95{};
    uint64_t p99{};
    uint64_t peak{};
    double operations_per_second{};
};

template <class Operation>
Run measure(bool negative, Operation op) {
    std::vector<uint64_t> latency(samples);
    for (uint64_t i = 0; i < warmup; ++i)
        require(op(i), "warmup failed correctness check");
    const auto start = Clock::now();
    for (uint64_t i = 0; i < samples; ++i) {
        const auto before = Clock::now();
        // Real wall-clock blocking under the same workload and constraints.
        if (negative && i % 16 == 0) std::this_thread::sleep_for(std::chrono::milliseconds(1));
        const bool accepted = op(warmup + i);
        const auto after = Clock::now();
        require(accepted, "measured operation failed correctness check");
        latency[i] = std::chrono::duration_cast<std::chrono::nanoseconds>(after - before).count();
    }
    const double elapsed = std::chrono::duration<double>(Clock::now() - start).count();
    require(elapsed > 0, "invalid steady clock span");
    std::sort(latency.begin(), latency.end());
    return {latency[(95 * samples + 99)/100 - 1], latency[(99 * samples + 99)/100 - 1],
            0, samples / elapsed};
}

Run queue_trial(bool negative) {
    constexpr size_t size = 1024;
    std::array<uint8_t, size> input{}, output{};
    input.fill(42);
    const std::unique_ptr<ASWorkQueue, decltype(&as_work_queue_destroy)>
        queue(as_work_queue_create(32, size * 32, size), as_work_queue_destroy);
    require(bool(queue), "queue allocation failed");
    Run result = measure(negative, [&](uint64_t id) {
        ASWorkHeader write{id, id + 1, id + 1000000, 2, ASWQ_OPTIONAL};
        ASWorkHeader read{};
        size_t length = 0;
        return as_work_queue_push(queue.get(), write, input.data(), size, id + 1) == ASWQ_OK
            && as_work_queue_pop(queue.get(), id + 2, &read, output.data(), size, &length) == ASWQ_OK
            && read.trace_id == id && length == size && output.front() == 42 && output.back() == 42;
    });
    ASWorkStats stats{};
    as_work_queue_stats(queue.get(), &stats);
    require(!stats.rejected && !stats.expired && stats.high_water_bytes == size,
            "unexpected queue rejects, expirations or payload peak");
    result.peak = stats.high_water_bytes;
    return result;
}

Run bus_trial(bool fast, size_t size, unsigned readers, bool negative) {
    constexpr uint32_t topic = 1;
    const ASBusConfig config{4, 16};
    const std::unique_ptr<ASBus, decltype(&as_bus_destroy)> bus(as_bus_create(&config), as_bus_destroy);
    require(bool(bus) && as_bus_set_payload_budget(bus.get(), bus_payload_budget) == ASBUS_OK
            && as_bus_add_topic(bus.get(), {topic, warmup, 65536, ASBUS_OVERWRITE_OLDEST}) == ASBUS_OK,
            "bus setup failed");
    const std::unique_ptr<ASBusPublisher, decltype(&as_bus_close_publisher)>
        writer(fast ? as_bus_open_publisher(bus.get(), topic) : nullptr, as_bus_close_publisher);
    require(!fast || bool(writer), "publisher setup failed");
    std::vector<std::unique_ptr<ASBusSubscription, decltype(&as_bus_unsubscribe)>> subscribers;
    for (unsigned i = 0; i < readers; ++i) {
        auto *subscriber = as_bus_subscribe(bus.get(), topic, 1);
        require(subscriber != nullptr, "subscriber setup failed");
        subscribers.emplace_back(subscriber, as_bus_unsubscribe);
    }
    const std::vector<uint8_t> input(size, 42);
    std::vector<uint8_t> output(size);
    Run result = measure(negative, [&](uint64_t id) {
        ASBusHeader header{};
        header.stream_id = topic;
        header.timestamp_ns = id + 1;
        header.clock_domain = 1;
        header.quality_flags = ASBUS_QUALITY_VALID;
        const auto published = fast ? as_bus_publish_fast(writer.get(), header, input.data(), size)
                                    : as_bus_publish(bus.get(), header, input.data(), size);
        if (published != ASBUS_OK) return false;
        for (const auto &subscriber : subscribers) {
            ASBusHeader actual{};
            size_t length = 0;
            uint64_t missed = 0;
            if (as_bus_poll(subscriber.get(), output.data(), size, &actual, &length, &missed) != ASBUS_OK
                || missed || length != size || actual.sequence != id + 1 || actual.timestamp_ns != id + 1
                || output.front() != 42 || output.back() != 42) return false;
        }
        return true;
    });
    ASBusTopicStats stats{};
    ASBusMemoryStats memory{};
    require(as_bus_stats(bus.get(), topic, &stats) == ASBUS_OK
            && as_bus_memory_stats(bus.get(), &memory) == ASBUS_OK
            && stats.published == warmup + samples && !stats.invalid && !stats.budget_rejected
            && stats.retained_events == warmup && stats.active_subscribers == readers
            && memory.live_bytes == warmup * size
            && memory.high_water_bytes >= warmup * size && memory.high_water_bytes <= (warmup + 1) * size,
            "unexpected bus correctness or memory outcome");
    result.peak = memory.high_water_bytes;
    return result;
}
}

int main(int argc, char **argv) try {
    require(argc == 3 || (argc == 4 && std::string_view(argv[3]) == "--negative-control"),
            "usage: aerospatial-regression-harness CPU WORKLOAD [--negative-control]");
    const int cpus = pin_cpu(argv[1]);
    const std::string_view trial = argv[2];
    const bool negative = argc == 4;
    if (trial == "address-space-control") {
        require(!negative, "unexpected slowdown option for address-space control");
        // Mapping this amount in addition to the executable's existing
        // mappings must fail under the established process hard limit.
        void *blocked = mmap(nullptr, address_space, PROT_NONE,
                            MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (blocked != MAP_FAILED) {
            munmap(blocked, address_space);
            throw std::runtime_error("over-limit mapping was accepted");
        }
        require(errno == ENOMEM, "mapping did not fail with resource exhaustion");
        std::cout << "{\"allocation_denied\":true,\"address_space_bytes\":" << address_space
                  << ",\"cpu_count\":" << cpus << "}\n";
        return 0;
    }
    Run result{};
    if (trial == "queue") result = queue_trial(negative);
    else if (trial == "bus-fast") result = bus_trial(true, 8, 0, negative);
    else if (trial == "bus-indexed") result = bus_trial(false, 8, 0, negative);
    else if (trial == "bus-fanout") result = bus_trial(true, 1024, 4, negative);
    else throw std::runtime_error("unknown workload");
    std::cout << std::setprecision(12) << "{\"address_space_bytes\":" << address_space
        << ",\"cpu_count\":" << cpus << ",\"peak_rss_bytes\":" << resident_peak()
        << ",\"samples\":" << samples << ",\"payload_peak_bytes\":" << result.peak
        << ",\"p95_ns\":" << result.p95 << ",\"p99_ns\":" << result.p99
        << ",\"throughput_ops_s\":" << result.operations_per_second << "}\n";
    return 0;
} catch (const std::exception &error) {
    std::cerr << error.what() << '\n';
    return 1;
}
