#ifndef AEROSPATIAL_GRAPH_H
#define AEROSPATIAL_GRAPH_H
#include "aerospatial_runtime.h"
#ifdef __cplusplus
extern "C" {
#endif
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
#ifdef __cplusplus
}
#endif
#endif
