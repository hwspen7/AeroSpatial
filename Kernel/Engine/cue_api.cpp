#include "cue_state.hpp"

struct ASCueEngine { aerospatial::detail::CueState cue; };

extern "C" ASCueEngine* as_cue_engine_create() {
    try {
        auto engine = std::make_unique<ASCueEngine>();
        if (engine->cue) return engine.release();
    } catch (...) {}
    return nullptr;
}
extern "C" void as_cue_engine_destroy(ASCueEngine* engine) { delete engine; }
extern "C" int as_cue_engine_step(ASCueEngine* engine, uint64_t seq, uint64_t time, uint64_t receipt,
                                   uint64_t uncertainty, const double* ypr,
                                   const double* target, double* output) {
    if (!engine) return 0;
    try {
        return engine->cue.step(seq, time, receipt, uncertainty, ypr, target, output,
                                std::chrono::steady_clock::now);
    } catch (...) { return 0; }
}
extern "C" int as_cue_engine_report(ASCueEngine* engine, ASRuntimeReport* output) {
    return engine && engine->cue.report(output);
}
