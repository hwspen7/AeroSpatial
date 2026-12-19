/* Native fresh-host probe. It owns no SDK code and installs no components. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <bcrypt.h>
#include <wchar.h>
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#include <aerospatial_runtime.h>

typedef int (*Info)(ASNativeAbiInfo*,size_t);
typedef int (*Open)(const char*,size_t,const ASGraphBindingV1*,size_t,uint64_t,ASGraphV1**);
typedef int (*Push)(ASGraphV1*,const ASGraphStampV1*,const ASGraphPortV1*,const double*,size_t);
typedef int (*Read)(ASGraphV1*,const char*,size_t,int,ASGraphStampV1*,ASGraphPortV1*,double*,size_t,uint64_t*);
typedef void (*Close)(ASGraphV1*);
typedef LONG (WINAPI *Version)(OSVERSIONINFOW*);

static int same_hash(const wchar_t *path,const wchar_t *expected) {
    static const wchar_t alphabet[]=L"0123456789abcdef";
    int pass=0;
    BCRYPT_ALG_HANDLE algo=NULL;
    BCRYPT_HASH_HANDLE hash=NULL;
    unsigned char buffer[16384],output[32];
    wchar_t hex[65]={0};
    DWORD size=0;
    HANDLE input=CreateFileW(path,GENERIC_READ,FILE_SHARE_READ,NULL,OPEN_EXISTING,FILE_FLAG_SEQUENTIAL_SCAN,NULL);
    if(input==INVALID_HANDLE_VALUE || wcslen(expected)!=64) goto done;
    if(BCryptOpenAlgorithmProvider(&algo,BCRYPT_SHA256_ALGORITHM,NULL,0)<0 ||
       BCryptCreateHash(algo,&hash,NULL,0,NULL,0,0)<0) goto done;
    for(;;) {
        if(!ReadFile(input,buffer,sizeof buffer,&size,NULL)) goto done;
        if(!size) break;
        if(BCryptHashData(hash,buffer,size,0)<0) goto done;
    }
    if(BCryptFinishHash(hash,output,sizeof output,0)<0) goto done;
    for(size_t i=0;i<sizeof output;i++) {
        hex[2*i]=alphabet[output[i]>>4];
        hex[2*i+1]=alphabet[output[i]&15];
    }
    pass=!wcscmp(hex,expected);
done:
    if(hash) BCryptDestroyHash(hash);
    if(algo) BCryptCloseAlgorithmProvider(algo,0);
    if(input!=INVALID_HANDLE_VALUE) CloseHandle(input);
    return pass;
}

static int known_absent(const wchar_t *path) {
    if(GetFileAttributesW(path)!=INVALID_FILE_ATTRIBUTES) return 0;
    const DWORD failure=GetLastError();
    return failure==ERROR_FILE_NOT_FOUND || failure==ERROR_PATH_NOT_FOUND;
}

static int clean_host(void) {
    wchar_t root[4096],path[4096],seen[4096];
    for(size_t i=0;i<2;i++) {
        const wchar_t *which=i?L"ProgramFiles(x86)":L"ProgramFiles";
        const DWORD len=GetEnvironmentVariableW(which,root,4096);
        if(len && len<4000) {
            if(swprintf(path,4096,L"%ls\\Microsoft Visual Studio",root)<0 || !known_absent(path))
                return 0;
        } else return 0;
    }
    if(GetEnvironmentVariableW(L"VSINSTALLDIR",root,4096) ||
       SearchPathW(NULL,L"cl.exe",NULL,4096,seen,NULL)) return 0;
    const wchar_t *const vc[]={L"msvcp140.dll",L"vcruntime140.dll",L"vcruntime140_1.dll"};
    const UINT len=GetSystemDirectoryW(root,4096);
    if(!len || len>=4000) return 0;
    for(size_t i=0;i<sizeof vc/sizeof *vc;i++) {
        if(swprintf(path,4096,L"%ls\\%ls",root,vc[i])<0 ||
           !known_absent(path)) return 0;
    }
    HKEY key;
    const LSTATUS registry=RegOpenKeyExW(HKEY_LOCAL_MACHINE,
        L"SOFTWARE\\Microsoft\\DevDiv\\VC\\Servicing\\14.0\\RuntimeMinimum",
        0,KEY_QUERY_VALUE|KEY_WOW64_64KEY,&key);
    if(registry==ERROR_SUCCESS) { RegCloseKey(key); return 0; }
    return registry==ERROR_FILE_NOT_FOUND || registry==ERROR_PATH_NOT_FOUND;
}

static int sample(HMODULE dll,unsigned minor) {
    Info info=(Info)GetProcAddress(dll,"as_native_abi_info");
    Open open=(Open)GetProcAddress(dll,"as_graph_open_v1");
    Push push=(Push)GetProcAddress(dll,"as_graph_push_v1");
    Read read=(Read)GetProcAddress(dll,"as_graph_read_v1");
    Close close=(Close)GetProcAddress(dll,"as_graph_close_v1");
    if(!info || !open || !push || !read || !close) return 0;
    ASNativeAbiInfo abi={0};
    if(!info(&abi,sizeof abi) || abi.major!=1 || abi.minor!=minor) return 0;
    const char manifest[]="AeroSpatialGraph 1\nsource 1 2 6 3 6 17 1\nnode out input 1 0 0\n";
    const ASGraphPortV1 port={6,3,6,17,1};
    const ASGraphBindingV1 binding={"input",5,1,AS_GRAPH_SOURCE_COPY_V1,{6,3,6,17,1}};
    const ASGraphStampV1 sent={1,2,1,100,101,102,1};
    ASGraphV1 *graph=NULL;
    ASGraphStampV1 received={0};
    ASGraphPortV1 actual={0};
    uint64_t state=0;
    const double in[]={1.0,2.0,3.0};
    double out[3]={0};
    if(open(manifest,sizeof manifest-1,&binding,1,UINT64_C(1000000000),&graph)!=AS_GRAPH_OK_V1 || !graph)
        return 0;
    const int result=push(graph,&sent,&port,in,3)==AS_GRAPH_OK_V1 &&
        read(graph,"out",3,0,&received,&actual,out,3,&state)==AS_GRAPH_OK_V1 &&
        state==101 && received.mapped_ns==101 && actual.frame_id==17 && !memcmp(in,out,sizeof out);
    close(graph);
    return result;
}

int wmain(int argc,wchar_t **argv) {
    if(argc!=5 || wcslen(argv[1])<3 || argv[1][1]!=L':' || argv[1][2]!=L'\\') {
        fputs("usage: sdk_windows_loader ABSOLUTE_DLL SHA256 MINOR --require-clean|--hosted\n",stderr);
        return 2;
    }
    const int clean=!wcscmp(argv[4],L"--require-clean");
    if(!clean && wcscmp(argv[4],L"--hosted")) return 2;
    if(clean && !clean_host()) { fputs("developer tools or VC redistributable detected\n",stderr); return 3; }
    Version version=(Version)GetProcAddress(GetModuleHandleW(L"ntdll.dll"),"RtlGetVersion");
    OSVERSIONINFOW os={0};
    os.dwOSVersionInfoSize=sizeof os;
    if(!version || version(&os)!=0) return 4;
    if(!same_hash(argv[1],argv[2])) { fputs("SDK digest mismatch before loading\n",stderr);return 5; }
    HMODULE dll=LoadLibraryExW(argv[1],NULL,LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR|LOAD_LIBRARY_SEARCH_SYSTEM32);
    const unsigned minor=(unsigned)wcstoul(argv[3],NULL,10);
    if(!dll || !sample(dll,minor) || !same_hash(argv[1],argv[2])) {
        fputs("selected SDK native ABI/sample verification failed\n",stderr);return 6;
    }
    FreeLibrary(dll);
    printf("{\"status\":\"passed\",\"mode\":\"%s\",\"abi_minor\":%u,\"windows_build\":%lu,\"sdk_sha256\":\"%ls\"}\n",
           clean?"no-devtools-or-vc-redist":"hosted-developer-image",minor,(unsigned long)os.dwBuildNumber,argv[2]);
    return 0;
}
