#include <aerospatial_graph.h>
#include <math.h>
#include <string.h>
#include <stdlib.h>
#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)

int main(void) {
    const char manifest[] = "AeroSpatialGraph 1\nsource 1 2 6 3 6 17 1\n"
                            "node a input 1 0 0\nnode b relay 1 0 1 a\n";
    ASNativeAbiInfo abi={0};
    CHECK(as_native_abi_info(&abi,sizeof abi) && abi.major==1 && abi.minor>=3 &&
          (abi.feature_bits&AS_NATIVE_FEATURE_TYPED_GRAPH));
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
    return 0;
}
