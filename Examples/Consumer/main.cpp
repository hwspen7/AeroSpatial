#include <modules.hpp>
#include <temporal_join.hpp>
#include <cmath>
#include <iostream>

int main() {
    using namespace aerospatial;
    ASNativeAbiInfo abi{};
    if (!as_native_abi_info(&abi, sizeof(abi)) || abi.major != 1 || abi.minor < 2 ||
        !(abi.feature_bits & AS_NATIVE_FEATURE_CUE_ENGINE)) return 1;
    Engine engine;
    const PortSchema head{Kind::head,3,SignalUnit::degrees,1,1};
    const PortSchema features{Kind::features,4,SignalUnit::descriptor,2,1};
    auto cue=direction("cue",{1,0,1});
    cue.source_port=head;
    cue.output_port=PortSchema{Kind::cue,3,SignalUnit::cue_deg_m,3,1};
    if (!engine.attach({1, AS_CLOCK_IPHONE, Kind::head, {}, {}, {}, head}) ||
        !engine.add(std::move(cue)) || !engine.start()) return 2;
    Observation measured{{1, AS_CLOCK_IPHONE, 1, 1000, 1000, 1010, 1},
                         {Kind::head, 3, {0, 0, 0}}};
    Observation result{};
    TemporalJoin join({{1,AS_CLOCK_IPHONE,head},{2,AS_CLOCK_AIRCRAFT,features}},JoinLimits{4,9,10,200});
    Observation external{{2,AS_CLOCK_AIRCRAFT,1,1004,1004,1010,1},{Kind::features,4,{1,2,3,4}}};
    JoinBatch pair{};
    if (join.push(external,features,9)!=JoinOffer::accepted || join.push(measured,head,9)!=JoinOffer::accepted ||
        join.next(1010,pair)!=JoinNext::joined || pair.count!=2 ||
        engine.push(pair.observations[0]) != Result::ok || !engine.latest("cue", result)) return 3;
    const auto& v = result.sample.values;
    if (result.sample.kind != Kind::cue || result.sample.size != 3 ||
        !(std::abs(v[0]-90) < 1e-8 && std::abs(v[1]-45) < 1e-8)) return 4;
    std::cout << "ABI " << abi.major << "." << abi.minor << " cue " << v[0] << " " << v[1] << "\n";
    engine.stop();
    return 0;
}
