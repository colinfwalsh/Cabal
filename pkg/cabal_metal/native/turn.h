// One Cabal program at a time has the GPU, see `turn.c`.
#ifndef CABAL_TURN_H
#define CABAL_TURN_H
#include <stdint.h>

// Waits until no other program holds the lock at `path`, at most `seconds`. Returns the file that holds it
// from now on: `close` gives it back. Or -1 with `errno`: EWOULDBLOCK if somebody else still has it.
// `waited_ns` gets how long it took.
int cabal_turn_take(const char *path, uint32_t seconds, uint64_t *waited_ns);
#endif
