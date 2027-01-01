#!/usr/bin/env python3
"""Runs the shader that traces rays of light on the processor and compares it with the software renderer.

    blood build cabal_bench.main --release --lto full -o build/cabal_bench
    scripts/check_ray_shader.py build/cabal_bench

This compiles the whole text of the shaders as C++, with `scripts/lib/metal_that_runs.h` in the place of Metal's library,
and calls `walk_world` of `pkg/cabal_metal/src/trace_shaders.blood`. It reads the very tables that a frame would send.
`cabal_bench ray-cases` writes those, and what the software finds on thousands of rays that bounce through each scene
(`pkg/cabal_render/src/ray_shader_cases.blood`). No GPU is used. It needs `clang++`.

It proves the arithmetic in 32 bits and that the shader reads its tables as the engine writes them. It proves nothing
about a GPU, such as how fast it is.
"""

import os
import pathlib
import subprocess
import sys
import tempfile

LIB = pathlib.Path(__file__).resolve().parent / "lib"

BEFORE = r"""
#include <cstdio>
#include <cstdlib>
#include <stdint.h>
#include <string>
#include <vector>
namespace shaders {
#include "metal_that_runs.h"
"""

AFTER = r"""
}
int main(int count, char** args) { return shaders::run(count, args); }
"""

# Reads the words of a file of cases.
WORDS = r"""
struct Words {
    std::vector<uint> all;
    size_t at = 0;
    uint next() { if (at >= all.size()) { printf("the file ends too early\n"); __builtin_trap(); } return all[at++]; }
    float number() { return as_type<float>(next()); }
    float3 three() { float x = number(), y = number(), z = number(); return make_float3(x, y, z); }
    // Vectors lie at multiples of 16 bytes.
    std::vector<float4> table() {
        uint words = next();
        std::vector<float4> out((words + 3) / 4);
        for (uint k = 0; k < words; k++) { ((uint*)out.data())[k] = next(); }
        return out;
    }
    explicit Words(const char* path) {
        FILE* f = fopen(path, "rb");
        uint word;
        while (fread(&word, 4, 1, f) == 1) { all.push_back(word); }
        fclose(f);
    }
};

// The tables of `GpuRayWorld`.
struct WorldTables {
    std::vector<float4> t[10];
    explicit WorldTables(Words& w) { for (auto& one : t) { one = w.table(); } }
    RayWorld world() const {
        return {*(const TraceSizes*)t[0].data(), (const RayNode*)t[1].data(), (const uint*)t[2].data(), (const RayItem*)t[3].data(),
                (const RayNode*)t[4].data(), (const RayTriangle*)t[5].data(), (const GridVolume*)t[6].data(), (const uint*)t[7].data(),
                (const uint*)t[8].data(), (const uint2*)t[9].data()};
    }
};

// How many rows of a bent figure are wrong. Each of its triangles must be there once and in one leaf. A box holds what is
// in it and is hardly wider.
static long wrong_rows(const BentFigure& f, const BendPlan& p, const RayTriangle* triangles, const RayNode* nodes) {
    long wrong = 0;
    const uint first = p.first_triangle + f.triangle, root = p.first_node + f.node;
    std::vector<int> numbers(f.count), leaves(f.count);
    for (uint k = 0; k < f.count; k++) {
        const uint number = triangles[first + k].number;
        if (number >= f.count) { wrong++; } else { numbers[number]++; }
    }
    for (uint k = 0; k < f.node_count; k++) {
        const RayNode& n = nodes[root + k];
        float3 low = float3(NOWHERE), high = float3(-NOWHERE);
        for (uint i = 0; i < (n.count > 0 ? n.count : 2); i++) {
            const uint at = n.first + i;
            if (n.count > 0) {
                if (at < first || at >= first + f.count) { wrong++; break; }
                leaves[at - first]++;
                const float3 a = float3(triangles[at].corner), u = float3(triangles[at].u), v = float3(triangles[at].v);
                for (const float3 corner : {a, a + u, a + v}) {
                    low = min(low, corner);
                    high = max(high, corner);
                }
            } else {
                if (at <= root + k || at >= root + f.node_count) { wrong++; break; }
                low = min(low, float3(nodes[at].low));
                high = max(high, float3(nodes[at].high));
            }
        }
        const float3 below = low - float3(n.low), above = float3(n.high) - high;
        const float slack = 1e-6f * max(length(low), length(high));
        const float least = n.count > 0 ? 0.0f : -slack;
        wrong += !(min(below.x, min(below.y, below.z)) >= least && min(above.x, min(above.y, above.z)) >= least);
        wrong += !(max(below.x, max(below.y, below.z)) <= slack && max(above.x, max(above.y, above.z)) <= slack);
    }
    for (uint k = 0; k < f.count; k++) { wrong += (numbers[k] != 1) + (leaves[k] != 1); }
    return wrong;
}

// Bends the figures of a scene, whose tables are next in the file, as the first passes of a frame do. `looks` are those of
// all triangles. The answer is how many rows are wrong.
static long bend_figures(Words& w, WorldTables& world, std::vector<float4>& looks) {
    if (w.next() == 0) { return 0; }
    const std::vector<float4> plan = w.table(), rows = w.table(), batches = w.table(), node_batches = w.table(), ranges = w.table();
    const std::vector<float4> indices = w.table(), skins = w.table(), poses = w.table();
    const BendPlan& p = *(const BendPlan*)plan.data();
    const BentFigure* figures = (const BentFigure*)rows.data();
    RayTriangle* triangles = (RayTriangle*)world.t[5].data();
    RayNode* nodes = (RayNode*)world.t[4].data();
    std::vector<float4> made(p.runs * sizeof(BentBox) / sizeof(float4) + 1);
    BentBox* boxes = (BentBox*)made.data();
    // Backwards, for no thread may count on another one.
    for (uint t = p.triangle_batches * BATCH; t-- > 0;) {
        bend_triangles(t, figures, (const uint*)batches.data(), triangles, (TriangleLook*)looks.data(), (const uint*)indices.data(),
                       (const SkinVertex*)skins.data(), (const LinkRow*)poses.data(), p);
    }
    for (uint t = (p.triangles + 7) / 8; t-- > 0;) { join_triangles(t, triangles, boxes, p); }
    for (uint round = 0; round < 5; round++) {
        for (uint t = (p.triangles + 63) / 64; t-- > 0;) { join_runs(t, boxes, p, round); }
    }
    for (uint t = p.node_batches * BATCH; t-- > 0;) {
        bend_nodes(t, figures, (const uint*)node_batches.data(), triangles, nodes, boxes, (const uint*)ranges.data(), p);
    }
    long wrong = 0;
    for (uint k = 0; k < p.figures; k++) { wrong += wrong_rows(figures[k], p, triangles, nodes); }
    return wrong;
}
"""

# At an edge, 32 and 64 bits may see two different things. So a few rays of each scene may differ, but none may give up.
MAIN = r"""
constant double MOST_OFF = 0.002;

static int run(int count, char** args) {
    Words w(args[1]);
    const bool tells = count > 2;
    bool good = true;
    uint scene = 0;
    long all_asked = 0, all_blocked = 0;
    printf("     scene    rays  another thing  another place  another part  wrong side  gave up | asked  wrong answers | steps\n");
    while (w.next() == 1) {
        WorldTables tables(w);
        std::vector<float4> looks = w.table();
        const long bent_wrong = bend_figures(w, tables, looks);
        if (bent_wrong > 0) { printf("scene %u: %ld rows of its bent figures are wrong\n", scene, bent_wrong); }
        const RayWorld world = tables.world();
        long rays = 0, thing = 0, place = 0, part = 0, side = 0, gave_up = 0, asked = 0, answers = 0, blocked = 0;
        double steps = 0;
        const uint all = w.next();
        for (uint k = 0; k < all; k++) {
            const float3 from = w.three(), along = w.three();
            const float far = w.number();
            const uint skip = w.next(), asks = w.next();
            const uint item = w.next();
            const float at = w.number();
            const uint a = w.next(), b = w.next();
            const float u = w.number(), v = w.number();
            const bool behind = w.next() != 0;
            const RayMet r = asks == 0 ? walk_world<false>(from, along, far, skip, 0, world) : walk_world<true>(from, along, far, skip, asks == 1 ? CASTS : 0, world);
            steps += r.steps;
            gave_up += r.gave_up;
            if (asks != 0) {
                asked++;
                blocked += item;
                answers += (r.item != NO_ITEM) != (item != 0);
                continue;
            }
            rays++;
            // Two things, or two voxels, can lie at the same place.
            const double near = 2e-4 + 2e-5 * at;
            const bool same_place = (r.item == NO_ITEM) == (item == NO_ITEM) && (item == NO_ITEM || fabs(r.t - at) <= near);
            const bool same_part = item == NO_ITEM || (r.a == a && r.b == b);
            if (!same_place) {
                thing++;
                if (tells) {
                    printf("scene %u ray %u: item %d at %f (%u %u, %d) should be %d at %f (%u %u, %d); from %f %f %f along %f %f %f without %d\n", scene, k,
                           int(r.item), r.t, r.a, r.b, r.from_behind, int(item), at, a, b, behind, from.x, from.y, from.z, along.x, along.y, along.z, int(skip));
                }
            } else if (r.item != item || !same_part) {
                part++;
            } else if (item != NO_ITEM) {
                place += !(fabs(r.weight_u - u) < 0.01f && fabs(r.weight_v - v) < 0.01f);
                side += r.from_behind != behind;
            }
        }
        const bool fine = rays > 0 && gave_up == 0 && bent_wrong == 0 && thing <= MOST_OFF * rays && place <= MOST_OFF * rays && part <= MOST_OFF * rays && side <= MOST_OFF * rays && answers <= MOST_OFF * asked;
        good = good && fine;
        all_asked += asked;
        all_blocked += blocked;
        printf("%-4s %5u  %6ld  %13ld  %13ld  %12ld  %10ld  %7ld | %5ld  %13ld | %.1f\n", fine ? "ok" : "BAD", scene, rays, thing, place, part, side, gave_up, asked, answers, steps / all);
        scene++;
    }
    if (w.at != w.all.size()) { printf("the file is longer than it says\n"); return 1; }
    // Both answers must be among them, or a tracer that always says the same would pass.
    return good && all_blocked > all_asked / 100 && all_blocked < all_asked ? 0 : 1;
}
"""


def compare(bench: pathlib.Path, command: str, program, guards: tuple = ()) -> int:
    """Compiles the shaders with `program` behind them, runs that on the cases of a command of `cabal_bench`, and prints
    what it says. The answer is 0 if all is well. `program` may be a function that makes one from the text of the shaders.
    `guards` are more options for the compiler."""
    text = subprocess.run([bench, "shaders"], check=True, capture_output=True, text=True).stdout
    for line in ["#include <metal_stdlib>", "using namespace metal;"]:
        if line not in text:
            print(f"the shaders have no line '{line}'")
            return 1
        text = text.replace(line, "")
    if callable(program):
        program = program(text)
    with tempfile.TemporaryDirectory() as made:
        folder = pathlib.Path(made)
        (folder / "shader.cpp").write_text(BEFORE + text + WORDS + program + AFTER)
        subprocess.run(
            ["clang++", "-std=c++20", "-O2", "-fno-strict-aliasing", "-ffp-contract=off", "-Xclang", "-cl-single-precision-constant", "-w",
             "-fsanitize=undefined", "-fsanitize-trap=undefined", *guards, "-I", LIB, "-o", folder / "shader", folder / "shader.cpp"],
            check=True)
        subprocess.run([bench, command, "--out", folder / "cases"], check=True, stdout=subprocess.DEVNULL)
        # To name the lines of a fault, the address sanitizer asks `atos`, which can wait for ever on a Mac.
        r = subprocess.run([folder / "shader", folder / "cases"], capture_output=True, text=True, env={**os.environ, "ASAN_OPTIONS": "symbolize=0:print_legend=0"})
        print((r.stdout + r.stderr).strip() or "nothing was compared")
        if r.returncode < 0:
            print(f"the shader stopped with signal {-r.returncode}: a number has no place in its type, or an index is beside its table")
    return 1 if r.returncode != 0 or not r.stdout else 0


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    return compare(pathlib.Path(sys.argv[1]).resolve(), "ray-cases", MAIN)


if __name__ == "__main__":
    sys.exit(main())
