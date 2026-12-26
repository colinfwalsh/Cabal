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

In the end the light that arrives at pixels must be the software's, within the limits of `check_probe_shader.py`, and the
same bits whatever the order of the threads.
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
struct Binding { uint slot, buffer, from; };
struct Pass { std::string main; uint threads; std::vector<Binding> uses; };
struct Memory { uint bytes; std::vector<float4> before; uint words; };

/// The slots of the light's tables, and how many a kernel can have.
constant uint SIZES = 10, AIR = 19, PLAN = 20, SLOTS = 31;
/// How far the light of plain surfaces may be from the software's, on average over the scenes.
constant double USUAL_MEAN = 0.0025;

/// The kernel that runs, for the case that it reads or writes beside a buffer.
static const char* at_work = "";
extern "C" void __asan_set_death_callback(void (*)());

static int run(int count, char** args) {
    __asan_set_death_callback([] { printf("'%s' goes beside a buffer\n", at_work); fflush(stdout); });
    Words w(args[1]);
    bool good = true;
    uint scene = 0;
    ulong all_pixels = 0, all_wanted = 0, all_off = 0;
    // One round of light too few changes each scene a little.
    double plain_means = 0, plain_scenes = 0;
    printf("     scene  passes  buffers     bytes    threads | further    off | pixels  other   mean     sum\n");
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
        const std::vector<float4> its_extras = w.table(), its_pixels = w.table();
        const LitPixel* pixels = (const LitPixel*)its_pixels.data();
        const uint of_pixels = uint(its_pixels.size() * sizeof(float4) / sizeof(LitPixel));

        std::vector<uint> bits[3];
        double all = 0, off = 0, more = 0;
        uint other = 0, extras_wanted = 0, extras_off = 0;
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
            }
            if (sizes == nullptr || air == nullptr || plan == nullptr || found == nullptr || packed == nullptr || extras == nullptr) { printf("a table of light is missing\n"); return 1; }
            at_work = "pixels";
            bits[order_of_threads].assign((uint*)packed, (uint*)packed + packed_words);
            if (order_of_threads == 0) {
                for (uint n = 0; n < plan->tiles * EXTRAS_OF_TILE; n++) {
                    const bool its = ((const uint*)its_extras.data())[n % plan->tiles * EXTRAS_OF_TILE + n / plan->tiles] != NO_PROBE;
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
                : !(mean <= (is_plain ? 0.012 : 0.05)) || !(__builtin_fabs(sum) <= (is_plain ? 0.003 : 0.03)) ? "other light arrives" : "";
        }
        printf("%s  %6u  %6zu  %7zu  %8lu  %9lu | %7u %6u | %6u %6u %6.2f %% %+6.2f %%  %s\n", bad[0] == 0 ? "ok " : "BAD", scene, passes.size(), memory.size(), (unsigned long)bytes,
               (unsigned long)threads, extras_wanted, extras_off, of_pixels, other, 100 * mean, 100 * sum, bad);
        good = good && bad[0] == 0;
        all_pixels += of_pixels;
        all_wanted += extras_wanted;
        all_off += extras_off;
        plain_scenes += is_plain && of_pixels > 0;
        plain_means += is_plain ? mean : 0;
        scene++;
    }
    if (w.at != w.all.size() || all_pixels == 0) {
        printf("the numbers don't end where they should\n");
        return 1;
    }
    const double usual_mean = plain_means / max(plain_scenes, 1.0);
    printf("a scene with plain surfaces differs by %.2f %%, %.2f %% are allowed\n", 100 * usual_mean, 100 * USUAL_MEAN);
    printf("%lu of %lu further probes are missing or too many, %lu are allowed\n", (unsigned long)all_off, (unsigned long)all_wanted, (unsigned long)all_wanted / 50);
    return good && usual_mean <= USUAL_MEAN && all_off <= all_wanted / 50 ? 0 : 1;
}
"""


def main():
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    return compare(pathlib.Path(sys.argv[1]).resolve(), "light-frames", lambda text: KERNELS + callers(text) + MAIN, ("-fsanitize=address",))


if __name__ == "__main__":
    sys.exit(main())
