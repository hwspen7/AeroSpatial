#define _POSIX_C_SOURCE 200809L
#include "aerospatial_visual.h"

#include <errno.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

enum { WIDTH = 320, HEIGHT = 240, PIXELS = WIDTH * HEIGHT, COUNT = 24,
       MAX_METADATA = 4096, CAPACITY = 4 * 1024 * 1024 };
static unsigned char texture[PIXELS], request[4 + MAX_METADATA + PIXELS * 5],
    output[CAPACITY];

static const uint64_t START = 100000001;
static const uint64_t GAP = 50000000;
static const char identity[] = "[[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]]";

static double now_ms(void) {
    struct timespec clock;
    if (clock_gettime(CLOCK_MONOTONIC, &clock) != 0) abort();
    return (double)clock.tv_sec * 1000. + (double)clock.tv_nsec / 1000000.;
}

static void require(int truth, const char *message) {
    if (!truth) {
        fprintf(stderr, "%s\n", message);
        exit(2);
    }
}

static void random_texture(void) {
    uint32_t state = 0x37d47b;
    for (size_t i = 0; i < PIXELS; ++i) {
        state ^= state << 13;
        state ^= state >> 17;
        state ^= state << 5;
        texture[i] = (unsigned char)state;
    }
}

static char *call(aero_visual *session, uint32_t op, const void *data, size_t bytes,
                  enum aero_visual_status expected, unsigned clock_ms) {
    size_t used = 0;
    enum aero_visual_status status = aero_visual_call(session, op, data, bytes, output,
                                                       sizeof(output) - 1, &used, clock_ms);
    output[used] = 0;
    if (status != expected) {
        fprintf(stderr, "operation %u: expected %d, got %d: %.240s\n", op, expected, status, output);
        exit(2);
    }
    return (char *)output;
}

static unsigned image_request(uint64_t stamp, unsigned offset, int inertial,
                              int corrupted, int depth_present) {
    char meta[MAX_METADATA];
    int length = snprintf(meta, sizeof(meta),
        "{\"receipt_ns\":%llu,\"width\":%d,\"height\":%d",
        (unsigned long long)stamp, WIDTH, HEIGHT);
    if (inertial) {
        length += snprintf(meta + length, sizeof(meta) - (size_t)length,
            ",\"exposure_ns\":%llu,\"uncertainty_ns\":50000,\"body_from_camera\":%s",
            (unsigned long long)(stamp - 500000), identity);
        if (inertial > 1) {
            const uint64_t anchor = stamp - 500000 - GAP;
            length += snprintf(meta + length, sizeof(meta) - (size_t)length,
                ",\"imu_ns\":[%llu,%llu,%llu],"
                "\"imu\":[[0,0,9.80665,0,0,0],[0,0,9.80665,0,0,0],[0,0,9.80665,0,0,0]]",
                (unsigned long long)anchor, (unsigned long long)(anchor + GAP/2),
                (unsigned long long)(anchor + GAP));
        }
    }
    meta[length++] = '}';
    require(length > 0 && length < MAX_METADATA, "fixture metadata overflow");
    unsigned n = (unsigned)length;
    for (unsigned k = 0; k < 4; ++k) request[k] = (unsigned char)(n >> (8 * k));
    memcpy(request + 4, meta, n);
    unsigned char *gray = request + 4 + n, *depth = gray + PIXELS;
    for (unsigned j = 0; j < HEIGHT; j++)
        for (unsigned i = 0; i < WIDTH; i++)
            gray[j * WIDTH + i] = texture[j * WIDTH + (i + offset) % WIDTH];
    if (depth_present)
        for (unsigned i = 0; i < PIXELS; i++) {
            unsigned bits = corrupted && i == 0 ? 0x7fc00000u : 0x40000000u;
            for (unsigned k = 0; k < 4; k++) depth[4*i+k] = (unsigned char)(bits >> (8*k));
        }
    return 4 + n + (depth_present ? 5 : 1) * PIXELS;
}

static unsigned occurrences(const char *haystack, const char *needle) {
    unsigned count = 0;
    while ((haystack = strstr(haystack, needle)) != NULL) {
        ++count;
        haystack += strlen(needle);
    }
    return count;
}

static int compare(const void *a, const void *b) {
    const double lhs = *(const double *)a, rhs = *(const double *)b;
    return (lhs > rhs) - (lhs < rhs);
}

static double position_x(const char *pose) {
    const char *prefix = "\"position_m\":[", *part = strstr(pose, prefix);
    require(part != NULL, "missing estimated position");
    char *end = NULL;
    double x = strtod(part + strlen(prefix), &end);
    require(end && end > part + strlen(prefix) && isfinite(x), "invalid position estimate");
    return x;
}

/* The package probe's two inputs are an installed SDK prefix and an empty
   writable directory. It has no source-tree or Python library dependency. */
int main(int argc, char **argv) {
    require(argc == 3, "usage: visual-sdk-host PACKAGE_PREFIX STATE_DIRECTORY");
    random_texture();
    const char *package = argv[1];
    char database[4096], extra[4096], passive[4096], config[4096];
    require(snprintf(database, sizeof(database), "%s/metric.sqlite", argv[2]) < (int)sizeof(database),
            "invalid state path length");
    require(snprintf(extra, sizeof(extra), "%s/inertial.sqlite", argv[2]) < (int)sizeof(extra),
            "invalid state path length");
    require(snprintf(passive, sizeof(passive), "%s/passive.sqlite", argv[2]) < (int)sizeof(passive),
            "invalid state path length");
    aero_visual *session = NULL;
    require(aero_visual_open(&session, package, database) == AERO_VISUAL_OK, "cannot launch package worker");
    snprintf(config, sizeof(config),
        "{\"mode\":\"depth\",\"calibration\":\"visual-c-host\",\"intrinsics\":[210,210,160,120],"
        "\"max_frames\":%d,\"max_landmarks\":20000}", COUNT);
    call(session, AERO_VISUAL_CONFIGURE, config, strlen(config), AERO_VISUAL_OK, 10000);
    double latency[COUNT];
    for (unsigned i = 0; i < COUNT; ++i) {
        unsigned offset = i % 8;
        if (offset > 4) offset = 8 - offset;
        unsigned bytes = image_request(START + i * GAP, offset, 0, 0, 1);
        const double start = now_ms();
        const char *pose = call(session, AERO_VISUAL_FRAME, request, bytes, AERO_VISUAL_OK, 1000);
        latency[i] = now_ms() - start;
        require(fabs(position_x(pose) - offset * 2. / 210.) <= .02, "C-host visual trajectory missed surveyed motion");
        require(strstr(pose, "\"receipt_ns\":\"") != NULL &&
                strstr(pose, "\"exposure_ns\":null") != NULL, "unexpected pose clock semantics");
    }
    const char *scene = call(session, AERO_VISUAL_MAP, NULL, 0, AERO_VISUAL_OK, 10000);
    require(occurrences(scene, "\"time\":") == COUNT, "visual map was not updated online");
    unsigned points = occurrences(scene, "\"id\":");
    require(points > 0, "metric map is empty");
    unsigned healthy = image_request(START + COUNT * GAP, 0, 0, 0, 1);
    require(fabs(position_x(call(session, AERO_VISUAL_RELOCALIZE, request, healthy,
             AERO_VISUAL_OK, 1000))) <= .02, "packaged relocalization missed anchor");
    require(strstr((char *)output, "\"state\":\"relocalized\"") != NULL, "no relocalization result");
    require(strstr(call(session, AERO_VISUAL_FRAME, request, healthy, AERO_VISUAL_REJECTED, 1000),
                   "resource-limit") != NULL, "trajectory capacity was not refused");
    unsigned stale = image_request(START, 0, 0, 0, 1);
    require(strstr(call(session, AERO_VISUAL_FRAME, request, stale, AERO_VISUAL_REJECTED, 1000),
                   "\"state\":\"stale\"") != NULL, "stale frame accepted");
    unsigned invalid = image_request(START + COUNT * GAP, 0, 0, 1, 1);
    require(strstr(call(session, AERO_VISUAL_FRAME, request, invalid, AERO_VISUAL_REJECTED, 1000),
                   "\"state\":\"invalid\"") != NULL, "nonfinite depth accepted");
    unsigned damaged = image_request(START + COUNT * GAP, 0, 0, 0, 1);
    require(strstr(call(session, AERO_VISUAL_FRAME, request, damaged-1, AERO_VISUAL_REJECTED, 1000),
                   "\"state\":\"invalid\"") != NULL, "truncated camera payload accepted");
    size_t discarded;
    require(aero_visual_call(session, AERO_VISUAL_FRAME, request, 256u*1024u*1024u+1,
             output, sizeof(output), &discarded, 1000) == AERO_VISUAL_CAPACITY,
             "oversized request crossed IPC boundary");
    require(occurrences(call(session, AERO_VISUAL_MAP, NULL, 0, AERO_VISUAL_OK, 10000),
                        "\"time\":") == COUNT, "refused input modified durable frontier");
    aero_visual_close(session);

    require(aero_visual_open(&session, package, database) == AERO_VISUAL_OK, "cannot relaunch package worker");
    call(session, AERO_VISUAL_CONFIGURE, config, strlen(config), AERO_VISUAL_TIMEOUT, 1);
    call(session, AERO_VISUAL_CONFIGURE, config, strlen(config), AERO_VISUAL_DISCONNECTED, 10000);
    aero_visual_close(session);
    require(aero_visual_open(&session, package, database) == AERO_VISUAL_OK, "cannot reopen durable map");
    call(session, AERO_VISUAL_CONFIGURE, config, strlen(config), AERO_VISUAL_OK, 10000);
    require(occurrences(call(session, AERO_VISUAL_MAP, NULL, 0, AERO_VISUAL_OK, 10000),
                        "\"time\":") == COUNT, "reopened frontier differs after timeout");
    aero_visual_close(session);

    require(aero_visual_open(&session, package, extra) == AERO_VISUAL_OK, "cannot launch inertial worker");
    snprintf(config, sizeof(config),
        "{\"mode\":\"depth-imu\",\"calibration\":\"visual-c-host-imu\","
        "\"intrinsics\":[210,210,160,120],\"max_frames\":10,\"max_landmarks\":10000,"
        "\"initial_body\":%s,\"initial_velocity\":[%.15g,0,0],\"initial_bias\":[0,0,0,0,0,0]}",
        identity, 4./210./.05);
    call(session, AERO_VISUAL_CONFIGURE, config, strlen(config), AERO_VISUAL_OK, 10000);
    unsigned bytes = image_request(START, 0, 1, 0, 1);
    call(session, AERO_VISUAL_FRAME, request, bytes, AERO_VISUAL_OK, 1000);
    bytes = image_request(START + GAP, 2, 2, 0, 1);
    const char *optimized = call(session, AERO_VISUAL_FRAME, request, bytes, AERO_VISUAL_OK, 1000);
    require(strstr(optimized, "\"bundle_adjusted\":true") != NULL, "joint inertial solve was bypassed");
    double inertial_error = fabs(position_x(optimized) - 4./210.);
    require(inertial_error <= .02, "joint inertial pose misses known motion");
    const char *inertial_map = call(session, AERO_VISUAL_MAP, NULL, 0, AERO_VISUAL_OK, 10000);
    require(strstr(inertial_map, "\"revision\":2") != NULL && strstr(inertial_map, "\"landmarks\":{") != NULL,
            "joint inertial map did not commit both frames");
    aero_visual_close(session);

    require(aero_visual_open(&session, package, passive) == AERO_VISUAL_OK, "cannot launch passive worker");
    snprintf(config, sizeof(config),
        "{\"mode\":\"passive\",\"calibration\":\"visual-c-host-passive\","
        "\"intrinsics\":[210,210,160,120],\"max_frames\":10,\"max_landmarks\":10000,"
        "\"initial_time_ns\":%llu,\"model\":{},\"world_from_camera\":%s,\"mount\":{"
        "\"epoch\":0,\"body_from_mount\":%s,\"mount_from_camera\":%s,\"fixed\":true}}",
        (unsigned long long)START, identity, identity, identity);
    call(session, AERO_VISUAL_CONFIGURE, config, strlen(config), AERO_VISUAL_OK, 10000);
    bytes = image_request(START + GAP, 0, 0, 0, 0);
    const char *callback = call(session, AERO_VISUAL_FRAME, request, bytes, AERO_VISUAL_OK, 1000);
    require(strstr(callback, "\"exposure_ns\":null") && strstr(callback, "\"hardware_exposure_verified\":false"),
            "passive callback manufactured exposure evidence");
    call(session, AERO_VISUAL_MAP, NULL, 0, AERO_VISUAL_REJECTED, 10000);
    aero_visual_close(session);

    qsort(latency, COUNT, sizeof(*latency), compare);
    const double p95 = latency[(95*COUNT + 99)/100 - 1], max = latency[COUNT-1];
    require(p95 <= 150 && max <= 1000, "warm C host pose latency exceeded the frozen budget");
    printf("{\"passed\":true,\"frames\":%d,\"pose_p95_ms\":%.6f,\"pose_max_ms\":%.6f,"
           "\"point_count\":%u,\"inertial_error_m\":%.9f,\"negative_controls\":"
           "[\"timeout\",\"disconnect\",\"capacity\",\"stale\",\"nonfinite\",\"truncated\",\"oversized\"],"
           "\"relocalized\":true,\"inertial_bundle_adjustment\":true,\"passive_no_exposure\":true}\n",
           COUNT, p95, max, points, inertial_error);
    return 0;
}
