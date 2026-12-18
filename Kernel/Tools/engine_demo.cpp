#include "modules.hpp"
#include <iostream>
#include <string_view>
using namespace aerospatial;
int main(int argc,char** argv) {
    Limits limits;
    if (argc==2 && std::string_view(argv[1])=="--functional-test")
        limits.deadline_ns=1'000'000'000;  // Shared CI tests functionality, not scheduler latency.
    else if (argc!=1) return 64;
    Engine runtime(limits);
    const auto failure=[](const char* input,uint64_t seq,Result result,int status){
        std::cerr << input << " sequence " << seq << " failed with result "
                  << static_cast<int>(result) << "\n";
        return status;
    };
    uint64_t seq = 0;
    Device sensor{1,AS_CLOCK_IPHONE,Kind::imu,{},[&](Observation& out) {
        const uint64_t t = 1000000000 + (++seq)*10000000;
        out = {{1,AS_CLOCK_IPHONE,seq,t,t,t+10000,100},{Kind::imu,6,{0,0,9.80665,0,0,0}}};
        return true;
    },{}};
    if (!runtime.attach(sensor) || !runtime.attach({2,AS_CLOCK_IPHONE,Kind::position,{},{},{}}) ||
        !runtime.add(fusion("body",{1,{{0,0,0},{1,0,0,0}},{1,1,.1,.1,.1},{.1,.01,.001,.001,.2}})) ||
        !runtime.add(transform("camera","body",{{.15,0,0},{1,0,0,0}})) || !runtime.start()) return 1;
    for (int i=1;i<=100;++i) {
        const auto imu=runtime.poll(1);
        if (imu!=Result::ok) return failure("IMU",seq,imu,2);
        if (i%10==0) {
            const auto t = 1000000000ULL + seq*10000000;
            const auto position=runtime.push({{2,AS_CLOCK_IPHONE,seq,t,t,t,100},
                                             {Kind::position,4,{.1,0,0,.3}}});
            if (position!=Result::ok) return failure("position",seq,position,3);
        }
    }
    Observation obs{};
    if (!runtime.latest("camera",obs)) return 4;
    auto stats = runtime.report();
    std::cout << "{\"synthetic\":true,\"completed\":" << stats.completed
              << ",\"camera_east_m\":" << obs.sample.values[0]
              << ",\"p99_upper_ns\":" << stats.latency.p99_upper_ns << "}\n";
    runtime.stop();
    return stats.completed==110 && runtime.report().memory.live_bytes==0 ? 0 : 5;
}
