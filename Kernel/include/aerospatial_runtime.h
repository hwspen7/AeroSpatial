#ifndef AEROSPATIAL_RUNTIME_H
#define AEROSPATIAL_RUNTIME_H
#include <stdint.h>
#include <stddef.h>
#ifdef __cplusplus
extern "C" {
#endif

typedef struct ASRuntimeMetrics ASRuntimeMetrics;
typedef struct {
    uint64_t samples;
    uint64_t breaches;
    uint64_t maximum_ns;
    uint64_t p95_upper_ns;
    uint64_t p99_upper_ns;
} ASRuntimeReport;

/// All operations are fixed-memory and thread-safe; a report is a concurrent snapshot.
ASRuntimeMetrics *as_runtime_metrics_create(uint64_t deadline_ns);
void as_runtime_metrics_destroy(ASRuntimeMetrics *metrics);
int as_runtime_metrics_record(ASRuntimeMetrics *metrics, uint64_t duration_ns);
int as_runtime_metrics_report(const ASRuntimeMetrics *metrics, ASRuntimeReport *report);
void as_runtime_metrics_reset(ASRuntimeMetrics *metrics);

/* C ABI v1.3: callers must negotiate a major version before using extensions. */
enum {
    AS_NATIVE_FEATURE_RESOURCE_BUDGET = 1u << 0,
    AS_NATIVE_FEATURE_CLOCK_QUALITY = 1u << 1,
    AS_NATIVE_FEATURE_PIPELINE_METRICS = 1u << 2,
    AS_NATIVE_FEATURE_COVARIANCE_DIAGNOSTICS = 1u << 3,
    AS_NATIVE_FEATURE_CUE_ENGINE = 1u << 4,
    AS_NATIVE_FEATURE_TYPED_GRAPH = 1u << 5,
    AS_NATIVE_FEATURE_HOST_GRAPH_MODULES = 1u << 6,
    AS_NATIVE_FEATURE_IMU_BRACKET = 1u << 7,
    AS_NATIVE_FEATURE_GRAPH_PROFILE = 1u << 8,
    AS_NATIVE_FEATURE_HOST_CLOCK_DOMAINS = 1u << 9,
    AS_NATIVE_FEATURE_MAPPING_KERNEL = 1u << 10
};
typedef struct {
    uint32_t struct_size;
    uint32_t major;
    uint32_t minor;
    uint32_t reserved;
    uint64_t feature_bits;
} ASNativeAbiInfo;
/* Returns zero if the caller's buffer is shorter than the v1 structure. */
int as_native_abi_info(ASNativeAbiInfo *out, size_t capacity);

enum { AS_RESOURCE_BUS = 0, AS_RESOURCE_POOL = 1,
       AS_RESOURCE_WORK = 2, AS_RESOURCE_VIDEO = 3,
       AS_RESOURCE_CLASS_COUNT = 4 };
typedef struct ASResourceGovernor ASResourceGovernor;
typedef struct ASResourcePermit ASResourcePermit;
typedef struct {
    uint64_t limit_bytes;
    uint64_t live_bytes;
    uint64_t high_water_bytes;
    uint64_t by_class_bytes[AS_RESOURCE_CLASS_COUNT];
    uint64_t rejected;
} ASResourceReport;
/* Opt-in cross-component payload budget. Retained permits outlive their governor
   handles, so external leases remain charged through pool/bus/queue shutdown. */
ASResourceGovernor *as_resource_governor_create(uint64_t limit_bytes);
ASResourceGovernor *as_resource_governor_retain(const ASResourceGovernor *governor);
void as_resource_governor_destroy(ASResourceGovernor *governor);
ASResourcePermit *as_resource_permit_acquire(ASResourceGovernor *governor,
                                             uint32_t resource_class, uint64_t bytes);
void as_resource_permit_release(ASResourcePermit *permit);
int as_resource_governor_report(const ASResourceGovernor *governor, ASResourceReport *out);
/* NV12 recording reservation: retained padded planes (or a larger reported
   allocation) plus a packed ASLUMA header and luma copy. Returns zero for
   invalid/overflowing metadata. This is not driver or allocator accounting. */
uint64_t as_resource_luma_capture_bytes(uint64_t width, uint64_t height,
    uint64_t luma_stride, uint64_t luma_rows, uint64_t chroma_stride,
    uint64_t chroma_rows, uint64_t reported_allocation);

enum {
    AS_CLOCK_ACCEPTED = 0, AS_CLOCK_INVALID = 1, AS_CLOCK_REGRESSION = 2,
    AS_CLOCK_STALE = 3, AS_CLOCK_UNCERTAIN = 4, AS_CLOCK_JUMP = 5
};
/* Reserved compatibility IDs; the registered IDs of new sources are host-owned. */
enum { AS_CLOCK_COMPAT_OBSERVATION = 1, AS_CLOCK_COMPAT_REFERENCE = 2,
       AS_CLOCK_COMPAT_TELEMETRY = 3 };
enum { AS_CLOCK_AIRPODS = AS_CLOCK_COMPAT_OBSERVATION, AS_CLOCK_IPHONE = AS_CLOCK_COMPAT_REFERENCE,
       AS_CLOCK_AIRCRAFT = AS_CLOCK_COMPAT_TELEMETRY };
/* A bounded host registry: three built-in aliases plus additional nonzero
   IDs, for up to 64 distinct clocks (one per supported graph source). */
#define AS_CLOCK_DOMAIN_CAPACITY 64u
typedef struct ASClockQuality ASClockQuality;
typedef struct {
    uint64_t accepted;
    uint64_t rejected;
    uint64_t last_age_ns;
    uint64_t last_uncertainty_ns;
    uint32_t has_anchor;
} ASClockReport;
/* source_ns is in its declared clock domain. mapped_ns is an independently
   established conversion into the arrival/reference monotonic clock domain.
   This function NEVER estimates a clock offset or silently translates domains. */
ASClockQuality *as_clock_quality_create(uint64_t max_age_ns,
                                        uint64_t max_uncertainty_ns, uint64_t max_jump_ns);
/* Returns 1 only when a new domain was registered. No eviction or implicit
   registration; zero, duplicates and exhausted capacity return 0. */
int as_clock_quality_register(ASClockQuality *quality, uint32_t domain);
void as_clock_quality_destroy(ASClockQuality *quality);
int as_clock_quality_observe(ASClockQuality *quality, uint32_t domain,
                             uint64_t source_ns, uint64_t mapped_ns,
                             uint64_t arrival_ns, uint64_t uncertainty_ns,
                             ASClockReport *out);
int as_clock_quality_reset(ASClockQuality *quality, uint32_t domain);

enum { AS_PIPELINE_INGRESS = 0, AS_PIPELINE_QUEUE = 1,
       AS_PIPELINE_DECODE = 2, AS_PIPELINE_ALGORITHM = 3,
       AS_PIPELINE_END_TO_END = 4, AS_PIPELINE_STAGE_COUNT = 5 };
typedef struct ASPipelineMetrics ASPipelineMetrics;
/* All start/end pairs must share one monotonic clock domain; all end >= start.
   Reports use the same conservative logarithmic percentile upper bounds as
   ASRuntimeReport, not exact quantiles. Reset requires producer quiescence. */
ASPipelineMetrics *as_pipeline_metrics_create(const uint64_t deadlines_ns[AS_PIPELINE_STAGE_COUNT]);
void as_pipeline_metrics_destroy(ASPipelineMetrics *metrics);
int as_pipeline_metrics_record(ASPipelineMetrics *metrics, uint32_t stage,
                               uint64_t begin_ns, uint64_t end_ns);
int as_pipeline_metrics_report(const ASPipelineMetrics *metrics, uint32_t stage,
                               ASRuntimeReport *out);
void as_pipeline_metrics_reset(ASPipelineMetrics *metrics);

/* Small C/Swift/Python entry point for the native directional solver.
   Angles in degrees, target in observer-relative ENU meters. Receipt and
   mapped timestamps share host monotonic time. Serialize destruction. */
typedef struct ASCueEngine ASCueEngine;
ASCueEngine *as_cue_engine_create(void);
void as_cue_engine_destroy(ASCueEngine *engine);
int as_cue_engine_step(ASCueEngine *engine, uint64_t sequence,
                       uint64_t mapped_ns, uint64_t received_ns, uint64_t uncertainty_ns,
                       const double head_ypr[3], const double target_enu[3],
                       double azimuth_elevation_distance[3]);
int as_cue_engine_report(ASCueEngine *engine, ASRuntimeReport *out);

/* Graph extension V1. Objects and arrays are owned by the calling process;
   destroy only when no other call is using the handle. No plugin code is
   loaded by the manifest. These operations only relay numeric observations. */
typedef struct ASGraphV1 ASGraphV1;
typedef struct {
    uint32_t kind, components, unit, frame_id, version;
} ASGraphPortV1;
typedef struct {
    uint32_t stream, domain;
    uint64_t sequence, source_ns, mapped_ns, arrival_ns, uncertainty_ns;
} ASGraphStampV1;
enum { AS_GRAPH_SOURCE_COPY_V1=1, AS_GRAPH_PARENT_COPY_V1=2 };
typedef struct {
    const char *key;
    size_t key_size;
    uint32_t version, operation;
    ASGraphPortV1 port;
} ASGraphBindingV1;

enum { AS_GRAPH_HOST_SOURCE_V1=0, AS_GRAPH_HOST_PARENTS_V1=1 };
typedef int (*ASGraphHostProcessV1)(void *context, const double *const *inputs,
                                  const size_t *input_lengths, size_t input_count,
                                  double *output, size_t output_count);
typedef void (*ASGraphHostLifetimeV1)(void *context);
typedef struct {
    const char *key;
    size_t key_size;
    uint32_t version;
    uint32_t input_mode;
    const ASGraphPortV1 *inputs;  /* one source port, or ordered parent ports */
    size_t input_count;
    ASGraphPortV1 output;
    void *context;
    ASGraphHostLifetimeV1 retain;
    ASGraphHostLifetimeV1 release;
    ASGraphHostProcessV1 process;
} ASGraphHostModuleV1;

/* Select only trusted functions registered by the host, never executable
   content from the manifest. The graph copies declared metadata. Non-null
   context requires a retain and release hook; release can occur on a worker
   thread after a timed-out call finishes. The callback is synchronous and
   stateless (no external mutation): it writes all declared output values and
   returns 1 on success. Borrowed buffers must not escape. No hook may reenter
   any graph API or synchronously wait for the calling graph. */
int as_graph_open_host_v1(const char *manifest, size_t length,
                          const ASGraphHostModuleV1 *registry, size_t registry_size,
                          uint64_t deadline_ns, ASGraphV1 **out);

enum {
    AS_GRAPH_OK_V1=0, AS_GRAPH_INVALID_V1=1, AS_GRAPH_CLOCK_V1=2,
    AS_GRAPH_BUSY_V1=3, AS_GRAPH_FAILED_V1=4, AS_GRAPH_EMPTY_V1=5, AS_GRAPH_DEADLINE_V1=6
};
#define AS_GRAPH_MAX_NAME_V1 96
#define AS_GRAPH_MAX_COMPONENTS_V1 16
#define AS_GRAPH_MAX_DOCUMENT_V1 (256u * 1024u)
/* On error *out is unchanged. Caller may free manifest/registry immediately.
   deadline_ns=0 uses the native default. A rejected graph returns no handle. */
int as_graph_open_v1(const char *manifest, size_t manifest_size,
                     const ASGraphBindingV1 *registry, size_t registry_size,
                     uint64_t deadline_ns, ASGraphV1 **out);
/* Additional domain IDs are host-owned, not authorized by the manifest.
   Pass only custom IDs; aliases are implicit. The list is copied on open.
   Duplicates, zero and overflow are rejected before any host callback. */
int as_graph_open_with_clock_domains_v1(const char *manifest, size_t size,
    const ASGraphBindingV1 *registry, size_t registry_size, uint64_t deadline_ns,
    const uint32_t *additional_domains, size_t additional_count, ASGraphV1 **out);
int as_graph_open_host_with_clock_domains_v1(const char *manifest, size_t size,
    const ASGraphHostModuleV1 *registry, size_t registry_size, uint64_t deadline_ns,
    const uint32_t *additional_domains, size_t additional_count, ASGraphV1 **out);
void as_graph_close_v1(ASGraphV1 *graph);
/* Caller provides the full typed schema. Invalid input is not a new result. */
int as_graph_push_v1(ASGraphV1 *graph, const ASGraphStampV1 *stamp,
                     const ASGraphPortV1 *port, const double *values, size_t count);
/* historical=0 returns only valid output of the most recent accepted input;
   historical=1 returns the last success (possibly from an older input).
   On non-OK no output pointers are modified. Only port.components values
   are written. state_ns is the estimate epoch, not the source timestamp. */
int as_graph_read_v1(ASGraphV1 *graph, const char *node, size_t node_size, int historical,
                     ASGraphStampV1 *stamp, ASGraphPortV1 *port, double *values,
                     size_t capacity, uint64_t *state_ns);

/* ABI 1.6: read one actual worker-attempt latency profile. Samples include
   attempted work, not published outputs; histogram percentiles are bounds.
   This does not expose samples, change graph state or request execution.
   On error the report is unchanged. */
int as_graph_profile_v1(ASGraphV1 *graph,const char *node,size_t node_size,ASRuntimeReport *out);

/* ABI 1.5: derive six IMU channels from two adjacent measurements already
   mapped into one calibrated clock. Output is NOT an observed sample and
   has no synthetic source sequence. Strictly interior bracket only.
   No output is written on failure. A closed watermark must include the
   entire target window. The caller must supply genuine calibrated stamps. */
typedef struct {
    ASGraphStampV1 stamp;
    ASGraphPortV1 port;
    uint32_t reference_clock_id;
    double values[6];
} ASIMUBracketEndpointV1;
typedef struct {
    uint64_t mapped_ns, uncertainty_ns, watermark_ns, window_ns;
    uint32_t reference_clock_id;
} ASIMUBracketTargetV1;
int as_imu_bracket_v1(const ASIMUBracketEndpointV1 *lower,
                      const ASIMUBracketEndpointV1 *upper,
                      const ASIMUBracketTargetV1 *target, double *out, size_t capacity);

/* Equivalent interpolation with explicit host registration for custom IDs. */
int as_imu_bracket_with_clock_domains_v1(const ASIMUBracketEndpointV1 *lower,
    const ASIMUBracketEndpointV1 *upper, const ASIMUBracketTargetV1 *target,
    double *out, size_t capacity, const uint32_t *additional_domains, size_t additional_count);

#ifdef __cplusplus
}
#endif
#endif
