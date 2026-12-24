# Architecture

Cabal is a library of engine packages with one door: 138 described methods over JSON-RPC, and a smaller set of tools over MCP. The command line, the test runner, the editor and the demo games go through the same runtime. For what works and what is missing, see [STATUS.md](STATUS.md).

## The layers

```
apps      cabal_cli            cabal_studio   cabal_demo_{mac,web}   cabal_cowboy_{mac,web}
             │                       │               │                      │
host      cabal_host ── cabal_web    │          cabal_arena            cabal_cowboy
             │  files, tests, MCP    │               │                      │
runtime   cabal_runtime ─────────────┴───────────────┴──────────────────────┘
             │  methods, checks, transactions, game rules, the tick, recordings
systems   core  crew  physics  render  media  ai  vfx  net  assets  loom
             │
data      voxel  (render draws it)
             │
Blood     std  math  gpu  shader  materials  graph  noise  timeline  motion  audio  lz4  jsonrpc  http
```

- **System packages don't know each other.** `cabal_physics` has never heard of entities and `cabal_render` has never heard of physics. `cabal_runtime` translates between them, for example in `physics_sync.blood` and `render_extract.blood`.
- **The benchmark stands beside the engine.** `cabal_bench` measures `cabal_physics` and `cabal_render` with the scenes in `cabal_physics_scenes` and `cabal_render_scenes`. Some packages also use the scenes in their tests, and nothing that ships depends on them. The clock is in the app, because no simulation package may have one.
- **`cabal_voxel` is a library below them,** like Blood's `math`: data and algorithms that physics, rendering and navigation may read. It knows none of them. So far only `cabal_render` uses it.
- **Only the host touches the outside world.** Nothing below `cabal_host` opens files or sockets while a game runs. Package manifests grant rights one by one, and the runtime has none but the file access that Blood's `audio` library asks for. That keeps the engine testable and replayable.

## What happens to a request

`dispatch_rpc_line` in `rpc_dispatch.blood` is the only way in. For each call:

1. **Parse** JSON-RPC, alone or as a batch.
2. **Check the parameters** against the method's description (`api_schema.blood`). Unknown names, wrong types, numbers out of range and missing values are refused with the path, the reason and the nearest valid name. `engine.describe` prints the same descriptions, so documentation and checks can't drift apart.
3. **Ask permission** (`write_gate.blood`). Every method declares what it writes: nothing, an entity, a subsystem or the coordination state. Someone else's transaction or lease refuses the write.
4. **Run** the method.
5. **Record** it, if a recording is on and it succeeded.

**A refused call changes nothing**, not even an id counter. The fuzzer checks this by comparing state hashes and by replaying sessions that contain refused calls.

### Add a method

1. Describe it in `api_methods.blood` or `api_methods_services.blood`: name, summary, parameters, what it writes.
2. Handle it in the matching `rpc_*.blood` file.
3. If it adds engine state, add the state to `capture_state`, `restore_state` and the scene file, or undo and saving will lose it.
4. Test it with the helpers in `rpc_test_tools.blood`, including one refused call.

## Time

The simulation moves in ticks of 1/60 s and never reads a clock. `run_tick` in `game_loop.blood` always does the same things in the same order:

1. Leases that have run out are given up.
2. Clips, springs and animators write their properties.
3. Rules for start, tick, every and input run, then behavior trees, then the crowd.
4. Physics steps, in 4 substeps by default. The results are written back to the entities.
5. Rules for touches run.
6. Particles move.
7. Rules for topics run, and with them whatever was raised during the tick.

A game is data: entities with components, plus rules of the form *on this trigger, when these checks hold, do these actions*. `engine.describe` lists the triggers, checks and actions. Games that need code can use the packages from Blood, as `cabal_arena` does.

## Determinism

The same calls give the same bits on every supported machine. This rests on a few rules:

- No clock, no thread and no unseeded random number reaches the simulation.
- Everything is visited in a fixed order: entity order, or insertion order.
- Arithmetic is IEEE 754 double precision. Blood doesn't fuse or reorder it, and its `sin`, `pow` and the like are its own code and not the system's.

`scripts/check_determinism.py` plays one session through every subsystem and compares 219 answers with stored ones. CI runs it on macOS arm64, Linux arm64 and Linux x86-64.

The voxel package isn't part of that session. Its tests compare the hashes of 200 edits, the loose parts and 200 rays with stored values, and CI runs them on the same three platforms.

Two limits. A saved game doesn't contain the solver's caches, so a loaded game is deterministic in itself but may drift from the session it was saved from. And a new engine version may change results, which is why recordings carry the engine version.

### Judging pictures

A renderer can be built without a person looking at it, because `cabal_render` holds a judge:

- **The path tracer** (`path_tracer.blood`) takes the same `SoftScene` as the software renderer and computes the light by the laws of optics: every bounce, the sky through every hole, mirrored objects. It returns light before tone mapping, with direct light, bounced light and reflections apart. Random numbers depend only on the pixel, the path and the bounce, so a picture repeats to the last bit. `path_tests.blood` holds it to formulas.
- **`compare_light`** (`light_judge.blood`) compares light: brightness, and the error in tiles of 16 × 16 pixels, where noise averages out.
- **`flip`** (`flip.blood`) compares finished pictures the way an eye flipping between them would.

`cabal_render` itself starts no thread, because it also builds for browsers. `cabal_reference` runs the path tracer on several cores with the same result. `soft_light_layers` gives the software renderer's light in the same three parts, and `SoftDrawing` its stages one by one for timing. A new renderer gets a row in the same tables when `cabal_bench` learns to call it.

### Several cores

`cabal_crew` is the package through which a tick will use several CPU cores. **The simulation doesn't use it yet** and runs on one thread. Its first user is `cabal_reference`, which shares out the pixels of reference pictures. It exists so that the number and the timing of threads can never change a result.

A crew runs a list of stages. A stage is a number of blocks, a block is a fixed range of items, and the next stage starts when every block of this one is done. A physics solver has one stage per color of contacts and sweep, all in one parallel region, because starting a region costs more than passing from one stage to the next.

| Rule | Who sees to it |
| --- | --- |
| Blocks don't race | the compiler: a block can only change atomics and what is behind a lock |
| Every block runs exactly once, and stages run in order | the package |
| Two blocks of a stage don't use the same slot for their results | the package; it ends the process, with every number of threads |
| A block doesn't read or write shared words that another block of its stage writes | the caller, by coloring; tests look for mistakes with `Crew.shuffled` |
| Block sizes come from the work, never from the number of threads | the caller |

- **Sums** go into a `Slots`, one per block, and are added up in block order. `SharedWords` has no "add", because a sum of floats depends on the order.
- **A failing block** doesn't stop the others of its stage. The later stages don't run, and the error of the lowest block is reported. So a failure looks the same with every number of threads.
- **One thread** runs all blocks in order and starts no thread.
- **`Crew.shuffled`** runs the blocks of each stage in an order drawn from a seed. If a result changes with the seed, blocks depend on each other. It finds this even with one thread.

Its limits (`MAX_CREW_THREADS` and others in `cabal_crew.blood`) aren't in `engine.describe`, because no call reaches them.

## Undo, save, record

| | Covers | Used for |
| --- | --- | --- |
| Transaction (`tx.*`) | the whole engine state, in memory | trying things; `sim.expect` with `rewind` |
| Rewind (`sim.keep_states`, `sim.rewind`) | the whole engine state at every nth tick of the last 900, up to 256 MB | going back and playing on from there |
| Scene (`scene.save`) | entities, rules, clips, trees, emitters, navigation, terrain | `*.game.json` files |
| Recording (`sim.start_recording`) | a start state and every accepted call, with the hashes of the world and of physics after each `sim.step`, `sim.expect` and `sim.rewind` | bug reports, regression tests |

Agents and leases aren't rolled back with a transaction or a rewind: they describe who is working, not the game. Events are: their numbers are used again, so an agent that follows `sim.events` goes on from the `last_event_seq` in the answer.

The rules for stored states (`rewind.blood`):

- They belong to the session. No saved game contains them, and loading, clearing or recording a game starts anew with its first state.
- Going back drops nothing. Stored states of later ticks go when the game steps on.
- `sim.rewind` is refused while a transaction is open, because undoing it would need the future back, and while another agent holds a lease, because it changes everything.
- Undoing a transaction or a batch also puts the stored states back. Those it would need are held until it ends, which can take another 256 MB each; `sim.list_states` shows them as `undo_bytes`.
- A recording holds `sim.keep_states` and `sim.rewind` like any other call, so playback goes back too. It uses its own stored states and leaves those of the session alone.

## Several agents

`cabal serve --http` and `cabal mcp --http` keep one engine for all clients. Calls run one after another, in the order they arrive. Two mechanisms keep agents apart:

- **Leases** on a region, a subtree or a subsystem. See [LOOM_PROTOCOL.md](LOOM_PROTOCOL.md).
- **Transactions.** While a named agent has one open, others can read but not write. An unnamed transaction keeps nobody out.

The server listens on the loopback address only and wants a token on every request but `/health`. It refuses requests from web pages of other origins. [SECURITY.md](../SECURITY.md) has the details.

## Rendering

`render.screenshot` uses a software renderer (`soft_render.blood`): tiles, a depth buffer, metal/roughness shading with light from the sky, shadow maps, directional, point and spot lights, tone mapping and bloom. It is meant for agents and tests, not for playing: a 320 × 240 picture of 100 objects takes about 11 ms.

The frame graph and the shaders for a GPU renderer exist and are checked against a simulated GPU. `cabal_metal` draws the same scenes with the GPU of a Mac. Only `cabal screenshot --gpu-experimental` uses it so far; see [the spec](specs/gpu-renderer.md). The demo games bring their own drawing.

## Voxels

`cabal_voxel` holds destructible worlds, and `cabal_render` can draw them. No method reaches it yet, and it isn't part of the engine's state, of scenes or of recordings.

| | |
| --- | --- |
| Volume | a box of chunks with voxels of 5, 10 or 20 cm. A world has up to 4,096 |
| Chunk, brick | 32³ and 8³ voxels, one byte of material each. A brick or chunk of one material takes no storage of its own |
| Material | up to 255, with density, hardness, strengths and fragment size. `common_materials` has nine of them, from brick to bedrock, with sources |
| Edits | `fill`, `carve`, `paint`, `set_fixed` with a box, sphere, cylinder or capsule; `stamp`; `explode` |
| Breaking | `shatter`: an explosion that throws lumps; `split_loose`: loose parts become volumes; `load_step`: what is overloaded cracks and falls |
| Questions | material at a point, filled voxels in a box, rays, counts, a slice as text, loose parts with mass, centre and inertia, the most loaded joints of a structure |

**Numbers.** Metres are rounded once to 1/1024 of a voxel. After that there are only integers in a fixed order. An edit is planned in full before the first write, so a refused one changes nothing.

**Undo.** `mark` remembers the world, `rewind` returns to it, `release` frees it. There is no journal of changes. Bricks, chunks and pages of chunks are shared between versions, counted, and copied when they change. A journal can only go back along one line, last mark first, and the engine needs more than that:

- A transaction, `sim.expect` with `rewind` and the ring of checkpoints for rollback hold states at the same time. Rollback drops the oldest first and may return to a tick before the transaction began.
- `load_game` replaces the whole world between capturing and restoring. `tx.diff` reads the old state beside the new one.
- Trying several moves from one moment needs branches.

A copy of an engine state doesn't tell anyone when it goes away. Whoever puts voxels into `capture_state` has to call `release` where states are dropped: on commit, after a batch, and in the rollback ring.

**Hash.** `world_hash` has 128 bits, names its version (`vox1:`) and covers volumes, voxel sizes, materials, voxels, damage, fixed marks and the wear of joints. Every edit brings it up to date. `fresh_hash` computes it from nothing, for tests.

**Explosions.** The strength falls with the distance and with the material in between. That shield is found along lines from the centre to the corners of the bricks and interpolated inside a brick. It can begin up to a brick too early, so a thin wall in the middle of a brick weakens the blast on its own front a little. What withstands is damaged and breaks more easily next time.

**Loose parts.** Voxels hang together through their faces. Parts are found per brick, joined per chunk, and both are kept until the chunk changes. `loose_parts_near` starts at the chunks of an edit and stops at the ground or at fixed voxels, so its cost follows the edit and the way to the ground. `split_loose` makes a volume of each part and says where it lies in the old one. Bricks that belong to one part alone are shared, not copied. Parts below `min_voxels` are removed and only reported as fragments, with material, place and size, for somebody else to draw. The same happens to what comes after the largest `max_pieces`. Nothing makes bodies of the new volumes yet.

**Fracture.** `shatter` divides the shell around an explosion into cells around points that come from a seed. The material gives their size and stretch: brick breaks into small lumps, timber into long splinters, concrete into large chunks. Neighbouring cells touch without a gap. At most 64 become volumes, the largest first; the others are fragments.

**Load.** A brick, or each part of one that hangs together, is a piece. Two pieces that touch have a joint, which carries a force and two moments up to the strength of the weaker material. `load_report` lists the most loaded joints with place, material, kind of load and thousandths of the limit. `load_step`, called once per tick, wears what is above its limit, cracks what is worn through, and splits off what then hangs on nothing. So a collapse takes seconds and starts where the load is highest. A structure at rest costs nothing until it changes.

- The weight first goes to the ground on the shortest ways. Then forces that go round are added until the sum of (load / limit)² over all joints is small, with 12 to 128 steps of conjugate gradients in integers. Slender columns and arms come out within 3 % of the formula, and a beam between two pillars within 11 % of the one for a beam that is held at both ends and yields.
- Nothing is carried over from the last tick, because two worlds with the same hash have to break the same way. Wear is state: it is hashed, marked and rewound.
- What it can't do: there are no sideways forces such as wind, falling volumes don't hit what stands, and cracks follow the grid of bricks. Tall crooked towers may be judged too strictly.
- The ground, soil and bedrock, carries but isn't part of the structure.

**Drawing.** `VoxelGeometry` is a copy for renderers that follows a world: `update` looks only at the chunks that changed. It holds two forms of the same voxels, and tests compare them pixel by pixel:

- **Rectangles** for the software renderer. Neighbouring faces of one material are merged, 8 bytes for each rectangle. A long edge may meet the corner of a smaller rectangle in its middle. Triangles leave gaps there. `fill_face` in `soft_voxel.blood` calculates each edge from the two planes that meet in it, so both sides decide every pixel the same way.
- **Bits,** one for each voxel, for rays: shadows, light and the path tracer. They need no triangles.

A `SoftVolume` places a volume anywhere, at any angle. The looks of the materials belong to the scene, not to `cabal_voxel`.

`apps/cabal_voxel_bench` measures all this in a house and a mill, and draws holes and a collapse as text with `pictures`.

## Limits

Every size that a caller controls has a limit, listed under `limits` in `engine.describe`. Those of the voxel package are its `MAX_VOXEL_` constants, and will be listed when methods use them. Going past one returns `limit_exceeded` and doesn't crash. In Blood an integer overflow or a bad index ends the program, so inputs are checked at the door and the fuzzer looks for what slipped through.
