#include <modules.hpp>
#include <cmath>
#include <iostream>

int main() {
    using namespace aerospatial;
    ASNativeAbiInfo abi{};
    if (!as_native_abi_info(&abi, sizeof(abi)) || abi.major != 1 || abi.minor < 2 ||
        !(abi.feature_bits & AS_NATIVE_FEATURE_CUE_ENGINE)) return 1;
    Engine engine;
    if (!engine.attach({1, AS_CLOCK_IPHONE, Kind::head, {}, {}, {}}) ||
        !engine.add(direction("cue", {1, 0, 1})) || !engine.start()) return 2;
    Observation measured{{1, AS_CLOCK_IPHONE, 1, 1000, 1000, 1010, 1},
                         {Kind::head, 3, {0, 0, 0}}};
    Observation result{};
    if (engine.push(measured) != Result::ok || !engine.latest("cue", result)) return 3;
    const auto& v = result.sample.values;
    if (result.sample.kind != Kind::cue || result.sample.size != 3 ||
        !(std::abs(v[0]-90) < 1e-8 && std::abs(v[1]-45) < 1e-8)) return 4;
    std::cout << "ABI " << abi.major << "." << abi.minor << " cue " << v[0] << " " << v[1] << "\n";
    engine.stop();
    return 0;
}
