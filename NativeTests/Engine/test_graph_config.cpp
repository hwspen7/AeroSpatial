#include "graph_config.hpp"
#include "test_common.h"
#include <algorithm>
#include <atomic>
#include <chrono>
#include <random>
#include <stdexcept>
#include <thread>
using namespace aerospatial;

namespace {
constexpr PortSchema head{Kind::head,3,SignalUnit::degrees,1,1};
constexpr PortSchema radians{Kind::head,3,SignalUnit::radians,1,1};
const std::string conformance=
    "AeroSpatialGraph 1\nsource 7 2 4 3 3 1 1\nsource 8 2 4 3 3 1 1\n"
    "node left offset 1 0 0\nnode right offset 2 0 0\nnode joined difference 1 1 7 2 right left\n";
Limits testLimits() {
    Limits l; l.deadline_ns=1'000'000'000; return l;
}
Module offset(double value) {
    Module m{"registered",{},[value](const Inputs& in,Sample& sample){
        sample=in.source.sample; sample.values[0]+=value;return true;
    }};
    m.source_port=head;m.output_port=head;
    return m;
}
Module difference() {
    Module m{"registered",{},[](const Inputs& in,Sample& sample){
        if (in.count!=2) return false;
        sample=*in.parents[0];sample.values[0]-=in.parents[1]->values[0];return true;
    }};
    m.output_port=head;m.parent_ports={head,head};
    return m;
}
Observation reading(uint32_t stream,uint64_t seq) {
    const auto time=1+seq*10000;
    return {{stream,AS_CLOCK_IPHONE,seq,time,time,time+100,1},{Kind::head,3,{3,4,5}}};
}
template<class F> bool rejects(F run) {
    try { run(); } catch(const std::invalid_argument&) { return true; }
    return false;
}
}

int main() {
    auto parsed=parseGraph(conformance);
    auto canonical=serializeGraph(parsed);
    REQUIRE(serializeGraph(parseGraph(canonical))==canonical);
    auto reversed=parsed;
    std::reverse(reversed.nodes.begin(),reversed.nodes.end());
    std::reverse(reversed.sources.begin(),reversed.sources.end());
    REQUIRE(serializeGraph(reversed)==canonical);
    auto registry=std::vector<GraphImplementation>{
        {"offset",1,[]{return offset(2);}},{"offset",2,[]{return offset(11);}},
        {"difference",1,difference},
    };
    {
        auto first=startGraph(parsed,registry,testLimits());
        auto second=startGraph(parseGraph(canonical),registry,testLimits());
        std::thread one([&]{for (uint64_t n=1;n<=128;++n) REQUIRE(first->push(reading(7,n))==Result::ok);});
        std::thread two([&]{for (uint64_t n=1;n<=128;++n) REQUIRE(second->push(reading(7,n))==Result::ok);});
        one.join();two.join();
        Observation q{};
        REQUIRE(first->latest("joined",q) && q.sample.values[0]==9 && q.stamp.sequence==128);
        REQUIRE(second->latest("joined",q) && q.sample.values[0]==9 && q.stamp.sequence==128);
        first->stop();
        REQUIRE(second->push(reading(8,1))==Result::ok);
        REQUIRE(!second->latest("joined",q));
        REQUIRE(second->latest("right",q) && q.sample.values[0]==14);
    }
    const std::string start="AeroSpatialGraph 1\nsource 7 2 4 3 3 1 1\n";
    const std::string good=start+"node node offset 1 0 0\n";
    for (const std::string& bad:std::vector<std::string>{
        "", "AeroSpatialGraph 2\n", good+"\n", good+"attach x\n", good+"node extra offset +1 0 0\n",
        start+"node node offset 4294967296 0 0\n", start+"node node offset 01 0 0\n",
        start+"node node offset 1 0 0", start+"node  node offset 1 0 0\n",
        start+"node node offset 1 0 0 \n", start+"node /plugin offset 1 0 0\n",
        good+"source 7 2 4 3 3 1 1\n", good+"node node offset 2 0 0\n",
        start+"node node offset 1 1 19 0\n", start+"node node offset 1 2 7 7 0\n",
        start+"node node offset 1 0 1 missing\n", start+"node node offset 1 0 1 node\n",
        start+"node l offset 1 0 1 r\nnode r offset 1 0 1 l\n",
        good+"node r offset 1 0 2 node node\n", good+"node r offset 1 0 0 too_many\n",
        good+"source 8 6 4 3 3 1 1\n", good+"source 8 2 4 3 1 1 1\n",
        good+"source 8 2 4 3 3 0 1\n", good+"source 8 2 4 3 3 1 0\n",
        good+"source 8 2 4 3 3 1 1\r\n", good+std::string(270000,'x')
    }) REQUIRE(rejects([&]{parseGraph(bad);}));
    {
        int starts=0,makes=0;
        registry[0].make=[&]{++makes;auto m=offset(2);m.start=[&]{++starts;return true;};return m;};
        auto wrong=parsed;
        wrong.nodes.back().version=99;
        REQUIRE(rejects([&]{startGraph(wrong,registry);}));
        REQUIRE(starts==0 && makes==0);
        wrong=parsed;wrong.sources.back().port=radians;
        REQUIRE(rejects([&]{startGraph(wrong,registry);}));
        REQUIRE(starts==0 && makes==1);
        wrong=parsed;wrong.nodes.back().parents.pop_back();
        REQUIRE(rejects([&]{startGraph(wrong,registry);}));
        auto duplicate=registry;duplicate.push_back(registry.front());
        REQUIRE(rejects([&]{startGraph(parsed,duplicate);}));
        REQUIRE(starts==0);
        registry[1].make=[] { auto m=offset(0);m.bind=[](Module& bound){bound.output_port.reset();};return m;};
        REQUIRE(rejects([&]{startGraph(parsed,registry);}));
        REQUIRE(starts==0);
    }
    {
        auto reg=std::vector<GraphImplementation>{{"offset",1,[]{return offset(2);}}};
        int started=0, stopped=0;
        reg[0].make=[&] {
            auto m=offset(2);
            m.start=[&]{++started;return false;};m.stop=[&]{++stopped;};
            return m;
        };
        auto* budget=as_resource_governor_create(65536);
        REQUIRE(budget);
        REQUIRE(rejects([&]{startGraph(parseGraph(good),reg,{},budget);}));
        REQUIRE(started==1 && stopped==1);
        ASResourceReport report{};
        REQUIRE(as_resource_governor_report(budget,&report) && report.live_bytes==0);
        as_resource_governor_destroy(budget);
    }
    {
        auto layout=parseGraph(good);
        int starts=0,stops=0;
        bool supplied=false;
        Device adapter{7,2,Kind::head,[&]{++starts;return true;},[&](Observation& q){
            if (supplied) return false;
            supplied=true;q=reading(7,1);return true;
        },[&]{++stops;},head};
        auto local=std::vector<GraphImplementation>{{"offset",1,[]{return offset(2);}}};
        auto mismatched=adapter;mismatched.port=radians;
        REQUIRE(rejects([&]{startGraph(layout,local,{},nullptr,{mismatched});}));
        REQUIRE(starts==0 && stops==0);
        {
            auto engine=startGraph(layout,local,testLimits(),nullptr,{adapter});
            REQUIRE(starts==1);
            REQUIRE(engine->poll(7)==Result::ok);
            Observation result{};
            REQUIRE(engine->latest("node",result) && result.sample.values[0]==5);
            REQUIRE(engine->poll(7)==Result::empty && !engine->latest("node",result));
            REQUIRE(engine->lastSuccess("node",result) && result.stamp.sequence==1);
        }
        REQUIRE(stops==1);
    }
    {
        // A bind failure cannot steal the name of an existing node, nor
        // prevent retrying with the original declaration.
        Engine engine(testLimits());
        REQUIRE(engine.attach({7,2,Kind::head,{},{},{},head}));
        auto base=offset(2);
        REQUIRE(engine.add(base));
        auto binding=offset(3);binding.name="fresh";
        binding.bind=[](Module& m){m.name="registered";};
        REQUIRE(!engine.add(binding));
        binding.bind=[](Module&){throw std::invalid_argument("configuration");};
        REQUIRE(!engine.add(binding));
        binding.bind={};
        REQUIRE(engine.add(binding) && engine.start());
        REQUIRE(engine.push(reading(7,1))==Result::ok);
        Observation q{};
        REQUIRE(engine.latest("registered",q) && q.sample.values[0]==5);
        REQUIRE(engine.latest("fresh",q) && q.sample.values[0]==6);
    }
    {
        // Exercise every node slot and a worst-order dependency chain.
        auto chain=parseGraph(good);
        for (unsigned n=1;n<64;++n) {
            auto previous=n==1?"node":"link"+std::to_string(n-1);
            chain.nodes.push_back({"link"+std::to_string(n),"copy",1,{}, {previous}});
        }
        auto copy=[] {
            Module m{"registry",{},[](const Inputs& in,Sample& s){s=*in.parents[0];return true;}};
            m.parent_ports={head};m.output_port=head;
            return m;
        };
        auto regs=std::vector<GraphImplementation>{{"offset",1,[]{return offset(2);}},{"copy",1,copy}};
        auto sorted=serializeGraph(chain);
        auto graph=startGraph(parseGraph(sorted),regs,testLimits());
        REQUIRE(graph->push(reading(7,1))==Result::ok);
        Observation result{};
        REQUIRE(graph->latest("link63",result) && result.sample.values[0]==5);
        auto limits=testLimits();limits.payload_bytes=256;
        REQUIRE(rejects([&]{startGraph(chain,regs,limits);}));
        chain.nodes.push_back({"overflow","copy",1,{},{"link63"}});
        REQUIRE(rejects([&]{serializeGraph(chain);}));
    }
    {
        // Mutational consistency with a fixed seed, no runtime callbacks.
        std::mt19937 seed(224109);
        for (size_t i=0;i<4096;++i) {
            auto candidate=canonical;
            const auto at=seed()%candidate.size();
            if (i%3==0) candidate.erase(at,1);
            else if(i%3==1) candidate.insert(at,1,static_cast<char>(seed()%128));
            else candidate[at]=static_cast<char>(seed()%128);
            std::optional<GraphConfig> valid;
            try { valid=parseGraph(candidate); } catch(const std::invalid_argument&) { }
            if (valid) {
                auto stable=serializeGraph(*valid);
                REQUIRE(serializeGraph(parseGraph(stable))==stable);
            }
        }
    }
    {
        using namespace std::chrono_literals;
        struct Context {
            std::atomic<int> refs{0};
            std::atomic<bool> entered{false}, allow_return{false};
            std::atomic<int> reentry{-1};
            ASGraphV1* graph=nullptr;
        } state;
        const char manifest[]="AeroSpatialGraph 1\nsource 7 2 4 3 3 1 1\nnode b blocked 1 0 0\n";
        const ASGraphPortV1 port{4,3,3,1,1};
        ASGraphHostModuleV1 impl{};
        impl.key="blocked"; impl.key_size=7; impl.version=1; impl.inputs=&port;
        impl.input_count=1; impl.output=port; impl.context=&state;
        impl.retain=[](void* context){++static_cast<Context*>(context)->refs;};
        impl.release=[](void* context){--static_cast<Context*>(context)->refs;};
        impl.process=[](void* context,const double* const* in,const size_t*,size_t,double* out,size_t) {
            auto& s=*static_cast<Context*>(context);
            ASGraphStampV1 stamp{};
            ASGraphPortV1 port{};
            double val[3]{};
            uint64_t epoch=0;
            s.reentry=as_graph_read_v1(s.graph,"b",1,0,&stamp,&port,val,3,&epoch);
            s.entered=true;
            while(!s.allow_return) std::this_thread::sleep_for(std::chrono::milliseconds(1));
            std::copy_n(in[0],3,out);
            return 1;
        };
        REQUIRE(as_graph_open_host_v1(manifest,sizeof(manifest)-1,&impl,1,25'000'000,&state.graph)==AS_GRAPH_OK_V1);
        REQUIRE(state.refs==1);
        ASGraphStampV1 stamp{7,2,1,1000,1000,1001,0};
        const double val[3]{1,2,3};
        REQUIRE(as_graph_push_v1(state.graph,&stamp,&port,val,3)==AS_GRAPH_DEADLINE_V1);
        const auto before_close=std::chrono::steady_clock::now()+2s;
        while (!state.entered && std::chrono::steady_clock::now()<before_close) std::this_thread::sleep_for(1ms);
        REQUIRE(state.entered && state.reentry==AS_GRAPH_BUSY_V1);
        // Closing a retired graph must not free context while its callback runs.
        as_graph_close_v1(state.graph);
        REQUIRE(state.refs==1);
        state.allow_return=true;
        const auto drained=std::chrono::steady_clock::now()+2s;
        while (state.refs && std::chrono::steady_clock::now()<drained) std::this_thread::sleep_for(1ms);
        REQUIRE(state.refs==0);
    }

}
