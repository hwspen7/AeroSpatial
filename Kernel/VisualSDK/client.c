#define _GNU_SOURCE
#include "aerospatial_visual.h"

#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <poll.h>
#include <signal.h>
#include <spawn.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define WIRE_LIMIT (256u * 1024u * 1024u)
#define FRAME_TIMEOUT_MS 1000u
#define OTHER_TIMEOUT_MS 10000u

struct aero_visual {
    int channel;
    pid_t child;
    uint32_t sequence;
};

static int64_t milliseconds(void) {
    struct timespec now;
    if (clock_gettime(CLOCK_MONOTONIC, &now) != 0) return -1;
    return (int64_t)now.tv_sec * 1000 + (now.tv_nsec / 1000000);
}

static void store32(unsigned char *slot, uint32_t word) {
    slot[0] = (unsigned char)(word >> 24);
    slot[1] = (unsigned char)(word >> 16);
    slot[2] = (unsigned char)(word >> 8);
    slot[3] = (unsigned char)word;
}

static uint32_t load32(const unsigned char *slot) {
    return (uint32_t)slot[0] << 24 | (uint32_t)slot[1] << 16 |
           (uint32_t)slot[2] << 8 | slot[3];
}

static void poison(aero_visual *session) {
    if (session->channel != -1) {
        close(session->channel);
        session->channel = -1;
    }
    if (session->child > 0) {
        /* Reap before signaling if already exited: never target a recycled
           identifier when the embedding host reaps children independently. */
        pid_t child;
        do { child = waitpid(session->child, NULL, WNOHANG); }
        while (child < 0 && errno == EINTR);
        if (child == 0) kill(session->child, SIGKILL);
        else session->child = -1;
    }
}

static enum aero_visual_status transfer(int fd, void *data, size_t size,
                                         int sending, int64_t deadline) {
    unsigned char *bytes = data;
    while (size) {
        const int64_t now = milliseconds();
        if (now < 0) return AERO_VISUAL_DISCONNECTED;
        if (now >= deadline) return AERO_VISUAL_TIMEOUT;
        struct pollfd p = {.fd = fd, .events = sending ? POLLOUT : POLLIN, .revents = 0};
        int ready = poll(&p, 1, (int)(deadline - now));
        if (!ready) return AERO_VISUAL_TIMEOUT;
        if (ready < 0) {
            if (errno == EINTR) continue;
            return AERO_VISUAL_DISCONNECTED;
        }
#ifdef MSG_NOSIGNAL
        const int send_flags = MSG_NOSIGNAL;
#else
        const int send_flags = 0; /* Apple sockets use SO_NOSIGPIPE. */
#endif
        ssize_t number = sending ? send(fd, bytes, size, send_flags) : recv(fd, bytes, size, 0);
        if (number < 0 && (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR))
            continue;
        if (number <= 0) return AERO_VISUAL_DISCONNECTED;
        size -= (size_t)number;
        bytes += number;
    }
    return AERO_VISUAL_OK;
}

enum aero_visual_status aero_visual_open(aero_visual **out, const char *package,
                                         const char *database) {
    if (!out) return AERO_VISUAL_INVALID;
    *out = NULL;
    if (!package || package[0] != '/' || !database || database[0] != '/')
        return AERO_VISUAL_INVALID;
    char *base = realpath(package, NULL);
    if (!base) return AERO_VISUAL_INVALID;
    char executable[PATH_MAX];
    int size = snprintf(executable, sizeof(executable), "%s/python/bin/python3", base);
    free(base);
    if (size <= 0 || size >= (int)sizeof(executable)) return AERO_VISUAL_INVALID;
    aero_visual *session = calloc(1, sizeof(*session));
    if (!session) return AERO_VISUAL_CAPACITY;
    int channels[2] = {-1, -1};
#ifdef __linux__
    if (socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, channels) != 0) goto failed;
#else
    if (socketpair(AF_UNIX, SOCK_STREAM, 0, channels) != 0) goto failed;
    if (fcntl(channels[0], F_SETFD, FD_CLOEXEC) < 0 ||
        fcntl(channels[1], F_SETFD, FD_CLOEXEC) < 0) goto failed;
#endif
    for (size_t index = 0; index < 2; ++index) {
        if (channels[index] >= 3) continue;
        const int elevated = fcntl(channels[index], F_DUPFD_CLOEXEC, 3);
        if (elevated < 0) goto failed;
        close(channels[index]);
        channels[index] = elevated;
    }
#ifdef SO_NOSIGPIPE
    int on = 1;
    if (setsockopt(channels[0], SOL_SOCKET, SO_NOSIGPIPE, &on, sizeof(on)) != 0) goto failed;
#endif
    if (fcntl(channels[0], F_SETFL, O_NONBLOCK) != 0) goto failed;
    posix_spawn_file_actions_t actions;
    if (posix_spawn_file_actions_init(&actions) != 0) goto failed;
    int error = posix_spawn_file_actions_adddup2(&actions, channels[1], STDIN_FILENO);
    if (!error) error = posix_spawn_file_actions_adddup2(&actions, channels[1], STDOUT_FILENO);
    if (!error) error = posix_spawn_file_actions_addclose(&actions, channels[0]);
    if (!error) error = posix_spawn_file_actions_addclose(&actions, channels[1]);
#if defined(__linux__) && defined(__GLIBC_PREREQ)
# if __GLIBC_PREREQ(2, 34)
    if (!error) error = posix_spawn_file_actions_addclosefrom_np(&actions, 3);
# endif
#endif
    char *const argv[] = {executable, "-I", "-B", "-m", "aerospatial_tools.HostIO.visual_worker",
                         "--database", (char *)database, NULL};
    char *const environment[] = {"PATH=/nonexistent", "OPENBLAS_NUM_THREADS=1", "OMP_NUM_THREADS=1",
        "MKL_NUM_THREADS=1", "VECLIB_MAXIMUM_THREADS=1", "LANG=C.UTF-8", NULL};
    if (!error) error = posix_spawn(&session->child, executable, &actions, NULL, argv, environment);
    posix_spawn_file_actions_destroy(&actions);
    if (error) goto failed;
    close(channels[1]);
    session->channel = channels[0];
    session->sequence = 1;
    *out = session;
    return AERO_VISUAL_OK;
failed:
    if (channels[0] >= 0) close(channels[0]);
    if (channels[1] >= 0) close(channels[1]);
    free(session);
    return AERO_VISUAL_DISCONNECTED;
}

enum aero_visual_status aero_visual_call(aero_visual *session, uint32_t operation,
    const void *input, size_t size, void *reply, size_t capacity, size_t *reply_size,
    unsigned timeout_ms) {
    if (reply_size) *reply_size = 0;
    const unsigned ceiling = operation == AERO_VISUAL_FRAME ? FRAME_TIMEOUT_MS : OTHER_TIMEOUT_MS;
    if (!session || !reply_size || (!input && size) || !reply || !capacity ||
        operation < AERO_VISUAL_CONFIGURE || operation > AERO_VISUAL_DISCONNECT ||
        !timeout_ms || timeout_ms > ceiling) return AERO_VISUAL_INVALID;
    if (size > WIRE_LIMIT) return AERO_VISUAL_CAPACITY;
    if (session->channel < 0 || !session->sequence) return AERO_VISUAL_DISCONNECTED;
    int64_t start = milliseconds();
    if (start < 0) return AERO_VISUAL_DISCONNECTED;
    const int64_t deadline = start + timeout_ms;
    unsigned char header[24];
    memcpy(header, "ASVW", 4);
    store32(header + 4, session->sequence);
    store32(header + 8, operation);
    store32(header + 12, (uint32_t)size);
    const uint64_t deadline_ns = (uint64_t)deadline * UINT64_C(1000000);
    store32(header + 16, (uint32_t)(deadline_ns >> 32));
    store32(header + 20, (uint32_t)deadline_ns);
    enum aero_visual_status result = transfer(session->channel, header, sizeof(header), 1, deadline);
    if (result == AERO_VISUAL_OK)
        result = transfer(session->channel, (void *)input, size, 1, deadline);
    if (result == AERO_VISUAL_OK)
        result = transfer(session->channel, header, 16, 0, deadline);
    if (result != AERO_VISUAL_OK) goto failed;
    const uint32_t remote = load32(header + 8), length = load32(header + 12);
    if (memcmp(header, "ASVW", 4) || load32(header + 4) != session->sequence ||
        remote > 1 || !length || length > WIRE_LIMIT) {
        result = AERO_VISUAL_PROTOCOL;
        goto failed;
    }
    if (length > capacity) {
        result = AERO_VISUAL_CAPACITY;
        /* Do not retain a partially consumed response on a live transport. */
        goto failed;
    }
    result = transfer(session->channel, reply, length, 0, deadline);
    if (result != AERO_VISUAL_OK) goto failed;
    if (milliseconds() >= deadline) {
        result = AERO_VISUAL_TIMEOUT;
        goto failed;
    }
    *reply_size = length;
    ++session->sequence;
    return remote ? AERO_VISUAL_REJECTED : AERO_VISUAL_OK;
failed:
    poison(session);
    return result;
}

void aero_visual_close(aero_visual *session) {
    if (!session) return;
    poison(session);
    if (session->child > 0)
        while (waitpid(session->child, NULL, 0) < 0 && errno == EINTR) {}
    free(session);
}
