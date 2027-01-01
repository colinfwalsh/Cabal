#!/usr/bin/env python3
"""Runs the kernels for light from surface to surface on the processor and compares them with the software renderer.

    blood build cabal_bench.main --release --lto full -o build/cabal_bench
    scripts/check_cell_shader.py build/cabal_bench

This works like `check_light_shader.py`, for `pkg/cabal_metal/src/cell_shaders.blood`. `cabal_bench cell-cases` writes the
tables that a frame would send, and the software's rays, cells and light (`pkg/cabal_render/src/cell_shader_cases.blood`).

It asks three things:

    cells   Given the ends of the software's rays, do the kernels found the same cells, and does each ray get the same one?
    light   Given the software's cells, do they get the same light from their own rays, and with all bounces?
    whole   Do the kernels alone, from the rays of the probes on, bring each probe the same light?

On a GPU many threads run at once, in any order. Here they run one after the other: forwards, backwards and mixed. All
three orders must give the same bits.
"""

import pathlib
import sys

from check_ray_shader import compare

# Also for `check_probe_shader.py`.
KERNELS = r"""
/// A dispatch: `threads` calls of a kernel in one of three orders.
static uint order_of_threads = 0;
template <class F> static void dispatch(uint threads, F call) {
    // An odd number that shares no factor with the number of threads visits each of them once.
    uint step = 1;
    if (order_of_threads == 2) {
        auto common = [](uint a, uint b) { while (b != 0) { uint c = a % b; a = b; b = c; } return a; };
        for (step = threads / 3 * 2 + 1; common(step, threads) != 1; step++) {}
    }
    for (uint k = 0; k < threads; k++) {
        call(order_of_threads == 0 ? k : order_of_threads == 1 ? threads - 1 - k : uint((ulong(k) * step + threads / 2) % threads));
    }
}

/// The buffers of the light, and its passes.
struct Kernels {
    const RayWorld& w;
    const LightWorld& l;
    LightPlan p;
    std::vector<LightProbe> probes;
    std::vector<LightRay> rays;
    std::vector<uint> prints, founders, users, sums;
    std::vector<LightCell> cells;
    std::vector<CellLink> links;
    std::vector<float4> light;
    std::vector<FoundRay> found;

    /// Rows behind the end of each buffer that no kernel may touch.
    static constexpr uint FENCE = 64;
    template <class T> static void make(std::vector<T>& list, ulong rows) {
        // What nobody has written yet must not matter either.
        list.resize(rows + FENCE);
        __builtin_memset((void*)list.data(), 0x4D, list.size() * sizeof(T));
    }
    template <class T> static bool is_whole(const std::vector<T>& list) {
        const unsigned char* end = (const unsigned char*)(list.data() + list.size());
        for (const unsigned char* at = end - FENCE * sizeof(T); at < end; at++) { if (*at != 0x4D) { return false; } }
        return true;
    }
    bool are_whole() const {
        return is_whole(rays) && is_whole(prints) && is_whole(founders) && is_whole(users) && is_whole(sums) && is_whole(cells) && is_whole(links) && is_whole(light) && is_whole(found);
    }

    Kernels(const RayWorld& world, const LightWorld& lights, const std::vector<float4>& plan, const std::vector<float4>& probe_rows)
        : w(world), l(lights), p(*(const LightPlan*)plan.data()) {
        probes.resize(p.probes);
        __builtin_memcpy((void*)probes.data(), probe_rows.data(), probes.size() * sizeof(LightProbe));
        make(rays, p.rays);
        make(found, p.rays);
        make_cells(p.cells, p.slots);
    }
    void make_cells(uint most, uint slots) {
        p.cells = most;
        p.slots = slots;
        make(prints, p.slots);
        make(founders, p.slots * CELL_VARIANTS);
        make(users, 2 * p.cells);
        make(sums, 1 + blocks_of(p.rays));
        make(cells, p.cells);
        make(links, p.cells * CELL_RAYS);
        make(light, 5 * p.cells + 2 * blocks_of(p.cells));
    }
    static uint blocks_of(uint rows) { return (rows + COUNTED_AT_ONCE - 1) / COUNTED_AT_ONCE; }

    void clear() {
        dispatch(max(p.slots, 2 * p.cells), [&](uint t) { clear_cells(t, p, prints.data(), founders.data(), users.data()); });
    }
    void send_probes() {
        dispatch(p.rays, [&](uint t) {
            send_probe_rays(t, w.n, w.nodes, w.order, w.items, w.mesh_nodes, w.triangles, w.volumes, w.places, w.chunks, w.bricks, l.n, l.items, l.looks,
                            l.triangles, l.voxels, l.worn, l.built, l.lamps, l.lamp_nodes, l.air, p, rays.data(), probes.data());
        });
    }
    void find_cells() {
        const uint blocks = blocks_of(p.rays);
        atomic_uint* asked = (atomic_uint*)founders.data();
        dispatch(p.rays, [&](uint t) { place_ends(t, l.n, p, rays.data(), (atomic_uint*)prints.data(), asked); });
        for (uint round = 0; round < CELL_VARIANTS; round++) {
            dispatch(p.rays, [&](uint t) {
                share_cells(t, w.n, w.nodes, w.order, w.items, w.mesh_nodes, w.triangles, w.volumes, w.places, w.chunks, w.bricks, l.n, p, round, rays.data(), asked);
            });
        }
        dispatch(blocks, [&](uint t) { count_founders(t, p, rays.data(), sums.data()); });
        dispatch(1, [&](uint t) { add_founders(t, p, sums.data()); });
        dispatch(blocks, [&](uint t) { number_cells(t, l.n, p, rays.data(), prints.data(), founders.data(), cells.data(), sums.data()); });
        dispatch(p.rays, [&](uint t) { join_cells(t, p, rays.data(), (atomic_uint*)users.data()); });
    }
    void bounce() {
        dispatch(p.cells * CELL_RAYS, [&](uint t) {
            send_cell_rays(t, w.n, w.nodes, w.order, w.items, w.mesh_nodes, w.triangles, w.volumes, w.places, w.chunks, w.bricks, l.n, l.items, l.looks,
                           l.triangles, l.voxels, l.worn, l.built, l.lamps, l.lamp_nodes, l.air, p, prints.data(), founders.data(), cells.data(), users.data(),
                           links.data(), sums.data());
        });
        dispatch(p.cells, [&](uint t) { start_cells(t, p, users.data(), links.data(), light.data(), sums.data()); });
        first_light.assign(light.begin(), light.begin() + p.cells);
        for (uint round = 0; round < BOUNCES; round++) {
            dispatch(p.cells, [&](uint t) { bounce_light(t, p, round, users.data(), links.data(), light.data(), sums.data()); });
        }
        dispatch(blocks_of(p.cells), [&](uint t) { add_steps(t, p, light.data(), sums.data()); });
        dispatch(p.cells, [&](uint t) { finish_cells(t, p, light.data(), sums.data()); });
        dispatch(p.rays, [&](uint t) { light_rays(t, l.n, l.air, p, rays.data(), found.data(), light.data(), probes.data()); });
    }
    std::vector<float4> first_light;

    /// All that a pass after these could read.
    std::vector<uint> answer() const {
        std::vector<uint> out((const uint*)rays.data(), (const uint*)(rays.data() + p.rays));
        out.insert(out.end(), (const uint*)found.data(), (const uint*)(found.data() + p.rays));
        out.push_back(sums[0]);
        for (uint n = 0; n < min(sums[0], p.cells); n++) {
            out.push_back(users[n]);
            for (uint k = 0; k < 3; k++) { out.push_back(as_type<uint>(light[n][k])); }
        }
        return out;
    }
};

"""

MAIN = KERNELS + r"""
struct CellAnswer { uint founder, users; packed_float3 start, light; };

static bool are_near(float3 a, float3 b, float most) { return length(a - b) <= most; }
static double all_of(float3 a) { return double(a.x) + a.y + a.z; }
static double more_than(double found, double wanted) { return wanted > 1e-9 ? found / wanted - 1 : found; }

/// How much may differ, by how plain a scene is. Where a ray just passes an edge or a place lies on the border of two
/// cubes, rounding decides, and one of a cell's 32 rays is a good part of its light. Where surfaces have patterns the
/// shader takes the mean colour, so that only sums say anything.
struct Limits { double cells, start, light, sum, whole, probes; };
static const Limits LIMITS[3] = {{0.02, 0.4, 0.6, 0.01, 0.05, 0.4}, {0.02, 0.008, 0.01, 0.0005, 0.004, 0.001}, {0.005, 0.035, 0.04, 0.0005, 0.002, 0.001}};

/// Whether places anywhere in the world get the numbers that `cell_key` calculates with twice the digits.
static bool places_have_their_numbers() {
    uint state = 7;
    const auto dice = [&]() { state = state * 1664525u + 1013904223u; return double(state >> 8) / double(1 << 24); };
    long checked = 0, wrong = 0;
    for (int n = 0; n < 200000; n++) {
        LightPlan p = {};
        const double reach = 32.0 * __builtin_pow(2.0, 20.0 * dice());
        const int anchor[3] = {int(__builtin_floor((dice() - 0.5) * reach / 16.0)), int(__builtin_floor((dice() - 0.5) * reach / 16.0)), int(__builtin_floor((dice() - 0.5) * reach / 16.0))};
        p.anchor_x = anchor[0]; p.anchor_y = anchor[1]; p.anchor_z = anchor[2];
        const float3 shift = float3(float(32 * dice() - 16), float(32 * dice() - 16), float(32 * dice() - 16));
        const double far = __builtin_pow(2.0, 26.0 * dice() - 10.0);
        const float3 origin = shift + normalize(float3(float(dice() - 0.5), float(dice() - 0.5), float(dice() - 0.5))) * float(far);
        const float3 face = normalize(float3(float(dice() - 0.5), float(dice() - 0.5), float(dice() - 0.5)));
        const double o[3] = {origin.x, origin.y, origin.z}, s[3] = {shift.x, shift.y, shift.z}, f[3] = {face.x, face.y, face.z};
        double square = 0;
        for (int a = 0; a < 3; a++) { square += (o[a] - s[a]) * (o[a] - s[a]); }
        const double distance = __builtin_sqrt(square);
        double side = 1, limit = 8;
        uint level = 8;
        for (; distance > limit; limit *= 2) { side *= 2; level++; }
        for (limit = 1; distance < limit && level > 0 && level <= 8; limit *= 0.5) { side *= 0.5; level--; }
        // On a border rounding decides.
        bool on_border = __builtin_fabs(distance / __builtin_exp2(__builtin_round(__builtin_log2(distance))) - 1) < 1e-4;
        ulong wanted = 0;
        for (int a = 0; a < 3; a++) {
            const double at = (32.0 * anchor[a] + o[a] + f[a] * 0.1 * side) / side, whole = __builtin_floor(at);
            on_border = on_border || at - whole < 0.002 || at - whole > 0.998;
            wanted |= ulong(whole - 65536.0 * __builtin_floor(whole / 65536.0)) << (16 * a);
        }
        if (on_border) { continue; }
        const int along = __builtin_fabs(f[0]) >= __builtin_fabs(f[1]) && __builtin_fabs(f[0]) >= __builtin_fabs(f[2]) ? 0 : __builtin_fabs(f[1]) >= __builtin_fabs(f[2]) ? 1 : 2;
        wanted |= ulong(2 * along + (f[along] > 0 ? 0 : 1)) << 48 | ulong(level) << 51;
        const CellPlace found = cell_place(origin, face, p, shift);
        checked++;
        wrong += (ulong(found.key.y) << 32 | found.key.x) != wanted || found.side != float(side);
    }
    printf("%ld places anywhere in the world, %ld with another number\n", checked, wrong);
    return checked > 100000 && wrong == 0;
}

static int run(int count, char** args) {
    Words w(args[1]);
    const bool tells = count > 2;
    bool good = places_have_their_numbers();
    uint scene = 0;
    ulong all_cells = 0, all_shared = 0, all_alone = 0, all_lost = 0;
    printf("     scene    rays  cells | cells: other rays  other users | light: other start  other end   sum | whole: cells  other ends  other probes   light    sky\n");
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
        const std::vector<float4> plan = w.table(), probes = w.table(), its_rays = w.table(), its_lights = w.table(), its_cells = w.table();
        const LightRay* its = (const LightRay*)its_rays.data();
        const CellAnswer* answers = (const CellAnswer*)its_cells.data();
        const uint cells = uint(its_cells.size() * sizeof(float4) / sizeof(CellAnswer));
        const LightPlan p = *(const LightPlan*)plan.data();
        if (its_rays.size() * sizeof(float4) != p.rays * sizeof(LightRay) || its_lights.size() != p.rays || p.slots < 2 * p.rays) { printf("the tables don't fit the plan\n"); return 1; }

        // The same cells for the same ends, whatever the order of the threads.
        long other_cell = 0, other_users = 0;
        bool is_whole = true;
        std::vector<uint> kept[3];
        for (order_of_threads = 0; order_of_threads < 3; order_of_threads++) {
            Kernels c(world, lights, plan, probes);
            for (uint k = 0; k < p.rays; k++) {
                c.rays[k] = its[k];
                c.rays[k].cell = 77;
            }
            c.clear();
            c.find_cells();
            is_whole = is_whole && c.are_whole();
            for (uint k = 0; k < p.rays; k++) { kept[order_of_threads].push_back(c.rays[k].cell); }
            kept[order_of_threads].insert(kept[order_of_threads].end(), c.users.begin(), c.users.begin() + c.sums[0]);
            if (order_of_threads != 0) { continue; }
            std::vector<uint> founders(p.cells, NO_CELL);
            for (uint k = 0; k < p.rays; k++) {
                if (c.rays[k].cell != NO_CELL && founders[c.rays[k].cell & ~HAS_NUMBER] == NO_CELL) { founders[c.rays[k].cell & ~HAS_NUMBER] = k; }
            }
            for (uint k = 0; k < p.rays; k++) {
                all_lost += its[k].kind == END_SURFACE && its[k].cell == NO_CELL;
                const uint mine = c.rays[k].cell == NO_CELL ? NO_CELL : founders[c.rays[k].cell & ~HAS_NUMBER];
                const uint wanted = its[k].cell == NO_CELL ? NO_CELL : answers[its[k].cell].founder;
                if (mine == wanted) { continue; }
                other_cell++;
                if (tells) { printf("scene %u ray %u: its cell is that of ray %d, but should be that of ray %d\n", scene, k, int(mine), int(wanted)); }
            }
            // Cells that both have, by the ray that founded them.
            for (uint n = 0, m = 0; n < cells; n++) {
                while (m < c.sums[0] && founders[m] < answers[n].founder) { m++; }
                other_users += m >= c.sums[0] || founders[m] != answers[n].founder || c.users[m] != answers[n].users;
            }
        }
        const bool same_cells = kept[0] == kept[1] && kept[0] == kept[2];

        // With room for fewer cells the first ones stay as they are, and the others are left out.
        long other_first = 0;
        for (const uint slots : {p.slots, 512u}) {
            order_of_threads = 0;
            Kernels c(world, lights, plan, probes);
            c.make_cells(max(cells / 2, 1u), slots);
            for (uint k = 0; k < p.rays; k++) { c.rays[k] = its[k]; }
            c.clear();
            c.find_cells();
            for (uint k = 0; k < p.rays && slots == p.slots; k++) {
                const uint all = kept[0][k];
                other_first += c.rays[k].cell != (all == NO_CELL || (all & ~HAS_NUMBER) >= c.p.cells ? NO_CELL : all);
            }
            other_first += c.sums[0] > c.p.cells;
            c.bounce();
            is_whole = is_whole && c.are_whole();
            for (uint k = 0; k < p.rays; k++) { is_whole = is_whole && all_of(c.found[k].light) >= 0 && all_of(c.found[k].light) < 1e6; }
        }

        // The same light for the same cells.
        long other_start = 0, other_light = 0;
        double sum[2] = {0, 0};
        {
            order_of_threads = 0;
            Kernels c(world, lights, plan, probes);
            c.clear();
            for (uint k = 0; k < p.rays; k++) {
                c.rays[k] = its[k];
                if (its[k].cell != NO_CELL) { c.rays[k].cell |= HAS_NUMBER; }
            }
            c.sums[0] = cells;
            for (uint n = 0; n < cells; n++) {
                const LightRay from = its[answers[n].founder];
                const CellPlace place = cell_place(from.origin, from.face, p, lights.n.shift.xyz);
                c.cells[n] = {from.origin, from.skip, from.face, place.side};
                c.users[n] = answers[n].users;
                const uint slot = take_slot(place.key, (atomic_uint*)c.prints.data(), p.slots);
                for (uint i = 0; i < CELL_VARIANTS; i++) {
                    if (c.founders[slot * CELL_VARIANTS + i] == NO_CELL) { c.founders[slot * CELL_VARIANTS + i] = HAS_NUMBER | n; break; }
                }
            }
            c.bounce();
            is_whole = is_whole && c.are_whole();
            double most = 0;
            for (uint n = 0; n < cells; n++) { most = max(float(most), length(answers[n].light)); }
            for (uint n = 0; n < cells; n++) {
                const float3 start = c.first_light[n].xyz, light = c.light[n].xyz;
                const float near = 1e-3f * float(most) + 1e-5f;
                const bool is_other = !are_near(start, answers[n].start, near + 0.02f * length(answers[n].start));
                other_start += is_other;
                other_light += !are_near(light, answers[n].light, near + 0.02f * length(answers[n].light));
                if (tells && is_other) {
                    printf("scene %u cell %u of %u rays: light %f %f %f, but should be %f %f %f\n", scene, n, answers[n].users, start.x, start.y, start.z, answers[n].start.x, answers[n].start.y, answers[n].start.z);
                }
            }
            for (uint k = 0; k < p.rays; k++) {
                if (its[k].kind != END_SURFACE) { continue; }
                sum[0] += all_of(its_lights[k].xyz);
                sum[1] += all_of(c.found[k].light);
            }
        }

        // All of it.
        long other_probes = 0;
        double whole[2] = {0, 0}, open[2] = {0, 0};
        uint found = 0;
        std::vector<uint> wholes[3];
        long other_ends = 0, other_starts = 0;
        for (order_of_threads = 0; order_of_threads < 3; order_of_threads++) {
            Kernels c(world, lights, plan, probes);
            c.clear();
            c.send_probes();
            c.find_cells();
            c.bounce();
            is_whole = is_whole && c.are_whole();
            wholes[order_of_threads] = c.answer();
            if (order_of_threads != 0) { continue; }
            found = c.sums[0];
            std::vector<double> mine(p.probes, 0), wanted(p.probes, 0);
            double most = 0;
            for (uint k = 0; k < found; k++) {
                const LightRay& founder = c.rays[k < cells ? answers[k].founder : 0];
                const LightCell& cell = c.cells[k];
                other_starts += k < cells && founder.cell == (HAS_NUMBER | k) && (cell.skip != founder.skip || any(float3(cell.origin) != float3(founder.origin)) || any(float3(cell.face) != float3(founder.face)));
            }
            for (uint k = 0; k < p.rays; k++) {
                other_ends += c.rays[k].kind != its[k].kind || c.rays[k].skip != its[k].skip || length(float3(c.rays[k].origin) - float3(its[k].origin)) > 0.02f * (1.0f + its[k].t);
                const uint n = k < p.tiles * CELL_RAYS ? k / CELL_RAYS : p.tiles + (k - p.tiles * CELL_RAYS) / FEW_RAYS;
                open[0] += its[k].kind == END_SKY;
                open[1] += c.rays[k].kind == END_SKY;
                if (c.rays[k].kind == END_SURFACE) { mine[n] += all_of(c.found[k].light); }
                if (its[k].kind == END_SURFACE) { wanted[n] += all_of(its_lights[k].xyz); }
            }
            for (uint n = 0; n < p.probes; n++) {
                whole[0] += wanted[n];
                whole[1] += mine[n];
            }
            for (uint n = 0; n < p.probes; n++) { other_probes += fabs(mine[n] - wanted[n]) > 0.1 * wanted[n] + 0.02 * whole[0] / max(p.probes, 1u); }
        }
        const bool same_whole = wholes[0] == wholes[1] && wholes[0] == wholes[2];

        all_cells += cells;
        for (uint n = 0; n < cells; n++) { all_shared += answers[n].users > 1; all_alone += answers[n].users < FEW_USERS; }
        const double more = more_than(sum[1], sum[0]), more_whole = more_than(whole[1], whole[0]), more_open = more_than(open[1], open[0]);
        const Limits& at_most = LIMITS[plain];
        const char* wrong = !same_cells ? "the cells depend on the order of the threads" : !same_whole ? "the light depends on the order of the threads" :
            !is_whole ? "a kernel writes beyond a buffer, or light without end" : other_first != 0 ? "with too little room other cells stay" :
            other_cell > 0.0012 * p.rays || other_users > at_most.cells * cells + 2 || fabs(double(found) - cells) > at_most.cells * cells ? "other cells" :
            other_start > at_most.start * cells + 1 || other_light > at_most.light * cells + 3 || fabs(more) > at_most.sum ? "other light" :
            other_starts != 0 ? "a cell begins elsewhere than the ray that founded it" : other_ends > 0.0012 * p.rays ? "other ends of rays" :
            other_probes > at_most.probes * p.probes + 2 || fabs(more_whole) > at_most.whole || fabs(more_open) > 0.0005 ? "other light in the whole" : "";
        const bool fine = *wrong == 0;
        good = good && fine;
        printf("%-4s %5u  %6u  %5u | %17ld  %11ld | %18ld  %9ld  %+.2f %% | %12u  %10ld  %12ld  %+.2f %%  %+.2f %%  %s\n", fine ? "ok" : "BAD", scene, p.rays, cells, other_cell,
               other_users, other_start, other_light, 100 * more, found, other_ends, other_probes, 100 * more_whole, 100 * more_open, wrong);
        fflush(stdout);
        scene++;
    }
    if (w.at != w.all.size()) { printf("the file is longer than it says\n"); return 1; }
    printf("%lu cells, %lu of them of more than one ray, %lu that send few rays; %lu rays end on surfaces without a cell\n",
           (unsigned long)all_cells, (unsigned long)all_shared, (unsigned long)all_alone, (unsigned long)all_lost);
    return good && all_shared > 0 && all_alone > 0 && all_lost > 0 ? 0 : 1;
}
"""


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    return compare(pathlib.Path(sys.argv[1]).resolve(), "cell-cases", MAIN)


if __name__ == "__main__":
    sys.exit(main())
