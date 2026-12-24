# Status

As of 0.1, December 2026. **Cabal is not yet a replacement for Unity or Unreal.** It is a tested simulation engine with an unusually good interface for agents and a large gap in presentation: drawing, sound, characters and platforms.

## Compared with Unity and Unreal

| Area | Cabal today | What is missing |
| --- | --- | --- |
| Agent interface | 146 described methods, 18 MCP tools, stdio and HTTP, errors that say how to fix the call | |
| Verification | play tests with conditions per tick, recordings, undo of the whole engine, going back up to 15 seconds, bit-identical results on three platforms | |
| Several agents at once | leases, named agents, messages | tokens per agent, leases on files |
| Game logic | rules as data, behavior trees; Blood code for games that link the engine | a scripting language for games that don't |
| Physics | boxes, spheres, capsules, planes, five kinds of joints, continuous collision, sleeping | compound shapes, convex hulls, triangle meshes, height fields, characters, vehicles |
| Rendering | software renderer for screenshots: metal/roughness, shadows, bloom | drawing games in a window with the GPU (there is an [experimental GPU renderer](specs/gpu-renderer.md) for screenshots on Macs), textures, transparency, anti-aliasing, global illumination |
| Models | `.glb` geometry and material factors | skins, animation, textures, other formats |
| Animation | clips, eases and springs on properties, inverse kinematics; skeletons and blending of poses as library code that no method reaches | skinned models, clips from files, state machines |
| Sound | analysis and synthesis of files | playing anything |
| Interface in the game | nothing | text, images, layout, input focus |
| Navigation | one-level mesh, paths, crowds | several levels, links, updates by tile |
| Terrain | height map with materials | collision, navigation and drawing |
| Destructible worlds | buildings of voxels from recipes; edits, explosions, also from rules, layers as text, rays, loose parts; undo, saving, recordings. The library also throws lumps and splinters and lets buildings collapse, which agents can't reach yet | drawing, collision, fragments and falling parts as bodies, a collapse that fits a tick |
| Multiplayer | rollback, replication and packet code, tested in simulation | matches through the API, a network transport |
| Platforms | engine: macOS arm64, Linux x86-64 and arm64. Demo games: macOS and browsers | Windows, iOS, Android, consoles, signed builds |
| Editor | a small macOS viewer | most of an editor |

## What is tested, and how

| Check | Covers |
| --- | --- |
| 740 unit and property tests | every package |
| `smoke_test.py` | the finished binary over stdio, HTTP and MCP, with eight agents at once |
| `check_determinism.py` | 286 answers of one session, identical to the last bit on macOS arm64, Linux arm64 and Linux x86-64 |
| `fuzz_engine.py` | random and hostile calls; undo, saving, replay and going back restore every hash |

CI runs all of these on macOS arm64, Linux x86-64 and Linux arm64.

## Speed

Measured on a 14-core Apple silicon Mac, release build, one thread.

| What | Time |
| --- | --- |
| Physics tick, 1,000 boxes in stacks | 1.4 ms asleep, 5.2 ms at rest but awake, 6.0 ms at worst while landing |
| Physics tick, 2,000 boxes in one heap | 19 ms falling, 22 ms after 5 s |
| `sim.step` of one tick, 5,000 entities without physics | 0.5 ms |
| `sim.rewind`, 5,000 entities of which 1,000 are awake boxes | 1.8 ms |
| Storing one state of that game | 0.7 ms and 7.7 MB, so 15 seconds at every 30 ticks take 239 MB |
| Picture 320 × 240, 100 objects with 111,000 triangles, shadows (scene `hundred-objects`) | 10 ms |
| Picture 1280 × 720, same scene | 90 ms |
| Calls over HTTP, 8 agents | about 13,000 per second |
| Explosion of 4 m radius in a voxel house, 28,000 to 143,000 voxels of 10 cm removed, with undo and hash | 0.2 to 0.4 ms * |
| Loose parts after it | under 0.1 ms * |
| Loose parts after a cut through a whole storey, 750,000 voxels come off | 1.3 ms * |
| Largest explosion allowed, 12.8 m radius, 6,300 bricks changed | 9 to 10 ms * |
| Explosion of 3 to 4 m radius in a voxel mill, with lumps, loose parts and up to 64 new volumes | 0.4 to 0.8 ms * |
| Loads in the mill, 1.7 million voxels and 11,400 joints, per tick | nothing while it stands, 5 to 7 ms while it collapses, 9 ms at worst * |
| Undo state and world hash of 1,000 entities, without voxels and with 100 MB of them | 0.2 ms both times * |
| `voxel.explode` in that game | 0.2 to 0.9 ms * |
| Writing and reading a saved game with that house, stored as its recipe | 0.4 ms and 29 ms * |
| The same with 100 MB of voxels, 18 MB as a file | 95 ms and 116 ms * |

The pictures are measured with `cabal_bench frames`, without packing the PNG file.

\* `cabal_voxel_bench`, the last four rows `cabal_voxel_bench engine`, best and median of 5 runs, on a machine busy with other work.

A frame at 60 Hz lasts 16.7 ms. 1,000 stacked boxes take about a third of that, and a heap of 2,000 more than all of it. The renderer doesn't fit play at all, and isn't meant to.

## Physics in detail

Measured in December 2026 with scenes for judging the next solver. Two commands print the tables, a third the effect of a late input; `--json` prints JSON.

```sh
blood run --release cabal_bench.main -- speed     # about 1 minute; --only P for the heap of 2,000 boxes
blood run --release cabal_bench.main -- checks    # about 1.5 minutes
blood run --release cabal_bench.main -- rewind    # about 30 seconds
```

### Time per tick

One thread, best of 5 runs, on a Mac that other programs were using (load 13 before, 9 after; 19 and 14 for the heap). Physics only, without the rest of the engine's tick. "Limit" is what the plan asks of the next solver.

| Scene | Ticks | Average | Worst | Limit |
| --- | --- | --- | --- | --- |
| Pyramid of 5,050 boxes, sleeping off | 20 | 79.5 ms | 83.2 ms | average 9.5 ms |
| 196 pyramids, 10,780 boxes, sleeping off | 12 | 139 ms | 142 ms | average 20 ms |
| Net of 10,000 balls, 19,800 joints, sleeping off | 20 | 40.0 ms | 40.8 ms | average 14 ms |
| 1,000 boxes in stacks, landing | 60 | 4.7 ms | 6.0 ms | worst 2 ms |
| The same after 5 s, kept awake | 60 | 5.2 ms | 5.4 ms | average 0.7 ms |
| The same after 5 s, all asleep | 60 | 1.4 ms | 1.4 ms | |
| 50,000 boxes, all asleep | 3 | 140 ms | 140 ms | 0.2 ms |
| Wall of 10,000 bricks, hit by a 2 t ball | 12 | 154 ms | 156 ms | average 4 ms, worst 8 ms, on 8 threads |
| Creating 5,000 pieces in one tick | | 0.3 ms | | 2 ms |
| The first tick with these pieces | 1 | 200 ms | | |
| Copy of the world and 8 ticks, 1,500 boxes landing | 8 | 51.6 ms in all | | 8 ms on 8 threads |
| The same at rest, kept awake | 8 | 64.6 ms in all | | 8 ms on 8 threads |
| Heap of 2,000 boxes, falling | 120 | 18.6 ms | 22.0 ms | |
| The same after 5 s, kept awake | 30 | 21.8 ms | 22.5 ms | |
| The same after 15 s, sleeping on | 30 | 26.5 ms | 26.9 ms | |

- **"Settled" most likely meant asleep.** This page used to give 1.4 ms for 1,000 "settled" boxes, without a way to repeat it. Sleeping boxes take exactly that long. Boxes that lie still but are kept awake take 5.2 ms.
- **Sleeping isn't free.** The time grows with the number of sleeping bodies.
- **A large heap doesn't fall asleep quickly.** After 15 s, 1,835 of the 2,000 boxes were still awake.
- The four largest scenes run for fewer ticks than the plan says. With all of its ticks (`--full`, 100 to 200, best of 2 runs, load 8 to 23) the averages were 90, 161, 66 and 192 ms.
- Convex hulls and triangle meshes are left out, because the solver doesn't have them.

### Correctness

28 of 36 numbers are within the plan's limits or were only recorded. These 8 miss:

| Test | Measured | Limit |
| --- | --- | --- |
| Top box of a stack of 10 moves sideways | 12.9 mm, or 13.1 mm kept awake | under 10 mm |
| Top box of a stack of 20 moves sideways | 187 mm, or 216 mm kept awake | under 10 mm |
| Chain of 100 links, swinging from level, stretches | 3.5% | under 1% |
| Chain with a weight of 100 links stretches | 2.5% (0.16% with 16 substeps) | under 2% |
| Ball with restitution 1 rises above its start in 10 bounces | 0.40 m after a drop of 5 m | 0 |
| Bodies at 100 m/s go through a 10 cm wall without `ccd` | 48 of 108 | 0 |

- **Within the limits:** no stack fell in 60 s, no box of a pyramid 30 boxes wide moves more than 17 mm, friction and rolling follow the formulas, a box carries 100 times its mass, a hanging chain stretches 0.8%, and nothing went through the wall at 100 or 400 m/s with `ccd`.
- **Open:** the plan doesn't say whether its bodies at 100 m/s have `ccd`. Both cases were measured.
- **Recorded, without a limit in the plan:** a box tumbling freely keeps its spin energy, but its angular momentum is 38% off after 60 s.
- **Equal results:** in three large scenes, a second run, another order of insertion, a copy and a restored JSON state all gave the same hash.

`blood test pkg/cabal_physics` checks smaller versions of what passes.

### What a late input changes

1,000 boxes and two players. One input is changed 8 ticks back, and the ticks are computed again. The table counts the bodies whose state then differs, in 30 trials for each of two kinds of input.

| Scene | Median | Largest | Trials below 20% |
| --- | --- | --- | --- |
| 250 stacks of 4, 5 m apart | 3 and 4 bodies | 11 | 60 of 60 |
| 4 heaps of 250 | 171 and 174 | 365 | 58 of 60 |
| One heap of 1,000 | 914 and 914 | 929 | 5 of 60 |

## Pictures in detail

A path tracer computes the correct light of a scene, so a renderer can be judged without a person looking. Measured in December 2026 with the scenes in `pkg/cabal_render_scenes`; `--json` prints JSON.

```sh
blood run --release cabal_bench.main -- pictures  # about 20 seconds with 8 threads; --out FOLDER writes PNG files
blood run --release cabal_bench.main -- frames    # about 12 seconds
```

How far the software renderer is from correct light, at 320 × 180 with 256 paths for each pixel of the reference. Brightness is the mean before tone mapping. The error is the mean over tiles of 16 × 16 pixels, as a share of the correct brightness; chance in the reference explains at most 0.4 points of it. FLIP compares the finished pictures: 0 is equal, 1 is black against white.

| Scene | Brightness | Correct | Error | FLIP |
| --- | --- | --- | --- | --- |
| Simple shapes in the open | 0.79 | 0.85 | 8% | 0.05 |
| A crowd of 100 objects | 0.71 | 0.74 | 5% | 0.06 |
| One million triangles | 0.58 | 0.62 | 6% | 0.09 |
| 4,096 lamps | 0.30 | 0.34 | 12% | 0.12 |
| Mirrors | 0.34 | 0.41 | 21% | 0.12 |
| White and metal balls in even light, which should vanish | 0.77 | 1.00 | 23% | 0.25 |
| A room, lit only through a hole in its wall | 0.34 | 0.13 | 179% | 0.85 |
| The same room, closed | 0.28 | 0 | – | 0.96 |

The light that surfaces send straight from the lamps to the camera is right to about 4% in the mean of a picture, except in the broken room, where it is a fifth too low. The rest is missing by design:

- **Walls don't hold back the light of the sky.** Closed rooms are bright, and a hole in a wall changes little.
- **Light doesn't bounce,** and glowing objects light nothing.
- **Reflections show the sky,** never other objects.
- **Highlights are approximate.** The roughest metal sends back less than half of the light it should, and smoother metal up to 1.4 times the light that arrives.

The path tracer agrees with the formulas for a white ball in even light, a closed glowing box, a lamp, a glowing ball and a mirror within 0.3%. The FLIP value of the example pictures that NVIDIA publishes comes out equal to all six digits.

Most of the time goes into lighting. At 1280 × 720 most scenes take 80 to 110 ms, 150 ms with textured materials, 310 ms with a million triangles, and 460 ms with 4,096 lamps. About 50 ms of each are bloom and tone mapping.

## What the others offer agents

Checked in December 2026.

- **Unity** 6.7 LTS ships a [command line for agents](https://unity.com/blog/unity-pipeline-meet-you-where-you-work) and [an MCP server in it](https://docs.unity.com/en-us/unity-cli/replace-mcp-server-unity-cli). It drives a running editor.
- **Unreal** has an [experimental MCP plugin](https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-mcp-in-unreal-editor), also in the editor. In 5.8 it took one call at a time, without authentication. [Version 5.9](https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-engine-5-9-release-notes) of 10 December adds tools, among them profiling and giving input to a running game's interface.
- **Roblox** Studio has a [built-in MCP server](https://create.roblox.com/docs/studio/mcp.md) with play control and screen capture.

So an MCP server is no longer an advantage by itself. Users report [lost connections when Unity reloads code](https://github.com/CoplayDev/unity-mcp/issues/1207) and [failures that Unreal reports as success](https://forums.unrealengine.com/t/unreal-mcp-codex-issue-analysis-report/2730883).

Benchmarks show where agents still fail. The best agent solves 54% of [GameDevBench](https://arxiv.org/html/2602.11103v2) and 53% of [GameLogicBench](https://arxiv.org/abs/2609.21562), where most failures ran without an error but behaved wrongly. Screenshots and video raised one model from 41% to 52% on GameDevBench.

**Our conclusion:** compete on proof. Conditions per tick, replay, undo and screenshots without an editor are what Cabal has and what those results ask for. The lead is getting smaller. We have not run Cabal on any of these benchmarks.

## Known limits

- A loaded game is deterministic, but not a bit-exact continuation of the session that saved it: solver caches aren't saved.
- Fast bodies can go through thin walls unless they have `ccd`.
- Tall stacks lean, long chains stretch when they swing, and a ball with restitution 1 gains height: see [the numbers](#correctness).
- Agent names are taken on trust. Everyone with the token has all rights.
- Two agents that save the same file overwrite each other.
- `vfx` emitters can't be removed one by one.
- Voxels aren't replicated: `net.*` sends the component that names a volume, but not what is in it.
- An edit inside an open transaction is refused when the voxel store is full of what the transaction and its batches still hold.
- Blood itself is pre-release (0.0.19), so a compiler update can break the build. The version is pinned.
