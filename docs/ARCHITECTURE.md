# Architecture

Cabal is a library of engine packages with one door: 195 described methods over JSON-RPC, and a smaller set of tools over MCP. The command line, the test runner, the editor and the demo games go through the same runtime. For what works and what is missing, see [STATUS.md](STATUS.md).

## The layers

```
apps      cabal_cli            cabal_studio   cabal_demo_{mac,web}   cabal_cowboy_{mac,web}
             │                       │               │                      │
host      cabal_host ── cabal_web    │          cabal_arena            cabal_cowboy
             │  files, tests, MCP    │               │                      │
runtime   cabal_runtime ─────────────┴───────────────┴──────────────────────┘
             │  methods, checks, transactions, game rules, the tick, recordings
systems   core  crew  physics  render  sound  media  ai  vfx  net  assets  loom
             │
data      voxel  (render draws it, physics collides with it)   ui  (render draws it)
             │
Blood     std  math  shader  materials  graph  noise  timeline  motion  audio  lz4  jsonrpc  http
```

- **System packages don't know each other.** `cabal_physics` has never heard of entities and `cabal_render` has never heard of physics. `cabal_runtime` translates between them, for example in `physics_sync.blood` and `render_extract.blood`.
- **The benchmark stands beside the engine.** `cabal_bench` measures `cabal_physics` and `cabal_render` with the scenes in `cabal_physics_scenes` and `cabal_render_scenes`. Some packages also use the scenes in their tests, and nothing that ships depends on them. The clock is in the app, because no simulation package may have one.
- **`cabal_voxel` is a library below them,** like Blood's `math`: data and algorithms that physics, rendering and navigation may read. It knows none of them. `cabal_render` can draw volumes. `cabal_physics` reads the voxels that the caller lends it for a step or a question, and never changes them. `cabal_runtime` gives entities volumes and hands them to the renderer and to physics.
- **`cabal_sound` is a library too:** a mixer that makes samples from recordings and from hits. It knows no other package of the engine. `cabal_runtime` tells it what sounds, and `cabal_speakers` brings its samples to the sound card; only `cabal_cli` uses that one.
- **`cabal_ui` is the third:** fonts, layout and a list of shapes, letters and pictures, in whole numbers. It knows no game. `cabal_runtime` fills in the values, and both renderers draw the list.
- **`cabal_anim` is the fourth:** joints, clips, legs, limbs and the pose that a mix of clips gives, in arithmetic that has the same bits on every machine. It knows no entity and no file. `cabal_render` reads the joints from a `.glb`, and `cabal_runtime` decides in each tick what is played.
- **Only the host touches the outside world.** Nothing below `cabal_host` opens files or sockets while a game runs. Package manifests grant rights one by one, and the runtime has none but the file access that Blood's `audio` library asks for. That keeps the engine testable and replayable.

## What happens to a request

Every described method except `project.*` runs through `dispatch_method` in `rpc_dispatch.blood`, also inside a `tx.batch`. Programs have three ways to it: `handle_rpc` takes a JSON-RPC message as text, `call_method` takes one method by name, and `call_shared` does the same for a program that lends several threads. `cabal_host` answers `project.*` itself, because those methods need files, after `check_request` has done steps 2 and 3. For each call:

1. **Parse** JSON-RPC, alone or as a batch. Only `handle_rpc` needs this step.
2. **Check the parameters** against the method's description (`api_schema.blood`). Unknown names, wrong types, numbers out of range and missing values are refused with the path, the reason and the nearest valid name. `engine.describe` prints the same descriptions, so documentation and checks can't drift apart.
3. **Ask permission** (`write_gate.blood`). Every method declares what it writes: nothing, an entity, a subsystem or the coordination state. Someone else's transaction or lease refuses the write. Leases on an entity or a place are checked by the method itself, before it writes.
4. **Run** the method.
5. **Record** it, if a recording is on, the call succeeded and its method may change something. `is_recorded` in `recording.blood` names what is left out all the same, such as `loom.*`.

**A refused call changes nothing**, not even an id counter. The fuzzer checks this by comparing state hashes and by replaying sessions that contain refused calls.

**Not every tick comes from a call.** `cabal play` gives the player's ticks, inputs and presses to `play_ticks`, `play_input` and `play_press`, which record them as `sim.step`, `sim.set_input` and `ui.press`. `cabal_studio` and `cabal_arena` also step the engine directly with `step_simulation`, which asks for no permission and records nothing.

### Add a method

1. Describe it in `api_methods.blood` or `api_methods_services.blood`: name, summary, parameters, what it writes.
2. Handle it in the matching `rpc_*.blood` file.
3. If it adds engine state, add the state to `capture_state`, `restore_state` and the scene file, or undo and saving will lose it. Files leave out what a reader assumes anyway; a new type in them needs a line in `ShortForms.build` in `short_text.blood`, and a test names it if it is missing. A file with a field that nobody knows is refused, so run `scripts/file_types.py --write` after giving a saved struct another field; `check.sh lint` says when that is due. A field that goes away stays in its struct, or old games no longer load.
4. Test it with the helpers in `rpc_test_tools.blood`, including one refused call.

## Time

The simulation moves in ticks of 1/60 s and never reads a clock. `run_tick` in `game_loop.blood` always does the same things in the same order:

1. Leases that have run out are given up.
2. Clips, springs and animators write their properties.
3. Rules for start, tick, every and input run, then behavior trees, then the crowd. Whoever is [on the way](#ways) takes the next step of it.
4. Rubble moves: what gives way or has lost its support falls, and what has come down is laid. Then physics steps. Contacts are found once, then joints and contacts are solved in 4 substeps by default. The results are written back to the entities. Then figures move on: their machines change state by the speed they really have and by the blows of this step, feet find their ground, figures that begin to fall get their limbs, what hangs on a joint follows it, and hands reach for what they hold.
5. Rules for touches run.
6. Particles move.
7. Rubble that bears too much is crushed. While a collapse is on, blows break what they hit, and the loads of buildings are calculated. If too many pieces move after that, the lightest turn to rubble that falls.
8. Rules for topics run, and with them whatever was raised during the tick.
9. Sounds that are over end, and if somebody listens, the mixer is told what sounds in this tick.
10. The ground for ways is calculated again where something changed it, a few tiles in each tick.

A game is data: entities with components, plus rules of the form *on this trigger, when these checks hold, do these actions*. `engine.describe` lists the triggers, checks and actions. Games that need code can use the packages from Blood, as `cabal_arena` does.

## Determinism

The same calls give the same bits on every supported machine. This rests on a few rules:

- No clock and no unseeded random number reaches the simulation.
- Threads work only through `cabal_crew`, and no result depends on their number or timing. See [Several cores](#several-cores).
- Everything is visited in a fixed order: entity order, or insertion order.
- Arithmetic is IEEE 754, with double precision for everything that is stored about an entity. The physics solver works in single precision, four contacts at a time, relative to where each body was at the start of the tick. Blood doesn't fuse or reorder arithmetic, and its `sin`, `pow` and the like are its own code and not the system's.

`scripts/check_determinism.py` plays six sessions and compares 721 answers with stored ones: one through every subsystem, the course of the demo, one with textures, one with sky and haze, one of people who leave a house, and one of things that roll down hills. `scripts/check.sh same` does so with 1 and with 8 threads. Then `scripts/check_saves.py` loads saves from a collapse, an evacuation, a roll down hills and stacks of crates into a second engine. It compares the re-saved files and both hashes on load and after 1, 31 and 181 more ticks. CI runs it on macOS arm64, Linux arm64 and Linux x86-64.

The last 72 answers are about the ground. The 67 before them are about the people who leave a house while rubble closes their door. The 27 before the ones about sky and haze are about textures and materials. The 34 before them are the course of [load_bearing](../examples/load_bearing/README.md), played by two engines at the same time. The 83 before them are about the interface. The 21 before those are about sound, with the hashes of the samples, and the 155 before those about buildings of voxels, 36 of them about [the mill example](../examples/mill/README.md) and 26 about pictures. The tests of the voxel package also compare the hashes of 200 edits, the loose parts and 200 rays with stored values, and CI runs them on the same three platforms.

After the first physics step, the scene file carries the solver state for all worlds. This includes active and sleeping contacts, accumulated impulses and the last step duration. The engine checks the stored state against the bodies and joints it rebuilds. A file without physics memory or with a changed body can still load, but the bodies wake and settle again. Recordings carry the engine version because results may change between versions.

### Judging pictures

A renderer can be built without a person looking at it, because `cabal_render` holds a judge:

- **The path tracer** (`path_tracer.blood`) takes the same `SoftScene` as the software renderer and computes the light by the laws of optics: every bounce, the sky through every hole, mirrored objects. It returns light before tone mapping, with direct light, bounced light and reflections apart. Random numbers depend only on the pixel, the path and the bounce, so a picture repeats to the last bit. `path_tests.blood` holds it to formulas.
- **`compare_light`** (`light_judge.blood`) compares light: brightness, and the error in tiles of 16 × 16 pixels, where noise averages out.
- **`flip`** (`flip.blood`) compares finished pictures the way an eye flipping between them would.

`cabal_render` itself starts no thread, because it also builds for browsers. `cabal_reference` runs the path tracer on several cores with the same result, and `cabal_painter` the software renderer. `soft_light_layers` gives the software renderer's light in the same three parts, and `SoftDrawing` its stages one by one for timing. Both renderers send their rays through one `RayScene` (`ray_scene.blood`), which holds triangles, simple shapes and voxels. A new renderer gets a row in the same tables when `cabal_bench` learns to call it.

### Several cores

`cabal_crew` is the package through which work uses several CPU cores. `cabal_reference` shares out the pixels of reference pictures, `cabal_painter` the steps of the software renderer, and `cabal_hands` the steps of the physics. The package exists so that the number and the timing of threads can never change a result.

The software renderer makes a picture in steps, and each step in blocks that only read what earlier steps left (`soft_steps.blood`). A block returns a piece; when all are there, one thread puts them together in the order of the blocks. So a new step needs no lock, and the size of its blocks depends on the scene and the picture, never on the number of threads. The PNG file is made the same way (`png_parts.blood`): every part is packed for itself, and all of them together are one stream.

The solver works on contacts and joints by color (`coloring.blood`): those of one color push different bodies, so their order doesn't matter. Contacts and ball joints are solved four at a time, all other joints one by one. A color is cut into chunks of a fixed size (`chunks.blood`), and a step is a list of stages that go through the chunks of one color. `cabal_physics` starts no thread either. It gives the list to the service `cabal_physics.Hands` (`hands.blood`), and `cabal_hands.CrewHands` shares the chunks out. Contacts for which no color was left are put in layers: each one is a layer above the last one before it that shares a body with it. That gives the result of doing them one after another. Colors and layers of only a few chunks are done by one thread.

The other steps of a tick are cut into blocks of a fixed number (`parts.blood`): finding pairs, finding contacts, sweeping fast bodies, landing them and reporting. A block writes only into its own part, and one thread takes the parts in, in the order of the list. Two volumes with 512 or more pairs of blocks near each other wait until the other pairs are done, and then all threads look for their contacts (`touch_parts.blood`), because one long wall that falls on a floor can take longer than everything else in the step. Work that is too small to be worth waking other threads stays on one; that is decided from the amount of work, and never shows in a result. With several threads the bodies are atomics (`shared_bodies.blood`), so that no order of the threads is undefined behavior.

The engine doesn't know about threads. It asks the service `cabal_render.Painter` for a picture and `cabal_physics.Hands` for a tick, and whoever starts the program decides who they are: `cabal_runtime.step_simulation`, `call_method` and `handle_rpc` do everything alone, and `step_shared` and `call_shared` take the services of their caller. The command line provides `cabal_hands.CrewHands` and `cabal_painter.CrewPainter` with the number from `--threads`, for `sim.step`, play tests, replays and `cabal play` alike. A program without threads, such as one in a browser, uses the first three and gets the same bits.

A crew runs a list of stages. A stage is a number of blocks, a block is a fixed range of items, and the next stage starts when every block of this one is done. A physics solver has one stage per color of contacts and sweep, all in one parallel region, because starting a region costs more than passing from one stage to the next.

Workers divide the block numbers into contiguous ranges. Each worker claims blocks from its own range first, then helps with the others. An atomic counter per range advances across stages, so a late worker cannot claim a block twice. Changing the thread count changes which ranges workers try first. The blocks and the order of the sums stay fixed.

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

For [WebAssembly](STATUS.md#webassembly-crew), `scripts/build_wasm.py` selects the one-thread implementations of `cabal_crew` and `cabal_hands` in a temporary workspace. Blood 0.0.19 checks reachability of native calls even in a branch that never runs. Worker zero visits all ranges using the usual schedule, shuffle and slot checks. No worker waits.

In `cabal_hands`, each worker borrows a private `PartRoom` for the whole region. These buffers stay with the physics world for reuse across steps. Native workers take one lock each. In WebAssembly the only worker borrows room zero directly. Both use the same code to process parts, and the requested width still controls when `CrewHands` shares work.

Each live `Slots` collection and each `Faults` uses one checked `std.hot` handle until collection. The freestanding runtime has 1,023 handles in total, shared with other users of `std.hot`. Exhaustion traps. A single collection can still hold results for all 65,536 blocks of a stage. During a slot callback the value belongs to that callback alone. Other slots remain available to nested calls.

## Undo, save, record

| | Covers | Used for |
| --- | --- | --- |
| Transaction (`tx.*`) | the whole engine state, in memory | trying things; `sim.expect` with `rewind` |
| Rewind (`sim.keep_states`, `sim.rewind`) | the whole engine state at every nth tick of the last 900, up to 256 MB | going back and playing on from there |
| Moment (rule actions `keep_moment`, `go_back`) | the whole engine state, up to 8 with 32 MB each | a game that goes back in time by its own rules, and shows it with `backwards_sec` |
| Scene (`scene.save`) | entities, rules, controls, clips, trees, emitters, navigation, ground, voxels, solver state | `*.game.json` files |
| Recording (`sim.start_recording`) | a start state and every accepted call, with the hashes of the world and of physics after each `sim.step`, `sim.expect` and `sim.rewind` | bug reports, regression tests |

Agents and leases aren't rolled back with a transaction or a rewind: they describe who is working, not the game. Events are: their numbers are used again, so an agent that follows `sim.events` goes on from the `last_event_seq` in the answer.

In memory, `EngineState.world` uses [PackedSnapshot](../pkg/cabal_core/src/packed_snapshot.blood). Each snapshot owns its entity IDs in order, slot generations, free list and prefabs. Each component type has a column of pairs holding a row number and a value. An absent component takes no space. Restore reads the columns directly into the world. A transaction diff expands them into ordinary entity rows. Scene files still use the original rows.

Restore reuses a component map only if its keys match the column in order, including each entity's generation. It also compares every label before keeping the name and tag indices. Rewind can refill the live physics buffers when the body count and ordered link keys match. The checkpoint keeps its own data. Only IDs missing from the restored world need sorting for the reply.

When adding a component, cover capture, restore and expansion in `packed_snapshot.blood` and count the column and its owned data in `state_size.blood`. The rewind budget uses these deterministic sizes so machines drop the same ticks even when their allocators differ.

The rules for stored states (`rewind.blood`):

- They belong to the session. No saved game contains them, and loading, clearing or recording a game starts anew with its first state.
- Going back drops nothing. Stored states of later ticks go when the game steps on.
- `sim.rewind` is refused while a transaction is open, because undoing it would need the future back, and while another agent holds a lease, because it changes everything.
- Undoing a transaction or a batch also puts the stored states back. Those it would need are held until it ends, which can take another 256 MB each; `sim.list_states` shows them as `undo_bytes`.
- A recording holds `sim.keep_states` and `sim.rewind` like any other call, so playback goes back too. It uses its own stored states and leaves those of the session alone.

Moments (`moments.blood`) belong to the game, unlike stored states: they are saved, hashed and undone with it. A rule only notes what it wants; `look_after_moments` does it when the tick is over. The numbers of events go on, as nothing is undone for whoever reads them. For `replay` the engine remembers the changes of inputs and the presses of buttons since the last moment.

The way back (`film.blood`) is for the eye. If something in the game can show it, the engine keeps a still at every fourth tick: what a picture needs, not a state. At most 120 stills are kept, with 64 MB besides the voxels, which they share with the game. Beyond that those go between which the least has moved, so the way back is quick where little happened. The picture between two stills is mixed from both. Stills are no part of the game: no saved game, hash or recording contains them, and after loading there is no way back to see until some ticks have passed. A transaction and a batch hold on to the stills that go meanwhile, so a rollback or a failed batch leaves the way back as it was. Stills that nobody will see again are freed one in a tick, because a whole way back at once took up to 4.7 ms, in the tick that goes back. At most 244 wait, and only in what the film and the last way back leave of 128 MB. None is freed while a transaction or a batch is open.

The run before as lines (`outlines.blood`) is for the eye too. From the rule action `outline_last_run` on, the engine notes at every fourth tick where each loose thing of some size was that has moved: a box and its places, without meshes and voxels, at most 65,536 places. After going back, and once the action has run again, these boxes are drawn where they were after as many ticks, at most 160 at once. Where both runs are the same, they lie on the things themselves. Views that measure, such as `depth` and `entity_id`, never show them.

**A captured state holds voxels by a mark.** `capture_state` copies everything else, but of the voxels it only remembers the version, so it takes as long with 100 MB of them as with none. Whoever drops a state has to give the mark back, or the bricks stay for ever. Three things see to that:

- `capture_state` returns a `HeldState`, a linear struct. The compiler refuses a path that neither restores it, stores it nor hands it to `forget_state`.
- After every call the test helpers compare the marks held with the number of living states.
- `engine.status` shows both numbers under `voxels`, and the fuzzer compares them.

Equal versions share a mark, so ticks that change no voxel need no new one. `MAX_VOXEL_MARKS` is larger than the number of states that can live at once (`MAX_LIVING_STATES`), so capturing can't fail.

**What stored states hold in voxels counts towards the 256 MB.** A brick that several stored states share counts once, for the newest of them, and the newest state itself counts nothing until a newer one is stored. If an edit finds no room because stored states hold it, the oldest go first. States that an open transaction holds stay, so there the edit is refused.

## Several agents

`cabal serve --http` and `cabal mcp --http` keep one engine for all clients. Calls run one after another, in the order they arrive. Two mechanisms keep agents apart:

- **Leases** on a region, a subtree or a subsystem. See [LOOM_PROTOCOL.md](LOOM_PROTOCOL.md).
- **Transactions.** While a named agent has one open, others can read but not write. An unnamed transaction keeps nobody out.

The server listens on the loopback address only and wants a token on every request but `/health`. It refuses requests from web pages of other origins. [SECURITY.md](../SECURITY.md) has the details.

**Trying things beside a running game.** A program that wants to know what would happen copies the game into an engine of its own: `scene.save` with `voxels`, `moments: false` and `quick: true`, then `scene.load` over there. `quick` doesn't look for the shortest text, and the answer is as exact. Calls to the running game are answered between two ticks, so whatever takes long belongs into the copy. When the program comes back, the game has gone on: `expect` in `tx.batch` names what must still be true, and `voxel_hash` stands for a whole building. [examples/load_bearing/agent.py](../examples/load_bearing/agent.py) works like this.

## Ways

A game names a box of the world as its ground (`ai.set_ground`), and says how large its people are. A rule, a behavior tree or an agent then says where somebody shall go (`go_to`, `ai.go_to`). `cabal_ai` has the ground, the search and the rule by which people pass each other. It knows neither entities nor voxels; `cabal_runtime` translates.

- **The ground is cells of 0.2 m with a list of floors each** (`ground_tile.blood`), so it can have several levels. A cell is joined to the next one if the step is low enough and there is room for the head. 16 × 16 cells are a tile, and a tile depends on nothing but the solids that touch it: static bodies, buildings of voxels, and loose things that have come to rest.
- **It follows what breaks.** At the end of a tick, tiles whose solids are others than before are shut, and `WAY_TILES_PER_TICK` of them are calculated anew in each tick (`ways_settle.blood`). What a call changes between two ticks is taken in at once.
- **One search serves all who go to the same place** (`ground_field.blood`). It spreads out from the goal, by at most `WAY_SPOTS_PER_TICK` spots in a tick, and only as far as somebody waits for it. When a tile changes, it is cut back to what still holds.
- **Ground and searches are no state.** They follow from the world and from `Ways` (`ways.blood`): who is on the way where, what lies still, which tiles wait, and how far each search has come. That is in undo, files and the hash, and the rest is made again.
- **Walking is a speed over the ground,** as from the action `drive` (`ways_walk.blood`). Stairs, slopes and falling are up to the legs. Others are avoided by half planes of speeds (`passing.blood`). Somebody who doesn't get past people who stand there looks for a way around them (`way_round.blood`).
- **What lies on something is reached from beside it.** A goal such as a crate on a table takes the ground around the table, not the table top.
- **Longer legs climb out.** Somebody who stands where no way begins, such as between fallen racks, looks for the nearest spot with a way, if their `step_height` is higher than the ground's `step`. If they could step over what lies between, they go there straight, hold on to what is steep, and then go on as usual.
- **It always ends.** A walk ends with the event `arrived` or `no_way`, and `no_way` gives the reason. If somebody is in the way, it names them.

Two things that look alike stay beside it: the mesh of one level (`navmesh.blood`), which an agent bakes by hand, and the crowd of points (`crowd.blood`), which has no bodies.

`cabal_bench mills` compares the ground with a plain search over all cells in 64 broken mills, and `cabal_bench ways` times 100 people.

## Rendering

`render.screenshot` uses a software renderer (`soft_render.blood`): tiles, a depth buffer, metal/roughness shading, traced shadows, directional, point and spot lights, light that bounces, mirrors, tone mapping and bloom. It is meant for agents and tests, not for playing: a 320 × 240 picture of 100 objects takes about 13 ms, and 4 ms with 8 threads.

Walls hold back the light of the sky, and surfaces light each other. Everything for that is built anew for each picture, so an edit shows at once and no picture depends on the one before:

1. **Probes** (`soft_light.blood`) lie on the surfaces in the picture, in a grid, with more of them at edges. Each looks around with 32 rays, 16 at edges. In pictures of up to 320 × 240 pixels, half of them do where a quarter or more find the sky. Probes near each other on one surface share what their rays found, also around a bend. Where few of all these rays found light, so that chance decides, those of the grid spread it further among themselves. A pixel mixes the probes of the four tiles around it. What a probe counts there falls to nothing before its tile drops out, so the tiles don't show. Where a wall stands between probes, rays find out which of them a pixel sees, the one that counts most first.
2. **Cells** are pieces of surface about a metre wide where those rays end. They look around too, and a few rounds of adding up give the light after several bounces. Where the rays of a probe or a cell go depends on its own place only, so that a thing that comes into view doesn't change the light of all the others.
3. **Mirror rays** (`soft_mirror.blood`) leave the shiny surfaces and read lamps and cells where they end.

What broke lately throws chips and hangs in the air as dust. The engine remembers small records of it (`break_records.blood`), and `soft_chips.blood` and `soft_dust.blood` calculate every place from those and the tick: see [the spec](specs/effects-and-weather.md).

A game can have a sky (`soft_sky.blood`), haze with sunbeams (`soft_air.blood`, `sun_map.blood`, `air_grid.blood`) and an eye that gets used to the light (`soft_eye.blood`) and in which light scatters (`soft_glare.blood`); [the same spec](specs/effects-and-weather.md#the-air-of-a-game) describes them. The air is state of the game. What an eye has seen isn't: it belongs to whoever asks for the picture.

Nothing in this is random, and all tables have a greatest size, so that a GPU can do the same. `SoftRenderOptions.indirect = .Open` gives the earlier light, which passes through walls: it is for quick drafts. The GPU renderer [does the same in shaders](specs/gpu-renderer.md#bounced-light-in-a-frame).

A frame for a GPU is a list of passes that Blood builds and checks, so tests need no GPU (`frame_list.blood`, `frame_plan.blood`). `gpu_scene.blood` makes one from a scene, with buildings of voxels from `gpu_voxels.blood`, and sends only what changed. `cabal_metal` runs it on the GPU of a Mac. `cabal play` and `cabal screenshot --gpu-experimental` use it; see [the spec](specs/gpu-renderer.md). The demo games bring their own drawing.

The interface of a game comes last, over the finished picture: `cabal_ui` makes one list, `draw_shapes` draws it in software and `gpu_interface.blood` on the GPU. See [the spec](specs/interface.md).

## Playing in a window

`cabal play` connects five parts, and only two of them know that there is a window:

| Part | What it does |
| --- | --- |
| `cabal_host.SharedEngine` | the engine behind a lock. The window takes it for its ticks, HTTP calls take it between them. Whoever plays goes first: a client that calls without a pause delays a picture by one call at most |
| `cabal_play` | what a person's game needs and a test can check: how many ticks are due (`TickClock`), controls to inputs (`PlayerInput`), the free camera, what moves between two ticks (`GameView`), and which button of an interface the pointer or the keys are at (`ScreenTouch`) |
| `cabal_metal` | `GpuDevice` with up to three frames on their way, `GpuScreen` with the window, its events and the display |
| `cabal_speakers` | a thread of its own that mixes what the ticks said (`SoundLine`), for the sound card or a stand-in with a clock |
| `play_commands.blood` and `play_sound.blood` in the command line | the loop, the measuring, and what is written at the end |

- **The simulation doesn't notice.** Whatever a person does becomes `sim.set_input` before a tick, the same call that an agent makes, so recordings, undo and hashes need nothing new. The free camera isn't part of the world.
- **The interface gets a click or a key first,** and the game only what the interface doesn't use. A press becomes `ui.press` before the next tick. What the pointer is over, which button has the focus and the menu behind Escape (`overlay.blood`) are known to the window alone.
- **A recording can take the place of the person** (`--replay`). `Playback` in `cabal_runtime` makes its calls, for the window as for `sim.replay`, so rewinds and the calls of agents happen again too. The window asks it for one tick at a time. A call that runs ticks inside, such as `sim.expect`, is made whole between two pictures.
- **When the computer can't keep up, the game gets slower.** At most four ticks run between two pictures, and the time that is left over is dropped.
- **A picture lies between the last two ticks,** and on a display with 60 pictures a second it shows the last one as it is. Jumps aren't smoothed: what a call moved, what is new, and everything after a rewind is at its new place at once.
- **What moved is known from the tick.** Nobody compares all instances for a picture.
- **Sound never holds a tick.** After each one the loop puts what it said on the line and goes on, also for ticks that an agent stepped. When no tick has passed for a tenth of a second because the game stands still, the sound fades out where it is, and the next tick lets it go on from there.

## Ground

`cabal_ground` makes the hills of a game. It knows no other package of the engine but the noise, and it is a library like `cabal_voxel`: `cabal_physics` reads it, and `cabal_runtime` keeps it.

- **The game holds a recipe, not heights** (`recipe.blood`): waves of noise with a seed or a picture of heights, then up to 512 named changes in order (`flat`, `hill`, `river`, `road`, `hole`, `paint`), then up to four materials by height, slope and patches. The table of heights is worked out when a game is opened. It isn't in the file, in undo or in a snapshot of physics, so whoever restores one hands it in again (`load_ground`).
- **A change costs what it touches:** `Ground.become` compares two recipes and calculates only the area where they differ. Undo goes the same way.
- **Contacts come from the surface, not from triangles** (`meet.blood`). An edge between two triangles pushes only in a direction that the surface has there, so nothing that slides over it is caught. Tests compare a slide over triangles with one over a plane.
- **Queries walk over the cells** (`rays.blood`) and skip what lies lower than the ray with a pyramid of the highest places.
- **An entity stands for the ground** through a collider of the shape `Ground`, so friction, layers, touches and rules work as with any other. `ground.set` makes that entity.
- **An edit moves what lies there:** loose bodies that would be inside the new ground are lifted onto it. Things that don't move stay.
- **Pictures draw patches** (`patches.blood`): squares of 8 × 8 quads whose cells double with the distance. Between two sizes a corner glides from the one height to the other, so there is no crack and no jump. A pixel then takes its face, normal and layers from the full table (`picture.blood`, `soft_ground.blood`), not from the triangle.
- **Where layers meet, the higher surface shows.** The alpha of a colour texture is that height, so stones stick out of grass. Steep places are laid out in three directions. A slow light and dark hides the repeats.
- **The sun has a table** (`sun.blood`): how high the shade reaches over each corner. Pixels, haze and dust read it. Other lights ask a ray.

## Voxels

`cabal_voxel` holds destructible worlds, and the `voxel.*` methods let agents build, look at and break them. Voxels are part of the world hash, of undo, of saved games and of recordings. Screenshots show them, and bodies, characters, rays and triggers meet them.

| | |
| --- | --- |
| Volume | a box of chunks with voxels of 5, 10 or 20 cm. A world has up to 4,096 |
| Chunk, brick | 32³ and 8³ voxels, one byte of material each. A brick or chunk of one material takes no storage of its own |
| Material | up to 255, with density, hardness, strengths and fragment size. `common_materials` has nine of them, from brick to bedrock, with sources, and `voxel.set_material` starts from it when a new material has one of its names |
| Edits | `fill`, `carve`, `paint`, `set_fixed` with a box, sphere, cylinder or capsule; `stamp`; `explode` |
| Breaking | `shatter`: an explosion that throws lumps; `split_loose`: loose parts become volumes; `load_step`: what is overloaded cracks and falls; `strike`: what lands or is hit breaks |
| Questions | material at a point, filled voxels in a box, rays, counts, a slice as text, loose parts with mass, centre and inertia, the most loaded joints of a structure |

**Numbers.** Metres are rounded once to 1/1024 of a voxel. After that there are only integers in a fixed order. An edit is planned in full before the first write, so a refused one changes nothing.

**Undo.** `mark` remembers the world, `rewind` returns to it, `release` frees it. There is no journal of changes. Bricks, chunks and pages of chunks are shared between versions, counted, and copied when they change. A journal can only go back along one line, last mark first, and the engine needs more than that:

- A transaction, `sim.expect` with `rewind` and the ring of checkpoints for rollback hold states at the same time. Rollback drops the oldest first and may return to a tick before the transaction began.
- `load_game` replaces the whole world between capturing and restoring. `tx.diff` reads the old state beside the new one.
- Trying several moves from one moment needs branches.

How captured states hold marks is described under [Undo, save, record](#undo-save-record).

**Hash.** `world_hash` has 128 bits, names its version (`vox1:`) and covers volumes, voxel sizes, materials, voxels, damage, fixed marks, the wear of joints and calculations of loads under way. Every edit brings it up to date. `fresh_hash` computes it from nothing, for tests.

**Explosions.** The strength falls with the distance and with the material in between. That shield is found along lines from the centre to the corners of the bricks and interpolated inside a brick. It can begin up to a brick too early, so a thin wall in the middle of a brick weakens the blast on its own front a little. What withstands is damaged and breaks more easily next time.

**Loose parts.** Voxels hang together through their faces. Parts are found per brick, joined per chunk, and both are kept until the chunk changes. `loose_parts_near` starts at the chunks of an edit and stops at the ground or at fixed voxels, so its cost follows the edit and the way to the ground. `split_loose` makes a volume of each part and says where it lies in the old one. Bricks that belong to one part alone are shared, not copied. Parts below `min_voxels` are removed and only reported as fragments, with material, place and size, for somebody else to draw. The same happens to what comes after the largest `max_pieces`. In the engine each of the new volumes gets an entity (see Collapse). None has a body yet.

**Fracture.** `shatter` divides the shell around an explosion into cells around points that come from a seed. The material gives their size and stretch: brick breaks into small lumps, timber into long splinters, concrete into large chunks. Neighbouring cells touch without a gap. Crumbs of one or two voxels that the dust has left of a cell join the lump they touch; otherwise they stay on the wall, or are dust if nothing holds them there. At most 64 become volumes, the largest first; the others are fragments. `voxel.explode` and the rule action `explode` use it unless `pieces` is false, which leaves a plain hole (`explode` in the library). By default the seed comes from the tick and the place of the explosion in the volume, so a dry run says exactly what the explosion will do. A rule can give `fracture_seed` (u32, including zero) in place of the tick for fracture and dust. That repeats the same break at the same place in an unchanged volume after a wait. Physics and load checks still run on the game clock.

**Load.** A brick, or each part of one that hangs together, is a piece. Two pieces that touch have a joint, which carries a force and two moments up to the strength of the weaker material. `load_report` lists the most loaded joints with place, material, kind of load and thousandths of the limit. `load_step`, called in every tick, wears what is above its limit, cracks what is worn through, and splits off what then hangs on nothing. So a collapse takes seconds and starts where the load is highest. A sound joint that carries twice its limit cracks at once. But a balance knows no time, and a real building does: a load moves on only when something has given way. So what a calculation finds in a joint, more load or less, reaches it as late as a collapse takes from the nearest break to it, at 7.5 m/s along the ground. For this a volume remembers where it broke since it last stood, and what is on its way (`breaks.blood`); both are part of the state. So the side of a building that was hit goes first. The less it is above, the more calculations it holds, and because worn joints send the load another way, the next one may find a balance in which everything stands. In a loose piece no sound joint cracks after a single calculation: what pushes on the piece is known for one step only and may be the jolt of a landing. A structure at rest costs nothing until it changes. `voxel.check` is `load_report` for agents: places in the world and in the volume, and for each joint and each loose part a step for `voxel.edit` that helps (`voxel_check.blood`).

- A calculation is spread over 8 calls, `VOXEL_LOAD_TICKS`. It begins with the volume as it is at the first call and reads nothing later. The eighth call lets the result take effect on what is still there; until then `unfinished` is true. Edits in between count from the next calculation, so nobody can stop a collapse or keep a building up by shooting at it. What an edit without `split_loose` cuts loose can hang in the air for up to 15 calls.
- State is with what a calculation began, how far it is, and that a volume stands: hashed, marked, rewound and saved. The numbers in between are a cache. Whoever loses them gets them back from the same beginning in one longer call.
- Each call does a fixed share of the work, so the time per call grows with the structure. The first two calls take longer when nothing is known about the chunks yet, as in a building that was just made or loaded.
- The weight first goes to the ground on the shortest ways. Then forces that go round are added until the sum of (load / limit)² over all joints is small, with 12 to 128 steps of conjugate gradients. Those are in floats, in a fixed order; what they leave over is then balanced exactly in integers. Slender columns and arms come out within 3 % of the formula, and a beam between two pillars within 11 % of the one for a beam that is held at both ends and yields.
- A small sum can still put more on one joint than it carries, although others could spare it that. So if a joint is above its limit, the search goes on in up to 8 rounds of 12 steps in which such joints count as weaker (`even_out`). If that finds a balance in which none is above its limit, it counts, because one is enough for a structure to stand. If not, the first result does. A structure of more than 512 joints gets fewer rounds, one of more than 4,096 none.
- Between two materials on top of each other a joint can be weaker when pulled: `bond_percent` of a material, 0 for timber, cast iron and glass in `common_materials`. The lower number of the two counts. With 0 one just stands on the other, so it falls when it loses its foot, instead of hanging from the floor above, and it tips over when the weight on it leaves its base. Sideways it doesn't count, because beams lie in pockets of the wall. The crack that sets a column free follows the grid of bricks; what then only hangs under the floor falls, too, to the last voxel.
- Nothing is carried over from the last calculation, because two worlds with the same hash have to break the same way. Wear is state as well.
- What it can't do: there are no sideways forces such as wind or a heap that leans on a wall, and its cracks follow the grid of bricks. Tall crooked towers may be judged too strictly.
- The ground, soil and bedrock, carries but isn't part of the structure.
- `set_weights` says what lies on a volume: up to 1,024 voxels, each with a weight in newtons. It counts like material that is built there. It is state of the volume, like wear, and a change counts from the next calculation (`weights.blood`).

**Coming down.** What comes loose from a volume that something holds falls as floors, walls and columns, not as a box with rooms in it (`joints.blood`). It divides where a material with `bond_percent` 0 touches another one, on any side, and at joints that are worn to three quarters. Lumps beyond `max_pieces`, and lumps below 512 voxels that something holds at the side, go with the largest one that they touch. So do lumps below `min_voxels` that are held at the side or have nothing above them. The others become fragments, such as the end of a column under a floor that falls. What nothing held before, such as a chair, stays whole.

**Rough edges.** What becomes a volume of its own loses voxels where a face that was just torn meets the open air, in bites of up to 2 × 2 × 2 (`chips.blood`). Which ones follows from their place. They are reported as fragments. Only materials that bear at least eight times as much pressed as pulled do so: of the common ones masonry, concrete, bedrock, soil and glass, but not reinforced concrete, timber or metal. What stays in the old volume keeps its edges.

**Blows.** `strike` takes what physics measured on one volume in one tick: up to 1,024 blows, each with a voxel, an impulse into the volume along its axes in sixteenths of a newton second, and the speed at which the bodies met in mm/s. *What falls breaks* below says how the engine uses it.

- A blow has the energy impulse × speed / 2. A quarter crushes the place that was hit, to dust, lumps and damage. The rest wears the joints around it in a volume that something holds. A volume that nothing holds cracks where its own inertia bends it most, up to 16 parts per call: a concrete slab that lands flat breaks in the middle, one that lands upright only at its foot, and a wall breaks across the pillar that it hits (`cracks.blood`).
- `toughness_of` a material follows from its strength and hardness: glass breaks from a brick that falls 1 m, brick into lumps, timber and steel hardly at all. If a material has no strengths given, its hardness alone counts.
- A material with `split_kpa` has a grain, as timber does: a piece that nothing holds splits along it at that stress, across it at its tension. The grain runs where most of the material lies side by side, so along a beam and along the boards of a floor (`grain_of`). Buildings that stand don't feel it.
- Blows below 1 m/s (`VOXEL_BLOW_SPEED`) do nothing, however heavy. So nothing wears down by lying there. Breaking ends as well: a crack needs energy, no part gets much smaller than 512 voxels by cracking, and bodies below 64 voxels stay whole.
- At most 64 places are crushed per call, those hit the hardest. The order of the blows doesn't matter.
- `struck` names the volumes that were hit, so that the caller can give each piece its speed: those get the motion after the impact, v + ω × (its centre − the old centre), and all others that of the moment before it.

**Drawing.** `VoxelGeometry` is a copy for renderers that follows a world: `update` looks only at the chunks that changed. It holds two forms of the same voxels, and tests compare them pixel by pixel:

- **Rectangles** for the software renderer. Neighbouring faces of one material are merged, 8 bytes for each rectangle. A long edge may meet the corner of a smaller rectangle in its middle. Triangles leave gaps there. `fill_face` in `soft_voxel.blood` calculates each edge from the two planes that meet in it, so both sides decide every pixel the same way.
- **Bits,** one for each voxel, for rays: shadows, light and the path tracer. They need no triangles.

A `SoftVolume` places a volume anywhere, at any angle.

The engine updates this copy just before a picture (`show_voxels` in `voxel_picture.blood`), so a game that takes none builds no surface. The copy belongs to `Engine.meshes` and not to the state: undo, transactions and rewinding neither copy nor reset it. It compares contents, so the next picture is right whatever happened in between. After the last picture it stays in memory.

What a material looks like is its `look` (`appearance.blood`), which agents give with `voxel.set_material`. It is stored with the material, so undo, saving, loading and the hash have it, and `cabal_voxel` itself does nothing with it. What a look leaves out comes from the material's name, or from a colour for its number (`voxel_picture.blood`). Bricks and boards are drawn by `voxel_pattern.blood`, in metres of the volume. Materials with pictures, also for the inside of what broke, have [a spec of their own](specs/textures.md).

**Collapse.** With `voxel.set_collapse` on, or after a rule's action `set_collapse`, every tick lets buildings carry their weight, after physics and before the topics, so that rules hear of it in the same tick (`voxel_collapse.blood`). It is off at first, so that a building nobody checked doesn't fall down on its own.

- A volume is *awake* from a change until a call of `load_step` finds that it stands. Volumes at rest aren't called. Whatever changes the load of a volume calls `wake_volume`: edits, explosions and new volumes do, a changed material wakes all of them.
- A tick makes `MAX_VOXEL_LOADS_PER_TICK` calls of `load_step`. Volumes take turns by rising id, so ten buildings that collapse at once fall more slowly and don't make a tick longer. One that is awake alone gets every call. The setting, the volumes that are awake and the one that had the last turn are state: in the hash, in saved games (`voxel_collapse`), in undo and `sim.rewind`.
- Most calls only calculate, and nobody sees how far they are. So the tick notes them first (`put_off_load_steps`), and then several threads do them together, each another volume (`load_work.blood`, `Hands.carry`).
- A piece becomes a root entity in the same tick, at the place where it came off. It is called "Hall piece" after the entity "Hall", as are the pieces of that piece, and has the tag `voxel_piece` and the layer of the building. An entity stays when all its voxels are gone, with an empty volume, because it may carry a name, scripts or children that a game still needs. The exception is a piece, an entity with the tag `voxel_piece` and without children: an explosion that leaves nothing of it removes it. Another tag keeps it.
- If there aren't enough entities, volumes or voxels left for *all* pieces of a tick, none comes off: the building stands as it was before the tick, tries again at its next turn, and `sim.events` says so once.
- One topic of each kind per volume and tick: `voxels_cracked` with the place, material and kind of the most loaded joint and the number of joints; `voxels_loose` with the new entities and the fragments, up to 16 of each, and their totals.
- Lumps that an explosion throws become entities in the same way (`settle_split`).
- `set_piece_body` gives a piece its body, with the motion of what it came off. From the next tick on it falls.
- **Loose pieces carry loads too** (`voxel_carrying.blood`). A piece that is upright and nearly still is looked at once in 8 ticks: where the contacts of the last step push it up, it is held, and what they push it down with lies on it. If these pushes make up for its weight and differ from those of its last calculation, it gets a new one of 8 calls, and joints that carry too much wear and crack like those of a building. A tick makes calls for at most `MAX_VOXEL_LOAD_WORK_PER_TICK` bricks, buildings first, but at least one call; in a tick in which a building gives way they wait, because that takes as long. The pieces that wait are state, like the volumes that are awake. All of them are told what lies on them before one of them breaks, so in one tick each sees the others as the last step of physics left them. Loads pull along the downward axis of the volume, so a piece that leans more than 14° or lies on its side goes to `bend` instead: that takes the same pushes in any direction and cracks the piece where they bend it beyond its strength (`cracks.blood`). It does so only for a piece that is slower than a blow has to be, 1 m/s, and whose pushes hold it in balance. So what a body meets either bends it or strikes it. What brakes a body in one step says nothing about what it has to bear.
- What lies on a building weighs on it (`voxel_weights.blood`): once in 8 ticks each volume that stands is told how hard bodies push it down, and is calculated again if that differs by more than 1,000 N and a twentieth. A body doesn't count in the tick in which it lands, and neither does what presses on soil. Buildings that stand on one another don't feel each other's weight.
- Rubble stays little enough to move (`voxel_rubble.blood`): when more than `MAX_VOXEL_MOVING_PIECES` pieces move at once, the lightest of them turn to rubble, up to `DUST_AT_ONCE` in each tick, so for a few ticks there can be more. Those slower than 0.1 m/s count half, because they cost physics little. The same happens to a piece that something pushes with more than 300 times its own weight. One that falls faster than 40 m/s with nothing fixed below it is gone. Before a step the pieces are counted after physics has heard of all changes, because some of these wake pieces.
- **What is too small or one too many lands** (`voxel_heap.blood`). Fragments, crushed voxels and pieces that turn to rubble become lots that fall: a material, an amount, a place, a speed and the tick in which they land. A lot is poured out where it lands: it takes the cheapest free places around, where height costs more than distance, so a cone grows. The voxels, 10 cm wide, lie in volumes of their own that nothing moves and whose `VolumeSpec.loose` is set; the engine makes one wherever rubble comes to lie. A tick lays up to `MAX_VOXEL_RUBBLE_PER_TICK` voxels and asks up to `RUBBLE_ASKS_AT_ONCE` times what is in a cell for that, which is what costs time; the rest waits in the air for the next tick. Where a lot has found no room, others that have tried no more often than it don't look around again in the same tick. Amounts are whole numbers: a cube of 5 cm has 7 units and a voxel of rubble 40, so rubble takes 7/5 of the room of what it was, and `voxel.mass` can count all of it to the last voxel. The lots in the air, the leftovers too small for a voxel and what is gone are state. Why it is built like this is in [the spec](specs/rubble.md).
- Rubble lies only on what is fixed, or on what lies still and stands on something fixed itself (`voxel_pour.blood` in `cabal_physics` follows the contacts from the ground up). It never lands where a body moves, so it pushes nothing out. If its support goes it falls again, and steps of `LOOSE_STEP` voxels slide. Because it is fixed it could carry anything, but loose rubble has no strength of its own: a voxel goes if all that pushes it from one side adds up to more than `RUBBLE_BEARS`, unless something fixed is behind it and on at least three of its four sides.
- **What falls breaks** (`voxel_blows.blood`). While the collapse is on, the tick hands the blows of its physics step to `strike`, right after the step: once for each volume that was hit, those with the strongest blow first, up to `MAX_VOXEL_STRIKES_PER_TICK`. Pieces that come off are entities before the loads are calculated, and what stands and was hit is calculated again. A part that the blow reached goes on with the speed after the step, any other with the speed from before it. If there is no room for the pieces, the volume stays whole, and `sim.events` says so once.
- While `MAX_VOXEL_MOVING_PIECES_TO_BREAK` pieces move faster than 0.1 m/s, half of what may move at once, blows break only bodies with more than a 32nd of the mass that moves, such as the top of a tower. Otherwise each landing in a large collapse would make pieces that turn to rubble at once. Slower ones don't count, because one piece that slides keeps a whole heap awake.
- What `voxel.create` makes counts as held by the ground unless the call says `"grounded": false`. What is held wears and loses dust when it is hit, but doesn't crack into pieces by the blow itself.
- Weight pulls along the volume's own downward axis. Turning the entity or `physics.set_gravity` changes nothing about that of the volume itself.

**Volumes and entities.** A volume belongs to exactly one entity, through the component `voxel_volume`. The entity's position is the low corner of the volume, and its rotation turns the volume about that corner. Moving, turning, removing or despawning it needs a lease on all the room that the volume takes up. Despawning removes the volume. Refused, with the reason: a scale other than 1, also from a parent; setting the component by hand; a volume in a prefab.

**Recipes.** `voxel.create` and `voxel.edit` take a building as data (`recipe.blood`): steps that fill, carve, paint and fix, repetition with an offset, and modules with parameters. A length is a number or a sum such as `"side / 2 - wall"`. The whole recipe is worked out before the first voxel changes, and an error names the step. The description of `voxel.create` contains an example, and [the powder house](../examples/powder_house/README.md) is a larger one. `voxel.create` takes places in the volume, in metres from its low corner; `voxel.edit` can also take them in the world. `voxel.explode` and `voxel.raycast` work in the world and go through every volume in reach. Material between the centre and a voxel shields it, but only inside its own volume. An agent needs a lease for the ball of an explosion and also for the room of what falls off outside it.

**Rules** have an action `explode`. Every explosion and every blow that takes something off an entity raises the topic `voxels_broke`, with the material that lost most and the number of voxels, pieces included, and then `voxels_loose` if anything came off.

**Files.** A volume that is what its recipe makes, without a worn joint, is saved as the recipe and its hash. Loading builds it again and refuses the file if the hash differs, which means that another version of the engine reads the recipe differently. A calculation of loads under way, or that the volume stands, is in a section of its own and doesn't change that. Every other volume is saved in full: distinct bricks once and the wear of joints, packed with LZ4 and written as base64 (`save.blood`). The data has a version and named sections, so more can join. When packed voxels and encoded physics data across the scene and its moments exceed 64 KiB, `scene.save` returns a preview with `voxel_bytes_left_out`. Use `voxels: true` or `project.save_game` for a complete file.

**Bodies.** In `cabal_physics` a body can have the shape `Voxels`, with the id of a volume. Its position is the low corner of the volume, also when it moves; physics works out the centre of mass and the inertia itself. The engine makes such a body for every entity with voxels: a static one, or a moving one if the entity has a moving `rigid_body` (`physics_sync.blood`).

- `step_with(voxels, dt)`, `raycast_with`, `spherecast_with` and `overlap_shape_with` borrow the voxels. `step` and the others without that parameter see none.
- A level is a static body. The solver does no work for those, so a level needs no path of its own through a step.
- Contacts come only from faces with no voxel in front of them, also across the borders of bricks and chunks. So nothing catches on an edge inside a floor or a wall. A pair of bodies touches in at most 4 directions, with up to 8 points in each. The first 4 of a direction are the ones that hold best, and the others are at its rim: a foot that is left out sinks in, and lifting it out again gives the body energy.
- How far a pair with voxels is searched, and whether it keeps the contacts of the last step, depends on how the smaller body moves as seen from the larger one (`drift_of` in `voxel_meet.blood`), not on the speed of its centre. Parts that tip over together are looked at once and keep their contacts, as if they stood.
- Edges of a brittle material (`Material.is_brittle`), such as broken masonry, are rough, so they bear on a strip and not on a line. Where one of its voxels touches, a contact also holds back rolling, with at most its push times half a voxel (`ledge_of` in `voxel_meet.blood`). For the same reason a contact at a single point rubs against turning on the spot, like a round patch of that size. That is no damping: it does nothing to a body that flies, and a body that is pushed harder rolls. The impulse of the last step is kept with the contact, in the hash and in snapshots.
- Static friction holds more than sliding friction. A body on a rough edge that was at rest before the step stays exactly where it is while all that pushes it gives it no more energy than a push of a twentieth of its weight (`stays` in `solver.blood`), and a tenth of a second of that puts it to sleep instead of half a second. So a piece can rest while its neighbours still move. The solver calculates it in every step like any other body, so without a support its whole weight pushes and it falls. What is driven, and all that touches it, is never held.
- Voxels touch nothing further than a million kilometres from the origin (`voxel_touch_distance_m` in `engine.describe`). Out there numbers are too coarse for two bodies to part, and every step would search them through and through.
- Physics finds out by itself what has changed: every step compares the hash of a volume with the one it saw last. A sleeping body wakes if the voxel under one of its contacts has gone, or if new voxels cover it, and what lies elsewhere sleeps on. Whoever only takes voxels away can say so with `has_lost`. Then contacts whose voxels are still there stay, because taking away can't make a new one, and nothing is searched again.
- A moving body gets its new mass and centre in the same way, also while it sleeps. What is left of it goes on as it moved, and wear alone wakes nobody.
- When a body breaks: `shatter`, `split_loose` or `load_step` changes the voxels, `piece_desc` describes a body for each new piece, with the speed that this part of the old body has (`piece_desc_before`: had before the last step), and `upsert_voxel_body` adds it. Then the old body is removed if nothing is left of its volume. All of this comes before the next step.
- Pieces that touch exactly, as after a break, don't push each other apart.
- `pushes_on` lists the forces on a volume with their places, from sleeping bodies too, for the calculation of its loads. `StepReport.blows` lists the points at which a volume and another body met at 1 m/s or more, with impulse and speed, the strongest 4,096 first, and `StepReport.struck` how these bodies moved before (`blows.blood`). A step in which nothing lands spends nothing on that.
- `upsert_voxel_body` refuses a volume that doesn't exist, and for a moving body also one that is empty or too large to weigh. If one goes away later, the step doesn't fail: the body touches nothing and is named in `StepReport.lost`.

`apps/cabal_voxel_bench` measures the library in a house and a mill, draws holes and a collapse as text with `pictures`, times 256 blows with `blows` and the whole collapse of the mill with landing with `fall`, which `landing` draws, and measures what voxels cost in the running engine with `engine`, and while buildings collapse with `falling`. Pieces fall and land there by a small stand-in for physics. `game FILE INPUT` plays a game file until all is at rest and times every tick, the states stored for a rewind, and the way back into the middle.

## Sound

The simulation decides what sounds, and a mixer plays it. Nothing comes back from the mixer, so no result of a game depends on who listens.

### What the game says

- **Sounds that somebody starts** are state: `audio_source` on an entity, `audio.play`, and the rule actions `play_sound` and `stop_sound`. The state holds the clip, the start tick, the place, group, priority and fade (`game_sound.blood`). Undo, rewinding, saved games, recordings and the world hash know them.
- **Hits, slides, steps and breaks** follow from what happens in a tick and need no state (`sound_ears.blood`, `sound_steps.blood`, `sound_breaks.blood`). A step is a foot that stands now and was in the air a tick ago: a hit of a shoe on the voxel below it. A hit comes from the contacts of physics with their closing speed; a break from what an explosion, a collapse, a blow or crushed rubble takes out of a volume. A body that comes apart as it lands is heard as a hit only with the share that stays whole and was stopped, because its pieces fly on and hit by themselves. The material is that of the voxels, or the entity's data `sound_material`.
- **Who walks without a figure** is a capsule that can't tip over, like a player who sees through their own eyes (`sound_walkers.blood`). It doesn't slide along the ground like a sack, and what it leans on is bumped once and softly. With `step_sound` in its data it has steps, whose length and number follow from the pace, and a landing is a loud step.
- **What a rule builds** is heard as pieces that are set down (`sound_building.blood`): each step of the recipe that fills something, with its material, size and weight, and at most the eight heaviest of a tick. `voxel.edit` between two ticks is silent, and so is taking away.
- **Rubble** is the rest of what a collapse gives off (`sound_rubble.blood`). The energy that the bodies lost in a tick by landing, breaking and rubbing is added up by place and material, what the hits already say is taken off, and the mixer hears what is left with the usual size of a piece. So nothing falls silently because it had no hit of its own. What damping takes from a body makes no sound. Loose rubble is no body, so the ears look at what lands in each tick (`hear_landing`), and a heap that is struck sounds like soil.
- **Explosions** have a bang that follows from their radius and power (`sound_blasts.blood`). `voxel.explode` acts between two ticks, so its bang waits in the state until the next tick is over. The world hash leaves it out, because nothing in the game depends on it.
- **Nobody listens** most of the time. Then no contact is looked at and no sample is made.

### What stands in the way

Walls and rooms belong to whoever listens, not to the game (`sound_space.blood`). With each tick, the mixer is told a way for every place that sounds, and a room.

- **What stops sound** is listed anew every other tick (`sound_scenery.blood`): the volumes of voxels, and what is drawn as a mesh.
- **Ways** (`sound_walls.blood`): a ray to the sound gives the layers in between, and their mass, stiffness and losses say what gets through in three parts of the spectrum. Other rays look for corners from which both the listener and the sound can be seen. The better of the two ways counts. In the open no obstacle takes away more than 25 dB, and what sounds in the middle of a heap comes out of it on top.
- **The listener's room** (`sound_room.blood`): rays go from wall to wall and find how far that is, what the walls swallow and how much is open. Sabine's and Eyring's formulas make an echo of it.
- **The sound's room** (`sound_halls.blood`): for a sound out of sight, rays from it find how much gets out through the openings after many walls.

One tick does a limited amount of this, counted in steps and not in time, so every computer tells the same. `cabal_voxel_bench around FILE INPUT` times it. A rewind lets it begin anew, and it settles within about 0.3 s.

### Who listens

- `audio.listen` runs ticks with a mixer of its own and lists what was heard, with cause, loudness, direction and distance. `began_tick` is when it began at its place, `loudest_tick` when the listener heard it loudest. With `go_on` the next call goes on where the last one ended. `project.listen` also saves a WAV file, and the check `heard` lets play tests ask. The same session gives the same samples, bit for bit.
- `cabal play` sends what each tick says to a mixer that runs beside the game (`live_sound.blood`). It gets the same commands from the same code, so it makes the same samples as long as no tick is late.
- `cabal_speakers` has a thread of its own that mixes about 20 ms ahead into a ring. The thread of the sound card runs a few lines of C that empty the ring and never lock or wait. The mixer doesn't run on that thread itself, because Blood doesn't say that its code may run on a thread it didn't start. If the game stalls, what plays goes on; if the ring ever runs dry, more is mixed ahead from then on.

### The mixer

`cabal_sound` makes stereo at 48 kHz, 800 samples per tick. The samples have the same bits on every computer, because it only uses `+ - * /`, square roots and whole numbers; the sines and powers in `maths.blood` are made of them.

- **Recordings** are WAV or FLAC. 64 voices are heard: those with the highest priority, and among them the loudest. The others go on silently and fade in where they would be.
- **Hits** are computed (`hits.blood`, `bank.blood`): a body rings at up to 32 frequencies that follow from its material and size, plus noise. A row of `common_sounds` says how a material does that, in the order of the materials of `cabal_voxel`. Of the hits in a tick the 256 strongest count, spread over the tick. Bodies of one material and nearly the same pitch share a voice, and `audio.listen` then names the loudest of them. `break_apart` adds a crack and the pieces that fall after it, and `slide` a scraping noise.
- **Rubble** has up to 8 beds (`rubble.blood`), one for each material and place: noise in the colours of the material, and small random hits whose number follows from the energy. A hit that finds no voice goes into a bed as well.
- **Sound takes time** (`travel.blood`): 343 m in a second. Hits, breaks, rubble and bangs wait in the air until they have come to the listener. A recording is read later by its way, so one that moves changes its pitch. If the camera or a source jumps, the old place fades out and the new one in, without a squeal. Ringing bodies, slides and beds keep their pitch.
- **Walls and rooms:** `walls.blood` says what a wall takes away, `desk.blood` applies it to each voice with two filters, and `room.blood` is the echo, 16 delay lines that feed each other. What it is told glides, so nothing clicks. While something bangs, its echo is held down, or the next bang would drown in it.
- **Explosions** are computed too (`blasts.blood`), from their charge. While one bangs, everything else is quieter: see [the spec](specs/sound.md#the-bang).
- A caller takes off the speed that gravity adds in a tick before it reports a hit. Otherwise everything that lies still drums.
- **A limiter** keeps the peak below −1 dB, also between the samples, and delays everything by 128 samples.
- Rendering doesn't allocate. Clips and materials do, when they are added.

`apps/cabal_sound_bench` times it, and with `scenes DIR` writes WAV files of single hits and breaks. `cabal_voxel_bench sound` writes that of the collapsing mill.

## Limits

Every size that a caller controls has a limit, listed under `limits` in `engine.describe`. Going past one returns `limit_exceeded` and doesn't crash. In Blood an integer overflow or a bad index ends the program, so inputs are checked at the door and the fuzzer looks for what slipped through.
