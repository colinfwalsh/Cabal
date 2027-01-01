#!/usr/bin/env python3
"""Runs the shaders of the ground on the processor and compares them with the software renderer.

    blood build cabal_bench.main --release --lto full -o build/cabal_bench
    scripts/check_ground_shader.py build/cabal_bench

`pkg/cabal_metal/src/ground_shaders.blood` calculates once more what `patches.blood`, `picture.blood` and `sun.blood` of
`pkg/cabal_ground` and `soft_ground.blood` of `pkg/cabal_render` do. This compiles the whole text of the shaders as C++,
with `scripts/lib/metal_that_runs.h` in the place of Metal's library, and gives it the tables that the driver would send.
`cabal_bench ground-cases` makes them, with the answers of the software renderer. No GPU is used. It needs `clang++`.

It proves where the corners of the patches lie, that no crack is between two of them, and the look, the shade of the
hills and the mix of the layers at single places. It proves nothing about a GPU, or about the pixels between corners.
"""

import pathlib
import re
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
RUNNING = ROOT / "scripts/lib/metal_that_runs.h"

BEFORE = """
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <set>
#include <vector>
// Its own room, because the C++ library has functions of the same names.
namespace shader {
"""

AFTER = r"""
struct Words {
    std::vector<uint> all;
    size_t at = 0;
    uint next() {
        if (at >= all.size()) { printf("the file is too short\n"); exit(1); }
        return all[at++];
    }
    float number() { uint w = next(); float f; memcpy(&f, &w, 4); return f; }
    float2 two() { float x = number(), y = number(); return float2(x, y); }
    float3 three() { float x = number(), y = number(), z = number(); return float3(x, y, z); }
    float4 four() { float2 a = two(), b = two(); return float4(a, b); }
    template <class Row> std::vector<Row> table() {
        uint words = next();
        if (words == 0 || words * 4 % sizeof(Row) != 0) { printf("%u words are no table of rows of %zu bytes\n", words, sizeof(Row)); exit(1); }
        std::vector<Row> rows(words * 4 / sizeof(Row));
        for (uint k = 0; k < words; k++) { uint w = next(); memcpy((char*)rows.data() + 4 * k, &w, 4); }
        return rows;
    }
};

// Counts how often two numbers are further apart than `most`, and keeps the largest distance.
struct Tally {
    const char* name;
    float most;
    size_t seen = 0, off = 0;
    float worst = 0;
    void see(float a, float b) {
        float d = abs(a - b);
        seen++;
        if (!(d <= most)) { off++; }
        if (!(d <= worst)) { worst = d; }
    }
    void see(float3 a, float3 b) { for (int k = 0; k < 3; k++) { see(a[k], b[k]); } }
    // Whether no more than `share` of the numbers were off.
    bool tell(float share) {
        bool good = seen > 0 && float(off) <= share * float(seen);
        printf("%-28s %7zu numbers, %zu further apart than %g, worst %g%s\n", name, seen, off, double(most), double(worst), good ? "" : "  WRONG");
        return good;
    }
};

// The outer lines of the patches. A line between two patches has to be there twice, from both sides, with the same bits.
struct Edges {
    struct Point {
        uint32_t x, y, z;
        auto operator<=>(const Point&) const = default;
    };
    std::map<std::pair<Point, Point>, int> lines;
    static uint32_t bits(float f) { f += 0.0f; uint32_t w; memcpy(&w, &f, 4); return w; }
    static Point point(float3 p) { return {bits(p.x), bits(p.y), bits(p.z)}; }
    void see(float3 a, float3 b) {
        Point p = point(a), q = point(b);
        if (p != q) { lines[{p, q}]++; }
    }
};

static bool run_scene(Words& w) {
    auto frame = w.table<Frame>();
    auto head = w.table<GroundHead>();
    auto table = w.table<uint>();
    auto pieces = w.table<GroundPiece>();
    auto materials = w.table<Material>();
    auto texels = w.table<uint>();
    // The buffer has more room than was sent.
    texels.resize(max(uint(texels.size()), frame[0].texels));
    auto textures = w.table<TextureRow>();
    auto surfaces = w.table<SurfaceRow>();
    const Frame& f = frame[0];
    const GroundHead& g = head[0];
    // The shaders hold their indices below these numbers, so a table that is shorter would be read past its end.
    if (g.places.z > table.size() || g.places.w > pieces.size() || f.materials > materials.size() ||
        f.textures > textures.size() || f.surfaces > surfaces.size()) {
        printf("a table is shorter than the frame says: %zu of %u words, %zu of %u patches, %zu of %u materials, %zu of %u textures, %zu of %u surfaces\n",
               table.size(), g.places.z, pieces.size(), g.places.w, materials.size(), f.materials, textures.size(), f.textures,
               surfaces.size(), f.surfaces);
        exit(1);
    }

    const uint side = GROUND_PATCH + 1;
    Tally corners{"heights of corners, m", 0.0005}, joined{"corners that became one, m", 0};
    uint patches = w.next();
    size_t moved = 0;
    Edges edges;
    std::set<std::pair<uint, uint>> covered, listed;
    struct Border { float3 a, b; float x, z; };
    std::vector<Border> borders;
    for (uint n = 0; n < patches; n++) {
        uint iid = w.next();
        std::vector<float> want(side * side);
        for (float& h : want) { h = w.number(); }
        std::vector<float3> at(side * side);
        uint2 first = uint2(pieces[iid].at & 0xffff, pieces[iid].at >> 16);
        uint fine = pieces[iid].what;
        for (uint vid = 0; vid < side * side; vid++) {
            at[vid] = ground_corner(vid, iid, g, pieces.data(), table.data()).world;
            uint2 k = uint2(vid % side, vid / side);
            float3 own = ground_place(table.data(), g, min(first + (k << fine), g.counts.xy));
            if (own.x == at[vid].x && own.z == at[vid].z) {
                corners.see(at[vid].y, want[vid]);
                if (own.y != at[vid].y) { moved++; }
                continue;
            }
            uint2 even = k - (k & 1);
            float3 there = ground_place(table.data(), g, min(first + (even << fine), g.counts.xy));
            joined.see(at[vid], there);
        }
        // A patch that the camera and a shadow map see is in the list twice.
        if (!listed.insert({pieces[iid].at, fine}).second) { continue; }
        for (uint c = first.x; c < min(first.x + (GROUND_PATCH << fine), g.counts.x); c += GROUND_PATCH) {
            for (uint r = first.y; r < min(first.y + (GROUND_PATCH << fine), g.counts.y); r += GROUND_PATCH) { covered.insert({c, r}); }
        }
        const uint last = GROUND_PATCH;
        for (uint k = 0; k < last; k++) {
            uint ends[4][2] = {{k + 1, k}, {last * side + k, last * side + k + 1}, {k * side, (k + 1) * side}, {(k + 1) * side + last, k * side + last}};
            float2 out[4] = {float2(0, -1), float2(0, 1), float2(-1, 0), float2(1, 0)};
            for (uint e = 0; e < 4; e++) {
                float3 a = at[ends[e][0]], b = at[ends[e][1]];
                edges.see(a, b);
                float2 beside = (a.xz + b.xz) * 0.5f + out[e] * (g.size.x * 0.5f);
                borders.push_back(Border{a, b, beside.x, beside.y});
            }
        }
    }
    size_t between = 0, cracks = 0;
    for (const Border& e : borders) {
        Edges::Point p = Edges::point(e.a), q = Edges::point(e.b);
        if (p == q) { continue; }
        float x = (e.x - g.low.x) * g.size.y, z = (e.z - g.low.z) * g.size.y;
        if (x < 0 || z < 0 || x >= float(g.counts.x) || z >= float(g.counts.y)) { continue; }
        if (!covered.count({uint(x) / GROUND_PATCH * GROUND_PATCH, uint(z) / GROUND_PATCH * GROUND_PATCH})) { continue; }
        between++;
        auto twin = edges.lines.find({q, p});
        if (twin == edges.lines.end() || twin->second != edges.lines[{p, q}]) { cracks++; }
    }

    Tally heights{"heights of the ground, m", 0.0005}, faces{"ways up of triangles", 0.0002}, suns{"shares of the sun", 0.002};
    Tally normals{"normals of the look", 0.0005}, shares{"shares of the layers", 0.0005}, tones{"light and dark", 0.0005};
    size_t shaded = 0;
    for (uint n = w.next(); n > 0; n--) {
        float3 at = w.three();
        float width = w.number(), height = w.number();
        GroundThere there = ground_there(g, table.data(), at, false);
        heights.see(there.height, height);
        faces.see(there.face, w.three());
        float sun = w.number();
        suns.see(there.sun, sun);
        if (sun < 0.5) { shaded++; }
        if (in_ground_hole(g, table.data(), at)) { printf("the shader finds a hole where the ground is whole\n"); return false; }
        float3 normal;
        GroundMix look = ground_mix(table.data(), g, at, width, normal);
        normals.see(normal, w.three());
        float4 want = w.four();
        for (int k = 0; k < 4; k++) { shares.see(look.shares[k], want[k]); }
        tones.see(look.tone, w.number());
    }

    Tally colors{"colours of the layers", 0.004}, rough{"roughness, metal, dents", 0.004}, bent{"normals of the layers", 0.01};
    size_t steep = 0, mixed = 0;
    float4 none = {0, 0, 0, 0};
    texture2d_array<float> no_picture = {&none, 1, 1, 1};
    for (uint n = w.next(); n > 0; n--) {
        GroundSpot p;
        p.at = w.three();
        p.normal = w.three();
        float4 parts = w.four();
        p.right = w.three();
        p.down = w.three();
        p.footprint = max(length(p.right), length(p.down));
        GroundSkin s = ground_layers(g, parts, p, f, materials.data(), TextureData { texels.data(), textures.data(), f.texels, f.textures },
                                     surfaces.data(), no_picture, no_picture);
        if (p.normal.y < GROUND_LEVEL) { steep++; }
        if (max(max(parts.x, parts.y), max(parts.z, parts.w)) < 0.98) { mixed++; }
        colors.see(s.color, w.three());
        rough.see(float3(s.roughness, s.metallic, s.ao), w.three());
        bent.see(s.normal, w.three());
    }
    printf("%u patches with %zu corners on the way to coarser ground, %zu lines between patches, %zu cracks%s\n",
           patches, moved, between, cracks, cracks == 0 && between > 0 ? "" : "  WRONG");
    printf("%zu places in the shade of hills, %zu steep, %zu with more than one layer\n", shaded, steep, mixed);
    bool good = cracks == 0 && between > 0;
    good &= corners.tell(0); good &= joined.seen == 0 || joined.tell(0);
    good &= heights.tell(0); good &= faces.tell(0.001); good &= suns.tell(0.001);
    good &= normals.tell(0.001); good &= shares.tell(0.001); good &= tones.tell(0.001);
    good &= colors.tell(0.002); good &= rough.tell(0.002); good &= bent.tell(0.002);
    return good;
}

static int run(const char* path) {
    Words w;
    FILE* file = fopen(path, "rb");
    if (!file) { printf("no file %s\n", path); return 1; }
    for (uint x; fread(&x, 4, 1, file) == 1;) { w.all.push_back(x); }
    fclose(file);
    bool good = true;
    for (uint n = w.next(); n > 0; n--) { good &= run_scene(w); }
    if (w.at != w.all.size()) { printf("the file is longer than it says\n"); return 1; }
    return good ? 0 : 1;
}
}

int main(int, char** words) { return shader::run(words[1]); }
"""


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    bench = pathlib.Path(sys.argv[1]).resolve()
    text = subprocess.run([bench, "shaders"], check=True, capture_output=True, text=True).stdout
    text = re.sub(r"^(#include <metal_stdlib>|using namespace metal;)", "", text, flags=re.M)
    with tempfile.TemporaryDirectory() as made:
        folder = pathlib.Path(made)
        (folder / "shader.cpp").write_text(BEFORE + f'#include "{RUNNING}"\n' + text + AFTER)
        # Numbers without a suffix have 32 bits in Metal. Warnings are left to scripts/check_shaders.sh.
        built = subprocess.run(
            ["clang++", "-std=c++20", "-O2", "-Xclang", "-cl-single-precision-constant", "-ffp-contract=off",
             "-fsanitize=undefined", "-fsanitize-trap=undefined", "-Wno-everything", "-o", folder / "shader", folder / "shader.cpp"],
            capture_output=True, text=True)
        if built.returncode != 0:
            print("the shaders can't be run with scripts/lib/metal_that_runs.h:\n" + built.stderr[:4000])
            return 1
        subprocess.run([bench, "ground-cases", "--out", folder / "cases"], check=True, stdout=subprocess.DEVNULL)
        r = subprocess.run([folder / "shader", folder / "cases"], capture_output=True, text=True)
        print((r.stdout + r.stderr).strip() or "nothing was compared")
        if r.returncode < 0:
            print(f"the shader stopped with signal {-r.returncode}: a number has no place in its type")
    return 1 if r.returncode != 0 or not r.stdout else 0


if __name__ == "__main__":
    sys.exit(main())
