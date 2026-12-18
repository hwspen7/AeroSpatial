#include <aerospatial_graph.h>
#include <math.h>
#include <string.h>
#include <stdlib.h>
#include <stdio.h>
#define CHECK(x) do { if (!(x)) { fprintf(stderr, "graph contract failed at line %d: %s\n", __LINE__, #x); return __LINE__; } } while (0)

/* A host-selected function, not a dynamically loaded module from a manifest. */
struct Factor { double value; unsigned retained; };
static void retain_factor(void *context) { ((struct Factor*)context)->retained++; }
static void release_factor(void *context) { ((struct Factor*)context)->retained--; }
static int scale(void *context, const double *const *inputs, const size_t *lengths,
                 size_t input_count, double *out, size_t output_count) {
    if (input_count!=1 || lengths[0]!=3 || output_count!=3 || inputs[0][0]<0) return 0;
    const double factor=((const struct Factor*)context)->value;
    if (inputs[0][0]==7.) { out[0]=7.; return 1; }
    for (size_t i=0;i<3;++i) out[i]=factor*inputs[0][i];
    return 1;
}

static int test_host_registry(void) {
    const char manifest[]="AeroSpatialGraph 1\nsource 1 2 6 3 6 17 1\nnode custom scale 1 0 0\n";
    const ASGraphPortV1 type={6,3,6,17,1};
    struct Factor factor={2.5,0};
    ASGraphHostModuleV1 implementation={0};
    implementation.key="scale"; implementation.key_size=5; implementation.version=1;
    implementation.inputs=&type; implementation.input_count=1; implementation.output=type;
    implementation.context=&factor; implementation.process=scale;
    implementation.retain=retain_factor; implementation.release=release_factor;
    ASGraphV1 *graph=NULL;
    CHECK(as_graph_open_host_v1(manifest,sizeof manifest-1,&implementation,1,1000000000,&graph)==AS_GRAPH_OK_V1);
    CHECK(factor.retained==1);
    ASGraphStampV1 stamp={1,2,1,1000000,1000000,1000001,1}, observed={0};
    ASGraphPortV1 actual={0};
    double input[3]={1,2,3},output[3]={0};
    uint64_t state=0;
    CHECK(as_graph_push_v1(graph,&stamp,&type,input,3)==AS_GRAPH_OK_V1);
    CHECK(as_graph_read_v1(graph,"custom",6,0,&observed,&actual,output,3,&state)==AS_GRAPH_OK_V1);
    CHECK(output[0]==2.5 && output[1]==5. && output[2]==7.5 && observed.sequence==1);
    stamp.sequence++; stamp.source_ns++; stamp.mapped_ns++; stamp.arrival_ns++; input[0]=-1.;
    CHECK(as_graph_push_v1(graph,&stamp,&type,input,3)!=AS_GRAPH_OK_V1);
    CHECK(as_graph_read_v1(graph,"custom",6,0,&observed,&actual,output,3,&state)==AS_GRAPH_EMPTY_V1);
    CHECK(as_graph_read_v1(graph,"custom",6,1,&observed,&actual,output,3,&state)==AS_GRAPH_OK_V1);
    CHECK(observed.sequence==1 && output[0]==2.5);
    input[0]=7.;
    CHECK(as_graph_push_v1(graph,&stamp,&type,input,3)!=AS_GRAPH_OK_V1);
    input[0]=2.;
    CHECK(as_graph_push_v1(graph,&stamp,&type,input,3)==AS_GRAPH_OK_V1);
    CHECK(as_graph_read_v1(graph,"custom",6,0,&observed,&actual,output,3,&state)==AS_GRAPH_OK_V1);
    CHECK(observed.sequence==2 && output[0]==5.);
    as_graph_close_v1(graph);
    CHECK(factor.retained==0);
    return 0;
}

static int subtract(void *context,const double *const *inputs,const size_t *lengths,
                    size_t count,double *out,size_t output_count) {
    (void) context;
    if (count!=2 || lengths[0]!=3 || lengths[1]!=3 || output_count!=3) return 0;
    for (size_t i=0;i<3;++i) out[i]=inputs[0][i]-inputs[1][i];
    return 1;
}

static int test_host_parent_order(void) {
    const char manifest[]="AeroSpatialGraph 1\nsource 1 2 6 3 6 17 1\n"
                          "node a times2 1 0 0\nnode b times3 1 0 0\nnode z delta 1 0 2 b a\n";
    const ASGraphPortV1 port={6,3,6,17,1};
    ASGraphPortV1 parents[2]={port,port};
    struct Factor factors[2]={{2.,0},{3.,0}};
    ASGraphHostModuleV1 entries[3]={
        {"times2",6,1,AS_GRAPH_HOST_SOURCE_V1,&port,1,port,&factors[0],retain_factor,release_factor,scale},
        {"times3",6,1,AS_GRAPH_HOST_SOURCE_V1,&port,1,port,&factors[1],retain_factor,release_factor,scale},
        {"delta",5,1,AS_GRAPH_HOST_PARENTS_V1,parents,2,port,NULL,NULL,NULL,subtract}
    };
    ASGraphV1 *graph=NULL;
    parents[1].frame_id++;
    CHECK(as_graph_open_host_v1(manifest,sizeof manifest-1,entries,3,1000000000,&graph)==AS_GRAPH_INVALID_V1);
    CHECK(!graph && factors[0].retained==0 && factors[1].retained==0);
    parents[1]=port;
    CHECK(as_graph_open_host_v1(manifest,sizeof manifest-1,entries,3,1000000000,&graph)==AS_GRAPH_OK_V1);
    ASGraphStampV1 stamp={1,2,1,1000000,1000000,1000001,1}, observed={0};
    ASGraphPortV1 actual={0};
    double input[3]={1.,2.,3.},out[3]={0};
    uint64_t state=0;
    CHECK(as_graph_push_v1(graph,&stamp,&port,input,3)==AS_GRAPH_OK_V1);
    CHECK(as_graph_read_v1(graph,"z",1,0,&observed,&actual,out,3,&state)==AS_GRAPH_OK_V1);
    CHECK(out[0]==1. && out[2]==3.);
    as_graph_close_v1(graph);
    CHECK(factors[0].retained==0 && factors[1].retained==0);
    return 0;
}

static int test_imu_bracket(void) {
    const uint64_t epoch = UINT64_C(9007199254740992); /* Above exact Double integer precision. */
    ASIMUBracketEndpointV1 lo = {{2,2,7,100,epoch+1,epoch+12,1},{1,6,2,17,1},9,{2,4,6,8,10,12}};
    ASIMUBracketEndpointV1 hi = {{2,2,8,112,epoch+13,epoch+14,1},{1,6,2,17,1},9,{14,16,18,20,22,24}};
    ASIMUBracketTargetV1 target = {epoch+5,1,epoch+25,20,9};
    double v[7]={-99,-99,-99,-99,-99,-99,-99};
    CHECK(as_imu_bracket_v1(&lo,&hi,&target,v,7)==AS_GRAPH_OK_V1);
    CHECK(fabs(v[0]-6.)<1e-12 && fabs(v[5]-16.)<1e-12 && v[6]==-99.);
    const ASIMUBracketEndpointV1 original=hi;
    hi.stamp.sequence++;
    CHECK(as_imu_bracket_v1(&lo,&hi,&target,v,7)==AS_GRAPH_CLOCK_V1);
    hi=original;
    hi.reference_clock_id++;
    CHECK(as_imu_bracket_v1(&lo,&hi,&target,v,7)==AS_GRAPH_CLOCK_V1);
    hi=original;
    hi.port.frame_id++;
    CHECK(as_imu_bracket_v1(&lo,&hi,&target,v,7)==AS_GRAPH_INVALID_V1);
    hi=original;
    hi.values[0]=NAN;
    CHECK(as_imu_bracket_v1(&lo,&hi,&target,v,7)==AS_GRAPH_INVALID_V1);
    hi=original;
    target.uncertainty_ns=4;
    CHECK(as_imu_bracket_v1(&lo,&hi,&target,v,7)==AS_GRAPH_CLOCK_V1);
    target.uncertainty_ns=1;
    target.watermark_ns--;
    CHECK(as_imu_bracket_v1(&lo,&hi,&target,v,7)==AS_GRAPH_CLOCK_V1);
    target.watermark_ns++;
    CHECK(as_imu_bracket_v1(&lo,&hi,&target,v,5)==AS_GRAPH_INVALID_V1);
    CHECK(fabs(v[0]-6.)<1e-12 && fabs(v[5]-16.)<1e-12 && v[6]==-99.);
    return 0;
}

/* A real host reduction over a deterministic workload exercises positive
   elapsed time independently of the single-copy clock quantization. */
static int reduce_for_profile(void *context,const double *const *inputs,const size_t *lengths,
                              size_t count,double *out,size_t output_count) {
    (void) context;
    const uint32_t terms=131072;
    if (count!=1 || lengths[0]!=3 || output_count!=3) return 0;
    const uint64_t offset=(uint64_t) inputs[0][0];
    volatile uint64_t sum=0;
    for (uint32_t n=0;n<terms;++n) sum+=offset+n;
    out[0]=(double)sum;
    out[1]=inputs[0][1];
    out[2]=inputs[0][2];
    return 1;
}

static int test_measured_graph_profile(void) {
    const char manifest[]="AeroSpatialGraph 1\nsource 1 2 6 3 6 17 1\nnode measure reduce 1 0 0\n";
    const ASGraphPortV1 port={6,3,6,17,1};
    const ASGraphHostModuleV1 module={"reduce",6,1,AS_GRAPH_HOST_SOURCE_V1,&port,1,port,
                                     NULL,NULL,NULL,reduce_for_profile};
    ASGraphV1 *graph=NULL;
    CHECK(as_graph_open_host_v1(manifest,sizeof manifest-1,&module,1,1000000000,&graph)==AS_GRAPH_OK_V1);
    const ASGraphStampV1 input_stamp={1,2,1,1000000,1000000,1000001,1};
    const double input[3]={3.,17.,25.};
    double output[3]={0};
    ASGraphStampV1 output_stamp={0};
    ASGraphPortV1 actual={0};
    uint64_t state=0;
    CHECK(as_graph_push_v1(graph,&input_stamp,&port,input,3)==AS_GRAPH_OK_V1);
    CHECK(as_graph_read_v1(graph,"measure",7,0,&output_stamp,&actual,output,3,&state)==AS_GRAPH_OK_V1);
    const uint64_t terms=UINT64_C(131072);
    const uint64_t expected=terms*(terms-1)/2+3*terms;
    CHECK(output[0]==(double)expected && output[1]==17. && output[2]==25.);
    ASRuntimeReport report={0};
    CHECK(as_graph_profile_v1(graph,"measure",7,&report)==AS_GRAPH_OK_V1);
    CHECK(report.samples==1 && report.breaches==0 && report.maximum_ns>0);
    CHECK(report.maximum_ns<=report.p95_upper_ns && report.p95_upper_ns==report.p99_upper_ns);
    as_graph_close_v1(graph);
    return 0;
}

int main(void) {
    const char manifest[] = "AeroSpatialGraph 1\nsource 1 2 6 3 6 17 1\n"
                            "node a input 1 0 0\nnode b relay 1 0 1 a\n";
    ASNativeAbiInfo abi={0};
    CHECK(as_native_abi_info(&abi,sizeof abi) && abi.major==1 && abi.minor>=3 &&
          (abi.feature_bits&AS_NATIVE_FEATURE_TYPED_GRAPH) && abi.minor>=4 &&
          (abi.feature_bits&AS_NATIVE_FEATURE_HOST_GRAPH_MODULES));
    const ASGraphPortV1 type={6,3,6,17,1};
    const ASGraphBindingV1 registry[]={{"input",5,1,AS_GRAPH_SOURCE_COPY_V1,{6,3,6,17,1}},
                                       {"relay",5,1,AS_GRAPH_PARENT_COPY_V1,{6,3,6,17,1}}};
    ASGraphV1 *a=NULL, *b=NULL;
    CHECK(as_graph_open_v1(manifest,sizeof manifest-1,registry,2,1000000000,&a)==AS_GRAPH_OK_V1 && a);
    CHECK(as_graph_open_v1(manifest,sizeof manifest,registry,2,0,&b)==AS_GRAPH_INVALID_V1 && !b);
    CHECK(as_graph_open_v1(manifest,sizeof manifest-1,registry,2,1000000000,&b)==AS_GRAPH_OK_V1 && b);
    ASGraphStampV1 stamp={1,2,1,1000000,1000000,1000001,1};
    ASGraphStampV1 out={0};
    ASGraphPortV1 actual={0},wrong=type; wrong.frame_id++;
    double vector[3]={1.,2.,3.}, output[4]={-1.,-1.,-1.,-1.};
    uint64_t state=0;
    CHECK(as_graph_read_v1(a,"b",1,0,&out,&actual,output,4,&state)==AS_GRAPH_EMPTY_V1);
    CHECK(as_graph_push_v1(a,&stamp,&type,vector,3)==AS_GRAPH_OK_V1);
    CHECK(as_graph_read_v1(a,"b",1,0,&out,&actual,output,2,&state)==AS_GRAPH_INVALID_V1);
    CHECK(output[0]==-1 && actual.kind==0 && out.sequence==0 && state==0);
    CHECK(as_graph_read_v1(a,"b",1,0,&out,&actual,output,4,&state)==AS_GRAPH_OK_V1);
    CHECK(actual.frame_id==17 && out.sequence==1 && output[2]==3 && output[3]==-1 && state==stamp.mapped_ns);
    ASRuntimeReport graph_profile={0};
    CHECK(as_graph_profile_v1(a,"b",1,&graph_profile)==AS_GRAPH_OK_V1);
    /* A single copy may take less than one native timer tick. */
    CHECK(graph_profile.samples==1 && graph_profile.breaches==0);
    CHECK(graph_profile.maximum_ns<=graph_profile.p95_upper_ns &&
          graph_profile.p95_upper_ns==graph_profile.p99_upper_ns);
    CHECK(as_graph_profile_v1(a,"missing",7,&graph_profile)==AS_GRAPH_INVALID_V1);
    CHECK(graph_profile.samples==1); /* On a rejected read the caller buffer is unchanged. */

    CHECK(as_graph_read_v1(b,"b",1,1,&out,&actual,output,4,&state)==AS_GRAPH_EMPTY_V1);
    stamp.sequence++; stamp.source_ns++; stamp.mapped_ns++; stamp.arrival_ns++;
    CHECK(as_graph_push_v1(a,&stamp,&wrong,vector,3)==AS_GRAPH_INVALID_V1);
    CHECK(as_graph_read_v1(a,"b",1,0,&out,&actual,output,4,&state)==AS_GRAPH_EMPTY_V1);
    CHECK(as_graph_read_v1(a,"b",1,1,&out,&actual,output,4,&state)==AS_GRAPH_OK_V1 && out.sequence==1);
    vector[2]=NAN;
    CHECK(as_graph_push_v1(a,&stamp,&type,vector,3)==AS_GRAPH_INVALID_V1);
    vector[2]=4;
    CHECK(as_graph_push_v1(a,&stamp,&type,vector,3)==AS_GRAPH_OK_V1);
    CHECK(as_graph_read_v1(a,"b",1,0,&out,&actual,output,4,&state)==AS_GRAPH_OK_V1);
    CHECK(output[2]==4 && out.sequence==2);
    CHECK(as_graph_push_v1(a,&stamp,&type,vector,3)!=AS_GRAPH_OK_V1);
    CHECK(as_graph_read_v1(a,"b",1,0,&out,&actual,output,4,&state)==AS_GRAPH_EMPTY_V1);
    as_graph_close_v1(a);
    CHECK(as_graph_push_v1(b,&stamp,&type,vector,3)==AS_GRAPH_OK_V1);
    as_graph_close_v1(b);
    as_graph_close_v1(NULL);
    const int host=test_host_registry();
    const int parents=host ? host : test_host_parent_order();
    const int bracket=parents ? parents : test_imu_bracket();
    return bracket ? bracket : test_measured_graph_profile();
}
