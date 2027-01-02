# Roadmap

The aim has two parts:

1. An agent builds, proves and ships a game with Cabal that people want to play.
2. The engine gets more out of the same hardware than others do, in worlds that can be broken: full physics, voxels, and light that follows every hole.

The second part is a goal and not a claim, and today we don't reach it: 1,000 awake boxes in stacks take our physics 0.46 ms on one thread, where [Box3D](research/core-performance.md) needed 0.26 to 0.28 ms for such stacks on the same computer. It was 20 times as long before the new solver. Light bounces in screenshots and in small Metal test scenes. No picture of ours has been compared with that of another engine. [STATUS.md](STATUS.md) says what else is missing. We will claim it for one area at a time, with a benchmark that anybody can repeat.

What we want to be first at is narrower: **a world that breaks at 60 frames per second on a laptop, and that can be replayed, rewound and tested to the last bit.** [Twelve targets](research/targets-and-demo.md#targets) say where we want to lead, where to draw level, and where others stay ahead.

An item is done when its checks pass in CI, its methods are described in `engine.describe`, and its state survives undo, saving and replay. The last column names the spec, or the report and the steps in it. [research/README.md](research/README.md) settles where the reports disagree.

## 1. A building comes down

| | Outcome | Basis |
| --- | --- | --- |
| 1.1 | **Done: physics benchmarks and tests** in the repository, so that every later step has numbers to beat | [physics](research/physics.md), step 0 |
| 1.2 | **Done: a voxel world as data.** An agent describes a building, edits it, blows holes into it, undoes that and saves it | [voxels](research/voxels-and-destruction.md), steps 1 and 2 |
| 1.3 | **New collision and solver.** 1,000 awake boxes take 0.5 ms on one thread. Joints are solved four at a time. The [first tick with 5,000 new pieces](STATUS.md#first-tick-with-5000-pieces) took a median 33.23 ms on one thread and 12.29 ms on eight in fresh processes, against goals of 30 and 12 ms. Taking the fastest of five runs per process on eight threads gave a median of 8.64 ms. | [physics](research/physics.md), steps 1 to 3, 5 and 6 |
| 1.4 | **Done: voxels in the picture,** in both renderers. Screenshots show buildings, holes and pieces, with light that walls hold back. The experimental GPU renderer draws them with a sun and shadows; its light inside of buildings is 3.4 | [voxels](research/voxels-and-destruction.md), step 3 |
| 1.5 | **Destruction.** Explosions break walls, and buildings give way in a running game. What loses its hold becomes a body: it falls, breaks where it lands and breaks what it lands on, and all of that is heard. The [mill benchmark](STATUS.md#speed) averaged 4.2 to 4.5 ms per tick on one thread and 3.0 to 3.3 ms with 8. The [full shift in Load-bearing](STATUS.md#voxel-contacts-during-the-collapse) includes the workers. [One check of five headless runs in a row](STATUS.md#the-12-ms-target) met the simulation budgets on an M4 Max. Later builds still missed 12 ms at times. Frame times with rendering remain unverified. Dust and chips show where something breaks, and a charge bangs. Rays, triggers and characters meet the voxels, and `voxel.check` says beforehand whether something stands; it is right for all 162 simple rooms of the tests. In [three new samples](STATUS.md#known-limits) the search still warned of overload for 5 of 5,000 rooms that were tested. Those five stood after some joints wore. The side that was hit falls first, half a second or more before the far one in most collapses; floors and towers break on the way down, and broken edges are rough. Still to come: **rubble that rests sooner** (all 256 [mill collapses](STATUS.md#known-limits) kept their mass, 202 rested within 15 seconds and the last took 29.4 seconds), a cheaper solver for heaps; edges that give way while a piece rocks on them; new steel that carries only its own weight until something gives | [voxels](research/voxels-and-destruction.md), steps 4 to 7 |
| 1.6 | **A fast state hash** (done) and physics memory that is reused | [core](research/core-performance.md), steps 1 and 2 |
| 1.7 | **Rewind.** Recordings include rewinds. At the default interval, [5,000 freely falling boxes and the first mill collapse](STATUS.md#rewind-memory) each fit 15 seconds in 256 MiB. Repeated restores reuse matching storage. [Batched physics hashing](STATUS.md#physics-hash-during-restore) reduced bytes allocated per restore by 36% with 5,000 boxes. Keeping every restore below 16.7 ms under load remains open. | [demo](research/targets-and-demo.md#how-the-rewind-works), steps 3 and 5 |

**Done when** a play test takes the supports from a building that an agent described, the building comes down, a rewind puts it back up with its old hash, and all three platforms agree on every hash.

## 2. A game you can see, hear and play

| | Outcome | Basis |
| --- | --- | --- |
| 2.1 | **A renderer that measures itself:** time per pass, picture difference, a slow path tracer as the truth. Done for the software renderer, which also draws with several threads: with 8 of them the drawing of 1280 × 720 takes about a sixth of the time, and the same threads pack the PNG file. The new GPU driver has to join the same tables | [rendering](research/rendering.md), step 1 |
| 2.2 | **Done: a new GPU driver** on Metal 4. A frame is a list of passes that Blood checks before the GPU sees it. Without bounced light the mill took 0.7 to 0.8 ms of GPU time at 1920 × 1080, and 3.0 to 3.2 ms in a slow state whose cause isn't known. With it and mirrors it takes 4.3 to 7.9 ms. Rays through the voxels are fast enough for light from probes, not for one bounced ray per pixel. Still to come: coarser voxels for the distance, because 144 mills take 8 to 22 ms | [gpu-renderer](specs/gpu-renderer.md), [rendering](research/rendering.md), steps 2 and 3 |
| 2.3 | **Player.** `cabal play GAME.json` runs a game at its own pace in a window, with keys, mouse, gamepad and sound, records it, and lets agents join over HTTP. On a Mac it ran without a window at 1920 × 1080, and in a window on a display with keys that a program pressed. Still to come: a person at the keys, and every key on the display within three pictures. Sound is played on Macs only | [gpu-renderer](specs/gpu-renderer.md#the-player) |
| 2.4 | **Physics on several cores** gives the same bits as on one. With 8 threads the [wall and pyramid](STATUS.md#solver-comparison) average 4.64 and 2.08 ms (fastest of five runs) against goals of 4 and 2 ms. Let chunks wait only for others that push the same bodies. | [core](research/core-performance.md), steps 4 and 5 |
| 2.5 | **Done: characters** that walk, climb stairs, stand on rubble, fall and get up, with skins and clips from `.glb` files. [Forty workers](../examples/millhands/README.md) find their way through the mill as it breaks. Still to come are moving platforms and people of different sizes | [models-and-animation](specs/models-and-animation.md), [content](research/characters-and-content.md) |
| 2.6 | **Done: sound,** with hits, slides and breaks computed from the physics, `audio.listen` for agents and the check `heard` for tests. On a Mac, `cabal play` lets a game be heard. Still to come: a person who listens and compares with recordings, output on Linux and in browsers, and separate echoes from distant walls. A room already reverberates and walls muffle sounds | [sound](specs/sound.md), [content](research/characters-and-content.md) |
| 2.7 | **Done: interface.** Text, bars, pictures, buttons and menus as entities, which people use with mouse, keys and gamepad and agents read and press without a picture. Still to come: proof on a display, fields to type in, lists that scroll, scripts such as Arabic and Hindi | [interface](specs/interface.md) |
| 2.8 | **More shapes and joints.** Compounds, hulls, triangle meshes, ragdolls, vehicles | [collision](specs/collision.md), [physics](research/physics.md), steps 4 and 9 |

**Done when** a person walks through the building of milestone 1 in a window at 60 frames per second, hears it, and blows it up.

## 3. A world that looks real

| | Outcome | Basis |
| --- | --- | --- |
| 3.1 | **Dense geometry.** Clusters with detail levels, chosen and culled on the GPU | [rendering](research/rendering.md), steps 5 and 6 |
| 3.2 | **Done: textures and materials** of `.glb` files and of the game, on models and on voxels, with another material where something broke. The GPU draws them like the software renderer. Still to come: compressed textures, clear coat and light through thin things | [textures](specs/textures.md), [rendering](research/rendering.md), step 7 |
| 3.3 | **Thousands of lamps,** and shadows redrawn only where something changed. The GPU takes the first 32 lamps today, for direct and for bounced light | [rendering](research/rendering.md), step 8 |
| 3.4 | **Bounced light and reflections** through the bricks of the simulation, without ray-tracing hardware. Done in software. [Small Metal tests](specs/gpu-renderer.md#checks) cover bounced light in rooms and among voxels. Measuring the cost in a full game remains open. Still to come: rays sent straight at the few brightest places, so that a small sunlit spot or glowing thing lights its room evenly. In a dark room of `load_bearing` [about 30% of the error](STATUS.md#pictures-in-detail) is left to that | [rendering](research/rendering.md), step 10 |
| 3.5 | **Air and weather.** Done in software: a sky, haze, sunbeams, dust that is lit, and an eye that gets used to the dark. The GPU draws the same, but a game with haze and sunbeams takes it 10 to 12 ms at 1920 × 1080, and 12 to 14 ms in the slowest hundredth of the pictures. Still to come: haze in 3 ms, smoke, rain, wet ground, and more light around a hole in haze and dust, where it is 15 to 30 % too weak. For the dust of 1.5: a shadow on the ground, checking chip placement on hills and holes on the GPU, and few large clouds in place of many small ones seen from afar | [effects-and-weather](specs/effects-and-weather.md), [content](research/characters-and-content.md), steps 10 and 11 |
| 3.6 | **Detailed surfaces over voxels,** and smooth ground that can be dug and navigated | [voxels](research/voxels-and-destruction.md), step 8 and bet 1 |
| 3.7 | **Large scenes.** Resting entities cost nothing; drawing runs beside the next tick | [core](research/core-performance.md), steps 6 to 8 |
| 3.8 | **Debris, ropes, cloth and water** | [physics](research/physics.md), steps 7, 10, 11 and 13 |

**Done when** a wall is removed and the light in the room agrees with the path tracer within a stated number of frames, at 60 frames per second on an M4 Max, drawn at 1707 × 960 and upscaled to 2560 × 1440.

## 4. The demo: "Load-bearing"

Playable, in real time, built by agents through the public API. [The plan for its second version](specs/demo.md) shows every part of the engine in ten shots, with people in the mill and an agent that joins the running game. The player breaks light into a dark brick mill, takes away its columns and brings it down. Then the player rewinds: the mill stands up again, the same input gives the same collapse and the same hash, and another choice makes it fall another way. At the end an agent reinforces the building until it survives the same attack. The [report](research/targets-and-demo.md#the-demo-shot-by-shot) describes every shot with its budget.

| | Outcome | Basis |
| --- | --- | --- |
| 4.1 | **Done: the mill as data,** with both outcomes as play tests, and films of all shots from the software renderer | [demo](research/targets-and-demo.md#4-build-order), step 4 |
| 4.2 | **The grey mill, playable.** [All seven shots](../examples/load_bearing/README.md) have 18 story tests. Going back is seen, the collapse before is drawn as lines over the new one, the steel shows, and one post brings down only a corner. [The 12 ms budget](STATUS.md#the-12-ms-target) for a collapse tick was met in one check of five runs in a row, without drawing and with little to spare. Later builds still missed it at times. The [shot 4 check](../scripts/check_demo_posts.py) sees all four red posts in wide and tall software renders. Nobody has played it in a window yet. | step 6 |
| 4.3 | **The agent’s part.** The [rescue program](../examples/load_bearing/RESCUE.md) compares reinforcements in private worlds and builds the chosen one in the game. The [offline challenge](../examples/load_bearing/README.md#save-the-mill) lets players compare the trials with their own pick. [Fresh agents](STATUS.md#fresh-agents-save-the-mill) that were told the attack and to use steel, but not how, saved the mill in ten of ten tries. The ten-shot course and its recording still need to show the search | step 8 |
| 4.4 | **Origin of every asset.** The [High Noon Cabal Mac build](../assets/cowboy/README.md) checks its eight models and icon before packaging. CI checks the [68 Load-bearing assets](../examples/load_bearing/README.md#asset-origins) against their source records, hashes and the repository notice. Extend coverage to other packs, tools and licences. | [content](research/characters-and-content.md), step 1 |
| 4.5 | **Content checks.** CI checks the [geometry and scale](../assets/cowboy/README.md#geometry-and-scale) of all eight High Noon models along all three axes. An optional [Load-bearing report](../examples/load_bearing/README.md#tile-seams) measures repeating tile edges. Review the seven misses, extend coverage to other games and check mesh UV seams, overlaps and loudness. | [content](research/characters-and-content.md), step 2 |
| 4.6 | **Surfaces, light, dust and sound** as planned for each shot. For sound: the echo of the hall, walls that muffle, a bang computed from the charge, and more distance between quiet and loud before the main blow | [demo](research/targets-and-demo.md#4-build-order), steps 7, 9 and 11 |

**Done when** `scripts/check_demo.py` and [the three-minute replay](../scripts/check_demo_replay.py) pass for frame times, exact replay on three platforms, pictures, memory, an empty error log and 200 random players without a crash. The replay covers simulation at all five target thread counts. Running it with each renderer remains open. A script can't judge whether the demo is exciting. That takes people.

The demo needs milestones 1 and 2, and 3.2 to 3.5 without rain. A traveller in a storm can follow as a second demo.

## 5. A game you can ship, everywhere

| | Outcome | Basis |
| --- | --- | --- |
| 5.1 | `cabal export` makes a signed macOS app and a Linux build in CI | |
| 5.2 | **Linux** with Vulkan | [rendering](research/rendering.md), step 12 |
| 5.3 | **Browsers,** with a simpler renderer. The [one-thread WebAssembly crew](STATUS.md#webassembly-crew) runs in Node. Browser integration remains open | [rendering](research/rendering.md), step 13 |
| 5.4 | **Multiplayer,** with destruction in it | [multiplayer](specs/multiplayer.md), [voxels](research/voxels-and-destruction.md), step 11 |
| 5.5 | **Streaming** of worlds larger than memory | [core](research/core-performance.md), step 9 |
| 5.6 | **Windows,** as soon as Blood has a toolchain for it | |
| 5.7 | Crash reports with the recording that led there | |
| 5.8 | iOS and Android. Consoles need licensed hardware and partners | |

## Beside all of it: better for agents

[Progress on all twelve targets](STATUS.md#the-twelve-targets) includes the checks for a change to a rule and for a repeatable collapse.

- **Profiling through the API:** time and memory per system and tick. It comes first, because the milestones need it.
- **Answers that an agent can read.** In the [tries with fresh agents](STATUS.md#fresh-agents-save-the-mill) 21 answers were too long. `logic.list_rules` needs a limit and a filter, or a short form with one line for each rule. `find_entities` could list fewer than 1000 by default. `sim.step` should say that it lists up to 256 each of contacts, triggers and touches, and `screenshot` could shorten its list of what can't be seen.
- **Rights:** a token per agent; leases on files.
- **Short clips from `play`,** for motion that one picture can't show.
- **A public benchmark run,** the same tasks with Cabal and with Godot, to find out whether the interface really helps.
- **Public comparisons with other engines,** time beside error, including the ones we lose. Never with Unity, whose [terms](research/targets-and-demo.md#a-comparison-that-is-fair-and-can-be-repeated) appear to forbid it.
- **A judge for drawing code.** An agent rewrites a shader, and a program accepts it only if it is measurably faster and looks the same ([frontier](research/rendering-frontier.md), bet 1).

## Experiments that decide something

Each takes about a day and has a number that ends it. The reports describe them.

| Question | Decides |
| --- | --- |
| How many rays per second cross the voxel grid on an M4 Max? | the light in 3.4 |
| Does a detailed mesh over a voxel wall show gaps where the wall breaks? | how buildings look in the demo |
| Can bounced light be rebuilt every frame, without a history? | which light cache we build |
| Do opaque points draw leaves and rubble better than triangles? | plants and debris in 3.5 and 3.8 |
| Does a restore during a collapse take less than a frame, and do 15 seconds fit into 256 MB? | how the rewind in 1.7 works |
| How much of the world does a late input change? | how large a collapse multiplayer can carry |

## Not planned

- **A visual editor to rival Unity's.** The interface for people is the player, the viewer and their agent.
- **Hardware ray tracing as a requirement.** It may become an option.
- **Neural networks in the frame, or pictures finished by a generative model.**
- **Simulation on the GPU.** Different GPUs give different results.
- **An asset store.**

## Accepted risks

- **Blood as a dependency.** It is pre-release and has no Windows toolchain. The version is pinned.
- **One test machine for the GPU.** All budgets are for an M4 Max. Other GPUs follow with 5.2.
