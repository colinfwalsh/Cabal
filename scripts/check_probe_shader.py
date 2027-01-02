#!/usr/bin/env python3
"""Runs the kernels that place probes and share their light on the processor and compares them with the software renderer.

    blood build cabal_bench.main --release --lto full -o build/cabal_bench
    scripts/check_probe_shader.py build/cabal_bench

This works like `check_cell_shader.py`, for `pkg/cabal_metal/src/probe_shaders.blood`. `cabal_bench probe-cases` writes the
tables that a frame would send, and the software's probes, their light and what arrives at pixels
(`pkg/cabal_render/src/probe_shader_cases.blood`).

It asks four things:

    places  Do the kernels put probes on the same places of the picture, and find the same walls between them? `cuts` are the
            squares where only the software's probes are given and the kernels find a wall between others of them.
    shared  Given what the software's rays have found, does each probe know the same in the end?
    pixels  Given the software's probes, does the same light arrive at a pixel? The software sends rays to see which probes
            are behind a wall. The shader asks the looks beside the pixel.
    whole   Do the kernels alone, from the picture on, bring each pixel the same light?

On a GPU many threads run at once, in any order. Here they run one after the other: forwards, backwards and mixed. All
three orders must give the same bits.
"""

import pathlib
import sys

from check_cell_shader import KERNELS
from check_ray_shader import compare

MAIN = KERNELS + r"""
struct LitPixel { uint x, y; packed_float3 at, normal; float visible; packed_float3 light; };
struct LitAnswer { float visible; packed_float3 light; };

static double all_of(float3 a) { return double(a.x) + a.y + a.z; }

/// The buffers of the probes, and their passes.
struct Finder : Kernels {
    std::vector<LightLook> seen;
    std::vector<uint> asked, shiny, squares, extras, asks, second, ties, blocks, packed;
    std::vector<ProbeLit> lit;
    std::vector<float4> loose;

    static std::vector<float4> filled(const std::vector<float4>& rows, ulong wanted) {
        std::vector<float4> out = rows;
        out.resize(wanted, float4(0.0f));
        return out;
    }
    Finder(const RayWorld& world, const LightWorld& lights, const std::vector<float4>& plan, const std::vector<float4>& rows)
        : Kernels(world, lights, plan, filled(rows, ulong(((const LightPlan*)plan.data())->probes) * sizeof(LightProbe) / sizeof(float4))) {
        make(seen, p.tiles * (LOOKS_OF_TILE + GRID_TRIES));
        make(asked, p.tiles * (EXTRAS_OF_TILE + 1));
        make(shiny, p.tiles * LOOKS_OF_TILE);
        make(squares, (p.columns + 1) * (p.rows + 1));
        make(extras, p.tiles * EXTRAS_OF_TILE);
        make(ties, p.probes * TIE_WORDS);
        make(asks, ASK_COUNTS + p.probes * ASKS_OF_PROBE);
        make(second, p.tiles * LOOKS_OF_TILE * 2);
        make(blocks, blocks_of(p.tiles * EXTRAS_OF_TILE));
        make(lit, p.probes);
        make(loose, 3 * p.tiles);
        make(packed, (sizeof(LightPlan) + p.probes * sizeof(ProbeLit)) / 4 + squares_of() + p.tiles * (EXTRAS_OF_TILE + LOOKS_OF_TILE * sizeof(WallLook) / 4));
    }
    uint squares_of() const { return (p.columns + 1) * (p.rows + 1); }
    bool all_whole() const {
        return are_whole() && is_whole(seen) && is_whole(shiny) && is_whole(asked) && is_whole(squares) && is_whole(extras) && is_whole(asks) && is_whole(second) && is_whole(ties) && is_whole(blocks) && is_whole(lit) && is_whole(loose) && is_whole(packed);
    }

    void look() {
        dispatch(p.tiles * (LOOKS_OF_TILE + GRID_TRIES), [&](uint t) {
            look_ahead(t, w.n, w.nodes, w.order, w.items, w.mesh_nodes, w.triangles, w.volumes, w.places, w.chunks, w.bricks, l.n, l.items, l.looks,
                       l.triangles, l.voxels, l.worn, l.built, l.lamps, l.lamp_nodes, l.air, p, seen.data(), shiny.data());
        });
    }
    void cover() {
        dispatch(p.tiles * LOOKS_OF_TILE, [&](uint t) {
            cover_looks(t, w.n, w.nodes, w.order, w.items, w.mesh_nodes, w.triangles, w.volumes, w.places, w.chunks, w.bricks, l.n, p, seen.data(),
                        (atomic_uint*)asked.data(), squares.data(), probes.data());
        });
    }
    void add(uint round) {
        dispatch(p.tiles * LOOKS_OF_TILE, [&](uint t) {
            add_extras(t, w.n, w.nodes, w.order, w.items, w.mesh_nodes, w.triangles, w.volumes, w.places, w.chunks, w.bricks, l.n, p, round, seen.data(),
                       (atomic_uint*)asked.data());
        });
    }
    void place() {
        make(probes, p.probes);
        dispatch(p.probes, [&](uint t) { place_probes(t, p, seen.data(), asked.data(), probes.data()); });
        dispatch((p.columns + 1) * (p.rows + 1), [&](uint t) {
            split_squares(t, w.n, w.nodes, w.order, w.items, w.mesh_nodes, w.triangles, w.volumes, w.places, w.chunks, w.bricks, l.n, p, squares.data(), probes.data());
        });
        cover();
        for (uint round = 0; round < EXTRAS_OF_TILE; round++) { add(round); }
        dispatch(blocks_of(p.tiles * EXTRAS_OF_TILE), [&](uint t) { count_extras(t, p, asked.data(), asks.data(), blocks.data()); });
        dispatch(p.tiles * EXTRAS_OF_TILE, [&](uint t) { number_extras(t, p, seen.data(), asked.data(), extras.data(), blocks.data(), probes.data()); });
        tie();
        hide();
    }
    void tie() {
        dispatch(p.probes, [&](uint t) { pair_probes(t, l.n, p, squares.data(), extras.data(), (atomic_uint*)asks.data(), ties.data(), probes.data()); });
        dispatch(p.probes * PAIRS_AT_ONCE, [&](uint t) {
            tie_probes(t, w.n, w.nodes, w.order, w.items, w.mesh_nodes, w.triangles, w.volumes, w.places, w.chunks, w.bricks, l.n, p,
                       (atomic_uint*)squares.data(), extras.data(), asks.data(), (atomic_uint*)ties.data(), probes.data());
        });
    }
    void hide() {
        for (uint round = 0; round < 2; round++) {
            dispatch(p.tiles * LOOKS_OF_TILE, [&](uint t) {
                ask_probes(t, l.n, p, round, second.data(), seen.data(), squares.data(), extras.data(), (atomic_uint*)asks.data(), packed.data(), ties.data(), probes.data());
            });
            dispatch(p.tiles * LOOKS_OF_TILE, [&](uint t) {
                hide_probes(t, w.n, w.nodes, w.order, w.items, w.mesh_nodes, w.triangles, w.volumes, w.places, w.chunks, w.bricks, l.n, p, round,
                            (atomic_uint*)second.data(), seen.data(), extras.data(), asks.data(), (atomic_uint*)packed.data(), probes.data());
            });
        }
    }
    void share() {
        const GlowPlan dark = {};
        const uint no_glow[4] = {};
        dispatch(p.probes, [&](uint t) { share_light(t, l.n, l.air, p, dark, no_glow, squares.data(), extras.data(), found.data(), lit.data(), loose.data(), ties.data(), probes.data()); });
        for (uint round = 0; round < SPREAD_ROUNDS; round++) {
            dispatch(p.tiles, [&](uint t) { spread_light(t, p, round, lit.data(), loose.data()); });
        }
        dispatch(p.tiles, [&](uint t) { finish_probes(t, p, lit.data(), loose.data()); });
    }
    /// Brings all that pixels need into the one table that they read.
    void pack() {
        const uint threads = max(max(uint(sizeof(LightPlan) / 4), p.probes), max(squares_of(), p.tiles * LOOKS_OF_TILE));
        dispatch(threads, [&](uint t) { pack_light(t, p, second.data(), (const uint*)lit.data(), squares.data(), extras.data(), packed.data()); });
    }
    Arriving arriving(const LitPixel& q) const { return arriving_light(uint2(q.x, q.y), q.at, q.normal, probe_field(packed.data())); }

    template <class T> static void add_bits(std::vector<uint>& out, const std::vector<T>& list) {
        out.insert(out.end(), (const uint*)list.data(), (const uint*)(list.data() + list.size() - FENCE));
    }
    /// All that a pass after these could read.
    std::vector<uint> all_bits() const {
        std::vector<uint> out;
        add_bits(out, seen); add_bits(out, squares); add_bits(out, extras); add_bits(out, ties); add_bits(out, probes); add_bits(out, found); add_bits(out, lit); add_bits(out, packed);
        return out;
    }
};

/// How much two lists of light differ: all differences and the difference of the sums, as shares of all light.
struct Apart {
    double all = 0, off = 0, more = 0;
    uint count = 0, other = 0;
    void add(double found, double wanted, double usual) {
        all += wanted;
        off += __builtin_fabs(found - wanted);
        more += found - wanted;
        count++;
        other += __builtin_fabs(found - wanted) > 0.1 * (wanted + 0.1 * usual);
    }
    double mean() const { return all > 1e-9 ? off / all : off; }
    double sum() const { return all > 1e-9 ? more / all : more; }
};

/// Pictures draw round shapes with triangles, and rays meet the shapes themselves. This share of the distance lies between.
static const float FAR_APART = 0.004f;

/// How much may differ, by how plain a scene is, as in `check_cell_shader.py`. `few` is the share of the pixels that may
/// differ by a tenth of their light.
struct Limits { double shared, pixels, pixels_sum, few, whole, whole_sum; };
static const Limits LIMITS[3] = {{0.001, 0.005, 0.002, 0.003, 0.1, 0.05}, {0.001, 0.005, 0.002, 0.003, 0.02, 0.005}, {0.001, 0.005, 0.002, 0.003, 0.02, 0.005}};

/// The same for the 200 loose pieces and for the rooms with posts and balls. Most of these are smaller than the distance
/// between two looks, so for more pixels no look says what hides a probe from them.
static Limits limits_of(uint scene, uint plain) {
    Limits m = LIMITS[plain];
    if (scene == 19 || scene == 25) { m.pixels = 0.012; m.pixels_sum = m.whole_sum = 0.007; m.few = 0.007; }
    return m;
}

/// How many probes and squares may differ. Inside a round shape that is drawn with triangles, many of them lie close to
/// what still counts as one surface, so there it is more.
static double other_places(uint scene) { return scene == 24 ? 0.025 : 0.012; }

/// How many squares may be cut by a wall in one renderer only. Today none is.
static const uint MOST_OTHER_CUTS = 2;

static int run(int count, char** args) {
    Words w(args[1]);
    const bool tells = count > 2;
    bool good = true;
    uint scene = 0;
    printf("     scene  tiles  further | places: other probes  squares     cuts  further | shared: other   mean     sum | pixels  other   mean     sum | whole: other   mean     sum\n");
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
        const std::vector<float4> plan = w.table(), its_probes = w.table(), its_extras = w.table(), its_squares = w.table(), its_found = w.table(),
                                  its_lit = w.table(), its_pixels = w.table();
        const LightPlan p = *(const LightPlan*)plan.data();
        const LightProbe* probes = (const LightProbe*)its_probes.data();
        const uint many = uint(its_probes.size() * sizeof(float4) / sizeof(LightProbe));
        const uint* extras = (const uint*)its_extras.data();
        const uint* squares = (const uint*)its_squares.data();
        const uint of_squares = (p.columns + 1) * (p.rows + 1);
        const LitAnswer* answers = (const LitAnswer*)its_lit.data();
        const LitPixel* pixels = (const LitPixel*)its_pixels.data();
        const uint of_pixels = uint(its_pixels.size() * sizeof(float4) / sizeof(LitPixel));
        const ulong of_found = its_found.size() * sizeof(float4) / sizeof(FoundRay);
        if (p.tiles != p.columns * p.rows || p.probes != p.tiles + MOST_EXTRAS || p.rays != p.tiles * CELL_RAYS + MOST_EXTRAS * FEW_RAYS
            || many < p.tiles || many > p.probes || of_found != ulong(p.tiles) * CELL_RAYS + ulong(many - p.tiles) * FEW_RAYS || its_lit.size() < many) {
            printf("the tables don't fit the plan\n");
            return 1;
        }
        const float3 shift = lights.n.shift.xyz;
        const bool has_sky = ((const AirHead*)lights.air)->has_sky != 0;
        // What the whole sky is worth beside the light from surfaces.
        const float worth = has_sky ? 0.0f : brightness(lights.n.ambient.xyz);
        double of_sky = 0, usual = 0;
        uint used = 0;
        for (ulong k = 0; k < ulong(p.tiles) * CELL_RAYS; k++) {
            const FoundRay& e = ((const FoundRay*)its_found.data())[k];
            if (probes[k / CELL_RAYS].is_used != 0) { of_sky += has_sky ? brightness(e.sky) : worth * float3(e.sky).x; used++; }
        }
        of_sky /= max(used, 1u);
        for (uint n = 0; n < of_pixels; n++) { usual += (of_sky * pixels[n].visible + brightness(pixels[n].light)) / of_pixels; }

        std::vector<uint> bits[3];
        bool is_whole = true, is_sound = true;
        uint other_probes = 0, other_squares = 0, other_cuts = 0, other_extras = 0, my_extras = 0;
        Apart shared, near, whole;
        for (order_of_threads = 0; order_of_threads < 3; order_of_threads++) {
            // The kernels alone.
            Finder c(world, lights, plan, its_probes);
            c.look();
            c.place();
            if (order_of_threads == 0) {
                for (uint n = 0; n < p.tiles; n++) {
                    const LightProbe &a = c.probes[n], &b = probes[n];
                    const bool is_other = (a.is_used != 0) != (b.is_used != 0)
                        || (a.is_used != 0 && (length(float3(a.origin) - float3(b.origin)) > FAR_APART * length(float3(b.origin) - shift) + 1e-4f
                                               || dot(float3(a.normal), float3(b.normal)) < 0.999f || a.set != b.set || a.skip != b.skip));
                    other_probes += is_other;
                    if (is_other && tells) { printf("probe %u: used %u %u, %g apart, turned %g, set %u %u, skip %u %u\n", n, a.is_used, b.is_used, length(float3(a.origin) - float3(b.origin)), dot(float3(a.normal), float3(b.normal)), a.set, b.set, a.skip, b.skip); }
                }
                for (uint n = 0; n < of_squares; n++) {
                    const uint a = c.squares[n] & 255, b = squares[n] & 255;
                    // The numbers of the groups don't matter.
                    bool is_other = ((c.squares[n] & IS_SPLIT) != 0) != ((squares[n] & 256) != 0);
                    for (uint i = 0; i < 4; i++) { for (uint k = 0; k < i; k++) {
                        is_other = is_other || ((((a >> 2 * i) ^ (a >> 2 * k)) & 3) == 0) != ((((b >> 2 * i) ^ (b >> 2 * k)) & 3) == 0);
                    } }
                    other_squares += is_other;
                }
                for (uint n = 0; n < p.tiles * EXTRAS_OF_TILE; n++) {
                    const uint mine = c.extras[n], its = extras[n % p.tiles * EXTRAS_OF_TILE + n / p.tiles];
                    my_extras += mine != NO_PROBE;
                    other_extras += (mine == NO_PROBE) != (its == NO_PROBE)
                        || (mine != NO_PROBE && length(float3(c.probes[mine].origin) - float3(probes[its].origin)) > FAR_APART * length(float3(probes[its].origin) - shift) + 1e-4f);
                }
            }
            c.clear();
            c.send_probes();
            c.find_cells();
            c.bounce();
            c.share();
            c.pack();
            bits[order_of_threads] = c.all_bits();
            is_whole = is_whole && c.all_whole();
            if (order_of_threads > 0) { continue; }
            for (uint n = 0; n < of_pixels; n++) {
                const Arriving a = c.arriving(pixels[n]);
                whole.add(of_sky * a.visible + brightness(a.light), of_sky * pixels[n].visible + brightness(pixels[n].light), usual);
                is_sound = is_sound && a.visible >= -0.5f && a.visible < 2.0f && all_of(a.light) > -1e6 && all_of(a.light) < 1e6;
            }

            // With what the software's rays have found.
            Finder g(world, lights, plan, its_probes);
            g.look();
            for (uint n = 0; n < of_squares; n++) { g.squares[n] = (squares[n] & 255) | ((squares[n] & 256) != 0 ? IS_SPLIT : 0); }
            for (uint tile = 0; tile < p.tiles; tile++) {
                for (uint i = 0; i < EXTRAS_OF_TILE; i++) {
                    const uint number = extras[tile * EXTRAS_OF_TILE + i];
                    g.extras[i * p.tiles + tile] = number;
                    if (number != NO_PROBE) { g.probes[number].is_used = tile + 1; }
                }
            }
            for (uint n = 0; n < ASK_COUNTS; n++) { g.asks[n] = 0; }
            g.tie();
            for (uint n = 0; n < of_squares; n++) { other_cuts += ((g.squares[n] & IS_CUT) != 0) != ((squares[n] & 512) != 0); }
            __builtin_memcpy((void*)g.found.data(), its_found.data(), of_found * sizeof(FoundRay));
            g.share();
            for (uint n = 0; n < many; n++) {
                if (probes[n].is_used == 0) { continue; }
                const float3 light = g.lit[n].light, its = answers[n].light;
                shared.add(of_sky * g.lit[n].visible + brightness(light), of_sky * answers[n].visible + brightness(its), usual);
                g.lit[n].light = its;
                g.lit[n].visible = answers[n].visible;
            }
            // With the software's probes.
            g.hide();
            g.pack();
            for (uint n = 0; n < of_pixels; n++) {
                const Arriving a = g.arriving(pixels[n]);
                const double mine = of_sky * a.visible + brightness(a.light), its = of_sky * pixels[n].visible + brightness(pixels[n].light);
                near.add(mine, its, usual);
                if (tells && __builtin_fabs(mine - its) > 0.1 * (its + 0.1 * usual)) {
                    const uint tile = pixels[n].y / p.spacing * p.columns + pixels[n].x / p.spacing;
                    const GridPlace place = grid_place(uint2(pixels[n].x, pixels[n].y), p);
                    printf("pixel %u %u: %g, not %g; tile %u, walls %u, first further %d\n", pixels[n].x, pixels[n].y, mine, its, tile,
                           g.squares[place.square.y * (p.columns + 1) + place.square.x] >> 30, int(g.extras[tile]));
                }
            }
        }
        const bool one_order = bits[0] == bits[1] && bits[0] == bits[2];
        const Limits m = limits_of(scene, plain);
        const char* bad = !is_whole ? "a kernel wrote behind the end of a table" : !one_order ? "the order of the threads matters" : !is_sound ? "a pixel has an impossible light"
            : other_probes + other_squares + other_extras > other_places(scene) * (p.tiles + of_squares + many) ? "probes lie elsewhere"
            : other_cuts > MOST_OTHER_CUTS ? "walls stand elsewhere"
            : shared.mean() > m.shared ? "probes share their light otherwise" : near.mean() > m.pixels || near.other > m.few * of_pixels || __builtin_fabs(near.sum()) > m.pixels_sum ? "pixels mix probes otherwise"
            : whole.mean() > m.whole || __builtin_fabs(whole.sum()) > m.whole_sum ? "other light arrives" : "";
        printf("%s  %6u %6u  %3u %3u | %20u %8u %8u %8u | %13u %6.2f %% %+6.2f %% | %6u %6u %6.2f %% %+6.2f %% | %12u %6.2f %% %+6.2f %%  %s\n", bad[0] == 0 ? "ok " : "BAD", scene, p.tiles,
               many - p.tiles, my_extras, other_probes, other_squares, other_cuts, other_extras, shared.other, 100 * shared.mean(), 100 * shared.sum(), of_pixels, near.other, 100 * near.mean(), 100 * near.sum(),
               whole.other, 100 * whole.mean(), 100 * whole.sum(), bad);
        good = good && bad[0] == 0;
        scene++;
    }
    if (w.at != w.all.size() || scene == 0) {
        printf("the numbers don't end where they should\n");
        return 1;
    }
    return good ? 0 : 1;
}
"""


def main():
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    return compare(pathlib.Path(sys.argv[1]).resolve(), "probe-cases", MAIN)


if __name__ == "__main__":
    sys.exit(main())
