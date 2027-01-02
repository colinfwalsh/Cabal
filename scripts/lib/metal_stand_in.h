// Stands in for Metal's standard library, so that clang++ can read the shaders on a machine without Apple's Metal
// compiler (scripts/check_shaders.sh). Nothing here is ever run: functions are only declared. It finds wrong names,
// types, numbers of arguments and address spaces. It knows only what the shaders use; add what a new one needs.
// `metal_that_runs.h` gives some of these functions a body.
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
// Comparing two vectors gives numbers here, 0 or -1, and those are the vectors of truth values as well. Clang 21 sometimes
// makes wrong code out of vectors of `bool`.
typedef int2 bool2;
typedef int3 bool3;
typedef int4 bool4;

// How many numbers something is made of.
template <class A> struct Parts { static constexpr int n = 1; };
#define PARTS(T) \
    template <> struct Parts<T##2> { static constexpr int n = 2; }; \
    template <> struct Parts<T##3> { static constexpr int n = 3; }; \
    template <> struct Parts<T##4> { static constexpr int n = 4; };
PARTS(float)
PARTS(int)
PARTS(uint)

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
#define kernel
#define vertex
#define fragment

// `float3(a, b)` with vectors among the arguments isn't C++, so the names become those of functions.
template <class V, class A> static void put_parts(V& out, int& at, A a) {
    if constexpr (Parts<A>::n == 1) {
        out[at++] = a;
    } else {
        for (int k = 0; k < Parts<A>::n; k++) { out[at++] = a[k]; }
    }
}
#ifndef WITH_ADDRESS_SPACES
template <class V> static void put_parts(V& out, int& at, packed_float3 a) { put_parts(out, at, (float3)a); }
#endif
#define MAKE(T, N) \
    template <class... A> static T##N make_##T##N(A... a) { \
        constexpr int given = (Parts<A>::n + ...); \
        static_assert(given == N || (sizeof...(A) == 1 && given == 1), "a vector with a wrong number of parts"); \
        T##N out{}; \
        int at = 0; \
        if constexpr (given == 1) { \
            for (int k = 0; k < N; k++) { at = k; (put_parts(out, at, a), ...); } \
        } else { \
            (put_parts(out, at, a), ...); \
        } \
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
static float2 clamp(float2, float2, float2); static float3 clamp(float3, float3, float3); static int2 clamp(int2, int2, int2); static int2 clamp(int2, int, int); static int3 clamp(int3, int3, int3);
static float mix(float, float, float); static float2 mix(float2, float2, float); static float3 mix(float3, float3, float); static float4 mix(float4, float4, float);
static float3 mix(float3, float3, float3);
static float smoothstep(float, float, float);
static float dot(float2, float2); static float dot(float3, float3); static float dot(float4, float4);
static float distance(float2, float2); static float distance(float3, float3);
static float3 cross(float3, float3);
static bool isfinite(float); static bool3 isfinite(float3); static bool isnan(float); static bool3 isnan(float3); static bool isinf(float);
static float select(float, float, bool); static float2 select(float2, float2, bool2); static float3 select(float3, float3, bool3);
static int3 select(int3, int3, bool3);
static uint popcount(uint); static uint2 popcount(uint2); static uint ctz(uint); static uint clz(uint);
template <class T, class U> static T as_type(U);
static void discard_fragment();
struct atomic_uint { uint kept; };
enum memory_order { memory_order_relaxed };
static uint atomic_fetch_add_explicit(volatile device atomic_uint*, uint, memory_order);
static uint atomic_fetch_min_explicit(volatile device atomic_uint*, uint, memory_order);
static uint atomic_fetch_or_explicit(volatile device atomic_uint*, uint, memory_order);
static uint atomic_load_explicit(const volatile device atomic_uint*, memory_order);
static void atomic_store_explicit(volatile device atomic_uint*, uint, memory_order);
static bool atomic_compare_exchange_weak_explicit(volatile device atomic_uint*, thread uint*, uint, memory_order, memory_order);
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
