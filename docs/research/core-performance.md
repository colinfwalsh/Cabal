# Research: speed of the engine's core

Written on 2026-12-24 for commit `50cfacc` and Blood 0.0.19. The question: can an engine written in Blood compete with C++ engines on the CPU, and what must change here for that?

"Measured" means measured for this report: MacBook with M4 Max (10 fast cores in two groups of five, 4 efficiency cores), macOS 27.3, release builds, median of several runs, while other programs were running. The programs behind these numbers are not in the repository. Numbers in brackets point to section 8.

## 1. Recommendation

Yes, stay with Blood. In a contact solver loop over 100,000 elements, plain Blood is as fast as C with `-O3` and gives the same bits, with Blood's bounds checks left on. The engine is still about 21 times slower than Box3D in a scene of stacked boxes, and most of that comes from the algorithm and the data layout, because Box3D without vector instructions is still 13 times faster. So the order is: new physics algorithm first ([physics.md](physics.md)), then data layout, then threads, then vector instructions. Outside physics, first replace the world hash, which turns the whole world into JSON text in every `sim.step` and costs 3.4 ms with 5,000 entities. Add one small package that runs a tick's work on up to eight threads in fixed blocks, so that the number of threads never changes a result. Store components in pages of 64 entities that are copied only when they change, which makes undo, rollback and hashing cost as much as the change. Write a C kernel only for the contact solver, only if it still dominates after all that, and keep the Blood version beside it as the reference. The largest risk is not speed but Blood's age: it is "early pre-alpha" and promises no compatibility before 1.0 [1].

## 2. Options compared

### What Blood gives: measured

**One loop, one thread.** One contact point with friction, linear velocity only, 100,000 contacts, 8 sweeps. Nanoseconds per contact and sweep; ranges are the medians of three runs.

| Version | f32 | f64 | Bits |
| --- | --- | --- | --- |
| Blood, array of structs | 2.2–2.5 | 2.6–3.0 | reference |
| C `-O3`, array of structs | 2.2–2.7 | 2.5–3.2 | same |
| Blood, one array per field | 1.3–1.5 | not measured | same |
| C `-O3`, one array per field | 1.2–1.3 | not measured | same |
| Blood, `simd<f32, 8>` | **1.05–1.2** | – | same |
| C `-O3`, multiply and add fused into one instruction | 0.9–1.1 | 1.8–2.2 | **different** |

Only fusing makes C faster, and fusing is what the engine gives up for equal bits. Blood switches it off itself [2]. I also ran the f32 loops (plain and `simd`), the plain f64 loop and the colored solver below on Linux arm64 and Linux x86-64: same bits. The x86-64 run was emulated by Rosetta and used one thread.

**Threads.** Blood has a work-stealing pool, `PoolTasks` [3], which the HTTP server already uses. The loop above, with all 8 sweeps in one parallel region, went 7 times faster on 10 threads. The efficiency cores added nothing.

| Cost of | 2 threads | 4–5 | 8 | 10 |
| --- | --- | --- | --- | --- |
| starting and ending one parallel region | 0.4–0.6 µs | 1.1–1.7 µs | 8–9 µs | 10–11 µs (worst run 22) |
| one wait at `std.sync.Barrier` | 2.6 µs | 5.2 µs | 11 µs | 16 µs |
| one wait at a spinning gate, written in safe Blood | 0.08 µs | 0.15–0.33 µs | 0.5 µs (0.9 on a busy machine) | 0.7–0.8 µs (2.5 busy) |

From the sixth thread on, the second group of cores takes part and a region costs five times as much. A solver step has a hundred or more short stages (colors × sweeps), so it must run in **one** region with spinning gates between stages.

**Threads that write to scattered bodies.** This answers the question in `physics.md`: *can threads in Blood write to different elements of one array?* Yes, in two ways. 32,768 bodies, 95,232 contacts, 6 colors, linear and angular velocity, blocks of 8 contacts; nanoseconds per contact and sweep.

| Version | 1 thread | 2 | 4 | 6 | 8 | 8, machine busy |
| --- | --- | --- | --- | --- | --- | --- |
| Safe Blood, bodies in relaxed atomics | 8.9 | 4.5 | 2.3 | 1.6 | 1.2 | 1.8–3.3 (best 1.3–1.4) |
| Blood `simd`, ordinary array, one thread only | 5.5 | – | – | – | – | – |
| C kernel called from Blood's threads | 4.1 | 2.1 | 1.1 | 0.8 | 0.6 | 1.0–1.6 (best 0.6) |

All versions and all thread counts gave the same bits. Safe Blood scales as well as C (about 7 times on 8 threads) but starts 2.2 times slower. Atomics cost about 1.6 of that. The rest is most likely a missing operation: Blood's `std.simd` can't reorder the lanes of a float vector [4], so bodies are packed into vectors number by number. Ten threads were worse than eight in both versions.

**Data layout.** Moving 100,000 bodies one step, f64, one thread, nanoseconds per body: hot fields inside a 384-byte struct 4.4–5.0 (19 in a disturbed run); a separate 104-byte struct 2.4–2.5; one array per field 2.6–2.7, or 1.3–1.5 in f32; copy out of a hash map and back 14–16. So keeping rarely used fields apart brings 1.8 times, f32 another 1.8. One array per field brings nothing by itself when a loop uses every field anyway.

### What the engine does today

| Part | Finding |
| --- | --- |
| Physics step, 1,000 / 2,000 / 5,000 boxes in stacks, all awake | 5.7–6.0 / 11.5–12.0 / 29–31 ms (measured with an unchanged copy of `cabal_physics`) |
| Same scene in Box3D, one thread | 0.26–0.28 / 0.53–0.56 / 1.35–1.42 ms: **21 times faster**. Without vector instructions 13 times. Also without contact recycling 9–10 times |
| Where a step goes (1,000 boxes) | Solver about two thirds: 5.7 ms with 4 substeps × 4 iterations, 2.0 ms with none. One substep instead of four: 1.4 ms, because `advance` (`pkg/cabal_physics/src/world.blood:800`) rebuilds the grid and all contacts in every substep |
| Hottest loop | `solve_contacts` (`solver.blood:272`), 44 % of samples: f64, one contact at a time, about 31 ns per contact point and sweep (my calculation), against 4–9 ns in the table above |
| Memory | about 375 allocations and 13 MB per step with 1,000 boxes, 95 MB with 5,000. No buffer survives a step. A body is one struct of nearly 400 bytes (estimate) |
| Entities | 13 hash maps, one per component. Access costs 13–21 ns, which is not a bottleneck yet. World transforms are never cached, and each request allocates a list (`cabal_core/src/world.blood:531`, `:555`) |
| Copying between world and physics | `push_ecs_changes` (`physics_sync.blood:213`) visits every entity in every tick. Not measured |
| **World hash** | `snapshot_hash` (`snapshot.blood:418`) writes the world as JSON text and hashes that: 0.67 ms for 1,000 entities, **3.4 ms for 5,000, 14.2 ms for 20,000**. `sim.step` calls it once per call (`game_loop.blood:492`), a recording once per step |
| Undo | `capture_state` clones everything. The entity part alone: 0.55 ms and 5.9 MB for 5,000 entities, 2.2 ms and 24 MB for 20,000 |

The comparison with Box3D isn't perfectly fair: it calculates in f32, runs 8 sweeps with a warm start where we run 16 and a position pass, its ground is a box, and I compared speed only, not how well stacks stand. It is one scene. Box3D gave equal bits for 1 to 10 threads, with and without vector instructions.

### Techniques

| Technique | What it gives | Cost | Needs | Maturity | Fit |
| --- | --- | --- | --- | --- | --- |
| **Fork and join per system, inside a tick** | 5–7 times on 8 cores for heavy systems | 1–10 µs per region | blocks of fixed size | shipped in games (Jolt in Horizon Forbidden West [5]) | **Good.** Easiest to keep deterministic |
| Fibers and a graph of jobs | whole frame parallel: 132 → 15.5 ms per frame on PS4 with overlapping frames (developer's own number [6]) | 160 stacks; hard to debug | switching stacks; Blood's native pool uses plain threads | shipped in games | Poor. Take the overlapping of frames, not the fibers |
| Scheduler that runs systems side by side when their data doesn't conflict | parallel game code without locks | overhead per system | declared access per system | shipped in engines (Bevy [7], Unity [8]) | Later. Rules run in a fixed order that agents rely on |
| Archetype storage (Unity 16 KiB chunks [9], Mass [10], Flecs [11]) | 1.7–1.9 times faster walks from 10,000 entities, no gain at 1,000 (paper [12]) | creating an entity 6.6 times slower (same paper); moves on every added component | queries fixed in advance | shipped in games | Poor: agents add and remove components and address one entity by name |
| Sparse sets (EnTT [13]) | cheap adding and removing, dense walks | order of the dense array depends on history | sorting for a fixed order | shipped in games (Minecraft, says EnTT) | Fair |
| **Pages of 64 slots per component, copied when changed** | walks in entity order without sorting; undo, rollback and hash cost only the change | up to 63 unused slots per page | reference counts | known parts; I found no engine that documents exactly this | **Good.** Same idea as the bricks in [voxels-and-destruction.md](voxels-and-destruction.md) |
| **Graph coloring with wide blocks** (Box2D v3, Box3D, Rapier) | one large island on many cores; Box2D: 0.90 ms AVX2 against 1.91 scalar, 5,050 bodies, 4 threads (author, Ryzen 7950X [14]) | colors as saved state | fixed order of contacts | used in games [15] | **Good** |
| Splitting large islands into groups (Jolt) | 4.9 times on 8 Xeon cores, 3,680 ragdoll bodies (author [16]) | parallel part ends with leftovers | – | shipped in games [5] | Fair. Coloring suits one collapsing wall better |
| **Memory that lives for one step** (`std.mem.Arena` [17]) | no allocations in a tick | highest use stays reserved | – | shipped in games [6] | **Good** |
| C kernel behind FFI | 1.4–2.2 times in the solver loop (measured) | second language, second set of bits to prove, none of Blood's checks | `#pragma STDC FP_CONTRACT OFF`, no `libm` | shipped in engines | Only as a last step |
| Metal kernel for simulation state | many cores | reading results back; bits may differ between GPUs | – | see `physics.md` | **No** |
| Compiler that forces equal floats (Unity Burst, `Deterministic`) | same bits on 64-bit machines [18] | slower code | – | shipped in an engine | Blood has this property already |
| **Packed files, blocks unpacked on all cores** | 1.1–2.5 GB/s per thread, 8–18 GB/s on 8 threads (measured with Blood's own zstd, data in memory) | build step for packs | `pread`, zstd, both in Blood | shipped in games (Horizon Zero Dawn [19]) | **Good** |
| Metal IO [20], DirectStorage [21] | files straight into GPU memory; several GB/s at little CPU cost (vendors' claims) | one path per system | Objective-C; Windows only for DirectStorage | shipped in systems | Later, inside the GPU driver |

Blood's zstd is not slower than the C library: 2.4 against 2.0 GB/s on source text, 1.1 against 0.9 GB/s on an invented terrain mesh (measured, one thread, 256 KiB blocks, simplest call of libzstd 1.6.0).

### How others keep threads from changing results

Box2D v3 and Box3D [22, 23]:
- Order is a hidden input. If threads append to a list, the list depends on timing. So each thread marks bits in its own set, the sets are combined with OR, and one thread walks the result in order.
- No fused multiply-add, no fast math, own `sin` and `cos`. The author sees "no noticeable performance impact".
- Contacts of one color share no moving body. Within a color the order can't matter; between colors it is fixed.

Jolt [24] is deterministic if calls come in the same order. Its switch for equal bits across platforms costs "approximately 8 %" (author), avoids the standard library's `sort` and `hash`, and is checked with every build on 14 combinations of system, compiler and processor. Rapier [25] says since 0.35 beta (August 2026) that its threaded solver is "bitwise identical for any thread-pool size" at no measurable cost (author).

Box2D and Box3D warn that rewinding to an old state isn't covered [22, 23], because internal state and order get out of step. Jolt does save and restore its state for rollback [24]. Our undo needs that too, so caches must be state here.

## 3. Design for this engine

### A. `cabal_crew`: one package for threads

New package at the bottom layer, beside `cabal_core`. About 300 lines (estimate). It knows nothing about games.

```
crew.run(width, plan)        one parallel region, from a fixed list of stages
Stage { kind, blocks }       kind is an enum: Blood can't store closures, so a system
                             matches on it and calls the right function
SpinGate                     spins about 1 µs, then yields
```

- **Blocks, not threads, divide the work.** The size of a block is a constant (say 64 bodies or 8 contacts). A block writes only its own output. Sums are formed per block and added in block order. So neither the number nor the timing of threads can reach a result.
- **Home first.** Each thread takes the blocks it had last time and then helps others. At 8 threads this took 0.6 instead of 1.1 ns in the C kernel, probably because bodies stay in the same core's cache.
- **The gate counts finished blocks, not threads,** as Box3D does [26]. If the system pauses a thread that holds no block, nobody waits for it.
- **Width by load:** one thread below about 100 µs of work, up to 5 (one group of cores) for medium loads, 8 at most. These thresholds are my estimates. Box3D's author also advises staying on fast cores that share a cache [27]. In my runs 10,000 boxes went from 3.0 to 0.75–0.8 ms on 8 threads, while 1,000 boxes gained nothing.
- **WebAssembly** runs the same code with width 1, because Blood is single-threaded there.
- **Loading** has its own threads with lower priority. A frame never waits for a file. Guerrilla separates the two in the same way [19].

*Touches simulation state:* yes, it runs the code that writes it. *Deterministic because:* fixed blocks, separate outputs, fixed order of merging.

### B. Physics data

The solver, contacts and trees are in `physics.md`. From my measurements I add:

- Split `BodyState` (`pkg/cabal_physics/src/types.blood:226`): velocities, rotation and mass in small f32 blocks for the solver; positions in f64; names, materials and settings elsewhere. Jolt's author measured 5–10 % for f64 positions alone, but "more than 2x slower" for f64 everywhere [24].
- Buffers belong to `PhysicsWorld` and are cleared, not freed (`Vec.clear` keeps its memory), or come from `std.mem.Arena`. Buffers that never influence a result are not state and stay out of `capture_state`.
- **First version in safe Blood with atomics.** Estimate for `physics.md`'s target of 28,000 pairs: 4 points × 8 sweeps ≈ 0.9 million contact solves, so about 1.1 ms on 8 threads in safe Blood and 0.55 ms with a C kernel. My loop is simpler than a real solver, so expect more. Both fit in the 4 ms budget.

*Touches simulation state:* yes. f32 and the new order change all results once: `check_determinism.py --write` and a changelog entry.

### C. Components in pages

Replace the 13 maps in `cabal_core/src/world.blood` behind the present getters and setters, so that callers don't change.

```
Column<T>  { pages: Vec<PageRef> }         page number = entity index / 64
Page<T>    { used: u64, items: [T; 64], hash: Option<[u8; 32]>, shared: count }
```

- An entity already has an `index` and a `generation`, so the page and the slot follow from its id. Walking the pages is walking in entity order, without the sort in `list_entities`.
- **Changing a shared page copies it first.** `capture_state` copies page numbers and raises counts. For 100,000 entities (`MAX_ENTITIES`) that is about 1,600 pages × 13 components × 8 bytes ≈ 160 KB (calculated), instead of over 100 MB (projected from 24 MB at 20,000).
- **Hash:** each page caches the BLAKE3 hash of its binary content, and the world hash covers the page hashes in order. Only changed pages are hashed again. An empty page must hash like a missing one, or the hash would depend on history. Floats go in as bits (infinite values and NaN are refused already), texts with their length.
- **World transforms** are cached per entity and marked stale when the entity or a parent changes. They are derived, so they are neither saved nor hashed.
- **Change lists:** a setter marks the slot. Physics sync, rendering (`render_extract.blood`) and networking read marks instead of comparing every entity. `rendering.md` needs the same list.

*Touches simulation state:* yes, its storage. *Deterministic because:* order comes from the entity index only. All stored world hashes change once. The hash gets a version name (`w2:…`), so that an old recording fails with a clear message instead of "different state".

### D. Hash and recording first, before the pages

The hash doesn't have to wait for C. Step 1 below writes the same fields as bytes instead of JSON into one reused buffer. I expect a third to a fifth of today's time (estimate, not measured). A cheap hash also lets a recording store the world and physics hash after every call, which the documents promise and the code doesn't do (end of section 6).

### E. Drawing beside the next tick

At the end of a tick, extraction writes one immutable **frame packet**: camera, changed instances, lights, brick numbers, particles. Rendering reads only the packet while the next tick runs. At Naughty Dog this overlap was the last step, from 25 to 15.5 ms per frame [6]. It costs one frame of delay, so `player.input` and screenshots for agents need a mode without overlap.

*Touches simulation state:* no. The packet is a copy, and nothing flows back.

### F. Loading and streaming

New files in `cabal_assets`, driver work in `cabal_metal` later. The model is Horizon Zero Dawn's shipped format [19]:

- Few large pack files that stay open, with the directory in memory. Assets are ordered by dependency, in blocks of 256 KiB. Each block is one zstd frame. A patch is an additional pack that wins over older ones.
- Loose files during development, with the same loader interface. Agents never need to build a pack to test something.
- Blood offers `read_exact_at`, memory-mapped files and zstd [28]. Its `io_uring` module covers sockets only, so on Linux a few threads with `pread` do the reading.
- **Arrival is not an event in the simulation.** Collision shapes, navigation and scripts that a tick needs are loaded before that tick, or the tick waits. Only textures, meshes and sounds may arrive late. If a game wants to react to "loaded", the reaction goes through a recorded call with its tick number.

*Touches simulation state:* only through that recorded call, so disk speed can't change a result.

### G. When to leave Blood

Only when all of this is true: one loop takes over half of a tick after steps 3 to 5; the same loop in C is at least 1.5 times faster in the real engine; and the Blood version stays in the build, as the reference in tests and as the only version in the browser.

The kernel gets plain arrays and returns nothing else. It calls no `libm` function and switches fusing off in the source with `#pragma STDC FP_CONTRACT OFF`, because Blood's package file refuses the compiler flag. In Blood it is a `shareable extern service`. For state, don't use Metal: see `physics.md`.

### Limits

| Constant | Proposed value | Reason |
| --- | --- | --- |
| `MAX_CREW_THREADS` | 16 | 8 used by default; more brought nothing here |
| `MAX_PACK_BLOCK_BYTES` | 1 MiB unpacked | a damaged file can't ask for more memory |
| `MAX_PACK_ENTRIES` | 1,000,000 | directory in memory |
| `MAX_STEP_BUFFER_BYTES` | 512 MiB | a refused call instead of an ended process |
| `MAX_STATE_MARKS` | 256 | shared pages kept alive by transactions and rollback |

### Tests without a person

1. **Same hash for 1, 2, 3, 5 and 8 threads** after 600 ticks of every physics scene, on all three platforms in CI. Add a mode that shuffles the order of blocks with a seed: it finds a wrong dependency even on a machine with two cores.
2. **Allocation budgets.** `std.perf.heap_allocs()` counts exactly and without noise, so CI can check "at most 10 allocations in a settled tick of 1,000 bodies" on any machine.
3. **Speed as a ratio.** Run the fixed loop from my experiments next to each scene and compare the ratio with a stored one. A slow CI machine then doesn't raise a false alarm. Fail at +25 %.
4. **C against Blood:** both kernels, a million random blocks and special cases (zero mass, NaN, very large speeds), equal bits.
5. **Undo:** random calls, `capture_state`, more calls, `restore_state`: hash and next 60 ticks must equal those of a world that never took the detour. The page hash must equal a hash computed from scratch.
6. **Loading:** the same recording with artificial delays of 0, 5 and 500 ms per block must give the same hashes. Damaged packs must be refused without changing anything.

## 4. Build order

Sizes are relative. Every step leaves the engine working.

| Step | Size | Needs | Results change? | Done when |
| --- | --- | --- | --- | --- |
| **0. Counters:** time and allocations per system and tick, through the API (roadmap 4.4); tests 2 and 3 | S | – | no | the table "What the engine does today" can be printed by one command |
| **1. Binary world hash** | S | – | hash values only | 5,000 entities under 1.2 ms; recordings name the hash version |
| **2. Physics buffers that survive a step** | S | 0 | no: old hashes must match | at most 30 allocations per step with 1,000 awake boxes, same bits |
| **3. New collision and solver on one thread** (`physics.md`, steps 1 and 2) | L | 0 | yes | goals in `physics.md`: 1,000 boxes awake in 0.7 ms settled, 2 ms at first contact |
| **4. `cabal_crew`** with tests 1 and shuffled blocks | M | 0 | no | the loop of section 2 runs at least 5 times faster on 8 threads |
| **5. Physics on threads** (`physics.md`, step 5) | L | 3, 4 | no | same bits for all widths; 10,000 awake bodies in 4 ms on 8 threads |
| **6. Component pages,** page hashes, copied when changed | L | 1 | hash values only | `capture_state` of 20,000 entities under 0.1 ms, hash after 100 changes under 0.2 ms |
| **7. Cached world transforms and change lists** | M | 6 | no | a tick with 20,000 resting entities under 0.3 ms |
| **8. Frame packet, drawing beside the tick** | M | 7; `rendering.md` | no | picture equals the one without overlap, one frame later |
| **9. Packs and streaming** | L | 4; `rendering.md`, step 11 | no | test 6; a 1 GB scene starts without reading all of it |
| **10. C kernel for the contact solver** | M | 5 | no | only if the solver is still over half of a tick; test 4 |

Steps 0, 1, 2 and 4 don't wait for the new physics: start there. Step 3 brings by far the most. Voxel edits and rollback need step 6 or the same scheme in their own store. The times in the last column are goals I derived from the measurements, not measurements.

## 5. Bets

**1. Everything that is state lives in shared, unchanging blocks** (state). Components, contacts and voxels all use the same scheme.
- *For it:* undo, rollback, `sim.expect` with `rewind`, saving, hashing and late joining all become cheap at once. An agent could try twenty versions of a change from the same moment. I know of no large engine that offers that.
- *Could kill it:* scenes in which everything moves copy every transform page each tick; reference counts may cost more than expected in Blood.
- *Smallest experiment:* only `TransformComp` in pages, 20,000 entities, 1 %, 10 % and 100 % moving. Continue if 100 % stays under 1 ms per tick including the hash.

**2. No C at all** (state). Add lane reordering for float vectors and a safe "write to these separate indexes" to Blood itself. Blood is MIT-licensed.
- *For it:* the gap to C is only 1.4 times without atomics, and we know both causes. One language stays, with one set of bits and the same code in the browser.
- *Could kill it:* the project may not want the change, and our own fork of a pre-alpha compiler is a burden.
- *Smallest experiment:* the transpose with a new `shuffle` in a private build; solve the graph of section 2. Continue if it reaches 4.5 ns.

**3. Many worlds side by side** (state). Use the cores not for one large tick but for eight independent copies of a game, so that agents can test eight ideas or play a level eight times.
- *For it:* no gates, no shared bodies, so probably almost perfect scaling, and it helps exactly those who build games here. Page sharing (bet 1) makes the copies nearly free.
- *Could kill it:* memory bandwidth; global state in the runtime that I overlooked.
- *Smallest experiment:* eight processes of today's `cabal_cli` with the same recording against one: total ticks per second and equal hashes.

## 6. What not to do

- **Don't rewrite the engine or its physics in C++.** The language isn't the reason for the gap.
- **Don't add threads to today's solver.** With perfect scaling on 8 cores it would still be slower than Box3D on one, and the work is lost with the new algorithm.
- **Don't open a parallel region per color or sweep.** With 8 sweeps as 8 regions, the speedup stopped at 3.5 times.
- **Don't let threads append to a shared list,** and don't choose block sizes from the number of cores. Both let timing or hardware into the result.
- **Don't allow fused multiply-add or fast math** for 10–40 % more speed in such loops. The proof of equal bits is worth more.
- **Don't build on fibers.** Blood's native pool has none, and Naughty Dog reports trouble with system locks and thread-local data [6].
- **Don't switch to archetypes now.** The gain starts at 10,000 entities, and agents add and remove components often (my assumption; nobody has counted).
- **Don't use `f64` everywhere in the solver** or wait for wider vectors: Blood has no `f32x16` and no gather or scatter [4].
- **Don't occupy all 14 cores.** Spinning threads lose most when other programs want the cores: 8 threads took 1.8–3.3 ns instead of 1.2 on a busy machine.
- **Don't trust a benchmark from a busy machine** without its best run and spread beside the median.

### Statements in the repository to correct

- `docs/ARCHITECTURE.md:73` (recording) and `README.md:75` (`replay`) say there is a state hash after **every** call. The code stores one only after `sim.step` and `sim.expect` (`recording.blood:82`), and at the end. It is the world hash; the physics hash isn't stored.
- `AGENTS.md`, rule 4, and `ARCHITECTURE.md:59` say "no thread". When step 5 lands, the rule should read: *no result may depend on the number or timing of threads.*
- `docs/STATUS.md:42`: "1.4 ms settled" must mean that the boxes are asleep. Awake stacks stayed at 5.5–6 ms in my runs, so 5.2 ms isn't only the first contact.
- `docs/STATUS.md:44`: the 3.1 ms for one `sim.step` with 5,000 entities is probably nearly all world hash. The hash alone took 3.4 ms here (my inference; I didn't profile the call).
- `docs/STATUS.md:51`: "up to about 2,000 moving bodies" describes today's algorithm, not a limit of Blood.

## 7. Open questions

For a measurement:
1. Do several threads give the same bits on a real x86-64 processor? I tested x86-64 only under Rosetta and with one thread.
2. How large is the gap to Box3D in other scenes: a pile, ragdolls, a mesh as ground? And do our stacks stand as well?
3. What does `push_ecs_changes` cost with 20,000 entities, most of them resting?
4. How fast can this Mac's disk be read with `pread` at 256 KiB? I measured only unpacking from memory.
5. How well does zstd pack real game meshes and textures? My mesh was invented.
6. Do spinning threads disturb the GPU driver's threads or drain the battery noticeably?

For the owner:
1. Which hardware must the demo run on at full quality: this Mac only, or also a machine with four cores?
2. How many entities and awake bodies should the demo have? Above 10,000 awake bodies, step 10 becomes likely.
3. Is a small C kernel in the simulation acceptable, if Blood's version stays as the proof?
4. Do we pin a Blood version and upgrade rarely, or follow every release? How soon does Windows matter? Blood has no toolchain for it.
5. May old recordings become unreadable when the hash changes, as they may today with a new engine version?

## 8. Sources

All opened. The licence is given where code could be used.

1. [Blood 0.0.19, README](https://github.com/anomalyco/blood/blob/v0.0.19/README.md): "early pre-alpha", no compatibility before 1.0. MIT
2. [Blood, C backend](https://github.com/anomalyco/blood/blob/v0.0.19/compiler/emit/cc.blood), [LLVM backend](https://github.com/anomalyco/blood/blob/v0.0.19/compiler/emit/libllvm.blood), [math](https://github.com/anomalyco/blood/blob/v0.0.19/std/math.blood): fusing switched off, O3 with automatic vectorization
3. [Blood, tasks](https://github.com/anomalyco/blood/blob/v0.0.19/std/tasks.blood): the pool, `par_for_chunks_mut`, `parallel_for`, a deterministic handler for tests
4. [Blood, SIMD](https://github.com/anomalyco/blood/blob/v0.0.19/std/simd.blood): available widths; no float shuffle, gather or scatter
5. [Architecting Jolt Physics for Horizon Forbidden West](https://www.gdcvault.com/play/1027560/Architecting-Jolt-Physics-for-Horizon), GDC 2022, abstract: shipped, twice the simulation rate with less CPU time
6. [Parallelizing the Naughty Dog Engine](https://www.gdcvault.com/play/1022186/Parallelizing-the-Naughty-Dog-Engine), GDC 2015, [slides](https://media.gdcvault.com/gdc2015/presentations/Gyrling_Christian_Parallelizing_The_Naughty.pdf): fibers, overlapping frames, frame memory, frame times
7. Bevy: [threaded executor](https://docs.rs/bevy_ecs/latest/bevy_ecs/schedule/struct.MultiThreadedExecutor.html), [schedules](https://docs.rs/bevy_ecs/latest/bevy_ecs/schedule/index.html), [storage types](https://docs.rs/bevy_ecs/latest/bevy_ecs/component/enum.StorageType.html)
8. [Unity, job system](https://docs.unity3d.com/Manual/job-system-overview.html): work stealing, safety checks for shared data
9. [Unity Entities, archetypes](https://docs.unity3d.com/Packages/com.unity.entities@1.3/manual/concepts-archetypes.html): 16 KiB chunks; moving entities between archetypes is expensive
10. [Unreal, MassEntity](https://dev.epicgames.com/documentation/en-us/unreal-engine/overview-of-mass-entity-in-unreal-engine): archetypes in Unreal
11. [Flecs](https://github.com/SanderMertens/flecs): archetype storage in C
12. [Cox et al., CGVC 2025](https://eprints.staffs.ac.uk/9315/1/cgvc20251224.pdf): archetypes against sparse sets; frame 1.72 / 2.95 ms at 10,000 entities, 7.41 / 13.82 ms at 50,000
13. [EnTT](https://github.com/skypjack/entt): sparse sets. MIT
14. [Catto, SIMD matters](https://box2d.org/posts/2024/08/simd-matters/): graph coloring and measured vector widths
15. [Catto, Announcing Box3D](https://box2d.org/posts/2026/06/announcing-box3d/), June 2026: games that use it; "I still consider Box3D to be alpha software"
16. [Jolt, multicore scaling](https://jrouwe.nl/jolt/JoltPhysicsMulticoreScaling.pdf): 4.9 times on 8 threads; 27 % slower when spread over several core groups
17. [Blood, memory](https://github.com/anomalyco/blood/blob/v0.0.19/std/mem.blood): arenas
18. [Unity Burst](https://docs.unity3d.com/Packages/com.unity.burst@1.8/manual/compilation-burstcompile.html), [FloatMode](https://docs.unity3d.com/Packages/com.unity.burst@1.8/api/Unity.Burst.FloatMode.html): the `Deterministic` mode
19. Guerrilla, [Streaming the World of Horizon Zero Dawn](https://www.guerrilla-games.com/read/Streaming-the-World-of-Horizon-Zero-Dawn), [slides](https://d3d3g8mu99pzk9.cloudfront.net/AstridHuntjens/Streaming%20the%20world%20of%20Horizon%20Zero%20Dawn.pdf): pack format, 256 KiB blocks, dependency list, separate jobs for loading
20. Apple, [Metal 3 fast resource loading](https://developer.apple.com/videos/play/wwdc2022/10104/), [documentation](https://developer.apple.com/documentation/metal/resource-loading): loading queues (vendor's claim, no numbers)
21. [DirectStorage](https://github.com/microsoft/DirectStorage): small reads at several GB/s (vendor's claim). Samples under MIT
22. [Catto, Determinism](https://box2d.org/posts/2024/08/determinism/): order as a hidden input, bit sets per thread, no fusing, no rollback
23. [Box3D](https://github.com/erincatto/box3d), [FAQ](https://github.com/erincatto/box3d/blob/main/docs/faq.md): limits of its determinism. MIT; I measured commit 804557e
24. [Jolt, architecture](https://github.com/jrouwe/JoltPhysics/blob/master/Docs/Architecture.md): determinism, cost of f64, splitting of islands. MIT
25. [Rapier, changelog](https://github.com/dimforge/rapier/blob/master/CHANGELOG.md): 0.35.0-beta.0, equal bits with threads. Apache-2.0
26. [Box3D, solver.c](https://github.com/erincatto/box3d/blob/main/src/solver.c): stages, spinning, counting finished blocks
27. [Box3D, types.h](https://github.com/erincatto/box3d/blob/main/include/box3d/types.h): advice on cores and caches
28. [Blood 0.0.19, source tree](https://github.com/anomalyco/blood/tree/v0.0.19): `std/sys` (files, `io_uring`), `std/compress/zstd`
