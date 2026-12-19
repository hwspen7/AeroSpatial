#include "engine.hpp"
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <condition_variable>
#include <map>
#include <mutex>
#include <set>
#include <stdexcept>
#include <thread>

int as_clock_preview(ASClockQuality*,uint32_t,uint64_t,uint64_t,uint64_t,uint64_t);
namespace aerospatial {
namespace {
using Clock = std::chrono::steady_clock;
uint64_t elapsed(Clock::time_point start) {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - start).count();
}
}

bool validSample(const Sample& s) noexcept {
    if (!s.size || s.size > s.values.size()) return false;
    if (s.kind == Kind::pose || s.kind == Kind::position) {
        if (s.frame != PoseFrame::localENU || s.unit != PositionUnit::meters) return false;
        for (size_t i=0; i<3; ++i) if (std::abs(s.values[i])>1e7) return false;
    }
    switch (s.kind) {
        case Kind::imu: if (s.size != 6) return false; break;
        case Kind::position: if (s.size != 4 || s.values[3] <= 0) return false; break;
        case Kind::pose: {
            if (s.size != 7) return false;
            double norm=0;
            for (size_t i=3;i<7;++i) norm+=s.values[i]*s.values[i];
            if (std::abs(norm-1)>1e-6) return false;
            break;
        }
        case Kind::head: if (s.size != 3) return false; break;
        case Kind::cue: if (s.size != 3) return false; break;
        case Kind::features: break;
        default: return false;
    }
    return std::all_of(s.values.begin(), s.values.begin()+s.size, [](double x){return std::isfinite(x);});
}
bool validPort(const PortSchema& s) noexcept {
    if (!s.frame_id || !s.version) return false;
    switch(s.kind) {
        case Kind::imu: return s.components==6 && s.unit==SignalUnit::specific_force_and_rate;
        case Kind::position: return s.components==4 && s.unit==SignalUnit::meters;
        case Kind::pose: return s.components==7 && s.unit==SignalUnit::pose_m_wxyz;
        case Kind::head: return s.components==3 && (s.unit==SignalUnit::degrees || s.unit==SignalUnit::radians);
        case Kind::cue: return s.components==3 && s.unit==SignalUnit::cue_deg_m;
        case Kind::features: return s.components>=1 && s.components<=16 && s.unit==SignalUnit::descriptor;
        default: return false;
    }
}
bool samePort(const PortSchema& a, const PortSchema& b) noexcept {
    return validPort(a) && validPort(b) && a.kind==b.kind && a.components==b.components &&
           a.unit==b.unit && a.frame_id==b.frame_id && a.version==b.version;
}
bool matchesPort(const PortSchema& s, const Sample& value) noexcept {
    return validPort(s) && s.kind==value.kind && s.components==value.size && validSample(value);
}

namespace {
template<class T, void (*Release)(T*)> using Owned = std::unique_ptr<T,decltype(Release)>;
using Metric = Owned<ASRuntimeMetrics, as_runtime_metrics_destroy>;
struct Source {
    Device device;
    Owned<ASClockQuality,as_clock_quality_destroy> clock{nullptr, as_clock_quality_destroy};
    uint64_t last = 0;
    std::vector<std::vector<size_t>> route{};
    std::array<bool,64> active{};
};
struct Node {
    Module module;
    Metric metric;
    std::vector<size_t> dependencies;
    Observation history{};
    uint64_t epoch{};
};
void releaseHook(const std::function<void()>& hook) noexcept {
    try { if (hook) hook(); } catch (...) {}
}
}

struct Engine::State {
    Limits limits;
    mutable std::mutex control;
    const ClockDomains clocks;
    std::map<uint32_t,Source> devices;
    std::vector<Node> nodes;
    std::map<std::string,size_t> ids;
    std::vector<std::vector<size_t>> levels;
    std::vector<size_t> started;
    std::vector<uint32_t> opened;
    Owned<ASResourceGovernor,as_resource_governor_destroy> budget;
    Owned<ASResourcePermit,as_resource_permit_release> permit{nullptr,as_resource_permit_release};
    Metric latency;
    std::unique_ptr<Sample[]> outputs;
    Observation current{};
    bool running = false, published = false;
    Report stats{};
    std::atomic<uint64_t> busy{0};

    std::mutex work;
    std::condition_variable ready, done;
    std::vector<std::thread> workers;
    const std::vector<size_t>* layer = nullptr;
    size_t next = 0, remaining = 0;
    bool quitting = false, failed = false, retiring = false;
    size_t retiring_workers = 0;

    explicit State(Limits config, ASResourceGovernor* shared,const ClockDomains& domains)
        : limits(config), clocks(domains),
        budget(shared ? as_resource_governor_retain(shared) : as_resource_governor_create(config.payload_bytes),as_resource_governor_destroy),
        latency(as_runtime_metrics_create(config.deadline_ns),as_runtime_metrics_destroy) {
        if (!budget || !latency || !config.workers || config.workers > 32 ||
            !config.max_age_ns || !config.uncertainty_ns || !config.jump_ns)
            throw std::invalid_argument("engine limits");
    }
    bool compile() {
        levels.clear();
        std::set<size_t> placed;
        for (auto& node : nodes) {
            node.dependencies.clear();
            std::set<uint32_t> unique;
            for (auto stream : node.module.streams)
                if (!devices.count(stream) || !unique.insert(stream).second) return false;
            std::set<std::string> seen;
            for (const auto& name : node.module.parents) {
                auto it = ids.find(name);
                if (it == ids.end() || !seen.insert(name).second) return false;
                if (!node.module.parent_ports.empty()) {
                    const auto& producer = nodes[it->second].module.output_port;
                    if (!producer || !samePort(*producer, node.module.parent_ports[node.dependencies.size()]))
                        return false;
                }
                node.dependencies.push_back(it->second);
            }
        }
        while (placed.size() < nodes.size()) {
            std::vector<size_t> row;
            for (size_t i=0; i<nodes.size(); ++i) {
                const auto& deps = nodes[i].dependencies;
                if (!placed.count(i) && std::all_of(deps.begin(),deps.end(),
                    [&](size_t parent){return placed.count(parent) != 0;})) row.push_back(i);
            }
            if (row.empty()) return false;
            placed.insert(row.begin(),row.end());
            levels.push_back(std::move(row));
        }
        std::array<bool,64> reachable{};
        for (auto& item : devices) {
            auto& source = item.second;
            source.active.fill(false);
            source.route.clear();
            for (const auto& row : levels) {
                std::vector<size_t> eligible;
                for (auto i : row) {
                    const auto& streams = nodes[i].module.streams;
                    if (!streams.empty() && std::find(streams.begin(), streams.end(), item.first) == streams.end())
                        continue;
                    const auto& deps = nodes[i].dependencies;
                    if (!std::all_of(deps.begin(), deps.end(), [&](size_t p){return source.active[p];})) {
                        if (!streams.empty()) return false;
                        continue;
                    }
                    const auto& required = nodes[i].module.source_port;
                    if (required && (!source.device.port || !samePort(*required, *source.device.port)))
                        return false;
                    eligible.push_back(i);
                    reachable[i] = source.active[i] = true;
                }
                if (!eligible.empty()) source.route.push_back(std::move(eligible));
            }
            if (source.route.empty()) return false;
        }
        return !nodes.empty() && std::all_of(reachable.begin(), reachable.begin()+nodes.size(),
                                              [](bool value){return value;});
    }
    void worker() {
        std::unique_lock<std::mutex> lock(work);
        for (;;) {
            ready.wait(lock,[&]{return quitting || (layer && next < layer->size());});
            if (quitting) {
                if (retiring_workers && !--retiring_workers) {
                    lock.unlock();
                    std::lock_guard<std::mutex> guard(control);
                    cleanup();
                    retiring = false;
                }
                return;
            }
            const auto i = (*layer)[next++];
            lock.unlock();
            auto& node = nodes[i];
            std::array<const Sample*,64> inputs{};
            for (size_t k=0;k<node.dependencies.size();++k) inputs[k] = &outputs[node.dependencies[k]];
            outputs[i] = {};
            const auto begin = Clock::now();
            bool ok = false;
            try {
                ok = node.module.process({current,inputs.data(),node.dependencies.size()},outputs[i])
                    && (node.module.output_port ? matchesPort(*node.module.output_port, outputs[i]) : validSample(outputs[i]));
            } catch (...) { ok = false; }
            node.epoch = node.module.transaction ? node.module.transaction->epoch() : 0;
            for (auto dep:node.dependencies) node.epoch=std::max(node.epoch,nodes[dep].epoch);
            if (!node.epoch) node.epoch=current.stamp.mapped_ns;
            as_runtime_metrics_record(node.metric.get(),elapsed(begin));
            lock.lock();
            if (!ok) failed = true;
            if (!--remaining) done.notify_one();
        }
    }
    void shutdown() {
        if (retiring) return;
        running = published = false;
        {
            std::lock_guard<std::mutex> lock(work);
            quitting = true;
            layer = nullptr;
        }
        ready.notify_all();
        for (auto& thread : workers) thread.join();
        workers.clear();
        cleanup();
    }
    void cleanup() {
        for (auto& node:nodes) {
            node.history={};
            if (node.module.transaction) node.module.transaction->finish(false);
        }
        for (auto it=started.rbegin();it!=started.rend();++it) releaseHook(nodes[*it].module.stop);
        started.clear();
        for (auto it=opened.rbegin();it!=opened.rend();++it) releaseHook(devices.at(*it).device.close);
        opened.clear();
        for (auto& entry : devices) { entry.second.clock.reset(); entry.second.last = 0; }
        outputs.reset();
        permit.reset();
        current = {};
    }
    Result dispatch(const Observation& obs) {
        if (!running) return Result::stopped;
        published=false;
        const auto& t = obs.stamp;
        auto it = devices.find(t.stream);
        if (it == devices.end() || it->second.device.kind != obs.sample.kind ||
            it->second.device.domain != t.domain || !validSample(obs.sample) ||
            (it->second.device.port && !matchesPort(*it->second.device.port, obs.sample)) ||
            t.sequence <= it->second.last) {
            ++stats.rejected;
            return Result::invalid;
        }
        if (as_clock_preview(it->second.clock.get(),t.domain,t.source_ns,t.mapped_ns,
            t.arrival_ns,t.uncertainty_ns) != AS_CLOCK_ACCEPTED) {
            ++stats.rejected;
            return Result::clock;
        }
        const auto begin = Clock::now();
        const auto expiry=begin+std::chrono::nanoseconds(std::min<uint64_t>(limits.deadline_ns,INT64_MAX/2));
        current = obs;
        published = false;
        std::unique_lock<std::mutex> lock(work);
        failed = false;
        size_t processed=0;
        for (const auto& row : it->second.route) {
            layer = &row;
            next = 0;
            remaining = row.size();
            ready.notify_all();
            const bool complete=done.wait_until(lock,expiry,[&]{return remaining == 0;});
            if (!complete || Clock::now()>expiry) {
                // A blocked trusted callback cannot be killed safely. Quarantine
                // this generation. The last exiting worker owns rollback/teardown.
                running=false;
                retiring=true;
                quitting=true;
                layer=nullptr;
                retiring_workers=workers.size();
                for (auto& thread:workers) thread.detach();
                workers.clear();
                ready.notify_all();
                ++stats.failed;
                as_runtime_metrics_record(latency.get(),elapsed(begin));
                return Result::deadline;
            }
            ++processed;
            layer = nullptr;
            if (failed) break;
        }
        as_runtime_metrics_record(latency.get(),elapsed(begin));
        if (!failed) {
            ASClockReport check{};
            failed=as_clock_quality_observe(it->second.clock.get(),t.domain,t.source_ns,t.mapped_ns,
                t.arrival_ns,t.uncertainty_ns,&check)!=AS_CLOCK_ACCEPTED;
        }
        for (size_t n=0;n<processed;++n) {
            for (auto i:it->second.route[n]) {
                auto& node=nodes[i];
                if (node.module.transaction) node.module.transaction->finish(!failed);
                if (!failed) node.history={t,outputs[i],node.epoch};
            }
        }
        if (failed) { ++stats.failed; return Result::failed; }
        it->second.last=t.sequence;
        published = true;
        ++stats.completed;
        return Result::ok;
    }
};

Engine::Engine(Limits l,ASResourceGovernor* shared) : Engine(l,shared,ClockDomains{}) {}
Engine::Engine(Limits l,ASResourceGovernor* shared,const ClockDomains& clocks)
    : state(std::make_shared<State>(l,shared,clocks)) {}
Engine::~Engine() { stop(); }
bool Engine::attach(Device d) {
    auto& s = *state;
    std::lock_guard<std::mutex> lock(s.control);
    if (s.retiring || s.running || !d.stream || !s.clocks.contains(d.domain) || s.devices.size() >= 64 ||
        d.kind < Kind::imu || d.kind > Kind::features ||
        (d.port && (!validPort(*d.port) || d.port->kind!=d.kind))) return false;
    const auto id = d.stream;
    return s.devices.emplace(id,Source{std::move(d)}).second;
}
bool Engine::add(Module m) {
    auto& s = *state;
    std::lock_guard<std::mutex> lock(s.control);
    if (s.retiring || s.running || !m.process || m.abi != 1 || m.name.empty() || m.name.size()>96 ||
        s.ids.count(m.name) || s.nodes.size()>=64 || m.parents.size()>64 || m.streams.size()>64 ||
        m.backend < Backend::cpu || m.backend > Backend::npu) return false;
    if (m.bind) {
        // Binding creates per-engine execution state. It must not rewrite the
        // identity or contracts already declared to the graph.
        const auto name=m.name;
        const auto parents=m.parents;
        const auto streams=m.streams;
        const auto source=m.source_port;
        const auto output=m.output_port;
        const auto parent_ports=m.parent_ports;
        const auto backend=m.backend;
        const auto same=[](const auto& before,const auto& after) {
            return before.has_value()==after.has_value() && (!before || samePort(*before,*after));
        };
        try {
            const auto bind=m.bind;
            bind(m);
        } catch (...) { return false; }
        if (!m.process || m.abi!=1 || name!=m.name || parents!=m.parents || streams!=m.streams || backend!=m.backend ||
            !same(source,m.source_port) || !same(output,m.output_port) ||
            parent_ports.size()!=m.parent_ports.size() ||
            !std::equal(parent_ports.begin(),parent_ports.end(),m.parent_ports.begin(),samePort))
            return false;
    }
    if ((m.source_port && !validPort(*m.source_port)) || (m.output_port && !validPort(*m.output_port)) ||
        (!m.parent_ports.empty() && (m.parent_ports.size()!=m.parents.size() ||
         !std::all_of(m.parent_ports.begin(),m.parent_ports.end(),validPort)))) return false;
    if (m.transaction && !m.bind && m.transaction.use_count()!=1) return false;
    Metric metric(as_runtime_metrics_create(s.limits.deadline_ns),as_runtime_metrics_destroy);
    if (!metric) return false;
    s.nodes.reserve(s.nodes.size()+1);
    s.ids.emplace(m.name,s.nodes.size());
    s.nodes.push_back({std::move(m),std::move(metric),{}});
    return true;
}
bool Engine::start() {
    auto& s = *state;
    std::lock_guard<std::mutex> lock(s.control);
    if (s.retiring || s.running) return false;
    try {
        if (!s.compile()) return false;
        const auto required = sizeof(Observation)+(sizeof(Observation)+sizeof(Sample))*s.nodes.size();
        s.permit.reset(as_resource_permit_acquire(s.budget.get(),AS_RESOURCE_WORK, required));
        if (!s.permit) return false;
        if (required > s.limits.payload_bytes) { s.permit.reset(); return false; }
        for (auto& node : s.nodes) {
            auto& m = node.module;
            if (m.backend != Backend::cpu && (!m.available || !m.available(m.backend)))
                throw std::runtime_error("requested accelerator unavailable");
        }
        s.outputs = std::make_unique<Sample[]>(s.nodes.size());
        s.opened.reserve(s.devices.size());
        s.started.reserve(s.nodes.size());
        for (auto& pair : s.devices) {
            auto& d = pair.second;
            d.clock.reset(as_clock_quality_create(s.limits.max_age_ns,s.limits.uncertainty_ns,s.limits.jump_ns));
            if (!d.clock) throw std::bad_alloc();
            if (d.device.domain > AS_CLOCK_COMPAT_TELEMETRY &&
                !as_clock_quality_register(d.clock.get(),d.device.domain))
                throw std::runtime_error("device clock registration");
            s.opened.push_back(pair.first);
            if (d.device.open && !d.device.open()) throw std::runtime_error("device");
        }
        for (const auto& row : s.levels) for (auto i : row) {
            auto& m = s.nodes[i].module;
            s.started.push_back(i);
            if (m.start && !m.start()) throw std::runtime_error("module");
        }
        s.quitting = false;
        for (uint32_t i=0;i<s.limits.workers;++i) s.workers.emplace_back([owner=state]{owner->worker();});
        s.running = true;
        return true;
    } catch (...) { s.shutdown(); return false; }
}
void Engine::stop() {
    std::lock_guard<std::mutex> lock(state->control);
    state->shutdown();
}
Result Engine::push(const Observation& o) {
    std::unique_lock<std::mutex> lock(state->control,std::try_to_lock);
    if (!lock) { ++state->busy; return Result::busy; }
    return state->dispatch(o);
}
Result Engine::poll(uint32_t stream) {
    auto& s = *state;
    std::unique_lock<std::mutex> lock(s.control,std::try_to_lock);
    if (!lock) { ++s.busy; return Result::busy; }
    if (!s.running) return Result::stopped;
    s.published=false;
    auto it = s.devices.find(stream);
    if (it == s.devices.end() || !it->second.device.read) return Result::invalid;
    Observation obs{};
    try {
        if (!it->second.device.read(obs)) return Result::empty;
    } catch (...) { ++s.stats.failed; return Result::failed; }
    if (obs.stamp.stream != stream) { ++s.stats.rejected; return Result::invalid; }
    return s.dispatch(obs);
}
bool Engine::latest(const std::string& name, Observation& out) const {
    auto& s = *state;
    std::lock_guard<std::mutex> lock(s.control);
    const auto it = s.ids.find(name);
    if (!s.published || it == s.ids.end() ||
        !s.devices.at(s.current.stamp.stream).active[it->second]) return false;
    out = s.nodes[it->second].history;
    return true;
}
bool Engine::latestAt(const std::string& name,Observation& out,uint64_t now,uint64_t age) const {
    Observation candidate{};
    if (!latest(name,candidate) || now<candidate.estimate_ns ||
        now<candidate.stamp.arrival_ns || now-candidate.estimate_ns>age) return false;
    out=candidate;
    return true;
}
bool Engine::lastSuccess(const std::string& name,Observation& out) const {
    auto& s=*state;
    std::lock_guard<std::mutex> lock(s.control);
    const auto it=s.ids.find(name);
    if (!s.running || it==s.ids.end() || !s.nodes[it->second].history.stamp.sequence) return false;
    out=s.nodes[it->second].history;
    return true;
}
Report Engine::report() const {
    auto& s = *state;
    std::lock_guard<std::mutex> lock(s.control);
    auto report = s.stats;
    report.busy = s.busy.load();
    as_runtime_metrics_report(s.latency.get(),&report.latency);
    as_resource_governor_report(s.budget.get(),&report.memory);
    return report;
}
bool Engine::profile(const std::string& name, ASRuntimeReport& out) const {
    std::lock_guard<std::mutex> lock(state->control);
    auto it = state->ids.find(name);
    return it != state->ids.end() && as_runtime_metrics_report(state->nodes[it->second].metric.get(),&out);
}
} // namespace aerospatial
