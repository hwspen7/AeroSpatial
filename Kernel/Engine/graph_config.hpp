#pragma once
#include "engine.hpp"
#include <string_view>

namespace aerospatial {
// Portable, bounded ASCII graph manifest; never loads or runs code from a file.
// Source records name full semantic port contracts. Module keys and versions
// select factories in the host-owned allowlist. Parent edge order is explicit.
struct GraphSource {
    uint32_t stream{}, domain{};
    PortSchema port{};
};
struct GraphNode {
    std::string name, implementation;
    uint32_t version{};
    std::vector<uint32_t> streams{};
    std::vector<std::string> parents{};
};
struct GraphConfig {
    std::vector<GraphSource> sources;
    std::vector<GraphNode> nodes;
};
struct GraphImplementation {
    std::string key;
    uint32_t version{};
    // Factory returns a fresh, typed descriptor. It must not open devices
    // or start background work; use Engine module lifecycle hooks for that.
    std::function<Module()> make;
};

GraphConfig parseGraph(std::string_view);
std::string serializeGraph(const GraphConfig&);
GraphConfig parseGraph(std::string_view,const ClockDomains&);
std::string serializeGraph(const GraphConfig&,const ClockDomains&);
// Optional adapters must cover exactly the declared sources. An empty list
// creates push-only inputs; adapters are never loaded by a manifest.
std::unique_ptr<Engine> startGraph(const GraphConfig&, const std::vector<GraphImplementation>&,
                                   Limits = {}, ASResourceGovernor* shared = nullptr,
                                   const std::vector<Device>& adapters = {});
std::unique_ptr<Engine> startGraph(const GraphConfig&, const std::vector<GraphImplementation>&,
                                   Limits, ASResourceGovernor*, const std::vector<Device>&,
                                   const ClockDomains&);
} // namespace aerospatial
