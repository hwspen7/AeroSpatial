#include "include/aerospatial_runtime.h"
#include <cstring>

extern "C" int as_native_abi_info(ASNativeAbiInfo *out, size_t capacity) {
    if (!out || capacity < sizeof(ASNativeAbiInfo)) return 0;
    ASNativeAbiInfo info{};
    info.struct_size = static_cast<uint32_t>(sizeof(ASNativeAbiInfo));
    info.major = 1;
    info.minor = 7;
    info.feature_bits = AS_NATIVE_FEATURE_RESOURCE_BUDGET |
                        AS_NATIVE_FEATURE_CLOCK_QUALITY |
                        AS_NATIVE_FEATURE_PIPELINE_METRICS |
                        AS_NATIVE_FEATURE_COVARIANCE_DIAGNOSTICS | AS_NATIVE_FEATURE_CUE_ENGINE |
                        AS_NATIVE_FEATURE_TYPED_GRAPH | AS_NATIVE_FEATURE_HOST_GRAPH_MODULES |
                        AS_NATIVE_FEATURE_IMU_BRACKET | AS_NATIVE_FEATURE_GRAPH_PROFILE |
                        AS_NATIVE_FEATURE_HOST_CLOCK_DOMAINS |
                        AS_NATIVE_FEATURE_MAPPING_KERNEL;
    std::memcpy(out, &info, sizeof(info));
    return 1;
}
