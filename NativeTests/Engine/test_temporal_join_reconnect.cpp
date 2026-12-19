#include "test_common.h"
#include "temporal_join.hpp"
#include <atomic>
#include <memory>
#include <thread>
using namespace aerospatial;

namespace {
constexpr uint32_t camera=11, inertial=12, position=13;
constexpr uint32_t cameraClock=31, imuClock=44, positionClock=56, reference=71;
constexpr PortSchema features{Kind::features,4,SignalUnit::descriptor,10,1};
constexpr PortSchema imu{Kind::imu,6,SignalUnit::specific_force_and_rate,10,1};
constexpr PortSchema coordinates{Kind::position,4,SignalUnit::meters,10,1};

ClockDomains domains() {
    ClockDomains result;
    REQUIRE(result.add(cameraClock));
    REQUIRE(result.add(imuClock));
    REQUIRE(result.add(positionClock));
    return result;
}

Observation observation(uint32_t stream,uint32_t domain,PortSchema port,
                        uint64_t sequence,uint64_t source,uint64_t mapped,double value=1) {
    return {{stream,domain,sequence,source,mapped,mapped+1,1},
            {port.kind,port.components,{value,value,value,value,value,value}}};
}

void sourceRestart() {
    TemporalJoin join({{camera,cameraClock,features},{inertial,imuClock,imu,JoinPolicy::linear_imu},
                       {position,positionClock,coordinates,JoinPolicy::causal_position}},
                      JoinLimits{4,reference,10,100},nullptr,domains());
    REQUIRE(!join.sourceGeneration(999));
    REQUIRE(join.sourceGeneration(inertial)==1 && join.sourceGeneration(camera)==1);
    const auto anchor=[](uint64_t n,uint64_t time){return observation(camera,cameraClock,features,n,time,time);};
    const auto inert=[](uint64_t n,uint64_t source,uint64_t time,double value=1){
        return observation(inertial,imuClock,imu,n,source,time,value);
    };
    const auto pos=[](uint64_t n,uint64_t time){return observation(position,positionClock,coordinates,n,time,time);};
    REQUIRE(join.push(anchor(7,80),features,reference)==JoinOffer::accepted);
    REQUIRE(join.pushInGeneration(inert(7,77,77),imu,reference,1)==JoinOffer::accepted);
    REQUIRE(join.pushInGeneration(inert(8,83,83),imu,reference,1)==JoinOffer::accepted);
    REQUIRE(join.push(pos(7,77),coordinates,reference)==JoinOffer::accepted);
    JoinBatch batch{};
    REQUIRE(join.next(90,batch)==JoinNext::joined && batch.anchor_ns==80);
    REQUIRE(join.push(anchor(8,120),features,reference)==JoinOffer::accepted);
    REQUIRE(join.pushInGeneration(inert(9,121,121),imu,reference,1)==JoinOffer::accepted);
    REQUIRE(join.push(pos(8,117),coordinates,reference)==JoinOffer::accepted);
    const auto pending=join.stats();
    const auto continuity=join.continuity();
    REQUIRE(!join.restartSource(999,imuClock,1,reference,130));
    REQUIRE(!join.restartSource(inertial,positionClock,1,reference,130));
    REQUIRE(!join.restartSource(inertial,imuClock,2,reference,130));
    REQUIRE(!join.restartSource(inertial,imuClock,1,reference+1,130));
    REQUIRE(!join.restartSource(inertial,imuClock,1,reference,89));
    REQUIRE(!join.restartSource(inertial,imuClock,1,reference,120)); // older than admitted source time
    REQUIRE(join.sourceGeneration(inertial)==1 && join.continuity()==continuity);
    REQUIRE(join.stats().queued==pending.queued && join.stats().expired==pending.expired &&
            join.stats().dropped_anchors==pending.dropped_anchors);
    REQUIRE(join.restartSource(inertial,imuClock,1,reference,130)==2);
    REQUIRE(join.continuity()==continuity+1 && join.sourceGeneration(inertial)==2);
    REQUIRE(join.sourceGeneration(camera)==1 && join.sourceGeneration(position)==1);
    REQUIRE(join.stats().queued==0 && join.stats().dropped_anchors==pending.dropped_anchors+1);
    REQUIRE(!join.restartSource(inertial,imuClock,1,reference,131)); // stale coordinator
    REQUIRE(join.next(129,batch)==JoinNext::invalid_watermark && batch.count==0);
    REQUIRE(join.next(130,batch)==JoinNext::empty && batch.count==0);
    REQUIRE(join.push(anchor(1,149),features,reference)==JoinOffer::regression); // unaffected source
    REQUIRE(join.push(anchor(9,150),features,reference)==JoinOffer::accepted);
    REQUIRE(join.push(pos(9,147),coordinates,reference)==JoinOffer::accepted);
    REQUIRE(join.pushInGeneration(inert(999,999,150),imu,reference,1)==JoinOffer::discontinuity);
    REQUIRE(join.push(inert(999,999,150),imu,reference)==JoinOffer::discontinuity);
    REQUIRE(join.pushInContinuity(inert(999,999,150),imu,reference,join.continuity())==JoinOffer::discontinuity);
    REQUIRE(join.pushInGeneration(inert(1,1,130),imu,reference,2)==JoinOffer::late);
    REQUIRE(join.pushInGeneration(inert(1,1,131),imu,reference,2)==JoinOffer::late); // interval crosses cutover
    REQUIRE(join.pushInGeneration(inert(1,1,147,10),imu,reference,2)==JoinOffer::accepted);
    REQUIRE(join.pushInGeneration(inert(2,2,153,16),imu,reference,2)==JoinOffer::accepted);
    REQUIRE(join.next(160,batch)==JoinNext::joined && batch.anchor_ns==150 && batch.count==3);
    REQUIRE(batch.observations[1].stamp.sequence==1 && batch.observations[1].stamp.source_ns==1);
    REQUIRE(batch.interpolated[1] && batch.interpolated[1]->upper.stamp.sequence==2);
    REQUIRE(batch.interpolated[1]->at_anchor.values[0]==13);
}

void reorderedRestart() {
    constexpr uint64_t ms=1'000'000;
    TemporalJoin join({{camera,cameraClock,features},{inertial,imuClock,imu,JoinPolicy::linear_imu,1000}},
                      JoinLimits{4,reference,2*ms,20*ms},nullptr,domains());
    const auto inert=[](uint64_t n,uint64_t source,uint64_t time) {
        return observation(inertial,imuClock,imu,n,source,time,static_cast<double>(n));
    };
    REQUIRE(join.pushInGeneration(inert(30,20*ms,20*ms),imu,reference,1)==JoinOffer::accepted);
    REQUIRE(join.pushInGeneration(inert(31,21*ms,21*ms),imu,reference,1)==JoinOffer::accepted);
    JoinBatch batch{};
    REQUIRE(join.next(22*ms,batch)==JoinNext::empty);
    REQUIRE(join.restartSource(inertial,imuClock,1,reference,30*ms)==2);
    REQUIRE(join.next(29*ms,batch)==JoinNext::invalid_watermark);
    REQUIRE(join.pushInGeneration(inert(32,22*ms,33*ms),imu,reference,1)==JoinOffer::discontinuity);
    REQUIRE(join.pushInGeneration(inert(2,2,33*ms),imu,reference,2)==JoinOffer::accepted);
    REQUIRE(join.pushInGeneration(inert(1,1,32*ms),imu,reference,2)==JoinOffer::accepted);
    REQUIRE(join.push(observation(camera,cameraClock,features,1,32*ms+ms/2,32*ms+ms/2),
                      features,reference)==JoinOffer::accepted);
    REQUIRE(join.next(36*ms,batch)==JoinNext::joined && batch.anchor_ns==32*ms+ms/2);
    REQUIRE(batch.observations[1].stamp.sequence==1 && batch.interpolated[1]);
    REQUIRE(batch.interpolated[1]->at_anchor.values[0]==1.5);
}

void simultaneousRestart() {
    TemporalJoin join({{camera,cameraClock,features},{inertial,imuClock,imu}},
                      JoinLimits{4,reference,10,100},nullptr,domains());
    REQUIRE(join.push(observation(camera,cameraClock,features,4,20,20),features,reference)==JoinOffer::accepted);
    std::atomic<unsigned> accepted{0};
    const auto rotate=[&]{
        if (join.restartSource(inertial,imuClock,1,reference,30)) ++accepted;
    };
    std::thread one(rotate),two(rotate);
    one.join(); two.join();
    REQUIRE(accepted==1 && join.sourceGeneration(inertial)==2);
    REQUIRE(join.continuity()==1 && join.stats().dropped_anchors==1 && join.stats().queued==0);
}

using Bus=std::unique_ptr<ASBus,decltype(&as_bus_destroy)>;
Bus makeBus() {
    const ASBusConfig config{2,2};
    Bus result(as_bus_create(&config),as_bus_destroy);
    REQUIRE(result && as_bus_add_topic(result.get(),{inertial,8,32,ASBUS_OVERWRITE_OLDEST})==ASBUS_OK);
    return result;
}

void publish(ASBus* bus,uint64_t source,unsigned char measurement) {
    const ASBusHeader header{source,0,0,inertial,imuClock,ASBUS_QUALITY_VALID,99};
    REQUIRE(as_bus_publish(bus,header,&measurement,1)==ASBUS_OK);
}

void busRestart(bool rotateWhileMapping,bool retainedBeforeBind=false) {
    TemporalJoin join({{camera,cameraClock,features},{inertial,imuClock,imu}},
                      JoinLimits{1,reference,10,100},nullptr,domains());
    auto previous=makeBus();
    bool rotate=false;
    const auto decode=[](const ASBusHeader&,const void* data,size_t size,Sample& out) {
        if(size!=1) return false;
        out={Kind::imu,6,{static_cast<double>(*static_cast<const unsigned char*>(data)),2,3,4,5,6}};
        return true;
    };
    TemporalBusIngress old(previous.get(),join,{inertial,imuClock,imu},99,1,
        [&](const ASBusHeader& frame)->std::optional<MappedBusClock>{
            if (rotate) REQUIRE(join.restartSource(inertial,imuClock,1,reference,200)==2);
            return MappedBusClock{reference,frame.timestamp_ns+100,1};
        },decode);
    publish(previous.get(),12,70);
    publish(previous.get(),14,80);
    publish(previous.get(),99,90); // unpolled old frame even after the pending item
    REQUIRE(old.poll(113)==BusIngressResult::accepted);
    rotate=rotateWhileMapping;
    if (rotate) {
        REQUIRE(old.poll(115)==BusIngressResult::discontinuity);
    } else {
        REQUIRE(old.poll(115)==BusIngressResult::full); // pending old observation in this adapter
        REQUIRE(join.restartSource(inertial,imuClock,1,reference,200)==2);
    }
    auto fresh=makeBus();
    if (retainedBeforeBind) publish(fresh.get(),1,99);
    TemporalBusIngress newInput(fresh.get(),join,{inertial,imuClock,imu},99,1,
        [](const ASBusHeader& frame)->std::optional<MappedBusClock>{
            return MappedBusClock{reference,frame.timestamp_ns+202,1};
        },decode);
    if (retainedBeforeBind) REQUIRE(newInput.poll(202)==BusIngressResult::empty);
    const uint64_t first=retainedBeforeBind?2:1;
    const auto mapped=202+first;
    publish(fresh.get(),first,5);
    REQUIRE(newInput.poll(mapped+1)==BusIngressResult::accepted);
    REQUIRE(join.push(observation(camera,cameraClock,features,1,mapped,mapped),features,reference)==JoinOffer::accepted);
    REQUIRE(old.poll(222)==BusIngressResult::discontinuity);
    REQUIRE(old.poll(0)==BusIngressResult::discontinuity); // stale adapter can't discard the new queue
    REQUIRE(join.stats().queued==2);
    JoinBatch batch{};
    REQUIRE(join.next(mapped+10,batch)==JoinNext::joined && batch.anchor_ns==mapped && batch.count==2);
    REQUIRE(batch.observations[1].stamp.sequence==first && batch.observations[1].stamp.source_ns==first);
    REQUIRE(batch.observations[1].sample.values[0]==5);
}
}

int main() {
    sourceRestart();
    reorderedRestart();
    simultaneousRestart();
    busRestart(false);
    busRestart(true);
    busRestart(false,true);
}
