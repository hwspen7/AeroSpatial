#include "test_common.h"
#include "engine.hpp"
#include "modules.hpp"
#include <atomic>
#include <cmath>
#include <future>
#include <limits>
#include <thread>
using namespace aerospatial;
static Observation head(uint64_t i=1) {
    return {{1,1,i,100+i,100+i,200+i,1},{Kind::head,3,{0,0,0}}};
}
static Device device() { return {1,1,Kind::head,{},{},{}}; }
static bool copySample(const Inputs& in, Sample& out) { out=in.source.sample; return true; }
int main() {
    {
        Engine e;
        REQUIRE(e.attach(device()));
        REQUIRE(!e.attach(device()));
        REQUIRE(e.add({"a",{"b"},copySample}));
        REQUIRE(!e.start());
        REQUIRE(!e.add({"a",{},copySample}));
        REQUIRE(e.add({"b",{"a"},copySample}));
        REQUIRE(!e.start());
        REQUIRE(!e.add({"bad",{},{}}));
        REQUIRE(!e.add({"old",{},copySample,{},{},2}));
    }
    {
        Limits limits;
        limits.payload_bytes = 1;
        Engine e(limits);
        REQUIRE(e.attach(device()) && e.add({"a",{},copySample}));
        REQUIRE(!e.start() && e.report().memory.rejected == 1 && e.report().memory.live_bytes==0);
    }
    {
        int hooks=0;
        Engine e;
        auto d=device();
        d.open=[&]{ ++hooks; return true; };
        d.close=[&]{ --hooks; };
        REQUIRE(e.attach(d));
        REQUIRE(e.add({"bad",{},copySample,[&]{ ++hooks; return false; },[&]{ --hooks; }}));
        REQUIRE(!e.start() && hooks==0 && !e.report().memory.live_bytes);
    }
    {
        Engine e;
        REQUIRE(e.attach(device()));
        REQUIRE(e.add({"combine",{"a","b"},[](const Inputs& in, Sample& out){
            out = *in.parents[0]; out.values[0] += in.parents[1]->values[0]; return true;
        }}));
        REQUIRE(e.add(direction("a",{1,0,0})));
        REQUIRE(e.add(direction("b",{0,1,0})));
        REQUIRE(e.start() && !e.start());
        REQUIRE(!e.add({"later",{},copySample}));
        auto o = head();
        o.stamp.arrival_ns = 400000000;
        REQUIRE(e.push(o)==Result::clock);
        o=head(); o.sample.values[0]=std::numeric_limits<double>::quiet_NaN();
        REQUIRE(e.push(o)==Result::invalid);
        REQUIRE(e.push(head())==Result::ok);
        REQUIRE(e.push(head())==Result::invalid);
        Observation output{};
        REQUIRE(!e.latest("combine",output));
        REQUIRE(e.lastSuccess("combine",output) && std::abs(output.sample.values[0]-90)<1e-6);
        ASRuntimeReport profile{};
        REQUIRE(e.profile("combine",profile) && profile.samples==1);
        REQUIRE(e.report().rejected==3);
        e.stop(); e.stop();
        REQUIRE(!e.latest("combine",output) && e.push(head())==Result::stopped);
        REQUIRE(e.start() && e.push(head())==Result::ok);
    }
    {
        Engine e;
        std::promise<void> entered, proceed;
        auto wait = proceed.get_future().share();
        REQUIRE(e.attach(device()));
        REQUIRE(e.add({"slow",{},[&](const Inputs& in,Sample& out){
            if (in.source.stamp.sequence==1) { entered.set_value(); wait.wait(); }
            else throw 1;
            return copySample(in,out);
        }}));
        REQUIRE(e.start());
        std::thread t([&]{ REQUIRE(e.push(head())==Result::ok); });
        entered.get_future().wait();
        REQUIRE(e.push(head(2))==Result::busy);
        proceed.set_value(); t.join();
        REQUIRE(e.push(head(2))==Result::failed);
        Observation result{};
        REQUIRE(!e.latest("slow",result));
        REQUIRE(e.report().busy==1 && e.report().failed==1);
    }
    {
        constexpr auto bytes = 4*sizeof(Observation)+3*sizeof(Sample);
        auto* budget = as_resource_governor_create(bytes);
        REQUIRE(budget);
        Engine e({},budget);
        auto* lease = as_resource_permit_acquire(budget,AS_RESOURCE_VIDEO,1);
        REQUIRE(lease);
        as_resource_governor_destroy(budget);
        REQUIRE(e.attach(device()) && e.attach({2,1,Kind::features,{},{},{}}));
        auto a = direction("direction",{0,1,0});
        a.streams = {1};
        Module b{"features",{},copySample};
        b.streams = {2};
        REQUIRE(e.add(a) && e.add(b));
        REQUIRE(e.add({"downstream",{"features"},copySample}));
        REQUIRE(!e.start());
        as_resource_permit_release(lease);
        REQUIRE(e.start());
        REQUIRE(e.report().memory.live_bytes==bytes);
        Observation out{};
        REQUIRE(e.push(head()) == Result::ok && e.latest("direction",out));
        REQUIRE(!e.latest("features",out));
        REQUIRE(e.push({{2,1,1,1,1,1,1},{Kind::features,1,{1}}})==Result::ok);
        REQUIRE(e.latest("downstream",out) && !e.latest("direction",out));
        REQUIRE(e.lastSuccess("direction",out) && out.stamp.stream==1);
        e.stop();
        REQUIRE(!e.report().memory.live_bytes);
    }
    {
        Engine e;
        Module model{"vision",{},copySample};
        model.backend = Backend::gpu;
        model.available = [](Backend){ return false; };
        REQUIRE(e.attach(device()) && e.add(model));
        REQUIRE(!e.start() && !e.report().memory.live_bytes);
    }
}
