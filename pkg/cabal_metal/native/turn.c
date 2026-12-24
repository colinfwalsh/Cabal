// Tests run side by side, and two heavy programs on one GPU slow each other and everything else on the
// Mac. The system gives the lock back when its owner ends, also when it is killed: `scripts/smoke_test.py`
// compiles this file and tries that with two programs.
#include "turn.h"

#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <sys/file.h>
#include <time.h>
#include <unistd.h>

static uint64_t now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint64_t)t.tv_sec * 1000000000u + (uint64_t)t.tv_nsec;
}

int cabal_turn_take(const char *path, uint32_t seconds, uint64_t *waited_ns) {
    uint64_t from = now();
    *waited_ns = 0;
    int file = open(path, O_CREAT | O_RDWR | O_CLOEXEC, 0600);
    if (file < 0) return -1;
    for (int told = 0;;) {
        int why = flock(file, LOCK_EX | LOCK_NB) == 0 ? 0 : errno;
        *waited_ns = now() - from;
        if (why == 0) return file;
        if ((why != EWOULDBLOCK && why != EINTR) || *waited_ns >= seconds * 1000000000ull) {
            close(file);
            errno = why;
            return -1;
        }
        // Whoever looks at a slow start or a test that ran out of time has to see that it was this.
        if (!told && *waited_ns >= 1000000000ull) {
            fputs("cabal: another Cabal program uses the GPU; waiting for it to end\n", stderr);
            told = 1;
        }
        usleep(10000);
    }
}
