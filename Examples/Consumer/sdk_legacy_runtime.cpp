// Compile this client against the historical SDK headers, then exercise the
// same executable with an explicitly selected absolute shared-library path.
#include <aerospatial_graph.h>

#include <cstdint>
#include <filesystem>
#include <iostream>
#include <stdexcept>
#include <string>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <dlfcn.h>
#endif

class Library {
public:
    explicit Library(const std::filesystem::path& path) {
        if (!path.is_absolute()) throw std::runtime_error("an absolute SDK path is required");
#ifdef _WIN32
        handle_ = LoadLibraryW(path.c_str());
#else
        handle_ = dlopen(path.c_str(), RTLD_NOW | RTLD_LOCAL);
#endif
        if (!handle_) throw std::runtime_error("cannot load explicitly selected SDK");
    }
    Library(const Library&) = delete;
    Library& operator=(const Library&) = delete;
    ~Library() {
#ifdef _WIN32
        FreeLibrary(handle_);
#else
        dlclose(handle_);
#endif
    }
    template<class Signature> Signature symbol(const char* name) const {
#ifdef _WIN32
        auto address=GetProcAddress(handle_,name);
#else
        auto address=dlsym(handle_,name);
#endif
        if (!address) throw std::runtime_error(std::string("missing old ABI symbol: ")+name);
        return reinterpret_cast<Signature>(address);
    }
private:
#ifdef _WIN32
    HMODULE handle_{nullptr};
#else
    void* handle_{nullptr};
#endif
};

static int run(const std::filesystem::path& path,unsigned expected) {
    Library lib(path);
    const auto info=lib.symbol<decltype(&as_native_abi_info)>("as_native_abi_info");
    const auto open=lib.symbol<decltype(&as_graph_open_v1)>("as_graph_open_v1");
    const auto push=lib.symbol<decltype(&as_graph_push_v1)>("as_graph_push_v1");
    const auto read=lib.symbol<decltype(&as_graph_read_v1)>("as_graph_read_v1");
    const auto close=lib.symbol<decltype(&as_graph_close_v1)>("as_graph_close_v1");
    ASNativeAbiInfo abi{};
    if (!info(&abi,sizeof abi) || abi.major!=1 || abi.minor!=expected)
        throw std::runtime_error("loaded SDK ABI disagrees with explicitly requested artifact");
    const char manifest[]="AeroSpatialGraph 1\nsource 1 2 6 3 6 17 1\nnode old input 1 0 0\n";
    const ASGraphPortV1 port{6,3,6,17,1};
    const ASGraphBindingV1 binding{"input",5,1,AS_GRAPH_SOURCE_COPY_V1,port};
    ASGraphV1* graph=nullptr;
    if (open(manifest,sizeof manifest-1,&binding,1,UINT64_C(1000000000),&graph)!=AS_GRAPH_OK_V1 || !graph)
        throw std::runtime_error("the legacy graph client could not open");
    const ASGraphStampV1 sent{1,2,1,1000,1000,1001,1};
    ASGraphStampV1 received{};
    ASGraphPortV1 actual{};
    uint64_t state=0;
    double input[3]={2.,4.,8.},output[3]={};
    const bool ok=push(graph,&sent,&port,input,3)==AS_GRAPH_OK_V1 &&
                  read(graph,"old",3,0,&received,&actual,output,3,&state)==AS_GRAPH_OK_V1;
    close(graph);
    if (!ok || received.sequence!=sent.sequence || received.mapped_ns!=sent.mapped_ns ||
        state!=sent.mapped_ns || actual.frame_id!=port.frame_id ||
        output[0]!=input[0] || output[1]!=input[1] || output[2]!=input[2])
        throw std::runtime_error("the legacy client did not receive the expected typed result");
    std::cout<<"legacy-sdk-client: ABI "<<abi.major<<'.'<<abi.minor<<" passed\n";
    return 0;
}

#ifdef _WIN32
int wmain(int argc,wchar_t** argv) {
#else
int main(int argc,char** argv) {
#endif
    try {
        if (argc!=3) throw std::runtime_error("usage: legacy_sdk_runtime ABSOLUTE_LIBRARY EXPECTED_MINOR");
        const unsigned expected=static_cast<unsigned>(std::stoul(argv[2]));
        if (expected<3 || expected>99) throw std::runtime_error("invalid ABI minor");
        return run(std::filesystem::path(argv[1]),expected);
    } catch (const std::exception& error) {
        std::cerr<<error.what()<<'\n';
        return 2;
    }
}
