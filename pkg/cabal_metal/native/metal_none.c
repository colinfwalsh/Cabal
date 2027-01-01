// Systems without Metal 4: every call says so. `metal4_mac.m` includes this file with a reason of its own
// when a Mac's SDK is too old.
#include "cabal_metal.h"
#include <string.h>

#ifndef CABAL_METAL_REASON
#define CABAL_METAL_REASON "GPU pictures need a Mac with Apple silicon; use the software renderer here"
#endif

static const char REASON[] = CABAL_METAL_REASON;

static uint64_t put(uint8_t *out, size_t out_len) {
    size_t n = sizeof(REASON) - 1;
    if (n > out_len) n = out_len;
    if (n > 0) memcpy(out, REASON, n);
    return n;
}

uint64_t cabal_metal_gpu_open(const uint8_t *s, size_t n) { (void)s; (void)n; return 2; }
void cabal_metal_gpu_close(void) {}
uint64_t cabal_metal_gpu_error(uint8_t *out, size_t out_len) { return put(out, out_len); }
uint64_t cabal_metal_gpu_name(uint8_t *out, size_t out_len) { (void)out; (void)out_len; return 0; }
uint64_t cabal_metal_gpu_waited_ns(void) { return 0; }
uint64_t cabal_metal_gpu_send(const uint32_t *w, size_t wn, const uint32_t *s, size_t sn) { (void)w; (void)wn; (void)s; (void)sn; return 1; }
uint64_t cabal_metal_gpu_finish(void) { return 1; }
uint64_t cabal_metal_gpu_read_bytes(uint64_t from, uint8_t *out, size_t n) { (void)from; (void)out; (void)n; return 1; }
uint64_t cabal_metal_gpu_read_words(uint64_t from, uint32_t *out, size_t n) { (void)from; (void)out; (void)n; return 1; }
uint64_t cabal_metal_gpu_read_floats(uint64_t from, float *out, size_t n) { (void)from; (void)out; (void)n; return 1; }
uint64_t cabal_metal_gpu_times(uint64_t *out, size_t n) { (void)out; (void)n; return 0; }
uint64_t cabal_metal_gpu_pipelines(void) { return 0; }

uint64_t cabal_metal_window_open(uint32_t w, uint32_t h, const uint8_t *t, size_t tn, uint32_t flags) {
    (void)w; (void)h; (void)t; (void)tn; (void)flags;
    return 1;
}
uint64_t cabal_metal_screen_open(uint32_t w, uint32_t h, uint32_t flags) { (void)w; (void)h; (void)flags; return 1; }
void cabal_metal_window_close(void) {}
void cabal_metal_window_title(const uint8_t *t, size_t n) { (void)t; (void)n; }
void cabal_metal_window_grab(uint32_t on) { (void)on; }
uint64_t cabal_metal_window_poll(float *e, size_t n) { (void)e; (void)n; return 0; }
uint64_t cabal_metal_pad(float *out, size_t n) { (void)out; (void)n; return 0; }
uint64_t cabal_metal_screen_next(void) { return 0; }
uint64_t cabal_metal_screen_shown(uint64_t *out, size_t n) { (void)out; (void)n; return 0; }
void cabal_metal_screen_hold(uint32_t us) { (void)us; }
uint64_t cabal_metal_screen_rate(void) { return 0; }
uint64_t cabal_metal_now_ns(void) { return 0; }
void cabal_metal_sleep_us(uint32_t us) { (void)us; }
