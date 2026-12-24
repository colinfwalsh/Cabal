// The calls between `cabal_metal` and the system's GPU. `src/cabal_metal.blood` declares the same list.
// One GPU, one window, one thread: the program's first one. Calls that return a `uint64_t` return 0
// when they worked; otherwise `cabal_metal_error` has the reason.
#pragma once
#include <stddef.h>
#include <stdint.h>

// What to do with a frame.
enum { CABAL_METAL_READ = 1, CABAL_METAL_PRESENT = 2 };

// Window events: kind and code, two numbers each.
enum { CABAL_METAL_KEY_DOWN = 1, CABAL_METAL_KEY_UP = 2, CABAL_METAL_CLOSED = 3, CABAL_METAL_BLUR = 4 };

// --- the driver for Metal 4: runs the words of one checked frame (`src/frame_words.blood`) and waits for it.
// Everything a frame needs, down to buffers and pipelines, is in the words; `staging` holds its uploads.
uint64_t cabal_metal_gpu_open(const uint8_t *source, size_t source_len);
void cabal_metal_gpu_close(void);
// Copies text into `out` and returns its length.
uint64_t cabal_metal_gpu_error(uint8_t *out, size_t out_len);
uint64_t cabal_metal_gpu_name(uint8_t *out, size_t out_len);
uint64_t cabal_metal_gpu_run(const uint32_t *words, size_t words_len, const uint32_t *staging, size_t staging_len);
// Reads the frame's own buffers after it ran, from byte `from` of all of them together.
uint64_t cabal_metal_gpu_read_bytes(uint64_t from, uint8_t *out, size_t out_len);
uint64_t cabal_metal_gpu_read_words(uint64_t from, uint32_t *out, size_t out_len);
uint64_t cabal_metal_gpu_read_floats(uint64_t from, float *out, size_t out_len);
// GPU time of the last frame in nanoseconds; then begin and end of the uploads and of each pass, counted
// from the first of them, 0 and 0 for what didn't run. Returns how many numbers it wrote.
uint64_t cabal_metal_gpu_times(uint64_t *out, size_t out_len);

uint64_t cabal_metal_open(const uint8_t *source, size_t source_len);
void cabal_metal_close(void);
// Copies text into `out` and returns its length.
uint64_t cabal_metal_error(uint8_t *out, size_t out_len);
uint64_t cabal_metal_device(uint8_t *out, size_t out_len);

uint64_t cabal_metal_mesh(uint32_t slot, const float *vertices, size_t vertices_len, const uint32_t *indices, size_t indices_len);
uint64_t cabal_metal_recipes(uint32_t side, uint32_t layers, const uint16_t *color, size_t color_len, const uint16_t *surface, size_t surface_len);
uint64_t cabal_metal_draw(uint32_t width, uint32_t height, uint32_t purpose, const float *frame, size_t frame_len, const float *lights,
                          size_t lights_len, const float *instances, size_t instances_len, const uint32_t *visible, size_t visible_len,
                          const uint32_t *draws, size_t draws_len, const float *materials, size_t materials_len, const uint32_t *shadow_draws,
                          size_t shadow_draws_len, const float *shadow_maps, size_t shadow_maps_len, uint32_t texture_side, const uint8_t *textures, size_t textures_len);
// The last frame drawn with CABAL_METAL_READ: colour, instance number plus 1 (0 for none), distance.
uint64_t cabal_metal_read(uint8_t *rgba, size_t rgba_len, uint32_t *ids, size_t ids_len, float *depth, size_t depth_len);
// GPU time of the last finished frame, in nanoseconds.
uint64_t cabal_metal_gpu_ns(void);

// `quiet` opens the window without bringing it to the front.
uint64_t cabal_metal_window_open(uint32_t width, uint32_t height, const uint8_t *title, size_t title_len, uint32_t quiet);
void cabal_metal_window_close(void);
// Writes events and returns how many numbers it wrote.
uint64_t cabal_metal_window_poll(uint32_t *events, size_t events_len);
// Width and height in pixels, as width << 32 | height; 0 while nothing of the window can be seen.
uint64_t cabal_metal_window_size(void);
// A clock that only runs forward, in nanoseconds.
uint64_t cabal_metal_now_ns(void);
void cabal_metal_sleep_ms(uint32_t ms);
