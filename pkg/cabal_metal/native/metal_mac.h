// Whether this build can speak Metal 4. Its headers came with the SDK of macOS 26; a Mac with an older
// Xcode still builds the engine, and every call then says what is missing. `-DCABAL_NO_METAL4` builds
// that variant on a newer Mac.
#pragma once
#if __has_include(<Metal/MTL4CommandQueue.h>) && !defined(CABAL_NO_METAL4)
#define CABAL_METAL4 1
#else
#define CABAL_METAL4 0
#define CABAL_METAL_REASON "this program was built without Metal 4; build it with Xcode 26 or newer, or use the software renderer"
#endif
