# Status

As of 0.1, December 2026. **Cabal is not yet a replacement for Unity or Unreal.** It is a tested simulation engine with an unusually good interface for agents and a large gap in presentation: drawing on a GPU and platforms.

## Compared with Unity and Unreal

| Area | Cabal today | What is missing |
| --- | --- | --- |
| Agent interface | 195 described methods, 19 MCP tools, stdio and HTTP, errors that say how to fix the call | |
| Verification | play tests with conditions per tick, recordings, undo of the whole engine, going back up to 15 seconds, bit-identical results on three platforms | |
| Several agents at once | leases, named agents, messages | tokens per agent, leases on files |
| Game logic | rules as data, behavior trees; Blood code for games that link the engine | a scripting language for games that don't |
| Physics | boxes, spheres, capsules, planes, five kinds of joints, continuous collision, sleeping, capsules on legs that walk over steps and rubble | compound shapes, convex hulls, triangle meshes, vehicles |
| Rendering | software renderer for screenshots: metal/roughness, shadows, light that bounces and that walls hold back, mirrors, bloom, a sky, haze with sunbeams, an eye that gets used to the dark and in which light scatters | proof that a person can play in a window: [`cabal play`](specs/gpu-renderer.md#the-player) for Macs draws games on the GPU, but [nobody has played in it yet](#a-game-in-a-window). Timings of a window with [bounced light, mirrors and chips](specs/gpu-renderer.md#checks), which ran on a hidden screen only; clouds and weather |
| Models | `.glb` geometry, materials and textures (PNG and JPEG), and materials that an agent makes from pictures of the project; drawn in software: see [the spec](specs/textures.md) | textures and glass have run on [one GPU](specs/gpu-renderer.md#checks), an M4 Max. Morph targets, compressed textures, other formats |
| Animation | clips, eases and springs on properties, inverse kinematics; models with joints and clips from `.glb`, drawn in software; state machines with mixes, layers, markers and smooth transitions; entities that hang on a joint; feet that stay where they stand, on stairs, slopes and rubble; hands that take, carry and hold things; figures that fall as bodies on joints and get up | many figures at once on a GPU: one has been drawn there, [as in software](specs/gpu-renderer.md#figures) |
| Sound | recordings that entities, rules and calls start, with distance, direction, groups and fades; hits, slides, steps and breaks and rubble computed from the physics; walls that muffle, rooms that echo, and the time that sound takes; `audio.listen` and the check `heard` for agents and tests; on Macs out of the speakers with `cabal play` | output on Linux, in browsers and in the Mac demos; music that changes with the game; streaming long files |
| Input | keys, mouse and gamepad set a game's inputs, by a mapping in the game file | touch, more than one gamepad, changing the keys while playing |
| [Interface in the game](specs/interface.md) | text with values of the game, bars, pictures, buttons and menus, laid out alike at every size; mouse, keys and gamepad in `cabal play`; `ui.tree` and `ui.press` for agents, checks for play tests | a look at it on a display, fields to type in, lists that scroll, scripts such as Arabic and Hindi |
| Navigation | ways for people over floors, stairs, rubble and buildings of voxels, on several levels, which follow what breaks; people who make room for each other; a one-level mesh and crowds of points | walkers of several sizes in one game, ladders, jumps, ground on things that move |
| Ground | hills from a recipe or a 16-bit picture, up to 4 million cells, rivers, roads, yards, holes and four materials. Bodies and walkers meet the surface. Patches change detail with distance. Undo, saving and rewinding keep the ground | automatic paths over hills, moving stationary objects with an edit, measuring the ground on a GPU |
| [Valley](../examples/valley/README.md) | planted prefabs with collision, wind from the tick, trees that fall after a hard strike, smoke in haze, sparks and leaves, and a flight that hands control to a walker | trunks have box colliders and crowns have none. Visible emitters and wind require a fresh scene each tick in the player |
| Destructible worlds | buildings of voxels from recipes; edits; explosions that throw lumps, also from rules; layers as text, rays, loose parts; buildings that give way under their weight, whose floors, walls and columns fall, break where they land, and come to rest in [a heap of rubble that has all their mass](specs/rubble.md); characters, triggers, rays and rules that meet voxels like any other body; checks that tell a play test how much still stands; undo, saving, recordings. Screenshots show loose rubble with broken surfaces, scattered pieces and flying chips, plus dust and chips where something broke | GPU frame code includes loose rubble and its flying chips, checked on the CPU only. [Chip spray](specs/gpu-renderer.md#checks) passed on a house. Terrain placement still needs a hardware test. The darkest dust was too light on 2026-12-25; its shader has changed since, and that wasn't measured again |
| Multiplayer | rollback, replication and packet code, tested in simulation | matches through the API, a network transport |
| Platforms | engine: macOS arm64, Linux x86-64 and arm64. Demo games: macOS and browsers | Windows, iOS, Android, consoles, signed builds |
| Editor | a small macOS viewer | most of an editor |

## WebAssembly crew

With Blood 0.0.19, `python3 scripts/build_wasm.py --test` builds freestanding WebAssembly and runs it in Node. Run `blood pkg fetch` first and put `wasm-ld` on PATH or set `BLOOD_WASM_LD` to its path. Ubuntu 24.04's default Clang 18 rejects the generated LLVM instructions. CI selects Clang and LLD 20 for this step. To build a compatible workspace entry point, use `python3 scripts/build_wasm.py ENTRY -o build/game.wasm`.

The [crew](ARCHITECTURE.md#several-cores) ran shuffled stages at widths 1–16 on one thread. In the same WebAssembly instance, `cabal_painter` matched the serial renderer pixel for pixel at 640 × 540 and produced identical PNG bytes in three parts.

In Node, `CrewHands` and `ShuffledHands` matched the serial physics reports and state hashes for eight steps of a wall hit by a ball and 128 steps of a pyramid that slept and woke. The test changes requested widths between steps and restores physics memory halfway through each scene. Browser integration and full game saves remain untested in WebAssembly.

## Asset origins

CI checks [Load-bearing's 68 assets](../examples/load_bearing/README.md#asset-origins) and seven Python source files against recorded SHA-256 hashes. It also checks the GLB generator tags, the Millhands figures and shared sounds, and the repository MIT notice. This offline check runs without regenerating files. It cannot establish authorship or separate rights for individual assets.

The High Noon Cabal Mac build checks [nine inputs](../assets/cowboy/README.md) against the recipe, the project's MIT notice and recorded SHA-256 hashes before replacing a bundle. The tests cover missing files, changed bytes and assets outside the manifest. The licence record relies on the project declaration. Individual authorship and separate rights for each asset remain unverified. Other games and the browser version have no such packaging check.

CI also checks the [geometry and scale](../assets/cowboy/README.md#geometry-and-scale) of the eight static models. All 4,316 position entries were finite and all 5,328 triangles had valid indices and nonzero area. All 24 dimensions were within 10% of their recipe targets. The tests caught both a 20% stretch and a 20% shrink on each axis of each model. The check covers single-node meshes and leaves seams, winding and placement untested.

The optional [Load-bearing tile report](../examples/load_bearing/README.md#tile-seams) found seven of 40 axis comparisons at or above 1.5 times the ordinary neighbour step. Planks, plaster and stone missed along Y in both colour and normal maps. The stone normal map also missed along X. Some tile edges coincide with board or masonry joints. The report does not decide whether a seam is visible in play.

## The twelve targets

The [roadmap](ROADMAP.md) uses [twelve targets](research/targets-and-demo.md#targets). These are separate tests. Tick times exclude drawing. The [window measurements](#a-game-in-a-window) are from 2026-12-25 and predate the latest lighting, terrain and chip passes. On 2027-01-01 [seven games ran on a hidden screen](specs/gpu-renderer.md#checks) with the current code. None of them has terrain, so no time of a game on a GPU includes it.

| Target | Evidence and remaining gap |
| --- | --- |
| 1. Even frames | The complete demo still needs CPU and GPU frame times, with 99% within 16.6 ms, 99.9% within 20 ms, none above 33 ms and no new pipelines after the first frame. Its first 600 ticks, while the mill rises, [took 12.7 ms on the GPU](specs/gpu-renderer.md#checks) on a hidden screen, 15.2 ms in the slowest hundredth, where [its own budget](specs/demo.md#what-it-may-cost) is 8 ms. `cabal play --replay` with `--bench` can play the whole demo, time its pictures and count those pipelines. On 2027-01-01 that happened on the GPU for the first time, and no pipeline was made after the first picture. Another program was computing then, so the times of that play can't be compared with the targets. The headless check below measures simulation ticks. |
| 2. Same result everywhere | [Three minutes of Load-bearing](../examples/load_bearing/README.md) matched at every tick with 1, 2, 4, 8 and 14 threads on an M4 Max. CI compares this headless replay to the same reference on three platforms, alongside 721 checks at 1 and 8 threads. A recorded shift also ends the same with pictures prepared but not drawn, and [with pictures from the GPU](specs/gpu-renderer.md#checks) on an M4 Max, in three plays. CI has no GPU to repeat that. |
| 3. Rewind and rollback | [Packed snapshots](#rewind-memory) keep 15 seconds with 5,000 freely falling boxes or the mill collapse. All 300 restores fit one frame in the latest comparison, and so do all [447 rewinds of random players](#random-players-for-three-minutes). Earlier runs under load exceeded 16.7 ms. Copying 1,500 boxes and simulating eight ticks took 6.35 ms while landing and 5.91 ms at rest on one thread (B10), within 8 ms. |
| 4. Change to proof | `scripts/check_proof.py` times one process from launch to a rule firing at tick 600. The budgets are 3 s for Load-bearing and 1 s for 1,000 resting entities. |
| 5. Agents finish correct work | [Rescue trials](../examples/load_bearing/RESCUE.md) exercise a specific program. [Fresh agents](#fresh-agents-save-the-mill) that were told the attack and to use steel, but not how, saved the mill in ten of ten tries. The five-run comparison with Godot and its ten-point lead target are untested. |
| 6. Light follows a hole | [First Light](../examples/mill/README.md#first-light) checks brightness and a sunbeam. It does not measure whether 90% of the reference change appears in one frame or within eight with history. |
| 7. Solver speed | In [paired runs](#solver-comparison) the pyramid averaged 6.27 ms on one thread and 2.13 ms on eight (targets 9.5 and 2 ms). The wall averaged 4.74 ms on eight, worst 6.00 ms (targets 4 and 8 ms). |
| 8. Destruction | [The 12 ms target](#the-12-ms-target) was met in one check of five headless shifts in a row, with little to spare. Later builds still missed it at times. [Isolated trials](#voxel-contacts-during-the-collapse) also show little margin at tick 6,177. If the player presses L for the loads during the collapse, [six ticks usually take longer than 12 ms](#showing-the-loads). With [random players](#random-players-for-three-minutes), 32 of 200 had ticks that stayed above 12 ms in three repeats. Since physics and rubble do less work it is 17, and the slowest tick takes 14.7 ms. In the [mill trials](#known-limits), all 256 collapses conserved mass and 54 took longer than 15 seconds to reach first rest. |
| 9. Size and start | The release CLI including the player is 15.8 MB on this Mac, below 25 MB. The demo had its first picture after 1.77 s on a hidden screen, and after 0.32 s the next time. In the three plays of the whole demo it took 0.41 to 1.33 s. In a window that is unmeasured. Its [own budget](specs/demo.md#what-it-may-cost) is 2 s, tighter than the 3 s target. |
| 10. Geometry | No result for one million instances and 300 million source triangles in 2.2 ms. [144 mills](specs/gpu-renderer.md#voxels) took 8 to 22 ms in an earlier test. |
| 11. Lamps and bounced light | The GPU path takes 32 lamps. The targets are 4,096 in 2.4 ms and bounced light in 2.2 ms. The [small Metal comparisons](specs/gpu-renderer.md#checks) passed on an M4 Max, last on 2027-01-01. At 1920 × 1080 bounced light and mirrors together [took 2.9 to 6.0 ms](specs/gpu-renderer.md#checks) in seven games, so the second target is missed. |
| 12. Breadth | [Seven example projects and two standalone games](../README.md#example-games) exercise different features. The [platform and feature table](#compared-with-unity-and-unreal) lists unsupported areas including export, multiplayer transport and additional collision shapes. |

## Fresh agents save the mill

The target is at least 8 of 10 tries in which an agent with only the public description reinforces the mill, and the play test judges. **On 2027-01-01 it was 10 of 10,** with claude-opus-5-6 in Claude Code 2.1.358 and the engine of revision 577b7f5. Each agent had the engine's MCP tools and nothing else. The ten attacks, the wording of the task and the limits were committed before the first counted try, and no try was repeated. One pilot with another attack came before and doesn't count. It also saved the mill. [How the tries work](../examples/load_bearing/FRESH_AGENT.md) and how to repeat them stands next to the script.

| Seed | Charges | Saved | Top of the tower | Steel | Calls | Refused | Too long |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 13 | yes | 24.0 m | 273.3 t | 42 | 0 | 3 |
| 3 | 8 | yes | 24.0 m | 283.4 t | 37 | 0 | 1 |
| 4 | 8 | yes | 24.0 m | 68.3 t | 40 | 0 | 3 |
| 5 | 9 | yes | 24.0 m | 523.5 t | 57 | 0 | 2 |
| 7 | 11 | yes | 24.0 m | 174.9 t | 34 | 0 | 2 |
| 8 | 8 | yes | 24.0 m | 868.6 t | 40 | 0 | 2 |
| 9 | 15 | yes | 24.0 m | 321.5 t | 44 | 1 | 2 |
| 11 | 15 | yes | 24.0 m | 291.4 t | 38 | 0 | 2 |
| 12 | 16 | yes | 24.0 m | 427.0 t | 44 | 0 | 2 |
| 13 | 9 | yes | 24.0 m | 350.2 t | 42 | 1 | 2 |

Without steel the mill falls under each of these attacks. What the result doesn't say:

- **The agents knew more than the public description.** The task told them that sixteen posts in four rows carry the mill, with a charge at each, which charges go off and when, that steel in the mill saves it and the game has that steel, and how the result is judged. They had to find out alone how the engine works, where the posts stand, how steel is put in and how to test it.
- **The agents didn't save steel.** The task sets no limit. All ten put steel at all sixteen posts, also where the charge doesn't go off. Against attack 0 the mill also holds with 16.3 t from the [program written for this task](../examples/load_bearing/RESCUE.md). The agent used 273.3 t.
- **They could try the attack first.** All ten tested their steel against it in the running engine and then put the game back.
- It is one model, one building and one kind of attack. No other model was tried.

"Too long" are answers that the engine gave and Claude Code didn't pass on, 21 in all: ten times `logic.list_rules` with 289,733 characters, eight times `find_entities` without a filter, twice `sim.step` and once `screenshot` without the picture. The agents found another way each time. The engine refused two calls.

## The shift in Load-bearing

[Load-bearing](../examples/load_bearing/README.md) has forty people at work in the hall. The horn opens the cart entry, the charges wait until everyone is clear, and after a successful reinforcement the shift goes back inside. [The evacuation check](../examples/load_bearing/check_shift.py) drops brickwork across the main door, puts two people beside the lever, and checks that all forty take the cart entry. In the recorded course both ways are open. The presses run here and in [Millhands](../examples/millhands/README.md). The winches and hoists run in Millhands alone.

In shot 4 the player briefly holds L before the last workers are clear, then holds it again. The second look used to stay in the yard. At course tick 5,400 the software renderer saw none of the red gauge on C2 and only 19% of C3. The crane now flies through the door again before the first charge. [The shot 4 check](../scripts/check_demo_posts.py) found all four red gauges fully visible, with a gap between each pair, at ticks 5,400, 5,460 and 5,509 in both 960 × 540 and 540 × 960 frames. This checks the active camera in software. The view in a window remains untested.

The [one-thread measurements](../examples/load_bearing/README.md) met the 4 ms work median and 2 GB memory budgets. All [60 rescue trials](../examples/load_bearing/RESCUE.md) with the default pool held and matched their predictions within 30 seconds at load 3.8 to 6.1. At higher loads earlier runs missed the deadline. The rescue proof now repeats the same fracture pattern across different waits for the answer.

The [offline challenge](../examples/load_bearing/README.md#save-the-mill) keeps every design and its pictures for comparison. Seeds 28 and 33 produced 18 and 22 designs respectively. Both winning mills matched the predicted voxel hash after the attack. The browser shows recorded results from the native engine.

During a collapse, so many bodies can change at once that physics stops using its spatial trees for queries. The walkers then share a list of body bounds. Each downward sweep checks nearby bodies in the original order. Planes always qualify, and the filter allows for the corners of rotated voxel volumes. Follow-up rays still use the whole world.

`python3 scripts/check_demo.py build/cabal_cli --compare build/old --runs 3` compared cf1e202 and 1d0452a on a 14-core Mac with one simulation thread and no drawing. The release builds alternated who went first every 60 ticks. Both hashes agreed on all 9,558 ticks in each run. Timings include the call and its hashes.

| Run | Host load | Ticks over 12 ms before → after, out of 1,719 | Slowest before → after | Slowest simulation tick after |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 2.2 | 2 → 0 | 12.140 → 11.477 ms | 6,177 |
| 2 | 2.0 | 2 → 0 | 12.571 → 11.530 ms | 6,177 |
| 3 | 1.8 | 2 → 1 | 12.136 → 12.512 ms | 6,520 |

Taking each tick's best time across the runs, the slowest collapse tick fell from 12.122 to 11.477 ms. The work median went from 1.712 to 1.710 ms, the collapse median from 7.579 to 7.590 ms and the 99th percentile excluding rewinds from 9.922 to 9.925 ms. The best times hide the delay at course tick 7,346 in run 3.

To isolate the two recurring slow ticks, we saved the course four ticks before each one, restored it and ran three warmup ticks before timing the fourth. No inputs change in these intervals. In 100 alternating pairs per tick (cf1e202 and 1d0452a), both hashes, contact counts and mass by material matched. Total mass was 7,814,998.96 kg. The filter helped at 6,094. At 6,177 the two builds split the wins evenly.

| Simulation tick | Contacts | Median before | Median after | Faster with filter |
| ---: | ---: | ---: | ---: | ---: |
| 6,094 | 834 | 12.110 ms | 11.188 ms | 100 of 100 |
| 6,177 | 442 | 11.818 ms | 11.843 ms | 50 of 100 |

Earlier changes to contacts and synchronization (581eb8c to 0b5a0a0) reduced the work median from 1.830 to 1.716 ms and the slowest collapse tick from 12.495 to 11.927 ms using the best time at each tick. A single run alongside the CLI smoke tests still missed four times. The runtime now walks entities and bodies in ID order and skips a final scan when navigation already synchronized the bodies. It still checks after a rewind.

Five other experiments changed voxel contact searches and rubble handling on 1fd0b9b. None consistently improved the worst tick. In a repeat trial a small brick index and vectorized box tests lowered the 99th percentile from 10.331 to 10.131 ms, but the worst tick rose from 12.517 to 12.646 ms. The index cost another 64 KiB per worker. These experiments stayed out of the engine.

On the integrated release build (80de07c), `scripts/check_demo.py` found the same world and physics hashes at 173 checkpoints with one and eight threads. All 100 rewinds reached the same ending. Median restore time was 4.3 ms, the slowest 49.3 ms, against a 16.7 ms frame budget. Peak memory without graphics was 415 MB with one thread and 315 MB with eight. All 200 random players ran 400 ticks from one of six starting places without a crash, reported problem or fall out of the world. Three minutes of each player found [four problems, which are repaired, and many slow ticks, of which 177 are left](#random-players-for-three-minutes).

### The 12 ms target

This is the present status. The other sections hold the measurements behind it. [The check](research/targets-and-demo.md#when-is-the-demo-finished) asks for five runs in a row on mains power with no tick above 12 ms.

**Met once, without drawing, on one computer and with little to spare.** Build `4b0ea58` passed [five runs in a row](#projecting-voxel-columns), recorded on 2026-12-29, on an M4 Max with one simulation thread, at a load of 1.99 to 2.44. The slowest ordinary step took 11.871 ms, the slowest during the collapse and its replay 11.574 ms.

**Not yet reliable.** No later build has a five-run check recorded here. In five paired comparisons recorded on 2026-12-30 the newer builds had [7](#building-rewind-checkpoints), [0](#recording-the-collapse), [15](#children-of-a-shared-parent), [0](#looking-up-rubble-supports) and [1](#writing-bodies-back-and-following-rubble-supports) collapse and replay steps above 12 ms, out of 5,157 to 8,595 each. In the last of these, one step of 6,876 took 12.005 ms.

**Missed in other ways of playing,** both measured on 2027-01-01. If the player [presses L during the collapse](#showing-the-loads), six ticks usually take longer than 12 ms. Among [200 random players](#random-players-for-three-minutes), 177 ticks are still above it, 137 of them in the ruin, and the slowest takes 14.7 ms.

**Not measured:** the whole demo with pictures.

### Voxel contacts during the collapse

A pair of voxel blocks can separate on the first axis tested. The contact search now assigns a score as it tests each axis, avoiding a 120-byte pattern fill on this Mac. Closed faces and inactive edges keep their old scores. Axis order, margins and tie breaking are unchanged.

We compared release builds of `7eccfaf` and `2183f06` on a 14-core M4 Max using the same Load-bearing scene and script from `1586682`. Run `python3 scripts/check_demo.py build/cabal_cli --compare build/old --runs 3` with both binaries in the scene checkout. The script uses one simulation thread and alternates the order every 60 ticks and between runs. Times include the call and both hashes, which matched at all 9,558 ticks each time.

| Run | Host load | Collapse median, ms | Worst collapse, ms | Over 12 ms out of 1,719 |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 2.4 | 7.678 → 7.634 | 11.834 → 11.451 | 0 → 0 |
| 2 | 2.9 | 7.706 → 7.661 | 12.853 → 11.543 | 1 → 0 |
| 3 | 2.8 | 7.698 → 7.661 | 11.742 → 11.489 | 0 → 0 |

The single miss in the earlier build was at simulation tick 6,403. Tick 6,177 ran faster on all six appearances, including replays. Its median fell from 11.656 to 11.467 ms. The first step after the second rewind, course tick 7,542 in shot 6, took 15.481 to 15.666 ms with the new build. It falls outside the collapse and replay interval.

In a separate test we restored four ticks before 6,177, advanced three ticks and timed the fourth. Over 100 alternating pairs, median wall time fell from 12.005 to 11.878 ms and median CLI CPU time from 11.517 to 11.401 ms. Wall time exceeded 12 ms in 51 trials before and 22 after. The worst time after was 12.625 ms. The full shifts met the target on this machine, but the repeated trials still show little room for delays.

### Recording the collapse

Even without drawing, the mill records a still every fourth tick so it can play backwards. In a one-thread release of `8d72a00`, simulation ticks 6,350 through 6,500 took a median 10.175 ms on those ticks and 9.347 ms on the others, including replay. A separate probe measured 0.643 ms per still. Rubble marking took 0.037 ms **in total** over the 76 fourth ticks.

The engine now reads a root entity's transform directly without allocating a list of ancestors. Counting allocations during simulation and both hashes through course tick 7,540, this saved 8,174,623 calls (13.8%) and 523 MB of cumulative allocation. Peak resident memory showed no consistent change.

In three paired release runs against `8d72a00`, all 9,558 step replies matched each time. Total time for the shift fell by 0.50%, 0.24% and 0.40%. Over 5,157 collapse and replay steps the median moved from 7.666 to 7.661 ms and the worst from 12.122 to 11.924 ms. The fourth ticks in the interval above showed no clear speedup. In 64 repeats of four steps starting at each of 6,176, 6,424 and 6,488 after restoring and advancing three ticks, 8 of 768 steps exceeded 12 ms before and 11 after.

### Looking up rubble supports

When a contact list is at least as long as the list of bodies in a rubble ground, the engine builds a temporary table with one 32-bit index per body. Each lookup checks the full entity ID and falls back to binary search on a miss. The table lasts only for that support calculation.

In two paired one-thread probes against `88bf831`, the median saving per support calculation in simulation ticks 6,350–6,500 was 10–11 µs before physics and 11–13 µs for the picture. A separate comparison checked the ordered supports, hanging IDs and all fields of 251,682 flying chips, including the position and time bits.

Three paired release shifts matched all 9,558 step replies each time. Collapse time fell 0.77%, 0.98% and 0.67%. This whole-step difference exceeds the measured saving in support lookup alone. Neither build exceeded 12 ms during those collapses. Repeating ticks 6,421–6,480 sixteen times gave 2 misses before and 3 after, with worst times of 16.628 and 15.489 ms. CLI CPU stayed below 11 ms in that comparison. Two copies of the old release also missed 4 and 6 times in 32 repeats.

### Writing bodies back and following rubble supports

The runtime borrows each moved body's link until it has built the replacement. In the arm64 release CLI this removed two 456-byte copies per update. The rubble support walk counts outgoing edges by body instead of sorting them. It still reports hanging bodies in body order. For a nonempty graph, two temporary arrays hold an eight-byte offset per body, an eight-byte end offset and a four-byte target per directed edge. A two-body joint fixture took 16 ns longer per ground build. A 512-body chain saved 5.1 µs.

We compared both changes together against `ce9cec9` on a 14-core M4 Max, reversing clean build order and alternating one-thread processes. With the `scripts/check_rewind.py --ticks` workload, median paired CLI CPU time fell 2.91% with 1,000 awake boxes and 3.74% with 5,000 across 224 calls of 30 ticks per scene. Switching every four calls gave 2.46% and 3.36% savings. On six mill heap starts (west 43 and east 21, 110, 46, 120 and 23), 21 of 24 fresh pairs used less CPU, with a median saving of 1.28%. Peak RSS medians were 60.49 and 60.91 MiB.

Four paired Load-bearing shifts matched all 38,232 step replies and both hashes. Total CLI CPU fell 0.28% over the full shifts and 0.61% during collapse and replay. The median collapse round trip fell from 7.765 to 7.720 ms. Of 6,876 collapse steps per build, two exceeded 12 ms before and one after. The slowest collapse steps took 12.194 and 12.005 ms. In a separate check of seven four-step windows repeated 24 times, 36 of 672 steps exceeded 12 ms before and 26 after.

### Walking ground after rewind

When rebuilding navigation tiles, the engine skips layers of upright voxel volumes above the highest possible floor, a step and the walker's height, allowing another 60 mm for joining solids. The mill has 256 layers. The rebuild now reads the lowest 64 in each column. In a separate check after rewind, both builds found 88,477 walkable spots across 360 tiles.

We repeated the comparison above with `8402c9e` and `61c0e61`, starting a fresh process for each shift. A repeated query on unchanged ground skips the rebuild. Both hashes matched on every tick. The one-minute host load ranged from 2.2 to 2.7. The table gives medians across three runs, including the call and hashes for each step.

| Steps in shot 6 | Before, ms | After, ms |
| --- | ---: | ---: |
| Second rewind, 7,541 | 8.899 | 8.893 |
| First step after rewind, 7,542 | 15.372 | 14.884 |
| Four steps, 7,540–7,543 | 30.041 | 29.596 |
| Sixteen steps, 7,535–7,550 | 66.870 | 66.604 |

The four-step total fell in each run. The sixteen-step total rose by 0.209 ms in one run. Tick 7,542 still exceeded 12 ms in all three runs. It also measures the load on the posts. During collapse and replay, two ticks exceeded 12 ms before the change and one after, at course tick 6,938 (13.076 ms).

### Post loads after rewind

The board in shot 6 checks how much weight the posts carry. When two bricks meet, columns with the same materials and damage on both sides contribute equally to the strength of the joint. The engine now computes that contribution once per group, rounds it as before and multiplies by the number of selected faces. The comparison covers the full depth because bonds can extend past the middle of a brick.

We compared `ff1fa7d` with `3310a1d` in three fresh shifts with the same scene and method as above. One-minute host load at the end of each run ranged from 2.0 to 3.0. Both hashes matched on all 9,558 ticks in every run. Separate checks matched all 15 gauges and the full joint reports through edits, rollback and two rewinds.

| Steps in shot 6 | Median before, ms | Median after, ms |
| --- | ---: | ---: |
| Second rewind, 7,541 | 8.670 | 8.777 |
| First step after rewind, 7,542 | 14.775 | 13.202 |
| Four steps, 7,540–7,543 | 29.258 | 27.687 |
| Sixteen steps, 7,535–7,550 | 65.960 | 64.260 |

Both windows improved in all three pairs. Both builds stayed below 12 ms on all 5,157 collapse and replay ticks. The slowest took 11.353 ms before and 11.402 ms after. Outside the three rewinds, only tick 7,542 exceeded 12 ms. It still rebuilds navigation tiles and solves the structure. These timings apply to the mill. Columns with different materials or damage still require individual calculations.

### Level floors and empty tiles

Navigation now builds empty tiles and uniformly flat floors directly. On mixed ground it checks a whole patch for level support and headroom before skipping the individual neighbour checks. The patch must include the full margin around the walker. Steps, edges and low ceilings still use the general search.

At course tick 7,542 the mill rebuilt 187 tiles. Of these, 95 had a single flat floor. Together the two shortcuts avoided 28,228 of 47,071 neighbour searches. A separate diagnostic compared all 10,146 tiles built through this tick with the previous algorithm. Spot order, tight spaces, links and area numbers matched.

We compared `930b90d` and `6d61566` on the same M4 Max and `1586682` scene as above. Each pair started two fresh release processes on one simulation thread. Both hashes matched throughout each 9,558-tick shift. Host load ranged from 2.95 to 4.35 at the end of each pair.

| Steps in shot 6 | Median before, ms | Median after, ms |
| --- | ---: | ---: |
| Second rewind, 7,541 | 9.075 | 9.066 |
| First step after rewind, 7,542 | 13.419 | 11.861 |
| Four steps, 7,540–7,543 | 28.354 | 26.753 |
| Sixteen steps, 7,535–7,550 | 65.346 | 64.126 |

The first step and both windows improved in all three pairs. The slowest first step took 11.968 ms. Across the three shifts the number of ordinary steps above 12 ms fell from four to zero out of 28,665. Collapse medians rose by 0.002 to 0.037 ms.

We then ran five consecutive 10,800-tick shifts on AC power without drawing, with a fresh release process and one simulation thread each time. Every tick matched the recorded hashes. The table shows elapsed milliseconds per call, including the hashes. The last two columns exclude the three rewinds in each run.

| Run | Host load | Tick 7,542 | Worst collapse | Worst rewind | Worst ordinary tick | Ordinary ticks above 12 ms |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 2.19 | 12.348 | 11.905 | 9.288 | 12.348 | 1 |
| 2 | 2.16 | 11.769 | 11.696 | 8.897 | 11.769 | 0 |
| 3 | 2.32 | 12.198 | 11.808 | 9.014 | 12.198 | 1 |
| 4 | 2.34 | 11.909 | 12.590 | 9.154 | 12.590 | 1 |
| 5 | 2.09 | 12.010 | 11.571 | 9.076 | 12.010 | 1 |

All 15 rewinds met 16.6 ms. Across 53,985 ordinary ticks, 4 exceeded 12 ms, so this build missed the five-run target. These measurements exclude rendering.

### Projecting voxel columns

When rebuilding navigation tiles, a solid brick fills eight layers in each cell it overlaps. For a column of up to 64 layers, consecutive cells with identical layers now share the calculation of solid spans. The engine still stores each cell's spans in the original order. A diagnostic comparison through tick 7,542 found the same bits and spans in all 38,188 projections.

We compared `e52b2dc` and `4b0ea58` on the same M4 Max on AC power with the `1586682` scene. Each of five pairs used two fresh release processes with one simulation thread and no drawing. The first process alternated every 60 ticks and between runs. Both hashes matched all 10,800 ticks in each pair. Times include each step's RPC and hashes.

| Steps in shot 6 | Median before, ms | Median after, ms |
| --- | ---: | ---: |
| Second rewind, 7,541 | 8.812 | 8.763 |
| First step after rewind, 7,542 | 11.798 | 11.508 |
| Four steps, 7,540–7,543 | 26.395 | 26.082 |
| Sixteen steps, 7,535–7,550 | 63.155 | 62.533 |

Tick 7,542 improved in all five pairs. Its worst time fell from 11.833 to 11.633 ms. Each longer window improved in four pairs. The control stayed within 12 ms on every step. The new build exceeded 12 ms once in 54,000 steps, at collapse tick 6,488 in the first run (12.126 ms). That step took 10.787 to 10.987 ms in the other four runs. The cause of the delay is unknown.

We then ran the same release binary five times in succession on AC power, starting a fresh process each time without alternating builds. All 54,000 ticks matched the recorded hashes. The one-minute host load ranged from 1.99 to 2.44. Each timed call includes the step and both hashes.

| Check across five headless runs | Calls | Slowest, ms | Course tick | Budget, ms |
| --- | ---: | ---: | ---: | ---: |
| Ordinary steps | 53,985 | 11.871 | 7,542 | 12 |
| Collapse and replay, included above | 8,595 | 11.574 | 7,250 | 12 |
| Rewinds | 15 | 9.428 | 7,541 | 16.6 |

Tick 6,488 and its replay at 7,314 took at most 10.954 ms. In a separate check we restored four ticks earlier and timed the fourth step in 100 pairs per location. Neither build exceeded 12 ms. At 6,488 both wall-time medians were 10.833 ms. The small differences changed sign with the order of the builds.

These five runs met the simulation budgets on this M4 Max. The slowest ordinary step left 0.129 ms to spare. The [full frame test](research/targets-and-demo.md#when-is-the-demo-finished) still needs rendering and presentation timings.

### Showing the loads

While L is held or the board is open, rules measure the loads of the mill and colour the gauges. The engine now keeps the calculated loads until something changes that they depend on, also across a rewind. Before, each look calculated the mill twice. At the racks, each of about 179 colour changes in a tick also posed the carriers and their crates again.

We compared `150e627` and `e965957` on the same M4 Max on AC power, with one simulation thread and no drawing. Each of five pairs per row used two fresh release processes that took turns. The collapse had ten pairs: five pressed L on every even tick and five on every odd one. Both hashes matched on every step of the course, the collapse and the ruin. The random player reached the same final state in both builds. One-minute host load at the start of a pair ranged from 1.8 to 4.5. Times include each step's RPC and hashes.

| Steps | Above 12 ms before → after | Slowest before → after |
| --- | ---: | ---: |
| The 52 steps of the recorded course that measure the loads | 0 → 0 of 260 | 11.593 → 5.772 ms |
| Random player 2 at the racks, 300 ticks | 49 → 0 of 1,500 | 17.5 → 5.4 ms |
| The ruin right after loading, L held for 130 ticks | 0 → 0 of 650 | 11.444 → 11.132 ms |
| Collapse and replay, 5,518 to 7,540, steps with a press of L | 220 → 52 of 10,110 | 14.862 → 13.011 ms |
| The same stretch, steps without a press | 0 → 0 of 10,120 | 11.941 → 11.672 ms |

Course tick 7,542, the first after the second rewind, took 5.4 to 5.8 ms.

**The 12 ms target is still missed when L is pressed during the collapse.** The mill has just changed there, so its loads have to be calculated once, on top of a tick that already takes 8.9 to 11.3 ms. At six simulation ticks the median of ten presses is above 12 ms. Ticks 6,086, 6,095, 6,096 and 6,424 exceeded it in one or two of ten.

| Simulation tick | Median without a press | With a press, before | With a press, after | Above 12 ms after |
| ---: | ---: | ---: | ---: | ---: |
| 6,085 | 8.920 ms | 14.265 ms | 12.138 ms | 7 of 10 |
| 6,089 | 9.683 ms | 14.001 ms | 12.153 ms | 9 of 10 |
| 6,090 | 9.739 ms | 13.738 ms | 12.009 ms | 5 of 10 |
| 6,093 | 10.047 ms | 13.710 ms | 12.162 ms | 8 of 10 |
| 6,094 | 10.995 ms | 14.354 ms | 12.827 ms | 10 of 10 |
| 6,177 | 11.347 ms | 12.496 ms | 12.110 ms | 8 of 10 |

In the five pairs over the whole course we also pressed L at 25 selected steps of the collapse and its replay. The slowest of these took 13.780 ms, at tick 6,094 of the replay. The first tick of the ruin after loading took between 10.5 and 11.2 ms. Its ticks that don't measure the loads took up to 10.7 ms.

### Random players for three minutes

On 1 January 2027 we let 200 random players loose on `f9af565` for 10,800 ticks each, on the same M4 Max on AC power and without drawing:

```sh
python3 scripts/check_demo.py build/cabal_cli --player-ticks 10800 --time-players all
```

Six players at a time ran first. Then each ran alone, in calls of one tick with one simulation thread, and ended in the same hashes. One-minute host load was 3.6 at the start and at most 6.1 while ticks were timed. All of it took 81 minutes.

**The target is missed.** It asks for no crash, no refused rewind and no tick above 12 ms. 177 ticks are still above 12 ms, 137 of them in the ruin, timed before release builds used full link-time optimization. No player crashed or fell out of the world, and the refused rewinds are repaired.

On `f9af565` the game went back 447 times, and two more rewinds were refused. Four players met a problem. There, each comes back at the same tick with `--players 1 --seed SEED --player-ticks TICK`. In all four the engine refused what a rule asked for, and the cause lay in the game's rules. All four are repaired:

| Seed | Starts at | Tick | Problem | Cause | Repaired in |
| ---: | --- | ---: | --- | --- | --- |
| 119 | the mill with steel in it | 4,429 | "Play again" is refused | G and "Play again" were pressed before the same tick. Both went back, only the first counted, and the press of the button was lost. | `7f73d3e` |
| 173 | the mill with steel in it | 4,946 | the same | the same | `7f73d3e` |
| 36 | the menu | 446 | a second `build` is refused | "Start" was pressed twice before one tick, and its rule didn't ask whether the game was still in the menu. | `f326ff3` |
| 116 | the racks | 2,328 | a carrier can't let go of a crate | The place was 1.62 m from the shoulders, and the carrier reached 1.6 m. The carrier stood 0.34 m above the floor, and the rule takes anything below 0.4 m for the floor. The crate dropped beside the rack. Carriers now put a crate down up to 1.85 m away. The furthest that the rules ask for in this game is 1.84 m. | `e6a5715` |

With these repairs and `28b4821`, all 200 players ran 10,800 ticks again, without timing. None crashed, met a problem or fell out of the world, no rewind was refused, and the game went back 447 times.

On `f9af565`, of 2,159,553 timed ticks in which the game didn't go back, 1,336 took longer than 12 ms, in 44 players. Of the 447 in which it did, six took longer than 16.6 ms. We repeated the stretches with these ticks three times, one player at a time, at a load of 1.4 to 3.3, and took the best time of each tick. The fourth column is after `28b4821` and the last two are after `2370f17`, which are described below:

| Ticks above the limit | One run | Best of three | After the repair | With less work | Slowest of them |
| --- | ---: | ---: | ---: | ---: | ---: |
| Loads measured while the mill broke, in the same tick or the one before | 43 | 36 | 34 | 20 | 14.7 ms |
| Other ticks of a collapse | 110 | 61 | 59 | 20 | 12.6 ms |
| The ruin after the end screen, four players | 1,163 | 1,005 | 969 | 137 | 14.2 ms |
| Loads measured in a mill that isn't falling | 17 | 14 | 1 | 0 | |
| Other ticks | 3 | 1 | 1 | 0 | |
| The game goes back, limit 16.6 ms | 6 | 3 | not timed again | 0 since `98f4698` | 14.3 ms |

Ticks near the limit come and go. In the repeats on `f9af565`, 111 others of the four players in the ruin had a best time above 12 ms, at most 12.7 ms.

**In the ruin,** seed 134 alone had 671 of the slow ticks. These four players start at the racks and bring the mill down with people inside. What is left is 673 to 949 bodies. In samples of five stretches on `f9af565`, physics took 56% of the time: 27% to find contacts and 20% to solve them and the joints. Keeping the navigation up to date took 7.7%, and laying down rubble 7.4%.

Much of the heap stays awake. In seed 134 at tick 2,200 it was 478 of 888 bodies, of which 383 moved slower than the 0.05 m/s below which a body may sleep. In seed 8 at tick 5,640 it was 634 of 741, and 297 of them as slow. Bodies that touch fall asleep only together. A few limbs, chain links or pieces that stir keep many others awake.

**In the mill that isn't falling,** the loads were the smaller part. In samples of four such ticks of seed 116, measuring them took 17% of the time and the check `has_way` 58%. Four rules called "on firm ground" ask every 20 ticks whether each climbing person has a way out, and each time the engine collects and sorts all spots of the goal. Every 60 ticks that falls on a tick that measures the loads. Since `28b4821` these rules check the person's position first. All 173 hashes of the recorded course and all 1,391 of seeds 116 and 134 stayed the same.

We then timed the stretches again in which these rules run in a slow tick, in 26 players, one at a time, best of three, at a load of 1.8 to 2.8. Ticks of the table in which the rules don't run keep their time from `f9af565`:

- In the mill that isn't falling, all seven such ticks fell below 12 ms, from at most 13.5 to at most 8.7 ms. One tick of seed 195 stays above, in which the rules don't run.
- In the ruin, 92 of 134 stay above 12 ms instead of 128. The slowest takes 15.6 instead of 19.0 ms.
- During a collapse it makes no difference. The three ticks fewer are within what repeats vary.
- In 3,065 other ticks of the same stretches, the median was 11.0 ms both times, and 782 instead of 778 were above 12 ms.

Seed 116 isn't in these numbers, because it plays on differently since its crate reaches the shelf. All its 10,800 ticks were timed three times, and the slowest took 10.7 ms.

**Since `2370f17` physics and rubble do less work for the same result.** They used to calculate things again that hadn't changed, or that were thrown away:

- What lies on solid ground is traced down through the rubble once, not for each point that pushes.
- A capsule finds its stretch nearest to a box with a sixth of the looks.
- A navigation tile and a pair of bodies take only the voxels in their reach. A brick is cut into boxes again only if it or a neighbour changed.
- A joint calculates its directions once each time its bodies have moved, not in each round of the solver.
- Physics usually compares only the entities that were written since it last heard of them, not all of them.

On `2370f17` we timed the stretches again with the 1,064 ticks that were left, in all 27 players, one at a time, best of three, at a load of 2.0 to 6.8. Now 177 of them are above 12 ms, in 17 players, and their median fell from 12.8 to 11.1 ms. The stretches have 4,261 ticks, and none of the others was above 12 ms. To compare, the engine of `f9af565` ran once in between: 1,029 of the 1,064 were above 12 ms.

All 200 players ran their 10,800 ticks on both engines without timing. The hashes of the world and of physics were the same at all 139,423 places where we compared them, and no stored hash changed. With eight threads, seven players ended up the same at 4,874 places.

In the ruin, 1.1 to 1.45 ms of each of these times isn't the tick but the call around it, mostly for the two hashes that it returns.

Five more changes kept every hash but gained at most 0.07 ms on average, and stayed out: remembering gaps between bodies, sorting out what stands only when it is needed, a bit per brick for what is filled, picking boxes without a branch, and inlining 14 small functions.

**Full link-time optimization makes the slow ticks in the ruin shorter.** Release builds use it since `739abf9`. We tried it earlier, on `2370f17`, and timed 4,363 ticks of the ruin in the games of seeds 8, 62, 86 and 134. Each build played one player at a time, once, and the load was 2.1 to 2.6 at the end of each run. The build without it ran just before and again about five minutes later:

| 4,363 ticks of the ruin | Without, before | With | Without, after |
| --- | ---: | ---: | ---: |
| Mean | 9.89 ms | 9.55 ms | 9.88 ms |
| Ticks above 12 ms | 242 | 136 | 230 |
| Ticks above 14 ms | 8 | 2 | 4 |
| Slowest | 14.8 ms | 14.2 ms | 14.9 ms |

These are single runs, so they can't be compared with the best of three above. Nothing else has been timed with it: not the collapse, not the rewinds, and not the 177 ticks. All other times in this section are from builds without it.

**Since `98f4698` no rewind of these players takes longer than a frame.** The tick that goes back used to free all stills that nobody will see again at once: the up to 122 of the last way back, or those of the film if this way isn't shown. In the 37 slowest rewinds that took 3.2 ms on average and up to 4.7 ms, mostly for bricks, next to the tick itself with 6.3 ms on average and up to 10.8 ms. Putting the state back took less than 1 ms. Now these stills wait, and each later tick frees one. Best of three, one game at a time, both engines in turns:

| Rewind | `f9af565`, earlier | `2370f17` | `98f4698` |
| --- | ---: | ---: | ---: |
| Seed 62, tick 1,944 | 18.3 ms | 17.2 ms | 14.0 ms |
| Seed 100, tick 4,237 | 17.7 ms | 16.2 ms | 11.8 ms |
| Seed 118, tick 2,030 | 17.5 ms | 16.9 ms | 13.4 ms |

Each of the 447 rewinds was also timed once while all other games stood still. The median was 3.75 ms and the slowest 14.3 ms. The hashes were the same again at all 139,423 places.

A tick that frees one of them takes about 0.035 ms longer, for some 120 ticks after the game went back. The ticks close to the limit didn't get slower: in 800 of them, four rounds of three runs each found 48 to 58 ticks above 12 ms with the old engine and 48 to 56 with the new one. The mean was 0.01 ms lower.

The price is memory. We let four of the players go back twice within two ticks, once in the middle of the collapse and once just after it. At most 241 stills then waited, with at most 84.2 MB besides the voxels. The film, the last way back and the waiting stills together never took more than 86 of the 128 MB that they may take. The heap had up to 342 MB in use, and up to 136 MB more than with the old engine, but each time less than before going back.

The recorded course ran in the same command and had two ticks above 12 ms, at most 12.7 ms. Repeated alone three times, its slowest tick took 11.2 ms.

## What is tested, and how

| Check | Covers |
| --- | --- |
| 2,350 unit and property tests | every Blood package and application |
| `scripts/build-cowboy-mac-app.sh --audit-only` and `test_audit_assets.py` | nine packaging inputs and 13 tests of the origin checks |
| `check_cowboy_meshes.py` and `test_cowboy_meshes.py` | eight High Noon models and 15 tests covering geometry, scale, transforms and malformed files |
| `audit_load_bearing.py` and `test_audit_load_bearing.py` | 68 assets and 14 tests of source records, file integrity and unsafe paths |
| `test_load_bearing_seams.py` | 12 tests of texture coverage, PNG decoding and edge measurements. The report on the real tiles is optional. |
| `check_proof.py` | checks the event at tick 600 in both projects and reports elapsed time. CI runs each once. |
| `smoke_test.py` | the finished binary over stdio, HTTP and MCP, with eight agents at once |
| `check_determinism.py` | 721 answers of six sessions checked against the same file with 1 and 8 threads, computed sounds and hazy pictures included. 38 cover the course of [load_bearing](../examples/load_bearing/README.md) |
| `check_demo_replay.py` | all 10,800 ticks of Load-bearing, including 1,242 ticks after the last shot. Each of 180 reference digests covers 60 consecutive pairs of world and physics hashes and their tick numbers. |
| `check_demo_pictures.py` | a recorded shift of Load-bearing, 9,558 ticks with its three rewinds, ends with the same hash in `cabal replay` and in `cabal play --replay --no-gpu`. The second prepares a picture of 320 × 180 for every tick: camera, what is seen, materials. Nothing draws it, so the GPU isn't covered; the stage `shift` of `gpu_runs.py` does that by hand. |
| `check_unknown_fields.py` | a field that doesn't exist is refused at every kind of place that the example games have, and a game of the first version still loads |
| `check_saves.py` | 16 moments of a collapse, 8 of an evacuation and 6 of a roll down hills: saved there and loaded into another engine, the game goes on with the same hashes |
| `fuzz_engine.py` | random and hostile calls; undo, saving, replay and going back restore every hash |
| `check_air_shader.py`, `check_chip_shader.py`, `check_ray_shader.py`, `check_light_shader.py`, `check_cell_shader.py`, `check_probe_shader.py`, `check_mirror_shader.py`, `check_light_frame.py` | the text of the shaders for haze, sky, eye, chips, rays of light, what they find, how light goes on from there, how pixels get it, what haze throws back and what mirrors show, run on the processor and compared with the software renderer. The last one runs the passes of a whole frame, with buffers of the sizes that the GPU gets |
| `check_collapse_sound.py` | fifteen collapses, heard from the yard or as the game's camera hears them: from the first piece that falls to the last large hit no 50 ms are more than 12 dB quieter than the half second around them, unless [next to nothing lands](specs/sound.md#a-collapse) |
| `check_ground_shader.py` | compares terrain shaders with software on the CPU, covering patch corners, cracks, materials, shade and layers |
| `fuzz_files.py` | damaged pictures, heights, models, figures with joints and clips, sounds, fonts and saved games: no crash, and a refused file changes nothing |

CI runs all of these on macOS arm64, Linux x86-64 and Linux arm64.

## Time from a rule change to proof

`python3 scripts/check_proof.py build/cabal_cli --compare build/old --runs 5` alternates two release builds on one thread. It starts a fresh process, loads the game, installs a rule, waits for its event on tick 600 and checks the final world hash. The smaller case uses 1,000 named entities with transforms and no rigid bodies. CI checks correctness and reports the time because the runner load varies.

| Scene | Median before (e2f8b58) | Median after (80de07c) | Worst after | Goal |
| --- | --- | --- | --- | --- |
| Load-bearing, load 23–24 | 963 ms | 602 ms | 606 ms | 3 s |
| 1,000 resting entities, load 23–24 | 74 ms | 27 ms | 27 ms | 1 s |
| Load-bearing, load 62–64 | 2.717 s | 2.195 s | 2.623 s | 3 s |
| 1,000 resting entities, load 62–64 | 174 ms | 62 ms | 139 ms | 1 s |

All five trials per row on the 14-core Mac finished within budget and the hashes agreed. These results measure the API. The player already skipped the two intermediate hashes. Now `sim.expect` also skips them and still returns the final world hash. Rules that only ask whether data matches no longer format that data as a message.

## Rewind memory

To check the full window and the frame budget on the current build, run both commands with a one-thread release CLI. The script starts the CLI with `--threads 1`.

```sh
python3 scripts/check_rewind.py --strict build/cabal_cli
python3 scripts/check_rewind.py --strict --mill build/cabal_cli
```

Strict mode fails if the engine drops any of the 31 checkpoints spaced 30 ticks apart, exceeds the 256 MiB history charge or takes more than 1/60 second for any of 100 timed restores per scene. It reports memory and timing failures separately and lists each missed tick and duration. The timings include both hashes and the pipe round trip. Every restore must match both checkpoint hashes. The boxes also replay from the oldest checkpoint. The mill check uses the scene and recorded inputs in the checkout running the script. Record that revision and host load along with the CLI revision. A pass on a lightly loaded machine leaves the under-load goal open.

Without `--strict`, comparisons allow older builds to keep only the newest part of the window and report frame misses without failing on timing. The separate `--ticks` comparison measures steps and captures, so it cannot be combined with `--strict`.

With the CLI and Load-bearing scene from `a5d607f` on an M4 Max, all 300 strict restores passed. The slowest took 2.657 ms in the mill. In a separate check with a second one-thread CLI restoring the same scene at the same time, the slowest of the 600 requests took 2.960 ms. One-minute load averages during those paired requests ranged from 4.5 to 7.8. This did not reproduce the earlier heavy-load misses.

Run `python3 scripts/check_rewind.py build/old build/cabal_cli` with release builds. Each scene has 5,000 named entities. Either 1,000 or all 5,000 are boxes falling freely without contacts. At 60 ticks per second, a checkpoint every 30 ticks gives 31 states from tick 0 through 900. Both hashes agreed between builds at every checkpoint and after replay from the oldest state each build kept.

| Awake boxes | Build | Seconds kept | Charged bytes | Live heap change | Median restore | Slowest of 100 |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 1fd0b9b | 8.5 | 256,967,856 | 257.3 MB | 2.32 ms | 5.39 ms |
| 1,000 | 4b824ad | 15 | 66,103,656 | 68.7 MB | 1.09 ms | 4.42 ms |
| 5,000 | 1fd0b9b | 7 | 265,019,880 | 274.2 MB | 4.19 ms | 11.80 ms |
| 5,000 | 4b824ad | 15 | 198,039,656 | 202.0 MB | 2.99 ms | 54.35 ms |

The engine charges up to 268,435,456 bytes (256 MiB) using [deterministic sizes](ARCHITECTURE.md#undo-save-record). The live heap change measures the bytes freed when rewind is turned off, using macOS `heap -s`. It includes allocator rounding and incidental changes. The whole process also holds the game, undo and other data.

The one-thread timings include the API call, both hashes and the pipe round trip on a busy 14-core Mac. One of the 100 restores with 5,000 boxes exceeded the 16.7 ms budget in the packed build. In a separate check at one point in the Load-bearing collapse, 100 rewinds led to the same ending. The median was 3.15 ms, seven exceeded a frame and the slowest took 80.66 ms. These checks overlapped on the host.

To sample the collapse at different ticks, run `python3 scripts/check_rewind.py --mill build/old build/cabal_cli`. In shot 4, both builds produced identical world and physics hashes at all 31 checkpoints from tick 5,730 through 6,630. The old build retained 30 checkpoints (14.5 seconds, 283.3 MB of live heap). The packed build retained all 31 (15 seconds, 193,849,317 charged bytes and 211.7 MB of live heap). All 100 restores per build matched both hashes and took less than a frame in this run. Median and maximum times were 3.20 and 9.36 ms before, 2.37 and 6.26 ms after.

### Repeated restores

Restoring a checkpoint now [reuses matching storage](ARCHITECTURE.md#undo-save-record). In the box tests, alternating between two checkpoints took 27 allocations per restore, down from 5,125. With 5,000 awake boxes the total allocated per call fell from 12.36 MB to 4.58 MB including temporary buffers and both hashes. The runtime test checks that a restore stays below 100 allocations in these scenes.

The same commands compared release builds 79abb33 and cf1e202. Both kept all 31 states, matched both hashes and used the same amount of live heap. All 100 restores per scene per build stayed below 16.7 ms. The mill median changed by less than 0.01 ms.

| Scene | Live heap change | Median before | Median after | Slowest before | Slowest after |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1,000 awake | 68.7 MB | 0.997 ms | 0.777 ms | 1.244 ms | 0.936 ms |
| 5,000 awake | 201.5 MB | 1.884 ms | 1.679 ms | 2.541 ms | 2.290 ms |
| Load-bearing | 211.7 MB | 1.563 ms | 1.554 ms | 2.941 ms | 3.063 ms |

`python3 scripts/check_rewind.py --ticks build/old build/cabal_cli` checks the cost between restores. Each scene gets 112 paired calls of 30 ticks without history and 192 pairs of captures at the same tick. The engines alternate who goes first. All replies matched. With 1,000 awake boxes, ordinary ticks took 0.5380 and 0.5458 ms respectively, a 1.38% increase by median paired ratio. With 5,000 awake, the change was −0.31%. Capture times rose 0.12% and 0.70%. A separate three-run comparison of the full shift matched both hashes at all 9,558 ticks, with work medians of 1.689 and 1.700 ms using each tick's best time.

### Physics hash during restore

The physics hash now takes the same bytes in 256 KiB batches. The runtime test measures total bytes allocated inside a restore, including temporary buffers for both hashes. With 5,000 awake boxes the total fell from 4,583,160 to 2,925,688 bytes (36% less), still in 27 allocations. With 1,000 awake the change was from 2,183,160 to 2,061,688 bytes.

The commands above compared one-thread release builds of `98d5e5d` with and without the physics hash change in isolation. Each run measured 100 restores per scene per build. The second run reversed the build order. Times include the pipe round trip.

| Scene | Median before, ms | Median after, ms | Worst before, ms | Worst after, ms |
| --- | ---: | ---: | ---: | ---: |
| 1,000 awake | 0.752 / 0.758 | 0.767 / 0.750 | 0.927 | 0.907 |
| 5,000 awake | 1.614 / 1.631 | 1.555 / 1.557 | 1.953 | 1.968 |
| Load-bearing | 1.548 / 1.553 | 1.498 / 1.580 | 3.066 | 2.905 |

Both hashes matched. Both builds kept all 31 checkpoints for 15 seconds with the same charged bytes and live heap change. Only the 5,000-box median improved in both runs. With `--ticks`, the paired changes in ordinary tick time were −0.26% and −0.44% for 1,000 and 5,000 awake respectively. Capture times rose 0.32% in both scenes. All restores stayed within 16.7 ms on this 14-core M4 Max at one-minute load averages of 2.1–2.8. The earlier misses under heavy load remain open.

In two separate trials we alternated builds on each restore and measured CPU time in the CLI process using macOS `proc_pid_rusage`. The 5,000-box CPU medians fell from 1.595 and 1.639 ms to 1.546 and 1.575 ms. In the mill they fell from 1.634 and 1.659 ms to 1.609 and 1.638 ms. These measurements include the server’s RPC work. For the slowest call in each trial and scene, wall time exceeded CLI CPU time by less than 0.05 ms. These runs tell us little about delays on a busy host.

A final run compared the combined solver and hash changes against the same solver with the previous hash. All 300 restores with the new hash matched both reference hashes and stayed below 16.7 ms. The slowest took 0.894 ms for 1,000 boxes, 1.811 ms for 5,000 boxes and 2.942 ms for the mill.

### World hash scratch during restore

The world hash skips the temporary slot index for each empty component store. With 5,000 named entities and either 1,000 or 5,000 awake boxes, index allocations fell from 13 to 5 per hash, from 260,104 to 100,040 bytes. In Load-bearing shot 4 they fell from 15 to 13, saving 9,208 to 10,920 bytes per restore. These savings also applied once per ordinary step request. Repeated captures allocated the same amount as before. A world using every component type still needs all 16 indexes.

These figures measure cumulative allocations during one call. Peak resident memory for the whole mill session rose by about 1.5% in both release comparisons, from 463.9 to 470.9 MB and from 465.0 to 472.2 MB. The sessions included scene setup, restores, steps and captures. The measurements do not isolate the cause of the increase.

We compared two clean one-thread release builds per version against `588a07b` on a 14-core M4 Max, reversing launch order and alternating calls. Across 200 paired restores per scene the median round trips in milliseconds were 0.765 → 0.766 for 1,000 awake, 1.582 → 1.579 for 5,000 and 1.629 → 1.600 for the mill. Both hashes matched and the history charges were unchanged. The timing differences were small and varied with call order. The separate `--strict` checks above kept all 31 checkpoints and met the frame budget on all 300 restores. The earlier misses under load remain open.

### Body synchronization between checkpoints

The runtime keeps each moved body's slot while sorting parents before children. It can then read the body directly without searching for its ID again. The slots last only until the runtime has written the poses and velocities back to the entities.

We compared clean one-thread release builds with and without this change against `7df6888` on a 14-core M4 Max. With `scripts/check_rewind.py --ticks`, median time per tick fell from 0.5452 to 0.5075 ms for 1,000 awake boxes and from 2.9079 to 2.7291 ms for 5,000. Median paired changes were −7.02% and −6.19% across 112 pairs of 30-tick calls per scene. Repeated captures at the same tick cost 0.44% and 1.33% more across 192 pairs per scene.

In two separate trials with checkpoints every 30 ticks, reversing launch order and alternating calls, the median paired time for 30 ticks fell 6.87% and 7.02% respectively. Total time for the 900-tick Load-bearing collapse window rose 0.68% and replay time fell 0.64%. All 600 paired restores matched both hashes and stayed within one frame. Checkpoint charges were unchanged. One-minute load averages at the start and end of these trials ranged from 2.5 to 5.2. The earlier heavy-load misses remain open.

### Children of a shared parent

Taking a checkpoint first synchronizes bodies with the world. In `1d94c0a`, checking for root entities added a second parent lookup for children. With 4,000 awake boxes in groups of ten under 400 non-physics parents, repeatedly replacing one checkpoint took 4.01% longer than in `8d72a00`. In a separate probe, synchronization went from 0.464 to 0.494 ms while copying the state stayed at 0.229–0.230 ms. Four 900-tick runs with checkpoints every 30 ticks slowed by a median 1.04%.

The engine now keeps the first eight handles in a local array and uses a vector only for longer chains. The transform still composes from the root down. A separate probe counted 13 allocations during checkpoint synchronization, down from 4,013, saving 256,000 bytes per request. With the same 30-tick calls as in `scripts/check_rewind.py --ticks`, ordinary ticks fell from 2.837 to 2.693 ms and repeated checkpoint requests from 0.774 to 0.728 ms. These paired one-thread release runs used 5,000 entities, with the parents in the slots immediately after the children and offset by (1, 3, 2) metres.

All eight 900-tick windows with history were faster across two clean build orders. The first four improved by a median 5.03%. In reverse order `1d94c0a` took 5.68% longer. Against `8d72a00` the median improvement was 4.70% across three pairs, with both builds charging 166,047,656 bytes for 31 checkpoints. With 1,000 children the median improvement against `1d94c0a` was 4.85%. In three pairs at each of two, five and nine levels above 1,500 moving children, the median improvements were 4.31%, 2.91% and 3.48%. With no parents, ordinary ticks changed by −0.95% for 1,000 boxes and +0.46% for 5,000.

Across five paired Load-bearing shifts, all 47,790 step replies matched. The median collapse time changed from 7.584 to 7.586 ms. Of 8,595 collapse and replay steps per build, 1 exceeded 12 ms before and 15 after. The 15 misses occurred in two 60-step blocks in different runs. In separate repeated four-step windows near the collapse peaks, 6 of 1,536 steps missed before and 5 after. Two copies of the unmodified release also showed clustered delays, with 5 and 14 misses in 1,920 steps each when repeating ticks 6,421–6,480.

### Building rewind checkpoints

The engine copies present components directly into columns in entity ID order. This avoids building a temporary row for every entity and sorting each entity's custom data keys twice. The public snapshot still builds rows. Tests compare the encoded snapshots and check that the packed example includes every component.

We compared clean one-thread releases against `7c9d002` on the same Mac. With `--ticks`, median time per ordinary tick changed from 0.5113 to 0.5131 ms for 1,000 awake boxes and from 2.7274 to 2.7313 ms for 5,000. Replacing a checkpoint at the same tick took 0.9020 → 0.2819 ms and 1.2695 → 0.6207 ms respectively.

With checkpoints every 30 ticks, six pairs of fresh sessions gave these median paired changes over 900 ticks, including hashes and the pipe round trips.

| Scene | Elapsed time | CLI CPU time | Faster sessions |
| --- | ---: | ---: | ---: |
| 1,000 awake | −3.50% | −3.53% | 6 of 6 |
| 5,000 awake | −1.22% | −1.22% | 5 of 6 |
| Load-bearing collapse | +0.02% | +0.02% | 3 of 6 |

In the mill, replacing the checkpoint at tick 6,640 used 8,618 allocations, down from 12,732. Over the whole 900-tick window this saved 19.85 MB of cumulative allocations, only 0.38% of the total. In two paired trials per scene all 600 restores matched both hashes and fit one frame. Checkpoint charges and sampled live heap with history agreed. Peak RSS rose by up to 6.6 MB across these sessions, which also included replay and clearing history.

Five pairs of full Load-bearing recordings matched every step reply, including both hashes, on all 9,558 ticks. The comparison alternated 60-tick sections and kept only one section of replies at a time. Collapse ticks over 12 ms numbered 1, 0, 0, 0 and 6 before, and 0, 0, 6, 0 and 1 after. The worst individual times were 13.0795 and 13.0545 ms. Taking each tick’s fastest time across the five runs brought those maxima to 11.410 and 11.450 ms.

## Speed

Measured on a 14-core Apple silicon Mac, release build, one thread unless it says otherwise.

| What | Time |
| --- | --- |
| Physics tick, 1,000 boxes in stacks | nothing asleep, 0.5 ms at rest but awake, 0.7 ms at worst while landing |
| Physics tick, 2,000 boxes in one heap | 4.8 ms falling, 2.4 ms after 5 s, nothing once asleep |
| Physics tick, a wall of 10,000 bricks breaking | 13 ms, 16 ms at worst; 5.3 and 7.2 ms with 8 threads |
| `sim.step` of one tick, 5,000 entities without physics | 0.5 ms |
| `sim.rewind`, 5,000 entities of which 1,000 are awake boxes | [0.777 ms median](#repeated-restores) |
| One ray or ball sent into a world of 100, 1,000 and 10,000 bodies | 0.2 to 0.3, 0.25 to 0.6 and 0.35 to 1.3 µs; 160 rays down in one tick 0.03, 0.05 and 0.1 ms ****** |
| Physics tick, 1,000 boxes on a floor of voxels | 0.5 to 0.6 ms, as on a floor that is one box |
| Physics tick, a voxel mill under fire, 256 pieces as bodies | 1.7 ms, 4.7 ms at worst |
| Tick with 100 figures of 64 joints that walk with their feet on the ground | 0.9 ms; [more numbers](specs/models-and-animation.md#cost) |
| Tick with 100 figures that leave a mill of voxels, each on their own legs | 1.2 ms, 1.9 ms when all set out at once, 1.7 ms at worst after a wall has gone ***** |
| Sound, 64 moving recordings; with a wall before each and the echo of a hall | 0.12 and 0.19 ms *** |
| Sound, 64 bodies that ring at 32 frequencies each; with a wall before each and the echo of a hall | 0.58 and 0.69 ms, 0.71 ms at worst *** |
| Sound, 256 hits in every tick | 1.2 ms, also at worst *** |
| Sound, 1,024 sources, 256 hits, 32 breaks and 32 sliding bodies in every tick | 1.6 ms *** |
| Working out walls and rooms for a listener in the mill, per tick: in the hall while it stands and while it falls, and in the yard | 0.07 and 0.16 ms, 0.03 and 0.14 ms; at worst 0.3 ms. For the first listener, or after a jump, 0.2 ms, in single ticks up to 0.9 ms *** |
| `audio.listen` instead of `sim.step`, 1,000 boxes landing, and the mill example collapsing | 0.2 and 0.85 ms more per tick, up to 0.6 and 1.3 ms when most happens, and under 1 ms once per call *** |
| Interface of 200 elements with 2,172 letters at 1920 × 1080, in software | 0.02 ms to lay out, 2.3 ms to draw, 0.12 ms more the first time **** |
| Tick with 200 texts that show a value of the game | nothing that can be measured; 0.04 ms if a rule watches all of them **** |
| Picture 320 × 240, 100 objects with 111,000 triangles, shadows (scene `hundred-objects`) | 15 ms, 5 ms with 8 threads |
| Picture 1280 × 720, same scene | 77 ms, 13 ms with 8 threads |
| Calls over HTTP, 8 agents | about 13,000 per second |
| Explosion of 4 m radius in a voxel house, 28,000 to 143,000 voxels of 10 cm removed, with undo and hash | 0.2 to 0.4 ms * |
| Loose parts after it | under 0.1 ms * |
| Loose parts after a cut through a whole storey, 750,000 voxels come off | 1.3 ms * |
| Largest explosion allowed, 12.8 m radius, 6,300 bricks changed | 9 to 10 ms * |
| Explosion of 3 to 4 m radius in a voxel mill, with lumps, loose parts and up to 64 new volumes | 0.4 to 0.8 ms * |
| Loads in the mill, 1.7 million voxels and 11,400 joints, per tick | nothing while it stands, 0.4 to 0.5 ms while it collapses, below 2 ms at worst, 3 ms in the first tick after it was built * |
| 256 blows on that mill, or on a floor of it that lands, in one tick | up to 0.9 ms, nothing below 1 m/s * |
| The mill collapsing and landing, with every blow, in the library alone, per tick | 0.3 ms, 1.9 ms at worst * |
| The mill collapsing in the running engine, per tick, one and ten at once | 3.8 and 6.3 ms, 12 and 51 ms at worst; it takes 8 and 50 s of play until the last joint holds. Three quarters of the time in the slow ticks of ten mills goes into physics * |
| Undo state and world hash of 1,000 entities, without voxels and with 100 MB of them | 0.2 ms both times * |
| `voxel.explode` in that game, as a plain hole and with lumps that become entities | 0.2 and 0.8 ms * |
| Writing and reading a saved game with that house, stored as its recipe | 0.5 ms and 28 ms * |
| The same with 100 MB of voxels, 18 MB as a file | 73 ms and 83 ms * |
| [The mill example](../examples/mill/README.md), a million voxels, from the first charge until all is at rest, whole engine per tick | with one thread in the west 4.5 ms, 9.6 ms at worst, for 16 s; in the east 4.2 ms, 9.1 ms at worst, for 14 s. With 8 threads 3.3 and 3.0 ms, 6.2 ms at worst ** |
| The same with a state stored for `sim.rewind` at every tick | 0.2 ms more, and 2.6 to 2.8 MB each ** |
| `sim.rewind` into the middle of it | 0.4 ms ** |
| The mill standing, per tick | 0.03 ms, 0.9 ms once, when its loads are calculated for the first time ** |

The pictures are measured with `cabal_bench frames`, without packing the PNG file.

\* `cabal_voxel_bench`, the last four rows `cabal_voxel_bench engine`, the one above them `falling`, and the two above that `blows` and `fall`, best and median of 5 runs, on a machine busy with other work.

\*\* `cabal_voxel_bench game examples/mill/mill.game.json west`, best of 5 runs on the same busy machine. A third argument says how many ticks lie between two stored states.

\*\*\* The first four rows `cabal_sound_bench`, best of 5 runs, at a load of 13 to 15 on 14 cores; the medians are at most 3 % higher, and "at worst" is the slowest tick when each counts with its best run. The fifth is `cabal_voxel_bench around examples/mill/mill.game.json west`, the middle of 5 runs, at a load of 8 to 10. The row about `audio.listen` is measured from outside on one thread, in steps of 24 ticks, best of 3 to 5 runs, at a load of 6 to 9.

\*\*\*\* The first row `cabal_ui_bench`, best of 5 runs, at a load of 9. The second is measured from outside, against the same game with 200 entities that show nothing.

\*\*\*\*\* `cabal_bench ways`, best of 7 runs, at a load of 10 to 16.

\*\*\*\*\*\* `cabal_bench rays`, the best of 8 runs with 30 rounds each, at a load of 7 to 15.

A frame at 60 Hz lasts 16.7 ms. A heap of 2,000 falling boxes takes less than a third of that, and a breaking wall of 10,000 bricks nearly all of it, or a third with 8 threads. The software renderer doesn't fit play at all, and isn't meant to.

### Finding loose rubble

When a heap needs checking, the simulation searches one slice per tick for unsupported voxels and steep drops. Checking whole rows of voxels together cut the median elapsed time for a full search by 77–82% across 17 [mill](../examples/mill/README.md#measuring-first-rest-and-later-activity) states. For example, at first rest in west 40, all 26 slices together took 0.40 ms, down from 1.94 ms. We timed 16 alternating pairs of warm scans per state, sampling at 480 ticks, 750 ticks and first rest. West 43 reached first rest at tick 750 and contributed two distinct states. Each slice used the usual 256-look budget. Testing what supports the rubble and updating the heap happen separately.

For the complete `heap FILE INPUT FIRST 1 --follow` run, the median paired CPU saving was 1.0%. The faster search reduced CPU time relative to a699c1f in all 24 pairs. Four pairs per start alternated release builds on one thread for west 40, 43, 81, 96 and east 69, 120. Both hashes at first rest, the tick it happened, activity summaries over the next 120 ticks and material balance matched for all six.

The next step tests what holds each candidate. At first rest in west 40, checking 83,886 undersides took 2.80 ms of a 3.43 ms scan across all slices. Testing each body's bounds just once for a single cube cut median scan time by 13–23% across the same 17 states. We timed 10 alternating pairs per state against c7c0f41, with the candidates and bodies ready, stopping before changing the heap.

Across the six starts above, two release pairs per start ran in opposite orders. The complete command used less CPU in 10 of 12 pairs without `--follow` and 8 of 12 with it. Median paired savings were 0.43% and 0.29% respectively. Peak resident memory varied in both directions. First-rest ticks, both hashes, later activity and material balance matched.

### What delays first rest

In the [256 mill collapses](../examples/mill/README.md#measuring-first-rest-and-later-activity), 54 took more than 900 ticks. Counting from tick 900 through the last active tick gives 6,320 ticks of delay. Awake dynamic bodies contributed on 6,147 ticks, falling lots on 3,415 and queued structural work on 181. These overlap. Falling lots were the only obstacle on 173 ticks and the queue was never the only one. Six runs with only cast iron awake at tick 900 accounted for 2,284 ticks of delay. In the slowest, east 120, three pieces rocked together until close to first rest at tick 1,764.

The benchmark’s `--trace-rest` option records changes in these conditions. Of 95 runs that became active again within two seconds, 86 first showed falling lots alone, seven had both falling lots and awake bodies, and two had structural work alone. All eight runs still active at offset 120 had only falling lots then. In a separate read-only check at first rest, searching the whole heap found loose cells in exactly the 93 runs that resumed with falling lots. The regular search reached those first releases 1 to 25 ticks later (median 6).

### Loads at the edge of a support

With the mill materials, a 100 mm square face in a masonry joint carries 34 kN in compression. In a [one-joint test](../pkg/cabal_voxel/src/weights_tests.blood), 109 kN centrally applied used 320.6% of that capacity on one face and 80.1% on four in a row. Moving the resultant 30 mm along the row raised use to 116.2%. The same three loads on cast iron used 1.9%, 0.4% and 0.6%. These are calculations inside one volume. A [separate resting weight](../pkg/cabal_runtime/src/voxel_weights_tests.blood) also loads the joint underneath it. The contact between bodies has no joint of its own that wears.

One centered load exposed a limit of that transfer. A symmetric 11,136 kg iron piece with a four-cell foot rested on a masonry post four cells wide, one deep and nine high. It slept at tick 7. The moments from the contact points and rolling resistance nearly canceled, at about 5.46 kN·m each in opposite directions. Only the point forces went into the building calculation. Placing them at voxel centers gave a 4.09 kN·m moment and 125.5% use. The joint under the top row cracked at tick 19. This is a controlled engine observation. It gives no physical contact width or failure threshold for the rocking iron stacks in the mill, where the iron contacts had no rolling resistance.

### A game in a window

`cabal play` runs a game for a person, with sound and on request with agents in it. It was tested without a window: the same keys at the same ticks give the same hash as fast as possible, at 60 and at 120 pictures a second, with and without sound and in the replay, and a pretended GPU loses pictures and fails. A recording played with `--replay` ends as `cabal replay` finds, without a GPU and with one. With the real GPU, pictures went to a screen that nobody sees and matched the software picture within 0.3%.

**On 2026-12-25 it drew on the GPU for the first time**: [runs of seven games on a screen that nobody sees](specs/gpu-renderer.md#checks) and five in windows. No program reported an error. One of the five was in front, and 839 of its 847 pictures got to the display. Nobody has played yet. If the GPU reports an error, a person has to agree before anything runs there again.

**On 2027-01-01 seven games ran with bounced light, mirrors and chips**, [on a hidden screen](specs/gpu-renderer.md#checks). Every program ended by itself with the right result, and there was no new `gpuEvent` report. The system log was read only after each program, when lines of the kernel are gone after a second or two, so it can't show that there was no GPU error. The games take the GPU 1.7 to 4.8 times as long as on 2026-12-25. On the GPU no picture but the first of a run took more than 16.7 ms. `load_bearing` is the slowest with 12.7 ms, and 15.2 ms in the slowest hundredth, in 600 ticks that end while its mill rises. These runs opened no window.

**The whole shift of Load-bearing** was played on the GPU the same day, [three times on a hidden screen](specs/gpu-renderer.md#checks), each time to its end and with the recorded hash. Here too there was no new `gpuEvent` report, and the log was read only afterwards. At 1920 × 1080 the medians of its shots were 12.7 to 33.4 ms on the GPU. Another program was computing meanwhile. The process took up to 2.48 GB of memory, where the budget is 2 GB. With the repairs of the memory the shift was [played again](specs/gpu-renderer.md#the-shift-with-less-memory) at a load of 2 to 6, and the log was read along, without a GPU error. It took up to 1.83 GB, with the same hash. The medians of its shots were 12.6 to 31.0 ms on the GPU, where the budget is 8 ms. Five plays on the finished engine are still to come.

| Goal | Result |
| --- | --- |
| The standing mill at 1920 × 1080: no picture above 16.7 ms in a minute | yes on a hidden screen at a load of about 4, but for the first picture of each run: none of 3,606. The GPU takes 6.9 to 7.9 ms, and up to 14.7 ms in the slowest hundredth. On 2026-12-25, when the GPU took 1.7 ms, 2 of 3,598 pictures took the processor longer at a load of 5 to 9, and 15 of 3,600 at 12 to 14 |
| The mill coming down: 99% of the pictures within 16.7 ms | yes on a hidden screen, as long as the computer isn't busy with something else: 13.2 ms on the processor and up to 12.4 ms on the GPU, which work at the same time. On 2026-12-25 it was 9 and 3.9 ms. At a load of 12 to 14 on 14 cores that held in three of five runs then; in the other two the processor needed 55 and 72 ms, and the game fell behind for up to 0.65 s |
| From a key to the picture in at most 3 pictures | not always: 10 of 16 keys took 3 pictures (34 ms on a display with 85 a second), the other 6 took 4 (46 ms) |
| First picture of the mill in under 1 s | yes: 97 to 112 ms on a hidden screen; on 2026-12-25 184 to 452 ms in five windows |
| The whole Load-bearing shift within 2 GB of memory at 1920 × 1080 | yes, in one play: 1.83 GB with the memory for the GPU, and 1.65 GB at 64 × 64. About 0.7 GB of it is in none of our lists and probably the driver's own |
| Memory doesn't grow in 60 minutes of play | holds without drawing: the mill 67 to 72 MB, `orb_run` 59 to 61 MB. With drawing not measured |
| Whether the GPU's [slow state](specs/gpu-renderer.md#checks) appears at 60 and at 120 pictures a second | at 60, it seems: the standing mill takes 6.9 to 7.9 ms at 60 pictures a second and 4.3 to 5.0 ms at 120. On 2026-12-25 it took 1.7 ms at both, and `first_light` changed between 6.9 and 9.3 ms |

Measured on an M4 Max without the GPU, 900 ticks with the charges in the west from tick 1, 30, 60 or 90, the middle of five runs each, at a load of 45 to 7; at most 3 of the 900 ticks took more than 16.7 ms. The same ticks through `cabal serve` take as long. Two agents that call without a pause during the collapse get about 8,000 answers a second each, and the game keeps its 60 ticks a second.

What sound costs the game is the work of finding out what is heard, because the mixer has a thread of its own. Before there were walls and rooms that could not be measured: the mill coming down at 60 ticks a second, 480 ticks, five runs each in turn, the middle run: with sound (muted) the slowest 1% of the ticks took 6.2 ms and more, without it 5.9 ms. No tick began late with sound, no sample was missing, and the state at the end was the same. Walls and rooms add what the table above says. `cabal play` has not been timed again since.


## Physics in detail

Measured in December 2026 with the scenes of [the solver's plan](research/physics.md). Three commands print the tables, `rewind` the effect of a late input, `rays` what a question to the world costs; `--json` prints JSON.

```sh
blood run --release cabal_bench.main -- speed     # about 10 seconds; --only P for the heap of 2,000 boxes
blood run --release cabal_bench.main -- checks    # about 15 seconds
blood run --release cabal_bench.main -- rewind    # about 5 seconds
blood run --release cabal_bench.main -- rays      # a few seconds; rays, balls and overlaps in worlds of 1 to 10,000 bodies
blood run --release cabal_bench.main -- voxels    # about 20 seconds; bodies made of voxels
```

### Time per tick

One thread, best of 5 runs, on a Mac that other programs were using (load 7). Physics only, without the rest of the engine's tick. "Limit" is what the plan asks.

| Scene | Ticks | Average | Worst | Limit |
| --- | --- | --- | --- | --- |
| Pyramid of 5,050 boxes, sleeping off | 20 | 6.7 ms | 10.3 ms | average 9.5 ms |
| 196 pyramids, 10,780 boxes, sleeping off | 12 | 13.4 ms | 22.1 ms | average 20 ms |
| Net of 10,000 balls, 19,800 joints, sleeping off | 20 | 5.7 ms | 9.1 ms | average 14 ms |
| 1,000 boxes in stacks, landing | 60 | 0.4 ms | 0.7 ms | worst 2 ms |
| The same after 5 s, kept awake | 60 | 0.5 ms | 0.5 ms | average 0.7 ms |
| The same after 5 s, all asleep | 60 | under 0.01 ms | under 0.01 ms | |
| 50,000 boxes, all asleep | 3 | under 0.01 ms | 0.01 ms | 0.2 ms |
| Wall of 10,000 bricks, hit by a 2 t ball | 12 | 12.9 ms | 15.4 ms | average 4 ms, worst 8 ms, on 8 threads |
| Creating 5,000 pieces in one tick | | 0.3 ms | | 2 ms |
| The first tick with these pieces | 1 | 42 ms | | |
| Copy of the world and 8 ticks, 1,500 boxes landing | 8 | 5.8 ms in all | | 8 ms on 8 threads |
| The same at rest, kept awake | 8 | 5.7 ms in all | | 8 ms on 8 threads |
| Heap of 2,000 boxes, falling | 120 | 4.8 ms | 6.7 ms | |
| The same after 5 s, kept awake | 30 | 2.4 ms | 2.6 ms | |
| The same after 15 s, sleeping on | 30 | under 0.01 ms | under 0.01 ms | |

- **Only what is awake takes time.** The heap of 2,000 is completely asleep after 10 s.
- **Many new bodies at once are slow.** The first tick with 5,000 pieces finds 27,000 pairs that touch. With one thread it takes longer than two frames, with 8 threads most of one.
- **The wall missed its average limit** with 8 threads by 1.3 ms in the earlier table below. Its worst tick met the limit in that measurement.
- With one thread a step makes 1 memory allocation with 1,000 boxes awake, 4 to 7 with 5,000 to 10,000, and none when all sleep. With 8 threads it makes about 20, and 90 to 150.
- The four largest scenes run for fewer ticks than the plan says. With all of its ticks (`--full`, 100 to 200) the averages were 6.3, 12.3, 5.3 and 12.7 ms.
- Convex hulls and triangle meshes are left out, because the solver doesn't have them.

**With several threads** (`--threads N`) a step gives the same result to the last bit. Average and worst tick, best of 5 runs that waited until at least 62 % of the processor was idle (load 7 to 18):

| Scene | 1 thread | 2 | 4 | 8 |
| --- | --- | --- | --- | --- |
| Pyramid of 5,050 boxes | 6.7, 10.9 ms | 4.2, 7.6 ms | 2.9, 5.3 ms | 2.4, 4.7 ms |
| 196 pyramids | 13.3, 22.8 ms | 8.4, 15.4 ms | 5.2, 10.2 ms | 3.9, 8.5 ms |
| Net of 10,000 balls | 5.5, 9.2 ms | 3.8, 7.1 ms | 2.7, 5.7 ms | 2.4, 5.6 ms |
| 1,000 boxes, kept awake | 0.46, 0.48 ms | 0.37, 0.48 ms | 0.32, 0.45 ms | 0.36, 0.47 ms |
| Wall of 10,000 bricks | 12.9, 15.4 ms | 8.6, 10.4 ms | 6.0, 7.4 ms | 5.3, 7.2 ms |
| The first tick with 5,000 pieces | 41 ms | 29 ms | 18 ms | 14 ms, or 11 ms if the program has done it before |
| The mill falls to the west, whole ticks | 4.5, 9.6 ms | | | 3.3, 6.2 ms |
| The mill falls to the east, whole ticks | 4.2, 9.1 ms | | | 3.0, 6.1 ms |

### Comparing physics revisions

Use two trusted local commits with the same `package.lock` as the checkout. With Blood on PATH and packages fetched, run from the repository root.

```sh
python3 scripts/compare_physics.py 04f46f8 bca14c8 --pairs 10
python3 scripts/test_compare_physics.py
```

The first command makes a fresh release build of each commit, including when both arguments name the same commit. It exports committed sources only and copies the fetched dependencies into a new workspace under `build/` for each side. Both builds use the same path. Rebuilding after another revision in a populated Blood store can change the executable and the timings even when the source files match. For small differences, repeat with the revisions reversed and compare the executable hashes. Keep incremental builds separate.

Each setting alternates which side launches first. Choose an even number of pairs from 2 to 100. B8 reports creation and the first tick separately, both in fresh processes and as the fastest of five runs within a process. B1 and B9 report the average tick in each fresh process. The script checks the state hashes, counts and repeat agreement across launches and thread counts, then reports medians, paired percentage changes and the 95th percentile across processes. The three change columns give the median of `(B / A − 1) × 100` across all pairs, pairs with A first and pairs with B first. Negative values favor B. A change that reverses with launch order may be timing noise. With ten pairs the 95th percentile is the maximum. Raw results and build identifiers go to a new `build/physics-*.jsonl` file. Timing differences alone never fail the comparison.

### First tick with 5,000 pieces

The B8 benchmark creates the pieces (B8a), then simulates their first tick (B8b). They make 26,545 contact pairs. The engine now sorts nearby pairs by insertion with a bounded search, copies whole ranges of new contacts, skips redundant box tests and reserves space for solver blocks before filling them.

Run `build/cabal_bench speed --only B8 --threads 8 --runs 1 --json`. Repeat with `--threads 1` and with `--runs 5`. These are median B8b times from 18 pairs of release processes on a Mac, alternating which build went first. Each run starts with a fresh world. A five-run command reports the fastest of the five first ticks within one process.

| Threads | Runs per process | Before (581eb8c) | After (83d1311) | Goal |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 1 | 43.93 ms | 38.19 ms | 30 ms |
| 1 | 5 | 42.18 ms | 37.25 ms | 30 ms |
| 8 | 1 | 14.13 ms | 13.53 ms | 12 ms |
| 8 | 5 | 10.67 ms | 9.81 ms | 12 ms |

All hashes matched across builds and thread counts. Creation alone stayed below 0.6 ms in each median. Total process CPU time for five runs, including setup and hashing, fell from 267 to 240 ms on one thread and from 372 to 344 ms on eight. A fresh rebuild of the baseline confirmed the first-tick improvement in six more pairs. The eight-thread pyramid and wall averages changed by less than 1% in both comparisons.

A later comparison of 733d2b1 and d27b1d6 used 12 pairs per setting. In a fresh process B8b went from 40.72 to 40.32 ms on one thread and from 13.91 to 13.52 ms on eight. The one-thread change reversed in six pairs with a rebuilt control (38.47 to 38.59 ms). Both cold targets remain open. With five runs per process the medians of the fastest ticks were 37.17 and 10.15 ms respectively on d27b1d6.

Within a group of at least 128 pairs with no previous contacts, the worker now remembers up to 128 box tests. Two unrotated boxes moving together without spin can reuse a test when their sizes and relative position match bit for bit. Each pair still gets its own ids and impulses. The worker allocates the table on the first eligible pair and releases it at the end of the group.

The same B8 commands gave these medians over 18 alternating release pairs per setting. Both executables had the same name and equal-length paths because changing the path alone affected one-thread timings on this Mac.

| Threads | Runs per process | af870a2 | With box reuse | Goal |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 1 | 38.002 ms | 35.771 ms | 30 ms |
| 1 | 5 | 36.026 ms | 33.326 ms | 30 ms |
| 8 | 1 | 13.270 ms | 12.877 ms | 12 ms |
| 8 | 5 | 9.893 ms | 9.382 ms | 12 ms |

In fresh processes B8b improved in 17 of 18 pairs on one thread and 14 of 18 on eight. Both fresh-process targets remain open. With five runs B8b improved in all 18 pairs at both widths. Median process CPU time for five runs fell from 233 to 219 ms on one thread and from 335 to 319 ms on eight. B8a medians stayed below 0.5 ms. In 12 pairs per setting the pyramid and wall averages changed by less than 1% on one and eight threads. All hashes matched.

The solver now reads adjacent velocity components in pairs when gathering four bodies from its list. In 30 alternating release pairs against 13ddd54 on an M4 Max, the fresh one-thread tick was faster in 22 pairs. The median change within pairs was a 1.2% reduction. The table gives medians across processes using the same B8 commands and two sets of matched executable paths.

| Threads | Runs per process | 13ddd54 | Paired velocity loads | Faster pairs |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 1 | 38.591 ms | 37.670 ms | 22/30 |
| 1 | 5 | 35.686 ms | 35.375 ms | 19/30 |
| 8 | 1 | 14.007 ms | 13.627 ms | 19/30 |
| 8 | 5 | 10.074 ms | 10.175 ms | 16/30 |

The wall and pyramid also improved on one thread, with median reductions within pairs of 1.2% and 1.4% over 20 pairs each. Eight-thread results varied across batches. The parallel solver already read velocities in pairs after block preparation. All hashes matched. Both fresh-process goals remain open.

### Box reuse and paired velocity loads together

To measure the two changes together, we compared af870a2 directly with 5b61558 in 24 alternating pairs per setting on the same M4 Max. Each process launched as `build/cabal_bench` from its own directory. One-minute host load ranged from 3.5 to 3.9. The table shows median B8b times. All 192 processes agreed on both hashes and the 26,545 contact pairs. Median creation times stayed below 0.5 ms.

| Threads | Runs per process | af870a2 | 5b61558 | Faster pairs |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 1 | 38.633 ms | 35.842 ms | 24/24 |
| 1 | 5 | 36.118 ms | 32.678 ms | 24/24 |
| 8 | 1 | 13.459 ms | 13.072 ms | 20/24 |
| 8 | 5 | 9.748 ms | 9.357 ms | 24/24 |

No fresh process reached 30 ms on one thread or 12 ms on eight. The eight-thread result met its budget only when taking the fastest of five ticks per process.

### First contact collection

When one thread starts with no old contact records, it now writes new records and pair keys directly into the result lists. It still tests each group of pairs separately. B8b previously copied 56,776 records (15,443,072 bytes) from a temporary list. Only 26,545 pairs report a touch. Reserving for every candidate would waste space in sparse scenes. With the same number of candidate pairs in a more widely spaced test, only 250 records were needed.

We ran the B8 command above against 394f9ee on the same M4 Max. Two batches of 24 fresh process pairs per setting alternated launch order, with opposite starting orders. One-minute load ranged from 4.61 to 5.51. Each cell gives median B8b milliseconds before and after. With five runs, each process reports its fastest first tick.

| Threads | Runs | First batch | Second batch | Faster pairs |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 1 | 35.469 → 34.901 | 36.876 → 35.985 | 31/48 |
| 1 | 5 | 32.594 → 31.886 | 34.304 → 33.442 | 34/48 |
| 8 | 1 | 12.970 → 12.844 | 13.213 → 13.241 | 27/48 |
| 8 | 5 | 9.219 → 9.199 | 9.488 → 9.503 | 26/48 |

On one thread the median reduction within pairs was 1.24% for a single tick and 1.79% for the fastest of five. The single-run command used 0.90% less CPU at the median within pairs. Contact and key buffers retained 143,360 fewer bytes after the tick, while median peak process memory rose by less than 0.1 MiB in both single-thread, single-run batches. The eight-thread path still collects separate lists and showed no consistent timing gain. Both hashes and all pair counts matched. Neither fresh-process budget was met.

The pyramid and wall controls matched their hashes and contact counts in ten pairs per setting. On the eight-thread pyramid with five runs, peak process memory rose from 54.8 to 58.2 MiB. A further 20 pairs gave 55.4 to 56.7 MiB, with the difference varying by launch order. Retained solver and contact buffer sizes were identical on that path.

### Reading body motion during contact tests

After the bounds check, simple pairs now read each body's motion directly from the current step's sweep when available. A body without a sweep still gets a stationary motion record. B8b tests 56,776 simple pairs with both sweeps present. Of these, 51,672 reuse the preceding pair's first body within a group. In a more widely spaced scene, only 250 pairs passed the bounds check.

We compared the same B8 commands with 4715bca on the M4 Max. Each batch used 24 fresh release process pairs per setting, alternating the launch order and reversing the starting order for the second batch. One-minute load ranged from 4.21 to 5.40. The table shows median B8b milliseconds before and after. Five runs give the fastest first tick in each process.

| Threads | Runs | First batch | Second batch | Faster pairs |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 1 | 35.076 → 34.424 | 34.229 → 33.683 | 41/48 |
| 1 | 5 | 32.495 → 31.348 | 31.274 → 30.599 | 41/48 |
| 8 | 1 | 12.738 → 12.753 | 12.635 → 12.539 | 28/48 |
| 8 | 5 | 9.002 → 8.986 | 8.985 → 8.868 | 32/48 |

On one thread, the median reduction within pairs was 1.88% for one run and 2.70% for five. Process CPU time fell 1.31% and 1.75% respectively. At eight threads the single-run difference was within the variation between identical binaries. Both fresh-process targets remain open. The pyramid and wall were 0.6–1.4% faster at the median within 12 pairs per setting. All hashes and contact counts matched. Retained solver and contact buffer sizes were unchanged. Peak process memory varied with launch order.

We also ran B8b as a control for the [contact merge comparison](#solver-comparison), with 30 fresh process pairs per setting. The new build took a median 33.95 ms on one thread and 12.63 ms on eight with one run. Taking the fastest tick of five gave 30.89 and 8.92 ms respectively. All contacts are new on this tick, so it bypasses the merge of retained records.

### Sorting contacts into colors

The solver now borrows the body buffer once while assigning colors and the order buffer once while placing contacts. Within each color, contacts with more points still come first. Contacts with the same point count keep their input order. A separate timing probe on B8b's 56,776 records measured the sort at 415 µs before and 310 µs after on one thread, and 482 and 344 µs on eight.

We compared the B8 commands above with 64e290d on the M4 Max. We rebuilt both releases twice, alternating launch order and reversing the starting order between builds. One-minute host load ranged from 3.81 to 10.03. These are median B8b milliseconds across processes. With five runs, each process reports the fastest first tick. The last column gives the median change within pairs.

| Threads | Runs | Pairs | 64e290d | Borrow once | Paired change |
|---|---|---|---|---|---|
| 1 | 1 | 160 | 33.79 | 33.69 | −0.30% |
| 8 | 1 | 160 | 12.50 | 12.25 | −1.14% |
| 1 | 5 | 40 | 31.32 | 30.80 | −1.08% |
| 8 | 5 | 40 | 8.81 | 8.70 | −1.51% |

On eight threads the fresh tick improved in both builds and both launch orders. On one thread the fresh difference reversed with launch order and was within the variation of 60 pairs of identical binaries. Both fresh targets remain open. Median creation times stayed below 0.53 ms. The pyramid and wall averages changed by less than 1% at the median within 16 pairs per setting. Hashes and contact counts matched throughout, and solver buffer capacities stayed the same.

### Building contacts from rest

When every body in the solver starts with zero linear and angular velocity, no pair is approaching before the first force stage. The solver skips gathering the velocities again for each block and calculating the approach speed for each point. It checks the current velocities on every step, including kinematic motion. Both signs of zero qualify. Even the smallest nonzero single-precision component takes the ordinary path. On B8b this saves two four-lane velocity reads per block across 14,203 blocks and the approach calculation for 56,812 groups of points.

We compared the B8 commands above with 04f46f8 on the M4 Max. Two independent release builds alternated launch order. One-minute load ranged from 6.30 to 14.51 across the comparisons. Times are median B8b milliseconds across processes, taking the fastest tick per process for five runs. The last column gives the median change within pairs.

| Threads | Runs | Pairs | 04f46f8 | Check for rest | Paired change |
|---|---|---|---|---|---|
| 1 | 1 | 176 | 33.97 | 33.78 | −0.53% |
| 8 | 1 | 176 | 12.50 | 12.38 | −0.66% |
| 1 | 5 | 48 | 31.15 | 30.82 | −0.60% |
| 8 | 5 | 48 | 8.70 | 8.69 | −0.13% |

Fresh ticks improved in 119 pairs on one thread and 109 on eight, with both builds and both launch orders favoring the change at the median. In 80 pairs of identical binaries per width the corresponding changes were +0.002% and +0.10%. Both fresh targets remain open. The serial 95th percentile rose from 35.55 to 37.37 ms. A separate probe repeating constraint construction on the same inputs confirmed a saving on one thread. On eight the probe depended on order. The five-run comparisons were inconclusive. Median creation times stayed below 0.56 ms. Pyramid and wall averages changed by less than 0.3% at the median within ten pairs per setting. Hashes, contact counts and solver capacities matched.

A build in the working checkout produced different machine code from the clean archive builds. Comparing it with the archive control reversed the eight-thread result. Rebuilding both sides in that checkout gave median paired changes of −0.16% and −0.51% in 96 fresh pairs per width. Both were within the variation between identical binaries there. The serial change also reversed by launch order, so the size of the benefit is uncertain.

### Solver comparison

The solver now tracks a push only if it needs extra relaxation rounds. It reuses result slots and each stage wakes its own sleeping threads. The barrier between colors remains. The pyramid and wall hashes matched across both builds at one and eight threads. Tests also change the order of the blocks with `Crew.shuffled`.

Run `build/cabal_bench speed --only B9 --threads 8 --runs 5 --json` and repeat with `B1` for the pyramid. The comparisons alternate which release build goes first. Each average is the fastest run's average, and each worst tick is the maximum of the best time for each tick. The tables give the median of each measure across pairs.

When there are more candidate pairs than bodies, the engine first checks whether any movable body is inactive. If none is, no pair can wake one. Otherwise the engine tests pairs in the original order. On the wall the 12 measured ticks each had 80,430 to 83,950 candidate pairs and 10,002 bodies. A separate probe on eight threads measured about 5 µs per tick for the body check and 63 µs for the pair scan.

We built both sides twice on the M4 Max, with fresh sources and an empty build store each time. The two builds of each side were byte-identical. One-minute load ranged from 3.83 to 14.57. These are five-run results.

| Scene | Threads | Pairs | 2858f4b, average / worst | Check bodies first, average / worst |
| --- | ---: | ---: | ---: | ---: |
| B1 pyramid | 1 | 16 | 6.232 / 7.934 ms | 6.192 / 7.915 ms |
| B1 pyramid | 8 | 16 | 2.084 / 3.021 ms | 2.079 / 3.010 ms |
| B9 wall | 1 | 16 | 12.450 / 14.994 ms | 12.391 / 14.913 ms |
| B9 wall | 8 | 16 | 4.693 / 5.963 ms | 4.641 / 5.911 ms |

On eight threads the wall average improved in all 16 pairs and the worst tick in 14. With one run per process the average went from 4.856 to 4.799 ms, improving in 41 of 44 pairs. The median within-pair change was −1.13% versus −0.06% in 14 pairs of identical binaries. Both rebuilds and both launch orders favored the change. Median peak process memory for five runs rose from 158.2 to 160.6 MiB. Solver capacities, contact counts and hashes matched. The pyramid improved in 13 of 16 five-run pairs, but the smaller single-run difference reversed between builds. Both average goals remain open.

As a control, in 80 fresh B8b pairs per width the median first tick went from 33.16 to 33.23 ms on one thread and 12.27 to 12.29 ms on eight. The eight-thread 95th percentile rose from 13.12 to 14.05 ms. The fastest of five ticks in 44 pairs per width gave medians of 30.59 and 8.64 ms with the change. Both fresh targets remain open.

The extra check can cost time when there is a sleeper. In a separate wall with a sleeping box far from the impact and last in body order, the check visited every body and still needed the pair scan. Across 26 single-run pairs per width, the median paired average increased by 0.24% on one thread and 0.31% on eight.

When contacts appear or disappear, the ordered merge now copies consecutive live records together if they fit in the spare buffer. It still handles ties and removals individually. A trace of the 12 measured wall ticks placed 94% of output records in these runs. On eight threads, a separate timing probe measured the merge at 224 µs before and 145 µs after, averaging ticks 2–12.

We rebuilt both releases for each of three batches on the M4 Max. One-minute load ranged from 4.42 to 7.30. These are five-run results without probes.

| Scene | Threads | Pairs | e445e56, average / worst | Copy runs, average / worst |
| --- | ---: | ---: | ---: | ---: |
| B1 pyramid | 1 | 18 | 6.273 / 7.952 ms | 6.268 / 7.977 ms |
| B1 pyramid | 8 | 18 | 2.125 / 3.073 ms | 2.126 / 3.085 ms |
| B9 wall | 1 | 18 | 12.573 / 15.097 ms | 12.524 / 15.065 ms |
| B9 wall | 8 | 18 | 4.792 / 6.071 ms | 4.738 / 5.998 ms |

The eight-thread wall average improved in all 18 pairs (median reduction within pairs 1.14%), the worst tick in 16. With one run per process the average improved in 17 of 18 pairs. On one thread the five-run wall average fell 0.49% within pairs. The pyramid never merged two nonempty lists and its average changed by less than 0.2% at either width. All hashes, contact counts and measured buffer capacities matched. Median peak process memory on eight threads changed from 160.2 to 159.9 MiB on the wall and 56.7 to 57.6 MiB on the pyramid, where the direction varied with launch order. Both eight-thread average targets remain open.

Each crew slot now stores its ownership stamp beside its lock. Previously, workers updating stamps for different chunks could write to the same cache line in a separate array. The crew still checks ownership before taking the lock. Chunk sizes and barriers are unchanged.

We compared with 7c389f7 in three batches of fresh process pairs on the M4 Max, rebuilding both releases for each batch. One-minute host load ranged from 3.12 to 5.97.

| Scene | Threads | Pairs | 7c389f7, average / worst | Stamp beside lock, average / worst |
| --- | ---: | ---: | ---: | ---: |
| B1 pyramid | 1 | 22 | 6.226 / 7.903 ms | 6.225 / 7.914 ms |
| B1 pyramid | 8 | 22 | 2.115 / 3.034 ms | 2.102 / 3.042 ms |
| B9 wall | 1 | 22 | 12.452 / 14.943 ms | 12.445 / 14.959 ms |
| B9 wall | 8 | 22 | 4.823 / 6.131 ms | 4.788 / 6.067 ms |

On eight threads the wall average fell in 21 of 22 pairs and its worst tick fell in all 22. The pyramid average fell in 17 pairs and its worst tick in 11. Median process CPU time within pairs fell about 1.5% for both scenes. Single-thread averages changed by less than 0.1% within pairs at the median. Hashes and contact counts matched. Retained solver capacities were unchanged. Median peak process memory for the eight-thread wall rose from 159.7 to 161.6 MiB. Both eight-thread average targets remain open.

A color groups constraints that can be solved together because they never push the same body. The solver used to split 65–256 contacts of one color into two to four chunks. It now gives workers more tasks by putting up to 16 contacts in each chunk, as it does for shared layers. Colors with fewer or more contacts still use up to 64 per chunk. Both sizes preserve the groups of four contacts used by the solver. The size depends only on the contact count. The barrier between colors remains.

The following comparison with eef2eea used the five-run commands above. We alternated release builds in two batches with opposite starting orders. One-minute host load ranged from 2.59 to 4.13 on the M4 Max.

| Scene | Threads | Pairs | eef2eea, average / worst | Smaller chunks for short colors, average / worst |
| --- | ---: | ---: | ---: | ---: |
| B1 pyramid | 1 | 16 | 6.200 / 7.837 ms | 6.196 / 7.862 ms |
| B1 pyramid | 8 | 16 | 2.099 / 3.035 ms | 2.094 / 3.019 ms |
| B9 wall | 1 | 16 | 12.483 / 14.904 ms | 12.499 / 14.938 ms |
| B9 wall | 8 | 16 | 4.840 / 6.237 ms | 4.757 / 6.058 ms |

On eight threads the wall average and worst tick improved in all 16 pairs. Median process CPU time within pairs fell 1.7%. With one run per process the wall average improved in 15 of 16 pairs and the worst tick in all 16. For the pyramid and the single-thread wall, median changes within pairs stayed below 0.4% in either direction. All hashes and touch counts matched. Both eight-thread averages remain above target.

The extra chunks cost memory on the wall. After one run, solver buffer capacities grew by 0.73 MiB on one thread and 0.91 MiB on eight. In 12 additional pairs on one thread, median peak process memory went from 99.9 to 101.1 MiB with one run and from 133.9 to 138.4 MiB with five. With five runs on eight threads the original 16 pairs measured 159.5 to 160.3 MiB.

In 98d5e5d each worker scanned every block before leaving a stage. The switch to contiguous ranges gave each range its own counter on a separate cache line. A worker can still finish the entire stage alone. That change kept block sizes, colors and barriers the same. The comparison below used a one-minute host load of 3.2 to 3.9.

| Scene | Threads | Pairs | 98d5e5d, average / worst | Range counters, average / worst |
| --- | ---: | ---: | ---: | ---: |
| B1 pyramid, 5,050 boxes | 1 | 6 | 6.506 / 9.185 ms | 6.514 / 9.236 ms |
| B1 pyramid, 5,050 boxes | 8 | 12 | 2.191 / 3.322 ms | 2.138 / 3.234 ms |
| B9 wall, 10,000 bricks | 1 | 6 | 12.783 / 15.312 ms | 12.790 / 15.237 ms |
| B9 wall, 10,000 bricks | 8 | 12 | 5.042 / 6.508 ms | 4.900 / 6.333 ms |

Both eight-thread averages improved in all 12 pairs. Median process CPU time fell 1.8% for the pyramid and 2.6% for the wall. Both averages remain above the 2 and 4 ms goals. The wall met its 8 ms worst-tick goal. Very short stages cost more. In eight pairs of `build/cabal_bench crew`, the median cost of a stage with one no-op block per worker rose from 0.40 to 0.52 µs on eight threads.

In d27b1d6 the solver measures each block when it first uses it, compares four contact counts together and skips rolling inertia calculations when no contact in the block needs them. The following comparison used 733d2b1 as the control at host load 5.7 to 7.9.

| Scene | Threads | Pairs | Before, average / worst | After, average / worst |
| --- | ---: | ---: | ---: | ---: |
| B1 pyramid | 1 | 8 | 6.872 / 9.556 ms | 6.823 / 9.570 ms |
| B1 pyramid | 8 | 12 | 2.207 / 3.339 ms | 2.183 / 3.298 ms |
| B9 wall | 1 | 8 | 13.439 / 16.124 ms | 13.460 / 16.005 ms |
| B9 wall | 8 | 12 | 5.180 / 6.652 ms | 5.073 / 6.546 ms |

On eight threads the wall averaged less time in 12 of 12 pairs and the pyramid in 11 of 12. Median process CPU time including warmup and hashes fell 2.4% and 1.7% respectively. A separate comparison with a rebuilt control confirmed both improvements. The wall met its 8 ms worst-tick budget in the table. Both averages remain above target.

The earlier comparison below measured the changes to push tracking and thread wakeups between 1fd0b9b and b24d61e on a busier Mac.

| Scene | Threads | Pairs | Before, average / worst | After, average / worst |
| --- | ---: | ---: | ---: | ---: |
| B1 pyramid | 1 | 7 | 8.31 / 12.51 ms | 8.31 / 12.15 ms |
| B1 pyramid | 8 | 12 | 3.01 / 4.64 ms | 2.88 / 4.25 ms |
| B9 wall | 8 | 12 | 6.88 / 9.00 ms | 6.73 / 8.49 ms |

Results vary with host load. In the last seven wall pairs the average was nearly unchanged and process CPU time rose about 5%. A separate comparison ran the original solver and two versions of the new solver in all six orders at eight threads. The wall averaged 6.82 ms originally, 6.70 ms with 20,000 checks before sleeping and 6.36 ms with 60,000 checks. Median process CPU time per invocation including warmup and hashes was 2.49, 2.57 and 2.58 seconds respectively. With 60,000 checks the worst tick met the 8 ms limit in four of six measurements.

One five-run check of the integrated build 2ad430f on eight threads measured 2.46 ms average and 4.01 ms worst on the pyramid, 5.78 and 7.39 ms on the wall. Both hashes matched the paired runs. The CLI matched all 721 stored answers at one and eight threads and all 30 saved games continued identically.

### Correctness

All 33 numbers with a limit are within it. The closest ones:

| Test | Measured | Limit |
| --- | --- | --- |
| Top box of a stack of 20 moves sideways in 60 s | 2.3 mm, or 5.5 mm kept awake | under 10 mm |
| A box of a pyramid 30 boxes wide moves | 25 mm | under 50 mm |
| A box carries 100 times its mass and sinks in | 8.6 mm (0.5 mm with 16 substeps) | under 35 mm (5 mm) |
| Chain of 100 links, hanging, stretches | 0.83% | under 1% |
| Chain with a weight of 100 links, 16 substeps, stretches | 0.16% | under 2% |
| Bodies at 100 m/s go through a 10 cm wall without `ccd` | 0 of 108 | 0 |

No stack fell, friction and rolling follow the formulas, a pile of 200 bodies gained no energy, a box tumbling freely keeps its spin energy and its angular momentum, and nothing went through the wall at 100 or 400 m/s with `ccd`.

Three numbers are recorded without a limit:

- A chain of 100 links that swings from level stretches 3.1%.
- A chain with a weight of 100 links stretches 2.5% with the usual 4 substeps.
- A rolling ball loses 13% of its speed in 10 s with the default angular damping.

What the limits don't show:

- **A ball with restitution 1 loses height.** It never rises above its start, but after a drop of 5 m the tenth bounce reaches 3.6 m.
- **A collision can still add a little energy.** Of 120,000 small random worlds with a few bodies each, 170 gained some, at most 1.5 J. Two cases are known: a light body squeezed between the ground and a heavy one, and a body that is pushed out of an overlap against one that bounces.

**Equal results:** in three large scenes, a second run, another order of insertion, a copy and a restored JSON state all gave the same hash.

`blood test pkg/cabal_physics` checks smaller versions of what passes.

### Bodies made of voxels

One thread, 5 runs, the average of the fastest and of the middle one, at a load of 4. Without the edits and the calculation of the loads. The limits are those of [the plan](research/voxels-and-destruction.md).

| Scene | Fastest | Middle | Worst tick | Limit |
| --- | --- | --- | --- | --- |
| 1,000 boxes land on a floor that is one box | 0.44 ms | 0.44 ms | 0.6 ms | |
| The same on a floor of voxels | 0.54 ms | 0.55 ms | 1.1 ms | 1.5 times the row above |
| The mill comes down in 70 pieces, 418 ticks | 0.32 ms | 0.32 ms | 1.4 ms | average 4 ms, worst 8 ms |
| The mill under 20 explosions, 256 of its pieces as bodies, 297 ticks | 1.7 ms | 1.7 ms | 4.7 ms | average 4 ms, worst 8 ms |
| 64 pieces out of a wall: making the bodies and the first tick | 1.1 ms | 1.1 ms | | 2 ms |
| A small edit far away from 2,500 boxes asleep on the same floor | 0.31 ms | 0.32 ms | | 2 ms |

- **A box of voxels behaves like a `Box`:** it rests, slides, topples and stacks within 3 mm of one.
- **Nothing catches on inner edges.** Balls, boxes and capsules slide 10 m over voxels, along the grid and turned by 30° to it, and leave their line by less than 1 mm.
- **Nothing goes through** a wall of voxels 10 cm thick, at 100 m/s without `ccd` or at 400 m/s with it.
- **Heavy pieces sink into light rubble.** See the mass ratios under [known limits](#known-limits). In the mill under fire, a block of 62 t stands 7 to 26 cm deep in pieces of 50 to 60 kg.

### What a late input changes

1,000 boxes and two players. One input is changed 8 ticks back, and the ticks are computed again. The table counts the bodies whose state then differs, in 30 trials for each of two kinds of input.

| Scene | Median | Largest | Trials below 20% |
| --- | --- | --- | --- |
| 250 stacks of 4, 5 m apart | 3 and 4 bodies | 13 | 60 of 60 |
| 4 heaps of 250 | 180 and 179 | 365 | 58 of 60 |
| One heap of 1,000 | 931 and 931 | 941 | 0 of 60 |

## Pictures in detail

A path tracer computes the correct light of a scene, so a renderer can be judged without a person looking. Measured in December 2026 with the scenes in `pkg/cabal_render_scenes`; `--json` prints JSON.

```sh
blood run --release cabal_bench.main -- pictures  # about 75 seconds with 8 threads; --out FOLDER writes PNG files
blood run --release cabal_bench.main -- frames    # about 25 seconds
blood run --release cabal_bench.main -- figures   # about 5 seconds: people in a tick and in a picture
blood run --release cabal_bench.main -- walks     # about 30 seconds: how well feet stand on rough ground
blood run --release cabal_bench.main -- ways      # about 20 seconds: 100 people find their way out of a mill
blood run --release cabal_bench.main -- mills     # about a minute: does everybody get out of 64 broken mills who can?
blood run --release cabal_bench.main -- calm      # about 30 seconds: does light in the air flicker?
```

`pictures`, `frames` and `calm` take `--game FILE --from X,Y,Z --at X,Y,Z` for a place in a saved game, with `--haze D` and `--sky KM` to give it air.

How far the software renderer is from correct light, at 320 × 180 with 256 paths for each pixel of the reference. Brightness is the mean before tone mapping. The error is the mean over tiles of 16 × 16 pixels, as a share of the correct brightness; chance in the reference explains at most 0.4 points of it. FLIP compares the finished pictures: 0 is equal, 1 is black against white.

| Scene | Brightness | Correct | Error | FLIP |
| --- | --- | --- | --- | --- |
| Simple shapes in the open | 0.85 | 0.85 | 0.6% | 0.01 |
| A crowd of 100 objects | 0.74 | 0.74 | 0.5% | 0.02 |
| One million triangles | 0.62 | 0.62 | 0.5% | 0.02 |
| 4,096 lamps | 0.34 | 0.34 | 1.2% | 0.03 |
| Mirrors | 0.41 | 0.41 | 2.1% | 0.03 |
| White and metal balls in even light, which should vanish | 1.00 | 1.00 | 0.0% | 0.00 |
| A room, lit only through a hole in its wall | 0.134 | 0.132 | 3.5% | 0.12 |
| The same room, closed | 0 | 0 | – | 0 |
| The same room, closed, with a small glowing ball | 0.15 | 0.12 | 30% | 0.42 |
| A room of voxels with a hole in its wall | 0.37 | 0.37 | 2.2% | 0.11 |
| A house of voxels after an explosion | 0.35 | 0.35 | 0.3% | 0.02 |

Seven more scenes have haze, dust or a sky. [The spec](specs/effects-and-weather.md#how-right-it-is) has their numbers.

In the two rooms with a hole, chance in the reference alone gives a FLIP value of 0.10, and with the glowing ball 0.33. What is still wrong or missing:

- **Small, bright, glowing things light their surroundings unevenly,** because each place looks around with only 32 rays: a ball of 24 cm as the only light of a room gives uneven walls, though places near each other share what they found. How wrong it is depends on where the rays happen to go: with five choices of their directions the room in the table was 19 to 30% off. The same goes for a sunlit spot below a small hole in a dark room: with 16 places for one hole of 40 cm the light in the room was 0.6 to 1.65 times what the path tracer finds, 1.06 on average. A glowing thing whose entity carries a `light` doesn't have this problem. A sharp mirror can show that as soft blotches.
- **People in a dark room with one bright opening are smooth, but not quite right.** At the door of `load_bearing` the light that bounced is 15% off. With 512 rays for each probe instead of 32 and 16 it is 11%, so about 30% of that is chance. The rest has other reasons. One is that the lit side of people is about a fifth too dark at their outlines, and we don't know why.
- **The dust in the dark hall of `load_bearing` is still too bright around the hole in its wall.** No light stands before the closed shutters any more, but the picture is 21% off at 480 × 270, and more than four fifths of that is in the air: the beam below the hole is too bright, and a faint wide glow lies around the hole.
- **Distant brickwork of voxels shows faint waves** where a brick is only one or two pixels wide.
- **Surfaces of ordinary roughness mirror no objects,** only the soft light around them. Above a roughness of 0.3 the mirroring fades out, and it ends at 0.6.
- **Small balls of rough metal have slightly jagged reflections** when a large shiny floor fills the same picture and uses up the rays for mirrors.
- **Haze costs 12 to 27 % more time** at 1280 × 720 in the mill, with 1 and with 8 threads. While the mill falls down, with more than 200 clouds of dust in the picture, it was 15 to 46 %. A sky costs 4 to 5 %.
- [Metal comparisons](specs/gpu-renderer.md#checks) at 320 × 180 differed from software by less than 0.5% on average for each of six scenes covering bounced light, mirrors, haze and posed figures. These checks measure image quality. What the [lighting passes](specs/gpu-renderer.md#bounced-light-in-a-frame) take at 1920 × 1080 [was measured](specs/gpu-renderer.md#checks) on 2027-01-01. Two kernels for the light on people and other round things, and the software's light on dust in haze, came later: on 2027-01-02 [a picture of `load_bearing` took 17.0 ms with them instead of 12.7](specs/gpu-renderer.md#checks), and one of `first_light` 15.2 ms instead of 11.6. How fast rays for such light cross the voxels on a GPU [is measured](specs/gpu-renderer.md#rays-through-voxels-a-measurement).

The path tracer agrees with the formulas for a white ball in even light, a closed glowing box, a lamp, a glowing ball and a mirror within 0.3%. The FLIP value of the example pictures that NVIDIA publishes comes out equal to all six digits.

Most of the time goes into lighting. At 1280 × 720 and with one thread, most scenes take 55 to 100 ms, 145 to 185 ms with voxels or textured materials, 260 ms with a million triangles, 305 ms with a heap of voxel pieces, and 440 ms with 4,096 lamps. Where things stand close together, rays look for walls between probes and pixels. Since light no longer shows the edges of tiles, they look in more places, which added 103 ms for the heap and 31 ms for the million triangles. Pictures on the walls of the mill make it take 10 to 37% longer. 8 threads are 5.5 to 7 times as fast. Of what is left, shading usually takes half to two thirds and the search for light a tenth to a third, and more than half with a lot of metal.

**The PNG file is packed in parts,** one for every 90 rows at 1280 × 720, by the same threads. That takes 2 to 3.5 ms with 8 threads. With one thread it takes 10 to 18 ms, up to 5 ms more than packing in one piece. The files of the 23 scenes are 2 % smaller in all, and the worst is 1.2 % bigger. A whole `render.screenshot` of the powder house, seen by the client, in the middle of 30:

| Size | 1 thread | 2 | 4 | 8 |
| --- | --- | --- | --- | --- |
| 320 × 240 | 8.9 ms | 5.6 ms | 4.0 ms | 3.7 ms |
| 640 × 360 | 22 ms | 12 ms | 8.9 ms | 6.6 ms |
| 1280 × 720 | 68 ms | 37 ms | 21 ms | 12 ms |

Several threads also help when a few servers run side by side: four of them that took pictures of 640 × 360 without a pause managed 220 a second in all with one thread each, and 400 with 7. With eight servers the gain is small, and with fourteen there is none. So a server takes half of the computer's threads for a picture, at most 8, unless `--threads` says otherwise.

## What the others offer agents

Checked in December 2026.

- **Unity** 6.7 LTS ships a [command line for agents](https://unity.com/blog/unity-pipeline-meet-you-where-you-work) and [an MCP server in it](https://docs.unity.com/en-us/unity-cli/replace-mcp-server-unity-cli). It drives a running editor.
- **Unreal** has an [experimental MCP plugin](https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-mcp-in-unreal-editor), also in the editor. In 5.8 it took one call at a time, without authentication. [Version 5.9](https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-engine-5-9-release-notes) of 10 December adds tools, among them profiling and giving input to a running game's interface.
- **Roblox** Studio has a [built-in MCP server](https://create.roblox.com/docs/studio/mcp.md) with play control and screen capture.

So an MCP server is no longer an advantage by itself. Users report [lost connections when Unity reloads code](https://github.com/CoplayDev/unity-mcp/issues/1207) and [failures that Unreal reports as success](https://forums.unrealengine.com/t/unreal-mcp-codex-issue-analysis-report/2730883).

Benchmarks show where agents still fail. The best agent solves 54% of [GameDevBench](https://arxiv.org/html/2602.11103v2) and 53% of [GameLogicBench](https://arxiv.org/abs/2609.21562), where most failures ran without an error but behaved wrongly. Screenshots and video raised one model from 41% to 52% on GameDevBench.

**Our conclusion:** compete on proof. Conditions per tick, replay, undo and screenshots without an editor are what Cabal has and what those results ask for. The lead is getting smaller. We have not run Cabal on any of these benchmarks.

## Known limits

- Older files that omit solver state and files with edited bodies can resume with bodies awake. New saves include solver state after the first physics step, even in scenes without terrain or voxels.
- A fast body can pass through another moving body unless it has `ccd`.
- Long chains stretch when they swing or carry a weight, a ball with restitution 1 loses height, and a rare collision adds a little energy: see [the numbers](#correctness).
- A body can't rest on others that are far lighter. A plate on four boxes holds with 100 times their mass; with 1,000 times it sinks in by 2 cm, or 12 cm after a fall of 4 m, and with 8,000 times it goes through them to the ground.
- A very large slab of voxels is slow while it lands. A test in which one of 38 x 38 m hits the ground at an angle at 30 m/s takes 1.3 s for four ticks, with setting it up.
- How fast a collapse runs through a building is a value taken from a study of blasting, not from a measurement: 7.5 m/s. And while several buildings give way at once, they share the calculations, so each of them collapses more slowly.
- Buildings that stand on one another don't feel each other's weight when their loads are calculated, and none feels what pushes it sideways. Boxes and loose pieces that lie on it do count.
- A wall whose joints have all given way can stay up: its pieces stand on one another, held by friction, as long as each bears what it carries.
- The smallest piece that a building leaves has 64 voxels, a cube of 40 cm if they are 10 cm wide. The rest is rubble.
- A piece that starts deep inside other voxels, such as one that something else moved there, can shake and not come to rest.
- Rubble can take a long time to come to rest. Small stacks and leaning walls topple late, and what they hit cracks. In [256 mill trials](../examples/mill/README.md#measuring-first-rest-and-later-activity) starting after 1 to 128 ticks on each side, 106 in the west and 96 in the east reached first rest within 15 s. Half reached it within 13.8 s and the last after 29.4 s. With `heap FILE INPUT 1 128 --follow`, activity returned during the next 120 ticks in 86 of those 202 runs and 9 of the 54 later ones. Eight were active on the last tick, all from the first group. All 256 conserved each material at both checks, with no drift.
- Loose rubble is fixed: nothing pushes it aside. It gives way where too little holds it together and falls when its support goes, but a heavy piece that lands on a heap doesn't sink into it.
- A beam that lies on its side breaks at two thirds of what it bears upright, because the two calculations differ. And a piece that is crushed doesn't crumble: it cracks in two, which lose a few voxels at the edges of the crack and stand on each other.
- `voxel.check` can call a building overloaded that stands. All 162 simple rooms in the tests get the right answer. For small grounded rooms the solver now tries the balances it would reach after some joints wore. It stops before a crack and checks the forces against the original strengths. This lets some rooms stand without that wear. The search has a work limit and can still end too soon.
  - In a new sample of 2,000 rooms with different spans, floors and posts, 11 called overloaded by `422d39e` settled with wear alone. The new search missed 3. In 1,000 other layouts with shifted walls or posts, both searches missed the same 2 rooms, too large for a retry. In a further 2,000 smaller layouts with independently chosen wall thicknesses, the misses fell from 13 to 0. The old forward calculation ran for up to 400 ticks per room. All 1,753 rooms that cracked or shed pieces still got an overload warning. None timed out.
  - [Run the room comparison](../apps/cabal_voxel_bench/README.md) against the frozen results from `422d39e`. The seeds were `0x422d39e`, `0x7ce8700` and `0xc04861f`. The historical sample with 41 to 43 misses in 2,000 rooms could not be reconstructed.
  - The balance search updates joint loads in place. Each pass now borrows the buffers as slices so it checks for shared storage once per buffer. In 12 alternating release pairs per set on one thread of an M4 Max, the median totals for the load reports fell from 517 to 488 ms, 286 to 269 ms and 207 to 197 ms compared with `7bf53ba`. All nine non-timing fields matched for every room.
  - On the first set, a separate run in all six launch orders took a median 493 ms before the wear search (`422d39e`), 519 ms with the search and in-place updates (`7bf53ba`) and 487 ms with slices. The first load report for the 11,364-joint mill fell from 4.67 to 4.58 ms in 12 pairs against `7bf53ba`.
- All people who find their way in a game are of one size, and what moves, such as a lift, is no ground for them. Somebody who stands still in a narrow door blocks it.
- A crowd is slow at a door: three to four people a second leave through one of 2.4 m.
- Dust flows through walls, and chips stop only at those that stood still when something broke: see [what is missing](specs/effects-and-weather.md#what-is-missing-or-wrong).
- `audio.listen` hears the bang of a `voxel.explode` that a call makes between two ticks, but not what it broke. Of an explosion that a rule makes it hears both.
- What walls take away from a single sound is an estimate, 6 dB off on average while a building falls. All sounds together are right within 0.3 dB. [More about it](specs/sound.md#what-is-estimated-and-what-is-missing).
- While a game goes back in time and shows its pictures backwards, it is silent.
- A hall echoes as one room: no single echo comes back from a far wall. Outside a hall, hits, breaks and rubble in it ring on, but bangs and recordings only get quieter and duller.
- Figures and things smaller than half a metre don't stop sound, and only the 1,024 largest things do. A model without `sound_material` counts as brick.
- A recording that is replaced while `cabal play` runs is heard after a restart.
- The computed sounds have neither been compared with recordings nor judged by ear.
- Agent names are taken on trust. Everyone with the token has all rights.
- Two agents that save the same file overwrite each other.
- `vfx` emitters can't be removed one by one.
- Voxels aren't replicated: `net.*` sends the component that names a volume, but not what is in it.
- An edit inside an open transaction is refused when the voxel store is full of what the transaction and its batches still hold.
- Blood itself is pre-release (0.0.19), so a compiler update can break the build. The version is pinned.
