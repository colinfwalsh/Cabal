// The part of the sound output that is the same on every system: a ring of finished samples, what happens
// when it is empty, the numbers, and an output that only follows a clock.
#if !defined(__APPLE__) && !defined(_GNU_SOURCE)
#define _GNU_SOURCE
#endif
#include "speakers.h"

#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#ifdef __APPLE__
#include <dispatch/dispatch.h>
#include <pthread/qos.h>
#else
#include <errno.h>
#include <semaphore.h>
#endif

enum { RATE = 48000, RING = 16384, MOST_OUTPUTS = 8, CLOCK_FRAMES = 512, ERROR_BYTES = 256 };
static const float FADE = 1.0f / 240.0f;     // 5 ms from nothing to full
static const float SINK = 0.98f;             // what is left of the last sample, one frame later
static const float TURN_DOWN = 1.0f / 384.0f; // 8 ms from full to nothing at the end

struct CabalOutput {
    _Atomic uint64_t written, taken;
    _Atomic uint64_t callbacks, underruns, missing, largest;
    _Atomic uint32_t peak_made, peak_played, steepest;
    _Atomic uint32_t closing, quiet;
    uint32_t kind, muted, running;
    void *device;
    // Only the thread of the sound card uses these.
    float gain, level, left, right, sink_left, sink_right;
    // The clock that stands in for a device.
    pthread_t clock;
    _Atomic uint32_t clock_ends;
#ifdef __APPLE__
    dispatch_semaphore_t took;
#else
    sem_t took;
#endif
    float ring[RING * 2];
};

static CabalOutput *outputs[MOST_OUTPUTS];
static pthread_mutex_t outputs_lock = PTHREAD_MUTEX_INITIALIZER;
static char last_error[ERROR_BYTES];

void cabal_output_failed(const char *what, int32_t code) {
    pthread_mutex_lock(&outputs_lock);
    if (code) snprintf(last_error, ERROR_BYTES, "%s (code %d)", what, code);
    else snprintf(last_error, ERROR_BYTES, "%s", what);
    pthread_mutex_unlock(&outputs_lock);
}

uint64_t cabal_speakers_error(uint8_t *out, size_t out_len) {
    pthread_mutex_lock(&outputs_lock);
    size_t n = strlen(last_error);
    if (n > out_len) n = out_len;
    memcpy(out, last_error, n);
    pthread_mutex_unlock(&outputs_lock);
    return n;
}

static CabalOutput *output_of(uint64_t id) {
    if (id == 0 || id > MOST_OUTPUTS) return NULL;
    pthread_mutex_lock(&outputs_lock);
    CabalOutput *o = outputs[id - 1];
    pthread_mutex_unlock(&outputs_lock);
    return o;
}

static float size_of(float x) { return x < 0 ? -x : x; }

// Only the thread of the sound card writes these, so reading and writing in two steps is enough.
static void keep_most(_Atomic uint32_t *kept, float x) {
    uint32_t bits = atomic_load_explicit(kept, memory_order_relaxed);
    float before;
    memcpy(&before, &bits, 4);
    if (x > before) {
        memcpy(&bits, &x, 4);
        atomic_store_explicit(kept, bits, memory_order_relaxed);
    }
}

static void count(_Atomic uint64_t *n, uint64_t more) { atomic_fetch_add_explicit(n, more, memory_order_relaxed); }

static void signal_taken(CabalOutput *o) {
#ifdef __APPLE__
    dispatch_semaphore_signal(o->took);
#else
    sem_post(&o->took);
#endif
}

void cabal_output_fill(CabalOutput *o, float *samples, uint32_t frames) {
    uint64_t taken = atomic_load_explicit(&o->taken, memory_order_relaxed);
    uint64_t waiting = atomic_load_explicit(&o->written, memory_order_acquire) - taken;
    uint32_t closing = atomic_load_explicit(&o->closing, memory_order_acquire);
    uint32_t have = waiting < frames ? (uint32_t)waiting : frames;
    float made = 0, played = 0, steepest = 0;
    for (uint32_t i = 0; i < frames; i++) {
        float left = 0, right = 0;
        if (i < have) {
            const float *from = &o->ring[((taken + i) % RING) * 2];
            if (size_of(from[0]) > made) made = size_of(from[0]);
            if (size_of(from[1]) > made) made = size_of(from[1]);
            // It comes back softly after there was nothing.
            o->gain = o->gain + FADE < 1 ? o->gain + FADE : 1;
            left = from[0] * o->gain;
            right = from[1] * o->gain;
        } else if (o->gain > 0) {
            // Nothing is there: the last sample sinks to 0, instead of a jump that clicks.
            o->gain = 0;
            o->sink_left = o->left;
            o->sink_right = o->right;
        }
        o->sink_left = size_of(o->sink_left) > 1e-6f ? o->sink_left * SINK : 0;
        o->sink_right = size_of(o->sink_right) > 1e-6f ? o->sink_right * SINK : 0;
        if (closing) o->level = o->level > TURN_DOWN ? o->level - TURN_DOWN : 0;
        left = (left + o->sink_left) * o->level;
        right = (right + o->sink_right) * o->level;
        if (size_of(left - o->left) > steepest) steepest = size_of(left - o->left);
        if (size_of(right - o->right) > steepest) steepest = size_of(right - o->right);
        o->left = left;
        o->right = right;
        samples[2 * i] = o->muted ? 0 : left;
        samples[2 * i + 1] = o->muted ? 0 : right;
        if (size_of(samples[2 * i]) > played) played = size_of(samples[2 * i]);
        if (size_of(samples[2 * i + 1]) > played) played = size_of(samples[2 * i + 1]);
    }
    atomic_store_explicit(&o->taken, taken + have, memory_order_release);
    count(&o->callbacks, 1);
    if (have < frames && !closing) {
        count(&o->underruns, 1);
        count(&o->missing, frames - have);
    }
    if (frames > atomic_load_explicit(&o->largest, memory_order_relaxed)) {
        atomic_store_explicit(&o->largest, frames, memory_order_relaxed);
    }
    keep_most(&o->peak_made, made);
    keep_most(&o->peak_played, played);
    keep_most(&o->steepest, steepest);
    if (closing && o->level == 0) atomic_store_explicit(&o->quiet, 1, memory_order_release);
    signal_taken(o);
}

// --- the clock

static void sleep_until(struct timespec *at) {
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    int64_t ns = (at->tv_sec - now.tv_sec) * 1000000000ll + (at->tv_nsec - now.tv_nsec);
    if (ns <= 0) {
        // Late: a sound card doesn't make up for lost time either.
        *at = now;
        return;
    }
    struct timespec rest = {ns / 1000000000ll, ns % 1000000000ll};
    nanosleep(&rest, NULL);
}

static void *run_clock(void *given) {
    CabalOutput *o = given;
    float samples[CLOCK_FRAMES * 2];
    struct timespec at;
    cabal_speakers_hurry(1);
    clock_gettime(CLOCK_MONOTONIC, &at);
    while (!atomic_load_explicit(&o->clock_ends, memory_order_acquire)) {
        cabal_output_fill(o, samples, CLOCK_FRAMES);
        at.tv_nsec += 1000000000ll * CLOCK_FRAMES / RATE;
        if (at.tv_nsec >= 1000000000l) {
            at.tv_nsec -= 1000000000l;
            at.tv_sec += 1;
        }
        sleep_until(&at);
    }
    return NULL;
}

// --- the calls

uint64_t cabal_speakers_open(uint32_t kind, uint32_t muted) {
    CabalOutput *o = calloc(1, sizeof *o);
    if (!o) {
        cabal_output_failed("there is no memory for the sound output", 0);
        return 0;
    }
    o->kind = kind;
    o->muted = muted;
    o->level = 1;
#ifdef __APPLE__
    o->took = dispatch_semaphore_create(0);
#else
    sem_init(&o->took, 0, 0);
#endif
    uint64_t id = 0;
    pthread_mutex_lock(&outputs_lock);
    for (uint64_t i = 0; i < MOST_OUTPUTS && !id; i++) {
        if (!outputs[i]) {
            outputs[i] = o;
            id = i + 1;
        }
    }
    pthread_mutex_unlock(&outputs_lock);
    if (!id) cabal_output_failed("8 sound outputs are open already. Close one first", 0);
    if (id && kind == CABAL_SPEAKERS_DEVICE) {
        o->device = cabal_device_open(o);
        if (!o->device) {
            cabal_speakers_close(id);
            return 0;
        }
    }
    if (!id) free(o);
    return id;
}

uint32_t cabal_speakers_start(uint64_t id) {
    CabalOutput *o = output_of(id);
    if (!o || o->running) return 0;
    if (o->device) {
        o->running = cabal_device_start(o->device) != 0;
    } else if (o->kind == CABAL_SPEAKERS_HAND) {
        return 1;
    } else {
        o->running = pthread_create(&o->clock, NULL, run_clock, o) == 0;
        if (!o->running) cabal_output_failed("the system gave no thread for the clock of the sound output", 0);
    }
    return o->running;
}

void cabal_speakers_close(uint64_t id) {
    CabalOutput *o = output_of(id);
    if (!o) return;
    if (o->running) {
        atomic_store_explicit(&o->closing, 1, memory_order_release);
        // An output that was unplugged doesn't ask any more, so this doesn't wait for long.
        for (int i = 0; i < 50 && !atomic_load_explicit(&o->quiet, memory_order_acquire); i++) {
            cabal_speakers_wait(id, 5);
        }
    }
    if (o->device) cabal_device_close(o->device);
    else if (o->running) {
        atomic_store_explicit(&o->clock_ends, 1, memory_order_release);
        pthread_join(o->clock, NULL);
    }
    pthread_mutex_lock(&outputs_lock);
    outputs[id - 1] = NULL;
    pthread_mutex_unlock(&outputs_lock);
#ifdef __APPLE__
    dispatch_release(o->took);
#else
    sem_destroy(&o->took);
#endif
    free(o);
}

uint64_t cabal_speakers_push(uint64_t id, const float *samples, size_t count_of) {
    CabalOutput *o = output_of(id);
    if (!o) return 0;
    uint64_t written = atomic_load_explicit(&o->written, memory_order_relaxed);
    uint64_t room = RING - (written - atomic_load_explicit(&o->taken, memory_order_acquire));
    uint64_t frames = count_of / 2 < room ? count_of / 2 : room;
    for (uint64_t i = 0; i < frames; i++) {
        float *to = &o->ring[((written + i) % RING) * 2];
        to[0] = samples[2 * i];
        to[1] = samples[2 * i + 1];
    }
    atomic_store_explicit(&o->written, written + frames, memory_order_release);
    return frames;
}

void cabal_speakers_take(uint64_t id, float *samples, size_t count_of) {
    CabalOutput *o = output_of(id);
    if (o && o->kind == CABAL_SPEAKERS_HAND) cabal_output_fill(o, samples, (uint32_t)(count_of / 2));
}

uint32_t cabal_speakers_wait(uint64_t id, uint32_t ms) {
    CabalOutput *o = output_of(id);
    if (!o) return 0;
#ifdef __APPLE__
    return dispatch_semaphore_wait(o->took, dispatch_time(DISPATCH_TIME_NOW, (int64_t)ms * 1000000)) == 0;
#else
    struct timespec at;
    clock_gettime(CLOCK_REALTIME, &at);
    at.tv_sec += ms / 1000;
    at.tv_nsec += (long)(ms % 1000) * 1000000l;
    if (at.tv_nsec >= 1000000000l) {
        at.tv_nsec -= 1000000000l;
        at.tv_sec += 1;
    }
    int result;
    while ((result = sem_timedwait(&o->took, &at)) != 0 && errno == EINTR) {}
    return result == 0;
#endif
}

uint64_t cabal_speakers_state(uint64_t id, uint64_t *out, size_t out_len) {
    CabalOutput *o = output_of(id);
    if (!o || out_len < CABAL_SPEAKERS_NUMBERS) return 0;
    uint64_t taken = atomic_load(&o->taken);
    out[CABAL_SPEAKERS_WAITING] = atomic_load(&o->written) - taken;
    out[CABAL_SPEAKERS_CALLBACKS] = atomic_load(&o->callbacks);
    out[CABAL_SPEAKERS_FRAMES] = taken;
    out[CABAL_SPEAKERS_UNDERRUNS] = atomic_load(&o->underruns);
    out[CABAL_SPEAKERS_MISSING] = atomic_load(&o->missing);
    out[CABAL_SPEAKERS_LARGEST] = atomic_load(&o->largest);
    out[CABAL_SPEAKERS_PEAK_MADE] = atomic_load(&o->peak_made);
    out[CABAL_SPEAKERS_PEAK_PLAYED] = atomic_load(&o->peak_played);
    out[CABAL_SPEAKERS_STEEPEST] = atomic_load(&o->steepest);
    return CABAL_SPEAKERS_NUMBERS;
}

void cabal_speakers_hurry(uint32_t on) {
#ifdef __APPLE__
    pthread_set_qos_class_self_np(on ? QOS_CLASS_USER_INTERACTIVE : QOS_CLASS_DEFAULT, 0);
#else
    (void)on;
#endif
}
