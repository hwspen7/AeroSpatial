#include "graph_config.hpp"
#include "temporal_join.hpp"
#include "test_common.h"
#include <array>
#include <stdexcept>
using namespace aerospatial;
namespace {
constexpr PortSchema position{Kind::position,4,SignalUnit::meters,1,1};
constexpr std::array<uint32_t,4> ids{42,706,9021,UINT32_MAX};
template<class F> bool rejects(F run) {
    try { run(); } catch(const std::invalid_argument&) { return true; }
    return false;
}
}
int main() {
    ClockDomains clocks;
    REQUIRE(clocks.contains(AS_CLOCK_AIRPODS));
    REQUIRE(!clocks.add(0) && !clocks.add(AS_CLOCK_IPHONE) && !clocks.contains(5));
    auto *quality=as_clock_quality_create(100,20,10);
    REQUIRE(quality);
    std::array<Observation,4> observations{};
    std::vector<JoinPort> ports;
    GraphConfig config;
    config.nodes.push_back({"copy","copy",1,{},{}});
    for (size_t n=0;n<ids.size();++n) {
        const auto id=ids[n];
        REQUIRE(clocks.add(id) && !clocks.add(id));
        ASClockReport report{};
        REQUIRE(as_clock_quality_observe(quality,id,1,100,102,2,&report)==AS_CLOCK_INVALID);
        REQUIRE(as_clock_quality_register(quality,id) && !as_clock_quality_register(quality,id));
        const uint64_t source=1000+10000*n;
        REQUIRE(as_clock_quality_observe(quality,id,source,100,102,2,&report)==AS_CLOCK_ACCEPTED);
        REQUIRE(report.accepted==1 && report.rejected==0);
        REQUIRE(as_clock_quality_observe(quality,id,source+1,120,122,2,&report)==AS_CLOCK_JUMP);
        REQUIRE(as_clock_quality_observe(quality,id,source+2,102,104,2,&report)==AS_CLOCK_ACCEPTED);
        REQUIRE(report.accepted==2 && report.rejected==1);
        const auto stream=static_cast<uint32_t>(n+1);
        observations[n]={{stream,id,1,source,100+n,110,1},{Kind::position,4,{2,3,4,1}}};
        ports.push_back({stream,id,position});
        config.sources.push_back({stream,id,position});
    }
    REQUIRE(!as_clock_quality_reset(quality,5));
    REQUIRE(as_clock_quality_reset(quality,ids[0]));
    ASClockReport report{};
    REQUIRE(as_clock_quality_observe(quality,ids[1],1,110,112,1,&report)==AS_CLOCK_REGRESSION);
    REQUIRE(as_clock_quality_observe(quality,ids[0],1,110,112,1,&report)==AS_CLOCK_ACCEPTED);
    for(uint32_t n=0;n<AS_CLOCK_DOMAIN_CAPACITY-3-ids.size();++n)
        REQUIRE(clocks.add(100'000+n) && as_clock_quality_register(quality,100'000+n));
    REQUIRE(!clocks.add(900'000) && !as_clock_quality_register(quality,900'000));
    as_clock_quality_destroy(quality);
    REQUIRE(rejects([&]{serializeGraph(config);}));
    auto manifest=serializeGraph(config,clocks);
    REQUIRE(rejects([&]{parseGraph(manifest);}));
    auto parsed=parseGraph(manifest,clocks);
    REQUIRE(serializeGraph(parsed,clocks)==manifest);
    std::vector<GraphImplementation> modules{{"copy",1,[]{
        Module m{"copy",{},[](const Inputs& input,Sample& out){out=input.source.sample;return true;}};
        m.source_port=m.output_port=position;
        return m;
    }}};
    REQUIRE(rejects([&]{startGraph(parsed,modules);}));
    Limits graph_limits; graph_limits.deadline_ns=1'000'000'000;
    auto graph=startGraph(parsed,modules,graph_limits,nullptr,{},clocks);
    REQUIRE(rejects([&]{TemporalJoin refused(ports,JoinLimits{4,7,10,100});}));
    TemporalJoin join(ports,JoinLimits{4,7,10,100},nullptr,clocks);
    auto impostor=observations[0];
    impostor.stamp.domain=ids[1];
    REQUIRE(graph->push(impostor)!=Result::ok);
    REQUIRE(join.push(impostor,position,7)==JoinOffer::invalid);
    REQUIRE(join.push(observations[0],position,8)==JoinOffer::invalid);
    for (const auto& ob:observations) {
        REQUIRE(graph->push(ob)==Result::ok);
        REQUIRE(join.push(ob,position,7)==JoinOffer::accepted);
    }
    JoinBatch batch{};
    REQUIRE(join.next(115,batch)==JoinNext::joined);
    REQUIRE(batch.count==4 && batch.anchor_ns==100 && batch.reference_clock_id==7 && batch.worst_bound_ns==5);
    for(size_t n=0;n<ids.size();++n)
        REQUIRE(batch.observations[n].stamp.domain==ids[n] &&
                batch.observations[n].stamp.source_ns==observations[n].stamp.source_ns);

    ASNativeAbiInfo abi{};
    REQUIRE(as_native_abi_info(&abi,sizeof(abi)) && (abi.feature_bits & AS_NATIVE_FEATURE_HOST_CLOCK_DOMAINS));
    ASGraphPortV1 cport{2,4,0,1,1};
    ASGraphBindingV1 binding{"copy",4,1,AS_GRAPH_SOURCE_COPY_V1,cport};
    ASGraphV1* handle=nullptr;
    REQUIRE(as_graph_open_v1(manifest.data(),manifest.size(),&binding,1,0,&handle)==AS_GRAPH_INVALID_V1 && !handle);
    REQUIRE(as_graph_open_with_clock_domains_v1(manifest.data(),manifest.size(),&binding,1,0,
                                               ids.data(),ids.size()-1,&handle)==AS_GRAPH_INVALID_V1 && !handle);
    REQUIRE(as_graph_open_with_clock_domains_v1(manifest.data(),manifest.size(),&binding,1,1'000'000'000,
                                               ids.data(),ids.size(),&handle)==AS_GRAPH_OK_V1 && handle);
    for (const auto& ob:observations) {
        const auto& st=ob.stamp;
        ASGraphStampV1 stamp{st.stream,st.domain,st.sequence,st.source_ns,st.mapped_ns,st.arrival_ns,st.uncertainty_ns};
        REQUIRE(as_graph_push_v1(handle,&stamp,&cport,ob.sample.values.data(),4)==AS_GRAPH_OK_V1);
    }
    as_graph_close_v1(handle);
    handle=nullptr;
    ASGraphHostModuleV1 host{"copy",4,1,AS_GRAPH_HOST_SOURCE_V1,&cport,1,cport,
        nullptr,nullptr,nullptr,[](void*,const double* const* input,const size_t* lengths,
                                 size_t argc,double* out,size_t count)->int {
            if (argc!=1 || lengths[0]!=count) return 0;
            for(size_t n=0;n<count;++n) out[n]=input[0][n];
            return 1;
        }};
    REQUIRE(as_graph_open_host_with_clock_domains_v1(manifest.data(),manifest.size(),&host,1,0,
                                                    nullptr,ids.size(),&handle)==AS_GRAPH_INVALID_V1 && !handle);
    const std::array<uint32_t,4> duplicates{ids[0],ids[1],ids[2],ids[0]};
    REQUIRE(as_graph_open_host_with_clock_domains_v1(manifest.data(),manifest.size(),&host,1,0,
                                                    duplicates.data(),duplicates.size(),&handle)==AS_GRAPH_INVALID_V1 && !handle);
    REQUIRE(as_graph_open_host_with_clock_domains_v1(manifest.data(),manifest.size(),&host,1,1'000'000'000,
                                                    ids.data(),ids.size(),&handle)==AS_GRAPH_OK_V1 && handle);
    const auto& last=observations.back();
    const auto& stamp=last.stamp;
    ASGraphStampV1 last_c{stamp.stream,stamp.domain,stamp.sequence,stamp.source_ns,stamp.mapped_ns,
                         stamp.arrival_ns,stamp.uncertainty_ns};
    REQUIRE(as_graph_push_v1(handle,&last_c,&cport,last.sample.values.data(),4)==AS_GRAPH_OK_V1);
    ASGraphStampV1 result_stamp{};
    ASGraphPortV1 result_port{};
    double result[4]{};
    uint64_t state_ns=0;
    REQUIRE(as_graph_read_v1(handle,"copy",4,0,&result_stamp,&result_port,result,4,&state_ns)==AS_GRAPH_OK_V1);
    REQUIRE(result_stamp.domain==stamp.domain && result_stamp.source_ns==stamp.source_ns && result[0]==2);
    as_graph_close_v1(handle);
    ASIMUBracketEndpointV1 lo{{1,ids[0],1,1000,100,101,1},{1,6,2,1,1},7,{0,0,0,0,0,0}};
    ASIMUBracketEndpointV1 hi{{1,ids[0],2,1010,110,111,1},{1,6,2,1,1},7,{2,2,2,2,2,2}};
    ASIMUBracketTargetV1 target{105,1,115,10,7};
    double interpolated[6]{-1,-1,-1,-1,-1,-1};
    REQUIRE(as_imu_bracket_v1(&lo,&hi,&target,interpolated,6)==AS_GRAPH_CLOCK_V1 && interpolated[0]==-1);
    REQUIRE(as_imu_bracket_with_clock_domains_v1(&lo,&hi,&target,interpolated,6,
            ids.data(),ids.size())==AS_GRAPH_OK_V1 && interpolated[0]==1);
    hi.stamp.domain=ids[1];
    REQUIRE(as_imu_bracket_with_clock_domains_v1(&lo,&hi,&target,interpolated,6,
            ids.data(),ids.size())==AS_GRAPH_CLOCK_V1 && interpolated[0]==1);
    Observation latest{};
    REQUIRE(graph->latest("copy",latest) && latest.stamp.domain==ids.back());
}
