#include "include/aerospatial_runtime.h"
#include "graph_config.hpp"
#include <algorithm>
#include <map>
#include <mutex>
#include <limits>
#include <stdexcept>

using namespace aerospatial;
struct ASGraphV1 {
    std::unique_ptr<Engine> engine;
    std::map<uint32_t,PortSchema> input;
    std::map<std::string,PortSchema> output;
    std::mutex mutex;
    bool published=false;
};

namespace {
thread_local bool within_host_hook=false;
struct HookGuard {
    HookGuard():old(within_host_hook) { within_host_hook=true; }
    ~HookGuard() { within_host_hook=old; }
    bool old;
};
struct HostContext {
    explicit HostContext(const ASGraphHostModuleV1& entry):value(entry.context),drop(entry.release) {
        if (entry.retain) { HookGuard guarded; entry.retain(value); }
    }
    ~HostContext() {
        if (drop) {
            HookGuard guarded;
            try { drop(value); } catch (...) { /* C hook contract forbids throwing. */ }
        }
    }
    void* value;
    ASGraphHostLifetimeV1 drop;
};
PortSchema native(const ASGraphPortV1& p) {
    return {static_cast<Kind>(p.kind),p.components,static_cast<SignalUnit>(p.unit),p.frame_id,p.version};
}
ASGraphPortV1 external(const PortSchema& p) {
    return {static_cast<uint32_t>(p.kind),p.components,static_cast<uint32_t>(p.unit),p.frame_id,p.version};
}
int status(Result result) {
    switch(result) {
        case Result::ok: return AS_GRAPH_OK_V1;
        case Result::invalid: return AS_GRAPH_INVALID_V1;
        case Result::clock: return AS_GRAPH_CLOCK_V1;
        case Result::busy: return AS_GRAPH_BUSY_V1;
        case Result::empty: return AS_GRAPH_EMPTY_V1;
        case Result::deadline: return AS_GRAPH_DEADLINE_V1;
        default: return AS_GRAPH_FAILED_V1;
    }
}
} // namespace

extern "C" int as_graph_open_v1(const char* manifest,size_t length,const ASGraphBindingV1* registry,
                            size_t count,uint64_t deadline,ASGraphV1** out) {
    return as_graph_open_with_clock_domains_v1(manifest,length,registry,count,deadline,nullptr,0,out);
}
extern "C" int as_graph_open_with_clock_domains_v1(const char* manifest,size_t length,
    const ASGraphBindingV1* registry,size_t count,uint64_t deadline,const uint32_t* ids,
    size_t id_count,ASGraphV1** out) {
    if (within_host_hook) return AS_GRAPH_BUSY_V1;
    if (!out || !manifest || !length || length>AS_GRAPH_MAX_DOCUMENT_V1 || !registry ||
        !count || count>256 || deadline>60'000'000'000ULL)
        return AS_GRAPH_INVALID_V1;
    ClockDomains domains;
    if (!domains.add(ids,id_count)) return AS_GRAPH_INVALID_V1;
    try {
        auto config=parseGraph({manifest,length},domains);
        auto handle=std::make_unique<ASGraphV1>();
        std::vector<GraphImplementation> implementations;
        std::map<std::pair<std::string,uint32_t>,PortSchema> schemas;
        for (size_t i=0;i<count;++i) {
            const auto& entry=registry[i];
            if (!entry.key || !entry.key_size || entry.key_size>AS_GRAPH_MAX_NAME_V1 || !entry.version ||
                (entry.operation!=AS_GRAPH_SOURCE_COPY_V1 && entry.operation!=AS_GRAPH_PARENT_COPY_V1))
                return AS_GRAPH_INVALID_V1;
            auto key=std::string(entry.key,entry.key_size);
            const auto port=native(entry.port);
            if (!validPort(port) || !schemas.emplace(std::make_pair(key,entry.version),port).second)
                return AS_GRAPH_INVALID_V1;
            const bool source=entry.operation==AS_GRAPH_SOURCE_COPY_V1;
            implementations.push_back({std::move(key),entry.version,[source,port] {
                Module m{"builtin",{},[source](const Inputs& in,Sample& sample){
                    sample=source?in.source.sample:*in.parents[0];
                    return true;
                }};
                if (source) m.source_port=port;
                else m.parent_ports={port};
                m.output_port=port;
                return m;
            }});
        }
        for(const auto& s:config.sources) handle->input.emplace(s.stream,s.port);
        for(const auto& n:config.nodes) {
            const auto it=schemas.find({n.implementation,n.version});
            if(it==schemas.end()) return AS_GRAPH_INVALID_V1;
            handle->output.emplace(n.name,it->second);
        }
        Limits l;
        if(deadline) l.deadline_ns=deadline;
        handle->engine=startGraph(config,implementations,l,nullptr,{},domains);
        *out=handle.release();
        return AS_GRAPH_OK_V1;
    } catch (const std::invalid_argument&) { return AS_GRAPH_INVALID_V1; }
    catch (...) { return AS_GRAPH_FAILED_V1; }
}

extern "C" int as_graph_open_host_v1(const char* manifest,size_t length,const ASGraphHostModuleV1* registry,
                            size_t count,uint64_t deadline,ASGraphV1** out) {
    return as_graph_open_host_with_clock_domains_v1(manifest,length,registry,count,deadline,nullptr,0,out);
}
extern "C" int as_graph_open_host_with_clock_domains_v1(const char* manifest,size_t length,
    const ASGraphHostModuleV1* registry,size_t count,uint64_t deadline,const uint32_t* ids,
    size_t id_count,ASGraphV1** out) {
    if (within_host_hook) return AS_GRAPH_BUSY_V1;
    if (!out || !manifest || !length || length>AS_GRAPH_MAX_DOCUMENT_V1 || !registry ||
        !count || count>256 || deadline>60'000'000'000ULL) return AS_GRAPH_INVALID_V1;
    ClockDomains domains;
    if (!domains.add(ids,id_count)) return AS_GRAPH_INVALID_V1;
    try {
        const auto config=parseGraph({manifest,length},domains);
        auto handle=std::make_unique<ASGraphV1>();
        for (const auto& s:config.sources) handle->input.emplace(s.stream,s.port);
        std::vector<GraphImplementation> implementations;
        std::map<std::pair<std::string,uint32_t>,PortSchema> outputs;
        for (size_t i=0;i<count;++i) {
            const auto& entry=registry[i];
            const bool source=entry.input_mode==AS_GRAPH_HOST_SOURCE_V1;
            if (!entry.key || !entry.key_size || entry.key_size>AS_GRAPH_MAX_NAME_V1 || !entry.version ||
                (!source && entry.input_mode!=AS_GRAPH_HOST_PARENTS_V1) ||
                !entry.inputs || !entry.input_count || entry.input_count>63 ||
                (source && entry.input_count!=1) || !entry.process ||
                (entry.context ? !(entry.retain && entry.release) : (entry.retain || entry.release)))
                return AS_GRAPH_INVALID_V1;
            const std::string key(entry.key,entry.key_size);
            const auto port=native(entry.output);
            if (!validPort(port) || !outputs.emplace(std::make_pair(key,entry.version),port).second)
                return AS_GRAPH_INVALID_V1;
            std::vector<PortSchema> inputs;
            for (size_t n=0;n<entry.input_count;++n) {
                auto input=native(entry.inputs[n]);
                if (!validPort(input)) return AS_GRAPH_INVALID_V1;
                inputs.push_back(input);
            }
            auto owner=std::make_shared<HostContext>(entry);
            implementations.push_back({key,entry.version,[owner,process=entry.process,port,inputs,source] {
                Module m{"host",{},[owner,process,source,port](const Inputs& in,Sample& sample){
                    std::array<const double*,63> values{};
                    std::array<size_t,63> lengths{};
                    const auto n=source?size_t{1}:in.count;
                    if (!n || n>values.size()) return false;
                    for (size_t i=0;i<n;++i) {
                        const auto& b=source?in.source.sample:*in.parents[i];
                        values[i]=b.values.data();
                        lengths[i]=b.size;
                    }
                    Sample candidate{};
                    candidate.kind=port.kind;
                    candidate.size=port.components;
                    candidate.values.fill(std::numeric_limits<double>::quiet_NaN());
                    HookGuard guarded;
                    if (process(owner->value,values.data(),lengths.data(),n,
                                candidate.values.data(),port.components)!=1 ||
                        !matchesPort(port,candidate)) return false;
                    sample=candidate;
                    return true;
                }};
                if (source) m.source_port=inputs[0];
                else m.parent_ports=inputs;
                m.output_port=port;
                return m;
            }});
        }
        for (const auto& n:config.nodes) {
            const auto it=outputs.find({n.implementation,n.version});
            if (it==outputs.end()) return AS_GRAPH_INVALID_V1;
            handle->output.emplace(n.name,it->second);
        }
        Limits limits;
        if (deadline) limits.deadline_ns=deadline;
        handle->engine=startGraph(config,implementations,limits,nullptr,{},domains);
        *out=handle.release();
        return AS_GRAPH_OK_V1;
    } catch (const std::invalid_argument&) { return AS_GRAPH_INVALID_V1; }
    catch (...) { return AS_GRAPH_FAILED_V1; }
}

extern "C" void as_graph_close_v1(ASGraphV1* graph) {
    if (!within_host_hook) delete graph;
}

extern "C" int as_graph_push_v1(ASGraphV1* graph,const ASGraphStampV1* stamp,
                                 const ASGraphPortV1* port,const double* values,size_t count) {
    if (within_host_hook) return AS_GRAPH_BUSY_V1;
    if(!graph) return AS_GRAPH_INVALID_V1;
    try {
        std::unique_lock<std::mutex> guard(graph->mutex,std::try_to_lock);
        if(!guard) return AS_GRAPH_BUSY_V1;
        graph->published=false;
        if(!stamp || !port || !values || count!=port->components || count>AS_GRAPH_MAX_COMPONENTS_V1)
            return AS_GRAPH_INVALID_V1;
        const auto declared=graph->input.find(stamp->stream);
        if(declared==graph->input.end() || !samePort(declared->second,native(*port)))
            return AS_GRAPH_INVALID_V1;
        Observation sample{};
        sample.stamp={stamp->stream,stamp->domain,stamp->sequence,stamp->source_ns,stamp->mapped_ns,
                      stamp->arrival_ns,stamp->uncertainty_ns};
        sample.sample.kind=declared->second.kind;
        sample.sample.size=port->components;
        std::copy_n(values,count,sample.sample.values.begin());
        const auto answer=status(graph->engine->push(sample));
        graph->published=answer==AS_GRAPH_OK_V1;
        return answer;
    } catch (...) { return AS_GRAPH_FAILED_V1; }
}

extern "C" int as_graph_read_v1(ASGraphV1* graph,const char* node,size_t size,int historical,
                                  ASGraphStampV1* stamp,ASGraphPortV1* port,double* values,
                                  size_t capacity,uint64_t* state_ns) {
    if (within_host_hook) return AS_GRAPH_BUSY_V1;
    if(!graph || !node || !size || size>AS_GRAPH_MAX_NAME_V1 || (historical!=0&&historical!=1) ||
       !stamp || !port || !values || !state_ns) return AS_GRAPH_INVALID_V1;
    try {
        std::lock_guard<std::mutex> guard(graph->mutex);
        const std::string name(node,size);
        const auto schema=graph->output.find(name);
        if(schema==graph->output.end() || capacity<schema->second.components) return AS_GRAPH_INVALID_V1;
        if(!historical && !graph->published) return AS_GRAPH_EMPTY_V1;
        Observation sample{};
        const auto found=historical?graph->engine->lastSuccess(name,sample):graph->engine->latest(name,sample);
        if(!found) return AS_GRAPH_EMPTY_V1;
        const auto& t=sample.stamp;
        *stamp={t.stream,t.domain,t.sequence,t.source_ns,t.mapped_ns,t.arrival_ns,t.uncertainty_ns};
        *port=external(schema->second);
        *state_ns=sample.estimate_ns;
        std::copy_n(sample.sample.values.begin(),sample.sample.size,values);
        return AS_GRAPH_OK_V1;
    } catch (...) { return AS_GRAPH_FAILED_V1; }
}

extern "C" int as_graph_profile_v1(ASGraphV1* graph,const char* node,size_t size,ASRuntimeReport* out) {
    if (within_host_hook) return AS_GRAPH_BUSY_V1;
    if (!graph || !node || !size || size>AS_GRAPH_MAX_NAME_V1 || !out)
        return AS_GRAPH_INVALID_V1;
    try {
        std::unique_lock<std::mutex> guard(graph->mutex,std::try_to_lock);
        if (!guard) return AS_GRAPH_BUSY_V1;
        const std::string name(node,size);
        if (!graph->output.count(name)) return AS_GRAPH_INVALID_V1;
        ASRuntimeReport snapshot{};
        if (!graph->engine->profile(name,snapshot)) return AS_GRAPH_FAILED_V1;
        *out=snapshot;
        return AS_GRAPH_OK_V1;
    } catch (...) { return AS_GRAPH_FAILED_V1; }
}
