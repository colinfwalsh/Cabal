// The window a picture will be shown in, and what its keys say. Nothing in Blood opens it yet: what
// draws into it is the next step (`docs/specs/gpu-renderer.md`).
#include "cabal_metal.h"
#include "metal_mac.h"

#if CABAL_METAL4
#import <AppKit/AppKit.h>
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <QuartzCore/CAMetalLayer.h>
#include <time.h>

@interface CabalWindowDelegate : NSObject <NSWindowDelegate>
@end

static NSWindow *window;
static CAMetalLayer *layer;
static CabalWindowDelegate *windowDelegate;
static NSMutableArray<NSNumber *> *events;

static void pushEvent(uint32_t kind, uint32_t code) {
    if (events.count < 512) {
        [events addObject:@(kind)];
        [events addObject:@(code)];
    }
}

@implementation CabalWindowDelegate
- (BOOL)windowShouldClose:(NSWindow *)sender {
    pushEvent(CABAL_METAL_CLOSED, 0);
    return NO; // the program closes it
}
- (void)windowDidResignKey:(NSNotification *)note {
    pushEvent(CABAL_METAL_BLUR, 0);
}
- (void)quit:(id)sender {
    pushEvent(CABAL_METAL_CLOSED, 0);
}
@end

uint64_t cabal_metal_window_open(uint32_t width, uint32_t height, const uint8_t *title, size_t title_len, uint32_t quiet) {
    @autoreleasepool {
        id<MTLDevice> device = cabal_metal_opened();
        if (!device) return cabal_metal_failed(@"no GPU is open");
        if (window) return cabal_metal_failed(@"a window is already open");
        if (![NSThread isMainThread]) return cabal_metal_failed(@"a window can only open on the program's first thread");
        if (width < 64 || height < 64 || width > 8192 || height > 8192) return cabal_metal_failed(@"a window must be 64 to 8192 points wide and high");
        NSApplication *app = [NSApplication sharedApplication];
        [app setActivationPolicy:NSApplicationActivationPolicyRegular];
        events = [NSMutableArray new];
        windowDelegate = [CabalWindowDelegate new];
        NSMenu *bar = [NSMenu new];
        NSMenuItem *first = [NSMenuItem new];
        [bar addItem:first];
        NSMenu *menu = [NSMenu new];
        NSMenuItem *quit = [[NSMenuItem alloc] initWithTitle:@"Quit" action:@selector(quit:) keyEquivalent:@"q"];
        quit.target = windowDelegate;
        [menu addItem:quit];
        first.submenu = menu;
        app.mainMenu = bar;
        [app finishLaunching];

        NSWindowStyleMask style = NSWindowStyleMaskTitled | NSWindowStyleMaskClosable | NSWindowStyleMaskMiniaturizable | NSWindowStyleMaskResizable;
        window = [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, width, height) styleMask:style backing:NSBackingStoreBuffered defer:NO];
        if (!window) return cabal_metal_failed(@"the system refused to open a window");
        window.releasedWhenClosed = NO;
        window.title = [[NSString alloc] initWithBytes:title length:title_len encoding:NSUTF8StringEncoding] ?: @"Cabal";
        window.contentMinSize = NSMakeSize(160, 120);
        window.delegate = windowDelegate;
        layer = [CAMetalLayer layer];
        layer.device = device;
        layer.pixelFormat = MTLPixelFormatBGRA8Unorm;
        layer.framebufferOnly = YES;
        layer.maximumDrawableCount = 3;
        layer.contentsScale = window.backingScaleFactor;
        CGColorSpaceRef srgb = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
        layer.colorspace = srgb;
        CGColorSpaceRelease(srgb);
        window.contentView.wantsLayer = YES;
        window.contentView.layer = layer;
        [window center];
        if (quiet) {
            [window orderBack:nil];
        } else {
            [window makeKeyAndOrderFront:nil];
            [app activateIgnoringOtherApps:YES];
        }
        return 0;
    }
}

void cabal_metal_window_close(void) {
    @autoreleasepool {
        if (!window) return;
        window.delegate = nil;
        [window orderOut:nil];
        [window close];
        window = nil;
        layer = nil;
        windowDelegate = nil;
        events = nil;
    }
}

uint64_t cabal_metal_window_poll(uint32_t *out, size_t out_len) {
    @autoreleasepool {
        if (!window) return 0;
        while (true) {
            NSEvent *event = [NSApp nextEventMatchingMask:NSEventMaskAny untilDate:nil inMode:NSDefaultRunLoopMode dequeue:YES];
            if (!event) break;
            BOOL command = (event.modifierFlags & NSEventModifierFlagCommand) != 0;
            if (event.type == NSEventTypeKeyDown && !command) {
                if (!event.isARepeat) pushEvent(CABAL_METAL_KEY_DOWN, event.keyCode);
                continue; // sent on, it would only beep
            }
            if (event.type == NSEventTypeKeyUp) pushEvent(CABAL_METAL_KEY_UP, event.keyCode);
            [NSApp sendEvent:event];
        }
        size_t n = MIN(events.count, out_len) & ~(size_t)1;
        for (size_t i = 0; i < n; i++) out[i] = events[i].unsignedIntValue;
        [events removeObjectsInRange:NSMakeRange(0, n)];
        return n;
    }
}

uint64_t cabal_metal_window_size(void) {
    @autoreleasepool {
        if (!window || !(window.occlusionState & NSWindowOcclusionStateVisible)) return 0;
        layer.contentsScale = window.backingScaleFactor;
        NSSize s = [window.contentView convertSizeToBacking:window.contentView.bounds.size];
        return ((uint64_t)MIN(MAX(s.width, 1), 16384) << 32) | (uint64_t)MIN(MAX(s.height, 1), 16384);
    }
}

uint64_t cabal_metal_now_ns(void) { return clock_gettime_nsec_np(CLOCK_UPTIME_RAW); }

void cabal_metal_sleep_ms(uint32_t ms) { [NSThread sleepForTimeInterval:MIN(ms, 1000) / 1000.0]; }
#endif
