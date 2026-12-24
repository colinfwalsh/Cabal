// Systems without Metal 4: every call says so. `metal4_mac.m` includes this file with a reason of its own
// when a Mac's SDK is too old.
#include "cabal_metal.h"
#include <string.h>

#ifndef CABAL_METAL_REASON
#define CABAL_METAL_REASON "GPU pictures need a Mac with Apple silicon; use the software renderer here"
#define CABAL_METAL_NOWHERE 1
#endif

static const char REASON[] = CABAL_METAL_REASON;

static uint64_t put(uint8_t *out, size_t out_len) {
    size_t n = sizeof(REASON) - 1;
    if (n > out_len) n = out_len;
    if (n > 0) memcpy(out, REASON, n);
    return n;
}

uint64_t cabal_metal_gpu_open(const uint8_t *s, size_t n) { (void)s; (void)n; return 1; }
void cabal_metal_gpu_close(void) {}
uint64_t cabal_metal_gpu_error(uint8_t *out, size_t out_len) { return put(out, out_len); }
uint64_t cabal_metal_gpu_name(uint8_t *out, size_t out_len) { (void)out; (void)out_len; return 0; }
uint64_t cabal_metal_gpu_run(const uint32_t *w, size_t wn, const uint32_t *s, size_t sn) { (void)w; (void)wn; (void)s; (void)sn; return 1; }
uint64_t cabal_metal_gpu_read_bytes(uint64_t from, uint8_t *out, size_t n) { (void)from; (void)out; (void)n; return 1; }
uint64_t cabal_metal_gpu_read_words(uint64_t from, uint32_t *out, size_t n) { (void)from; (void)out; (void)n; return 1; }
uint64_t cabal_metal_gpu_read_floats(uint64_t from, float *out, size_t n) { (void)from; (void)out; (void)n; return 1; }
uint64_t cabal_metal_gpu_times(uint64_t *out, size_t n) { (void)out; (void)n; return 0; }

#ifdef CABAL_METAL_NOWHERE
uint64_t cabal_metal_open(const uint8_t *s, size_t n) { (void)s; (void)n; return 1; }
void cabal_metal_close(void) {}
uint64_t cabal_metal_error(uint8_t *out, size_t out_len) { return put(out, out_len); }
uint64_t cabal_metal_device(uint8_t *out, size_t out_len) { (void)out; (void)out_len; return 0; }
uint64_t cabal_metal_mesh(uint32_t slot, const float *v, size_t vn, const uint32_t *i, size_t in) {
    (void)slot; (void)v; (void)vn; (void)i; (void)in;
    return 1;
}
uint64_t cabal_metal_recipes(uint32_t side, uint32_t layers, const uint16_t *c, size_t cn, const uint16_t *s, size_t sn) {
    (void)side; (void)layers; (void)c; (void)cn; (void)s; (void)sn;
    return 1;
}
uint64_t cabal_metal_draw(uint32_t width, uint32_t height, uint32_t purpose, const float *a, size_t an, const float *b, size_t bn,
                          const float *c, size_t cn, const uint32_t *d, size_t dn, const uint32_t *e, size_t en, const float *f, size_t fn,
                          const uint32_t *g, size_t gn, const float *i, size_t in, uint32_t side, const uint8_t *h, size_t hn) {
    (void)width; (void)height; (void)purpose; (void)a; (void)an; (void)b; (void)bn; (void)c; (void)cn; (void)d; (void)dn;
    (void)e; (void)en; (void)f; (void)fn; (void)g; (void)gn; (void)i; (void)in; (void)side; (void)h; (void)hn;
    return 1;
}
uint64_t cabal_metal_read(uint8_t *a, size_t an, uint32_t *b, size_t bn, float *c, size_t cn) {
    (void)a; (void)an; (void)b; (void)bn; (void)c; (void)cn;
    return 1;
}
uint64_t cabal_metal_gpu_ns(void) { return 0; }
uint64_t cabal_metal_window_open(uint32_t w, uint32_t h, const uint8_t *t, size_t tn, uint32_t quiet) {
    (void)w; (void)h; (void)t; (void)tn; (void)quiet;
    return 1;
}
void cabal_metal_window_close(void) {}
uint64_t cabal_metal_window_poll(uint32_t *e, size_t n) { (void)e; (void)n; return 0; }
uint64_t cabal_metal_window_size(void) { return 0; }
uint64_t cabal_metal_now_ns(void) { return 0; }
void cabal_metal_sleep_ms(uint32_t ms) { (void)ms; }
#endif
