#include "graph_config.hpp"
#include <algorithm>
#include <charconv>
#include <map>
#include <set>
#include <stdexcept>

namespace aerospatial {
namespace {
constexpr size_t limit = 64;
constexpr size_t max_document = 256 * 1024;
constexpr std::string_view header = "AeroSpatialGraph 1";

[[noreturn]] void invalid(const char* reason) { throw std::invalid_argument(reason); }
bool ident(std::string_view text) {
    return !text.empty() && text.size()<=96 && std::all_of(text.begin(),text.end(),[](char c){
        return (c>='a'&&c<='z') || (c>='A'&&c<='Z') || (c>='0'&&c<='9') ||
               c=='_' || c=='-' || c=='.';
    });
}
uint32_t number(std::string_view t) {
    uint32_t out{};
    const auto res=std::from_chars(t.data(),t.data()+t.size(),out);
    if (res.ec!=std::errc{} || res.ptr!=t.data()+t.size() || (t.size()>1 && t.front()=='0'))
        invalid("invalid graph integer");
    return out;
}
std::vector<std::string_view> fields(std::string_view line) {
    std::vector<std::string_view> out;
    while (!line.empty()) {
        const auto pos=line.find(' ');
        auto label=line.substr(0,pos);
        if (label.empty() || out.size()>=2*limit+6) invalid("invalid graph record fields");
        out.push_back(label);
        if (pos==line.npos) return out;
        line.remove_prefix(pos+1);
    }
    invalid("empty graph record or trailing space");
}
void validate(const GraphConfig& graph,const ClockDomains& clocks) {
    if (graph.sources.empty() || graph.nodes.empty() || graph.sources.size()>limit || graph.nodes.size()>limit)
        invalid("invalid graph size");
    std::set<uint32_t> sources;
    for (const auto& s:graph.sources)
        if (!s.stream || !clocks.contains(s.domain) ||
            !validPort(s.port) || !sources.insert(s.stream).second)
            invalid("invalid or duplicate source");
    std::set<std::string> nodes;
    for (const auto& n:graph.nodes) {
        if (!ident(n.name) || !ident(n.implementation) || !n.version ||
            !nodes.insert(n.name).second || n.streams.size()>limit || n.parents.size()>=limit)
            invalid("invalid or duplicate node");
        std::set<uint32_t> streams;
        for (auto s:n.streams)
            if (!sources.count(s) || !streams.insert(s).second)
                invalid("unknown or duplicate stream");
        std::set<std::string> parents;
        for (const auto& p:n.parents)
            if (!ident(p) || p==n.name || !parents.insert(p).second)
                invalid("invalid or duplicate parent");
    }
    for (const auto& n:graph.nodes)
        for (const auto& p:n.parents)
            if (!nodes.count(p)) invalid("unknown parent");
    std::set<std::string> resolved;
    while (resolved.size()<nodes.size()) {
        const auto before=resolved.size();
        for (const auto& n:graph.nodes)
            if (std::all_of(n.parents.begin(),n.parents.end(),[&](const std::string& p){return resolved.count(p)!=0;}))
                resolved.insert(n.name);
        if (resolved.size()==before) invalid("cycle in processing graph");
    }
}
template<class V> void append(std::string& out,V n) { out+=" ";out+=std::to_string(n); }
void word(std::string& out,const std::string& s) { out+=" ";out+=s; }
} // namespace

GraphConfig parseGraph(std::string_view document) {
    return parseGraph(document,ClockDomains{});
}
GraphConfig parseGraph(std::string_view document,const ClockDomains& clocks) {
    if (document.size()>max_document || document.substr(0,header.size())!=header ||
        document.size()<=header.size() || document[header.size()]!='\n')
        invalid("unsupported graph version or oversized document");
    document.remove_prefix(header.size()+1);
    GraphConfig graph;
    while (!document.empty()) {
        const auto end=document.find('\n');
        if (end==document.npos || end>8192) invalid("invalid graph line length");
        auto record=fields(document.substr(0,end));
        document.remove_prefix(end+1);
        if (record[0]=="source") {
            if (record.size()!=8 || graph.sources.size()==limit) invalid("invalid source record");
            graph.sources.push_back({number(record[1]),number(record[2]),{
                static_cast<Kind>(number(record[3])),number(record[4]),
                static_cast<SignalUnit>(number(record[5])),number(record[6]),number(record[7])}});
        } else if (record[0]=="node") {
            if (record.size()<6 || graph.nodes.size()==limit || !ident(record[1]) || !ident(record[2]))
                invalid("invalid node record");
            GraphNode node{std::string(record[1]),std::string(record[2]),number(record[3])};
            const auto ns=number(record[4]);
            if (ns>limit || ns+6>record.size()) invalid("invalid stream route list");
            for (size_t i=0;i<ns;++i) node.streams.push_back(number(record[5+i]));
            const auto np=number(record[5+ns]);
            if (np>=limit || record.size()!=6+ns+np) invalid("invalid parent list");
            for (size_t i=0;i<np;++i) node.parents.emplace_back(record[6+ns+i]);
            graph.nodes.push_back(std::move(node));
        } else invalid("unknown graph record type");
    }
    validate(graph,clocks);
    return graph;
}

std::string serializeGraph(const GraphConfig& graph) {
    return serializeGraph(graph,ClockDomains{});
}
std::string serializeGraph(const GraphConfig& graph,const ClockDomains& clocks) {
    validate(graph,clocks);
    auto copy=graph;
    std::sort(copy.sources.begin(),copy.sources.end(),[](const auto& a,const auto& b){return a.stream<b.stream;});
    std::sort(copy.nodes.begin(),copy.nodes.end(),[](const auto& a,const auto& b){return a.name<b.name;});
    std::string out(header);
    out+='\n';
    for (const auto& s:copy.sources) {
        out+="source";
        append(out,s.stream);append(out,s.domain);append(out,static_cast<uint32_t>(s.port.kind));
        append(out,s.port.components);append(out,static_cast<uint32_t>(s.port.unit));
        append(out,s.port.frame_id);append(out,s.port.version);out+='\n';
    }
    for (auto& n:copy.nodes) {
        out+="node";
        word(out,n.name);word(out,n.implementation);append(out,n.version);
        std::sort(n.streams.begin(),n.streams.end());
        append(out,n.streams.size());for(auto route:n.streams) append(out,route);
        append(out,n.parents.size());for(const auto& p:n.parents) word(out,p);
        out+='\n';
    }
    if (out.size()>max_document) invalid("graph document too large");
    return out;
}

std::unique_ptr<Engine> startGraph(const GraphConfig& graph, const std::vector<GraphImplementation>& registry,
                                   Limits limits, ASResourceGovernor* shared, const std::vector<Device>& adapters) {
    return startGraph(graph,registry,limits,shared,adapters,ClockDomains{});
}
std::unique_ptr<Engine> startGraph(const GraphConfig& graph,const std::vector<GraphImplementation>& registry,
                                   Limits limits,ASResourceGovernor* shared,const std::vector<Device>& adapters,
                                   const ClockDomains& clocks) {
    validate(graph,clocks);
    if (registry.size()>256) invalid("graph registry is too large");
    std::map<std::pair<std::string,uint32_t>,const GraphImplementation*> available;
    for (const auto& item:registry)
        if (!ident(item.key) || !item.version || !item.make ||
            !available.emplace(std::make_pair(item.key,item.version),&item).second)
            invalid("invalid or duplicate implementation");
    std::vector<const GraphImplementation*> selected;
    for (const auto& n:graph.nodes) {
        const auto impl=available.find({n.implementation,n.version});
        if (impl==available.end()) invalid("unknown module implementation or version");
        selected.push_back(impl->second);
    }
    std::map<uint32_t,const Device*> devices;
    if (!adapters.empty() && adapters.size()!=graph.sources.size())
        invalid("adapter set does not match declared sources");
    for (const auto& adapter:adapters)
        if (!devices.emplace(adapter.stream,&adapter).second)
            invalid("duplicate adapter");
    auto engine=std::make_unique<Engine>(limits,shared,clocks);
    for (const auto& s:graph.sources) {
        if (adapters.empty()) {
            if (!engine->attach({s.stream,s.domain,s.port.kind,{},{},{},s.port}))
                invalid("cannot attach graph source");
        } else {
            const auto found=devices.find(s.stream);
            if (found==devices.end()) invalid("missing declared adapter");
            const auto& adapter=*found->second;
            if (adapter.domain!=s.domain || adapter.kind!=s.port.kind ||
                !adapter.port || !samePort(*adapter.port,s.port) || !engine->attach(adapter))
                invalid("adapter does not implement declared source contract");
        }
    }
    for (size_t i=0;i<graph.nodes.size();++i) {
        const auto& n=graph.nodes[i];
        auto module=selected[i]->make();
        if (!module.output_port || n.parents.size()!=module.parent_ports.size() ||
            (n.parents.empty() && !module.source_port)) invalid("implementation lacks complete typed ports");
        module.name=n.name;module.parents=n.parents;module.streams=n.streams;
        if (!engine->add(std::move(module))) invalid("cannot register typed graph node");
    }
    if (!engine->start()) invalid("graph rejected its routes, contracts, resources or startup hooks");
    return engine;
}
} // namespace aerospatial
