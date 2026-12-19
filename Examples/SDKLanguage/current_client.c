/* C-only client built from installed headers, opening the reviewed library. */
#ifndef _WIN32
#define _GNU_SOURCE
#endif
#include <aerospatial_runtime.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <wchar.h>
typedef HMODULE Library;
#define LOOKUP(l,n) GetProcAddress((l),(n))
#define UNLOAD(l) FreeLibrary(l)
#else
#include <dlfcn.h>
#include "sdk_loader_identity.h"
typedef void *Library;
#define LOOKUP(l,n) dlsym((l),(n))
#define UNLOAD(l) dlclose(l)
#endif
typedef int (*Info)(ASNativeAbiInfo*,size_t);
typedef int (*Open)(const char*,size_t,const ASGraphHostModuleV1*,size_t,uint64_t,ASGraphV1**);
typedef int (*Push)(ASGraphV1*,const ASGraphStampV1*,const ASGraphPortV1*,const double*,size_t);
typedef int (*Read)(ASGraphV1*,const char*,size_t,int,ASGraphStampV1*,ASGraphPortV1*,double*,size_t,uint64_t*);
typedef int (*Profile)(ASGraphV1*,const char*,size_t,ASRuntimeReport*);
typedef int (*Bracket)(const ASIMUBracketEndpointV1*,const ASIMUBracketEndpointV1*,
                       const ASIMUBracketTargetV1*,double*,size_t);
typedef void (*Close)(ASGraphV1*);
#define NEED(c) do { if (!(c)) { fprintf(stderr,"C ABI check failed: %s\n",#c); goto done; } } while (0)

static int amplify(void *ctx,const double *const *in,const size_t *sizes,size_t count,double *out,size_t n) {
    (void)ctx;
    if(!in || !in[0] || !sizes || sizes[0]!=3 || count!=1 || !out || n!=3) return 0;
    for(size_t i=0;i<n;i++) out[i]=in[0][i]*2;
    return 1;
}

static int contract(Library lib,unsigned minor) {
    Info info=(Info)LOOKUP(lib,"as_native_abi_info");
    Open open=(Open)LOOKUP(lib,"as_graph_open_host_v1");
    Push push=(Push)LOOKUP(lib,"as_graph_push_v1");
    Read read=(Read)LOOKUP(lib,"as_graph_read_v1");
    Profile profile=(Profile)LOOKUP(lib,"as_graph_profile_v1");
    Bracket bracket=(Bracket)LOOKUP(lib,"as_imu_bracket_v1");
    Close close=(Close)LOOKUP(lib,"as_graph_close_v1");
    ASGraphV1 *graph=NULL;
    int rc=1;
    NEED(info && open && push && read && profile && bracket && close);
    ASNativeAbiInfo abi={0};
    NEED(info(&abi,sizeof abi)==1 && abi.major==1 && abi.minor==minor && minor>=6);
    const uint64_t features=AS_NATIVE_FEATURE_HOST_GRAPH_MODULES|
        AS_NATIVE_FEATURE_IMU_BRACKET|AS_NATIVE_FEATURE_GRAPH_PROFILE;
    NEED((abi.feature_bits&features)==features);
    const ASGraphPortV1 port={6,3,6,17,1};
    const ASGraphHostModuleV1 mod={"amplify",7,1,AS_GRAPH_HOST_SOURCE_V1,&port,1,{6,3,6,17,1},
                                    NULL,NULL,NULL,amplify};
    const char manifest[]="AeroSpatialGraph 1\nsource 1 2 6 3 6 17 1\nnode out amplify 1 0 0\n";
    NEED(open(manifest,sizeof manifest-1,&mod,1,UINT64_C(1000000000),&graph)==AS_GRAPH_OK_V1 && graph);
    const uint64_t epoch=UINT64_C(9007199254740992);
    const ASGraphStampV1 sent={1,2,1,100,epoch+3,epoch+4,0};
    const double values[]={1.25,2.5,-8.125};
    ASGraphStampV1 actual={0};
    ASGraphPortV1 actual_port={0},wrong=port;
    uint64_t state=0;
    double out[3]={0};
    NEED(push(graph,&sent,&port,values,3)==AS_GRAPH_OK_V1);
    NEED(read(graph,"out",3,0,&actual,&actual_port,out,3,&state)==AS_GRAPH_OK_V1);
    NEED(state==epoch+3 && actual.mapped_ns==epoch+3 && actual.sequence==1 &&
         actual_port.frame_id==17 && out[0]==2.5 && out[1]==5.0 && out[2]==-16.25);
    ASRuntimeReport worker={0};
    NEED(profile(graph,"out",3,&worker)==AS_GRAPH_OK_V1 && worker.samples==1);
    wrong.frame_id=18;
    out[0]=31.0;
    NEED(push(graph,&sent,&wrong,values,3)==AS_GRAPH_INVALID_V1);
    NEED(read(graph,"out",3,0,&actual,&actual_port,out,3,&state)==AS_GRAPH_EMPTY_V1 && out[0]==31.0);
    NEED(read(graph,"out",3,1,&actual,&actual_port,out,3,&state)==AS_GRAPH_OK_V1 && actual.mapped_ns==epoch+3);
    const ASIMUBracketEndpointV1 low={{2,2,7,100,epoch+1,epoch+12,1},{1,6,2,17,1},9,{2,4,6,8,10,12}};
    ASIMUBracketEndpointV1 high={{2,2,8,112,epoch+13,epoch+14,1},{1,6,2,17,1},9,{14,16,18,20,22,24}};
    const ASIMUBracketTargetV1 target={epoch+5,1,epoch+25,20,9};
    double result[6]={0};
    NEED(bracket(&low,&high,&target,result,6)==AS_GRAPH_OK_V1);
    for(size_t i=0;i<6;i++) { NEED(fabs(result[i]-(6.+2.0*(double)i))<1e-12); result[i]=42.0; }
    NEED(bracket(&low,&high,&target,result,5)==AS_GRAPH_INVALID_V1);
    high.reference_clock_id=11;
    NEED(bracket(&low,&high,&target,result,6)==AS_GRAPH_CLOCK_V1);
    for(size_t i=0;i<6;i++) NEED(result[i]==42.0);
    printf("installed-c-sdk: ABI 1.%u passed\n",minor);
    rc=0;
done:
    if(graph && close) close(graph);
    return rc;
}

#ifdef _WIN32
int wmain(int argc,wchar_t **argv) {
    if(argc!=3 || wcslen(argv[1])<3 || argv[1][1]!=L':' || argv[1][2]!=L'\\') return 2;
    Library sdk=LoadLibraryExW(argv[1],NULL,LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR|LOAD_LIBRARY_SEARCH_SYSTEM32);
    wchar_t loaded[4096];
    DWORD len=sdk?GetModuleFileNameW(sdk,loaded,4096):0;
    if(!len || len>=4096 || _wcsicmp(loaded,argv[1])) return 2;
    const unsigned minor=(unsigned)wcstoul(argv[2],NULL,10);
#else
int main(int argc,char **argv) {
    if(argc!=3 || argv[1][0]!='/') return 2;
    Library sdk=dlopen(argv[1],RTLD_NOW|RTLD_LOCAL);
    if(!sdk || !sdk_symbol_is_installed(LOOKUP(sdk,"as_native_abi_info"),argv[1])) return 2;
    const unsigned minor=(unsigned)strtoul(argv[2],NULL,10);
#endif
    int status=contract(sdk,minor);
    UNLOAD(sdk);
    return status;
}
