# Cabal Engine

[![CI](https://github.com/colinfwalsh/Cabal/actions/workflows/ci.yml/badge.svg)](https://github.com/colinfwalsh/Cabal/actions/workflows/ci.yml)

**A 3D game engine that AI agents drive, written in [Blood](https://github.com/anomalyco/blood).**

An agent can build a game with Cabal, play it, look at it and prove that it works, without opening an editor. Everything the engine does is a described, checked call over MCP or JSON-RPC. The simulation is deterministic, so "it works" is a test result and not an impression.

![Orb Run, built and rendered through the API](docs/assets/orb_run.png)

> **Status: 0.1, pre-release.** The simulation, the API and the tooling are tested hard. On a Mac with Metal 4, `cabal play` opens a game in a window; it is new, and nobody has played in it yet. Characters walk, run, climb over rubble and fall when something heavy hits them. There is no console support, and sound comes out of Macs only. [docs/STATUS.md](docs/STATUS.md) says what works, what doesn't and how that compares with Unity and Unreal. [docs/ROADMAP.md](docs/ROADMAP.md) says what comes next.

## Why agents get further with it

- **Errors that teach.** A wrong call says which parameter is wrong, what it should look like and what you may have meant. A refused call changes nothing.
- **Play and check in one step.** `sim.expect` runs the game until conditions hold, or says which one failed, at which tick, and with what value.
- **Undo.** Transactions cover the whole engine: try something, look at it, roll it back.
- **Replay.** Any session can be recorded and replayed to the same state hash.
- **Eyes.** Screenshots come from a built-in software renderer, so they work on a server without a GPU. Views for depth, normals and entity ids answer "what is that thing on the left?".
- **Ears.** `audio.listen` runs the game and lists what was heard: which sound, from which tick, how loud, from where and why. Hits and breaking walls are computed from the physics, so they sound without a recording.
- **Many agents, one world.** Agents reserve parts of the world with leases ([Loom](docs/LOOM_PROTOCOL.md)). Writes into someone else's area are refused with the owner's name.
- **A small tool set.** MCP clients see 19 tools. The other methods are found with `describe_engine` and run with `call_engine`.

## Install

You need `git` and, on Linux, `clang` and `lld`. Supported: macOS 15 on Apple silicon, Linux on x86-64 (v3) and arm64.

```sh
git clone https://github.com/colinfwalsh/Cabal.git && cd Cabal
scripts/install-blood.sh                       # the pinned compiler, checked by checksum
export PATH="$PWD/.toolchain/blood:$PATH"
blood pkg fetch
mkdir -p build
blood build cabal_cli.main --release -o build/cabal_cli
```

## Connect an agent

Over stdio, for one agent (`--project` is the only folder it can read or write):

```sh
claude mcp add cabal -- "$PWD/build/cabal_cli" mcp --project /path/to/my-game
```

Over HTTP, for several agents in the same world:

```sh
build/cabal_cli mcp --http 7777 --project /path/to/my-game    # prints the address and a token
claude mcp add --transport http cabal http://127.0.0.1:7777/mcp \
  --header "Authorization: Bearer TOKEN" --header "Cabal-Agent: level-designer"
```

Set `CABAL_TOKEN` (16 characters or more) to choose the token yourself. The server listens on this computer only.

Physics and pictures use several threads, half of what the computer runs at once and at most 8. `--threads 1` leaves the other cores alone, for example when many servers run side by side. The game and its pictures are the same to the last bit for every number.

Any other program can speak JSON-RPC 2.0, one message per line:

```sh
echo '{"jsonrpc":"2.0","id":1,"method":"engine.status"}' | build/cabal_cli serve
```

## Try it

```sh
build/cabal_cli test --project examples/orb_run        # four play tests of a small game
build/cabal_cli screenshot orb_run.game.json shot.png --width 640 --height 400 --project examples/orb_run
build/cabal_cli describe --category physics            # methods with their parameters
```

[examples/orb_run](examples/orb_run/README.md) is a complete game made of data: a scene, rules and tests. It was built through the API by [build.py](examples/orb_run/build.py). [examples/powder_house](examples/powder_house/README.md) is a house of voxels that barrels blow holes into. [examples/mill](examples/mill/README.md) is a mill that charges bring down, and a script that makes it survive them by following the engine's advice. [examples/load_bearing](examples/load_bearing/README.md) takes you through a shift at that mill. Topple the racks, sound the horn and watch forty people find their way out. Once everyone is clear, choose a post to blow up, rewind the collapse and try to save the mill with steel. [examples/walker](examples/walker/README.md) is a person who walks over stairs, a ramp and rubble, and the place to start a character of your own. [examples/millhands](examples/millhands/README.md) is forty people at work in the mill, who find their way out when the horn sounds.

| Command | What it does |
| --- | --- |
| `mcp`, `serve` | the agent servers, on stdio or with `--http PORT` |
| `test [PATH]` | runs `*.test.json` play tests; exit code 1 if one fails or none are found. A test also fails when a rule reports a problem, unless `expect_problems` names it. With `picture` it asks whether a sunbeam is visible or the picture too dark |
| `play GAME.json` | plays a game in a window, on a Mac with macOS 26 and Metal 4; see [below](#play) |
| `run GAME.json` | runs a game without a window |
| `replay RECORDING.json` | replays a session and checks the hashes of the world and of physics after every `sim.step` and `sim.expect` |
| `screenshot GAME.json OUT.png` | renders a game |
| `describe`, `call METHOD` | explore the API by hand |

## Play

```sh
build/cabal_cli play examples/mill/mill.game.json                                  # the arrow keys fire the charges
build/cabal_cli play examples/orb_run/orb_run.game.json --http 8787 --record my.json   # with agents in the same game
```

It prints which keys, mouse buttons and gamepad controls the game has. A game says so itself with `sim.set_controls`, which is saved in the game file; without that, inputs with usual names such as `move_x`, `jump` or `fire` get the usual keys. A game without a player has a free camera: click, then fly with the mouse, W A S D, Q and E. Escape opens a menu with go on, start again, volume and quit. F1 shows the frame time and the last error, F2 stops the game and lets it go on, F3 is the free camera. Where a game has buttons, click them, or choose with the arrow keys or the gamepad and press Enter or A; Tab gives the keys to the buttons and back to the game.

- **`--http PORT`** lets agents call the same game while you play, with the token and the rules of `serve --http`. They see what you do, and you see at once what they change.
- **`--record FILE.json`** writes what happened, and `cabal replay FILE.json` plays it to the same state hash. It holds 100,000 commands, about 14 minutes of steering with the mouse; then it is saved and the game goes on.
- **`--volume 30`** makes it quieter, `--volume 0` mutes it. A game that stands still is silent.
- **`--no-gpu`** plays without a window; the game still sounds. A computer that has nothing to draw with or no sound card plays without them and says so.
- **`--press west@30:90`** holds an input of the game or a key from one tick to another, for tries without hands.

The last line that it prints is a report as JSON: the ticks, how late they were, the sound, and the state hash at the end.

## What's in the repository

| Package | What it holds |
| --- | --- |
| `pkg/cabal_core` | entities, components, hierarchy, prefabs, scene files, state hashes |
| `pkg/cabal_crew` | work on several CPU cores with the same result for every number of threads |
| `pkg/cabal_physics` | rigid bodies, joints, continuous collision, sleeping, queries |
| `pkg/cabal_hands` | physics on several CPU cores, with the same bits for every number of threads |
| `pkg/cabal_physics_scenes` | scenes that measure how fast and how correct the physics is |
| `pkg/cabal_render` | software renderer, materials, `.glb` meshes, frame graph, level-of-detail planning, and what judges pictures: a path tracer and the FLIP comparison |
| `pkg/cabal_render_scenes` | scenes that show how fast a renderer is and how far from correct light |
| `pkg/cabal_reference` | the path tracer on several CPU cores |
| `pkg/cabal_painter` | the software renderer on several CPU cores |
| `pkg/cabal_metal` | the driver for the GPU of a Mac: checked lists of passes, windows, keys and gamepads |
| `pkg/cabal_play` | a person's game while it runs: ticks against the clock, input, the free camera, what a picture shows between two ticks |
| `pkg/cabal_media` | clips, springs, audio analysis; the engine uses the first two |
| `pkg/cabal_ai` | navigation mesh, ground of several levels and ways over it, crowds, behavior trees |
| `pkg/cabal_vfx` | particles, inverse kinematics |
| `pkg/cabal_anim` | skeletons, clips and poses |
| `pkg/cabal_net` | rollback, replication, packet simulation, build packaging |
| `pkg/cabal_assets` | content-addressed assets and their dependencies |
| `pkg/cabal_loom` | leases, messages and work sharing between agents |
| `pkg/cabal_voxel` | destructible voxel worlds |
| `pkg/cabal_ground` | hills, rivers, roads and yards from a recipe, and what touches them |
| `pkg/cabal_sound` | a mixer for recordings and for hits computed from physics |
| `pkg/cabal_ui` | the interface of games: fonts, layout, and drawing it in software |
| `pkg/cabal_speakers` | plays what the mixer makes on the sound card of a Mac |
| `pkg/cabal_runtime` | the engine: game rules, transactions, recordings and the JSON-RPC methods |
| `pkg/cabal_host`, `pkg/cabal_web` | project files, test runner, MCP, HTTP and its guards |
| `pkg/cabal_arena`, `pkg/cabal_cowboy` | the logic of the two demo games |
| `apps/` | `cabal_cli`, the macOS editor `cabal_studio`, Mac and web versions of the demos, and the benchmarks `cabal_bench` (physics and pictures), `cabal_voxel_bench`, `cabal_sound_bench` and `cabal_ui_bench` |

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) explains how they fit together.

## Demo games

**High Noon Cabal**, a shooting gallery, and **Cabal Arena**, a rolling-ball game. Both run on macOS and in a browser.

```sh
blood build cabal_cowboy_web.main --release -o build/cabal_cowboy_web && build/cabal_cowboy_web 8080
blood build cabal_demo_web.main --release -o build/cabal_demo_web && build/cabal_demo_web 8081
scripts/build-cowboy-mac-app.sh && open dist/HighNoonCabal.app
scripts/build-mac-app.sh && open dist/CabalDemo.app
```

Start the first one from the repository root, where it finds its models in `assets/cowboy`, or set `CABAL_COWBOY_ASSETS`. The browser version draws with its own WebGL2 code, and the Mac versions project triangles on the CPU, so neither shows what a future engine GPU renderer will do.

![High Noon Cabal, offline Blender render of the models](assets/cowboy/hero_cycles.png)

*The picture above is an offline Blender render of the models, not a frame from the game.*

## Work on the engine

```sh
scripts/check.sh                 # everything CI runs
scripts/check.sh types tests     # the quick part
```

[AGENTS.md](AGENTS.md) has the rules and traps for people and agents who change the code. See also [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) and [CHANGELOG.md](CHANGELOG.md).

## License

[MIT](LICENSE). The physics solver, three benchmark scenes and the FLIP picture comparison are translated in part from other projects, and the Blood language reference in `.agents/skills/blood` comes from the Blood project. Their notices are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
