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

#if CABAL_METAL4
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
// What `window_mac.m` needs of `metal4_mac.m`: the open GPU (nil for none), and to say why a call failed.
id<MTLDevice> cabal_metal_opened(void);
uint64_t cabal_metal_failed(NSString *why);
#endif
