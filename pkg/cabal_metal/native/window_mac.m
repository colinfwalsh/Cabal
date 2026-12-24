// The window a game is played in, the pictures it shows, and what the keys, the mouse and a gamepad say.
#include "cabal_metal.h"
#include "metal_mac.h"

#if CABAL_METAL4
#import <AppKit/AppKit.h>
#import <Foundation/Foundation.h>
#import <GameController/GameController.h>
#import <Metal/Metal.h>
#import <QuartzCore/CAMetalLayer.h>
#include <os/lock.h>
#include <time.h>

enum { MAX_EVENTS = 512, MAX_SHOWN = 64, MAX_SIDE = 8192 };

typedef struct {
    float kind, code, x, y;
} Event;

@interface CabalWindowDelegate : NSObject <NSWindowDelegate>
@end

static NSWindow *window;
// Without a window it belongs to nothing on the display: frames go to it as they would to a window.
static CAMetalLayer *layer;
static CabalWindowDelegate *windowDelegate;
static id<NSObject> awake;
static BOOL inBackground, grabbed;
static CFTimeInterval leastSeconds;

static Event events[MAX_EVENTS];
static size_t eventCount;
// Where the pointer was when it was told last.
static NSPoint pointer;

// The picture taken for the next frame, until that frame is sent.
static id<CAMetalDrawable> held;

// When pictures appeared: frame and time, written by the system's own thread.
static os_unfair_lock shownLock = OS_UNFAIR_LOCK_INIT;
static uint64_t shown[2 * MAX_SHOWN];
static size_t shownCount;

static void pushEvent(uint32_t kind, uint32_t code, double x, double y) {
    // Movements in a row become one, so a fast mouse can't push out a key.
    if (eventCount > 0 && (kind == CABAL_METAL_MOUSE_MOVE || kind == CABAL_METAL_SCROLL) && events[eventCount - 1].kind == (float)kind) {
        events[eventCount - 1].x += (float)x;
        events[eventCount - 1].y += (float)y;
        return;
    }
    if (eventCount < MAX_EVENTS) events[eventCount++] = (Event){ (float)kind, (float)code, (float)x, (float)y };
}

// Tells where a point of the window is in the picture, if that is news.
static void pushPointer(NSPoint inWindow) {
    if (grabbed || inBackground || NSEqualPoints(inWindow, pointer)) return;
    NSRect picture = window.contentView.frame;
    if (picture.size.width < 1 || picture.size.height < 1) return;
    pointer = inWindow;
    pushEvent(CABAL_METAL_POINTER, 0, (inWindow.x - picture.origin.x) / picture.size.width, 1 - (inWindow.y - picture.origin.y) / picture.size.height);
}

static void grab(BOOL on) {
    if (on == grabbed) return;
    grabbed = on;
    CGAssociateMouseAndMouseCursorPosition(!on);
    if (on) [NSCursor hide];
    else [NSCursor unhide];
}

@implementation CabalWindowDelegate
- (BOOL)windowShouldClose:(NSWindow *)sender {
    pushEvent(CABAL_METAL_CLOSED, 0, 0, 0);
    return NO; // the program closes it
}
- (void)windowDidResignKey:(NSNotification *)note {
    grab(NO);
    pushEvent(CABAL_METAL_BLUR, 0, 0, 0);
}
- (void)quit:(id)sender {
    pushEvent(CABAL_METAL_CLOSED, 0, 0, 0);
}
@end

static uint64_t makeLayer(uint32_t flags) {
    id<MTLDevice> device = cabal_metal_opened();
    if (!device) return cabal_metal_failed(@"no GPU is open; open it before the window");
    if (layer) return cabal_metal_failed(@"a window is already open; close it first");
    layer = [CAMetalLayer layer];
    layer.device = device;
    layer.pixelFormat = MTLPixelFormatBGRA8Unorm;
    layer.framebufferOnly = YES;
    layer.maximumDrawableCount = 3;
    layer.displaySyncEnabled = (flags & CABAL_METAL_NO_SYNC) == 0;
    CGColorSpaceRef srgb = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    layer.colorspace = srgb;
    CGColorSpaceRelease(srgb);
    cabal_metal_use_layer(layer, YES);
    leastSeconds = 0;
    eventCount = 0;
    os_unfair_lock_lock(&shownLock);
    shownCount = 0;
    os_unfair_lock_unlock(&shownLock);
    return 0;
}

static BOOL sizeIsFine(uint32_t width, uint32_t height) {
    return width >= 64 && height >= 64 && width <= MAX_SIDE && height <= MAX_SIDE;
}

uint64_t cabal_metal_screen_open(uint32_t width, uint32_t height, uint32_t flags) {
    @autoreleasepool {
        if (!sizeIsFine(width, height)) return cabal_metal_failed(@"a picture for the window must be 64 to 8192 pixels wide and high");
        if (window) return cabal_metal_failed(@"a window is already open; close it first");
        if (!layer && makeLayer(flags)) return 1;
        layer.drawableSize = CGSizeMake(width, height);
        return 0;
    }
}

static void makeMenu(NSApplication *app) {
    NSMenu *bar = [NSMenu new];
    NSMenuItem *first = [NSMenuItem new];
    [bar addItem:first];
    NSMenu *menu = [NSMenu new];
    NSMenuItem *quit = [[NSMenuItem alloc] initWithTitle:@"Quit" action:@selector(quit:) keyEquivalent:@"q"];
    quit.target = windowDelegate;
    [menu addItem:quit];
    first.submenu = menu;
    app.mainMenu = bar;
}

uint64_t cabal_metal_window_open(uint32_t width, uint32_t height, const uint8_t *title, size_t title_len, uint32_t flags) {
    @autoreleasepool {
        if (![NSThread isMainThread]) return cabal_metal_failed(@"a window can only open on the program's first thread");
        if (!sizeIsFine(width, height)) return cabal_metal_failed(@"a window must be 64 to 8192 pixels wide and high");
        inBackground = (flags & CABAL_METAL_BACKGROUND) != 0;
        NSApplication *app = [NSApplication sharedApplication];
        [app setActivationPolicy:inBackground ? NSApplicationActivationPolicyAccessory : NSApplicationActivationPolicyRegular];
        NSScreen *screen = [NSScreen mainScreen];
        if (!screen) return cabal_metal_cannot(@"this Mac has no display that a window could open on; log in at the display");
        if (makeLayer(flags)) return 1;
        windowDelegate = [CabalWindowDelegate new];
        makeMenu(app);
        [app finishLaunching];

        // The size is in pixels, a window counts in points. One that is larger than the display gets as large as that allows.
        CGFloat scale = screen.backingScaleFactor;
        NSWindowStyleMask style = NSWindowStyleMaskTitled | NSWindowStyleMaskClosable | NSWindowStyleMaskMiniaturizable | NSWindowStyleMaskResizable;
        NSSize room = [NSWindow contentRectForFrameRect:screen.visibleFrame styleMask:style].size;
        NSRect content = NSMakeRect(0, 0, MIN(width / scale, room.width), MIN(height / scale, room.height));
        window = [[NSWindow alloc] initWithContentRect:content styleMask:style backing:NSBackingStoreBuffered defer:NO];
        if (!window) {
            cabal_metal_window_close();
            return cabal_metal_failed(@"the system refused to open a window");
        }
        window.releasedWhenClosed = NO;
        window.title = [[NSString alloc] initWithBytes:title length:title_len encoding:NSUTF8StringEncoding] ?: @"Cabal";
        window.contentMinSize = NSMakeSize(160, 120);
        pointer = NSMakePoint(-1e6, -1e6);
        window.delegate = windowDelegate;
        window.acceptsMouseMovedEvents = YES;
        window.tabbingMode = NSWindowTabbingModeDisallowed;
        layer.contentsScale = window.backingScaleFactor;
        window.contentView.layer = layer;
        window.contentView.wantsLayer = YES;
        [window center];
        // The game goes on at its pace while the window is hidden.
        awake = [[NSProcessInfo processInfo] beginActivityWithOptions:NSActivityUserInitiatedAllowingIdleSystemSleep | NSActivityLatencyCritical reason:@"a game is running"];
        if (inBackground) {
            window.ignoresMouseEvents = YES;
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
        grab(NO);
        held = nil;
        if (window) {
            window.delegate = nil;
            [window orderOut:nil];
            [window close];
            window = nil;
        }
        if (awake) [[NSProcessInfo processInfo] endActivity:awake];
        awake = nil;
        if (layer) cabal_metal_use_layer(layer, NO);
        layer = nil;
        windowDelegate = nil;
        eventCount = 0;
    }
}

void cabal_metal_window_title(const uint8_t *title, size_t title_len) {
    @autoreleasepool {
        NSString *text = [[NSString alloc] initWithBytes:title length:title_len encoding:NSUTF8StringEncoding];
        if (window && text) window.title = text;
    }
}

void cabal_metal_window_grab(uint32_t on) {
    // Only for a window that the person is using.
    grab(on != 0 && window != nil && !inBackground && window.isKeyWindow);
}

// Shift, control and option come as changes of flags. The masks tell the left key from the right one.
static void pushModifier(NSEvent *event) {
    static const struct {
        uint16_t key;
        uint32_t mask;
    } KEYS[] = { { 56, 0x2 }, { 60, 0x4 }, { 59, 0x1 }, { 62, 0x2000 }, { 58, 0x20 }, { 61, 0x40 } };
    // While command is down the system doesn't tell when a key goes up, so all of them do now.
    if (event.modifierFlags & NSEventModifierFlagCommand) pushEvent(CABAL_METAL_BLUR, 0, 0, 0);
    for (size_t i = 0; i < sizeof(KEYS) / sizeof(KEYS[0]); i++) {
        if (KEYS[i].key != event.keyCode) continue;
        pushEvent(event.modifierFlags & KEYS[i].mask ? CABAL_METAL_KEY_DOWN : CABAL_METAL_KEY_UP, event.keyCode, 0, 0);
    }
}

static BOOL inPicture(NSEvent *event) {
    return event.window == window && NSPointInRect(event.locationInWindow, window.contentView.frame);
}

uint64_t cabal_metal_window_poll(float *out, size_t out_len) {
    @autoreleasepool {
        while (window) {
            NSEvent *event = [NSApp nextEventMatchingMask:NSEventMaskAny untilDate:nil inMode:NSDefaultRunLoopMode dequeue:YES];
            if (!event) break;
            switch (event.type) {
            case NSEventTypeKeyDown:
                if (event.modifierFlags & NSEventModifierFlagCommand) break;
                if (!event.isARepeat) pushEvent(CABAL_METAL_KEY_DOWN, event.keyCode, 0, 0);
                continue; // sent on, it would only beep
            case NSEventTypeKeyUp: pushEvent(CABAL_METAL_KEY_UP, event.keyCode, 0, 0); break;
            case NSEventTypeFlagsChanged: pushModifier(event); break;
            case NSEventTypeMouseMoved:
            case NSEventTypeLeftMouseDragged:
            case NSEventTypeRightMouseDragged:
            case NSEventTypeOtherMouseDragged: pushEvent(CABAL_METAL_MOUSE_MOVE, 0, event.deltaX, event.deltaY); break;
            case NSEventTypeLeftMouseDown:
            case NSEventTypeRightMouseDown:
            case NSEventTypeOtherMouseDown:
                if (inPicture(event)) {
                    pushPointer(event.locationInWindow);
                    pushEvent(CABAL_METAL_MOUSE_DOWN, (uint32_t)event.buttonNumber, 0, 0);
                }
                break;
            case NSEventTypeLeftMouseUp:
            case NSEventTypeRightMouseUp:
            case NSEventTypeOtherMouseUp:
                if (event.window == window) pushPointer(event.locationInWindow);
                pushEvent(CABAL_METAL_MOUSE_UP, (uint32_t)event.buttonNumber, 0, 0);
                break;
            case NSEventTypeScrollWheel:
                // A trackpad counts in points, a wheel in lines of about ten.
                pushEvent(CABAL_METAL_SCROLL, 0, 0, event.hasPreciseScrollingDeltas ? event.scrollingDeltaY / 10 : event.scrollingDeltaY);
                break;
            default: break;
            }
            [NSApp sendEvent:event];
        }
        if (window) pushPointer(window.mouseLocationOutsideOfEventStream);
        size_t n = MIN(eventCount, out_len / 4);
        memcpy(out, events, n * sizeof(Event));
        memmove(events, events + n, (eventCount - n) * sizeof(Event));
        eventCount -= n;
        return n * 4;
    }
}

uint64_t cabal_metal_pad(float *out, size_t out_len) {
    @autoreleasepool {
        if (!window || inBackground) return 0;
        GCExtendedGamepad *p = GCController.current.extendedGamepad;
        if (!p) return 0;
        const float all[CABAL_METAL_PAD_VALUES] = {
            p.leftThumbstick.xAxis.value, p.leftThumbstick.yAxis.value, p.rightThumbstick.xAxis.value, p.rightThumbstick.yAxis.value,
            p.leftTrigger.value, p.rightTrigger.value,
            p.buttonA.value, p.buttonB.value, p.buttonX.value, p.buttonY.value, p.leftShoulder.value, p.rightShoulder.value,
            p.dpad.up.value, p.dpad.down.value, p.dpad.left.value, p.dpad.right.value,
        };
        size_t n = MIN(out_len, (size_t)CABAL_METAL_PAD_VALUES);
        memcpy(out, all, n * sizeof(float));
        return n;
    }
}

uint64_t cabal_metal_screen_next(void) {
    @autoreleasepool {
        if (!layer) return 0;
        if (window) {
            // The system doesn't take pictures for a window that nobody can see, and waiting for it costs a second.
            if (!inBackground && !(window.occlusionState & NSWindowOcclusionStateVisible)) {
                held = nil;
                return 0;
            }
            // The display may have changed, and with it the pixels per point.
            CGFloat scale = window.backingScaleFactor;
            if (layer.contentsScale != scale) layer.contentsScale = scale;
            NSSize s = [window.contentView convertSizeToBacking:window.contentView.bounds.size];
            CGSize want = CGSizeMake(MIN(MAX(round(s.width), 1), MAX_SIDE), MIN(MAX(round(s.height), 1), MAX_SIDE));
            if (!CGSizeEqualToSize(layer.drawableSize, want)) layer.drawableSize = want;
        }
        CGSize size = layer.drawableSize;
        if (held && (held.texture.width != (NSUInteger)size.width || held.texture.height != (NSUInteger)size.height)) held = nil;
        // Waits until the display lets go of an older picture, for a second at most.
        if (!held) held = [layer nextDrawable];
        if (!held) return 0;
        return (uint64_t)held.texture.width << 32 | (uint64_t)held.texture.height;
    }
}

id<CAMetalDrawable> cabal_metal_drawable(void) { return held; }

void cabal_metal_present(uint64_t frame) {
    id<CAMetalDrawable> d = held;
    held = nil;
    [d addPresentedHandler:^(id<MTLDrawable> done) {
      uint64_t at = (uint64_t)(done.presentedTime * 1e9);
      os_unfair_lock_lock(&shownLock);
      if (shownCount == MAX_SHOWN) {
          memmove(shown, shown + 2, (MAX_SHOWN - 1) * 2 * sizeof(uint64_t));
          shownCount--;
      }
      shown[2 * shownCount] = frame;
      shown[2 * shownCount + 1] = at;
      shownCount++;
      os_unfair_lock_unlock(&shownLock);
    }];
    if (leastSeconds > 0) [d presentAfterMinimumDuration:leastSeconds];
    else [d present];
}

uint64_t cabal_metal_screen_shown(uint64_t *out, size_t out_len) {
    os_unfair_lock_lock(&shownLock);
    size_t n = MIN(shownCount, out_len / 2);
    memcpy(out, shown, n * 2 * sizeof(uint64_t));
    memmove(shown, shown + 2 * n, (shownCount - n) * 2 * sizeof(uint64_t));
    shownCount -= n;
    os_unfair_lock_unlock(&shownLock);
    return n * 2;
}

void cabal_metal_screen_hold(uint32_t least_us) { leastSeconds = MIN(least_us, 1000000) / 1e6; }

uint64_t cabal_metal_screen_rate(void) {
    @autoreleasepool {
        return window.screen ? (uint64_t)window.screen.maximumFramesPerSecond : 0;
    }
}

uint64_t cabal_metal_now_ns(void) { return clock_gettime_nsec_np(CLOCK_UPTIME_RAW); }

void cabal_metal_sleep_us(uint32_t us) { [NSThread sleepForTimeInterval:MIN(us, 1000000) / 1e6]; }
#endif
