#include <modules.hpp>
#include <graph_config.hpp>
#include <temporal_join.hpp>
#include <aerospatial_wire.h>
#include <cmath>
#include <iostream>

int main() {
    using namespace aerospatial;
    ASNativeAbiInfo abi{};
    if (!as_native_abi_info(&abi, sizeof(abi)) || abi.major != 1 || abi.minor < 2 ||
        !(abi.feature_bits & AS_NATIVE_FEATURE_CUE_ENGINE)) return 1;
    const PortSchema head{Kind::head,3,SignalUnit::degrees,1,1};
    const PortSchema features{Kind::features,4,SignalUnit::descriptor,2,1};
    auto layout=parseGraph("AeroSpatialGraph 1\nsource 1 2 4 3 3 1 1\nnode cue local-cue 1 0 0\n");
    auto engine=startGraph(parseGraph(serializeGraph(layout)),{{"local-cue",1,[&] {
        auto cue=direction("descriptor",{1,0,1});
        cue.source_port=head;
        cue.output_port=PortSchema{Kind::cue,3,SignalUnit::cue_deg_m,3,1};
        return cue;
    }}});
    Observation measured{{1, AS_CLOCK_IPHONE, 1, 1000, 1000, 1010, 1},
                         {Kind::head, 3, {0, 0, 0}}};
    Observation result{};
    TemporalJoin join({{1,AS_CLOCK_IPHONE,head},{2,AS_CLOCK_AIRCRAFT,features}},JoinLimits{4,9,10,200});
    Observation external{{2,AS_CLOCK_AIRCRAFT,1,1004,1004,1010,1},{Kind::features,4,{1,2,3,4}}};
    JoinBatch pair{};
    if (join.push(external,features,9)!=JoinOffer::accepted || join.push(measured,head,9)!=JoinOffer::accepted ||
        join.next(1010,pair)!=JoinNext::joined || pair.count!=2 ||
        engine->push(pair.observations[0]) != Result::ok || !engine->latest("cue", result)) return 3;
    const auto& v = result.sample.values;
    if (result.sample.kind != Kind::cue || result.sample.size != 3 ||
        !(std::abs(v[0]-90) < 1e-8 && std::abs(v[1]-45) < 1e-8)) return 4;
    const PortSchema imu{Kind::imu,6,SignalUnit::specific_force_and_rate,4,1};
    TemporalJoin different_rates({{1,AS_CLOCK_IPHONE,head},{3,AS_CLOCK_IPHONE,imu,JoinPolicy::linear_imu}},
                                 JoinLimits{4,9,10,200});
    Observation before{{3,AS_CLOCK_IPHONE,1,996,996,1010,1},{Kind::imu,6,{1,2,3,4,5,6}}};
    Observation after{{3,AS_CLOCK_IPHONE,2,1004,1004,1010,1},{Kind::imu,6,{3,4,5,6,7,8}}};
    if (different_rates.push(before,imu,9)!=JoinOffer::accepted ||
        different_rates.push(after,imu,9)!=JoinOffer::accepted ||
        different_rates.push(measured,head,9)!=JoinOffer::accepted ||
        different_rates.next(1010,pair)!=JoinNext::joined || !pair.interpolated[1] ||
        pair.observations[1].stamp.mapped_ns!=996 || pair.interpolated[1]->upper.stamp.mapped_ns!=1004 ||
        pair.interpolated[1]->at_anchor.values[0]!=2) return 5;
    // Exercise the installed passive bus adapter with a real retained event.
    ASBusConfig config{1,1};
    std::unique_ptr<ASBus,decltype(&as_bus_destroy)> bus(as_bus_create(&config),as_bus_destroy);
    if (!bus || as_bus_add_topic(bus.get(),{ASBUS_HEAD,4,AS_HEAD_WIRE_BYTES,ASBUS_OVERWRITE_OLDEST})!=ASBUS_OK)
        return 6;
    TemporalJoin live({{3,AS_CLOCK_IPHONE,features},{ASBUS_HEAD,AS_CLOCK_AIRPODS,head}},JoinLimits{4,9,10,200});
    TemporalBusIngress ingress(bus.get(),live,{ASBUS_HEAD,AS_CLOCK_AIRPODS,head},AS_HEAD_WIRE_KIND,
        AS_HEAD_WIRE_BYTES,[](const ASBusHeader& h)->std::optional<MappedBusClock> {
            return MappedBusClock{9,h.timestamp_ns+500,1};
        },decodeHeadBusSample);
    std::array<uint8_t,AS_HEAD_WIRE_BYTES> bytes{};
    ASBusHeader hdr{498,0,0,ASBUS_HEAD,AS_CLOCK_AIRPODS,ASBUS_QUALITY_VALID,AS_HEAD_WIRE_KIND};
    auto anchor=external;
    anchor.stamp={3,AS_CLOCK_IPHONE,1,1000,1000,1010,1};
    if (!as_head_wire_pack(498e-9,11,12,13,bytes.data(),bytes.size()) ||
        as_bus_publish(bus.get(),hdr,bytes.data(),bytes.size())!=ASBUS_OK ||
        ingress.poll(1010)!=BusIngressResult::accepted ||
        live.push(anchor,features,9)!=JoinOffer::accepted ||
        live.next(1010,pair)!=JoinNext::joined ||
        pair.observations[1].stamp.source_ns!=498 || pair.observations[1].stamp.mapped_ns!=998 ||
        pair.observations[1].stamp.arrival_ns!=1010 || pair.observations[1].sample.values[0]!=11) return 7;
    std::cout << "ABI " << abi.major << "." << abi.minor << " cue " << v[0] << " " << v[1] << "\n";
    engine->stop();
    return 0;
}
