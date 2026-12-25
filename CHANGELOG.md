# Changelog

## 0.1.0, unreleased

The first version meant for others. If you used an earlier state of the repository, read *Changed*: games and clients may need an update.

### Added

- **MCP server** with 18 tools, over stdio and HTTP (revision 2026-07-28): `cabal mcp`.
- **HTTP server** for several agents in one world, with a token and named agents: `--http PORT`.
- **Game rules as data:** triggers, checks and actions, with inputs and events.
- **`sim.expect`** runs the game until conditions hold and explains what didn't.
- **Play tests** in `*.test.json` files: `cabal test`. A test with `continues` goes on where the one above it ended.
- **Recordings** that replay a session and compare the state after every call.
- **Rewinding:** `sim.keep_states` keeps the game at every nth tick of the last 900, `sim.rewind` goes back to one of them, `sim.list_states` lists them. Recordings contain it.
- **Project files:** save and load games below one folder.
- **`render.screenshot`** from a software renderer, with views for depth, normals and entity ids, and `render.pick`.
- **`.glb` import** of geometry and material factors.
- **Physics:** capsules, hinge, slider, ball, fixed and distance joints with limits and motors, continuous collision, sleeping, collision groups, sweeps.
- **Descriptions of every method,** its parameters, limits and error codes: `engine.describe`.
- **`cabal screenshot --gpu-experimental`** (Mac only): draws the picture with the GPU, with buildings of voxels, shadows and smooth edges. It is experimental; see [the spec](docs/specs/gpu-renderer.md).
- **`cabal play GAME.json`** (Mac with Metal 4): a game in a window, with keys, mouse and gamepad, a free camera for games without a player, `--record` for `cabal replay`, and `--bench` for the times of every part of a picture. It is new and not yet tried on a display; see [the spec](docs/specs/gpu-renderer.md#the-player). `--no-gpu` works on every computer.
- **A person and agents in the same game:** `cabal play GAME.json --http PORT` serves the API while somebody plays.
- **`sim.set_controls` and `sim.list_controls`:** which key, mouse button or gamepad control sets which input. The mapping is saved in the game file.
- **`cabal_crew`,** a package that spreads work over several CPU cores and gives the same bits with every number of threads. Pictures and physics use it.
- **`cabal_voxel`,** a library for destructible voxel worlds: edits, undo, a hash, rays, explosions that throw lumps and splinters, and buildings that give way when they lose their supports. The software renderer and the path tracer can draw them. See [the architecture](docs/ARCHITECTURE.md#voxels).
- **Buildings that agents can break:** `voxel.create` builds an entity from a recipe, `voxel.edit` changes it, `voxel.explode` blows up everything in reach and makes entities of the lumps that come off, and `voxel.describe`, `voxel.slice` and `voxel.raycast` look at the result. `voxel.check` says whether a building carries its own weight, which joints are the weakest, and which step of a recipe helps. With `voxel.set_collapse` on, buildings give way under their weight: joints wear and crack, what is cut off becomes entities of its own, and the topics `voxels_cracked` and `voxels_loose` tell the rules. Rules have an action `explode` and a topic `voxels_broke`. Undo, rewinding, saved games and recordings contain the voxels. An example is [the powder house](examples/powder_house/README.md).
- **Buildings fall down.** Every entity with voxels is a body: static, or moving if it has a moving `rigid_body`, so a crate or a cart can be built out of voxels. What comes off a building falls, lands and comes to rest, and characters, triggers, rules and `physics.raycast` with its relatives meet voxels like any other body. A hit names the material and the place in the volume.
  - What lies on a building weighs on it, so a roof can give way under a load. `voxel.check` says how much in `bears_kg`.
  - At most 256 pieces move at once. Beyond that the lightest turn to dust, as do pieces that are far too light for what lies on them and pieces that fall out of the world. The topic `voxels_loose` counts them in `dust`, with the reason.
  - What physics remembers is part of undo, rewinding and saved games, so a collapse that is rewound or loaded in the middle goes on with the same hashes.
  - Touches of pieces with each other and with buildings aren't in `sim.events`, where a collapse would push out everything else. Rules, `sim.step` and the check `touching` know them.
- **Screenshots show voxels:** every picture, `render.pick`, the visibility report and the choice of a camera work with buildings, holes and pieces. The nine building materials look like what they are, brick with its courses and timber in boards, and other materials get a colour each. `voxel.set_material` takes a `look`: colour, `material_slug`, roughness, metal, pattern and the colour where it broke. Looks are part of undo, saved games, recordings and the world hash, and a world without them keeps its hash. The first picture builds the surface, so a game without pictures pays nothing.
- **What lands or is hit breaks,** while the collapse is on: the place that was hit is crushed, a falling part cracks where it bends most, and a building gets worn joints and has its load calculated again. The topics `voxels_broke` and `voxels_loose` tell of it as after an explosion. Blows below 1 m/s do nothing, so what lies still stays whole, and while 128 pieces move faster than 0.1 m/s nothing breaks this way. In `cabal_voxel` this is `strike`; `cabal_physics` lists the blows of a step in `StepReport.blows`.
- **The engine remembers what broke lately.** Explosions, blows, buildings that give way and crushed rubble leave small records, and a hard landing grinds some dust out of the ground: tick, place, material, how much, and where it went. At most 256 are kept, for up to 20 seconds, and those near each other are joined first. They are part of undo, rewinding and saved games, but not of the world hash. `engine.status` tells how much dust is in the air in `voxels.dust`, and the `look` of a material has `dust`, `dust_sec`, `dust_color` and `chips`. Of the stored answers in `tests/determinism`, 15 changed: `engine.status` and `scene.save` in games where something broke.
- **Chips and dust in screenshots,** where something broke: chips fly off, land on what is there and lie about, and dust in the colour of the material hangs in the air, lit by the sun, and thins out. All of it follows from the records and the tick, so a picture after a rewind or from a saved game is the same to the byte, and one of a game in which nothing broke is the one from before. A picture in the thickest dust takes 11 to 27% longer. The passes for the GPU have never run on a GPU. See [the spec](docs/specs/effects-and-weather.md). Of the stored answers, three screenshots changed, all of a building after an explosion.
- **Players who look around, strike and push:** the rule action `turn` turns an entity by an input, `drive` with `facing` goes where somebody looks, and `aim` in a rule finds what is in front. With `aimed`, `explode`, `impulse`, `spawn_prefab` and `play_sound` happen there. An `impulse` with `at` pushes at a point, in the world or beside its `target`, so a rack can be toppled. `teleport` with `to` puts things beside an entity. `sim.set_controls` knows the usual controls for `look_x` and `look_y`.
- **Buildings that rise:** the rule action `build` carries out a voxel recipe from an entity's data, spread over as many ticks as it says, and raises a topic at the end. A recipe under way is part of undo, rewinding, saved games and the world hash.
- **Games that go back in time:** the rule action `keep_moment` keeps the whole game under a name, and `go_back` returns to it, with the data that chosen entities had when the action ran. What later rules of that tick do is lost. With `replay` the game then plays the same inputs again and ends in the same state. Moments are part of undo, saved games and the world hash.
- **Rules that measure:** `sense_load` writes on the blackboard of each target how loaded a building is near it, so a game can show the loads in colour. `take_hash` writes a short hash of all bodies and voxels into the data of its targets, and the checks `data` and `board` compare two keys with `value_of`.
- **Plain colours:** a `mesh_renderer` can have a `color`. It is the colour of a thing without a material and tints one that has a material, and rules can change it. It is part of the scene that both renderers draw.
- **Play tests for buildings:** the checks `height` and `voxels` tell what still stands, `sim.expect` with `twice` plays everything two times and compares the hashes, and rules switch the collapse with the action `set_collapse`.
- **[The mill example](examples/mill/README.md):** charges bring a brick mill down onto its yard, a rewind puts it back up with its old hash, and a script reinforces it by following the advice of `voxel.check` until it survives.
- **[Load-bearing](examples/load_bearing/README.md), a game of seven shots in plain colours:** the mill rises around the player, who breaks light into it, topples racks, looks at the loads, brings it down, goes back in time for the same collapse and for another, and sees it hold with steel in it. `play.py` plays it like a person and writes its play tests. Their course joins `scripts/check_determinism.py`; none of the answers there before it changed.
- **`scripts/check_demo.py`** plays that game with 1 and 8 threads, rewinds a collapse 100 times, lets 200 random players loose on it, and says for each line of the demo's definition of done whether it holds, fails or isn't checked.
- **`cabal_sound`,** a mixer for recordings and for hits that are computed from material, size and strength, with the same samples on every computer. See [the architecture](docs/ARCHITECTURE.md#sound).
- **Games sound.** `audio_source` plays, with `started_tick`, `group`, `priority` and `fade`. The rule actions `play_sound` and `stop_sound` and the methods `audio.play`, `stop`, `list`, `set_volumes`, `set_clip` and `remove_clip` do the rest. What plays is part of undo, rewinding, saved games, recordings and the world hash.
- **Hits, slides and breaks sound without a recording.** They are computed from speed, impulse, size and material. What breaks as it lands is heard as a break, and only the part that stays whole as a hit. Voxels know their material, and other entities say it in their data as `sound_material`.
- **Explosions bang,** by themselves and without a recording: a sharp front and a low thump that follow from radius and power, lower and duller with distance, while everything else is quieter for a moment. `audio.listen` and the check `heard` know them as `explosion`, also those that `voxel.explode` makes between two ticks. A game that adds a bang with `play_sound` now has two; the powder house lost its own. Of the stored answers, those changed that listen to an explosion.
- **Agents hear:** `audio.listen` runs the game and lists each sound with its cause, first tick, loudness and direction. `project.listen` also saves a WAV file, and the check `heard` says in a play test that something was heard, and how loud.
- **Games sound:** `cabal play` lets a game out of the speakers of a Mac, in a window or without one, with `--volume`. The new package `cabal_speakers` does that. A game that stands still is silent, and what agents step is heard.
- **Games show text, bars, buttons and menus.** An element is an entity with the component `ui`, so leases, undo, rules, clips, saving and rewinding work for it. A text shows values of the game, `{Player.score}` or `{time:m:ss}`; an unknown name is refused. The layout is the same at every size of picture. `cabal_ui` has its own font (Noto Sans); a game can bring another and its own pictures with `project.import_font` and `project.import_image`.
  - `ui.tree` tells what is on the screen without a picture: texts as shown, rectangles, and what is covered, cut off or disabled. `ui.press` presses a button like a person, and recordings contain it.
  - Rules have the triggers `ui_pressed` and `ui_changed`, play tests the checks `ui_visible`, `ui_text`, `ui_uncovered` and `ui_fits`.
  - Screenshots show it over the finished picture. The pass for the GPU is written and compared on the processor; it hasn't run on a GPU.
  - `cabal play` gives the mouse, the keys and the gamepad to the interface first: a click, or arrows and Enter while a button has the focus. Escape opens a menu of the window with go on, start again, volume and quit. Errors and the numbers of F1 stand in the picture and no longer in the title.
  - [Orb Run](examples/orb_run/README.md) and [the mill](examples/mill/README.md) start from a menu, show a clock and their numbers, and end with a card. Of the stored answers, 32 from games with the mill changed: it has 22 more entities, and how a piece breaks depends on its number.
  - [The spec](docs/specs/interface.md) has a chapter for people who write games.
- **Physics uses several CPU cores.** `sim.step`, play tests, replays and `cabal play` share the work of large ticks between the threads of `--threads N`, which `run`, `play`, `test` and `replay` take now too. No result depends on the number. With one thread, too, a net of ball joints takes 40 % less time than before, and the first tick of 5,000 new bodies a third less. In Blood, `cabal_runtime.step_shared` and `call_shared` take the services of their caller; `call_shared` was called `call_with_painter`.
- **Pictures use several CPU cores:** `mcp`, `serve`, `call` and `screenshot` take `--threads N`, 1 to 16. Without it they use half of the computer's threads, at most 8. A picture of 1280 × 720 is drawn 5.5 to 7 times as fast with 8 threads and is the same to the last bit. The PNG file is packed in parts by the same threads. From about 640 × 360 on, the bytes of the file changed, but no pixel did.
- **The MIT license.**
- **Bodies touch voxels,** in `cabal_physics`: the shape `Voxels` makes a body of a volume, and `step_with`, `raycast_with`, `spherecast_with` and `overlap_shape_with` take the voxels they need. An edit wakes what lay on the changed place. Pieces of a volume are bodies too: they fall with their own centre of mass and inertia, land on each other and come to rest, and `piece_desc` lets the parts of a body that breaks go on as it moved. `pushes_on` says what weighs on a volume, and where. A `match` on `cabal_physics.Shape` needs a case for it.
- **A physics benchmark,** `cabal_bench`: speed scenes, correctness scenes with limits, and the effect of a late input. The results are in [the status](docs/STATUS.md#physics-in-detail).
- **A judge for pictures,** so that a renderer can be built without a person looking: a path tracer that computes the correct light of a scene, NVIDIA's FLIP comparison, and 23 scenes. `cabal_bench pictures` compares the software renderer with the correct light, `cabal_bench frames` times its stages, and `cabal_bench flip` compares two PNG files. The results are in [the status](docs/STATUS.md#pictures-in-detail).
- **Checks:** fuzzer, smoke test, bit-exact comparison between platforms, CI workflow.
- **CI compiles the Metal shaders** with Apple's compiler, which needs no graphics processor: `scripts/check_shaders.sh`, or `scripts/check.sh shaders`. `cabal_bench shaders` prints their text.

### Changed

- A play test and `sim.expect` fail when something goes wrong in the game, such as a rule whose action can't happen. The answer names the tick, the rule and the sentence. `expect_problems` lists words of the problems that have to occur. `problems` in the answers of `sim.step` and `sim.expect` begins with the tick and has the problems of that run, also those that occurred before.
- Physics sorts contacts into 32 groups that can be solved side by side, not 24. Where a body touches more than 20 others that move, as in the first tick of a collapse, the contacts are solved in another order, and the `physics_hash` is another one. The first tick with 5,000 new pieces takes a fifth less time with 8 threads.
- The event log keeps the last 4,096 touches and 1,024 events of every other kind, so a collapse no longer pushes problems and topics out of it. `sim.events` counts in `dropped` only what was asked for, and `dropped_kinds` names each kind with the number up to which something is missing. The MCP tool `play` lists the problems of its ticks.
- A refused call or a failed batch changes nothing.
- Unknown parameters, wrong types and values out of range are refused. They used to be ignored or replaced by defaults.
- `logic.add_rule` and loading a game refuse a rule whose action would happen to `self` on an event that has none, such as `play_clip` without a `target` on `tick`. Such a rule never did anything.
- `Vec3` parameters need `x`, `y` and `z`.
- A rigid body without a collider falls.
- A named agent's open transaction keeps other writers out.
- `loom.*` leases apply to every method that writes.
- A building that collapses alone gives way twice as fast. A tick always had two parts of a load calculation to give, but one building got only one of them. The mill comes apart 1.3 to 1.7 seconds sooner. The most that a tick calculates is the same as before. Of the stored answers, 38 changed, all from games in which a building gives way.
- `scene.load` checks the whole file before it replaces the world, and holds it to the same limits as calls.
- `sim.events` refuses a cursor from the future.
- `net.receive_input` reports refused packets as errors.
- **A collapse fits into a tick:** one calculation of the loads in a voxel building is spread over 8 calls of `load_step`, and `LoadStep.unfinished` says when there is no result yet. A tick in a collapsing mill takes at most 0.8 ms instead of 8. Joints wear in steps of 8 ticks, so buildings give way in another order, and the hash of a building changes once when it is found to stand. A calculation under way is saved with the game.
- **Columns stand instead of hanging:** a voxel material has a new number `bond_percent`, also in `voxel.set_material`: how well it holds on to another material above or below it when pulled. It is 100 unless somebody says otherwise, as before, and 0 for timber, cast iron and glass in `common_materials`. So a column whose foot is gone falls, and buildings of these materials collapse in another order and with other hashes.
- **A building falls as floors, walls and columns.** What came loose used to be one volume, all five floors of a mill together. Now it divides where timber, cast iron or glass touch another material and at joints that are nearly worn through, and the end of a column no longer stays under its floor. So buildings that collapse leave more and smaller parts, with other hashes. Buildings that stand, and explosions that bring nothing down, are as before.
- **Games with voxels have other hashes,** because their volumes are bodies now, and what comes loose falls and breaks where it lands. Games without voxels keep theirs.
- **Explosions throw pieces:** lumps of 64 voxels or more that `voxel.explode` or the action `explode` breaks off become entities, unless the call says `"pieces": false`, which leaves a plain hole as before.
- **No crumbs:** pieces of one or two voxels that an explosion leaves of a larger lump stay on what they touch, or count as dust. They used to be fragments of their own, 118 of 379 in a brick wall. The same explosion therefore gives other lumps and another hash.
- World hashes start with their version, `w2:`, and are computed six to seven times faster. Every world has another hash than before; the worlds themselves are the same. A recording made before this is refused, with a message that says what to do.
- `voxel.set_material` knows nine building materials by name, such as 'timber' and 'reinforced concrete'. A new material with one of these names takes everything the call leaves out from a table with sources, so the name is enough. The same call used to be refused, or to give a material that carries any load. Materials that a game already has, and those in saved games, keep their values.
- Recordings also compare the physics state after every `sim.step` and `sim.expect` that ran a tick (format version 2).
- **A new physics solver. Bodies move differently than before, so the results of every game with physics have changed, and recordings made before this don't play back.** It takes 4 small steps per tick instead of sweeping many times over one, and finds collisions once per tick. Large scenes run 4 to 14 times as fast, and sleeping bodies cost nothing: see [the numbers](docs/STATUS.md#time-per-tick). It follows the design of [Box3D](THIRD_PARTY_NOTICES.md).
- `ccd` now means: this body also can't pass through *moving* bodies. Static ones hold every fast body, with or without `ccd`.
- `cabal_physics.PhysicsConfig` lost `solver_iterations`, `position_iterations` and `cell_size`. `substeps` is what is left to set: more of them make chains and heavy stacks stiffer.
- Navigation takes the rotation and offset of colliders into account.
- **Screenshots show light as it falls.** Shading uses metal and roughness, walls hold back the light of the sky, surfaces and glowing things light each other, and mirrors show what stands around them. Closed rooms without a lamp are black now. All pixel hashes changed. A picture of 1280 × 720 usually takes 1 to 1.7 times as long as before, and up to 2.7 times when it is full of metal or small pieces; one of 320 × 240 takes 1 to 1.5 times as long in the open, 3 to 4 times in a room, and up to 7 times when it is full of metal. Pictures up to that size send fewer rays where the sky is open. The numbers are in [the status](docs/STATUS.md#pictures-in-detail).

- **`render.plan`** answers with the entities in view, the passes of a frame on a GPU and the bytes they need. `pass_name` and `draw_calls` are gone, and `visible_entities` is in the order of the ids.
- **The experimental GPU renderer** (`cabal screenshot --gpu-experimental`) runs on a new driver for Metal 4 and needs macOS 26. It keeps meshes, materials and instances on the GPU and sends only what changed, and its highlights are as bright as those of the software renderer.

### Fixed

- Ground toward a low sun was up to 40% too dark, and the highlights of metal were too dark or too bright.
- `procedural_materials: false` had no effect on the software renderer.
- Recordings contained no calls.
- `sim.expect` with more inputs than a game has room for was refused in the middle of the run, and the ticks before that stayed. It is refused before the first tick now.
- Fast bodies went through thin static walls unless they had `ccd`.
- A ball with restitution 1 rose above the height it was dropped from.
- Tall stacks of boxes leaned to one side.
- A body that fell asleep on another one went on pushing it, for `pushes_on`, after it had been woken or removed.
- Uneven pieces of voxels on uneven ground rocked for ever instead of coming to rest.
- A piece of voxels that rocked on five or more corners got energy from it, because only four of them were held. It loses energy with every swing now. Games with loose voxels have another `physics_hash`.
- A box or piece that tumbled through the air turned over up to eight times as often as it should, and its angular momentum was 38% off after 60 s. Both are right now. Every game in which something tumbles has another `physics_hash`.
- A game that was saved after an entity had been removed forgot, when loaded, to report that its touches had ended.
- A moving building kept its old weight when the density of its material changed.
- If a moving building was cut, or its material became denser or lighter, before its first tick, the result depended on whether somebody had called `engine.status` in between. A replay of such a session could differ from the original.
- Rough pieces of voxels that were stuck in each other took up to 190 ms per tick. A search for contacts looks at no more than 16,384 pairs of voxel blocks now (`physics_voxel_block_pairs_per_search`).
- Many crashes from extreme numbers, broken files and deep nesting, found by the fuzzer.
- On Linux, SIGTERM killed the HTTP server instead of stopping it cleanly.
- `procedural_materials: false` did nothing in the software renderer. It now draws materials in their average colour, and `capture_preview_draft`, which asks for it, takes less than half the time in a picture full of materials.
- A lamp close in front of voxels lights the room. Its shadow rays went on to the wall behind it, by up to 8 voxels, so the wall shadowed everything.
- A play test whose game isn't found only named the file. Now the error says where such paths start, and which folder below the project has the game, as after `cabal test examples/mill` without `--project`.
- `engine.describe` listed the limit `voxel_load_pieces` twice.
- Pieces of voxels a hundred quadrillion metres away could never part, and searching them for contacts took up to 0.4 s per tick. Voxels touch nothing more than a million kilometres from the origin now (`voxel_touch_distance_m`).
- A box as large as numbers go could touch another in a place that was no number, and the engine then refused the game that it had saved itself. Such a place is no contact now.
- After `sim.rewind` or loading, a body that a rule pushed could get another `physics_hash` than when the game played on: the sign of a zero in its spin was lost. Physics now gets every zero without a sign. Some games have another `physics_hash` than before because of it, and `sim.replay` ends with `ok: false` for older recordings of them; `world_hash` and everything that moves are the same.
- What a rule on a topic, a touch or a button moved went another way in one long `sim.step` than in many short ones, so a ball could fall through a lift in one of them and ride on it in the other. Physics now learns of it at the end of every tick, as it did at the end of every call. A kinematic body that such a rule moves jumps to its place; one that a rule on `tick` moves sweeps there and carries what stands on it.
- `take_hash` read bodies in the middle of a tick, so the same collapse could get two hashes. It writes the hash at the end of the tick now.

### Removed

- `media.audio_probe`, which described sounds that nothing played. `audio.listen` tells what is heard.
- `render.submit_sim` and `render.submit_multipass_sim`, which sent a made-up frame to a simulated GPU. `render.plan` tells what a real frame does.
- Claims in the documentation that the code didn't back: feature parity with Unity and Unreal, formal proofs of the lease protocol, packaging for five platforms.
