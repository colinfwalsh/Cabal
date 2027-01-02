// The calls between `cabal_metal` and the system's GPU. `src/cabal_metal.blood` declares the same list.
// One GPU, one window, one thread: the program's first one. A call that can fail returns 0 when it
// worked; otherwise `cabal_metal_gpu_error` has the reason. `gpu_open` and `window_open` return 2 when this
// computer has nothing to draw with, so that trying again is no use.
#pragma once
#include <stddef.h>
#include <stdint.h>

// Window events: kind, code, x and y, four numbers each. The code is the key's place on the keyboard, or the
// mouse button: 0 left, 1 right, 2 middle. After BLUR no key and no button is down. x and y say how far the
// mouse or the wheel moved, in points and lines, to the right and down (the wheel: up). POINTER says where the
// pointer is, in widths and heights of the picture from its top left; it comes before each mouse button, and
// after everything else when the pointer has moved. While the mouse is held there is none.
enum {
    CABAL_METAL_KEY_DOWN = 1, CABAL_METAL_KEY_UP = 2, CABAL_METAL_CLOSED = 3, CABAL_METAL_BLUR = 4,
    CABAL_METAL_MOUSE_MOVE = 5, CABAL_METAL_MOUSE_DOWN = 6, CABAL_METAL_MOUSE_UP = 7, CABAL_METAL_SCROLL = 8,
    CABAL_METAL_POINTER = 9,
};
// How a window opens. BACKGROUND: behind all others, without the keyboard, the mouse and a place in the
// Dock, for tests. NO_SYNC: pictures don't wait for the display.
enum { CABAL_METAL_BACKGROUND = 1, CABAL_METAL_NO_SYNC = 2 };
// Left stick x and y, right stick x and y, the triggers; then the buttons a b x y, the shoulders, and the
// cross up, down, left, right.
enum { CABAL_METAL_PAD_VALUES = 16 };

// --- the driver for Metal 4: runs the words of checked frames (`src/frame_words.blood`).
// Everything a frame needs, down to buffers and pipelines, is in the words; `staging` holds its uploads.
uint64_t cabal_metal_gpu_open(const uint8_t *source, size_t source_len);
void cabal_metal_gpu_close(void);
// Copies text into `out` and returns its length.
uint64_t cabal_metal_gpu_error(uint8_t *out, size_t out_len);
uint64_t cabal_metal_gpu_name(uint8_t *out, size_t out_len);
// How long the last `gpu_open` waited for another program that had the GPU.
uint64_t cabal_metal_gpu_waited_ns(void);
// Hands a frame over and doesn't wait for it. At most three are on their way at once.
uint64_t cabal_metal_gpu_send(const uint32_t *words, size_t words_len, const uint32_t *staging, size_t staging_len);
// Waits for the oldest frame on its way. After an error of the GPU every further call fails.
uint64_t cabal_metal_gpu_finish(void);
// Reads buffers of the frame that finished last, from byte `from` of all of them together.
uint64_t cabal_metal_gpu_read_bytes(uint64_t from, uint8_t *out, size_t out_len);
uint64_t cabal_metal_gpu_read_words(uint64_t from, uint32_t *out, size_t out_len);
uint64_t cabal_metal_gpu_read_floats(uint64_t from, float *out, size_t out_len);
// GPU time of the frame that finished last, in nanoseconds; then begin and end of the uploads and of each pass, counted
// from the first of them, 0 and 0 for what didn't run. Returns how many numbers it wrote.
uint64_t cabal_metal_gpu_times(uint64_t *out, size_t out_len);

// How many pipelines have been made since the GPU was opened. A frame that makes one waits for the compiler.
uint64_t cabal_metal_gpu_pipelines(void);

// --- the window, and the pictures it shows
// Opens a window with a picture of this size in pixels, as far as it fits on the display.
uint64_t cabal_metal_window_open(uint32_t width, uint32_t height, const uint8_t *title, size_t title_len, uint32_t flags);
// Pictures as for a window, but without one: nobody sees them. Calling it again changes the size.
uint64_t cabal_metal_screen_open(uint32_t width, uint32_t height, uint32_t flags);
// Closes either. No frame may be on its way.
void cabal_metal_window_close(void);
void cabal_metal_window_title(const uint8_t *title, size_t title_len);
// Holds the mouse in the window and hides it, or lets it go.
void cabal_metal_window_grab(uint32_t on);
// Handles what the system has for the window, writes events and returns how many numbers it wrote.
uint64_t cabal_metal_window_poll(float *events, size_t events_len);
// The state of the gamepad that was used last; 0 numbers when there is none.
uint64_t cabal_metal_pad(float *out, size_t out_len);
// Takes the picture that the next frame draws into, and returns its size in pixels as width << 32 |
// height; 0 when there is none now, for example because the window is hidden. May wait for the display.
uint64_t cabal_metal_screen_next(void);
// Which frames appeared and when, on the clock of `now_ns`: number of the frame, counted from 0 since the
// GPU was opened, and time. The time is 0 for one that was never shown.
uint64_t cabal_metal_screen_shown(uint64_t *out, size_t out_len);
// Every picture stays at least this long.
void cabal_metal_screen_hold(uint32_t least_us);
// Pictures per second of the window's display, 0 without a window.
uint64_t cabal_metal_screen_rate(void);
// A clock that only runs forward, in nanoseconds. It stands still while the computer sleeps.
uint64_t cabal_metal_now_ns(void);
void cabal_metal_sleep_us(uint32_t us);
