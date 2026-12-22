#include "test_common.h"
#include "temporal_join.hpp"
#include "modules.hpp"
#include "aerospatial_wire.h"
#include <stdexcept>
#include <thread>
#include <vector>
using namespace aerospatial;

constexpr PortSchema angles{Kind::head,3,SignalUnit::degrees,11,1};
constexpr PortSchema radians{Kind::head,3,SignalUnit::radians,11,1};
constexpr PortSchema feature{Kind::features,4,SignalUnit::descriptor,22,2};
constexpr PortSchema imu{Kind::imu,6,SignalUnit::specific_force_and_rate,33,1};
constexpr JoinLimits limits{4,42,10,100};
static std::vector<JoinPort> ports() { return {{1,2,feature},{2,1,angles},{3,3,imu}}; }
static Observation sample(uint32_t stream,uint64_t n,uint64_t t,PortSchema p,uint64_t uncertainty=1) {
    return {{stream,stream==1?2u:stream==2?1u:3u,n,t,t,t+1,uncertainty},
            {p.kind,p.components,{1,2,3,4,5,6}}};
}
static bool accepts_mismatched_edge(PortSchema source, PortSchema required, PortSchema output, PortSchema input) {
    Engine graph;
    REQUIRE(graph.attach({2,1,source.kind,{},{},{},source}));
    Module first{"upstream",{},[&](const Inputs& in,Sample& value){value=in.source.sample;return true;}};
    first.source_port=required;first.output_port=output;
    Module second{"consumer",{"upstream"},[](const Inputs& in,Sample& value){value=*in.parents[0];return true;}};
    second.parent_ports={input};
    REQUIRE(graph.add(first));
    REQUIRE(graph.add(second));
    return graph.start();
}
int main() {
    {
        REQUIRE(accepts_mismatched_edge(angles,angles,angles,angles));
        REQUIRE(!accepts_mismatched_edge(angles,radians,angles,angles));
        REQUIRE(!accepts_mismatched_edge(angles,angles,angles,radians));
        auto wrong=angles; ++wrong.frame_id;
        REQUIRE(!accepts_mismatched_edge(angles,angles,angles,wrong));
        wrong=angles; ++wrong.version;
        REQUIRE(!accepts_mismatched_edge(angles,angles,angles,wrong));
        Engine graph;
        REQUIRE(graph.attach({2,1,Kind::head,{},{},{},angles}));
        Module wrong_output{"wrong",{},[](const Inputs&,Sample& out){out={Kind::features,3,{1,2,3}};return true;}};
        wrong_output.output_port=angles;
        REQUIRE(graph.add(wrong_output));
        REQUIRE(graph.start());
        REQUIRE(graph.push(sample(2,1,100,angles))==Result::failed);
        Observation out{};
        REQUIRE(!graph.latest("wrong",out));
        // Failed typed output may not consume the source sequence.
        REQUIRE(graph.push(sample(2,1,100,angles))==Result::failed);
    }
    {
        const auto passthrough=[](const Inputs& in,Sample& out){out=in.source.sample;return true;};
        Module gpu{"typed",{},passthrough};
        gpu.backend=Backend::gpu;
        gpu.source_port=angles;
        gpu.output_port=angles;
        Module cpu=gpu;
        cpu.backend=Backend::cpu;
        gpu.available=[](Backend){return false;};
        auto selected=selectBackend(gpu,cpu);
        REQUIRE(selected.choice==BackendChoice::cpu_fallback && selected.module->backend==Backend::cpu);
        gpu.available=[](Backend value){return value==Backend::gpu;};
        REQUIRE(selectBackend(gpu,cpu).choice==BackendChoice::primary);
        gpu.available=[](Backend)->bool{throw std::runtime_error("probe failed");};
        REQUIRE(selectBackend(gpu,cpu).choice==BackendChoice::cpu_fallback);
        cpu.available=[](Backend){return false;};
        REQUIRE(selectBackend(gpu,cpu).choice==BackendChoice::unavailable);
        REQUIRE(selectBackend(cpu,cpu).choice==BackendChoice::unavailable);
        cpu.output_port=radians;
        REQUIRE(selectBackend(gpu,cpu).choice==BackendChoice::incompatible);
    }
    {
        TemporalJoin join(ports(),limits);
        JoinBatch result;
        REQUIRE(join.push(sample(2,1,96,angles),angles,42)==JoinOffer::accepted);
        REQUIRE(join.push(sample(3,1,102,imu),imu,42)==JoinOffer::accepted);
        REQUIRE(join.push(sample(1,1,100,feature),feature,42)==JoinOffer::accepted);
        REQUIRE(join.push(sample(2,2,102,angles),angles,42)==JoinOffer::accepted);
        REQUIRE(join.next(109,result)==JoinNext::empty);
        REQUIRE(join.next(110,result)==JoinNext::joined && result.count==3 && result.anchor_ns==100);
        REQUIRE(result.watermark_ns==110 && result.reference_clock_id==42 && result.worst_bound_ns==4);
        REQUIRE(result.observations[1].stamp.sequence==2 && result.observations[2].stamp.domain==3);
        REQUIRE(join.next(109,result)==JoinNext::invalid_watermark && result.count==0);
        REQUIRE(join.push(sample(2,3,110,angles),angles,42)==JoinOffer::late);
        REQUIRE(join.push(sample(2,3,120,angles),radians,42)==JoinOffer::invalid);
        REQUIRE(join.push(sample(2,3,120,angles),angles,43)==JoinOffer::invalid);
        REQUIRE(join.push(sample(2,2,120,angles),angles,42)==JoinOffer::regression);
        REQUIRE(join.push(sample(2,3,120,angles),angles,42)==JoinOffer::accepted);
        REQUIRE(join.push(sample(1,2,121,feature),feature,42)==JoinOffer::accepted);
        REQUIRE(join.push(sample(3,2,127,imu,8),imu,42)==JoinOffer::accepted);
        REQUIRE(join.next(131,result)==JoinNext::empty && result.count==0);
        REQUIRE(join.stats().dropped_anchors==1 && join.stats().joined==1);
        REQUIRE(join.stats().late==1 && join.stats().invalid==2 && join.stats().regressions==1);
    }
    {
        auto schema=ports();
        schema[0].domain=AS_CLOCK_IPHONE;
        auto* g=as_resource_governor_create(sizeof(Observation)*3*limits.capacity_per_port);
        REQUIRE(g);
        {
            TemporalJoin join(schema,limits,g);
            ASResourceReport bytes{};
            REQUIRE(as_resource_governor_report(g,&bytes));
            REQUIRE(bytes.live_bytes==sizeof(Observation)*3*limits.capacity_per_port);
            bool exhausted=false;
            try { TemporalJoin other(schema,limits,g); } catch(const std::runtime_error&) { exhausted=true; }
            REQUIRE(exhausted);
            for(uint64_t n=1;n<=4;++n)
                REQUIRE(join.push(sample(1,n,100+n,feature),feature,42)==JoinOffer::accepted);
            REQUIRE(join.push(sample(1,5,105,feature),feature,42)==JoinOffer::full);
            JoinBatch out{};
            REQUIRE(join.next(114,out)==JoinNext::empty);
            REQUIRE(join.stats().dropped_anchors==4 && join.stats().full==1 && join.stats().high_water==4);
            REQUIRE(join.push(sample(1,5,200,feature),feature,42)==JoinOffer::accepted);
            REQUIRE(join.push(sample(1,6,UINT64_MAX-2,feature),feature,42)==JoinOffer::invalid);
        }
        ASResourceReport bytes{};
        REQUIRE(as_resource_governor_report(g,&bytes) && bytes.live_bytes==0);
        as_resource_governor_destroy(g);
    }
    {
        auto schema=std::vector<JoinPort>{{1,2,feature},{3,3,imu,JoinPolicy::linear_imu}};
        TemporalJoin join(schema,limits);
        auto lo=sample(3,1,97,imu), hi=sample(3,2,105,imu);
        hi.sample.values[0]=9;
        REQUIRE(join.push(lo,imu,42)==JoinOffer::accepted);
        REQUIRE(join.push(hi,imu,42)==JoinOffer::accepted);
        REQUIRE(join.push(sample(1,1,100,feature),feature,42)==JoinOffer::accepted);
        REQUIRE(join.push(sample(1,2,102,feature),feature,42)==JoinOffer::accepted);
        REQUIRE(join.push(sample(1,3,105,feature),feature,42)==JoinOffer::accepted);
        REQUIRE(join.push(sample(1,4,108,feature),feature,42)==JoinOffer::accepted);
        JoinBatch result{};
        REQUIRE(join.next(109,result)==JoinNext::empty);
        REQUIRE(join.next(115,result)==JoinNext::joined && result.anchor_ns==100);
        REQUIRE(result.worst_bound_ns==7 && !result.interpolated[0]);
        REQUIRE(result.observations[1].stamp.mapped_ns==97 && result.observations[1].sample.values[0]==1);
        REQUIRE(result.interpolated[1] && result.interpolated[1]->upper.stamp.sequence==2);
        REQUIRE(result.interpolated[1]->at_anchor.values[0]==4);
        REQUIRE(join.next(115,result)==JoinNext::joined && result.anchor_ns==102);
        REQUIRE(result.interpolated[1] && result.interpolated[1]->at_anchor.values[0]==6);
        REQUIRE(join.next(115,result)==JoinNext::joined && result.anchor_ns==105);
        REQUIRE(!result.interpolated[1] && result.observations[1].stamp.sequence==2);
        REQUIRE(join.next(118,result)==JoinNext::empty && join.stats().dropped_anchors==1);
        REQUIRE(join.next(130,result)==JoinNext::empty && join.stats().queued==0);
        for (uint64_t mode=0;mode<3;++mode) {
            TemporalJoin bad(schema,limits);
            REQUIRE(bad.push(sample(1,1,100,feature),feature,42)==JoinOffer::accepted);
            REQUIRE(bad.push(sample(3,1,mode==1?99:97,imu),imu,42)==JoinOffer::accepted);
            if(mode!=2)
                REQUIRE(bad.push(sample(3,mode==0?3:2,105,imu),imu,42)==JoinOffer::accepted);
            REQUIRE(bad.next(110,result)==JoinNext::empty && !result.interpolated[1]);
            REQUIRE(bad.stats().dropped_anchors==1);
        }
        for(int mode=0;mode<3;++mode) {
            auto invalid=schema;
            auto restricted=limits;
            if(mode==0) invalid[0].policy=JoinPolicy::linear_imu;
            if(mode==1) invalid[1].schema=angles;
            if(mode==2) restricted.capacity_per_port=1;
            bool rejected=false;
            try { TemporalJoin unsupported(invalid,restricted); } catch(const std::invalid_argument&) { rejected=true; }
            REQUIRE(rejected);
        }
    }
    {
        // Persistent unequal rates: bounded memory, no relabelled endpoint,
        // FIFO watermark progression and stable output over long replay.
        TemporalJoin join({{1,2,feature},{3,3,imu,JoinPolicy::linear_imu}},limits);
        JoinBatch result{};
        for(uint64_t n=1;n<=4096;++n) {
            const uint64_t start=n*25;
            for(uint64_t k=0;k<3;++k) {
                auto frame=sample(3,(n-1)*3+k+1,start+k*4,imu,0);
                frame.sample.values[0]=double(k*4);
                REQUIRE(join.push(frame,imu,42)==JoinOffer::accepted);
            }
            REQUIRE(join.push(sample(1,n,start+6,feature,0),feature,42)==JoinOffer::accepted);
            REQUIRE(join.next(start+16,result)==JoinNext::joined);
            REQUIRE(result.anchor_ns==start+6 && result.interpolated[1]);
            REQUIRE(result.interpolated[1]->at_anchor.values[0]==6);
            REQUIRE(result.worst_bound_ns==2);
            REQUIRE(join.next(start+21,result)==JoinNext::empty);
            REQUIRE(join.stats().queued==0);
        }
        REQUIRE(join.stats().joined==4096 && join.stats().dropped_anchors==0);
        REQUIRE(join.stats().high_water==4);
    }
    {
        // Low-rate passive position: only a provably past sample is reusable.
        constexpr PortSchema position{Kind::position,4,SignalUnit::meters,22,1};
        TemporalJoin join({{1,2,feature},{3,3,position,JoinPolicy::causal_position}},limits);
        for (uint64_t t : {100u,103u,107u,110u})
            REQUIRE(join.push(sample(1,t,t,feature),feature,42)==JoinOffer::accepted);
        REQUIRE(join.push(sample(3,1,96,position),position,42)==JoinOffer::accepted);
        REQUIRE(join.push(sample(3,2,106,position),position,42)==JoinOffer::accepted);
        JoinBatch out{};
        REQUIRE(join.next(120,out)==JoinNext::joined);
        REQUIRE(out.anchor_ns==100 && out.observations[1].stamp.sequence==1 && out.worst_bound_ns==6);
        REQUIRE(join.next(120,out)==JoinNext::joined);
        REQUIRE(out.anchor_ns==103 && out.observations[1].stamp.sequence==1 && out.worst_bound_ns==9);
        // At 107 the 106±1 and 107±1 bounds overlap; 96 is stale.
        REQUIRE(join.next(120,out)==JoinNext::joined);
        REQUIRE(out.anchor_ns==110 && out.observations[1].stamp.sequence==2 && !out.interpolated[1]);
        REQUIRE(join.stats().dropped_anchors==1);
        bool rejected=false;
        try {
            TemporalJoin wrong({{1,2,feature},{3,3,imu,JoinPolicy::causal_position}},limits);
        } catch (const std::invalid_argument&) { rejected=true; }
        REQUIRE(rejected);
    }
    {
        // Real bounded event bus, real binary codec, and a known external clock fit.
        ASBusConfig config{1,2};
        std::unique_ptr<ASBus,decltype(&as_bus_destroy)> bus(as_bus_create(&config),as_bus_destroy);
        REQUIRE(bus && as_bus_add_topic(bus.get(),{ASBUS_HEAD,2,AS_HEAD_WIRE_BYTES,ASBUS_OVERWRITE_OLDEST})==ASBUS_OK);
        TemporalJoin join({{3,3,feature},{ASBUS_HEAD,1,angles}},JoinLimits{1,42,10,100});
        const auto mapper=[](const ASBusHeader& h) -> std::optional<MappedBusClock> {
            return MappedBusClock{42,h.timestamp_ns+900,1};
        };
        TemporalBusIngress ingress(bus.get(),join,{ASBUS_HEAD,1,angles},AS_HEAD_WIRE_KIND,
                                    AS_HEAD_WIRE_BYTES,mapper,decodeHeadBusSample);
        const auto publish=[&](uint64_t source,uint32_t quality=ASBUS_QUALITY_VALID) {
            std::array<uint8_t,AS_HEAD_WIRE_BYTES> bytes{};
            REQUIRE(as_head_wire_pack(double(source)*1e-9,11,12,13,bytes.data(),bytes.size()));
            ASBusHeader h{source,0,0,ASBUS_HEAD,1,quality,AS_HEAD_WIRE_KIND};
            REQUIRE(as_bus_publish(bus.get(),h,bytes.data(),bytes.size())==ASBUS_OK);
        };
        auto shot=[](uint64_t seq,uint64_t t) { return sample(3,seq,t,feature); };
        JoinBatch out{};
        REQUIRE(ingress.poll(1000)==BusIngressResult::empty);
        publish(98); publish(122);
        REQUIRE(ingress.poll(1000)==BusIngressResult::accepted);
        REQUIRE(ingress.poll(1025)==BusIngressResult::full);
        REQUIRE(join.push(shot(1,1000),feature,42)==JoinOffer::accepted);
        REQUIRE(join.next(1010,out)==JoinNext::joined);
        REQUIRE(out.observations[1].stamp.source_ns==98 && out.observations[1].stamp.mapped_ns==998);
        REQUIRE(out.observations[1].stamp.arrival_ns==1000 && out.observations[1].sample.values[0]==11);
        REQUIRE(ingress.poll(1029)==BusIngressResult::accepted);
        REQUIRE(join.push(shot(2,1024),feature,42)==JoinOffer::accepted);
        REQUIRE(join.next(1034,out)==JoinNext::joined);
        REQUIRE(out.observations[1].stamp.sequence==2 && out.observations[1].stamp.arrival_ns==1025);
        publish(150,ASBUS_QUALITY_VALID|ASBUS_QUALITY_CLOCK_ESTIMATED);
        REQUIRE(ingress.poll(1055)==BusIngressResult::invalid);
        REQUIRE(join.push(shot(3,1080),feature,42)==JoinOffer::accepted);
        publish(170); publish(180); publish(190);
        REQUIRE(ingress.poll(1095)==BusIngressResult::discontinuity);
        REQUIRE(join.next(1100,out)==JoinNext::empty && !out.count);
        publish(210);
        REQUIRE(ingress.poll(1111)==BusIngressResult::late);
        // The remaining retained sample landed behind the closed watermark.
        REQUIRE(ingress.poll(1112)==BusIngressResult::accepted);
        REQUIRE(join.push(shot(4,1112),feature,42)==JoinOffer::accepted);
        REQUIRE(join.next(1122,out)==JoinNext::joined && out.observations[1].stamp.mapped_ns==1110);

        publish(226); publish(231);
        REQUIRE(ingress.poll(1130)==BusIngressResult::accepted);
        REQUIRE(ingress.poll(1134)==BusIngressResult::full);
        join.discardBuffered(); // Another input reported an upstream discontinuity.
        REQUIRE(join.push(shot(5,1140),feature,42)==JoinOffer::accepted);
        REQUIRE(ingress.poll(1141)==BusIngressResult::discontinuity);
        publish(238);
        REQUIRE(ingress.poll(1142)==BusIngressResult::accepted);
        REQUIRE(join.next(1150,out)==JoinNext::joined && out.observations[1].stamp.mapped_ns==1138);
    }
    {
        // Independent producers may arrive in any cross-stream order. A
        // closed watermark plus explicit tie breaking makes joins repeatable.
        TemporalJoin join(ports(),JoinLimits{32,42,10,100});
        std::thread one([&]{for(uint64_t n=1;n<=32;++n)
            REQUIRE(join.push(sample(1,n,n*30,feature),feature,42)==JoinOffer::accepted);});
        std::thread two([&]{for(uint64_t n=1;n<=32;++n)
            REQUIRE(join.push(sample(2,n,n*30+2,angles),angles,42)==JoinOffer::accepted);});
        std::thread three([&]{for(uint64_t n=1;n<=32;++n)
            REQUIRE(join.push(sample(3,n,n*30-2,imu),imu,42)==JoinOffer::accepted);});
        one.join();two.join();three.join();
        JoinBatch result{};
        for(uint64_t n=1;n<=32;++n) {
            REQUIRE(join.next(1000,result)==JoinNext::joined && result.anchor_ns==n*30);
            REQUIRE(result.observations[1].stamp.sequence==n && result.observations[2].stamp.sequence==n);
        }
        REQUIRE(join.next(1000,result)==JoinNext::empty && result.count==0 && join.stats().queued==0);
    }
}
