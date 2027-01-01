#!/usr/bin/env python3
"""Runs the shader that follows rays of light on the processor and compares it with the software renderer.

    blood build cabal_bench.main --release --lto full -o build/cabal_bench
    scripts/check_light_shader.py build/cabal_bench

This works like `check_ray_shader.py`, for `follow_light` of `pkg/cabal_metal/src/light_shaders.blood`: what a ray of light
meets, how that looks, which lamps shine on it, and what the air and the sky add. `cabal_bench light-cases` writes the
tables that a frame would send and the light that the software finds (`pkg/cabal_render/src/light_shader_cases.blood`).

Where surfaces have one look everywhere, both must find the same light on every ray. The shader takes the mean look of a
voxel material and of a texture, so in other scenes only the light of many rays together must be the same.
"""

import pathlib
import sys

from check_ray_shader import compare

# A shadow's edge can fall on the other side in 32 bits, so a few rays may differ.
MAIN = r"""
constant double MOST_OFF = 0.0012;
constant double MOST_TOGETHER = 0.03;

static bool are_near(float3 a, float3 b, float most) { return length(a - b) <= most; }

static int run(int count, char** args) {
    Words w(args[1]);
    const bool tells = count > 2;
    bool good = true;
    uint scene = 0;
    long all_open = 0, all_ends = 0, all_dead = 0, all_plain = 0;
    printf("     scene    rays    open    ends  | another end  place  facing  light  share | light and share together\n");
    while (w.next() == 1) {
        WorldTables tables(w);
        const RayWorld world = tables.world();
        std::vector<float4> t[10];
        for (auto& one : t) { one = w.table(); }
        bend_figures(w, tables, t[3]);
        const LightWorld lights = {*(const LightSizes*)t[0].data(), (const ItemLook*)t[1].data(), (const MeanLook*)t[2].data(),
                                   (const TriangleLook*)t[3].data(), (const uint*)t[4].data(), (const uint*)t[5].data(),
                                   (const uint*)t[6].data(), (const RayLamp*)t[7].data(), (const RayNode*)t[8].data(), (const uint*)t[9].data()};
        const uint plain = w.next();
        const bool is_plain = plain != 0;
        // No two voxels of a material are quite the same, and the shader takes the mean of them.
        const float wavers = plain == 2 ? 0.17f : 0.0f;
        long open = 0, ends = 0, end = 0, place = 0, facing = 0, light = 0, share = 0;
        double sum[2] = {0, 0}, shares[2] = {0, 0};
        const uint all = w.next();
        for (uint k = 0; k < all; k++) {
            const float3 from = w.three(), along = w.three(), face = w.three();
            const uint skip = w.next();
            const uint kind = w.next();
            const float at = w.number();
            const float3 its_light = w.three(), its_share = w.three(), its_origin = w.three(), its_face = w.three();
            const uint its_skip = w.next();
            const LightEnd r = follow_light(from, face, skip, along, world, lights);
            const float3 found = r.open ? light_ahead(along, lights) : r.light;
            open += kind == 1;
            ends += kind == 2;
            all_dead += kind == 0;
            const char* wrong = nullptr;
            if ((r.open ? 1 : r.has_end ? 2 : 0) != kind || (kind == 2 && fabs(r.t - at) > 2e-4 + 2e-5 * at)) {
                end++;
                wrong = "end";
            } else {
                sum[0] += dot(its_light, float3(1.0f));
                sum[1] += dot(found, float3(1.0f));
                shares[0] += dot(its_share, float3(1.0f));
                shares[1] += dot(r.albedo, float3(1.0f));
                if (kind == 2 && !(are_near(r.origin, its_origin, 1e-3f) && r.skip == its_skip)) { place++; wrong = "place"; }
                if (kind == 2 && !are_near(r.face, its_face, 2e-3f)) { facing++; wrong = "facing"; }
                if (is_plain || kind == 1) {
                    if (!are_near(found, its_light, 1e-3f + (0.01f + wavers) * length(its_light))) { light++; wrong = "light"; }
                    if (!are_near(r.albedo, its_share, 5e-3f + wavers * length(its_share))) { share++; wrong = "share"; }
                }
            }
            if (tells && wrong) {
                printf("scene %u ray %u, %s: %d at %f, light %f %f %f, share %f %f %f, place %f %f %f, face %f %f %f, without %d\n", scene, k, wrong,
                       r.open ? 1 : r.has_end ? 2 : 0, r.t, found.x, found.y, found.z, r.albedo.x, r.albedo.y, r.albedo.z, r.origin.x, r.origin.y, r.origin.z,
                       r.face.x, r.face.y, r.face.z, int(r.skip));
                printf("        should be %d at %f, light %f %f %f, share %f %f %f, place %f %f %f, face %f %f %f, without %d; from %f %f %f along %f %f %f\n",
                       int(kind), at, its_light.x, its_light.y, its_light.z, its_share.x, its_share.y, its_share.z, its_origin.x, its_origin.y, its_origin.z,
                       its_face.x, its_face.y, its_face.z, int(its_skip), from.x, from.y, from.z, along.x, along.y, along.z);
            }
        }
        const double more = sum[0] > 0 ? sum[1] / sum[0] - 1 : sum[1], more_share = shares[0] > 0 ? shares[1] / shares[0] - 1 : shares[1];
        const double most = MOST_OFF * all;
        const bool fine = end <= most && place <= most && facing <= most && light <= most && share <= most && fabs(more) <= MOST_TOGETHER && fabs(more_share) <= MOST_TOGETHER;
        good = good && fine;
        all_open += open;
        all_ends += ends;
        all_plain += is_plain;
        printf("%-4s %5u  %6u  %6ld  %6ld  | %11ld  %5ld  %6ld  %5s  %5s | %+.2f %%  %+.2f %%\n", fine ? "ok" : "BAD", scene, all, open, ends, end, place, facing,
               is_plain ? std::to_string(light).c_str() : "-", is_plain ? std::to_string(share).c_str() : "-", 100 * more, 100 * more_share);
        scene++;
    }
    if (w.at != w.all.size()) { printf("the file is longer than it says\n"); return 1; }
    // Each answer must be among them, or a shader that always says the same would pass.
    return good && all_open > 0 && all_ends > 0 && all_dead > 0 && all_plain > 0 && all_plain < scene ? 0 : 1;
}
"""


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    return compare(pathlib.Path(sys.argv[1]).resolve(), "light-cases", MAIN)


if __name__ == "__main__":
    sys.exit(main())
