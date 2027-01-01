// Runs checked frames (`cabal_render.FrameList`) with Metal 4. `src/frame_words.blood` writes the words
// that are read here, in the same order: change both or neither.
//
// One frame at a time: `cabal_metal_gpu_run` hands it over and waits, with a time limit. What a frame
// may contain is decided in Blood, before this file sees it. The checks here are a second line: they
// keep a mistake in either file from reaching the GPU, and say "word stream" when they find one.
#include "cabal_metal.h"
#include "metal_mac.h"
#include "turn.h"

#if CABAL_METAL4
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <errno.h>
#include <limits.h>
#include <string.h>
#include <unistd.h>

// `cabal_metal_gpu_open` asks for macOS 26 before anything else here can run.
#pragma clang diagnostic ignored "-Wunguarded-availability-new"

enum {
    MAGIC = 0xCAB40001u,
    NOTHING = 0xFFFFFFFFu,
    // The limits of `cabal_render/src/frame_list.blood`, which `driver_tests.blood` compares.
    SLOTS = 31,
    MAX_PASSES = 256,
    MAX_RESOURCES = 1024,
    MAX_PIPELINES = 128,
    MAX_COLORS = 4,
    MAX_WORK = 16384,
    // Frames on their way at the same time, at most.
    FRAMES = 3,
    // The memory for what only the GPU writes grows in steps of this many bytes, so that a frame which needs a
    // little more than the one before it finds room.
    SCRATCH_STEP = 16 << 20,
    // The window's pictures: `Bgra8` in FORMATS.
    SCREEN_FORMAT = 1,
    // A frame that takes longer has gone wrong. The system itself ends one after a few seconds.
    LIMIT_SECONDS = 5,
    // How long to wait until another program of this engine has closed the GPU.
    TURN_SECONDS = 8,
};

enum { STAGE_VERTEX = 1, STAGE_FRAGMENT = 2, STAGE_COMPUTE = 4, STAGE_COPY = 8 };
enum { PASS_DRAW = 0, PASS_COMPUTE = 1, PASS_COPY = 2 };

// ---------------------------------------------------------------------------------------------- state

typedef struct {
    uint32_t format, width, height, layers, mips, samples;
} Shape;

@interface CabalResource : NSObject {
  @public
    uint64_t key;
    BOOL isTexture;
    uint64_t bytes, from;
    Shape shape;
    uint32_t block;
    BOOL tileOnly, used, isScreen;
    // A buffer of one frame that lies in `CabalGpu.scratch` instead of the frame's arena.
    BOOL inScratch;
    NSString *name;
    id<MTLBuffer> buffer;
    id<MTLTexture> texture;
}
@end
@implementation CabalResource
@end

@interface CabalPipeline : NSObject {
  @public
    id<MTLRenderPipelineState> render;
    id<MTLComputePipelineState> compute;
    MTLSize group;
    BOOL clampDepth;
}
@end
@implementation CabalPipeline
@end

// What the GPU says about a frame when it is done. The frame's handler holds it, so a late answer
// after the time limit still has a place to go.
@interface CabalAnswer : NSObject {
  @public
    dispatch_semaphore_t arrived;
    NSError *error;
    double seconds;
}
@end
@implementation CabalAnswer
@end

// One of the frames that can be on their way at the same time. It has for itself what the processor
// writes, so that the next one can be prepared while the GPU still reads this one.
@interface CabalFrame : NSObject {
  @public
    id<MTL4CommandAllocator> allocator;
    id<MTL4CommandBuffer> commands;
    id<MTL4CounterHeap> stamps;
    // What the processor writes and reads: the staging words, and behind them the answers.
    id<MTLBuffer> arena;
    uint64_t arenaUsed;
    // Everything the frame uses. The GPU doesn't keep it alive, so this does until the frame is done.
    NSArray<CabalResource *> *all;
    CabalAnswer *answer;
    // Uploads and passes.
    uint32_t steps;
    // GPU time, the clock when the frame was handed over, and begin and end of each step.
    uint64_t times[2 * (MAX_PASSES + 1) + 2];
    size_t timeCount;
}
@end
@implementation CabalFrame
@end

// Memory that nothing new uses, but that frame number `until` or an earlier one may still read.
@interface CabalRetired : NSObject {
  @public
    id<MTLAllocation> memory;
    uint64_t until;
}
@end
@implementation CabalRetired
@end

@interface CabalGpu : NSObject {
  @public
    id<MTLDevice> device;
    id<MTL4CommandQueue> queue;
    id<MTL4ArgumentTable> table;
    // Frames sent and frames finished so far. Number n, counted from 0, uses `frames[n % FRAMES]`. Each
    // waits on the GPU for the one before it, so they can share everything that only the GPU writes.
    NSArray<CabalFrame *> *frames;
    uint64_t sent, done;
    // The one being written, and the one that finished last, whose answers can be read.
    CabalFrame *now, *last;
    NSMutableArray<CabalRetired *> *retired;
    id<MTL4Compiler> compiler;
    id<MTLResidencySet> residents;
    id<MTLLibrary> library;
    id<MTLDepthStencilState> depthRules[4];
    NSMutableDictionary<NSNumber *, CabalResource *> *kept;
    NSMutableDictionary<NSNumber *, CabalPipeline *> *pipelines;
    // Memory for textures of one frame, by block, and the textures made in it so far.
    NSMutableArray<id<MTLHeap>> *blocks;
    NSMutableArray<CabalResource *> *textures;
    // Memory for the buffers of one frame that only the GPU uses.
    id<MTLBuffer> scratch;
    // Which slots of `table` the pass before filled.
    uint32_t boundBuffers, boundTextures;
    // Why nothing more can be drawn, once a frame went wrong.
    NSString *lost;
}
@end
@implementation CabalGpu
@end

static CabalGpu *gpu;
static BOOL stuck; // a frame never came back: this process doesn't touch the GPU again
static NSString *lastError = @"";

static uint64_t failWith(NSString *text) {
    lastError = text;
    return 1;
}

// This computer never can: 2 instead of 1, so that a program may go on without pictures.
static uint64_t cannotHere(NSString *text) {
    lastError = text;
    return 2;
}

static NSString *orUnknown(NSError *e) {
    return e.localizedDescription ?: @"no reason given";
}

static uint64_t putText(NSString *text, uint8_t *out, size_t out_len) {
    NSData *d = [text dataUsingEncoding:NSUTF8StringEncoding];
    size_t n = MIN((size_t)d.length, out_len);
    if (n > 0) memcpy(out, d.bytes, n);
    return n;
}

id<MTLDevice> cabal_metal_opened(void) { return gpu ? gpu->device : nil; }

void cabal_metal_use_layer(CAMetalLayer *layer, BOOL use) {
    if (!gpu) return;
    if (use) [gpu->queue addResidencySet:layer.residencySet];
    else [gpu->queue removeResidencySet:layer.residencySet];
}

uint64_t cabal_metal_failed(NSString *why) { return failWith(why); }
uint64_t cabal_metal_cannot(NSString *why) { return cannotHere(why); }

uint64_t cabal_metal_gpu_error(uint8_t *out, size_t out_len) {
    return putText(lastError, out, out_len);
}

uint64_t cabal_metal_gpu_name(uint8_t *out, size_t out_len) {
    return gpu ? putText(gpu->device.name, out, out_len) : 0;
}

// One program at a time has the GPU, see `turn.c`.
static int turn = -1;
static uint64_t waited = 0;

uint64_t cabal_metal_gpu_waited_ns(void) { return waited; }

static uint64_t takeTurn(void) {
    char path[PATH_MAX];
    size_t n = confstr(_CS_DARWIN_USER_TEMP_DIR, path, sizeof path);
    if (n == 0 || n > sizeof path || strlcat(path, "cabal-gpu.lock", sizeof path) >= sizeof path) return failWith(@"the system names no folder for temporary files, where the lock for the GPU belongs");
    turn = cabal_turn_take(path, TURN_SECONDS, &waited);
    if (turn >= 0) return 0;
    if (errno == EWOULDBLOCK || errno == EINTR) return failWith([NSString stringWithFormat:@"another Cabal program has had the GPU for %d seconds; wait until it has ended (it holds %s)", TURN_SECONDS, path]);
    return failWith([NSString stringWithFormat:@"the lock for the GPU, %s, can't be taken: %s", path, strerror(errno)]);
}

static void endTurn(void) {
    if (turn >= 0) close(turn);
    turn = -1;
}

static uint64_t finishFrame(CabalGpu *g);

void cabal_metal_gpu_close(void) {
    // Nothing that the GPU still reads may be freed.
    while (gpu && !stuck && gpu->done < gpu->sent) finishFrame(gpu);
    gpu = nil;
    // A frame that never came back may still be running: then nobody gets a turn before this program ends.
    if (!stuck) endTurn();
}

static uint64_t openGpu(const uint8_t *source, size_t source_len) {
    @autoreleasepool {
        CabalGpu *g = [CabalGpu new];
        g->device = MTLCreateSystemDefaultDevice();
        if (!g->device) return cannotHere(@"this Mac has no GPU that Metal can use; use the software renderer");
        if (![g->device supportsFamily:MTLGPUFamilyMetal4]) {
            return cannotHere([NSString stringWithFormat:@"%@ doesn't support Metal 4; GPU pictures need a Mac with an M1 chip or newer. Use the software renderer", g->device.name]);
        }
        NSError *error = nil;
        MTL4CommandQueueDescriptor *q = [MTL4CommandQueueDescriptor new];
        q.label = @"Cabal";
        // No `feedbackQueue`: macOS 27.3 releases one it was given without having retained it, and the
        // program ends in a trap when the command queue goes. Metal's own queue does the same work.
        g->queue = [g->device newMTL4CommandQueueWithDescriptor:q error:&error];
        if (!g->queue) return failWith([NSString stringWithFormat:@"Metal refused a command queue: %@", orUnknown(error)]);

        MTL4ArgumentTableDescriptor *t = [MTL4ArgumentTableDescriptor new];
        t.maxBufferBindCount = SLOTS;
        t.maxTextureBindCount = SLOTS;
        t.initializeBindings = YES;
        g->table = [g->device newArgumentTableWithDescriptor:t error:&error];
        if (!g->table) return failWith([NSString stringWithFormat:@"Metal refused an argument table: %@", orUnknown(error)]);

        MTL4CounterHeapDescriptor *c = [MTL4CounterHeapDescriptor new];
        c.type = MTL4CounterHeapTypeTimestamp;
        c.count = 2 * (MAX_PASSES + 1);
        NSMutableArray<CabalFrame *> *frames = [NSMutableArray new];
        for (uint32_t i = 0; i < FRAMES; i++) {
            CabalFrame *f = [CabalFrame new];
            f->allocator = [g->device newCommandAllocator];
            f->commands = [g->device newCommandBuffer];
            f->stamps = [g->device newCounterHeapWithDescriptor:c error:&error];
            if (!f->allocator || !f->commands || !f->stamps) return failWith([NSString stringWithFormat:@"Metal refused what a frame needs: %@", orUnknown(error)]);
            [frames addObject:f];
        }
        g->frames = frames;
        g->retired = [NSMutableArray new];

        MTLResidencySetDescriptor *r = [MTLResidencySetDescriptor new];
        r.initialCapacity = 64;
        g->residents = [g->device newResidencySetWithDescriptor:r error:&error];
        if (!g->residents) return failWith([NSString stringWithFormat:@"Metal refused a residency set: %@", orUnknown(error)]);
        [g->queue addResidencySet:g->residents];

        g->compiler = [g->device newCompilerWithDescriptor:[MTL4CompilerDescriptor new] error:&error];
        if (!g->compiler) return failWith([NSString stringWithFormat:@"Metal refused a compiler: %@", orUnknown(error)]);
        MTL4LibraryDescriptor *l = [MTL4LibraryDescriptor new];
        l.name = @"cabal";
        l.source = [[NSString alloc] initWithBytes:source length:source_len encoding:NSUTF8StringEncoding];
        l.options = [MTLCompileOptions new];
        l.options.languageVersion = MTLLanguageVersion3_2;
        if (!l.source) return failWith(@"the shader text isn't UTF-8");
        g->library = [g->compiler newLibraryWithDescriptor:l error:&error];
        if (!g->library) return failWith([NSString stringWithFormat:@"the shaders don't compile: %@", orUnknown(error)]);

        // As `DepthRule`: ignore, nearer, background, in front. Depth is reversed, so nearer is greater.
        for (int i = 0; i < 4; i++) {
            MTLDepthStencilDescriptor *d = [MTLDepthStencilDescriptor new];
            d.depthCompareFunction = i == 0 ? MTLCompareFunctionAlways : i == 2 ? MTLCompareFunctionGreaterEqual : MTLCompareFunctionGreater;
            d.depthWriteEnabled = i == 1;
            g->depthRules[i] = [g->device newDepthStencilStateWithDescriptor:d];
        }
        g->kept = [NSMutableDictionary new];
        g->pipelines = [NSMutableDictionary new];
        g->blocks = [NSMutableArray new];
        g->textures = [NSMutableArray new];
        gpu = g;
        return 0;
    }
}

uint64_t cabal_metal_gpu_open(const uint8_t *source, size_t source_len) {
    if (stuck) return failWith(@"the GPU stopped answering earlier in this program, so it isn't used again; end the program and look at the system's GPU reports");
    if (gpu) return failWith(@"the GPU is already open in this program; close it first");
    if (@available(macOS 26.0, *)) {
    } else {
        return cannotHere(@"GPU pictures need macOS 26 or newer; update the system or use the software renderer");
    }
    if (takeTurn()) return 1;
    uint64_t failed = openGpu(source, source_len);
    if (failed) endTurn();
    return failed;
}

// --------------------------------------------------------------------------------------------- reading

typedef struct {
    const uint32_t *at, *end;
    BOOL bad;
} Words;

static uint32_t next(Words *w) {
    if (w->at >= w->end) {
        w->bad = YES;
        return 0;
    }
    return *w->at++;
}

// A number that must stay below `limit`.
static uint32_t nextBelow(Words *w, uint32_t limit) {
    uint32_t n = next(w);
    if (n >= limit) {
        w->bad = YES;
        return 0;
    }
    return n;
}

static uint64_t nextLong(Words *w) {
    uint64_t low = next(w);
    return low | (uint64_t)next(w) << 32;
}

static float nextFloat(Words *w) {
    uint32_t bits = next(w);
    float f;
    memcpy(&f, &bits, 4);
    return f;
}

static NSString *nextText(Words *w) {
    uint32_t bytes = nextBelow(w, 4096);
    uint32_t words = (bytes + 3) / 4;
    if (w->bad || (size_t)(w->end - w->at) < words) {
        w->bad = YES;
        return @"";
    }
    NSString *s = [[NSString alloc] initWithBytes:w->at length:bytes encoding:NSUTF8StringEncoding];
    w->at += words;
    return s ?: @"";
}

static uint64_t badWords(NSString *where) {
    return failWith([NSString stringWithFormat:@"the word stream of the frame is broken at %@; frame_words.blood and metal4_mac.m disagree", where]);
}

// ------------------------------------------------------------------------------------------- resources

static const MTLPixelFormat FORMATS[8] = {
    MTLPixelFormatRGBA8Unorm, MTLPixelFormatBGRA8Unorm, MTLPixelFormatRGBA16Float, MTLPixelFormatRGBA16Unorm,
    MTLPixelFormatRG16Unorm,  MTLPixelFormatR32Uint,    MTLPixelFormatR32Float,    MTLPixelFormatDepth32Float,
};
static const uint32_t TEXEL_BYTES[8] = { 4, 4, 8, 8, 4, 4, 4, 4 };

// A texture is an array of layers in every shader, also when it has only one.
static MTLTextureDescriptor *describe(Shape s, BOOL tileOnly) {
    MTLTextureDescriptor *d = [MTLTextureDescriptor new];
    d.textureType = s.samples > 1 ? MTLTextureType2DMultisample : MTLTextureType2DArray;
    d.pixelFormat = FORMATS[s.format];
    d.width = s.width;
    d.height = s.height;
    d.mipmapLevelCount = s.mips;
    d.sampleCount = s.samples;
    if (s.samples <= 1) d.arrayLength = s.layers;
    d.storageMode = tileOnly ? MTLStorageModeMemoryless : MTLStorageModePrivate;
    d.hazardTrackingMode = MTLHazardTrackingModeUntracked;
    d.usage = MTLTextureUsageRenderTarget | (tileOnly ? 0 : MTLTextureUsageShaderRead);
    return d;
}

static BOOL sameShape(Shape a, Shape b) {
    return memcmp(&a, &b, sizeof a) == 0;
}

static uint64_t noMemory(CabalResource *r, uint64_t bytes) {
    return failWith([NSString stringWithFormat:@"the GPU has no room for \"%@\" (%llu MB); draw a smaller picture or a smaller scene", r->name, (unsigned long long)(bytes >> 20)]);
}

// Something that stays: made when its number is seen for the first time.
static uint64_t keep(CabalGpu *g, CabalResource *r, NSMutableArray<NSNumber *> *made) {
    CabalResource *old = g->kept[@(r->key)];
    if (old) {
        BOOL same = old->isTexture == r->isTexture && (r->isTexture ? sameShape(old->shape, r->shape) : old->bytes == r->bytes);
        if (!same) return failWith([NSString stringWithFormat:@"\"%@\" has the number %llu of a \"%@\" of another size; give a changed thing a new number", r->name, (unsigned long long)r->key, old->name]);
        r->buffer = old->buffer;
        r->texture = old->texture;
        return 0;
    }
    if (r->isTexture) {
        r->texture = [g->device newTextureWithDescriptor:describe(r->shape, NO)];
        r->texture.label = r->name;
    } else {
        r->buffer = [g->device newBufferWithLength:r->bytes options:MTLResourceStorageModePrivate | MTLResourceHazardTrackingModeUntracked];
        r->buffer.label = r->name;
    }
    if (!r->texture && !r->buffer) return noMemory(r, r->bytes);
    g->kept[@(r->key)] = r;
    [made addObject:@(r->key)];
    [g->residents addAllocation:r->isTexture ? (id<MTLAllocation>)r->texture : (id<MTLAllocation>)r->buffer];
    return 0;
}

// Lets go of memory as soon as no frame on its way can read it any more.
static void retire(CabalGpu *g, id<MTLAllocation> memory) {
    if (g->done == g->sent) {
        [g->residents removeAllocation:memory];
        return;
    }
    CabalRetired *r = [CabalRetired new];
    r->memory = memory;
    r->until = g->sent;
    [g->retired addObject:r];
}

static void forget(CabalGpu *g, NSNumber *key) {
    CabalResource *r = g->kept[key];
    if (!r) return;
    retire(g, r->isTexture ? (id<MTLAllocation>)r->texture : (id<MTLAllocation>)r->buffer);
    [g->kept removeObjectForKey:key];
}

// The textures of this frame. Those of the frame before are taken again when they fit; the rest goes.
static uint64_t placeTextures(CabalGpu *g, NSArray<CabalResource *> *all, uint32_t blockCount) {
    NSMutableArray<NSNumber *> *need = [NSMutableArray new];
    for (uint32_t b = 0; b < blockCount; b++) [need addObject:@0];
    for (CabalResource *r in all) {
        if (!r->isTexture || r->isScreen || r->key != 0 || r->block == NOTHING) continue;
        MTLSizeAndAlign s = [g->device heapTextureSizeAndAlignWithDescriptor:describe(r->shape, NO)];
        if (s.size > need[r->block].unsignedLongLongValue) need[r->block] = @(s.size);
    }
    for (CabalResource *t in g->textures) t->used = NO;
    for (uint32_t b = 0; b < MAX(blockCount, (uint32_t)g->blocks.count); b++) {
        uint64_t size = b < blockCount ? need[b].unsignedLongLongValue : 0;
        BOOL have = b < g->blocks.count;
        if (have && size > 0 && g->blocks[b].size >= size && g->blocks[b].size / 2 <= size) continue;
        NSIndexSet *stale = [g->textures indexesOfObjectsPassingTest:^BOOL(CabalResource *t, __unused NSUInteger i, __unused BOOL *stop) {
          return t->block == b;
        }];
        [g->textures removeObjectsAtIndexes:stale];
        if (have) retire(g, g->blocks[b]);
        if (size == 0) continue;
        MTLHeapDescriptor *d = [MTLHeapDescriptor new];
        d.type = MTLHeapTypePlacement;
        d.storageMode = MTLStorageModePrivate;
        d.hazardTrackingMode = MTLHazardTrackingModeUntracked;
        d.size = size;
        id<MTLHeap> heap = [g->device newHeapWithDescriptor:d];
        if (!heap) {
            // What stood here is no longer resident: start over with the next frame.
            [g->textures removeAllObjects];
            for (NSUInteger i = b + 1; i < g->blocks.count; i++) retire(g, g->blocks[i]);
            for (NSUInteger i = 0; i < MIN((NSUInteger)b, g->blocks.count); i++) retire(g, g->blocks[i]);
            [g->blocks removeAllObjects];
            return failWith([NSString stringWithFormat:@"the GPU has no room for the textures of this frame (%llu MB); draw a smaller picture", (unsigned long long)(size >> 20)]);
        }
        heap.label = [NSString stringWithFormat:@"frame block %u", b];
        if (have) g->blocks[b] = heap;
        else [g->blocks addObject:heap];
        [g->residents addAllocation:heap];
    }
    if (g->blocks.count > blockCount) [g->blocks removeObjectsInRange:NSMakeRange(blockCount, g->blocks.count - blockCount)];

    for (CabalResource *r in all) {
        if (!r->isTexture || r->isScreen || r->key != 0 || (r->block == NOTHING && !r->tileOnly)) continue;
        for (CabalResource *t in g->textures) {
            if (t->used || t->block != r->block || t->tileOnly != r->tileOnly || !sameShape(t->shape, r->shape)) continue;
            t->used = YES;
            r->texture = t->texture;
            break;
        }
        if (r->texture) continue;
        MTLTextureDescriptor *d = describe(r->shape, r->tileOnly);
        r->texture = r->tileOnly ? [g->device newTextureWithDescriptor:d] : [g->blocks[r->block] newTextureWithDescriptor:d offset:0];
        if (!r->texture) return noMemory(r, 0);
        r->texture.label = r->name;
        r->used = YES;
        [g->textures addObject:r];
    }
    [g->textures filterUsingPredicate:[NSPredicate predicateWithBlock:^BOOL(CabalResource *t, NSDictionary *_) {
                     return t->used;
                 }]];
    return 0;
}

// Memory for what only the GPU writes. All frames use the same, as they do with the blocks of textures. A
// frame on its way may still need the old one.
static uint64_t placeScratch(CabalGpu *g, uint64_t bytes) {
    uint64_t have = g->scratch.length;
    if (have >= bytes && have / 2 <= MAX(bytes, (uint64_t)SCRATCH_STEP)) return 0;
    uint64_t most = g->device.maxBufferLength, size = MIN((bytes + SCRATCH_STEP - 1) / SCRATCH_STEP * SCRATCH_STEP, most);
    if (g->scratch) retire(g, g->scratch);
    g->scratch = nil;
    if (bytes == 0) return 0;
    if (bytes <= most) g->scratch = [g->device newBufferWithLength:size options:MTLResourceStorageModePrivate | MTLResourceHazardTrackingModeUntracked];
    if (!g->scratch) return failWith([NSString stringWithFormat:@"the GPU has no room for the buffers of this frame (%llu MB); draw a smaller picture or a smaller scene", (unsigned long long)(bytes >> 20)]);
    g->scratch.label = @"scratch";
    [g->residents addAllocation:g->scratch];
    return 0;
}

// The memory of `now`, which no frame on its way uses.
static uint64_t growArena(CabalGpu *g, uint64_t bytes) {
    CabalFrame *f = g->now;
    if (!f->arena || f->arena.length < bytes) {
        uint64_t size = f->arena ? f->arena.length : 1 << 20;
        while (size < bytes) size *= 2;
        size = MIN(size, (uint64_t)g->device.maxBufferLength);
        id<MTLBuffer> b = size < bytes ? nil : [g->device newBufferWithLength:size options:MTLResourceStorageModeShared | MTLResourceHazardTrackingModeUntracked];
        if (!b) return failWith([NSString stringWithFormat:@"the GPU has no room for the buffers of this frame (%llu MB); draw a smaller scene or upload it in parts", (unsigned long long)(bytes >> 20)]);
        b.label = @"frame buffers";
        if (f->arena) [g->residents removeAllocation:f->arena];
        [g->residents addAllocation:b];
        f->arena = b;
    }
    f->arenaUsed = bytes;
    return 0;
}

// ------------------------------------------------------------------------------------------- pipelines

typedef struct {
    uint32_t slot, texture, write, stages, minBytes;
} Slot;

// Whether a shader uses only what its pipeline declares: the planner orders passes by those words.
static BOOL declared(NSArray<id<MTLBinding>> *bindings, uint32_t stage, const Slot *slots, uint32_t count, NSString *function) {
    for (id<MTLBinding> b in bindings) {
        if (!b.used) continue;
        BOOL texture = b.type == MTLBindingTypeTexture;
        if (!texture && b.type != MTLBindingTypeBuffer) {
            failWith([NSString stringWithFormat:@"the shader %@ binds \"%@\", which is neither a buffer nor a texture; declare samplers in the shader itself", function, b.name]);
            return NO;
        }
        const Slot *found = NULL;
        for (uint32_t i = 0; i < count; i++) {
            if (slots[i].slot == b.index && (slots[i].texture != 0) == texture && (slots[i].stages & stage)) found = &slots[i];
        }
        NSString *what = [NSString stringWithFormat:@"%@ %lu (\"%@\")", texture ? @"texture" : @"buffer", (unsigned long)b.index, b.name];
        if (!found) {
            failWith([NSString stringWithFormat:@"the shader %@ uses %@, which its pipeline doesn't declare for this stage", function, what]);
            return NO;
        }
        if (b.access != MTLBindingAccessReadOnly && !found->write) {
            failWith([NSString stringWithFormat:@"the shader %@ may write %@, but its pipeline declares it as read only; declare it as written or make it constant", function, what]);
            return NO;
        }
        if (!texture && ((id<MTLBufferBinding>)b).bufferDataSize > found->minBytes) {
            failWith([NSString stringWithFormat:@"the shader %@ reads at least %lu bytes of %@, but its pipeline declares min_bytes %u", function, (unsigned long)((id<MTLBufferBinding>)b).bufferDataSize, what, found->minBytes]);
            return NO;
        }
    }
    return YES;
}

static MTL4LibraryFunctionDescriptor *function(CabalGpu *g, NSString *name) {
    MTL4LibraryFunctionDescriptor *f = [MTL4LibraryFunctionDescriptor new];
    f.library = g->library;
    f.name = name;
    return f;
}

// Reads one pipeline and makes it if its number is new.
static uint64_t readPipeline(CabalGpu *g, Words *w, NSMutableArray<CabalPipeline *> *out) {
    uint64_t key = nextLong(w);
    uint32_t kind = nextBelow(w, 2), samples = next(w), depth = next(w), clampDepth = next(w), laysOver = nextBelow(w, 3);
    (void)depth;
    uint32_t x = next(w), y = next(w), z = next(w);
    uint32_t colorCount = nextBelow(w, MAX_COLORS + 1), colors[MAX_COLORS];
    for (uint32_t i = 0; i < colorCount; i++) colors[i] = nextBelow(w, 8);
    uint32_t slotCount = nextBelow(w, 2 * SLOTS + 1);
    Slot slots[2 * SLOTS];
    for (uint32_t i = 0; i < slotCount; i++) {
        slots[i].slot = nextBelow(w, SLOTS);
        slots[i].texture = next(w);
        slots[i].write = next(w);
        slots[i].stages = next(w);
        slots[i].minBytes = next(w);
    }
    NSString *name = nextText(w), *main = nextText(w), *fragment = nextText(w);
    if (w->bad) return badWords(@"a pipeline");
    CabalPipeline *p = g->pipelines[@(key)];
    if (p) {
        [out addObject:p];
        return 0;
    }
    for (NSString *f in @[ main, fragment ]) {
        if (f.length > 0 && ![g->library.functionNames containsObject:f]) return failWith([NSString stringWithFormat:@"the pipeline \"%@\" names the shader %@, which the shader text doesn't have", name, f]);
    }
    p = [CabalPipeline new];
    p->clampDepth = clampDepth != 0;
    p->group = MTLSizeMake(x, y, z);
    NSError *error = nil;
    MTL4PipelineOptions *options = [MTL4PipelineOptions new];
    options.shaderReflection = MTL4ShaderReflectionBindingInfo | MTL4ShaderReflectionBufferTypeInfo;
    if (kind == PASS_COMPUTE) {
        MTL4ComputePipelineDescriptor *d = [MTL4ComputePipelineDescriptor new];
        d.label = name;
        d.options = options;
        d.computeFunctionDescriptor = function(g, main);
        d.requiredThreadsPerThreadgroup = p->group;
        p->compute = [g->compiler newComputePipelineStateWithDescriptor:d compilerTaskOptions:nil error:&error];
        if (!p->compute) return failWith([NSString stringWithFormat:@"Metal refused the pipeline \"%@\": %@", name, orUnknown(error)]);
        if (!declared(p->compute.reflection.bindings, STAGE_COMPUTE, slots, slotCount, main)) return 1;
    } else {
        MTL4RenderPipelineDescriptor *d = [MTL4RenderPipelineDescriptor new];
        d.label = name;
        d.options = options;
        d.vertexFunctionDescriptor = function(g, main);
        if (fragment.length > 0) d.fragmentFunctionDescriptor = function(g, fragment);
        d.rasterSampleCount = samples;
        d.inputPrimitiveTopology = MTLPrimitiveTopologyClassTriangle;
        for (uint32_t i = 0; i < colorCount; i++) {
            MTL4RenderPipelineColorAttachmentDescriptor *c = d.colorAttachments[i];
            c.pixelFormat = FORMATS[colors[i]];
            if (!laysOver) continue;
            // The shader has multiplied its color by alpha.
            c.blendingState = MTL4BlendStateEnabled;
            c.sourceRGBBlendFactor = c.sourceAlphaBlendFactor = MTLBlendFactorOne;
            c.destinationRGBBlendFactor = c.destinationAlphaBlendFactor = MTLBlendFactorOneMinusSourceAlpha;
            if (laysOver == 1) continue;
            // The target's alpha says something else and stays.
            c.sourceAlphaBlendFactor = MTLBlendFactorZero;
            c.destinationAlphaBlendFactor = MTLBlendFactorOne;
        }
        p->render = [g->compiler newRenderPipelineStateWithDescriptor:d compilerTaskOptions:nil error:&error];
        if (!p->render) return failWith([NSString stringWithFormat:@"Metal refused the pipeline \"%@\": %@", name, orUnknown(error)]);
        if (!declared(p->render.reflection.vertexBindings, STAGE_VERTEX, slots, slotCount, main)) return 1;
        if (!declared(p->render.reflection.fragmentBindings, STAGE_FRAGMENT, slots, slotCount, fragment)) return 1;
    }
    g->pipelines[@(key)] = p;
    [out addObject:p];
    return 0;
}

// -------------------------------------------------------------------------------------------- encoding

static MTLStages stagesOf(uint32_t s) {
    return (s & STAGE_VERTEX ? MTLStageVertex : 0) | (s & STAGE_FRAGMENT ? MTLStageFragment : 0) | (s & STAGE_COMPUTE ? MTLStageDispatch : 0) |
           (s & STAGE_COPY ? MTLStageBlit : 0);
}

typedef struct {
    uint32_t after, before, newOwner;
} Wait;

static Wait nextWait(Words *w) {
    Wait a;
    a.after = next(w);
    a.before = next(w);
    a.newOwner = next(w);
    return a;
}

static void waitFor(id<MTL4CommandEncoder> e, Wait a) {
    if (a.after == 0 || a.before == 0) return;
    [e barrierAfterQueueStages:stagesOf(a.after)
                  beforeStages:stagesOf(a.before)
             visibilityOptions:MTL4VisibilityOptionDevice | (a.newOwner ? MTL4VisibilityOptionResourceAlias : 0)];
}

// The buffer of a resource and where the resource begins in it.
static id<MTLBuffer> bufferOf(CabalGpu *g, CabalResource *r, uint64_t *from) {
    *from = r->key == 0 ? r->from : 0;
    return r->key != 0 ? r->buffer : r->inScratch ? g->scratch : g->now->arena;
}

typedef struct {
    uint32_t resource, layer, clears, resolve, end;
    float color[4];
} Target;

static Target nextTarget(Words *w, uint32_t resourceCount) {
    Target t;
    t.resource = nextBelow(w, resourceCount);
    t.layer = next(w);
    t.clears = next(w);
    for (int i = 0; i < 4; i++) t.color[i] = nextFloat(w);
    t.resolve = next(w);
    if (t.resolve != NOTHING && t.resolve >= resourceCount) w->bad = YES;
    t.end = nextBelow(w, 3);
    return t;
}

static void aim(MTLRenderPassAttachmentDescriptor *a, Target t, NSArray<CabalResource *> *all) {
    a.texture = all[t.resource]->texture;
    a.slice = t.layer;
    a.loadAction = t.clears ? MTLLoadActionClear : MTLLoadActionLoad;
    a.storeAction = t.end == 0 ? MTLStoreActionStore : t.end == 1 ? MTLStoreActionMultisampleResolve : MTLStoreActionDontCare;
    if (t.end == 1 && t.resolve != NOTHING) a.resolveTexture = all[t.resolve]->texture;
}

// Fills the argument table with what the pass uses, and empties what the pass before left in it.
static uint64_t bind(CabalGpu *g, Words *w, NSArray<CabalResource *> *all) {
    uint32_t buffers = 0, textures = 0, count = nextBelow(w, 2 * SLOTS + 1);
    for (uint32_t i = 0; i < count; i++) {
        uint32_t index = nextBelow(w, (uint32_t)all.count), slot = nextBelow(w, SLOTS);
        uint64_t from = nextLong(w);
        if (w->bad) return badWords(@"a use");
        CabalResource *r = all[index];
        if (r->isTexture) {
            [g->table setTexture:r->texture.gpuResourceID atIndex:slot];
            textures |= 1u << slot;
        } else {
            uint64_t start;
            id<MTLBuffer> b = bufferOf(g, r, &start);
            if (from >= r->bytes) return badWords(@"the start of a use");
            [g->table setAddress:b.gpuAddress + start + from atIndex:slot];
            buffers |= 1u << slot;
        }
    }
    for (uint32_t s = 0; s < SLOTS; s++) {
        if (g->boundBuffers & ~buffers & 1u << s) [g->table setAddress:0 atIndex:s];
        if (g->boundTextures & ~textures & 1u << s) [g->table setTexture:(MTLResourceID){ 0 } atIndex:s];
    }
    g->boundBuffers = buffers;
    g->boundTextures = textures;
    return 0;
}

static uint64_t encodeDraws(CabalGpu *g, Words *w, id<MTL4RenderCommandEncoder> e, NSArray<CabalResource *> *all, NSArray<CabalPipeline *> *pipes) {
    uint32_t count = nextBelow(w, MAX_WORK + 1);
    CabalPipeline *now = nil;
    uint32_t cull = NOTHING, depth = NOTHING;
    [e setFrontFacingWinding:MTLWindingCounterClockwise];
    for (uint32_t i = 0; i < count; i++) {
        uint32_t pipe = nextBelow(w, (uint32_t)pipes.count), newCull = nextBelow(w, 3), newDepth = nextBelow(w, 4), index = next(w);
        uint32_t firstIndex = next(w), number = next(w), baseVertex = next(w), firstInstance = next(w), instances = next(w), indirect = next(w);
        uint64_t indirectFrom = nextLong(w);
        if ((index != NOTHING && index >= all.count) || (indirect != NOTHING && indirect >= all.count)) w->bad = YES;
        if (w->bad || !pipes[pipe]->render) return badWords(@"a draw");
        if (pipes[pipe] != now) {
            now = pipes[pipe];
            [e setRenderPipelineState:now->render];
            [e setDepthClipMode:now->clampDepth ? MTLDepthClipModeClamp : MTLDepthClipModeClip];
        }
        if (newCull != cull) {
            cull = newCull;
            [e setCullMode:cull == 0 ? MTLCullModeNone : cull == 1 ? MTLCullModeBack : MTLCullModeFront];
        }
        if (newDepth != depth) {
            depth = newDepth;
            [e setDepthStencilState:g->depthRules[depth]];
        }
        MTLGPUAddress orders = 0, indices = 0;
        uint64_t indexBytes = 0;
        if (indirect != NOTHING) {
            uint64_t start;
            id<MTLBuffer> b = bufferOf(g, all[indirect], &start);
            if (indirectFrom + 20 > all[indirect]->bytes) return badWords(@"an indirect draw");
            orders = b.gpuAddress + start + indirectFrom;
        }
        if (index != NOTHING) {
            uint64_t start;
            id<MTLBuffer> b = bufferOf(g, all[index], &start);
            uint64_t skipped = indirect == NOTHING ? (uint64_t)firstIndex * 4 : 0;
            if (skipped >= all[index]->bytes) return badWords(@"the indices of a draw");
            indices = b.gpuAddress + start + skipped;
            indexBytes = all[index]->bytes - skipped;
        }
        if (index != NOTHING && indirect != NOTHING) {
            [e drawIndexedPrimitives:MTLPrimitiveTypeTriangle indexType:MTLIndexTypeUInt32 indexBuffer:indices indexBufferLength:indexBytes indirectBuffer:orders];
        } else if (index != NOTHING) {
            [e drawIndexedPrimitives:MTLPrimitiveTypeTriangle
                          indexCount:number
                           indexType:MTLIndexTypeUInt32
                         indexBuffer:indices
                   indexBufferLength:indexBytes
                       instanceCount:instances
                          baseVertex:baseVertex
                        baseInstance:firstInstance];
        } else if (indirect != NOTHING) {
            [e drawPrimitives:MTLPrimitiveTypeTriangle indirectBuffer:orders];
        } else {
            [e drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:baseVertex vertexCount:number instanceCount:instances baseInstance:firstInstance];
        }
    }
    return 0;
}

static uint64_t encodeCopies(CabalGpu *g, Words *w, id<MTL4ComputeCommandEncoder> e, NSArray<CabalResource *> *all) {
    uint32_t count = nextBelow(w, MAX_WORK + 1);
    for (uint32_t i = 0; i < count; i++) {
        uint32_t kind = nextBelow(w, 4), from = nextBelow(w, (uint32_t)all.count);
        uint64_t fromByte = nextLong(w);
        uint32_t layer = next(w), to = nextBelow(w, (uint32_t)all.count);
        uint64_t toByte = nextLong(w), bytes = nextLong(w), a, b;
        if (w->bad) return badWords(@"a copy");
        CabalResource *source = all[from], *target = all[to];
        if (kind == 3) {
            if (!source->texture) return badWords(@"the mipmaps of a buffer");
            [e generateMipmapsForTexture:source->texture];
            continue;
        }
        if (source->isTexture != (kind == 2) || target->isTexture != (kind == 1)) return badWords(@"the kinds of a copy");
        if (kind == 0) {
            id<MTLBuffer> sb = bufferOf(g, source, &a), tb = bufferOf(g, target, &b);
            if (fromByte + bytes > source->bytes || toByte + bytes > target->bytes) return badWords(@"the length of a copy");
            [e copyFromBuffer:sb sourceOffset:a + fromByte toBuffer:tb destinationOffset:b + toByte size:bytes];
            continue;
        }
        Shape s = kind == 1 ? target->shape : source->shape;
        uint64_t row = (uint64_t)s.width * TEXEL_BYTES[s.format], image = row * s.height;
        MTLSize size = MTLSizeMake(s.width, s.height, 1);
        if (layer >= s.layers) return badWords(@"the layer of a copy");
        if (kind == 1) {
            id<MTLBuffer> sb = bufferOf(g, source, &a);
            if (fromByte + image > source->bytes) return badWords(@"the length of a copy");
            [e copyFromBuffer:sb sourceOffset:a + fromByte sourceBytesPerRow:row sourceBytesPerImage:image sourceSize:size toTexture:target->texture destinationSlice:layer destinationLevel:0 destinationOrigin:MTLOriginMake(0, 0, 0)];
        } else {
            id<MTLBuffer> tb = bufferOf(g, target, &b);
            if (toByte + image > target->bytes) return badWords(@"the length of a copy");
            [e copyFromTexture:source->texture sourceSlice:layer sourceLevel:0 sourceOrigin:MTLOriginMake(0, 0, 0) sourceSize:size toBuffer:tb destinationOffset:b + toByte destinationBytesPerRow:row destinationBytesPerImage:image];
        }
    }
    return 0;
}

// Staged words for things that stay. Those for things of this frame are already where they belong.
static uint64_t encodeUploads(CabalGpu *g, Words *uploads, uint32_t count, uint64_t stagingWords, id<MTL4ComputeCommandEncoder> e, NSArray<CabalResource *> *all) {
    for (uint32_t i = 0; i < count; i++) {
        CabalResource *r = nil;
        uint32_t index = nextBelow(uploads, (uint32_t)all.count), layer = next(uploads);
        uint64_t to = nextLong(uploads), first = next(uploads), words = next(uploads);
        if (uploads->bad || first + words > stagingWords) return badWords(@"an upload");
        r = all[index];
        if (r->key == 0) continue;
        if (r->isTexture) {
            Shape s = r->shape;
            uint64_t row = (uint64_t)s.width * TEXEL_BYTES[s.format], image = row * s.height;
            if (image != words * 4 || layer >= s.layers) return badWords(@"an upload to a texture");
            [e copyFromBuffer:g->now->arena sourceOffset:first * 4 sourceBytesPerRow:row sourceBytesPerImage:image sourceSize:MTLSizeMake(s.width, s.height, 1) toTexture:r->texture destinationSlice:layer destinationLevel:0 destinationOrigin:MTLOriginMake(0, 0, 0)];
        } else {
            if (to + words * 4 > r->bytes) return badWords(@"an upload to a buffer");
            [e copyFromBuffer:g->now->arena sourceOffset:first * 4 toBuffer:r->buffer destinationOffset:to size:words * 4];
        }
    }
    return 0;
}

static uint64_t encodePass(CabalGpu *g, Words *w, uint32_t p, NSArray<CabalResource *> *all, NSArray<CabalPipeline *> *pipes) {
    Wait wait = nextWait(w);
    uint32_t kind = nextBelow(w, 3);
    NSString *name = nextText(w);
    if (w->bad) return badWords(@"the start of a pass");
    if (bind(g, w, all)) return 1;
    MTL4RenderPassDescriptor *d = [MTL4RenderPassDescriptor new];
    uint32_t colorCount = nextBelow(w, MAX_COLORS + 1);
    for (uint32_t i = 0; i < colorCount; i++) {
        Target t = nextTarget(w, (uint32_t)all.count);
        if (w->bad) return badWords(@"a target");
        aim(d.colorAttachments[i], t, all);
        d.colorAttachments[i].clearColor = MTLClearColorMake(t.color[0], t.color[1], t.color[2], t.color[3]);
    }
    if (next(w)) {
        Target t = nextTarget(w, (uint32_t)all.count);
        if (w->bad) return badWords(@"a depth target");
        MTLRenderPassDepthAttachmentDescriptor *a = [MTLRenderPassDepthAttachmentDescriptor new];
        aim(a, t, all);
        a.clearDepth = t.color[0];
        d.depthAttachment = a;
    }
    uint64_t failed = 0;
    NSUInteger from = 2 * (p + 1);
    if (kind == PASS_DRAW) {
        id<MTL4RenderCommandEncoder> e = [g->now->commands renderCommandEncoderWithDescriptor:d];
        if (!e) return failWith([NSString stringWithFormat:@"Metal refused the pass \"%@\"", name]);
        e.label = name;
        waitFor(e, wait);
        [e writeTimestampWithGranularity:MTL4TimestampGranularityRelaxed afterStage:MTLRenderStageVertex intoHeap:g->now->stamps atIndex:from];
        [e setArgumentTable:g->table atStages:MTLRenderStageVertex | MTLRenderStageFragment];
        failed = encodeDraws(g, w, e, all, pipes);
        [e writeTimestampWithGranularity:MTL4TimestampGranularityRelaxed afterStage:MTLRenderStageFragment intoHeap:g->now->stamps atIndex:from + 1];
        [e endEncoding];
        if (nextBelow(w, 1) + nextBelow(w, 1) > 0) w->bad = YES;
    } else {
        id<MTL4ComputeCommandEncoder> e = [g->now->commands computeCommandEncoder];
        if (!e) return failWith([NSString stringWithFormat:@"Metal refused the pass \"%@\"", name]);
        e.label = name;
        waitFor(e, wait);
        [e writeTimestampWithGranularity:MTL4TimestampGranularityRelaxed intoHeap:g->now->stamps atIndex:from];
        [e setArgumentTable:g->table];
        nextBelow(w, 1);
        uint32_t count = nextBelow(w, MAX_WORK + 1);
        for (uint32_t i = 0; i < count && !failed; i++) {
            uint32_t pipe = nextBelow(w, (uint32_t)pipes.count), x = next(w), y = next(w), z = next(w);
            if (w->bad || !pipes[pipe]->compute) {
                failed = badWords(@"a dispatch");
                break;
            }
            [e setComputePipelineState:pipes[pipe]->compute];
            [e dispatchThreadgroups:MTLSizeMake(x, y, z) threadsPerThreadgroup:pipes[pipe]->group];
        }
        if (!failed) failed = encodeCopies(g, w, e, all);
        [e writeTimestampWithGranularity:MTL4TimestampGranularityRelaxed intoHeap:g->now->stamps atIndex:from + 1];
        [e endEncoding];
    }
    if (failed) return failed;
    return w->bad ? badWords([NSString stringWithFormat:@"the pass \"%@\"", name]) : 0;
}

// ------------------------------------------------------------------------------------------- the frame

static uint64_t readResource(CabalGpu *g, Words *w, uint64_t arenaBytes, uint64_t scratchBytes, uint32_t blockCount, NSMutableArray<CabalResource *> *all, NSMutableArray<NSNumber *> *made) {
    CabalResource *r = [CabalResource new];
    r->key = nextLong(w);
    uint32_t type = nextBelow(w, 3);
    r->isTexture = type != 0;
    r->isScreen = type == 2;
    r->block = NOTHING;
    if (r->isScreen) {
        uint32_t width = next(w);
        uint32_t height = next(w);
        r->shape = (Shape){ SCREEN_FORMAT, width, height, 1, 1, 1 };
        r->key = 0;
    } else if (r->isTexture) {
        r->shape.format = nextBelow(w, 8);
        r->shape.width = next(w);
        r->shape.height = next(w);
        r->shape.layers = next(w);
        r->shape.mips = next(w);
        r->shape.samples = next(w);
        r->block = next(w);
        r->tileOnly = next(w) != 0;
        if (r->block != NOTHING && r->block >= blockCount) w->bad = YES;
    } else {
        r->bytes = nextLong(w);
        r->from = nextLong(w);
        r->inScratch = next(w) != 0;
        uint64_t room = r->inScratch ? scratchBytes : arenaBytes;
        if (r->bytes == 0 || (r->key == 0 && (r->from > room || r->bytes > room - r->from))) w->bad = YES;
    }
    r->name = nextText(w);
    if (w->bad) return badWords(@"a resource");
    [all addObject:r];
    if (r->isScreen) {
        id<MTLTexture> t = cabal_metal_drawable().texture;
        if (!t) return failWith(@"the frame draws into the window, but there is no picture for it; ask for one with GpuScreen.next before listing the frame");
        if (t.width != r->shape.width || t.height != r->shape.height || t.pixelFormat != FORMATS[SCREEN_FORMAT]) {
            return failWith([NSString stringWithFormat:@"the frame draws %u x %u pixels for the window, whose next picture has %lu x %lu; list the frame with the size that GpuScreen.next gave", r->shape.width, r->shape.height, (unsigned long)t.width, (unsigned long)t.height]);
        }
        r->texture = t;
    }
    return r->key != 0 ? keep(g, r, made) : 0;
}

// Hands the frame that was written to the GPU, and its picture to the window if it has one.
static void submit(CabalGpu *g, BOOL shows) {
    CabalFrame *f = g->now;
    CabalAnswer *answer = [CabalAnswer new];
    answer->arrived = dispatch_semaphore_create(0);
    MTL4CommitOptions *options = [MTL4CommitOptions new];
    [options addFeedbackHandler:^(id<MTL4CommitFeedback> feedback) {
      answer->error = feedback.error;
      answer->seconds = feedback.GPUEndTime - feedback.GPUStartTime;
      dispatch_semaphore_signal(answer->arrived);
    }];
    f->answer = answer;
    const id<MTL4CommandBuffer> one[1] = { f->commands };
    if (shows) [g->queue waitForDrawable:cabal_metal_drawable()];
    [g->queue commit:one count:1 options:options];
    if (shows) {
        [g->queue signalDrawable:cabal_metal_drawable()];
        cabal_metal_present(g->sent);
    }
    f->times[1] = clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
    g->sent++;
}

// Waits for the oldest frame on its way. Any error ends the use of the GPU: what was sent after it is
// still waited for, but nothing more is.
static uint64_t finishFrame(CabalGpu *g) {
    CabalFrame *f = g->frames[g->done % FRAMES];
    if (dispatch_semaphore_wait(f->answer->arrived, dispatch_time(DISPATCH_TIME_NOW, (int64_t)LIMIT_SECONDS * NSEC_PER_SEC)) != 0) {
        stuck = YES;
        g->lost = [NSString stringWithFormat:@"the GPU didn't finish a frame within %d seconds; it isn't used again in this program", LIMIT_SECONDS];
        // The GPU may still work on it, so nothing of it may be freed: it keeps itself alive.
        (void)CFBridgingRetain(g);
        return failWith(g->lost);
    }
    g->done++;
    f->all = nil;
    NSIndexSet *free = [g->retired indexesOfObjectsPassingTest:^BOOL(CabalRetired *r, __unused NSUInteger i, __unused BOOL *stop) {
      return r->until <= g->done;
    }];
    for (CabalRetired *r in [g->retired objectsAtIndexes:free]) [g->residents removeAllocation:r->memory];
    [g->retired removeObjectsAtIndexes:free];
    if (f->answer->error || g->lost) {
        if (!g->lost) g->lost = [NSString stringWithFormat:@"the GPU gave up on a frame: %@ (code %ld)", orUnknown(f->answer->error), (long)f->answer->error.code];
        return failWith(g->lost);
    }
    f->times[0] = (uint64_t)(f->answer->seconds * 1e9);
    f->timeCount = 2;
    NSUInteger marks = 2 * f->steps;
    NSData *d = [f->stamps resolveCounterRange:NSMakeRange(0, marks)];
    uint64_t perSecond = g->device.queryTimestampFrequency;
    if (d.length >= marks * sizeof(MTL4TimestampHeapEntry) && perSecond > 0) {
        const MTL4TimestampHeapEntry *s = d.bytes;
        uint64_t first = UINT64_MAX;
        for (NSUInteger i = 0; i < marks; i++) {
            if (s[i].timestamp != 0) first = MIN(first, s[i].timestamp);
        }
        for (NSUInteger i = 0; i < marks; i++) {
            f->times[2 + i] = s[i].timestamp == 0 ? 0 : (uint64_t)((double)(s[i].timestamp - first) * 1e9 / (double)perSecond);
        }
        f->timeCount = 2 + marks;
    }
    g->last = f;
    return 0;
}

uint64_t cabal_metal_gpu_send(const uint32_t *words, size_t words_len, const uint32_t *staging, size_t staging_len) {
    @autoreleasepool {
        CabalGpu *g = gpu;
        if (!g) return failWith(@"the GPU isn't open; open it first");
        if (g->lost) return failWith([NSString stringWithFormat:@"nothing more is drawn, because %@", g->lost]);
        if (g->sent - g->done >= FRAMES) return failWith([NSString stringWithFormat:@"%d frames are on their way, and more don't fit; finish the oldest one first", FRAMES]);
        CabalFrame *f = g->now = g->frames[g->sent % FRAMES];
        if (g->last == f) g->last = nil;
        f->timeCount = 0;
        f->arenaUsed = 0;
        Words w = { words, words + words_len, NO };
        if (next(&w) != MAGIC) return badWords(@"the first word");
        uint32_t resourceCount = nextBelow(&w, MAX_RESOURCES + 1), pipelineCount = nextBelow(&w, MAX_PIPELINES + 1), uploadCount = next(&w);
        uint32_t passCount = nextBelow(&w, MAX_PASSES + 1), givenUp = next(&w), blockCount = nextBelow(&w, MAX_RESOURCES + 1), stagingWords = next(&w);
        uint64_t arenaBytes = nextLong(&w), scratchBytes = nextLong(&w);
        uint32_t copiesUploads = next(&w);
        if (w.bad || stagingWords != staging_len || (uint64_t)staging_len * 4 > arenaBytes) return badWords(@"the counts");

        NSMutableArray<CabalResource *> *all = [NSMutableArray arrayWithCapacity:resourceCount];
        NSMutableArray<CabalPipeline *> *pipes = [NSMutableArray arrayWithCapacity:pipelineCount];
        NSMutableArray<NSNumber *> *made = [NSMutableArray new];
        uint64_t failed = 0;
        for (uint32_t i = 0; i < resourceCount && !failed; i++) failed = readResource(g, &w, arenaBytes, scratchBytes, blockCount, all, made);
        for (uint32_t i = 0; i < pipelineCount && !failed; i++) failed = readPipeline(g, &w, pipes);
        if (!failed) failed = placeTextures(g, all, blockCount);
        if (!failed) failed = placeScratch(g, scratchBytes);
        if (!failed) failed = growArena(g, MAX(arenaBytes, 4));
        if (!failed && (size_t)(w.end - w.at) < (uint64_t)uploadCount * 6) failed = badWords(@"the uploads");
        if (!failed) {
            if (staging_len > 0) memcpy(f->arena.contents, staging, staging_len * 4);
            [g->residents commit];
            [g->now->stamps invalidateCounterRange:NSMakeRange(0, g->now->stamps.count)];
            [f->allocator reset];
            [g->now->commands beginCommandBufferWithAllocator:f->allocator];
            Words uploads = w;
            w.at += (size_t)uploadCount * 6;
            Wait wait = nextWait(&w);
            if (copiesUploads) {
                id<MTL4ComputeCommandEncoder> e = [g->now->commands computeCommandEncoder];
                e.label = @"uploads";
                waitFor(e, wait);
                [e writeTimestampWithGranularity:MTL4TimestampGranularityRelaxed intoHeap:g->now->stamps atIndex:0];
                failed = encodeUploads(g, &uploads, uploadCount, staging_len, e, all);
                [e writeTimestampWithGranularity:MTL4TimestampGranularityRelaxed intoHeap:g->now->stamps atIndex:1];
                [e endEncoding];
            }
            for (uint32_t p = 0; p < passCount && !failed; p++) failed = encodePass(g, &w, p, all, pipes);
            [g->now->commands endCommandBuffer];
            const uint32_t *ids = w.at;
            for (uint32_t i = 0; i < givenUp && !failed; i++) nextLong(&w);
            if (!failed && (next(&w) != MAGIC || w.bad || w.at != w.end)) failed = badWords(@"the end");
            if (!failed) {
                BOOL shows = NO;
                for (CabalResource *r in all) shows = shows || r->isScreen;
                f->all = all;
                f->steps = passCount + 1;
                submit(g, shows);
                for (uint32_t i = 0; i < givenUp; i++) forget(g, @(ids[2 * i] | (uint64_t)ids[2 * i + 1] << 32));
            }
        }
        // A refused frame leaves nothing behind. After one that ran, its things stay.
        if (failed) {
            for (NSNumber *key in made) forget(g, key);
            f->arenaUsed = 0;
        }
        return failed;
    }
}

uint64_t cabal_metal_gpu_finish(void) {
    @autoreleasepool {
        if (!gpu) return failWith(@"the GPU isn't open; open it first");
        if (stuck) return failWith(gpu->lost);
        if (gpu->done == gpu->sent) return failWith(@"no frame is on its way; send one first");
        return finishFrame(gpu);
    }
}

static uint64_t readBack(uint64_t from, void *out, uint64_t bytes) {
    if (!gpu || gpu->lost || !gpu->last) return failWith(@"there is no finished frame to read");
    if (from > gpu->last->arenaUsed || bytes > gpu->last->arenaUsed - from) return failWith(@"the last frame has fewer bytes than were asked for");
    if (bytes > 0) memcpy(out, (const uint8_t *)gpu->last->arena.contents + from, bytes);
    return 0;
}

uint64_t cabal_metal_gpu_read_bytes(uint64_t from, uint8_t *out, size_t out_len) {
    return readBack(from, out, out_len);
}

uint64_t cabal_metal_gpu_read_words(uint64_t from, uint32_t *out, size_t out_len) {
    return readBack(from, out, (uint64_t)out_len * 4);
}

uint64_t cabal_metal_gpu_read_floats(uint64_t from, float *out, size_t out_len) {
    return readBack(from, out, (uint64_t)out_len * 4);
}

uint64_t cabal_metal_gpu_times(uint64_t *out, size_t out_len) {
    if (!gpu || !gpu->last) return 0;
    size_t n = MIN(out_len, gpu->last->timeCount);
    memcpy(out, gpu->last->times, n * 8);
    return n;
}

// Every pipeline that was made stays in the dictionary until the GPU is closed.
uint64_t cabal_metal_gpu_pipelines(void) { return gpu ? gpu->pipelines.count : 0; }

#else
#include "metal_none.c"
#endif
