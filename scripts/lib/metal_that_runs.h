// Gives a body to those functions of metal_stand_in.h that the shaders for air, dust, exposure, chips and rays use, so that
// they can run on the processor (scripts/check_air_shader.py, check_chip_shader.py and check_ray_shader.py). Where Metal
// leaves a result open, such as the last bits of `exp`, this is one of the results it allows, and not the one of a
// graphics processor.
//
// Include it within a namespace and after every header of C++, or its names meet those of C.
#include "metal_stand_in.h"

#undef kernel
#undef vertex
#undef fragment
// The compiler leaves out what nobody calls, and with it calls of functions that have no body here.
#define kernel static
#define vertex static
#define fragment static

#define EACH(NAME, BODY) \
    static float NAME(float x) { return BODY; } \
    static float2 NAME(float2 a) { for (int k = 0; k < 2; k++) { a[k] = NAME(a[k]); } return a; } \
    static float3 NAME(float3 a) { for (int k = 0; k < 3; k++) { a[k] = NAME(a[k]); } return a; } \
    static float4 NAME(float4 a) { for (int k = 0; k < 4; k++) { a[k] = NAME(a[k]); } return a; }
EACH(sqrt, __builtin_sqrtf(x))
EACH(floor, __builtin_floorf(x))
EACH(round, __builtin_roundf(x))
EACH(ceil, __builtin_ceilf(x))
EACH(abs, __builtin_fabsf(x))
EACH(fabs, __builtin_fabsf(x))
EACH(exp, __builtin_expf(x))
EACH(exp2, __builtin_exp2f(x))
EACH(log, __builtin_logf(x))
EACH(log2, __builtin_log2f(x))
EACH(sin, __builtin_sinf(x))
EACH(cos, __builtin_cosf(x))
EACH(fract, x - __builtin_floorf(x))

// Like Metal's, these give the other number when one is none.
static float min(float a, float b) { return __builtin_fminf(a, b); }
static float max(float a, float b) { return __builtin_fmaxf(a, b); }
static uint min(uint a, uint b) { return a < b ? a : b; }
static uint max(uint a, uint b) { return a > b ? a : b; }
static int min(int a, int b) { return a < b ? a : b; }
static int max(int a, int b) { return a > b ? a : b; }
#define PAIRS(T, N) \
    static T##N min(T##N a, T##N b) { for (int k = 0; k < N; k++) { a[k] = min(a[k], b[k]); } return a; } \
    static T##N max(T##N a, T##N b) { for (int k = 0; k < N; k++) { a[k] = max(a[k], b[k]); } return a; }
PAIRS(uint, 2)
PAIRS(float, 2)
PAIRS(float, 3)
PAIRS(float, 4)
PAIRS(int, 3)
static float2 min(float2 a, float b) { return min(a, (float2){b, b}); }
static float3 min(float3 a, float b) { return min(a, (float3){b, b, b}); }
static float3 max(float3 a, float b) { return max(a, (float3){b, b, b}); }
static float4 max(float4 a, float b) { return max(a, (float4){b, b, b, b}); }
static uint2 min(uint2 a, uint b) { return min(a, (uint2){b, b}); }
static uint2 max(uint2 a, uint b) { return max(a, (uint2){b, b}); }

static float clamp(float x, float low, float high) { return min(max(x, low), high); }
static uint clamp(uint x, uint low, uint high) { return min(max(x, low), high); }
static int clamp(int x, int low, int high) { return min(max(x, low), high); }
static float2 clamp(float2 a, float2 low, float2 high) { return min(max(a, low), high); }
static float3 clamp(float3 a, float3 low, float3 high) { return min(max(a, low), high); }
static int3 clamp(int3 a, int3 low, int3 high) { return min(max(a, low), high); }
static float2 clamp(float2 a, float low, float high) { return clamp(a, (float2){low, low}, (float2){high, high}); }
static float3 clamp(float3 a, float low, float high) { return clamp(a, (float3){low, low, low}, (float3){high, high, high}); }

static float saturate(float x) { return clamp(x, 0.0f, 1.0f); }
static float smoothstep(float low, float high, float x) {
    float t = saturate((x - low) / (high - low));
    return t * t * (3.0f - 2.0f * t);
}

static float mix(float a, float b, float t) { return a + (b - a) * t; }
static float2 mix(float2 a, float2 b, float t) { return a + (b - a) * t; }
static float3 mix(float3 a, float3 b, float t) { return a + (b - a) * t; }
static float4 mix(float4 a, float4 b, float t) { return a + (b - a) * t; }

static float dot(float2 a, float2 b) { return a.x * b.x + a.y * b.y; }
static float dot(float3 a, float3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
static float dot(float4 a, float4 b) { return a.x * b.x + a.y * b.y + a.z * b.z + a.w * b.w; }
static float length(float2 a) { return sqrt(dot(a, a)); }
static float length(float3 a) { return sqrt(dot(a, a)); }
static float3 normalize(float3 a) { return a / length(a); }
static float3 cross(float3 a, float3 b) { return (float3){a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x}; }
static bool isfinite(float x) { return __builtin_isfinite(x); }
static bool isnan(float x) { return __builtin_isnan(x); }
static bool3 isnan(float3 a) { return (bool3){isnan(a.x), isnan(a.y), isnan(a.z)}; }
static float3 select(float3 no, float3 yes, bool3 which) {
    for (int k = 0; k < 3; k++) { no[k] = which[k] ? yes[k] : no[k]; }
    return no;
}
static int3 select(int3 no, int3 yes, bool3 which) {
    for (int k = 0; k < 3; k++) { no[k] = which[k] ? yes[k] : no[k]; }
    return no;
}
static bool any(bool3 a) { return a.x != 0 || a.y != 0 || a.z != 0; }
static bool all(bool2 a) { return a.x != 0 && a.y != 0; }
static bool all(bool3 a) { return a.x != 0 && a.y != 0 && a.z != 0; }
template <class T, class U> static T as_type(U a) {
    static_assert(sizeof(T) == sizeof(U));
    T out;
    __builtin_memcpy(&out, &a, sizeof(T));
    return out;
}

static uint popcount(uint a) { return uint(__builtin_popcount(a)); }

// One thread runs after the other here.
static uint atomic_fetch_add_explicit(volatile atomic_uint* a, uint more, memory_order) {
    uint before = a->kept;
    a->kept = before + more;
    return before;
}
static uint atomic_fetch_min_explicit(volatile atomic_uint* a, uint other, memory_order) {
    uint before = a->kept;
    a->kept = other < before ? other : before;
    return before;
}
static uint atomic_fetch_or_explicit(volatile atomic_uint* a, uint other, memory_order) {
    uint before = a->kept;
    a->kept = before | other;
    return before;
}
static uint atomic_load_explicit(const volatile atomic_uint* a, memory_order) { return a->kept; }
static void atomic_store_explicit(volatile atomic_uint* a, uint wanted, memory_order) { a->kept = wanted; }
// Every fifth try fails for no reason, as it may on a GPU.
static bool atomic_compare_exchange_weak_explicit(volatile atomic_uint* a, uint* expected, uint wanted, memory_order, memory_order) {
    static uint tries = 0;
    uint before = a->kept;
    bool good = before == *expected && ++tries % 5 != 0;
    if (good) { a->kept = wanted; }
    *expected = before;
    return good;
}

static float3 operator*(float3x3 m, float3 v) { return m[0] * v.x + m[1] * v.y + m[2] * v.z; }
static float3 operator*(float3 v, float3x3 m) { return (float3){dot(v, m[0]), dot(v, m[1]), dot(v, m[2])}; }
inline level::level(float) {}

// Pictures that lie in the processor's memory, layer after layer.
template <> struct depth2d_array<float> {
    const float* texels;
    uint width, height, layers;
    float read(uint2 at, uint layer, uint = 0) const {
        if (at.x >= width || at.y >= height || layer >= layers) { __builtin_trap(); }
        return texels[(layer * height + at.y) * width + at.x];
    }
    uint get_width(uint = 0) const { return width; }
    uint get_height(uint = 0) const { return height; }
    uint get_array_size() const { return layers; }
};
template <> struct texture2d_array<float> {
    const float4* texels;
    uint width, height, layers;
    float4 read(uint2 at, uint layer, uint = 0) const {
        if (at.x >= width || at.y >= height || layer >= layers) { __builtin_trap(); }
        return texels[(layer * height + at.y) * width + at.x];
    }
    // Whatever the sampler says, the picture repeats itself, and four texels are blended. It has one size only.
    float4 sample(sampler, float2 at, uint layer, level) const {
        float2 q = {at.x * float(width) - 0.5f, at.y * float(height) - 0.5f}, corner = floor(q), part = q - corner;
        float4 sum = {0, 0, 0, 0};
        for (int k = 0; k < 4; k++) {
            int x = int(corner.x) + k % 2, y = int(corner.y) + k / 2;
            uint2 texel = {uint(x - int(width) * int(floor(float(x) / float(width)))), uint(y - int(height) * int(floor(float(y) / float(height))))};
            sum += read(texel, layer) * ((k % 2 == 0 ? 1 - part.x : part.x) * (k / 2 == 0 ? 1 - part.y : part.y));
        }
        return sum;
    }
    uint get_width(uint = 0) const { return width; }
    uint get_height(uint = 0) const { return height; }
    uint get_array_size() const { return layers; }
};
