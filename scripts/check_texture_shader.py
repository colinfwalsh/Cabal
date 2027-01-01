#!/usr/bin/env python3
"""Runs the shaders of textures on the processor and compares them with the software renderer.

    blood build cabal_bench.main --release --lto full -o build/cabal_bench
    scripts/check_texture_shader.py build/cabal_bench

`pkg/cabal_metal/src/texture_shaders.blood` calculates once more what `texture_sample.blood`, `surface_material.blood`,
`soft_coat.blood` and `built.blood` do. This compiles that text as C++, with the few types and functions of Metal that it
uses, and gives it the places of `cabal_bench shader-cases`. No GPU is used. It needs `clang++`.

It proves the arithmetic of these functions. It proves nothing about the shaders that call them, nor about a GPU.
"""

import pathlib
import re
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHADER = ROOT / "pkg/cabal_metal/src/texture_shaders.blood"

# Only the overloads that Metal has: a call that mixes types is refused here as well.
BEFORE = r"""
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#define device
#define constant static const
typedef uint32_t uint;
// Its own room, because the C++ library has functions of the same names.
namespace shader {
struct float2 {
    float x, y;
    float2() : x(0), y(0) {}
    float2(float a, float b) : x(a), y(b) {}
};
struct float3 {
    float x, y, z;
    float3() : x(0), y(0), z(0) {}
    float3(float a, float b, float c) : x(a), y(b), z(c) {}
};
struct float4 {
    float x, y, z, w;
    float4() : x(0), y(0), z(0), w(0) {}
    float4(float a, float b, float c, float d) : x(a), y(b), z(c), w(d) {}
};
static float3 operator+(float3 a, float3 b) { return float3(a.x + b.x, a.y + b.y, a.z + b.z); }
static float3 operator-(float3 a, float3 b) { return float3(a.x - b.x, a.y - b.y, a.z - b.z); }
static float3 operator*(float3 a, float b) { return float3(a.x * b, a.y * b, a.z * b); }
static float4 operator+(float4 a, float4 b) { return float4(a.x + b.x, a.y + b.y, a.z + b.z, a.w + b.w); }
static float4 operator-(float4 a, float4 b) { return float4(a.x - b.x, a.y - b.y, a.z - b.z, a.w - b.w); }
static float4 operator*(float4 a, float b) { return float4(a.x * b, a.y * b, a.z * b, a.w * b); }
static float dot(float3 a, float3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
static float3 cross(float3 a, float3 b) { return float3(a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x); }
#define PICK(T) \
    static T min(T a, T b) { return a < b ? a : b; } \
    static T max(T a, T b) { return a > b ? a : b; } \
    static T clamp(T v, T a, T b) { return min(max(v, a), b); }
PICK(int) PICK(uint) PICK(float)
static float sqrt(float x) { return std::sqrt(x); }
static float fabs(float x) { return std::fabs(x); }
static float floor(float x) { return std::floor(x); }
template <class T, class F> static T as_type(F from) { T to; static_assert(sizeof to == sizeof from, ""); memcpy(&to, &from, sizeof to); return to; }
"""

AFTER = r"""
}
using namespace shader;

struct Words {
    std::vector<uint> all;
    size_t at = 0;
    uint next() { if (at >= all.size()) { printf("the file ends too early\n"); exit(1); } return all[at++]; }
    float number() { return as_type<float>(next()); }
    float2 two() { float x = number(); return float2(x, number()); }
    float3 three() { float x = number(), y = number(); return float3(x, y, number()); }
    std::vector<uint> table() {
        std::vector<uint> out(next());
        for (uint& w : out) w = next();
        return out;
    }
};

// How far a group of answers is off, and how many are further off than allowed. The software renderer calculates with
// 64 bits, so a place on the very edge of a texel or of a hole may fall to the other side here.
struct Tally {
    const char* name;
    double allowed;
    long count = 0, off = 0;
    double worst = 0;
    void see(double shader, double software) {
        double d = std::fabs(shader - software);
        count++;
        if (!(d <= allowed)) { off++; } else if (d > worst) { worst = d; }
    }
    bool tell(double share) {
        bool good = count > 0 && off <= share * count;
        printf("%s  %s: %ld numbers, at most %.2g apart, %ld further than %.2g\n", good ? "ok    " : "FAILED", name, count, worst, off, allowed);
        return good;
    }
};

int main(int argc, char** argv) {
    Words w;
    FILE* f = fopen(argv[1], "rb");
    if (!f) { printf("no cases\n"); return 1; }
    uint part[4096];
    for (size_t n; (n = fread(part, 4, 4096, f)) > 0;) { w.all.insert(w.all.end(), part, part + n); }
    fclose(f);

    std::vector<uint> texels = w.table(), rows = w.table(), surfaces = w.table(), built = w.table();
    if (sizeof(TextureRow) != 64 || sizeof(SurfaceRow) != 288) { printf("the rows have other lengths\n"); return 1; }
    TextureData t;
    t.texels = texels.data();
    t.rows = (const TextureRow*)rows.data();
    t.texel_count = uint(texels.size());
    t.row_count = uint(rows.size() / 16);
    const SurfaceRow* materials = (const SurfaceRow*)surfaces.data();
    const uint material_count = uint(surfaces.size() / 72);

    Tally color{"colours and alpha", 0.0005}, metal{"metal, roughness and occlusion", 0.0005}, lean{"normals of textures", 0.0005};
    Tally holes{"holes and glass", 0}, sides{"sides of a box", 0}, laid{"laid pictures", 1e-4}, bent{"bent normals", 1e-4};
    Tally along{"directions of u", 1e-3}, hands{"hands of pictures", 0}, solid{"voxels as built", 0};
    for (uint n = w.next(); n > 0; n--) {
        const SurfaceRow& m = materials[min(w.next(), material_count - 1u)];
        TexturePlace p;
        p.at0 = w.two();
        p.at1 = w.two();
        TextureStep* steps[2] = {&p.step0, &p.step1};
        for (TextureStep* s : steps) { s->u_right = w.number(); s->v_right = w.number(); s->u_down = w.number(); s->v_down = w.number(); }
        Mapped s = read_material(t, m, p);
        float3 c = w.three();
        color.see(s.base.x, c.x); color.see(s.base.y, c.y); color.see(s.base.z, c.z);
        color.see(s.alpha, w.number());
        metal.see(s.metallic, w.number());
        metal.see(s.roughness, w.number());
        metal.see(s.ao, w.number());
        float3 g = w.three();
        color.see(s.glow.x, g.x); color.see(s.glow.y, g.y); color.see(s.glow.z, g.z);
        float3 l = w.three();
        lean.see(s.lean.x, l.x); lean.see(s.lean.y, l.y); lean.see(s.lean.z, l.z);
        holes.see(opening_at(t, m, p), w.next());
        holes.see(blocks_light(t, m, p) ? 1 : 0, w.next());
    }
    for (uint n = w.next(); n > 0; n--) {
        float3 normal = w.three(), at = w.three(), right = w.three(), down = w.three(), leaning = w.three();
        float repeat = w.number(), hand = w.number();
        uint side = side_toward(normal);
        TexturePlace p = lay_on_side(side, at, right, down, repeat);
        sides.see(side, w.next());
        // In repeats: where pictures are laid far from their corner, 32 bits have fewer places left.
        float2 place = w.two();
        laid.see((p.at0.x - place.x) * min(repeat, 1.0f), 0);
        laid.see((p.at0.y - place.y) * min(repeat, 1.0f), 0);
        float2 a = w.two(), b = w.two();
        laid.see(p.step0.u_right, a.x); laid.see(p.step0.v_right, a.y); laid.see(p.step0.u_down, b.x); laid.see(p.step0.v_down, b.y);
        float3 to = lean_normal(normal, right_on_side(side), hand, leaning), want = w.three();
        bent.see(to.x, want.x); bent.see(to.y, want.y); bent.see(to.z, want.z);
    }
    for (uint n = w.next(); n > 0; n--) {
        const SurfaceRow& m = materials[min(w.next(), material_count - 1u)];
        float3 normal = w.three(), right = w.three(), down = w.three();
        float2 a = w.two(), b = w.two();
        float4 d = direction_of_u(normal, right, down, a, b, m.color);
        float3 want = w.three();
        along.see(d.x, want.x); along.see(d.y, want.y); along.see(d.z, want.z);
        hands.see(d.w, w.number());
    }
    for (uint n = w.next(); n > 0; n--) {
        int x = int(w.next()), y = int(w.next()), z = int(w.next());
        solid.see(was_solid(built.data(), uint(built.size()), 0u, x, y, z) ? 1 : 0, w.next());
    }
    Tally rubble{"loose rubble", 1e-5};
    for (uint n = w.next(); n > 0; n--) {
        uint axis = w.next();
        float3 offset = w.three();
        float a = w.number(), b = w.number(), fade = w.number();
        float4 f = rubble_facet(axis, offset, a, b, fade);
        rubble.see(f.x, w.number()); rubble.see(f.y, w.number()); rubble.see(f.z, w.number()); rubble.see(f.w, w.number());
    }
    if (w.at != w.all.size()) { printf("the file is longer than it says\n"); return 1; }
    bool good = true;
    good &= color.tell(0.0005); good &= metal.tell(0.0005); good &= lean.tell(0.0005); good &= holes.tell(0.0003);
    good &= sides.tell(0); good &= laid.tell(0); good &= bent.tell(0.001);
    good &= along.tell(0.002); good &= hands.tell(0); good &= solid.tell(0); good &= rubble.tell(0);
    return good ? 0 : 1;
}
"""


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    text = re.search(r'"""\n(.*)"""', SHADER.read_text(), re.S)
    if not text:
        print(f"no shader found in {SHADER}")
        return 1
    bench = pathlib.Path(sys.argv[1]).resolve()
    tables = subprocess.run([bench, "shaders"], check=True, capture_output=True, text=True).stdout
    light = re.search(r"constant float LIGHT_OF_BYTE\[256\] = \{.*?\};\n", tables, re.S)
    if not light:
        print("the shaders have no table LIGHT_OF_BYTE")
        return 1
    with tempfile.TemporaryDirectory() as made:
        folder = pathlib.Path(made)
        (folder / "shader.cpp").write_text(BEFORE + light.group(0) + text.group(1) + AFTER)
        subprocess.run(
            ["clang++", "-std=c++17", "-O2", "-fno-strict-aliasing", "-ffp-contract=off", "-fsanitize=undefined", "-fsanitize-trap=undefined",
             "-o", folder / "shader", folder / "shader.cpp"], check=True)
        subprocess.run([bench, "shader-cases", "--out", folder / "cases"], check=True, stdout=subprocess.DEVNULL)
        r = subprocess.run([folder / "shader", folder / "cases"], capture_output=True, text=True)
        print((r.stdout + r.stderr).strip() or "nothing was compared")
        if r.returncode < 0:
            print(f"the shader stopped with signal {-r.returncode}: a number has no place in its type")
    return 1 if r.returncode != 0 or not r.stdout else 0


if __name__ == "__main__":
    sys.exit(main())
