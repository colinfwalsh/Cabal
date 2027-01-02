#!/usr/bin/env python3
"""Runs the vertex shaders of figures on the processor and compares them with the software renderer.

    blood build cabal_bench.main --release --lto full -o build/cabal_bench
    scripts/check_skin_shader.py build/cabal_bench

`pkg/cabal_metal/src/skin_shader.blood` calculates once more what `mesh_skin.blood` and `soft_posed.blood` do. This
compiles the whole text of the shaders as C++, with `scripts/lib/metal_that_runs.h` in the place of Metal's library, and
gives `scene_vertex`, `id_vertex` and `shadow_vertex` the tables that the driver would send. `cabal_bench skin-cases`
makes them, with the answers of the software renderer. No GPU is used. It needs `clang++`.

It proves the arithmetic of these three shaders, and that they and the driver agree about the tables. Of the fragment
shaders it runs only the functions that find a place on a picture and lean a normal. It proves nothing about a GPU.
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

struct Figure { uint row, first, count; bool posed; };

static int run(const char* path) {
    Words w;
    FILE* file = fopen(path, "rb");
    if (!file) { printf("no file %s\n", path); return 1; }
    for (uint x; fread(&x, 4, 1, file) == 1;) { w.all.push_back(x); }
    fclose(file);

    auto frame = w.table<Frame>();
    auto views = w.table<View>();
    auto vertices = w.table<Vertex>();
    auto instances = w.table<Instance>();
    auto meshes = w.table<Mesh>();
    auto skins = w.table<SkinVertex>();
    auto poses = w.table<LinkRow>();
    auto extras = w.table<Extra>();
    const Frame& f = frame[0];
    // The shaders hold their indices below these numbers, so a table that is shorter would be read past its end.
    if (f.vertices > vertices.size() || f.instances > instances.size() || f.meshes > meshes.size() || f.skins > skins.size() ||
        f.poses > poses.size() || f.extras > extras.size()) { printf("a table is shorter than the frame says\n"); return 1; }
    std::vector<uint2> visible(f.camera_room + f.shadow_room * (f.views - 1));
    for (uint k = 0; k < visible.size(); k++) { visible[k] = uint2(k, 7u); }

    Tally places{"places of vertices, m", 0.00002}, normals{"normals", 0.00005}, alongs{"tangents", 0.00005}, hands{"hands", 0};
    Tally files{"places in the file", 0}, passes{"other passes, clip space", 0}, balls{"outside of the sphere, m", 0.00001};
    Tally sides{"sides of patterns", 0}, laid{"places on patterns", 0.0001}, bent{"leaning normals", 0.005};
    auto vertex_of = [&](uint vid, uint row) {
        return scene_vertex(vid, row, vertices.data(), instances.data(), visible.data(), f, meshes.data(), views[0], extras.data(), skins.data(), poses.data());
    };
    std::vector<Figure> figures;
    for (uint n = w.next(); n > 0; n--) {
        Figure g;
        g.row = w.next(); g.first = w.next(); g.count = w.next(); g.posed = w.next() != 0;
        figures.push_back(g);
        if (g.row >= visible.size()) { printf("the list of what is seen has no room for row %u\n", g.row); return 1; }
        const Instance& i = instances[g.row];
        if ((i.pose != 0) != g.posed) { printf("the driver gave row %u the pose %u\n", g.row, i.pose); return 1; }
        float3 middle = turned(i, float3(meshes[i.mesh].center)) + origin_of(f, i);
        for (uint v = 0; v < g.count; v++) {
            uint vid = g.first + v;
            Surface s = vertex_of(vid, g.row);
            places.see(s.world, w.three());
            normals.see(normalize(s.normal), w.three());
            files.see(s.local, w.three());
            files.see(s.local_normal, w.three());
            float4 along = w.four();
            alongs.see(s.along, along.xyz);
            hands.see(s.hand, along.w);
            balls.see(max(length(s.world - middle) - i.radius, 0.0), 0.0);
            IdSurface id = id_vertex(vid, g.row, vertices.data(), instances.data(), visible.data(), f, meshes.data(), views[0], skins.data(), poses.data());
            float4 shadow = shadow_vertex(vid, g.row, vertices.data(), instances.data(), visible.data(), f, meshes.data(), views[0], skins.data(), poses.data());
            for (int k = 0; k < 4; k++) { passes.see(id.clip[k], s.clip[k]); passes.see(shadow[k], s.clip[k]); }
        }
    }

    // What the rasterizer would hand to the fragment shader at three neighbouring pixels.
    SurfaceRow plain = {};
    for (uint n = w.next(); n > 0; n--) {
        const Figure& g = figures[w.next()];
        const Instance& i = instances[g.row];
        Surface corners[3], at[3];
        for (Surface& c : corners) { c = vertex_of(g.first + w.next(), g.row); }
        for (Surface& s : at) {
            float2 share = w.two();
            float parts[3] = {1.0f - share.x - share.y, share.x, share.y};
            s = corners[0];
            s.world = s.middle = s.normal = s.local = s.local_middle = s.local_normal = s.along = float3(0.0);
            s.uv = s.uv_middle = float4(0.0);
            for (int k = 0; k < 3; k++) {
                const Surface& c = corners[k];
                s.world += c.world * parts[k]; s.middle += c.middle * parts[k]; s.normal += c.normal * parts[k];
                s.local += c.local * parts[k]; s.local_middle += c.local_middle * parts[k]; s.local_normal += c.local_normal * parts[k];
                s.along += c.along * parts[k]; s.uv += c.uv * parts[k]; s.uv_middle += c.uv_middle * parts[k];
            }
        }
        Steps steps = {at[1].middle - at[0].middle, at[2].middle - at[0].middle, at[1].local_middle - at[0].local_middle,
                       at[2].local_middle - at[0].local_middle, at[1].uv_middle - at[0].uv_middle, at[2].uv_middle - at[0].uv_middle};
        float repeat_m = w.number();
        float3 lean = w.three();
        if (repeat_m > 0.0) {
            sides.see(float(side_toward(at[0].local_normal)), float(w.next()));
            TexturePlace p = place_of(at[0], steps, i, meshes[i.mesh], repeat_m);
            float2 place = w.two(), right = w.two(), down = w.two();
            laid.see(p.at0.x, place.x); laid.see(p.at0.y, place.y);
            laid.see(p.step0.u_right, right.x); laid.see(p.step0.v_right, right.y);
            laid.see(p.step0.u_down, down.x); laid.see(p.step0.v_down, down.y);
        }
        bent.see(mapped_normal(normalize(at[0].normal), lean, at[0], steps, i, plain, repeat_m), w.three());
    }
    if (w.at != w.all.size()) { printf("the file is longer than it says\n"); return 1; }
    bool good = true;
    good &= places.tell(0); good &= normals.tell(0); good &= alongs.tell(0); good &= hands.tell(0);
    good &= files.tell(0); good &= passes.tell(0); good &= balls.tell(0);
    good &= sides.tell(0); good &= laid.tell(0); good &= bent.tell(0.002);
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
            ["clang++", "-std=c++20", "-O2", "-fno-strict-aliasing", "-Xclang", "-cl-single-precision-constant", "-ffp-contract=off",
             "-fsanitize=undefined", "-fsanitize-trap=undefined", "-Wno-everything", "-o", folder / "shader", folder / "shader.cpp"],
            capture_output=True, text=True)
        if built.returncode != 0:
            print("the shaders can't be run with scripts/lib/metal_that_runs.h:\n" + built.stderr[:4000])
            return 1
        subprocess.run([bench, "skin-cases", "--out", folder / "cases"], check=True, stdout=subprocess.DEVNULL)
        r = subprocess.run([folder / "shader", folder / "cases"], capture_output=True, text=True)
        print((r.stdout + r.stderr).strip() or "nothing was compared")
        if r.returncode < 0:
            print(f"the shader stopped with signal {-r.returncode}: a number has no place in its type")
    return 1 if r.returncode != 0 or not r.stdout else 0


if __name__ == "__main__":
    sys.exit(main())
