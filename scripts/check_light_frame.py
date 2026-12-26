#!/usr/bin/env python3
"""Runs the passes that find bounced light in a frame on the processor, just as the frame lists them.

    blood build cabal_bench.main --release -o build/cabal_bench
    scripts/check_light_frame.py build/cabal_bench

`check_light_shader.py`, `check_cell_shader.py` and `check_probe_shader.py` call each kernel by hand and make its buffers
themselves. So they can't see a buffer that the frame makes too small, one in the wrong slot, a pass too few or too many
threads. A graphics processor may stop at such a fault, or draw nonsense without a word.

`cabal_bench light-frames` writes the passes of the second frame of each scene (`pkg/cabal_render/src/light_frame_cases.blood`).
This reads in the text of the shaders what each kernel wants in which slot, gives it the buffers of the frame, each exactly
as long as the frame says, and starts as many threads as the frame does. What nobody has written is filled with nonsense.
The compiler's address sanitizer stops at the first byte beside a buffer.

In the end the light that arrives at pixels and the light that they mirror must be the software's, and the same bits
whatever the order of the threads. Two things differ by chance. A cell takes its light at the place where the first ray met
it, and the shaders choose another first ray: that changes the light of one scene a little, but not that of all scenes in
one direction. And a picture draws a sphere as a mesh, while a ray meets a true sphere, so that sharp reflections lie a
little elsewhere.
"""

import pathlib
import re
import sys

from check_cell_shader import KERNELS
from check_ray_shader import compare

BUFFER = re.compile(r"^(?:const )?(device|constant) (?:const )?(\w+)\s*([*&])\s*(\w+)$")


def callers(text: str) -> str:
    """For each kernel with buffers alone, a function that takes those from their slots."""
    out = []
    for name, inside in re.findall(r"^kernel void (\w+)\((.*?)\) \{$", text, re.M | re.S):
        handed = []
        for one in inside.split(",\n"):
            what, attribute = re.fullmatch(r"\s*(.*?)\s*\[\[(.*)\]\]\s*", one, re.S).groups()
            slot = re.fullmatch(r"buffer\((\w+)\)", attribute)
            found = BUFFER.match(what)
            if attribute == "thread_position_in_grid" and what.startswith("uint "):
                handed.append("t")
            elif slot and slot.group(1).isdigit() and found:
                kind, sign = found.group(2), found.group(3)
                handed.append(f"{'*' if sign == '&' else ''}({kind}*)b[{slot.group(1)}]")
            else:
                break
        else:
            out.append(f'    {{"{name}", [](uint t, char** b) {{ {name}(t, {", ".join(handed[1:])}); }}}},')
    return "\n".join(["struct Caller { const char* name; void (*call)(uint, char**); };", "static const Caller CALLERS[] = {", *out, "};"])


MAIN = r"""
struct LitPixel { uint x, y; packed_float3 at, normal; float visible; packed_float3 light; };
struct MirrorPixel { uint x, y; packed_float3 at, normal, smooth, to_viewer, base; float metallic, roughness, part, found; packed_float3 light; };
struct Binding { uint slot, buffer, from; };
struct Pass { std::string main; uint threads; std::vector<Binding> uses; };
struct Memory { uint bytes; std::vector<float4> before; uint words; };

/// The slots of the light's tables, and how many a kernel can have.
constant uint SIZES = 10, AIR = 19, PLAN = 20, SLOTS = 31;
/// How far the light of plain surfaces may be from the software's, on average over the scenes.
constant double USUAL_MEAN = 0.0025;
/// How much more or less light all plain scenes together may have.
constant double USUAL_SUM = 0.001;
/// How many scenes must have something that mirrors.
constant uint FEWEST_MIRRORS = 10;
/// How far apart the pixels lie that are compared, `CASE_MIRROR_PIXEL_STEP`. There are more where mirrors have edges.
constant uint STEP_OF_PIXELS = 7;

/// The kernel that runs, for the case that it reads or writes beside a buffer.
static const char* at_work = "";
extern "C" void __asan_set_death_callback(void (*)());

/// What the shaders' mirrors show beside the software's: pixels that mirror something, those where only one of both found
/// light, those whose light differs by more than a tenth, the light and what it differs by.
struct Mirrored { uint side = 0, pixels = 0, apart = 0, other = 0; double all = 0, off = 0, more = 0, part = 0; uint edges = 0, its_edges = 0, own = 0, own_other = 0, middles = 0, turned = 0, looked_at = 0, strange = 0; };

/// What is wrong with mirrors, if anything. On patterned things a ray takes the mean look of the whole pattern, so that both
/// need not agree on what is shiny.
static const char* wrong_mirrors(const Mirrored& m, bool is_plain) {
    if (!(m.part <= 1e-5)) { return "the part of the mirrored light that rays find is another"; }
    if (m.apart > 4 + m.pixels * (is_plain ? 0.005 : 0.45)) { return "other pixels have mirrors"; }
    if (!(m.off <= m.all * (is_plain ? 0.025 : 0.06)) || !(__builtin_fabs(m.more) <= m.all * (is_plain ? 0.005 : 0.05))) { return "mirrors show other light"; }
    if (m.edges + 3 + m.its_edges / 4 < m.its_edges || m.edges > m.its_edges + 3 + m.its_edges / 4) { return "other blocks have a ray for each pixel"; }
    if (m.own_other > 3 + m.own * 0.1) { return "pixels with a ray of their own show other light"; }
    // Behind one surface there may be another.
    if (m.strange > m.looked_at / 200) { return "places off a mirror take its light"; }
    if (m.turned > 1 + m.middles / 50) { return "blocks lie elsewhere or face another way"; }
    return "";
}

/// Light as bright as a picture shows it. Otherwise the reflections of a few lamps would outweigh all the rest.
static double as_shown(double light) { return light / (1 + light); }

/// The two directions along the surface of a cell, by the number of the axis.
static uint2 along_face(uint2 key) {
    const uint across = ((key.y >> 16) & 7) >> 1;
    return across == 0 ? uint2(1, 2) : across == 1 ? uint2(0, 2) : uint2(0, 1);
}

static RayWorld world_of(char** b) {
    return {*(const TraceSizes*)b[0], (const RayNode*)b[1], (const uint*)b[2], (const RayItem*)b[3], (const RayNode*)b[4],
            (const RayTriangle*)b[5], (const GridVolume*)b[6], (const uint*)b[7], (const uint*)b[8], (const uint2*)b[9]};
}

/// Whether a place lies where it should in its cell, and light that grows evenly from cell to cell still does between them.
static bool mixes_evenly(float3 origin, float3 face, const LightPlan& p, float3 shift) {
    const CellPlace own = cell_place(origin, face, p, shift);
    const float2 at = place_in_cell(origin, face, own, p);
    if (!(at.x >= 0.0f && at.x <= 1.0f && at.y >= 0.0f && at.y <= 1.0f)) { return false; }
    const uint2 axes = along_face(own.key);
    for (uint n = 0; n < 2; n++) {
        float3 there = origin;
        there[axes[n]] += 0.3f * own.side;
        const CellPlace next = cell_place(there, face, p, shift);
        if (next.side != own.side) { continue; }
        const float2 moved = place_in_cell(there, face, next, p) - at;
        const float wanted = all(next.key == own.key) ? 0.3f : -0.7f;
        // On the border itself both cells are right.
        const float off = __builtin_fabs(moved[n] - wanted);
        if (min(off, __builtin_fabs(off - 1.0f)) > 0.01f || (off > 0.01f && min(at[n], 1.0f - at[n]) > 0.01f && __builtin_fabs(at[n] - 0.7f) > 0.01f) || __builtin_fabs(moved[1 - n]) > 0.01f) { return false; }
    }
    uint beside[BESIDE], fewer[BESIDE];
    float4 light[BESIDE], same[BESIDE];
    for (uint k = 0; k < BESIDE; k++) {
        beside[k] = k;
        fewer[k] = k == ITSELF ? k : NO_CELL;
        light[k] = float4(float3(1.0f + k % 3 + 10.0f * (k / 3)), 0.0f);
        same[k] = float4(2.0f);
    }
    const float mine = light_between(light, beside, 0, at, p).x, wanted = 1.0f + at.x + 0.5f + 10.0f * (at.y + 0.5f);
    return __builtin_fabs(mine - wanted) < 1e-3f && __builtin_fabs(light_between(same, fewer, 0, at, p).x - 2.0f) < 1e-3f;
}

/// Checks what `cells_beside` found with a search through all cells.
static const char* wrong_beside(char** b) {
    const LightPlan& p = *(const LightPlan*)b[20];
    const LightCell* cells = (const LightCell*)b[25];
    const uint *beside = (const uint*)b[26], *users = (const uint*)b[27];
    const uint count = min(((const uint*)b[29])[0], p.cells);
    const float3 shift = ((const LightSizes*)b[10])->shift.xyz;
    const RayWorld w = world_of(b);
    std::vector<CellPlace> places;
    for (uint t = 0; t < count; t++) { places.push_back(cell_place(float3(cells[t].origin), float3(cells[t].face), p, shift)); }
    // Far away cells are larger than the steps of the anchor.
    LightPlan far = p;
    far.anchor_x += 5;
    far.anchor_y -= 3;
    far.anchor_z += 7;
    uint seen = 0, others = 0, missing = 0, uneven = 0;
    for (uint t = 0; t < count; t++) {
        if (users[p.cells + t] == 0) { continue; }
        const float3 origin = cells[t].origin, face = cells[t].face;
        uneven += !mixes_evenly(origin, face, p, shift) + !mixes_evenly(shift + 300.0f * (origin - shift), face, far, shift);
        const uint2 axes = along_face(places[t].key);
        for (uint i = 0; i < BESIDE; i++) {
            const uint found = beside[t * BESIDE + i];
            if (i == ITSELF) { others += found != t; continue; }
            float3 there = origin;
            there[axes.x] += (float(i % 3) - 1.0f) * places[t].side;
            there[axes.y] += (float(i / 3) - 1.0f) * places[t].side;
            const CellPlace wanted = cell_place(there, face, p, shift);
            // Nearer or farther ones may be of another size.
            if (wanted.side != places[t].side) { continue; }
            seen++;
            if (found != NO_CELL) {
                others += found >= count || !all(places[found].key == wanted.key) || !shares_cell(origin, face, float3(cells[found].origin), float3(cells[found].face), places[t].side, w);
                continue;
            }
            for (uint c = 0; c < count; c++) {
                if (all(places[c].key == wanted.key) && shares_cell(origin, face, float3(cells[c].origin), float3(cells[c].face), places[t].side, w)) { missing++; break; }
            }
        }
    }
    if (others + missing + uneven > 0) { printf("of %u cells beside others %u are the wrong ones and %u missing, and light is mixed wrongly at %u places\n", seen, others, missing, uneven); }
    // A place on a border may round to the other side, and only a few surfaces fit into one cube.
    if (others > 2 + seen / 200 || missing > 2 + seen / 50) { return "other cells lie beside each other"; }
    return uneven > 2 + seen / 200 ? "light between cells is mixed wrongly" : "";
}

/// If every cell were equally bright, a mirror ray would bring its own light and all shares of its surfaces.
static const char* wrong_sum(char** b) {
    const LightPlan& p = *(const LightPlan*)b[20];
    const LightRay* rays = (const LightRay*)b[22] + rays_of_probes(p);
    const uint* beside = (const uint*)b[26];
    const std::vector<float4> light(p.cells, float4(1.0f));
    std::vector<MirrorRay> found(rays_of_mirrors(p));
    dispatch(uint(found.size()), [&](uint t) { light_mirrors(t, *(const LightSizes*)b[10], p, (const LightRay*)b[22], beside, found.data(), light.data()); });
    for (uint t = 0; t < found.size(); t++) {
        float3 wanted = rays[t * MIRROR_STEPS].light;
        for (uint k = 0; k < MIRROR_STEPS; k++) {
            const LightRay& step = rays[t * MIRROR_STEPS + k];
            if (step.cell == NO_CELL) { continue; }
            const uint cell = step.cell & ~HAS_NUMBER;
            if (cell >= p.cells || beside[cell * BESIDE + ITSELF] != cell) { return "a mirror shows a cell that has none beside it"; }
            wanted += float3(step.albedo);
        }
        if (!(length(float3(found[t].light) - wanted) <= 1e-3f * (1.0f + length(wanted)))) { return "mirrors leave out light"; }
    }
    return "";
}

/// A block that sends several rays must send them different ways.
static const char* wrong_further(char** b) {
    const LightPlan& p = *(const LightPlan*)b[20];
    const MirrorPlan m = *(const MirrorPlan*)b[23];
    const LightRay* rays = (const LightRay*)b[22] + rays_of_probes(p);
    uint all = 0, same = 0;
    for (uint job = 0; job < m.alone; job++) {
        std::vector<const LightRay*> list = {rays + ((const uint*)b[28])[job] * MIRROR_STEPS};
        for (uint k = 0; k + 1 < m.most; k++) { list.push_back(rays + (m.blocks + job * (m.most - 1) + k) * MIRROR_STEPS); }
        for (uint i = 0; i < list.size(); i++) {
            for (uint k = 0; k < i; k++) {
                if (list[i]->kind != END_SURFACE) { continue; }
                all++;
                same += list[k]->kind == END_SURFACE && __builtin_memcmp(&list[i]->origin, &list[k]->origin, 12) == 0;
            }
        }
    }
    return same > all / 500 ? "further rays go the same way" : "";
}

/// Blocks are as small as the limit lets them be.
static bool is_smallest(const MirrorPlan& m) {
    const uint step = m.side * m.of_look, looks = m.blocks / (m.of_look * m.of_look);
    for (uint side = 1; side < m.side; side++) {
        if (step % side == 0 && looks * (step / side) * (step / side) <= MIRROR_BLOCKS) { return false; }
    }
    return true;
}

static Mirrored compared_mirrors(const std::vector<float4>& pixels, const uint* table) {
    Mirrored m;
    const LightPlan& p = *(const LightPlan*)table;
    const PackedLight parts = packed_light(p);
    const MirrorPlan plan = *(const MirrorPlan*)(table + parts.mirrors);
    for (uint n = 0; n < pixels.size() * sizeof(float4) / sizeof(MirrorPixel); n++) {
        const MirrorPixel& q = ((const MirrorPixel*)pixels.data())[n];
        const Lobes s = lobes(q.normal, q.to_viewer, q.base, q.metallic, q.roughness);
        const float part = traced_part(s);
        m.part = __builtin_fmax(m.part, __builtin_fabs(part - q.part));
        if (q.part == 0.0f) { continue; }
        const float4 mine = mirror_light(uint2(q.x, q.y), q.at, q.smooth, q.normal, table);
        if (q.found == 2.0f) {
            const double a = as_shown(brightness(q.light)), c = as_shown(brightness(mine.xyz));
            m.own++;
            m.own_other += __builtin_fabs(a - c) > 0.1 * (a + 0.01);
        }
        const uint number = block_at(uint2(q.x, q.y) / plan.side, plan, table + parts.first, p);
        if (number != NO_BLOCK && q.x % plan.side == plan.side / 2 && q.y % plan.side == plan.side / 2) {
            const ShownMirror& block = ((const ShownMirror*)(table + parts.blocks))[number];
            m.middles++;
            m.turned += block.weight > 0.0f && !(length(float3(block.smooth) - float3(q.smooth)) < 0.03f && length(float3(block.at) - float3(q.at)) < plane_slack(q.at, p.shift));
        }
        const bool has_own = number != NO_BLOCK && (plan.side == 1 || ((const ShownMirror*)(table + parts.blocks))[number].fine != NO_BLOCK);
        if (!has_own) {
            // A place that faces the other way or lies far behind the surface shows none of these blocks.
            const float3 behind = float3(q.at) - float3(q.smooth) * (0.5f * length(float3(q.at) - float3(p.shift)));
            m.looked_at += 2;
            m.strange += mirror_light(uint2(q.x, q.y), q.at, q.smooth, -float3(q.normal), table).w > 0.0f;
            m.strange += mirror_light(uint2(q.x, q.y), behind, q.smooth, q.normal, table).w > 0.0f;
        }
        if (q.x % STEP_OF_PIXELS != 0 || q.y % STEP_OF_PIXELS != 0) { continue; }
        m.pixels++;
        const double weight = q.part * brightness(s.mirror_total), its = as_shown(brightness(q.light)), ours = as_shown(brightness(mine.xyz));
        if ((mine.w > 0.0f) != (q.found > 0.0f)) { m.apart++; continue; }
        m.all += weight * its;
        for (uint k = 0; k < 3; k++) { m.off += weight / 3 * __builtin_fabs(as_shown(mine[k]) - as_shown(float3(q.light)[k])); }
        m.more += weight * (ours - its);
        m.other += __builtin_fabs(ours - its) > 0.1 * (its + 0.01);
    }
    return m;
}

static int run(int count, char** args) {
    __asan_set_death_callback([] { printf("'%s' goes beside a buffer\n", at_work); fflush(stdout); });
    Words w(args[1]);
    bool good = true;
    uint scene = 0;
    ulong all_pixels = 0, all_wanted = 0, all_off = 0;
    // One round of light too few changes each scene a little.
    double plain_means = 0, plain_sums = 0, plain_scenes = 0;
    uint with_mirrors = 0;
    printf("     scene  passes  buffers     bytes    threads | further    off | pixels  other   mean     sum | side mirrors  apart  other   mean     sum     part | edges  its    own  other |  turned   |  off it\n");
    while (w.next() == 1) {
        std::vector<Pass> passes(w.next());
        for (Pass& p : passes) {
            p.main.resize(w.next());
            for (char& letter : p.main) { letter = char(w.next()); }
            p.threads = w.next();
            p.uses.resize(w.next());
            for (Binding& u : p.uses) { u.slot = w.next(); u.buffer = w.next(); u.from = w.next(); }
        }
        std::vector<Memory> memory(w.next());
        ulong bytes = 0, threads = 0;
        for (Memory& m : memory) {
            m.bytes = w.next();
            m.words = w.all[w.at];
            m.before = w.table();
            bytes += m.bytes;
            if (m.words * 4ul > m.bytes) { printf("a buffer is shorter than what is in it\n"); return 1; }
        }
        const bool is_plain = w.next() != 0;
        struct Answer { uint side, edges; std::vector<float4> extras, pixels, mirrors; };
        std::vector<Answer> answers(w.next());
        for (Answer& a : answers) { a.side = w.next(); a.edges = w.next(); a.extras = w.table(); a.pixels = w.table(); a.mirrors = w.table(); }
        uint of_pixels = 0;

        std::vector<uint> bits[3];
        double all = 0, off = 0, more = 0;
        uint other = 0, extras_wanted = 0, extras_off = 0;
        Mirrored mirrored;
        const char* bad = passes.empty() ? "the frame has no such passes" : "";
        for (order_of_threads = 0; order_of_threads < 3 && bad[0] == 0; order_of_threads++) {
            std::vector<char*> kept;
            for (const Memory& m : memory) {
                kept.push_back((char*)malloc(m.bytes));
                __builtin_memset(kept.back(), 0x4D, m.bytes);
                __builtin_memcpy(kept.back(), m.before.data(), m.words * 4ul);
            }
            char *sizes = nullptr, *air = nullptr, *found = nullptr, *packed = nullptr, *extras = nullptr;
            const LightPlan* plan = nullptr;
            uint packed_words = 0;
            for (const Pass& p : passes) {
                char* slots[SLOTS] = {};
                for (const Binding& u : p.uses) {
                    if (u.slot >= SLOTS || slots[u.slot] != nullptr || u.from >= memory[u.buffer].bytes) { printf("%s: slot %u can't be bound\n", p.main.c_str(), u.slot); return 1; }
                    slots[u.slot] = kept[u.buffer] + u.from;
                    if (u.slot == SIZES) { sizes = slots[SIZES]; }
                    if (u.slot == AIR) { air = slots[AIR]; }
                    if (u.slot == PLAN) { plan = (const LightPlan*)slots[PLAN]; }
                    if (p.main == "light_rays" && u.slot == 27) { found = slots[27]; }
                    if (p.main == "number_extras" && u.slot == 26) { extras = slots[26]; }
                    if (p.main == "pack_light" && u.slot == 28) { packed = slots[28]; packed_words = memory[u.buffer].bytes / 4; }
                }
                const Caller* c = nullptr;
                for (const Caller& one : CALLERS) { if (p.main == one.name) { c = &one; } }
                if (c == nullptr || p.threads == 0) { printf("there is no kernel '%s' that takes %u threads and buffers alone\n", p.main.c_str(), p.threads); return 1; }
                at_work = c->name;
                dispatch(p.threads, [&](uint t) { c->call(t, slots); });
                threads += order_of_threads == 0 ? p.threads : 0;
                if (order_of_threads == 0 && bad[0] == 0) {
                    at_work = "a comparison";
                    bad = p.main == "cells_beside" ? wrong_beside(slots) : p.main == "light_mirrors" ? wrong_sum(slots) : p.main == "send_more_mirrors" ? wrong_further(slots) : "";
                }
            }
            if (sizes == nullptr || air == nullptr || plan == nullptr || found == nullptr || packed == nullptr || extras == nullptr) { printf("a table of light is missing\n"); return 1; }
            at_work = "pixels";
            bits[order_of_threads].assign((uint*)packed, (uint*)packed + packed_words);
            if (order_of_threads == 0) {
                const uint side = ((const MirrorPlan*)((const uint*)packed + packed_light(*plan).mirrors))->side;
                const Answer* its_answer = nullptr;
                for (const Answer& a : answers) { if (a.side == side) { its_answer = &a; } }
                if (its_answer == nullptr) { printf("scene %u: mirrors have blocks of %u pixels\n", scene, side); return 1; }
                const LitPixel* pixels = (const LitPixel*)its_answer->pixels.data();
                of_pixels = uint(its_answer->pixels.size() * sizeof(float4) / sizeof(LitPixel));
                mirrored = compared_mirrors(its_answer->mirrors, (const uint*)packed);
                mirrored.side = side;
                const MirrorPlan& mirrors = *(const MirrorPlan*)((const uint*)packed + packed_light(*plan).mirrors);
                mirrored.edges = mirrors.edges;
                mirrored.its_edges = its_answer->edges;
                if (!is_smallest(mirrors)) { bad = "blocks are larger than they need to be"; }
                for (uint n = 0; n < plan->tiles * EXTRAS_OF_TILE; n++) {
                    const bool its = ((const uint*)its_answer->extras.data())[n % plan->tiles * EXTRAS_OF_TILE + n / plan->tiles] != NO_PROBE;
                    extras_wanted += its;
                    extras_off += its != (((const uint*)extras)[n] != NO_PROBE);
                }
                // What the whole sky is worth beside the light from surfaces.
                const bool has_sky = ((const AirHead*)air)->has_sky != 0;
                const float worth = has_sky ? 0.0f : brightness(((const LightSizes*)sizes)->ambient.xyz);
                double of_sky = 0, usual = 0;
                uint used = 0;
                for (ulong k = 0; k < ulong(plan->tiles) * CELL_RAYS; k++) {
                    const FoundRay& e = ((const FoundRay*)found)[k];
                    if (e.left < 0.0f) { continue; }
                    of_sky += has_sky ? brightness(e.sky) : worth * float3(e.sky).x;
                    used++;
                }
                of_sky /= max(used, 1u);
                for (uint n = 0; n < of_pixels; n++) { usual += (of_sky * pixels[n].visible + brightness(pixels[n].light)) / of_pixels; }
                for (uint n = 0; n < of_pixels; n++) {
                    const LitPixel& q = pixels[n];
                    const Arriving a = arriving_light(uint2(q.x, q.y), q.at, q.normal, probe_field((const uint*)packed));
                    const double mine = of_sky * a.visible + brightness(a.light), its = of_sky * q.visible + brightness(q.light);
                    all += its;
                    off += __builtin_fabs(mine - its);
                    more += mine - its;
                    other += __builtin_fabs(mine - its) > 0.1 * (its + 0.1 * usual);
                }
            }
            for (char* one : kept) { free(one); }
        }
        const double mean = all > 1e-9 ? off / all : off, sum = all > 1e-9 ? more / all : more;
        if (bad[0] == 0) {
            bad = bits[0] != bits[1] || bits[0] != bits[2] ? "the order of the threads matters"
                : extras_off > 4 + extras_wanted / 10 ? "further probes lie elsewhere"
                : !(mean <= (is_plain ? 0.012 : 0.05)) || !(__builtin_fabs(sum) <= (is_plain ? 0.008 : 0.03)) ? "other light arrives" : wrong_mirrors(mirrored, is_plain);
        }
        printf("%s  %6u  %6zu  %7zu  %8lu  %9lu | %7u %6u | %6u %6u %6.2f %% %+6.2f %% | %4u %7u %6u %6u %6.2f %% %+6.2f %% %8.6f | %5u %5u %5u %5u | %2u of %4u | %2u of %5u  %s\n", bad[0] == 0 ? "ok " : "BAD", scene, passes.size(), memory.size(), (unsigned long)bytes,
               (unsigned long)threads, extras_wanted, extras_off, of_pixels, other, 100 * mean, 100 * sum, mirrored.side, mirrored.pixels, mirrored.apart, mirrored.other,
               100 * mirrored.off / __builtin_fmax(mirrored.all, 1e-9), 100 * mirrored.more / __builtin_fmax(mirrored.all, 1e-9), mirrored.part,
               mirrored.edges, mirrored.its_edges, mirrored.own, mirrored.own_other, mirrored.turned, mirrored.middles, mirrored.strange, mirrored.looked_at, bad);
        good = good && bad[0] == 0;
        all_pixels += of_pixels;
        all_wanted += extras_wanted;
        all_off += extras_off;
        plain_scenes += is_plain && of_pixels > 0;
        plain_means += is_plain ? mean : 0;
        plain_sums += is_plain ? sum : 0;
        with_mirrors += mirrored.pixels > 0;
        scene++;
    }
    if (w.at != w.all.size() || all_pixels == 0) {
        printf("the numbers don't end where they should\n");
        return 1;
    }
    const double usual_mean = plain_means / max(plain_scenes, 1.0), usual_sum = plain_sums / max(plain_scenes, 1.0);
    printf("a scene with plain surfaces differs by %.2f %%, %.2f %% are allowed\n", 100 * usual_mean, 100 * USUAL_MEAN);
    printf("all plain scenes together have %+.3f %% light, %.3f %% are allowed\n", 100 * usual_sum, 100 * USUAL_SUM);
    printf("%u scenes have mirrors, at least %u should\n", with_mirrors, FEWEST_MIRRORS);
    printf("%lu of %lu further probes are missing or too many, %lu are allowed\n", (unsigned long)all_off, (unsigned long)all_wanted, (unsigned long)all_wanted / 50);
    return good && usual_mean <= USUAL_MEAN && __builtin_fabs(usual_sum) <= USUAL_SUM && with_mirrors >= FEWEST_MIRRORS && all_off <= all_wanted / 50 ? 0 : 1;
}
"""


def main():
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    return compare(pathlib.Path(sys.argv[1]).resolve(), "light-frames", lambda text: KERNELS + callers(text) + MAIN, ("-fsanitize=address",))


if __name__ == "__main__":
    sys.exit(main())
