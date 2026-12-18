#include "modules.hpp"
#include <algorithm>
#include <mutex>

using namespace aerospatial;
struct ASCueEngine {
    std::mutex mutex;
    Engine engine{Limits{1,4096,400000000}};
    std::shared_ptr<ASVector3> target=std::make_shared<ASVector3>();
    bool configure() {
        return engine.attach({1,AS_CLOCK_IPHONE,Kind::head,{},{},{}}) &&
            engine.add({"cue",{},[target=target](const Inputs& in,Sample& out){
                return direction("cue",*target).process(in,out);
            }}) && engine.start();
    }
};
extern "C" ASCueEngine *as_cue_engine_create() {
    try {
        auto engine = std::make_unique<ASCueEngine>();
        if (engine->configure()) return engine.release();
    } catch (...) {}
    return nullptr;
}
extern "C" void as_cue_engine_destroy(ASCueEngine *e) { delete e; }
extern "C" int as_cue_engine_step(ASCueEngine *e,uint64_t seq,uint64_t time,uint64_t receipt,
                                   uint64_t uncertainty,const double *ypr,const double *target,double *out) {
    if (!e || !ypr || !target || !out) return 0;
    try {
        std::lock_guard<std::mutex> lock(e->mutex);
        *e->target = {target[0],target[1],target[2]};
        Observation obs{{1,AS_CLOCK_IPHONE,seq,time,time,receipt,uncertainty},
                        {Kind::head,3,{ypr[0],ypr[1],ypr[2]}}};
        if (e->engine.push(obs)!=Result::ok || !e->engine.latest("cue",obs)) return 0;
        std::copy_n(obs.sample.values.begin(),3,out);
        return 1;
    } catch (...) { return 0; }
}
extern "C" int as_cue_engine_report(ASCueEngine *e, ASRuntimeReport *out) {
    if (!e || !out) return 0;
    try { *out = e->engine.report().latency; return 1; } catch (...) { return 0; }
}
