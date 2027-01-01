#!/usr/bin/env python3
"""Runs the shaders of chips on the processor and compares them with the software renderer.

    blood build cabal_bench.main --release --lto full -o build/cabal_bench
    scripts/check_chip_shader.py build/cabal_bench

This compiles the whole text of the shaders as C++, with `scripts/lib/metal_that_runs.h` in the place of Metal's library,
and calls the kernel `place_chips` and the vertex shaders `chip_vertex` and `chip_shadow_vertex` of
`pkg/cabal_metal/src/chip_shaders.blood`. They read the very buffers that a frame would send. `cabal_bench chip-cases`
writes those, and where the chips are in software (`pkg/cabal_render/src/chip_shader_cases.blood`). No GPU is used. It
needs `clang++`.

It proves the arithmetic of these functions and that they read their buffers as the engine writes them. It proves nothing
about a GPU: neither how fast it is, nor its own ground maps, nor that its threads wait for each other where they must.
"""

import pathlib
import subprocess
import sys
import tempfile

LIB = pathlib.Path(__file__).resolve().parent / "lib"

BEFORE = r"""
#include <cstdio>
#include <stdint.h>
#include <vector>
namespace shaders {
#include "metal_that_runs.h"
"""

AFTER = r"""
}
int main(int count, char** args) { return shaders::run(count, args); }
"""

MAIN = r"""
struct Words {
    std::vector<uint> all;
    size_t at = 0;
    uint next() { if (at >= all.size()) { printf("the file ends too early\n"); __builtin_trap(); } return all[at++]; }
    float number() { return as_type<float>(next()); }
    float3 three() { float x = number(), y = number(), z = number(); return make_float3(x, y, z); }
    // Vectors lie at multiples of 16 bytes.
    std::vector<float4> table(uint& words) {
        words = next();
        std::vector<float4> out((words + 3) / 4);
        for (uint k = 0; k < words; k++) { ((uint*)out.data())[k] = next(); }
        return out;
    }
};

struct Wrong {
    const char* name;
    long count = 0, all = 0;
    double worst = 0;
    void see(double off, double most) {
        all++;
        if (!(off <= most)) { count++; }
        if (!(off <= worst)) { worst = off; }
    }
    // `share` is how many may be off.
    bool tell(double share) const {
        bool good = all > 0 && count <= share * all;
        printf("%-4s %-46s %6ld of %6ld are off (at most %.3f of them), the worst by %.6f\n", good ? "ok" : "BAD", name, count, all, share, worst);
        return good;
    }
};

static float3 xyz(float4 v) { return make_float3(v.x, v.y, v.z); }
static double apart(float3 a, float3 b) { return length(a - b); }

// How high the uppermost thing in a ground map is, at a place seen from above.
static float top_at(const depth2d_array<float>& maps, const View& v, uint layer, float x, float z) {
    float4 at = make_float4(x, 0, z, 1);
    float side = maps.width;
    uint column = uint(clamp((0.5f + 0.5f * dot(v.x, at)) * side, 0.0f, side - 1)), row = uint(clamp((0.5f - 0.5f * dot(v.y, at)) * side, 0.0f, side - 1));
    return (maps.texels[(size_t(layer) * maps.width + row) * maps.width + column] - v.z.w) / v.z.y;
}

// The sides of a chip that are drawn have to be those that the camera sees, whole and in their place.
static void see_sides(uint which, uint count, const Chip& c, const Frame& f, const View& view, const Chip* chips, Wrong& sides, Wrong& places) {
    float3 axes[3] = {xyz(c.x), xyz(c.y), xyz(c.z)}, middle = xyz(c.center);
    double seen_area = 0, right_area = 0;
    for (int k = 0; k < 3; k++) {
        float3 u = axes[(k + 1) % 3], v = axes[(k + 2) % 3], n = axes[k] / length(axes[k]);
        // How far the camera is before each of the two sides.
        float before = dot(-middle, n) - length(axes[k]), behind = dot(middle, n) - length(axes[k]);
        if (before > 0 || behind > 0) { right_area += 4 * length(u) * length(v); }
    }
    for (uint t = 0; t < CHIP_CORNERS; t += 3) {
        ChipPoint p[3];
        for (uint k = 0; k < 3; k++) { p[k] = chip_vertex(which * CHIP_CORNERS + t + k, f, view, chips); }
        if (p[0].clip.x == 0 && p[0].clip.y == 0 && p[0].clip.z == 0 && p[0].clip.w == 1) { continue; }
        float3 across = cross(p[1].world - p[0].world, p[2].world - p[0].world);
        seen_area += 0.5 * length(across);
        // It faces the camera, and so does its normal.
        sides.see(dot(p[0].normal, p[0].world) < 0 ? 0 : 1, 0.5);
        sides.see(1 - abs(dot(p[0].normal, across / length(across))), 1e-3);
        for (uint k = 0; k < 3; k++) {
            float3 from = p[k].world - middle;
            for (int a = 0; a < 3; a++) { places.see(abs(abs(dot(from, axes[a]) / dot(axes[a], axes[a])) - 1), 2e-3); }
            float4 at = p[k].clip;
            float depth = dot(p[k].world, f.forward.xyz);
            places.see(abs(at.w - depth), 1e-3);
            places.see(abs(at.x / at.w - dot(p[k].world, f.right.xyz) / (depth * f.right.w)), 1e-3);
            places.see(abs(at.y / at.w - dot(p[k].world, f.up.xyz) / (depth * f.up.w)), 1e-3);
        }
    }
    sides.see(abs(float(seen_area - right_area)) / (right_area > 0 ? right_area : 1), 1e-2);
}

static bool check_scene(Words& w, const Scene& s) {
    printf("%s\n", s.name);
    uint words;
    std::vector<float4> frame = w.table(words), views = w.table(words), rows = w.table(words);
    const Frame& f = *(const Frame*)frame.data();
    const View* v = (const View*)views.data();
    const uint* table = (const uint*)rows.data();
    const ChipHead& head = *(const ChipHead*)table;
    depth2d_array<float> maps;
    maps.width = maps.height = w.next();
    maps.layers = w.next();
    std::vector<float> depths(size_t(maps.width) * maps.height * maps.layers);
    for (float& d : depths) { d = w.number(); }
    maps.texels = depths.data();
    if (head.grounds != maps.layers || head.first_view + head.grounds != f.views || head.grounds < s.maps) {
        printf("BAD  %u ground maps after %u of %u views\n", head.grounds, head.first_view, f.views);
        return false;
    }

    // One more than there are, which has to stay as it is.
    if (f.chips != head.chips) {
        printf("BAD  frame has %u chips and placement has %u\n", f.chips, head.chips);
        return false;
    }
    uint count = head.chips;
    std::vector<Chip> chips(count + 1);
    __builtin_memset((void*)chips.data(), 255, chips.size() * sizeof(Chip));
    for (uint t = 0; t < (head.puffs + 1) * MAX_PUFF_CHIPS; t++) { place_chips(t, f, v, chips.data(), table, maps); }
    for (uint k = 0; k < sizeof(Chip) / 4; k++) {
        if (((const uint*)&chips[count])[k] != 0xffffffffu) { printf("BAD  it wrote behind the last chip\n"); return false; }
    }
    if (w.next() != count) { printf("BAD  there is another number of chips\n"); return false; }

    Wrong gone{"gone, or there"}, flying{"in the air: place"}, resting{"lying: place"}, buried{"within something: hidden there"};
    Wrong turn{"sides"}, looks{"colour, roughness, metal"}, sides{"which sides are drawn"}, places{"corners"}, shadows{"which ones cast shadows"};
    long kinds[4] = {0, 0, 0, 0};
    double covered = 0, should = 0;
    for (uint k = 0; k < count; k++) {
        uint state = w.next();
        float3 center = w.three(), x = w.three(), y = w.three(), z = w.three(), color = w.three();
        float roughness = w.number(), metallic = w.number(), larger = w.number();
        const Chip& c = chips[k];
        kinds[state]++;
        uint mask = uint(c.center.w);
        if (mask > 15 || c.center.w != float(mask)) { printf("BAD  a chip covers the samples %f\n", c.center.w); return false; }
        if (state == 0) { gone.see(mask, 0.5); continue; }
        if (state == 3) {
            // The software leaves it out. Here it may also lie on the ground below what it is in, or still fall there.
            const ChipPuff& p = as<ChipPuff>(table + CHIP_HEAD_WORDS, head, k);
            double off = mask == 0 ? 0 : abs(c.center.y - p.floor);
            if (off > 0.35 && p.ground < head.grounds) { off = max(c.center.y - top_at(maps, v[head.first_view + p.ground], p.ground, c.center.x, c.center.z), 0.0f); }
            buried.see(off, 0.35);
            continue;
        }
        float grown = clamp(larger, 1.0, MOST_GROWN);
        // One that is about to vanish may be drawn or not.
        bool there = larger < 4.0 * 0.49;
        if (there) { gone.see(mask != 0 ? 0 : 1, 0.5); }
        // The software leaves out one that is smaller still.
        if (larger > 1.001 * MOST_GROWN) { gone.see(mask, 0.5); }
        if (grown < 0.998 * MOST_GROWN) { covered += __builtin_popcount(mask); should += 4 / (grown * grown); }
        if (mask == 0) { continue; }
        double off = apart(xyz(c.center), center);
        (state == 1 ? flying : resting).see(off, 0.003);
        if (off > 0.003) { continue; }
        turn.see((apart(xyz(c.x), x * grown) + apart(xyz(c.y), y * grown) + apart(xyz(c.z), z * grown)) / (length(x) * grown), 0.02);
        looks.see(apart(xyz(c.color), color) + abs(c.x.w - roughness) + abs(c.y.w - metallic), 1e-4);
        shadows.see((c.z.w == 1) == (larger <= 1) || abs(larger - 1) < 0.01 ? 0 : 1, 0.5);
        see_sides(k, count, c, f, v[0], chips.data(), sides, places);
    }
    // In the last chip's place and behind it.
    for (uint t = 0; t < 40; t++) { chip_shadow_vertex(count * CHIP_CORNERS + t, f, v[min(1u, f.views - 1)], chips.data()); }
    printf("     %ld gone, %ld in the air, %ld lying, %ld within something\n", kinds[0], kinds[1], kinds[2], kinds[3]);
    bool good = gone.tell(0);
    good &= flying.tell(s.flying);
    good &= resting.tell(s.resting);
    if (kinds[3] > 0) { good &= buried.tell(s.buried); }
    good &= turn.tell(0.01);
    good &= looks.tell(0);
    good &= shadows.tell(0);
    good &= sides.tell(0.002);
    good &= places.tell(0.002);
    double cover = covered / should;
    bool even = cover > 0.95 && cover < 1.05;
    printf("%-4s they cover %.3f of the samples that they should\n", even ? "ok" : "BAD", cover);
    return good && even;
}

static int run(int count, char** args) {
    Words w;
    FILE* file = count > 1 ? fopen(args[1], "rb") : nullptr;
    if (!file) { printf("no file of cases\n"); return 1; }
    uint word;
    while (fread(&word, 4, 1, file) == 1) { w.all.push_back(word); }
    fclose(file);
    if (w.next() != 3) { printf("this needs three scenes\n"); return 1; }
    bool good = true;
    for (const Scene& s : SCENES) { good &= check_scene(w, s); }
    if (w.at != w.all.size()) { printf("the file is longer than it says\n"); return 1; }
    return good ? 0 : 1;
}
"""

# How many chips may be somewhere else, for the scenes in the order in which `cabal_bench chip-cases` writes them. The
# software finds what is below a chip with a ray, and the shaders with the nearest texel of a map. At the edge of a block
# these can be two different things, and on a block that isn't level the texel's height is a few millimetres off.
LIMITS = r"""
struct Scene { const char* name; uint maps; double flying, resting, buried; };
static const Scene SCENES[3] = {
    {"rubble in steps", 1, 0, 0.03, 0},
    {"floors at heights", 4, 0, 0.015, 0},
    {"a house that falls", 1, 0, 0.015, 0},
};
// The puff that chip `k` belongs to.
template <class T> static const T& as(const uint* rows, const ChipHead& head, uint k) {
    const T* all = (const T*)rows;
    uint p = 0;
    while (p + 1 < head.puffs && all[p + 1].first <= k) { p++; }
    return all[p];
}
"""


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    bench = pathlib.Path(sys.argv[1]).resolve()
    text = subprocess.run([bench, "shaders"], check=True, capture_output=True, text=True).stdout
    for line in ["#include <metal_stdlib>", "using namespace metal;"]:
        if line not in text:
            print(f"the shaders have no line '{line}'")
            return 1
        text = text.replace(line, "")
    with tempfile.TemporaryDirectory() as made:
        folder = pathlib.Path(made)
        (folder / "shader.cpp").write_text(BEFORE + text + LIMITS + MAIN + AFTER)
        subprocess.run(
            ["clang++", "-std=c++20", "-O2", "-fno-strict-aliasing", "-ffp-contract=off", "-Xclang", "-cl-single-precision-constant", "-w",
             "-fsanitize=undefined", "-fsanitize-trap=undefined", "-I", LIB, "-o", folder / "shader", folder / "shader.cpp"],
            check=True)
        subprocess.run([bench, "chip-cases", "--out", folder / "cases"], check=True, stdout=subprocess.DEVNULL)
        r = subprocess.run([folder / "shader", folder / "cases"], capture_output=True, text=True)
        print((r.stdout + r.stderr).strip() or "nothing was compared")
        if r.returncode < 0:
            print(f"the shader stopped with signal {-r.returncode}: a number has no place in its type, or it read beside a picture")
    return 1 if r.returncode != 0 or not r.stdout else 0


if __name__ == "__main__":
    sys.exit(main())
