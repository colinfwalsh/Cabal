#!/usr/bin/env python3
"""Runs the shader that follows mirror rays on the processor and compares it with the software renderer.

    blood build cabal_bench.main --release --lto full -o build/cabal_bench
    scripts/check_mirror_shader.py build/cabal_bench

This works like `check_ray_shader.py`, for `follow_mirror` of `pkg/cabal_metal/src/mirror_shaders.blood`: where a ray leaves
a shiny surface, what it meets there and behind further mirrors, which lamps shine on that, and how much of the light around
it comes back. `cabal_bench mirror-cases` writes the tables that a frame would send, shiny pixels and what the software
finds from them (`pkg/cabal_render/src/mirror_shader_cases.blood`).

Where surfaces have one look everywhere, both must find the same on every ray. The shader takes the mean look of a voxel
material and of a texture, so in other scenes only the light of many rays together must be the same.
"""

import pathlib
import sys

from check_ray_shader import compare

# A ray that meets an edge can pass it on the other side in 32 bits, and mirrors carry that further.
MAIN = r"""
constant double MOST_OFF = 0.002;
constant double MOST_TOGETHER = 0.01;
// A few hundred rays that meet patterns: one look for all of a pattern is too bright here and too dark there.
constant double MOST_WITH_PATTERNS = 0.05;
constant long FEW_RAYS_HERE = 200;

static bool are_near(float3 a, float3 b, float most) { return length(a - b) <= most; }

/// How alike two blocks are and whether two rays differ, for many made-up ones.
static bool same_pairs(Words& w) {
    const uint all = w.next();
    uint alike = 0, different = 0, off = 0, other = 0;
    for (uint k = 0; k < all; k++) {
        MirrorBlock a = {}, b = {};
        a.normal = w.three();
        a.smooth = w.three();
        a.at = w.three();
        a.roughness = w.number();
        b.normal = w.three();
        b.at = w.three();
        b.roughness = w.number();
        const uint x = w.next(), y = w.next();
        const float its = w.number(), mine = likeness(a, b, x, y, plane_slack(float3(a.at), float3(0.0f)));
        alike += its > 0.0f;
        off += !(__builtin_fabs(mine - its) <= 2e-3f);
        LightRay rays[2 * MIRROR_STEPS] = {};
        for (uint n = 0; n < 2; n++) {
            rays[n * MIRROR_STEPS].light = w.three();
            for (uint s = 0; s < MIRROR_STEPS; s++) { rays[n * MIRROR_STEPS + s].albedo = w.three(); }
        }
        const bool differ = w.next() != 0;
        different += differ;
        other += differs(rays, 0, MIRROR_STEPS) != differ;
    }
    printf("%u pairs of blocks: %u are alike, %u of them more or less than they should. %u pairs of rays differ, %u are judged otherwise\n", all, alike, off, different, other);
    MirrorBlock none = {};
    none.roughness = -1.0f;
    MirrorBlock some = {};
    some.normal = some.smooth = float3(0.0f, 0.0f, 1.0f);
    // At a limit 32 bits may round to the other side.
    return off == 0 && other <= 1 && 5 * alike > all && 5 * alike < 4 * all && 5 * different > all && 5 * different < 4 * all && likeness(some, none, 2, 2, 1.0f) == 0.0f;
}

static int run(int count, char** args) {
    Words w(args[1]);
    const bool tells = count > 2;
    bool good = true;
    uint scene = 0;
    long all_there[4] = {0, 0, 0, 0}, all_dead = 0, all_plain = 0;
    printf("     scene   rays  steps  | leaves  steps  place  light  share | light and share together\n");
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
        const float wavers = plain == 2 ? 0.17f : 0.0f;
        long leaves = 0, steps = 0, place = 0, light = 0, share = 0, there = 0;
        double sum[2] = {0, 0}, shares[2] = {0, 0};
        const uint all = w.next();
        for (uint k = 0; k < all; k++) {
            SurfaceMet s;
            s.origin = w.three();
            s.face = w.three();
            s.skip = w.next();
            s.normal = w.three();
            const float3 to_viewer = w.three();
            s.base = w.three();
            s.metallic = w.number();
            s.roughness = w.number();
            const float metres = w.number(), growth = w.number();
            const uint direction = w.next();
            const float its_weight = w.number();
            const float3 its_light = w.three();
            const MirrorFound r = follow_mirror(s, to_viewer, metres, direction, growth, world, lights);
            const char* wrong = nullptr;
            if (fabs(r.weight - its_weight) > 2e-3f + 2e-3f * its_weight) { leaves++; wrong = "weight"; }
            uint mine = 0, its = 0;
            bool same_places = true, same_shares = true;
            float3 my_share = float3(0.0f), its_share = float3(0.0f);
            for (uint n = 0; n < MIRROR_STEPS; n++) {
                const bool is_there = w.next() != 0;
                const float3 at = w.three(), face = w.three(), part = w.three();
                mine += r.steps[n].is_there;
                its += is_there;
                my_share += r.steps[n].share;
                its_share += part;
                if (!is_there || !r.steps[n].is_there) { continue; }
                // A bent mirror makes a small error at its surface larger with each metre.
                same_places = same_places && are_near(r.steps[n].origin, at, 2e-3f + 2e-3f * length(at - s.origin)) && are_near(r.steps[n].face, face, 0.02f);
                same_shares = same_shares && are_near(r.steps[n].share, part, 5e-3f + (0.01f + wavers) * length(part));
            }
            all_there[its]++;
            all_dead += its_weight == 0.0f;
            there += its;
            for (uint n = 0; n < 3; n++) {
                sum[0] += its_light[n] * its_weight;
                sum[1] += r.light[n] * r.weight;
                shares[0] += its_share[n] * its_weight;
                shares[1] += my_share[n] * r.weight;
            }
            if (!wrong && mine != its) { steps++; wrong = "steps"; }
            if (!wrong && !same_places) { place++; wrong = "place"; }
            if (is_plain && !wrong && !are_near(r.light, its_light, 2e-3f + (0.015f + wavers) * length(its_light))) { light++; wrong = "light"; }
            if (is_plain && !wrong && !same_shares) { share++; wrong = "share"; }
            if (tells && wrong) {
                printf("scene %u ray %u, %s: weight %f, %u steps, light %f %f %f, share %f %f %f\n", scene, k, wrong, r.weight, mine, r.light.x, r.light.y, r.light.z,
                       my_share.x, my_share.y, my_share.z);
                printf("        should be weight %f, %u steps, light %f %f %f, share %f %f %f; from %f %f %f, roughness %f, direction %u\n", its_weight, its, its_light.x,
                       its_light.y, its_light.z, its_share.x, its_share.y, its_share.z, s.origin.x, s.origin.y, s.origin.z, s.roughness, direction);
            }
        }
        const double more = sum[0] > 0 ? sum[1] / sum[0] - 1 : sum[1], more_share = shares[0] > 0 ? shares[1] / shares[0] - 1 : shares[1];
        const double most = 1 + MOST_OFF * all;
        const double most_more = is_plain ? MOST_TOGETHER : MOST_WITH_PATTERNS;
        // Few rays say nothing about the mean of many.
        const bool same_sums = (!is_plain && all < FEW_RAYS_HERE) || (fabs(more) <= most_more && fabs(more_share) <= most_more);
        const bool fine = leaves <= most && steps <= most && place <= most && light <= most && share <= most && same_sums;
        good = good && fine;
        all_plain += is_plain && all > 0;
        printf("%-4s %5u  %5u  %5ld  | %6ld  %5ld  %5ld  %5s  %5s | %+.2f %%  %+.2f %%\n", fine ? "ok" : "BAD", scene, all, there, leaves, steps, place,
               is_plain ? std::to_string(light).c_str() : "-", is_plain ? std::to_string(share).c_str() : "-", 100 * more, 100 * more_share);
        scene++;
    }
    good = same_pairs(w) && good;
    if (w.at != w.all.size()) { printf("the file is longer than it says\n"); return 1; }
    // Each number of steps must be among them, or a shader that never goes on would pass.
    return good && all_there[0] > 0 && all_there[1] > 0 && all_there[2] > 0 && all_there[3] > 0 && all_dead > 0 && all_plain > 0 ? 0 : 1;
}
"""


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    return compare(pathlib.Path(sys.argv[1]).resolve(), "mirror-cases", MAIN)


if __name__ == "__main__":
    sys.exit(main())
