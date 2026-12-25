// Stands in for Metal's standard library, so that clang++ can read the shaders on a machine without Apple's Metal
// compiler (scripts/check_shaders.sh). It finds wrong names, types, numbers of arguments and address spaces. It knows only
// what the shaders use; add what a new one needs. Most functions are only declared, for nothing is run there. With CAN_RUN
// those at the end get a body, so that scripts/check_skin_shader.py can run a few shaders on the processor.
#include <stddef.h>
#include <stdint.h>

typedef uint32_t uint;
typedef uint64_t ulong;

#define VECTORS(T) \
    typedef T T##2 __attribute__((ext_vector_type(2))); \
    typedef T T##3 __attribute__((ext_vector_type(3))); \
    typedef T T##4 __attribute__((ext_vector_type(4)));
VECTORS(float)
VECTORS(int)
VECTORS(uint)
VECTORS(bool)

// How many numbers something is made of.
template <class A> struct Parts { static constexpr int n = 1; };
#define PARTS(T) \
    template <> struct Parts<T##2> { static constexpr int n = 2; }; \
    template <> struct Parts<T##3> { static constexpr int n = 3; }; \
    template <> struct Parts<T##4> { static constexpr int n = 4; };
PARTS(float)
PARTS(int)
PARTS(uint)
PARTS(bool)

#ifdef WITH_ADDRESS_SPACES
// C++ can't copy a class out of another address space, so here it is a vector. Its size is wrong then.
typedef float3 packed_float3;
#define device __attribute__((address_space(1)))
#define constant const __attribute__((address_space(2)))
#else
struct packed_float3 {
    float x, y, z;
    packed_float3() = default;
    packed_float3(float3 a) : x(a.x), y(a.y), z(a.z) {}
    operator float3() const { return (float3){x, y, z}; }
};
template <> struct Parts<packed_float3> { static constexpr int n = 3; };
#define device
#define constant const
#endif
#define thread
#ifdef CAN_RUN
// What nobody calls is then left out, and with it the calls of functions without a body.
#define kernel static
#define vertex static
#define fragment static
#else
#define kernel
#define vertex
#define fragment
#endif

// Writes the numbers of `a` to `out`, from `at` on.
template <class T, class A> static void put(T* out, int& at, A a) { out[at++] = T(a); }
#define PUT(T, N) template <class U> static void put(U* out, int& at, T##N a) { for (int k = 0; k < N; k++) { out[at++] = U(a[k]); } }
#define PUTS(T) PUT(T, 2) PUT(T, 3) PUT(T, 4)
PUTS(float) PUTS(int) PUTS(uint) PUTS(bool)
#ifndef WITH_ADDRESS_SPACES
template <class U> static void put(U* out, int& at, packed_float3 a) { put(out, at, float3(a)); }
#endif

// `float3(a, b)` with vectors among the arguments isn't C++, so the names become those of functions.
#define MAKE(T, N) \
    template <class... A> static T##N make_##T##N(A... a) { \
        constexpr int given = (Parts<A>::n + ...); \
        static_assert(given == N || (sizeof...(A) == 1 && given == 1), "a vector with a wrong number of parts"); \
        T parts[N < given ? given : N] = {}; \
        int at = 0; \
        (put(parts, at, a), ...); \
        T##N out; \
        for (int k = 0; k < N; k++) { out[k] = parts[given == 1 ? 0 : k]; } \
        return out; \
    }
MAKE(float, 2)
MAKE(float, 3)
MAKE(float, 4)
MAKE(int, 2)
MAKE(int, 3)
MAKE(int, 4)
MAKE(uint, 2)
MAKE(uint, 3)
MAKE(uint, 4)

#define ONE(NAME) static float NAME(float); static float2 NAME(float2); static float3 NAME(float3); static float4 NAME(float4);
#define TWO(NAME) \
    static float NAME(float, float); static float2 NAME(float2, float2); static float3 NAME(float3, float3); static float4 NAME(float4, float4);
#define WHOLE(NAME) \
    static int NAME(int, int); static uint NAME(uint, uint); static int2 NAME(int2, int2); static uint2 NAME(uint2, uint2); static uint3 NAME(uint3, uint3); \
    static uint2 NAME(uint2, uint); static uint3 NAME(uint3, uint); static float2 NAME(float2, float); static float3 NAME(float3, float); static float4 NAME(float4, float);
#define LENGTHS(NAME) static float NAME(float2); static float NAME(float3); static float NAME(float4);
#define TESTS(NAME) static bool NAME(bool2); static bool NAME(bool3); static bool NAME(bool4);
ONE(sqrt) ONE(rsqrt) ONE(floor) ONE(ceil) ONE(round) ONE(rint) ONE(trunc) ONE(fract) ONE(fabs) ONE(abs) ONE(sign) ONE(saturate)
ONE(exp) ONE(exp2) ONE(log) ONE(log2) ONE(sin) ONE(cos) ONE(tan) ONE(acos) ONE(normalize) ONE(dfdx) ONE(dfdy) ONE(fwidth)
TWO(min) TWO(max) TWO(pow) TWO(step) TWO(fmod) TWO(atan2) TWO(reflect)
WHOLE(min) WHOLE(max)
LENGTHS(length) LENGTHS(length_squared)
TESTS(any) TESTS(all)
static int abs(int);
static float clamp(float, float, float); static int clamp(int, int, int); static uint clamp(uint, uint, uint); static long clamp(long, long, long);
static float2 clamp(float2, float, float); static float3 clamp(float3, float, float); static float4 clamp(float4, float, float);
static float2 clamp(float2, float2, float2); static float3 clamp(float3, float3, float3); static int2 clamp(int2, int2, int2); static int2 clamp(int2, int, int);
static float mix(float, float, float); static float2 mix(float2, float2, float); static float3 mix(float3, float3, float); static float4 mix(float4, float4, float);
static float3 mix(float3, float3, float3);
static float smoothstep(float, float, float);
static float dot(float2, float2); static float dot(float3, float3); static float dot(float4, float4);
static float distance(float2, float2); static float distance(float3, float3);
static float3 cross(float3, float3);
static bool isfinite(float); static bool3 isfinite(float3); static bool isnan(float); static bool3 isnan(float3); static bool isinf(float);
static float select(float, float, bool); static float2 select(float2, float2, bool2); static float3 select(float3, float3, bool3);
static uint popcount(uint); static uint2 popcount(uint2); static uint ctz(uint); static uint clz(uint);
template <class T, class U> static T as_type(U);
static void discard_fragment();
#define INFINITY __builtin_inff()

struct float3x3 {
    float3 columns[3];
    float3x3(float3 a, float3 b, float3 c) : columns{a, b, c} {}
    float3 operator[](int k) const { return columns[k]; }
};
static float3 operator*(float3x3, float3);
static float3 operator*(float3, float3x3);

namespace address { enum Kind { repeat, mirrored_repeat, clamp_to_edge, clamp_to_zero }; }
namespace filter { enum Kind { nearest, linear }; }
namespace mip_filter { enum Kind { none, nearest, linear }; }
struct sampler { template <class... A> constexpr sampler(A...) {} };
struct level { level(float); };
template <class T> struct texture2d {
    float4 sample(sampler, float2) const; float4 sample(sampler, float2, level) const; float4 read(uint2, uint = 0) const;
    uint get_width(uint = 0) const; uint get_height(uint = 0) const;
};
template <class T> struct texture2d_array {
    float4 sample(sampler, float2, uint) const; float4 sample(sampler, float2, uint, level) const; float4 read(uint2, uint, uint = 0) const;
    uint get_width(uint = 0) const; uint get_height(uint = 0) const; uint get_array_size() const;
};
template <class T> struct depth2d {
    float sample(sampler, float2) const; float read(uint2, uint = 0) const; uint get_width(uint = 0) const; uint get_height(uint = 0) const;
};
template <class T> struct depth2d_array {
    float sample(sampler, float2, uint) const; float read(uint2, uint, uint = 0) const;
    uint get_width(uint = 0) const; uint get_height(uint = 0) const; uint get_array_size() const;
};

#ifdef CAN_RUN
// Calculates each part alone.
#define EACH(NAME, V, N, ARGS, PART) static V NAME ARGS { V out; for (int k = 0; k < N; k++) { out[k] = PART; } return out; }
#define RUN_ONE(NAME, BODY) \
    static float NAME(float a) { return BODY; } \
    EACH(NAME, float2, 2, (float2 a), NAME(a[k])) EACH(NAME, float3, 3, (float3 a), NAME(a[k])) EACH(NAME, float4, 4, (float4 a), NAME(a[k]))
#define RUN_TWO(NAME, BODY) \
    static float NAME(float a, float b) { return BODY; } \
    EACH(NAME, float2, 2, (float2 a, float2 b), NAME(a[k], b[k])) EACH(NAME, float3, 3, (float3 a, float3 b), NAME(a[k], b[k])) \
    EACH(NAME, float4, 4, (float4 a, float4 b), NAME(a[k], b[k])) EACH(NAME, float2, 2, (float2 a, float b), NAME(a[k], b)) \
    EACH(NAME, float3, 3, (float3 a, float b), NAME(a[k], b)) EACH(NAME, float4, 4, (float4 a, float b), NAME(a[k], b)) \
    static int NAME(int a, int b) { return BODY; } static uint NAME(uint a, uint b) { return BODY; }
RUN_ONE(sqrt, __builtin_sqrtf(a)) RUN_ONE(floor, __builtin_floorf(a)) RUN_ONE(abs, __builtin_fabsf(a)) RUN_ONE(fabs, __builtin_fabsf(a))
RUN_TWO(min, b < a ? b : a) RUN_TWO(max, a < b ? b : a)
static float dot(float2 a, float2 b) { return a.x * b.x + a.y * b.y; }
static float dot(float3 a, float3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
static float dot(float4 a, float4 b) { return a.x * b.x + a.y * b.y + a.z * b.z + a.w * b.w; }
static float3 cross(float3 a, float3 b) { return a.yzx * b.zxy - a.zxy * b.yzx; }
static float length(float3 a) { return sqrt(dot(a, a)); }
static float3 normalize(float3 a) { return a / length(a); }
static uint clamp(uint a, uint low, uint high) { return min(max(a, low), high); }
template <class T, class U> static T as_type(U a) { return __builtin_bit_cast(T, a); }
#endif

#ifdef WITH_ADDRESS_SPACES
#define static_assert(...)
#endif
#define float2(...) make_float2(__VA_ARGS__)
#define float3(...) make_float3(__VA_ARGS__)
#define float4(...) make_float4(__VA_ARGS__)
#define int2(...) make_int2(__VA_ARGS__)
#define int3(...) make_int3(__VA_ARGS__)
#define int4(...) make_int4(__VA_ARGS__)
#define uint2(...) make_uint2(__VA_ARGS__)
#define uint3(...) make_uint3(__VA_ARGS__)
#define uint4(...) make_uint4(__VA_ARGS__)
