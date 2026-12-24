// Draws the frames of `cabal_render.build_gpu_frame` with Metal, into memory or into a window.
#import <AppKit/AppKit.h>
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <QuartzCore/CAMetalLayer.h>
#include "cabal_metal.h"

enum { SAMPLES = 4, FRAMES = 2, INSTANCE_FLOATS = 48, INSTANCE_INTS = 2, DRAW_INTS = 6, MATERIAL_FLOATS = 8 };
enum { DOUBLE_SIDED = 1, MIRRORED = 2 };

@interface CabalMesh : NSObject
@property(nonatomic) id<MTLBuffer> vertices;
@property(nonatomic) id<MTLBuffer> indices;
@property(nonatomic) id<MTLAccelerationStructure> shape;
// How to build `shape`; nil once that is done.
@property(nonatomic) MTLPrimitiveAccelerationStructureDescriptor *plan;
@property(nonatomic) NSUInteger scratchSize;
@end
@implementation CabalMesh
@end

// One world structure per frame in flight, so that a frame never rebuilds what the GPU still reads.
@interface CabalWorld : NSObject
@property(nonatomic) id<MTLAccelerationStructure> shape;
@property(nonatomic) id<MTLBuffer> scratch;
@property(nonatomic) id<MTLBuffer> list; // kept until the GPU has read it
@property(nonatomic) id<MTLCommandBuffer> commands;
@end
@implementation CabalWorld
@end

@interface CabalWindowDelegate : NSObject <NSWindowDelegate>
@end

static NSString *lastError = @"";
static id<MTLDevice> device;
static id<MTLCommandQueue> queue;
static id<MTLRenderPipelineState> scenePipe, skyPipe, idPipe, brightPipe, finishPipe, windowPipe;
static id<MTLDepthStencilState> depthTest, depthOff;
static NSMutableArray<CabalMesh *> *meshes;
static NSMutableArray *shapes;
static NSMutableArray<CabalMesh *> *unbuilt;
static NSMutableArray<CabalWorld *> *worlds;
static NSUInteger frameNumber;
static uint64_t gpuNs;

static id<MTLTexture> recipeColor, recipeSurface, noTexture;
static id<MTLTexture> msColor, msDepth, hdr, bright, still, stillId, stillDistance, stillDepth;
static NSUInteger targetWidth, targetHeight;
static id<MTLBuffer> readColor, readId, readDistance;
static NSUInteger readWidth, readHeight;

static NSWindow *window;
static CAMetalLayer *layer;
static CabalWindowDelegate *windowDelegate;
static NSMutableArray<NSNumber *> *events;

static uint64_t failWith(NSString *why) {
    lastError = why ?: @"unknown GPU error";
    return 1;
}

static uint64_t putText(NSString *text, uint8_t *out, size_t out_len) {
    NSData *bytes = [text dataUsingEncoding:NSUTF8StringEncoding];
    size_t n = MIN(bytes.length, out_len);
    if (n > 0) memcpy(out, bytes.bytes, n);
    return n;
}

uint64_t cabal_metal_error(uint8_t *out, size_t out_len) {
    @autoreleasepool { return putText(lastError, out, out_len); }
}

uint64_t cabal_metal_device(uint8_t *out, size_t out_len) {
    @autoreleasepool { return device ? putText(device.name, out, out_len) : 0; }
}

uint64_t cabal_metal_gpu_ns(void) { return gpuNs; }

// ---------------------------------------------------------------------------------------------- setup

static id<MTLRenderPipelineState> pipeline(id<MTLLibrary> lib, NSString *vs, NSString *fs, NSArray<NSNumber *> *colors, BOOL depth, NSUInteger samples, NSError **error) {
    MTLRenderPipelineDescriptor *d = [MTLRenderPipelineDescriptor new];
    d.label = fs;
    d.vertexFunction = [lib newFunctionWithName:vs];
    d.fragmentFunction = [lib newFunctionWithName:fs];
    for (NSUInteger i = 0; i < colors.count; i++) d.colorAttachments[i].pixelFormat = (MTLPixelFormat)colors[i].unsignedIntegerValue;
    if (depth) d.depthAttachmentPixelFormat = MTLPixelFormatDepth32Float;
    d.rasterSampleCount = samples;
    return [device newRenderPipelineStateWithDescriptor:d error:error];
}

static id<MTLTexture> newTexture(MTLPixelFormat format, NSUInteger w, NSUInteger h, NSUInteger samples, MTLTextureUsage usage, MTLStorageMode storage) {
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:format width:w height:h mipmapped:NO];
    d.textureType = samples > 1 ? MTLTextureType2DMultisample : MTLTextureType2D;
    d.sampleCount = samples;
    d.usage = usage;
    d.storageMode = storage;
    return [device newTextureWithDescriptor:d];
}

static id<MTLTexture> newLayers(MTLPixelFormat format, NSUInteger side, NSUInteger layers, BOOL mips) {
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:format width:side height:side mipmapped:mips];
    d.textureType = MTLTextureType2DArray;
    d.arrayLength = layers;
    d.usage = MTLTextureUsageShaderRead;
    d.storageMode = MTLStorageModeShared;
    return [device newTextureWithDescriptor:d];
}

uint64_t cabal_metal_open(const uint8_t *source, size_t source_len) {
    @autoreleasepool {
        if (device) return 0;
        id<MTLDevice> found = MTLCreateSystemDefaultDevice();
        if (!found) return failWith(@"this Mac offers no Metal GPU to this program");
        if (!found.supportsRaytracingFromRender || ![found supportsFamily:MTLGPUFamilyApple7]) {
            return failWith([NSString stringWithFormat:@"%@ can't trace shadow rays; GPU pictures need Apple silicon", found.name]);
        }
        NSString *text = [[NSString alloc] initWithBytes:source length:source_len encoding:NSUTF8StringEncoding];
        MTLCompileOptions *options = [MTLCompileOptions new];
        options.languageVersion = MTLLanguageVersion3_0;
        NSError *error = nil;
        id<MTLLibrary> lib = [found newLibraryWithSource:text options:options error:&error];
        if (!lib) return failWith([@"the shaders don't compile: " stringByAppendingString:error.localizedDescription]);

        device = found;
        queue = [device newCommandQueue];
        NSNumber *half = @(MTLPixelFormatRGBA16Float);
        scenePipe = pipeline(lib, @"scene_vertex", @"scene_fragment", @[ half ], YES, SAMPLES, &error);
        if (scenePipe) skyPipe = pipeline(lib, @"cover_vertex", @"sky_fragment", @[ half ], YES, SAMPLES, &error);
        if (skyPipe) idPipe = pipeline(lib, @"id_vertex", @"id_fragment", @[ @(MTLPixelFormatR32Uint), @(MTLPixelFormatR32Float) ], YES, 1, &error);
        if (idPipe) brightPipe = pipeline(lib, @"cover_vertex", @"bright_fragment", @[ half ], NO, 1, &error);
        if (brightPipe) finishPipe = pipeline(lib, @"cover_vertex", @"finish_fragment", @[ @(MTLPixelFormatRGBA8Unorm) ], NO, 1, &error);
        if (finishPipe) windowPipe = pipeline(lib, @"cover_vertex", @"finish_fragment", @[ @(MTLPixelFormatBGRA8Unorm) ], NO, 1, &error);
        if (!windowPipe) {
            cabal_metal_close();
            return failWith([@"the GPU refused a pipeline: " stringByAppendingString:error.localizedDescription ?: @"no reason given"]);
        }

        MTLDepthStencilDescriptor *d = [MTLDepthStencilDescriptor new];
        d.depthCompareFunction = MTLCompareFunctionGreater;
        d.depthWriteEnabled = YES;
        depthTest = [device newDepthStencilStateWithDescriptor:d];
        d.depthCompareFunction = MTLCompareFunctionAlways;
        d.depthWriteEnabled = NO;
        depthOff = [device newDepthStencilStateWithDescriptor:d];

        meshes = [NSMutableArray new];
        shapes = [NSMutableArray new];
        unbuilt = [NSMutableArray new];
        worlds = [NSMutableArray new];
        for (int i = 0; i < FRAMES; i++) [worlds addObject:[CabalWorld new]];
        noTexture = newLayers(MTLPixelFormatRGBA16Unorm, 1, 1, NO);
        return 0;
    }
}

// Waits for a frame and keeps its time. False when the GPU reports a failure.
static BOOL finish(id<MTLCommandBuffer> commands) {
    if (!commands) return YES;
    [commands waitUntilCompleted];
    if (commands.status == MTLCommandBufferStatusError) {
        failWith([@"the GPU stopped: " stringByAppendingString:commands.error.localizedDescription ?: @"no reason given"]);
        return NO;
    }
    gpuNs = (uint64_t)((commands.GPUEndTime - commands.GPUStartTime) * 1e9);
    return YES;
}

void cabal_metal_close(void) {
    @autoreleasepool {
        cabal_metal_window_close();
        for (CabalWorld *w in worlds) finish(w.commands);
        scenePipe = skyPipe = idPipe = brightPipe = finishPipe = windowPipe = nil;
        depthTest = depthOff = nil;
        meshes = nil;
        shapes = nil;
        unbuilt = nil;
        worlds = nil;
        recipeColor = recipeSurface = noTexture = nil;
        msColor = msDepth = hdr = bright = still = stillId = stillDistance = stillDepth = nil;
        targetWidth = targetHeight = readWidth = readHeight = 0;
        readColor = readId = readDistance = nil;
        queue = nil;
        device = nil;
    }
}

// -------------------------------------------------------------------------------------------- uploads

static id<MTLBuffer> newBuffer(const void *bytes, NSUInteger length) {
    if (length == 0) return [device newBufferWithLength:16 options:MTLResourceStorageModeShared];
    return [device newBufferWithBytes:bytes length:length options:MTLResourceStorageModeShared];
}

uint64_t cabal_metal_mesh(uint32_t slot, const float *vertices, size_t vertices_len, const uint32_t *indices, size_t indices_len) {
    @autoreleasepool {
        if (!device) return failWith(@"no GPU is open");
        if (slot > meshes.count) return failWith(@"mesh slots must be filled in order");
        if (vertices_len == 0 || vertices_len % 6 != 0 || indices_len == 0 || indices_len % 3 != 0) return failWith(@"a mesh has an odd number of values");
        for (size_t i = 0; i < indices_len; i++) {
            if (indices[i] >= vertices_len / 6) return failWith(@"a mesh points past its last vertex");
        }
        CabalMesh *m = [CabalMesh new];
        m.vertices = newBuffer(vertices, vertices_len * sizeof(float));
        m.indices = newBuffer(indices, indices_len * sizeof(uint32_t));

        MTLAccelerationStructureTriangleGeometryDescriptor *g = [MTLAccelerationStructureTriangleGeometryDescriptor descriptor];
        g.vertexBuffer = m.vertices;
        g.vertexStride = 6 * sizeof(float);
        g.vertexFormat = MTLAttributeFormatFloat3;
        g.indexBuffer = m.indices;
        g.indexType = MTLIndexTypeUInt32;
        g.triangleCount = indices_len / 3;
        g.opaque = YES;
        MTLPrimitiveAccelerationStructureDescriptor *d = [MTLPrimitiveAccelerationStructureDescriptor descriptor];
        d.geometryDescriptors = @[ g ];
        MTLAccelerationStructureSizes sizes = [device accelerationStructureSizesWithDescriptor:d];
        m.shape = [device newAccelerationStructureWithSize:sizes.accelerationStructureSize];
        m.plan = d;
        m.scratchSize = MAX(sizes.buildScratchBufferSize, 16);
        if (!m.vertices || !m.indices || !m.shape) return failWith(@"not enough GPU memory for a mesh");
        [unbuilt addObject:m];
        if (slot == meshes.count) {
            [meshes addObject:m];
            [shapes addObject:m.shape];
        } else {
            // A frame that the GPU still draws may use the mesh that was here.
            for (CabalWorld *w in worlds) {
                if (!finish(w.commands)) return 1;
            }
            meshes[slot] = m;
            shapes[slot] = m.shape;
        }
        return 0;
    }
}

uint64_t cabal_metal_recipes(uint32_t side, uint32_t layers, const uint16_t *color, size_t color_len, const uint16_t *surface, size_t surface_len) {
    @autoreleasepool {
        if (!device) return failWith(@"no GPU is open");
        size_t pixels = (size_t)side * side;
        if (side == 0 || side > 4096 || layers == 0 || layers > 2048 || color_len != pixels * layers * 4 || surface_len != pixels * layers * 2) {
            return failWith(@"the materials have the wrong size");
        }
        id<MTLTexture> a = newLayers(MTLPixelFormatRGBA16Unorm, side, layers, YES);
        id<MTLTexture> b = newLayers(MTLPixelFormatRG16Unorm, side, layers, YES);
        if (!a || !b) return failWith(@"not enough GPU memory for the materials");
        for (NSUInteger i = 0; i < layers; i++) {
            [a replaceRegion:MTLRegionMake2D(0, 0, side, side) mipmapLevel:0 slice:i withBytes:color + i * pixels * 4 bytesPerRow:side * 8 bytesPerImage:pixels * 8];
            [b replaceRegion:MTLRegionMake2D(0, 0, side, side) mipmapLevel:0 slice:i withBytes:surface + i * pixels * 2 bytesPerRow:side * 4 bytesPerImage:pixels * 4];
        }
        id<MTLCommandBuffer> commands = [queue commandBuffer];
        id<MTLBlitCommandEncoder> e = [commands blitCommandEncoder];
        [e generateMipmapsForTexture:a];
        [e generateMipmapsForTexture:b];
        [e endEncoding];
        [commands commit];
        recipeColor = a;
        recipeSurface = b;
        return 0;
    }
}

// --------------------------------------------------------------------------------------------- frames

static BOOL makeTargets(NSUInteger w, NSUInteger h) {
    if (targetWidth == w && targetHeight == h) return YES;
    MTLTextureUsage draw = MTLTextureUsageRenderTarget;
    MTLPixelFormat half = MTLPixelFormatRGBA16Float;
    msColor = newTexture(half, w, h, SAMPLES, draw, MTLStorageModeMemoryless);
    msDepth = newTexture(MTLPixelFormatDepth32Float, w, h, SAMPLES, draw, MTLStorageModeMemoryless);
    hdr = newTexture(half, w, h, 1, draw | MTLTextureUsageShaderRead, MTLStorageModePrivate);
    bright = newTexture(half, w, h, 1, draw | MTLTextureUsageShaderRead, MTLStorageModePrivate);
    still = stillId = stillDistance = stillDepth = nil;
    BOOL ok = msColor && msDepth && hdr && bright;
    targetWidth = ok ? w : 0;
    targetHeight = ok ? h : 0;
    return ok;
}

static BOOL makeReadTargets(NSUInteger w, NSUInteger h) {
    if (!still) {
        still = newTexture(MTLPixelFormatRGBA8Unorm, w, h, 1, MTLTextureUsageRenderTarget, MTLStorageModePrivate);
        stillId = newTexture(MTLPixelFormatR32Uint, w, h, 1, MTLTextureUsageRenderTarget, MTLStorageModePrivate);
        stillDistance = newTexture(MTLPixelFormatR32Float, w, h, 1, MTLTextureUsageRenderTarget, MTLStorageModePrivate);
        stillDepth = newTexture(MTLPixelFormatDepth32Float, w, h, 1, MTLTextureUsageRenderTarget, MTLStorageModeMemoryless);
    }
    if (readColor.length != w * h * 4) {
        readColor = [device newBufferWithLength:w * h * 4 options:MTLResourceStorageModeShared];
        readId = [device newBufferWithLength:w * h * 4 options:MTLResourceStorageModeShared];
        readDistance = [device newBufferWithLength:w * h * 4 options:MTLResourceStorageModeShared];
    }
    return still && stillId && stillDistance && stillDepth && readColor && readId && readDistance;
}

// Builds what rays search in each new mesh, and waits until the GPU has finished. This was tried against
// the lockups described in docs/specs/gpu-renderer.md and did not end them.
static BOOL buildMeshes(void) {
    NSUInteger next = 0;
    while (next < unbuilt.count) {
        id<MTLCommandBuffer> commands = [queue commandBuffer];
        id<MTLAccelerationStructureCommandEncoder> e = [commands accelerationStructureCommandEncoder];
        NSMutableArray *scratches = [NSMutableArray new];
        NSUInteger bytes = 0;
        while (next < unbuilt.count && scratches.count < 256 && bytes < (256u << 20)) {
            CabalMesh *m = unbuilt[next];
            id<MTLBuffer> scratch = [device newBufferWithLength:m.scratchSize options:MTLResourceStorageModePrivate];
            if (!scratch) {
                [e endEncoding];
                failWith(@"not enough GPU memory for a mesh");
                return NO;
            }
            [scratches addObject:scratch];
            bytes += m.scratchSize;
            [e buildAccelerationStructure:m.shape descriptor:m.plan scratchBuffer:scratch scratchBufferOffset:0];
            next += 1;
        }
        [e endEncoding];
        [commands commit];
        if (!finish(commands)) return NO;
    }
    for (CabalMesh *m in unbuilt) m.plan = nil;
    [unbuilt removeAllObjects];
    return YES;
}

// The structure that shadow rays search: every instance, in view or not.
static BOOL buildWorld(CabalWorld *world, id<MTLCommandBuffer> commands, const float *instances, const uint32_t *ints, NSUInteger count) {
    id<MTLBuffer> list = [device newBufferWithLength:count * sizeof(MTLAccelerationStructureInstanceDescriptor) options:MTLResourceStorageModeShared];
    if (!list) return NO;
    MTLAccelerationStructureInstanceDescriptor *out = list.contents;
    for (NSUInteger i = 0; i < count; i++) {
        const float *m = instances + i * INSTANCE_FLOATS;
        for (int c = 0; c < 4; c++) out[i].transformationMatrix.columns[c] = MTLPackedFloat3Make(m[c], m[4 + c], m[8 + c]);
        out[i].options = MTLAccelerationStructureInstanceOptionOpaque;
        out[i].mask = ints[i * INSTANCE_INTS + 1] ? 0xFF : 0;
        out[i].intersectionFunctionTableOffset = 0;
        out[i].accelerationStructureIndex = ints[i * INSTANCE_INTS];
    }
    MTLInstanceAccelerationStructureDescriptor *d = [MTLInstanceAccelerationStructureDescriptor descriptor];
    d.instancedAccelerationStructures = shapes;
    d.instanceDescriptorBuffer = list;
    d.instanceCount = count;
    MTLAccelerationStructureSizes sizes = [device accelerationStructureSizesWithDescriptor:d];
    if (world.shape.size < sizes.accelerationStructureSize) world.shape = [device newAccelerationStructureWithSize:sizes.accelerationStructureSize * 5 / 4];
    if (world.scratch.length < sizes.buildScratchBufferSize) {
        world.scratch = [device newBufferWithLength:sizes.buildScratchBufferSize * 5 / 4 options:MTLResourceStorageModePrivate];
    }
    world.list = list;
    if (!world.shape || !world.scratch) return NO;
    id<MTLAccelerationStructureCommandEncoder> e = [commands accelerationStructureCommandEncoder];
    for (id<MTLAccelerationStructure> s in shapes) [e useResource:s usage:MTLResourceUsageRead];
    [e buildAccelerationStructure:world.shape descriptor:d scratchBuffer:world.scratch scratchBufferOffset:0];
    [e endEncoding];
    return YES;
}

static MTLRenderPassDescriptor *passTo(id<MTLTexture> target) {
    MTLRenderPassDescriptor *p = [MTLRenderPassDescriptor renderPassDescriptor];
    p.colorAttachments[0].texture = target;
    p.colorAttachments[0].loadAction = MTLLoadActionDontCare;
    p.colorAttachments[0].storeAction = MTLStoreActionStore;
    return p;
}

static void encodeDraws(id<MTLRenderCommandEncoder> e, const uint32_t *draws, NSUInteger count, const float *materials) {
    uint32_t bound = UINT32_MAX;
    for (NSUInteger i = 0; i < count; i++) {
        const uint32_t *d = draws + i * DRAW_INTS;
        CabalMesh *m = meshes[d[0]];
        if (d[0] != bound) {
            [e setVertexBuffer:m.vertices offset:0 atIndex:0];
            bound = d[0];
        }
        if (materials) [e setFragmentBytes:materials + i * MATERIAL_FLOATS length:MATERIAL_FLOATS * sizeof(float) atIndex:4];
        [e setFrontFacingWinding:(d[5] & MIRRORED) ? MTLWindingClockwise : MTLWindingCounterClockwise];
        [e setCullMode:(d[5] & DOUBLE_SIDED) ? MTLCullModeNone : MTLCullModeBack];
        [e drawIndexedPrimitives:MTLPrimitiveTypeTriangle
                      indexCount:d[2]
                       indexType:MTLIndexTypeUInt32
                     indexBuffer:m.indices
               indexBufferOffset:(NSUInteger)d[1] * 4
                   instanceCount:d[4]
                      baseVertex:0
                    baseInstance:d[3]];
    }
}

// Refuses numbers that would make the GPU read outside its buffers.
static NSString *checkFrame(const uint32_t *ints, size_t instances, const uint32_t *visible, size_t visible_len, const uint32_t *draws, size_t draw_count) {
    for (size_t i = 0; i < instances; i++) {
        if (ints[i * INSTANCE_INTS] >= meshes.count) return @"an instance names a mesh that wasn't uploaded";
    }
    for (size_t i = 0; i < visible_len; i++) {
        if (visible[i] >= instances) return @"the list of visible instances names one that doesn't exist";
    }
    for (size_t i = 0; i < draw_count; i++) {
        const uint32_t *d = draws + i * DRAW_INTS;
        if (d[0] >= meshes.count) return @"a draw names a mesh that wasn't uploaded";
        if (((uint64_t)d[1] + d[2]) * 4 > meshes[d[0]].indices.length) return @"a draw goes past the end of its mesh";
        if ((uint64_t)d[3] + d[4] > visible_len) return @"a draw goes past the end of the visible instances";
    }
    return nil;
}

uint64_t cabal_metal_draw(uint32_t width, uint32_t height, uint32_t purpose, const float *frame, size_t frame_len, const float *lights,
                          size_t lights_len, const float *instances, size_t instances_len, const uint32_t *instance_ints, size_t instance_ints_len,
                          const uint32_t *visible, size_t visible_len, const uint32_t *draws, size_t draws_len, const float *materials,
                          size_t materials_len, uint32_t texture_side, const uint8_t *textures, size_t textures_len) {
    @autoreleasepool {
        if (!device) return failWith(@"no GPU is open");
        size_t count = instances_len / INSTANCE_FLOATS;
        size_t draw_count = draws_len / DRAW_INTS;
        size_t layer_bytes = (size_t)texture_side * texture_side * 4;
        if (width == 0 || height == 0 || width > 16384 || height > 16384) return failWith(@"the picture must be 1 to 16384 pixels wide and high");
        if (frame_len != 36 || lights_len % 16 != 0 || lights_len > 32 * 16 || instances_len % INSTANCE_FLOATS != 0 ||
            instance_ints_len != count * INSTANCE_INTS || draws_len % DRAW_INTS != 0 || materials_len != draw_count * MATERIAL_FLOATS ||
            (textures_len > 0 && (layer_bytes == 0 || textures_len % layer_bytes != 0))) {
            return failWith(@"the frame doesn't have the shape this driver expects");
        }
        NSString *wrong = checkFrame(instance_ints, count, visible, visible_len, draws, draw_count);
        if (wrong) return failWith(wrong);
        BOOL read = (purpose & CABAL_METAL_READ) != 0;
        id<CAMetalDrawable> drawable = nil;
        if (purpose & CABAL_METAL_PRESENT) {
            if (!window) return failWith(@"no window is open");
            if (layer.drawableSize.width != width || layer.drawableSize.height != height) layer.drawableSize = CGSizeMake(width, height);
            drawable = [layer nextDrawable];
            if (!drawable && !read) return 0; // hidden or busy: skip this frame
        }

        CabalWorld *world = worlds[frameNumber % FRAMES];
        if (!finish(world.commands)) {
            world.commands = nil;
            return 1;
        }
        world.commands = nil;
        if (!buildMeshes()) return 1;
        if (!makeTargets(width, height) || (read && !makeReadTargets(width, height))) return failWith(@"not enough GPU memory for a picture of this size");

        id<MTLBuffer> instanceBuffer = newBuffer(instances, instances_len * sizeof(float));
        id<MTLBuffer> visibleBuffer = newBuffer(visible, visible_len * sizeof(uint32_t));
        id<MTLTexture> textureLayers = noTexture;
        if (textures_len > 0) {
            textureLayers = newLayers(MTLPixelFormatRGBA8Unorm, texture_side, textures_len / layer_bytes, NO);
            for (NSUInteger i = 0; i < textures_len / layer_bytes; i++) {
                [textureLayers replaceRegion:MTLRegionMake2D(0, 0, texture_side, texture_side) mipmapLevel:0 slice:i withBytes:textures + i * layer_bytes
                                 bytesPerRow:texture_side * 4 bytesPerImage:layer_bytes];
            }
        }
        if (!instanceBuffer || !visibleBuffer || !textureLayers) return failWith(@"not enough GPU memory for the scene");

        id<MTLCommandBuffer> commands = [queue commandBuffer];
        if (count > 0 && !buildWorld(world, commands, instances, instance_ints, count)) return failWith(@"not enough GPU memory for shadows");

        // The picture, in light.
        MTLRenderPassDescriptor *p = passTo(msColor);
        p.colorAttachments[0].resolveTexture = hdr;
        p.colorAttachments[0].storeAction = MTLStoreActionMultisampleResolve;
        p.depthAttachment.texture = msDepth;
        p.depthAttachment.clearDepth = 0.0;
        p.depthAttachment.loadAction = MTLLoadActionClear;
        p.depthAttachment.storeAction = MTLStoreActionDontCare;
        id<MTLRenderCommandEncoder> e = [commands renderCommandEncoderWithDescriptor:p];
        [e setVertexBytes:frame length:frame_len * sizeof(float) atIndex:3];
        [e setFragmentBytes:frame length:frame_len * sizeof(float) atIndex:3];
        [e setRenderPipelineState:skyPipe];
        [e setDepthStencilState:depthOff];
        [e drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
        if (draw_count > 0) {
            [e setRenderPipelineState:scenePipe];
            [e setDepthStencilState:depthTest];
            [e setVertexBuffer:instanceBuffer offset:0 atIndex:1];
            [e setVertexBuffer:visibleBuffer offset:0 atIndex:2];
            [e setFragmentBuffer:instanceBuffer offset:0 atIndex:1];
            if (lights_len > 0) {
                [e setFragmentBytes:lights length:lights_len * sizeof(float) atIndex:5];
            } else {
                float none[16] = {0};
                [e setFragmentBytes:none length:sizeof(none) atIndex:5];
            }
            [e setFragmentAccelerationStructure:world.shape atBufferIndex:6];
            for (id<MTLAccelerationStructure> s in shapes) [e useResource:s usage:MTLResourceUsageRead stages:MTLRenderStageFragment];
            [e setFragmentTexture:recipeColor ?: noTexture atIndex:0];
            [e setFragmentTexture:recipeSurface ?: noTexture atIndex:1];
            [e setFragmentTexture:textureLayers atIndex:2];
            encodeDraws(e, draws, draw_count, materials);
        }
        [e endEncoding];

        // Glow, then exposure, tone and gamma.
        e = [commands renderCommandEncoderWithDescriptor:passTo(bright)];
        [e setRenderPipelineState:brightPipe];
        [e setFragmentBytes:frame length:frame_len * sizeof(float) atIndex:3];
        [e setFragmentTexture:hdr atIndex:0];
        [e drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
        [e endEncoding];
        id<MTLTexture> outputs[2] = { read ? still : nil, drawable.texture };
        for (int i = 0; i < 2; i++) {
            if (!outputs[i]) continue;
            e = [commands renderCommandEncoderWithDescriptor:passTo(outputs[i])];
            [e setRenderPipelineState:i == 0 ? finishPipe : windowPipe];
            [e setFragmentBytes:frame length:frame_len * sizeof(float) atIndex:3];
            [e setFragmentTexture:hdr atIndex:0];
            [e setFragmentTexture:bright atIndex:1];
            [e drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
            [e endEncoding];
        }

        if (read) {
            // Who is where, one answer per pixel.
            p = passTo(stillId);
            p.colorAttachments[0].loadAction = MTLLoadActionClear;
            p.colorAttachments[1].texture = stillDistance;
            p.colorAttachments[1].loadAction = MTLLoadActionClear;
            p.colorAttachments[1].storeAction = MTLStoreActionStore;
            p.colorAttachments[1].clearColor = MTLClearColorMake(INFINITY, 0, 0, 0);
            p.depthAttachment.texture = stillDepth;
            p.depthAttachment.clearDepth = 0.0;
            p.depthAttachment.loadAction = MTLLoadActionClear;
            p.depthAttachment.storeAction = MTLStoreActionDontCare;
            e = [commands renderCommandEncoderWithDescriptor:p];
            if (draw_count > 0) {
                [e setRenderPipelineState:idPipe];
                [e setDepthStencilState:depthTest];
                [e setVertexBuffer:instanceBuffer offset:0 atIndex:1];
                [e setVertexBuffer:visibleBuffer offset:0 atIndex:2];
                [e setVertexBytes:frame length:frame_len * sizeof(float) atIndex:3];
                encodeDraws(e, draws, draw_count, NULL);
            }
            [e endEncoding];
            id<MTLBlitCommandEncoder> b = [commands blitCommandEncoder];
            id<MTLTexture> from[3] = { still, stillId, stillDistance };
            id<MTLBuffer> to[3] = { readColor, readId, readDistance };
            for (int i = 0; i < 3; i++) {
                [b copyFromTexture:from[i] sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0, 0, 0) sourceSize:MTLSizeMake(width, height, 1)
                             toBuffer:to[i] destinationOffset:0 destinationBytesPerRow:(NSUInteger)width * 4 destinationBytesPerImage:(NSUInteger)width * height * 4];
            }
            [b endEncoding];
        }
        if (drawable) [commands presentDrawable:drawable];
        [commands commit];
        world.commands = commands;
        frameNumber += 1;
        if (read) {
            if (!finish(commands)) return 1;
            readWidth = width;
            readHeight = height;
        }
        return 0;
    }
}

uint64_t cabal_metal_read(uint8_t *rgba, size_t rgba_len, uint32_t *ids, size_t ids_len, float *depth, size_t depth_len) {
    size_t pixels = readWidth * readHeight;
    if (pixels == 0) return failWith(@"no picture was drawn to be read");
    if (rgba_len != pixels * 4 || ids_len != pixels || depth_len != pixels) return failWith(@"the picture has another size");
    memcpy(rgba, readColor.contents, pixels * 4);
    memcpy(ids, readId.contents, pixels * 4);
    memcpy(depth, readDistance.contents, pixels * 4);
    return 0;
}

// --------------------------------------------------------------------------------------------- window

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
        if (!device) return failWith(@"no GPU is open");
        if (window) return failWith(@"a window is already open");
        if (![NSThread isMainThread]) return failWith(@"a window can only open on the program's first thread");
        if (width < 64 || height < 64 || width > 8192 || height > 8192) return failWith(@"a window must be 64 to 8192 points wide and high");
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
        if (!window) return failWith(@"the system refused to open a window");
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
