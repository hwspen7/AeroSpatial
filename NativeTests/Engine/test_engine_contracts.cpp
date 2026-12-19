#include "test_common.h"
#include "modules.hpp"
#include "cue_state.hpp"
#include <limits>
#include <atomic>
#include <chrono>
#include <csignal>
#include <cmath>
#include <future>
#include <thread>
using namespace aerospatial;
static Observation imu(uint64_t seq) {
    const auto t=1000000000ULL+seq*10000000;
    return {{1,2,seq,t,t,t+10,1},{Kind::imu,6,{0,0,9.80665,0,0,0}}};
}
static Module estimator() {
    return fusion("body",{1,{{0,0,0},{1,0,0,0}},{1,1,.1,.1,.1},{.1,.01,.001,.001,.2}});
}
static void setup(Engine& e, Module m) {
    REQUIRE(e.attach({1,2,Kind::imu,{},{},{}}));
    REQUIRE(e.attach({2,2,Kind::position,{},{},{}}));
    REQUIRE(e.add(m));
    REQUIRE(e.start());
}
int main(int argc, char **argv) {
    if (argc==2 && std::string(argv[1])=="--negative-control") {
        std::signal(SIGABRT, [](int){ std::_Exit(EXIT_FAILURE); });
        REQUIRE(false);
        return 0; // CTest must fail if REQUIRE was compiled out.
    }
    {
        // An expired, invalid or duplicate observation may not publish output,
        // advance the sequence, or poison a later valid request.
        detail::CueState cue;
        REQUIRE(static_cast<bool>(cue));
        const double head[3] = {0,0,0}, east[3] = {1,0,1}, invalid[3] = {0,0,0};
        double out[3] = {-9,-9,-9};
        auto step = [&](uint64_t seq, uint64_t source, uint64_t received,
                        const double target[3], uint64_t duration) {
            unsigned calls = 0;
            auto now = [&] {
                return std::chrono::steady_clock::time_point{} +
                    std::chrono::nanoseconds(calls++ ? duration : 0);
            };
            return cue.step(seq,source,received,1,head,target,out,now);
        };
        REQUIRE(!step(1,100,110,east,detail::CueState::deadline_ns+1));
        REQUIRE(out[0] == -9 && out[1] == -9 && out[2] == -9);
        REQUIRE(!step(1,100,110,invalid,100));
        REQUIRE(!step(1,100,500000110,east,100));
        REQUIRE(step(1,100,110,east,100));
        REQUIRE(std::abs(out[0]-90)<1e-10 && std::abs(out[1]-45)<1e-10);
        REQUIRE(!step(1,130,140,east,100));
        REQUIRE(!step(2,90,140,east,100));
        const double overflow[3] = {std::numeric_limits<double>::max(),
                                    std::numeric_limits<double>::max(), 0};
        REQUIRE(!step(2,130,140,overflow,100));
        REQUIRE(step(2,130,140,east,100));
        ASRuntimeReport report{};
        REQUIRE(cue.report(&report) && report.breaches == 1 && report.samples == 5);
    }
    {
        // This block checks isolation and progress, not a real-time bound.
        // Shared CI runners can deschedule the workers across the 20 ms default.
        // The blocked-worker case below separately enforces an explicit 5 ms deadline.
        Limits isolation_limits;
        isolation_limits.deadline_ns=1'000'000'000;
        Engine a(isolation_limits), b(isolation_limits);
        auto m=estimator();
        setup(a,m); setup(b,m);
        REQUIRE(a.push(imu(1))==Result::ok);
        REQUIRE(b.push(imu(1))==Result::ok);
        a.stop();
        REQUIRE(b.push(imu(2))==Result::ok);
        REQUIRE(a.start() && a.push(imu(1))==Result::ok);
        REQUIRE(b.push(imu(3))==Result::ok);
        auto concurrent=std::async(std::launch::async,[&]{
            for (int n=2;n<=20;++n) REQUIRE(a.push(imu(n))==Result::ok);
        });
        for (int n=4;n<=20;++n) REQUIRE(b.push(imu(n))==Result::ok);
        concurrent.get();
        Observation a_latest{}, b_latest{};
        REQUIRE(a.latest("body",a_latest) && b.latest("body",b_latest));
        REQUIRE(a_latest.stamp.sequence==20 && b_latest.stamp.sequence==20);
    }
    {
        Engine e;
        bool fail=true;
        REQUIRE(e.add({"sink",{"body"},[&](const Inputs& i,Sample& o){
            o=*i.parents[0];return !fail;
        }}));
        setup(e,estimator());
        auto v=imu(1);v.sample.values[0]=100;
        REQUIRE(e.push(v)==Result::failed);
        fail=false;
        REQUIRE(e.push(imu(1))==Result::ok);
        REQUIRE(e.push(imu(2))==Result::ok);
        Observation out{};
        REQUIRE(e.latest("body",out) && std::abs(out.sample.values[0])<1e-12);
        REQUIRE(e.push({{2,2,1,1015000000,1015000000,1020000001,1},
                        {Kind::position,4,{.2,0,0,.1}}})==Result::ok);
        REQUIRE(e.latest("sink",out) && out.sample.values[0]>.1);
        REQUIRE(out.stamp.mapped_ns==1015000000 && out.estimate_ns==1020000000);
        REQUIRE(!e.latestAt("sink",out,1300000000,100000000));
        auto stale=imu(3);stale.stamp.arrival_ns+=500000000;
        REQUIRE(e.push(stale)==Result::clock && !e.latest("body",out));
        REQUIRE(e.lastSuccess("body",out) && out.estimate_ns==1020000000);
    }
    {
        Engine e; REQUIRE(e.attach({1,2,Kind::pose,{},{},{}}));
        REQUIRE(e.add({"copy",{},[](const Inputs& i,Sample& o){o=i.source.sample;return true;}}));
        REQUIRE(e.start());
        Observation v{{1,2,1,1,1,1,1},{Kind::pose,7,{0,0,0,0,0,0,0}}};
        REQUIRE(e.push(v)==Result::invalid);
        v.sample.values[3]=2; REQUIRE(e.push(v)==Result::invalid);
        v.sample.values[3]=1;
        v.sample.frame=PoseFrame::unspecified;
        REQUIRE(e.push(v)==Result::invalid);
        v.sample.frame=PoseFrame::localENU; v.sample.unit=PositionUnit::unspecified;
        REQUIRE(e.push(v)==Result::invalid);
        v.sample.unit=PositionUnit::meters; v.sample.values[0]=1e100;
        REQUIRE(e.push(v)==Result::invalid);
        v.sample.values[0]=0;
        REQUIRE(e.push(v)==Result::ok);
    }
    {
        Limits limits; limits.deadline_ns=5000000;
        Engine e(limits);
        auto proceed=std::make_shared<std::promise<void>>();
        auto wait=proceed->get_future().share();
        auto closed=std::make_shared<std::promise<void>>();
        auto cleanup=closed->get_future();
        REQUIRE(e.attach({1,2,Kind::imu,{},{},{}}));
        REQUIRE(e.add({"blocked",{},[wait](const Inputs& i,Sample& o){
            wait.wait(); o=i.source.sample; return true;
        },{},[closed]{closed->set_value();}}));
        REQUIRE(e.start());
        auto f=std::async(std::launch::async,[&]{auto r=e.push(imu(1));e.stop();return r;});
        REQUIRE(f.wait_for(std::chrono::seconds(2))==std::future_status::ready);
        REQUIRE(f.get()==Result::deadline);
        Observation out{};
        REQUIRE(!e.latest("blocked",out) && e.report().latency.breaches==1);
        proceed->set_value();
        REQUIRE(cleanup.wait_for(std::chrono::seconds(2))==std::future_status::ready);
    }
}
