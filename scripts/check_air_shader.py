#!/usr/bin/env python3
"""Runs the shaders of air, sky, dust and exposure on the processor and compares them with the software renderer.

    blood build cabal_bench.main --release --lto full -o build/cabal_bench
    scripts/check_air_shader.py build/cabal_bench

This compiles the whole text of the shaders as C++, with `scripts/lib/metal_that_runs.h` in the place of Metal's library,
and calls the kernels `light_air`, `clear_light`, `count_light`, `set_eye`, `light_dust` and the three of the glare, the
function `dust_fragment`, and those of `pkg/cabal_metal/src/air_shaders.blood` that the other shaders use. They read the
very buffers that a frame would send. `cabal_bench air-cases` writes those, and the right answers
(`air_shader_cases.blood` and `dust_shader_cases.blood` in `pkg/cabal_render/src`). No GPU is used. It needs `clang++`.

It proves the arithmetic of these functions and that they read their buffers as the engine writes them. It proves nothing
about a GPU: neither how fast it is, nor its own shadow maps, nor that its threads wait for each other where they must.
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
    std::vector<uint> table() {
        std::vector<uint> out(next());
        for (uint& w : out) { w = next(); }
        return out;
    }
};

// How far answers are from the right ones: on average, at worst, and all of them together.
struct Tally {
    const char* name;
    double sum = 0, right = 0, off = 0, worst = 0;
    long count = 0;
    void see(double got, double want) {
        double d = got > want ? got - want : want - got;
        if (!(d == d)) { d = got == want ? 0 : INFINITY; }
        count++; sum += got; right += want; off += d;
        if (d > worst) { worst = d; }
    }
    void see(float3 got, float3 want) { for (int k = 0; k < 3; k++) { see(got[k], want[k]); } }
    // `mean` and `most` are shares of the average of the right answers, or numbers if `share` is false.
    bool tell(double mean, double most, bool share) const {
        double unit = share && right > 0 ? right / count : 1;
        bool good = count > 0 && off / count <= mean * unit && worst <= most * unit;
        printf("%-4s %-34s %6ld numbers, off by %.6f on average (at most %.6f) and %.6f at worst (at most %.6f); all together %.4f of what is right\n",
               good ? "ok" : "BAD", name, count, off / count / unit, mean, worst / unit, most, right != 0 ? sum / right : 1);
        return good;
    }
};

template <class T> static const T* as(const std::vector<uint>& words) { return (const T*)words.data(); }

// The light that the air throws back comes out of a table. check_light_frame.py compares the table and what a corner of the
// picture reads out of it (`glow_on_way`). Here the table is made up, with other light at every knot of every column, and
// what `light_air` makes of it is added up in small steps.
static bool adds_thrown_back(const Frame& frame, const View* v, const uint* a, const depth2d_array<float>& maps) {
    const AirHead& h = *(const AirHead*)a;
    Frame f = frame;
    f.lights = 0;
    const Light none[1] = {};
    GlowPlan g = {};
    g.wide = 3;
    g.high = 2;
    g.corners_wide = h.wide;
    g.corners_high = h.high;
    g.side = h.side;
    g.width = uint(f.origin.w);
    g.height = uint(f.origin_rest.w);
    const uint corners = h.wide * h.high;
    std::vector<float4> rows((first_glow_corner(g) + corners + 3) / 4, float4(0.0f));
    uint* table = (uint*)rows.data();
    // One column is outdoors after three metres, and every fifth corner shows something far away.
    table[0] = 1;
    for (uint c = 0; c < g.wide * g.high; c++) { table[4 + c] = as_type<uint>(c == 1 ? 3.0f : ENDLESS_WAY); }
    for (uint c = 0; c < corners; c += 5) { table[first_glow_corner(g) + c] = as_type<uint>(50.0f); }
    for (uint k = first_glow_row(g); k < first_glow_corner(g) / 4; k++) {
        rows[k] = make_float4(0.1f + fract(0.618034f * float(k)), 0.1f + fract(0.754878f * float(k)), 0.1f + fract(0.569840f * float(k)), 0.0f);
    }
    std::vector<AirRay> rays(corners);
    for (uint t = 0; t < corners; t++) { light_air(t, f, none, v, a, rays.data(), g, table, maps); }

    Tally near{"thrown-back light in five metres"}, far{"thrown-back light on the whole way"};
    const uint small = 32;
    for (uint t = 0; t < corners; t += 7) {
        const float2 ndc = make_float2(float(t % h.wide * h.side) / f.origin.w * 2.0f - 1.0f, 1.0f - float(t / h.wide * h.side) / f.origin_rest.w * 2.0f);
        const float3 dir = f.forward.xyz + f.right.xyz * (ndc.x * f.right.w) + f.up.xyz * (ndc.y * f.up.w);
        const GlowOnWay glow = glow_on_way(t, g, table);
        double sum[3] = {}, left = 1;
        float before = 0.0f;
        for (uint n = 0; n < AIR_STEPS * small; n++) {
            const float depth = AIR_NEAR * (exp2(float(n + 1) / float(small) * AIR_GROWS) - 1.0f);
            const double after = left * __builtin_exp(-double(through_air(a, float3(0.0f), dir, before, depth) * length(dir)));
            const float at = (float(n) + 0.5f) / float(small * STEPS_PER_KNOT);
            const float3 light = mix(glow.knots[uint(at)], glow.knots[uint(at) + 1], fract(at)) * h.color.rgb;
            for (uint i = 0; i < 3; i++) { sum[i] += light[i] * (left - after); }
            left = after;
            before = depth;
            if (n + 1 == 7 * small) { near.see(rays[t].upto[6].xyz, make_float3(sum[0], sum[1], sum[2])); }
        }
        const float after = left * __builtin_exp(-double(min(through_air(a, float3(0.0f), normalize(dir), before * length(dir), AIR_END), 80.0f)));
        for (uint i = 0; i < 3; i++) { sum[i] += glow.knots[AIR_KNOTS - 1][i] * h.color[i] * (left - after); }
        far.see(rays[t].upto[AIR_STEPS].xyz, make_float3(sum[0], sum[1], sum[2]));
    }
    return near.tell(0.003, 0.015, true) & far.tell(0.003, 0.015, true);
}

static depth2d_array<float> shadow_maps_of(Words& w, std::vector<float>& depths) {
    depth2d_array<float> maps;
    maps.width = maps.height = w.next();
    maps.layers = w.next();
    depths.resize(size_t(maps.width) * maps.height * maps.layers);
    for (float& d : depths) { d = w.number(); }
    maps.texels = depths.data();
    return maps;
}

static bool check_scene(Words& w, const char* name, const Limits& most) {
    printf("%s\n", name);
    std::vector<uint> frame = w.table(), lights = w.table(), views = w.table(), air = w.table();
    // Vectors lie at multiples of 16 bytes.
    std::vector<float4> aligned_frame((frame.size() + 3) / 4), aligned_views((views.size() + 3) / 4), aligned_air((air.size() + 3) / 4);
    __builtin_memcpy(aligned_frame.data(), frame.data(), frame.size() * 4);
    __builtin_memcpy(aligned_views.data(), views.data(), views.size() * 4);
    __builtin_memcpy(aligned_air.data(), air.data(), air.size() * 4);
    const Frame& f = *(const Frame*)aligned_frame.data();
    const View* v = (const View*)aligned_views.data();
    const uint* a = (const uint*)aligned_air.data();
    const AirHead& h = *(const AirHead*)a;
    std::vector<float> depths;
    depth2d_array<float> maps = shadow_maps_of(w, depths);

    std::vector<AirRay> rays(h.wide * h.high);
    __builtin_memset((void*)rays.data(), 255, rays.size() * sizeof(AirRay));
    const GlowPlan dark = {}; // `adds_thrown_back` looks at the light that air throws back.
    const uint no_glow[4] = {};
    for (uint t = 0; t < rays.size() + 3; t++) { light_air(t, f, as<Light>(lights), v, a, rays.data(), dark, no_glow, maps); }

    Tally corner{"light in rays through corners"}, pixel{"light in rays through pixels"}, left{"what the air leaves"};
    for (uint n = w.next(), k = 0; k < n; k++) {
        float x = w.number(), y = w.number(), z = w.number();
        float3 light = w.three();
        float clear = w.number();
        float4 got = air_until(a, rays.data(), make_float2(x, y), z);
        (k % 2 == 0 ? corner : pixel).see(got.xyz, light);
        left.see(got.w, clear);
    }
    Tally behind{"the sky"}, faces{"light of the sky on a surface"}, mirror{"the sky in a rough mirror"}, even{"light of the sky in air"};
    bool has_sky = w.next() == 1;
    for (uint n = w.next(); n > 0; n--) {
        float3 dir = w.three();
        float roughness = w.number();
        behind.see(sky_behind(a, dir, f.ambient.rgb), w.three());
        float3 on = w.three(), mirrored = w.three();
        if (has_sky) {
            faces.see(blurred_sky(a, dir, 2.0 / 3.0, 0.25), on);
            mirror.see(sky_mirrored(a, dir, roughness), mirrored);
        }
        float3 around = has_sky ? blurred_sky(a, dir, 0.5, 0.25) : f.ambient.rgb * (1.55 + 1.12356 * 0.5 * dir.y);
        even.see(around, w.three());
    }
    Tally thick{"thickness of the air"}, lamp{"what the air leaves of a lamp"}, sunny{"what it leaves of the sun"};
    uint row = w.next();
    float3 sun = w.three();
    for (uint n = w.next(); n > 0; n--) {
        float3 from = w.three(), dir = w.three();
        float metres = w.number();
        thick.see(through_air(a, from, dir, 0.0, metres), w.number());
        lamp.see(left_of_light(a, 99, false, from, dir, metres), w.number());
        float want = w.number();
        if (row != 0xffffffffu) { sunny.see(left_of_light(a, row, true, from, sun, AIR_END), want); }
    }
    bool good = corner.tell(most.corner, most.corner_worst, true);
    good &= pixel.tell(most.pixel, most.pixel_worst, true);
    good &= left.tell(most.left, most.left_worst, false);
    good &= behind.tell(0.0002, 0.02, true);
    if (has_sky) { good &= faces.tell(0.0001, 0.001, true); good &= mirror.tell(0.0002, 0.02, true); }
    good &= even.tell(most.even, most.even_worst, true);
    good &= thick.tell(0.0005, 0.01, true);
    good &= lamp.tell(0.0001, 0.001, false);
    if (row != 0xffffffffu) { good &= sunny.tell(0.0001, 0.001, false); }
    good &= adds_thrown_back(f, v, a, maps);
    return good;
}

static bool check_eye(Words& w) {
    printf("exposure\n");
    Tally now{"what the eye is (log2)"}, rest{"what it would come to (log2)"}, bright{"brightness (log2)"};
    for (uint n = w.next(); n > 0; n--) {
        texture2d_array<float> hdr;
        hdr.width = w.next(); hdr.height = w.next(); hdr.layers = 1;
        std::vector<float4> texels(hdr.width * hdr.height);
        for (float4& t : texels) { t = make_float4(w.three(), 1.0); }
        hdr.texels = texels.data();
        EyeHead head;
        uint* words = (uint*)&head;
        for (uint k = 0; k < sizeof(EyeHead) / 4; k++) { words[k] = w.next(); }
        // What the picture before left there. A pass has threads in groups of 64, so some find nothing to do.
        std::vector<uint> counts(EYE_BINS * 3, 7);
        for (uint t = 0; t < EYE_BINS * 3 + 32; t++) { clear_light(t, counts.data()); }
        uint squares = ((hdr.width + 7) / 8) * ((hdr.height + 7) / 8);
        for (uint t = 0; t < squares + 63; t++) { count_light(t, (atomic_uint*)counts.data(), hdr); }
        float4 result{};
        set_eye(0, head, counts.data(), &result);
        now.see(log2(result.x), log2(w.number()));
        rest.see(log2(result.y), log2(w.number()));
        bright.see(result.z, w.number());
    }
    bool good = now.tell(0.0001, 0.001, false);
    good &= rest.tell(0.0001, 0.001, false);
    good &= bright.tell(0.0001, 0.001, false);
    return good;
}

static bool check_glare(Words& w) {
    printf("light that scatters in the eye\n");
    Tally all{"light of each pixel"};
    bool good = true;
    for (uint n = w.next(); n > 0; n--) {
        texture2d_array<float> hdr;
        hdr.width = w.next(); hdr.height = w.next(); hdr.layers = 1;
        std::vector<float4> texels(hdr.width * hdr.height);
        for (float4& t : texels) { t = make_float4(w.three(), 1.0); }
        hdr.texels = texels.data();
        struct Step { uint kind; GlareStep words; uint pixels; };
        auto words = [&](GlareStep& s) { for (uint k = 0; k < sizeof(GlareStep) / 4; k++) { ((uint*)&s)[k] = w.next(); } };
        std::vector<Step> steps(w.next());
        for (Step& s : steps) { s.kind = w.next(); words(s.words); s.pixels = w.next(); }
        GlareStep shown;
        words(shown);
        std::vector<float4> levels(w.next());
        __builtin_memset((void*)levels.data(), 255, levels.size() * sizeof(float4));
        for (const Step& s : steps) {
            // A group of threads may reach beyond the end.
            for (uint t = 0; t < s.pixels + 3; t++) {
                if (s.kind == 0) { gather_glare(t, s.words, levels.data(), hdr); }
                if (s.kind == 1) { shrink_glare(t, s.words, levels.data()); }
                if (s.kind == 2) { spread_glare(t, s.words, levels.data()); }
            }
        }
        float exposure = w.number();
        Tally one{"light of each pixel"};
        for (uint i = 0; i < texels.size(); i++) {
            float3 c = clean(texels[i].xyz) * exposure;
            float3 got = c * shown.keeps + scattered_to(shown, levels.data(), make_uint2(i % hdr.width, i / hdr.width)) * exposure, want = w.three();
            // Shares of the right light, or the lamps would hide how far off the dark is.
            for (int k = 0; k < 3; k++) { one.see(got[k] / want[k], 1.0); all.see(got[k] / want[k], 1.0); }
        }
        if (!(one.worst < 0.001)) { printf("BAD  %u x %u is off by %.6f\n", hdr.width, hdr.height, one.worst); good = false; }
    }
    return all.tell(0.0001, 0.001, false) && good;
}

static bool check_dust(Words& w) {
    bool good = true;
    for (uint scenes = w.next(), s = 0; s < scenes; s++) {
        printf("dust, scene %u\n", s + 1);
        std::vector<uint> frame = w.table(), lights = w.table(), views = w.table(), air = w.table(), dust = w.table(), layers = w.table();
        std::vector<float4> aligned_frame((frame.size() + 3) / 4), aligned_views((views.size() + 3) / 4), aligned_air((air.size() + 3) / 4);
        __builtin_memcpy(aligned_frame.data(), frame.data(), frame.size() * 4);
        __builtin_memcpy(aligned_views.data(), views.data(), views.size() * 4);
        __builtin_memcpy(aligned_air.data(), air.data(), air.size() * 4);
        const Frame& f = *(const Frame*)aligned_frame.data();
        const View* v = (const View*)aligned_views.data();
        const uint* a = (const uint*)aligned_air.data();
        const bool in_haze = ((const AirHead*)a)->is_hazy != 0;
        const DustHead& head = *as<DustHead>(dust);
        texture2d_array<float> billows, hdr;
        billows.width = billows.height = billows.layers = BILLOW_SIDE;
        std::vector<float4> lumps(layers.size());
        for (size_t i = 0; i < layers.size(); i++) {
            for (int k = 0; k < 4; k++) { lumps[i][k] = float(layers[i] >> (8 * k) & 255) / 255; }
        }
        if (lumps.size() != BILLOW_SIDE * BILLOW_SIDE * BILLOW_SIDE) { printf("BAD  the frame sends no billows\n"); return false; }
        billows.texels = lumps.data();
        GlowPlan glow = {};
        glow.wide = w.next(); glow.high = w.next();
        std::vector<uint> glows = w.table();
        std::vector<float4> aligned_glows(glows.size() / 4 + 1);
        __builtin_memcpy(aligned_glows.data(), glows.data(), glows.size() * 4);
        std::vector<float> depths;
        depth2d_array<float> maps = shadow_maps_of(w, depths);
        hdr.width = w.next(); hdr.height = w.next(); hdr.layers = 1;
        std::vector<float4> behind(hdr.width * hdr.height);
        hdr.texels = behind.data();

        uint balls = w.next();
        if (balls != head.balls) { printf("BAD  %u balls instead of %u\n", head.balls, balls); return false; }
        std::vector<DustLight> shine(balls);
        __builtin_memset((void*)shine.data(), 255, shine.size() * sizeof(DustLight));
        for (uint t = 0; t < balls + 3; t++) {
            light_dust(t, f, as<Light>(lights), v, a, dust.data(), shine.data(), maps);
        }
        const AirHead& h = *(const AirHead*)a;
        glow.corners_wide = h.wide; glow.corners_high = h.high; glow.side = h.side;
        glow.width = hdr.width; glow.height = hdr.height;
        std::vector<AirRay> rays(h.wide * h.high);
        // Only the dust sees the light that is thrown back, not the air.
        const GlowPlan dark = {};
        const uint no_glow[4] = {};
        for (uint t = 0; in_haze && t < rays.size(); t++) { light_air(t, f, as<Light>(lights), v, a, rays.data(), dark, no_glow, maps); }
        Tally even{"light of the sky and of lamps"}, lit{"light of the sun"}, light{"light of the dust"}, clear{"what the dust lets through"};
        for (uint i = 0; i < balls; i++) { even.see(shine[i].even.xyz, w.three()); lit.see(shine[i].lit.xyz, w.three()); }
        for (uint n = w.next(); n > 0; n--) {
            uint2 p; p.x = w.next(); p.y = w.next();
            behind[dust_pixel(p, head.cell, hdr).y * hdr.width + dust_pixel(p, head.cell, hdr).x].w = 1 / w.number();
            float4 at = {float(p.x) + 0.5f, float(p.y) + 0.5f, 0, 1};
            float4 got = dust_fragment(at, f, as<Light>(lights), v, a, dust.data(), shine.data(), rays.data(), glow, (const uint*)aligned_glows.data(), maps, hdr, billows);
            float3 light_there = w.three();
            float clear_there = w.number();
            // Rays that meet no dust would make the average small, and any difference large beside it.
            if (got.w == 1 && clear_there == 1) { continue; }
            light.see(got.xyz, light_there);
            clear.see(got.w, clear_there);
        }
        // At the edge of a shadow a map is off by its texels.
        bool mapped = maps.layers > 0;
        good &= even.tell(mapped ? 0.0002 : 0.0001, mapped ? 0.02 : 0.001, true);
        if (head.sun != NONE) { good &= lit.tell(0.0001, 0.001, true); }
        // In haze each ray looks into the map, and one that runs along the edge of a beam is in the sun or not by a texel.
        good &= light.tell(in_haze ? 0.01 : 0.002, in_haze ? 3.0 : 0.02, true);
        good &= clear.tell(0.001, 0.01, false);
    }
    return good;
}

static int run(int count, char** args) {
    Words w;
    FILE* file = count > 1 ? fopen(args[1], "rb") : nullptr;
    if (!file) { printf("no file of cases\n"); return 1; }
    uint word;
    while (fread(&word, 4, 1, file) == 1) { w.all.push_back(word); }
    fclose(file);
    if (w.next() != 4) { printf("this needs four scenes\n"); return 1; }
    bool good = true;
    for (const Scene& s : SCENES) { good &= check_scene(w, s.name, s.most); }
    good &= check_eye(w);
    good &= check_glare(w);
    good &= check_dust(w);
    if (w.at != w.all.size()) { printf("the file is longer than it says\n"); return 1; }
    return good ? 0 : 1;
}
"""

# How far the answers may be off, for the scenes in the order in which `cabal_bench air-cases` writes them. The right
# answers come from thousands of steps along each ray, with shadows that rays find. The shaders take 32 steps that end
# where the air is thin or thick, and at the edge of a beam they see squares of a shadow map. The light of a low sky in
# air comes from three terms of a series, which is why the evening is off by a tenth there.
LIMITS = r"""
struct Limits { double corner, corner_worst, pixel, pixel_worst, left, left_worst, even, even_worst; };
struct Scene { const char* name; Limits most; };
static const Scene SCENES[4] = {
    {"a hazy room with one hole", {0.03, 0.12, 0.03, 0.12, 0.012, 0.03, 0.015, 0.07}},
    {"lamps in fog", {0.003, 0.09, 0.003, 0.04, 0.001, 0.016, 0.015, 0.08}},
    {"a house in the evening", {0.007, 0.15, 0.007, 0.16, 0.002, 0.03, 0.12, 0.45}},
    {"a beam through dust", {0.036, 0.5, 0.03, 0.2, 0.012, 0.03, 0.015, 0.07}},
};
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
        subprocess.run([bench, "air-cases", "--out", folder / "cases"], check=True, stdout=subprocess.DEVNULL)
        r = subprocess.run([folder / "shader", folder / "cases"], capture_output=True, text=True)
        print((r.stdout + r.stderr).strip() or "nothing was compared")
        if r.returncode < 0:
            print(f"the shader stopped with signal {-r.returncode}: a number has no place in its type, or it read beside a picture")
    return 1 if r.returncode != 0 or not r.stdout else 0


if __name__ == "__main__":
    sys.exit(main())
