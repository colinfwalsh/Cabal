// Systems without a sound output of their own yet. Linux needs these three calls, for example with ALSA or
// PipeWire; everything else is in `speakers.c`.
#include "speakers.h"

void *cabal_device_open(CabalOutput *output) {
    (void)output;
    cabal_output_failed("Cabal can't reach the sound output of this system yet, only that of a Mac", 0);
    return NULL;
}

int cabal_device_start(void *device) {
    (void)device;
    return 0;
}

void cabal_device_close(void *device) { (void)device; }
