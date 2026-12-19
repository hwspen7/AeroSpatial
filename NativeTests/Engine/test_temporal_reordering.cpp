#include "test_common.h"
#include "temporal_join.hpp"
#include <stdexcept>
using namespace aerospatial;

constexpr PortSchema data{Kind::head,3,SignalUnit::degrees,11,1};
constexpr uint64_t ms=1'000'000;
static std::vector<JoinPort> ports() {
    return {{1,2,data,JoinPolicy::nearest_once,20},{2,1,data,JoinPolicy::nearest_once,200}};
}
static Observation sample(uint32_t stream,uint64_t number,uint64_t time) {
    return {{stream,stream==1?2u:1u,number,time,time,time+ms,0},
            {data.kind,data.components,{1,2,3}}};
}
static void compareOrders(bool reversed) {
    TemporalJoin join(ports(),{4,42,ms,200*ms});
    const auto add=[&](uint32_t stream,uint64_t seq,uint64_t ns){
        REQUIRE(join.push(sample(stream,seq,ns),data,42)==JoinOffer::accepted);
    };
    if (reversed) {
        add(1,2,150*ms); add(1,1,100*ms);
        add(2,2,105*ms); add(2,1,100*ms);
    } else {
        add(1,1,100*ms); add(1,2,150*ms);
        add(2,1,100*ms); add(2,2,105*ms);
    }
    REQUIRE(join.push(sample(2,2,105*ms),data,42)==JoinOffer::duplicate);
    REQUIRE(join.push(sample(2,1,99*ms),data,42)==JoinOffer::late);
    REQUIRE(join.push(sample(2,2,104*ms),data,42)==JoinOffer::regression);
    REQUIRE(join.push(sample(1,2,150*ms),data,42)==JoinOffer::duplicate);
    add(2,3,150*ms);
    JoinBatch out{};
    REQUIRE(join.next(151*ms-1,out)==JoinNext::empty);
    REQUIRE(join.next(151*ms,out)==JoinNext::joined);
    REQUIRE(out.anchor_ns==100*ms && out.watermark_ns==101*ms);
    REQUIRE(out.observations[0].stamp.sequence==1 && out.observations[1].stamp.sequence==1);
    REQUIRE(join.next(151*ms-1,out)==JoinNext::invalid_watermark);
    REQUIRE(join.push(sample(1,1,101*ms),data,42)==JoinOffer::late);
    REQUIRE(join.next(201*ms,out)==JoinNext::joined);
    REQUIRE(out.anchor_ns==150*ms && out.watermark_ns==151*ms);
    REQUIRE(out.observations[0].stamp.sequence==2 && out.observations[1].stamp.sequence==3);
    const auto stats=join.stats();
    REQUIRE(stats.duplicates==2 && stats.late==2 && stats.regressions==1);
    REQUIRE(stats.reorder_ports[0].stream==1 && stats.reorder_ports[0].duplicates==1 && stats.reorder_ports[0].late==1);
    REQUIRE(stats.reorder_ports[1].stream==2 && stats.reorder_ports[1].duplicates==1 && stats.reorder_ports[1].late==1);
    REQUIRE(stats.high_water==5 && stats.queued<=8);
}
int main() {
    compareOrders(false);
    compareOrders(true);
    {
        TemporalJoin join(ports(),{2,42,ms,200*ms});
        REQUIRE(join.push(sample(1,1,100*ms),data,42)==JoinOffer::accepted);
        REQUIRE(join.push(sample(1,3,150*ms),data,42)==JoinOffer::accepted);
        REQUIRE(join.push(sample(1,4,250*ms),data,42)==JoinOffer::full);
        JoinBatch out{};
        REQUIRE(join.next(151*ms,out)==JoinNext::empty);
        REQUIRE(join.push(sample(1,2,125*ms),data,42)==JoinOffer::accepted);
        REQUIRE(join.stats().high_water==2 && join.stats().full==1);
        REQUIRE(join.next(1,out)==JoinNext::invalid_watermark);
    }
    {
        auto strict=ports();
        for(auto& port:strict) port.nominal_rate_hz=0;
        TemporalJoin join(strict,{1,42,ms,200*ms});
        REQUIRE(join.push(sample(1,2,150*ms),data,42)==JoinOffer::accepted);
        REQUIRE(join.push(sample(1,1,100*ms),data,42)==JoinOffer::regression);
        REQUIRE(join.push(sample(1,2,150*ms),data,42)==JoinOffer::regression);
        JoinBatch out{};
        REQUIRE(join.next(151*ms,out)==JoinNext::empty);
        REQUIRE(join.push(sample(2,1,151*ms),data,42)==JoinOffer::late);
        REQUIRE(join.stats().duplicates==0 && join.stats().regressions==2);
    }
    {
        bool rejected=false;
        try { TemporalJoin join(ports(),{1,42,ms,200*ms}); }
        catch(const std::invalid_argument&) { rejected=true; }
        REQUIRE(rejected);
    }
}
