# Research: what "the most efficient and powerful engine" means in numbers, and the demo that shows it

Written 24 December 2026 for commit `d8149cc`. Numbers in brackets such as [3] point to the list of sources, all opened on 23 or 24 December 2026. Every number says who measured it: **vendor** (the maker of the product), **third party**, **this repository** (measured in one of the other reports), or **my estimate**. What the competition ships was checked on 24 December 2026. I ran no engine, no GPU program and no benchmark. Every time given for a future version of this engine is therefore a target and not a result.

## 1. Recommendation

1. Don't claim "the most efficient and powerful engine". No fair comparison supports it, and in physics, geometry, lighting, content and platforms others are ahead today.
2. Claim one sentence that can be proved: **a world that breaks, at 60 frames per second on a laptop, that can be replayed, rewound and tested to the last bit, by a person or by an agent.**
3. Measure twelve targets by script (section 3). Aim to lead in five, to draw level in four, and say openly that three stay behind.
4. Build the demo **"Load-bearing"**: a dark brick mill with a clock tower, seen in first person. The player breaks light into it, takes away its supports and brings it down.
5. Then the player rewinds. The mill stands up again, the same input gives the same collapse with the same hash, and another choice makes it fall another way.
6. At the end an agent reinforces the building through the public API, tests six variants, and the mill survives the player's own recorded attack.
7. It is a stronger first demo than the traveller in the storm from [characters-and-content](characters-and-content.md). It needs no animated character, plants or weather, and nearly every shot shows something that is hard to copy.
8. Keep the storm as the second demo, in the same renderer and with the same buildings.
9. Compare with Godot, Bevy, Box3D and Jolt ourselves. Have the owner check Unreal's licence first, and don't run Unity for this purpose, because its terms appear to forbid it [1].
10. Show something at every stage. The first clip needs only the voxel world and the software renderer.

## 2. Options compared

### The three demo concepts

Each lasts about three minutes and is playable.

| | **A. Traveller in the storm** | **B. Load-bearing** | **C. Bridge trial** |
| --- | --- | --- | --- |
| What happens | A masked traveller reaches a hill village. A storm comes, a tower falls, the sun returns | A mill is built from data, broken open, brought down, rewound, brought down differently, then reinforced by an agent | Agents design bridges. The player drives a loaded truck across, and the bridges bend, break or hold |
| Effect on a viewer | Highest beauty and mood; looks like a game | High: light through each new hole, the collapse, then the collapse in reverse | Medium; delights engineers |
| What others can't easily copy | Little. Large engines do weather and characters better | Exact rewind of a whole broken world with its rules, another outcome from the same moment, proof on screen | Many designs tested side by side |
| Physics, destruction, voxels, light | All, but the tower falls only once | All, in nearly every shot | Physics and destruction; little light |
| Agent workflow | Behind the scenes | In the first and the last shot | The centre |
| Content | Traveller (about 60,000 triangles), about 40 clips, 12 houses, about 60 props, about 40 surfaces, plants, music; pack of about 1 GB | One building, one yard, about 20 surfaces, about 12 props, one tool in the hand, about 25 sounds; pack below 400 MB (my estimate) | Valley, river, truck, about 10 surfaces |
| Missing features beyond milestones 1 and 2 of the roadmap | Skinning, clips, foot placement, plants, rain, wetness, smooth ground | Bounced light, dust, rewind | Vehicle, smooth ground, water, bending |
| Greatest risk | A stiff walk or a poor face of the hill spoils the whole impression, and no script sees it | It looks like one more voxel destruction demo | It looks like a technical test |
| Memory and frame time | Fullest frame: skin, plants, rain and explosion together | Fits, see section 3 | Easiest |
| Maturity of the parts | Shipped in many games | Voxel destruction shipped in a game; exact rewind of solids shipped in a library [27]; of a breakable building I found none | Shipped in games |
| **Verdict** | Second demo | **Build this** | Use its idea of testing variants inside B |

Judged strictly, A has two weaknesses. Its best features are the ones where a small team without artists is weakest, and its one collapse could be a prepared animation for all a viewer knows. B has a weakness too: **destruction alone is no longer news.** In 2026 the author of Teardown showed a prototype with structural integrity [2]. An 86 MB free demo with its own engine advertises "real-time structural stress collapse", a browser game promises the same, and one developer published a destructible voxel world for the browser that, they say, an AI model wrote [3]. The rewind, the second outcome and the proof have to carry B.

The straight walls of a mill also suit 10 cm voxels. Pitched roofs and a natural hill, as in A, show the grid.

### What made earlier demos convincing

| Demo | What it showed | Playable or scripted | Lesson |
| --- | --- | --- | --- |
| Lumen in the Land of Nanite, 2020 | A cave of scanned rock on PS5 [4] | Shown at the engine's announcement as a cave that players could explore | One place, one clear message |
| The Matrix Awakens, 2021 [5] | 16 km² city, crowds, simulated car crashes | Film, then a chase, then free exploration. "Relatively small core team" plus many partner studios (vendor) | People could download it for a limited time and walk around by themselves. The vendor advertises that the same crash never happens twice. We show the opposite |
| MegaLights, 2024 | More than 1,000 lamps with shadows on a PS5 [6]; later 941 lamps on screen in 5.51 ms at 1080p (vendor [6]) | Live on stage | One number that everyone remembers |
| Time Ghost, 2024 [7] | Hundreds of thousands of plants and other entities (vendor) | Film in real time. A user reports 60 fps on an RTX 4080 | Two of its projects can be downloaded, and the discussion shows that people took them apart |
| The Witcher 4, 2025 [8] | An open world with a crowded market | Real time on a PS5, without gameplay code | **The frame time of the whole run was published:** almost always 16.67 ms on PS5, drawn at 800p to 1080p (vendor slides, reported by the press) |
| Unrecord, 2023 [9] | Body-camera look | Video | Viewers called it fake until the makers showed the editor and a free camera |
| Tiny Glade, 2024 [10] | Walls that rearrange themselves | Free playable demo, two developers | One surprising behaviour beats a long list of features |
| Teardown, 2020 to 2026 [11] | Everything breaks | Shipped game | A small own engine can win where the large ones have prepared pieces |

So B needs a free camera, a hash on screen, a published frame-time curve and a download.

### What the competition ships

| Engine | New since 2025 | What it means for us |
| --- | --- | --- |
| **Unreal 5.9** (10 December 2026 [4]) | MegaLights ready for production and a lighter Lumen for 60 fps since 5.8 [12]. 5.9: faster Nanite culling, experimental browser target, more MCP tools with profiling, an assistant that can give input to a running game's interface [13] | Out of reach in geometry, lamps, tools and content. Its agent tools now cover playing and profiling too |
| **Unreal 6** (announced) | Early access around the end of 2027, Verse as the main language, transactions for large multiplayer worlds [14] (a third party's summary of the presentation) | Verse's transactions aim at the same problem as our undo |
| **Unity 6.7 LTS** (9 December 2026) | Bounced light without baking, neural texture compression, a command line for agents, play mode without domain reload in new projects [15] | Its slowest habit, the wait before play, is mostly gone |
| **Godot 4.6 to 4.8** | Jolt as the standard for new 3D projects; area lamps and HDR output in 4.7; 4.8 is current [16] | Free, small, and the engine of all three agent benchmarks below. The fairest rival |
| **Bevy 0.20** (October 2026) | Path tracer on Macs, mesh shaders [17] | Similar spirit: code first, no editor |
| **O3DE 26.10** | Experimental Apple Silicon, PhysX 5 only, robotics [18] | Aims at robotics |
| **Teardown's engine** | Multiplayer with destruction as deterministic commands and everything else sent as state [19] | Closest in spirit, and ahead in shipped experience |
| **The Finals** | Load calculation ("Strain") plus a new stage in which parts bend before they fall [20] | Collapse quality to aim for. No step times published |
| **Frostbite, id Tech 8, Decima, Snowdrop** | Light and destruction in shipped games; Battlefield 6 describes its destruction without times [21]. Frostbite's bounced light: 3.2 ms, then 2.5 ms (vendor [22]) | Not offered to the public, so no rival for users. I found no measured destruction times for any of them, and no frame budgets for Decima and Snowdrop |
| **Roblox** | Server-side physics with prediction. Staff: the engine is "non-deterministic", and repeating 100 ms costs 6.25 times the load [23] | Shows what exact replay is worth |

### Known complaints about efficiency

- **Shader stutter.** Epic says that compiling "can take tens of milliseconds or more for a single draw command", and that Fortnite prepares about 30,000 pipeline states in a match and uses about 10,000 [24]. Shaders compiled in advance by the store are supported since 5.8 [24].
- **Stutter while moving, noise and low resolution.** Digital Foundry named "the noise, the fizzle, the micro-traversal stutters, the Lumen issues, plus the low resolution" in an Unreal remake of 2025 [25], and earlier found poor use of many cores in 5.2 [25].
- **It is getting better.** One tester measured 66 fps in Unreal 5.4 and 78 in 5.6 at 1440p in the same scene, and 88 and 116 when the CPU was the limit (RTX 5080, i7-14700F [26]). A comparison made with 5.4 would be out of date.
- **Not found:** a careful measurement of native resolution against temporal upscaling, of Unreal's cook times, or of one scene in Unreal, Unity and Godot. Tables that circulate name no scene or hardware.

## 3. Design for this engine

### Targets

The hardware is the project's M4 Max (14 CPU cores, 32 GPU cores, 36 GB) unless stated. "Today" numbers come from [core-performance](core-performance.md) and [STATUS](../STATUS.md).

| # | Area | Target | Measured by a script as | Best competitor I could verify | Verdict |
| --- | --- | --- | --- | --- | --- |
| 1 | **Even frames** | Whole demo: 99th percentile ≤ 16.6 ms, 99.9th ≤ 20 ms, none above 33 ms, **no pipeline created after the first frame** | Work time per frame on CPU and GPU, pipeline counter | Witcher 4 demo: almost always 16.67 ms on PS5 [8] | **Can lead** over typical Unreal games on stutter: we have at most 16 shading classes instead of thousands of pipelines. That advantage shrinks with every material system we add |
| 2 | **Same result everywhere** | Demo of 10,800 ticks: one hash on three platforms, with 1, 2, 4, 8 and 14 threads, and with each renderer | Replay in CI | Box3D: same bits across platforms and thread counts [27] | **Lead** for a whole game (rules, voxels, physics). **Only level** for the solver |
| 3 | **Rewind and roll back** | Go back up to 15 s within one frame; 8 ticks with 1,500 awake bodies in 8 ms | Restore 100 random stored states, compare hash and time | Box2D lets a game store a world and restore it exactly; Box3D seeks backwards exactly, but only in recordings [27]. Roblox repeats 100 ms at 6.25 times the load [23] | **Can lead** for a whole game with rules and broken voxels. **Only level** for solids. Today undo of 5,000 entities copies 5.9 MB in 0.55 ms |
| 4 | **From a change to proof** | Load the demo, change one rule, run 600 ticks, answer: ≤ 3 s; with 1,000 resting entities ≤ 1 s | Wall clock of one CLI call | Unity needs 0.42 to 2.21 s just to enter play mode without domain reload, 6.2 to 10.7 s with it (Unity staff, hardware not named [28]) | **Can lead:** no editor, and ticks run faster than real time |
| 5 | **Agents finish correct work** | Same model, same tasks: at least 10 points more solved than with Godot | Hidden tests, 5 runs per task | Best agents on Godot: 53.8 % [29], 52.8 % [30], 41.5 % [31] | **May lead, unproven.** Most failures in [30] run but behave wrongly, which play tests should catch |
| 6 | **Light follows the hole** | 90 % of the change visible in frame 1, or within 8 frames with a history (my proposal) | "Wall gone" test against the path tracer | Lumen spreads updates over frames: "fixed update cost, variable lighting latency" (vendor [32]). No frame count found | **Level at best** until measured. The report on the [frontier](rendering-frontier.md) names what would decide it |
| 7 | **Solver speed** | Pyramid of 5,050 boxes: ≤ 9.5 ms on one thread, ≤ 2 ms on 8 | B1 of the physics report | Box3D 6.2 ms, PhysX 10.1 ms, Jolt 51.8 ms per step on one thread. Only Box3D's pyramid stood; PhysX needed 4 sub-steps and 39.2 ms for that (third party, i7-13700K; its author builds on Box3D's design [33]) | **Level** with PhysX and ahead of Jolt in stable stacks. Still behind Box3D: its author measured 9.1 ms on a slower M2 Air (from the physics report). **Today it is 21 times faster than we are** |
| 8 | **Destruction** | Explosion of 4 m and collapse in one tick ≤ 12 ms; a tower without its lowest storey falls, and an intact one stands for 10,000 ticks | Benchmark and tests of the voxel report | The Finals and Battlefield 6 ship it, Teardown has a prototype. No times published | **Level at best.** We can publish times, which others don't |
| 9 | **Size and start** | Player without content ≤ 25 MB; first picture of the demo ≤ 3 s after launch | File size, time stamps | Empty browser builds: Godot about 5 MB, Unity 7.7 to 10.7 MB, both compressed (third party [34]). Blank Unreal project "roughly 300 MB" (a tutorial, method not given [34]) | **Level** with Godot, ahead of Unreal. Our command-line program is 6.7 MB today, without player, sound or textures |
| 10 | **Geometry** | 1,000,000 instances and 300 million source triangles in 2.2 ms at 1707×960 | Fixed camera path | Nanite: about 2.5 ms plus 2 ms for materials on PS5 at about 2496×1404 (vendor [35]) | **Behind.** Same idea years later, with half the pixels and no artists to fill it |
| 11 | **Lamps and bounced light** | 4,096 lamps in 2.4 ms, bounced light in 2.2 ms | Time per pass, error against the path tracer | MegaLights: 5.51 ms on PS5 at 1080p for all direct light [6] | **Behind** in quality, because we do without ray-tracing hardware |
| 12 | **Breadth** | None | – | Unreal, Unity, Godot | **Behind:** platforms, editor, animation, assets, shipped games |

Rows 1 to 5 are the ones to lead in, 6 to 9 to draw level, and 10 to 12 to stay behind. Rows 3, 4 and 5 matter most, because they follow from the design and don't depend on winning a race for milliseconds.

### A comparison that is fair and can be repeated

The best model I found draws one seeded scene in several engines, warms up, alternates the engines in three rounds of 8 s and reports medians [36]. Godot also runs its own benchmark project (MIT) regularly and publishes the results [36].

| Test | What is equal | Engines |
| --- | --- | --- |
| **X1 Solids:** pyramid, pile, brick wall hit by a ball | Positions, masses, friction and tick from one JSON file; drift reported beside time | Box3D, Jolt, Godot, Bevy with a physics plugin, later Unreal |
| **X2 Bistro:** a street of 2.8 million triangles (CC BY 4.0 [37]) | Mesh, camera path, sun, exposure; 1080p and 1440p without upscaling, then with each engine's own upscaler | Godot, Bevy (a benchmark project exists [37]), later Unreal |
| **X3 Hole in the wall:** a closed room, one wall removed | Frames until 90 % of the final brightness; error of the final picture | Godot, later Unreal |
| **X4 Change and prove** | The same rule change, the same condition to check | Godot; for Unity only the published numbers |
| **X5 Empty project** | Size compressed and unpacked, time to first picture | Godot, Bevy, later Unreal |

Rules for all five:

1. Release builds, the newest stable version, settings as the engine's own documentation advises.
2. Warm-up, three alternating rounds, median and 99th percentile, raw frame times published.
3. **Speed always beside error.** Each picture is compared by FLIP [38] with one offline reference, because an engine that draws less is faster.
4. Project files and scripts are public, and users of the other engine are asked for corrections before we publish a claim.
5. Two computers: the Mac, and a PC as soon as Vulkan works. On Macs Epic calls Nanite "beta" and MegaLights "experimental" [39], so a win there says nothing about Unreal on a PC.

**Needed in Cabal:** glTF textures, the player, time per pass, and a converter from the test files to a scene. **Needed for the others:** one generator script per engine that reads the same files.

**Licences.** Unity's terms forbid using it or data from it "for competitive analysis (including benchmark testing)" to build a product that "substantially replicates" one of theirs, and allow agents only through approved interfaces [1]. Godot is MIT [1]. In Unreal's EULA, read in an archived copy from 10 December 2026, I found no clause about benchmarks or competing products [1]. That is a text search and no legal advice.

### The demo, shot by shot

Place: a brick mill of about 20×20×24 m (4.4 MB of voxels by the voxel report's estimate) with a wooden upper floor, iron columns and a clock tower, in a walled gravel yard at low sun. **The clock shows the scene's time,** so everybody sees when it runs backwards. A shot ends when the player has done the thing, not after a time. The times are those of the recorded run.

| Shot | What one sees | Features | Assets |
| --- | --- | --- | --- |
| **1. It is built** 0:00–0:20 | An empty yard. The recipe scrolls by, and the mill rises from its commands. The clock starts | Voxel recipe and chunk meshes, sun shadows, sky, player window | Mill recipe, yard, 8 surfaces, clock |
| **2. First light** 0:20–0:50 | Inside it is nearly dark. A hammer breaks bricks, a sunbeam falls through dust, and the room brightens | Carving, loose parts, bounced light, fog, sound from impacts | Hammer, 6 surfaces, 10 lamps |
| **3. Weight** 0:50–1:10 | The player topples racks. 1,000 crates, chains and lamps fall, and the floor creaks | New solver, joints, moving lamps | Crate, rack, chain, lamp |
| **4. Load-bearing** 1:10–1:40 | A key shows the load in colour. One column after another goes. The mill sags, cracks and falls, the tower last | Load calculation, explosion, debris, dust, resolution drop | Charge, load colours |
| **5. Back** 1:40–2:05 | The player holds a key. Dust and bricks fly back, and the clock turns backwards. Then the same input again, seen with a free camera. Two hashes appear, and they are equal | Rewind, replay, free camera, text | – |
| **6. Another way** 2:05–2:25 | Same moment, another column. The tower falls the other way, and the hash differs | Restore and branch | – |
| **7. It holds** 2:25–3:00 | An agent reads the load, adds a steel frame and tests six variants. The player's recorded attack runs again. The mill stands with holes in it, full of light. End card: frame-time curve, hash, download | Play tests on several cores, API session as recording | Steel recipe, text |

The agent's session in shot 7 is a recording and is labelled as one. Anybody can connect their own agent over MCP and let it try instead. The demo never needs a network.

**GPU time per shot, in ms.** Base: the budget of [rendering](rendering.md) (15.2 ms, 1707×960 upscaled to 2560×1440) with the decisions of the [overview](README.md): clouds take at most 0.5 ms from the reserve, debris 0.7 ms in normal play, and an explosion is drawn at 1280×720. All values are estimates.

| Shot | Upload, clusters (1, 2) | Shadows (3) | Materials (4) | Light (5–7) | Sky, fog, dust, glass (8, 9) | Debris (10) | Upscaling, post, text (11, 12) | **Sum** | Left of 16.6 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Base | 2.7 | 1.8 | 1.5 | 5.2 | 1.5 | 0.7 | 1.8 | **15.2** | 1.4 |
| 1 | 3.0 | 1.8 | 1.5 | 5.2 | 2.0 | 0 | 1.8 | **15.3** | 1.3 |
| 2 | 2.8 | 2.2 | 1.5 | 5.2 | 1.5 | 0.7 | 1.8 | **15.7** | 0.9 |
| 3 | 2.7 | 2.2 | 1.5 | 5.2 | 1.5 | 0.7 | 1.8 | **15.6** | 1.0 |
| 4, 5, 6 | 3.2 | 2.6 | 0.9 | 3.1 | 1.4 | 2.5 | 1.8 | **15.5** | 1.1 |
| 7 | 2.8 | 2.2 | 1.5 | 5.2 | 1.5 | 0.7 | 2.0 | **15.9** | 0.7 |

- **Collapse (shots 4 to 6).** 1280×720 has 56 % of the pixels. Materials, light and air shrink from 8.2 to about 4.8 ms (56 % would be 4.6, but not everything shrinks). That pays for 0.5 ms more upload, 0.8 ms more shadows, 0.6 ms more dust and 1.8 ms more debris. The physics report wants 3 ms for 25,000 drawn pieces. At its rate 2.5 ms draws about 20,000, far more than the 4,000 of the voxel report. While the charges of shot 7 go off, this row holds there too. Clouds seen through the broken roof would take up to 0.5 of the 1.1 ms left.
- **Shadows** are the weakest number: `rendering.md` calls its 1.8 ms "the riskiest number here", and a collapse redraws the most. If they take 4 ms, dust and debris have to shrink.

**CPU time per shot** (targets, 8 threads). The tick, voxel meshes and drawing work overlap, so each needs to stay below a frame by itself.

- **Shot 1:** recipe commands spread over 20 s, at most 4 ms per tick (my estimate). **Shot 2:** one hole at a time, below the 8 ms that the voxel report plans for a 4 m explosion.
- **Shot 3:** about 2,000 awake bodies, 1 ms, and 2 ms at first contact (physics report).
- **Shots 4 to 6:** explosion and collapse in one tick, at most 256 live voxel pieces plus the crates: 12 ms, as the overview decided. The rewind restores a stored state within one frame.
- **Shot 7:** first six test worlds on other cores while the mill rests, 600 ticks at up to 4 ms = 2.4 s each (from the physics report's one-thread budget). Then the attack, as in shot 4.

### How the rewind works

- **Truth.** `capture_state` runs every 30 ticks. It stores only what changed, as the overview decides for all stores, and voxel bricks are never changed in place. Rewinding stops only on such a state, so nothing has to be computed again.
- **Picture.** Between two states the player shows stored positions: 1,300 bodies × 28 bytes × 900 ticks = 33 MB for 15 s. Dust and small fragments are formulas of a record and the tick, so they run backwards without storage. Fragments that collide on the GPU can't, and fade out.
- **Input.** "Go back to tick N" is a recorded command. A replay of the whole demo therefore contains its rewinds.
- **Limits.** `MAX_REWIND_TICKS` 900 and `MAX_REWIND_BYTES` 256 MB; beyond them the oldest states go. 15 s reach back to the last column, not to the start of shot 4. The physics report expects up to 15 MB of contact records per state in a large collapse, so 30 states could need 450 MB. **Whether they compress or have to be rebuilt is open,** see bet 1.

### Where it plugs in

- **`cabal_runtime`:** ring of states, `rewind` as a recorded command, hashes at checkpoints, counters per system and tick.
- **`cabal_render`, `cabal_metal`:** time per pass, pipeline counter, load colours, a free camera that never touches the simulation.
- **`cabal_cli`:** `cabal play --record` and `--bench out.json`. **`scripts/`:** `check_demo.py` for the list below, and `compare/` with generators for X1 to X5.
- **Demo folder:** recipes, input recording, agent recording, origin record of every asset.

### When is the demo finished?

`scripts/check_demo.py` decides. Every line is a pass or a failure.

| Check | Passes when |
| --- | --- |
| Frame times | Five runs in a row on mains power meet target 1, so heat is included; no tick above 12 ms, no restore above 16.6 ms |
| Replay | State hash every 60 ticks equal on three platforms, five thread counts, and without a renderer, with the software renderer and with the GPU. Both collapses of shot 5 end in the same hash, shot 6 ends in another |
| Story | `sim.expect`: the tower's top is below 6 m after shots 4 and 6; in shot 7 it stays above 20 m for 600 ticks |
| Log | No error, no warning, no pipeline created after the first frame |
| Pictures | Two ticks per shot: at least 99 % of pixels show the same entity as the software renderer, mean difference below 4 %; light against the path tracer within the limits that `rendering.md` sets |
| Light | Target 6 at the moment of the first hole |
| Memory | Peak ≤ 3 GB (my estimate); after 100 rewinds at most 1 % more than after the first |
| Package | ≤ 400 MB, every asset with source, licence and hash |
| Wild players | 200 seeded random input streams of 10,800 ticks: no crash, no refused restore, no tick above 12 ms |
| Agent | A fresh agent with only the public description reinforces the mill in at least 8 of 10 tries. The play test judges, not the agent |

The GPU lines run on the one test machine, all others in CI. **A script can't tell whether the demo is beautiful or exciting.** That needs the owner and a few strangers.

## 4. Build order

Sizes are relative: S, M, L. "Roadmap" means [ROADMAP.md](../ROADMAP.md) at `d8149cc`.

| Step | Size | Needs | Check | What there is to see |
| --- | --- | --- | --- | --- |
| 1. **Counters and speed files:** time per system and tick, JSON output, ratio to a fixed loop | S | – | A slowdown of 25 % fails | A chart of today's gap to Box3D, published as it is |
| 2. **X1 and X5** against Box3D, Jolt, Godot, Bevy | M | 1 | Two runs agree within 5 % | First public comparison, one that we lose |
| 3. **Rewind with today's boxes:** ring of states, recorded command | M | – | 100 random stored states come back with their old hash | Clip: a tower of boxes falls, rises and falls again |
| 4. **Mill as recipe,** two outcomes as play tests | S | Roadmap 1.2, 1.5 | Tower falls without columns and stands with them; same hash on three platforms | Clip from the software renderer. At about 0.1 s per picture at 1280×720, 600 pictures take a minute |
| 5. **Rewind for voxels** | M | 3, 4, roadmap 1.6 | Explosion and rewind 1,000 times: memory and hash unchanged | The mill rises again |
| 6. **Grey mill, playable:** window, hammer, charge, free camera | M | 4, roadmap 2.2, 2.3 | Frame times, random players | **First thing to give to strangers.** Plain colours, sun shadows |
| 7. **Crates, chains, sound** | M | 6, roadmap 2.4, 2.6 | Shot 3 within budget; mixer output in silent mode | Shots 1 to 6 without bounced light |
| 8. **Agent shot:** load report, six test worlds, recorded session | M | 4 | The agent line of the list above | Clip of an agent saving the building. Can be shown before step 6 with software pictures |
| 9. **Light and dust** | L | 6, roadmap 3.2 to 3.5 | Target 6, picture tests | Shot 2 as intended |
| 10. **X2, X3, X4** | M | 9, roadmap 3.2 | Raw data and projects public | Comparison with error beside speed |
| 11. **Finish:** assets, balance, end card | M | 5, 7, 8, 9 | `check_demo.py` passes | The demo with its frame-time curve |

Steps 1 to 3 need no other topic and can start now. If step 9 fails its budget, steps 1 to 8 still make a complete demo with sun, lamps and shadows. The storm demo would follow step 11 and add roadmap 2.5 (characters) and the weather part of 3.5.

## 5. Bets

| Bet | What speaks for it | What could kill it | Smallest experiment |
| --- | --- | --- | --- |
| **1. Rewinding a collapse is the moment that people remember** | It shows determinism, undo and voxels at once, without explanation. I found no engine that ships it for a structural collapse, but a few searches prove little | It isn't a new idea: Unreal users have played recorded destruction backwards, and rewound and changed 30 s of physics [40]. States too large for 15 s. Viewers who take it for a video played backwards, which shot 6 answers | Step 3 with 1,000 boxes. **Continue if a restore takes at most 16 ms, 15 s fit into 256 MB, and three of five strangers can say afterwards what was special** |
| **2. Agents do measurably better work with this engine** | Seeing the result raised one model from 41.1 % to 52.0 % on Godot tasks [29]. Most failures on another test run, but do the wrong thing [30]. Conditions per tick aim at exactly that | Models know Godot from training and have never seen our API. Or the tasks get easier when we translate them | 10 logic tasks by somebody who didn't design the API, for Godot and Cabal, same model, 5 runs, hidden tests. **Below 10 points of difference we don't claim it.** I didn't check the licence of the existing task sets |
| **3. "Speed at equal error" becomes the comparison that others accept** | The usual tables compare frame rates of different pictures. A public file with time and error is harder to argue with | Engines whose materials and exposure can't be matched, so that the error measures the converter | A white room with one lamp and one hole in Godot and in our path tracer. **Continue if the direct light agrees within 2 %** |

## 6. What not to do

- **Don't say "fastest" or "most powerful".** One counter-example ends the claim, and Box3D is one today.
- **Don't benchmark Unity ourselves,** because of its terms [1]. Quote published numbers, or let an independent person decide to test.
- **Don't compare unlike things:** an old version (Unreal gained about 18 % at 1440p from 5.4 to 5.6 in one test [26]), an upscaled picture with a native one, or generated frames.
- **Don't start with the storm, and don't add shots.** Characters, plants, rain, water and vehicles each bring their own way to look cheap.
- **Don't fake a shot.** No prepared collapse, no camera path that hides a hitch. If something is a recording, the screen says so.
- **Don't build a live connection to a language model into the demo.** It costs money, needs a network and gives a different result each time.

## 7. Open questions

For a measurement:

1. Do shadows during a collapse fit into 2.6 ms? Nobody has published a comparable number.
2. How large is a stored state in the middle of a collapse, and does it compress?
3. How many frames do Godot and Unreal need until light follows a removed wall (X3)?
4. Does a laptop hold target 1 for 15 minutes, or does heat slow it down?
5. Does the simple load model fall believably? The Finals added a bending stage to its own [20].

For the owner:

1. Is a first demo without a visible character acceptable?
2. May the mill look like fine blocks where it breaks, or does it need the detailed skin of the voxel report first?
3. Who reads Unreal's EULA with a lawyer's eye, and should we ask Unity for permission in writing?
4. Is there a PC with an NVIDIA or AMD card? Without one, every comparison is about Macs only.
5. Do we publish the early comparisons that we lose? I advise it, because it makes the later ones credible.

### Statements in the repository to correct

- [STATUS.md](../STATUS.md), "What the others offer agents", names Unreal 5.8. Version 5.9 appeared on 10 December 2026 with more tools, among them profiling and giving input to a running game's interface [13]. Unity 6.7 LTS, a day older, has a command line that agents can use [15]. "Compete on proof" still holds, but the lead is smaller.
- STATUS.md, "Speed": "1.4 ms settled" is the time when boxes *sleep*. Awake, 1,000 stacked boxes take 5.7 to 6.0 ms and 2,000 take 11.5 to 12.0 ms ([core-performance](core-performance.md)). "Up to about 2,000 moving bodies" leaves under 5 ms of a frame for everything else.
- [physics.md](physics.md) calls our exact restore "better than Box3D" and quotes its FAQ, which says it "does not have rollback determinism". The FAQ still says so, but Box3D's recordings now contain exact snapshots and can seek backwards [27]. Same bits on several platforms no longer set a solver apart either. What remains special is that both cover the whole game.
- [ROADMAP.md](../ROADMAP.md), part 4, builds on the content report alone. With this recommendation the demo doesn't need 2.5 (characters) or the rain in 3.5.

## 8. Sources

1. [Unity Terms of Service](https://unity.com/legal/terms-of-service), 16 November 2026: ban on competitive benchmarks, rules for agents; [Unreal EULA](https://web.archive.org/web/20261210172854id_/https://www.unrealengine.com/eula/unreal), archived 10 December 2026; [Godot licence](https://godotengine.org/license/)
2. [80 Level on the structural integrity prototype](https://80.lv/articles/this-real-time-voxel-building-demolition-is-so-satisfying) by Teardown's author
3. [SuperDestruction, free demo](https://gen2008.itch.io/superdestruction/devlog/1821446/superdestruction-free-demo-is-out-now-86mb-custom-c-voxel-destruction-fps): own engine, 170 days, 86 MB (author); [Voxplode](https://www.crazygames.com/game/voxplode-destruction-sim): browser game with collapse, November 2026; [Report on a browser voxel engine written by an AI model](https://www.iholyshit.com/en/matt-shumer-destructible-voxel-engine): its video was captured frame by frame
4. [Unreal Engine 5, Wikipedia](https://en.wikipedia.org/wiki/Unreal_Engine_5): release dates, first PS5 demo
5. [Epic on The Matrix Awakens](https://web.archive.org/web/20230130032322id_/https://www.unrealengine.com/en-US/blog/introducing-the-matrix-awakens-an-unreal-engine-5-experience) (archive): structure, size, team, crashes
6. [Push Square on MegaLights](https://pushsquare.com/news/2024/10/watch-unreal-5s-seriously-impressive-megalights-tech-demo-running-on-a-ps5): more than 1,000 lamps, live; [MegaLights, SIGGRAPH 2025](https://advances.realtimerendering.com/s2025/content/MegaLights_Stochastic_Direct_Lighting_2025.pdf): PS5 times
7. [Making of Time Ghost](https://discussions.unity.com/t/making-of-time-ghost-using-dots-ecs-for-more-complex-environments/1537850): method, users' measurements
8. [PC Gamer on the Witcher 4 demo](https://www.pcgamer.com/hardware/i-think-its-a-safe-bet-the-witcher-4-will-run-just-as-well-as-its-tech-demo-after-talking-with-ue5-devs-and-analyzing-unreal-fest-tech-data): frame times, resolution
9. [PC Gamer on Unrecord](https://www.pcgamer.com/unrecord-dev-posts-noclip-video-to-prove-the-realistic-bodycam-fps-isnt-fake): doubts and proof
10. [80 Level interview on Tiny Glade](https://80.lv/articles/exclusive-tiny-glade-developers-discuss-bevy-proceduralism-publishers-cozy-games): team of two, demo
11. [PC Gamer on Teardown](https://www.pcgamer.com/one-million-copies-and-5000-mods-later-teardowns-creator-is-just-getting-started): sales, mods; [80 Level on its technology](https://80.lv/articles/teardown-developer-breaks-down-multiplayer-and-voxel-destruction-tech): prepared pieces against voxels
12. [Unreal 5.8 released](https://gamefromscratch.com/unreal-engine-5-8-released/): MegaLights, Lumen Lite, MCP plugin
13. [Unreal 5.9 release notes](https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-engine-5-9-release-notes)
14. [Notes on State of Unreal 2026](https://note.com/creator_gaku/n/nfeba868c3329?hl=en): Unreal 6 plans, machine-translated blog
15. [Unity 6.7 LTS](https://unity.com/blog/unity-6.7-lts-is-now-available)
16. [Godot 4.6](https://godotengine.org/releases/4.6/): Jolt as standard; [Godot 4.7](https://godotengine.org/releases/4.7/): area lamps, HDR; [Godot 4.8](https://godotengine.org/releases/4.8/)
17. [Bevy 0.20](https://bevy.org/news/bevy-0-20/)
18. [O3DE 26.10 release notes](https://docs.o3de.org/docs/release-notes/2610-0-release-notes/)
19. [Teardown multiplayer](https://blog.voxagon.se/2026/03/13/teardown-multiplayer.html): deterministic commands, the rest as state
20. [The Finals' new destruction](https://ixbt.games/en/news/2026/10/05/roman-smirnov-pokazal-ulucsennoe-razrusenie-okruzeniia-v-the-finals-suter-avtorov-arc-raiders-polucit-bolsoe-obnovlenie.html): Strain and the bending stage
21. [EA on Battlefield 6](https://www.ea.com/en/news/how-battlefield-6-redefined-destruction): description, no times
22. [Frostbite's bounced light, SIGGRAPH 2024](https://advances.realtimerendering.com/s2024/content/EA-GIBS2/Apers_Advances-s2024_Shipping-Dynamic-GI.pdf)
23. [Roblox staff on server authority](https://devforum.roblox.com/t/server-authority-tech-deep-dive-engineering-insights/4624565)
24. [Epic on shader stutter](https://web.archive.org/web/20251118102845id_/https://www.unrealengine.com/en-US/tech-blog/game-engines-and-shader-stuttering-unreal-engines-solution-to-the-problem) (archive); [Shader delivery in Unreal 5.8](https://wccftech.com/unreal-engine-5-8-adds-microsoft-advanced-shader-delivery-support-potentially-addressing-one-of-ue5s-biggest-pc-gaming-problems-shader-compilation-stutter/)
25. [Digital Foundry on a Halo remake](https://www.purexbox.com/news/2025/10/digital-foundry-impressed-by-halo-campaign-evolved-but-worried-about-unreal-engine-5), quoted by Pure Xbox; [Digital Foundry on Unreal 5.2](https://wccftech.com/unreal-engine-5-2-improved-shader-compilation/), reported by Wccftech
26. [Unreal 5.4 against 5.6](https://www.pcguide.com/news/unreal-engines-new-5-6-update-is-the-performance-upgrade-weve-been-waiting-for-benchmarks-show/): one tester, one scene
27. [Announcing Box3D](https://box2d.org/posts/2026/06/announcing-box3d/): determinism across platforms, recording and replay; [its FAQ](https://raw.githubusercontent.com/erincatto/box3d/main/docs/faq.md) on threads and rollback; [its recordings](https://raw.githubusercontent.com/erincatto/box3d/main/docs/recording.md): snapshots, seeking; [Box2D replay](https://box2d.org/posts/2026/06/replay/): snapshot and restore for games
28. [Unity staff on play-mode times](https://discussions.unity.com/t/path-to-coreclr-2026-upgrade-guide/1714279), post 138: four projects, "quick test"
29. [GameDevBench](https://arxiv.org/abs/2602.11103): 333 Godot tasks, effect of pictures
30. [GameLogicBench](https://arxiv.org/abs/2609.21562): rules checked every tick
31. [GameCraft-Bench](https://arxiv.org/abs/2606.17861): 140 Godot tasks
32. [Lumen, SIGGRAPH 2022](https://advances.realtimerendering.com/s2022/SIGGRAPH2022-Advances-Lumen-Wright%20et%20al.pdf): update cost and latency
33. [aephysics, pull request 256](https://github.com/aether-lang-dev/aephysics/pull/256): Box3D, Jolt and PhysX on one computer
34. [Godot and Unity in browsers](https://app.cinevva.com/guides/godot-vs-unity-web-games): sizes of empty builds; [Tutorial on Unreal package size](https://forums.unrealengine.com/t/1950640.json): blank project, 2024
35. [Nanite, SIGGRAPH 2021](https://advances.realtimerendering.com/s2021/Karis_Nanite_SIGGRAPH_Advances_2021_final.pdf)
36. [One scene in five engines](https://github.com/orktes/jsui/pull/130): method of alternating rounds; [Godot benchmarks](https://github.com/godotengine/godot-benchmarks) (MIT) and their [results](https://benchmarks.godotengine.org/)
37. [Amazon Lumberyard Bistro](https://developer.nvidia.com/orca/amazon-lumberyard-bistro): triangles, CC BY 4.0; [Bevy Bistro example](https://github.com/DGriffin91/bevy_bistro_scene): camera path and benchmark key; MIT or Apache 2.0
38. [FLIP](https://raw.githubusercontent.com/NVlabs/flip/main/README.md): picture difference; BSD 3-clause
39. [Unreal on macOS](https://dev.epicgames.com/documentation/en-us/unreal-engine/macos-development-requirements-for-unreal-engine): beta and experimental features
40. [Destruction played backwards in Unreal](https://gregkelley.squarespace.com/scipting/reversetime) from a recorded cache; [time rewind demo](https://forums.unrealengine.com/t/1184179.json) for Unreal, 2023, MIT
