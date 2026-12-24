# Status

As of 0.1, December 2026. **Cabal is not yet a replacement for Unity or Unreal.** It is a tested simulation engine with an unusually good interface for agents and a large gap in presentation: drawing, sound, characters and platforms.

## Compared with Unity and Unreal

| Area | Cabal today | What is missing |
| --- | --- | --- |
| Agent interface | 135 described methods, 18 MCP tools, stdio and HTTP, errors that say how to fix the call | |
| Verification | play tests with conditions per tick, recordings, undo of the whole engine, bit-identical results on three platforms | |
| Several agents at once | leases, named agents, messages | tokens per agent, leases on files |
| Game logic | rules as data, behavior trees; Blood code for games that link the engine | a scripting language for games that don't |
| Physics | boxes, spheres, capsules, planes, five kinds of joints, continuous collision, sleeping | compound shapes, convex hulls, triangle meshes, height fields, characters, vehicles |
| Rendering | software renderer for screenshots: metal/roughness, shadows, bloom | drawing games in a window with the GPU (there is an [experimental GPU renderer](specs/gpu-renderer.md) for screenshots on Macs), textures, transparency, anti-aliasing, global illumination |
| Models | `.glb` geometry and material factors | skins, animation, textures, other formats |
| Animation | clips, eases and springs on properties, inverse kinematics | skeletons, blending, state machines |
| Sound | analysis and synthesis of files | playing anything |
| Interface in the game | nothing | text, images, layout, input focus |
| Navigation | one-level mesh, paths, crowds | several levels, links, updates by tile |
| Terrain | height map with materials | collision, navigation and drawing |
| Destructible worlds | a voxel library: edits, explosions, undo, hash, loose parts, rays. Agents can't reach it yet | methods, saving, drawing, collision, fragments and falling parts as bodies |
| Multiplayer | rollback, replication and packet code, tested in simulation | matches through the API, a network transport |
| Platforms | engine: macOS arm64, Linux x86-64 and arm64. Demo games: macOS and browsers | Windows, iOS, Android, consoles, signed builds |
| Editor | a small macOS viewer | most of an editor |

## What is tested, and how

| Check | Covers |
| --- | --- |
| 553 unit and property tests | every package |
| `smoke_test.py` | the finished binary over stdio, HTTP and MCP, with eight agents at once |
| `check_determinism.py` | 219 answers of one session, identical to the last bit on macOS arm64, Linux arm64 and Linux x86-64 |
| `fuzz_engine.py` | random and hostile calls; undo, saving and replay restore every hash |

CI runs all of these on macOS arm64, Linux x86-64 and Linux arm64.

## Speed

Measured on a 14-core Apple silicon Mac, release build, one thread.

| What | Time |
| --- | --- |
| Physics tick, 1,000 boxes in stacks | 1.4 ms settled, 5.2 ms at first contact |
| Physics tick, 2,000 boxes in a pile | 3.6 ms settled, 12.7 ms at worst |
| `sim.step` of one tick, 5,000 entities without physics | 3.1 ms |
| Screenshot 320 × 240, 100 objects, shadows | about 11 ms * |
| Screenshot 1280 × 720, same scene | about 96 ms * |
| Calls over HTTP, 8 agents | about 13,000 per second |
| Explosion of 4 m radius in a voxel house, 28,000 to 143,000 voxels of 10 cm removed, with undo and hash | 0.2 to 0.4 ms ** |
| Loose parts after it | under 0.1 ms ** |
| Loose parts after a cut through a whole storey, 750,000 voxels come off | 1.3 ms ** |
| Largest explosion allowed, 12.8 m radius, 6,300 bricks changed | 9 to 10 ms ** |

\* Measured before metal and roughness shading was added. The current numbers are probably higher and still have to be taken.

\*\* `cabal_voxel_bench`, best and median of 5 runs, on a machine busy with other work.

A frame at 60 Hz lasts 16.7 ms. The physics fits games with up to about 2,000 moving bodies. The renderer doesn't fit play at all, and isn't meant to.

## What the others offer agents

Checked in December 2026.

- **Unity** ships a [command line for agents](https://unity.com/blog/unity-pipeline-meet-you-where-you-work) and [an MCP server in it](https://docs.unity.com/en-us/unity-cli/replace-mcp-server-unity-cli). It drives a running editor.
- **Unreal** 5.8 has an [experimental MCP plugin](https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-mcp-in-unreal-editor), also in the editor: one call at a time, without authentication.
- **Roblox** Studio has a [built-in MCP server](https://create.roblox.com/docs/studio/mcp.md) with play control and screen capture.

So an MCP server is no longer an advantage by itself. Users report [lost connections when Unity reloads code](https://github.com/CoplayDev/unity-mcp/issues/1207) and [failures that Unreal reports as success](https://forums.unrealengine.com/t/unreal-mcp-codex-issue-analysis-report/2730883).

Benchmarks show where agents still fail. The best agent solves 54% of [GameDevBench](https://arxiv.org/html/2602.11103v2) and 53% of [GameLogicBench](https://arxiv.org/abs/2609.21562), where most failures ran without an error but behaved wrongly. Screenshots and video raised one model from 41% to 52% on GameDevBench.

**Our conclusion:** compete on proof. Conditions per tick, replay, undo and screenshots without an editor are what Cabal has and what those results ask for. We have not run Cabal on any of these benchmarks.

## Known limits

- A loaded game is deterministic, but not a bit-exact continuation of the session that saved it: solver caches aren't saved.
- Agent names are taken on trust. Everyone with the token has all rights.
- Two agents that save the same file overwrite each other.
- `vfx` emitters can't be removed one by one.
- Blood itself is pre-release (0.0.19), so a compiler update can break the build. The version is pinned.
