#ifndef AEROSPATIAL_VISUAL_H
#define AEROSPATIAL_VISUAL_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Installed visual component. Single owner, one in-flight call per session.
   See the package protocol for bounded metadata and image payload layouts. */
typedef struct aero_visual aero_visual;

enum aero_visual_status {
    AERO_VISUAL_OK,
    AERO_VISUAL_REJECTED,
    AERO_VISUAL_INVALID,
    AERO_VISUAL_CAPACITY,
    AERO_VISUAL_DISCONNECTED,
    AERO_VISUAL_TIMEOUT,
    AERO_VISUAL_PROTOCOL
};

enum aero_visual_operation {
    AERO_VISUAL_CONFIGURE = 1,
    AERO_VISUAL_FRAME,
    AERO_VISUAL_MAP,
    AERO_VISUAL_RELOCALIZE,
    AERO_VISUAL_OPTIMIZE,
    AERO_VISUAL_TELEMETRY,
    AERO_VISUAL_MOUNT,
    AERO_VISUAL_DISCONNECT
};

/* The caller controls and trusts the absolute package and local database
   paths. Startup is included in the first CONFIGURE call's timeout. */
enum aero_visual_status aero_visual_open(aero_visual **session,
    const char *absolute_package, const char *absolute_database);

/* Output is UTF-8 JSON, without a trailing NUL; reply_size is set on success
   and semantic rejection only. A transport timeout poisons this session;
   reopen and inspect its durable map before resubmitting. A frame operation
   accepts at most 1000 ms, and other operations at most 10000 ms. */
enum aero_visual_status aero_visual_call(aero_visual *session, uint32_t operation,
    const void *input, size_t size, void *reply, size_t reply_capacity,
    size_t *reply_size, unsigned timeout_ms);

void aero_visual_close(aero_visual *session);

#ifdef __cplusplus
}
#endif
#endif
