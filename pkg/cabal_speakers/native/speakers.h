// The calls between `cabal_speakers` and the system's sound. `src/cabal_speakers.blood` declares the same list.
// Samples are 32-bit floats at 48 kHz, left and right in turn; a frame is one of each. The program pushes
// finished samples from one thread; the thread of the sound card takes them out and never waits for anything.
// Every thread may call these functions, but an output belongs to the thread that opened it.
#pragma once
#include <stddef.h>
#include <stdint.h>

// Where the sound goes: the computer's usual output; nowhere, at the pace of a clock; or to whoever calls
// `cabal_speakers_take`, which is for tests.
enum { CABAL_SPEAKERS_DEVICE = 0, CABAL_SPEAKERS_CLOCK = 1, CABAL_SPEAKERS_HAND = 2 };

// Opens an output that doesn't run yet. With `muted` only zeros ever reach the device. Returns a number for
// the other calls, or 0; then `cabal_speakers_error` has the reason.
uint64_t cabal_speakers_open(uint32_t kind, uint32_t muted);
// 1 when it runs. Push some samples first, so that it begins with them.
uint32_t cabal_speakers_start(uint64_t id);
// Turns down within 10 ms, stops, and frees everything.
void cabal_speakers_close(uint64_t id);
// Takes as many samples as there is room for and returns how many frames that was.
uint64_t cabal_speakers_push(uint64_t id, const float *samples, size_t count);
// Takes samples as the sound card would. Only for an output opened with CABAL_SPEAKERS_HAND.
void cabal_speakers_take(uint64_t id, float *samples, size_t count);
// Sleeps until the output has taken samples, or for so many milliseconds. 1 when it has taken some.
uint32_t cabal_speakers_wait(uint64_t id, uint32_t ms);
// Writes the numbers below and returns how many it wrote.
enum {
    CABAL_SPEAKERS_WAITING,      // frames that were pushed and not yet taken
    CABAL_SPEAKERS_CALLBACKS,    // how often the output asked for samples
    CABAL_SPEAKERS_FRAMES,       // how many frames it got
    CABAL_SPEAKERS_UNDERRUNS,    // how often there were too few
    CABAL_SPEAKERS_MISSING,      // how many frames were missing then
    CABAL_SPEAKERS_LARGEST,      // the most frames it asked for at once
    CABAL_SPEAKERS_PEAK_MADE,    // the loudest sample, as the bits of a float: what was pushed and taken,
    CABAL_SPEAKERS_PEAK_PLAYED,  // and what the device got. 0 while it is muted
    CABAL_SPEAKERS_STEEPEST,     // the largest step between two samples in a row, muted or not, as bits
    CABAL_SPEAKERS_NUMBERS
};
uint64_t cabal_speakers_state(uint64_t id, uint64_t *out, size_t out_len);
// Copies text into `out` and returns its length.
uint64_t cabal_speakers_error(uint8_t *out, size_t out_len);
// Whether the calling thread is one that the system should let run at once, like others that make sound.
void cabal_speakers_hurry(uint32_t on);

// --- what a system has to bring: `device_mac.c`, `device_none.c`

typedef struct CabalOutput CabalOutput;
// Called by the thread of the sound card. Fills `frames` frames; never locks, waits or allocates.
void cabal_output_fill(CabalOutput *output, float *samples, uint32_t frames);
void cabal_output_failed(const char *what, int32_t code);
// Opens the usual output of the computer at 48 kHz in stereo. Returns NULL after `cabal_output_failed`.
void *cabal_device_open(CabalOutput *output);
int cabal_device_start(void *device);
// Afterwards `cabal_output_fill` isn't called any more.
void cabal_device_close(void *device);
