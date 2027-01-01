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

On Apple silicon with macOS 15 or later, install the Command Line Tools with `xcode-select --install` if needed. On Linux (x86-64 v3 or arm64), install Git, curl, tar, Clang and LLD. On Ubuntu, run `sudo apt install git curl tar clang lld`.

```sh
git clone https://github.com/colinfwalsh/Cabal.git && cd Cabal
./install.sh
./cabal --help
```

The installer checks the pinned Blood compiler download, fetches dependencies, builds the release CLI and plays ten [Orb Run](examples/orb_run/README.md) tests without a display. It creates `./cabal` as a link to `build/cabal_cli` in this checkout. It leaves your shell settings and any system `cabal` command alone.

Most of the time goes into the build. On an M4 Max it took 1 minute 43 seconds while other programs were running, and with four cores of the same Mac in a Linux container almost 5 minutes. On a slower computer with four cores, expect 5 to 10 minutes. The last step, full link-time optimization, uses only one core. It changes no result, and in the ruin of a collapsed mill it made the [slowest ticks](docs/STATUS.md#random-players-for-three-minutes) shorter.

Run `./install.sh` again after updating the source. A failed build or test leaves the previous CLI in place.

## Start the demo

Load-bearing is a shift in a brick mill: break a hole for the light, sound the horn, blow up a post, then go back in time and try to save the mill with steel. In this folder:

```sh
./cabal play load_bearing.game.json --project examples/load_bearing --http 7777
```

This opens a window, on a Mac with macOS 26 and Metal 4. Click **Start**. The text at the bottom of the picture says what to do next, and the game's own page has [all keys](examples/load_bearing/README.md). `--http 7777` lets agents in. Without it you play alone.

`--no-gpu` plays without a window, on any computer that runs Cabal. The clock runs all the same, and an agent can press the buttons and keys, and take pictures. Ctrl-C in the terminal ends the game.

### Connect your own agent to the demo

The game prints a token and its addresses. Leave it running. In a second terminal, put the token in place of `TOKEN`. For Claude Code:

```sh
claude mcp add --transport http cabal http://127.0.0.1:7777/mcp \
  --header "Authorization: Bearer TOKEN" --header "Cabal-Agent: visitor"
```

Any other MCP client needs the same: the address `http://127.0.0.1:7777/mcp`, streamable HTTP, and the two headers. `Cabal-Agent` is a name of your choice. Every start makes a new token. To keep one, set `CABAL_TOKEN` (16 characters or more) before you start the game.

Then start the agent and ask it for something that you can see:

> Look at the game that is running on the cabal server and tell me what the player sees. Then drop a big blue ball into the yard, in front of the player.

- **It sees** everything in the game: entities, rules, events, what each part of the mill carries, and your view with the keys you hold (`sim.player`). Its `screenshot` tool draws its own picture, from your eyes or from anywhere else, and needs no window.
- **It can change** everything too: put things in, move and remove them, change rules, press the game's buttons and keys, pause it. You see it at once. The game file stays as it is unless the agent saves over it, and it can read and write files only below `examples/load_bearing`.
- **The game doesn't wait for it.** It runs on at 60 ticks a second while the agent thinks. Ticks that the agent runs with its `play` tool come on top, so your game jumps ahead. `sim.pause` makes the game stand still.

### Let a program save the mill

With G you ask a program for better steel than the game's own. It has to be there when you press G, so start it first. `agent.py` is such a program, in plain Python 3 and without a language model. In another terminal, in this folder:

```sh
CABAL_TOKEN=TOKEN examples/load_bearing/agent.py --port 7777
```

It prints nothing until you ask. G does nothing until the screen offers it. That is after the second collapse: blow up the mill, press R to see the same collapse again, press R once more and blow up a different post. At the end of the game it is offered again. Then press G.

The program copies the game, tries sixteen ways to put in steel in worlds of its own, and builds the lightest that holds. You see its tries as pictures. When the steel is in, press R: your charges go off again, and you see whether it was right.

If no program joins within six seconds, or it takes longer than a minute, the game puts in its own steel. An agent that has to think between its calls is too slow for that; let it write a program instead. [A program saves the mill](examples/load_bearing/RESCUE.md) says how the game asks and what an answer looks like.

## Connect an agent

This starts an engine for an agent that builds a game of its own. `/path/to/my-game` is the folder for it. It can be empty, but it has to exist.

Over stdio, for one agent (`--project` is the only folder it can read or write):

```sh
claude mcp add cabal -- "$PWD/cabal" mcp --project /path/to/my-game
```

Over HTTP, for several agents in the same world:

```sh
./cabal mcp --http 7777 --project /path/to/my-game    # prints the address and a token
claude mcp add --transport http cabal http://127.0.0.1:7777/mcp \
  --header "Authorization: Bearer TOKEN" --header "Cabal-Agent: level-designer"
```

Set `CABAL_TOKEN` (16 characters or more) to choose the token yourself. The server listens on this computer only.

Physics and pictures use several threads, half of what the computer runs at once and at most 8. `--threads 1` leaves the other cores alone, for example when many servers run side by side. The game and its pictures are the same to the last bit for every number.

Any other program can speak JSON-RPC 2.0, one message per line:

```sh
echo '{"jsonrpc":"2.0","id":1,"method":"engine.status"}' | ./cabal serve
```

## Try it

```sh
./cabal test --project examples/orb_run        # play tests of a small game
./cabal screenshot orb_run.game.json shot.png --width 640 --height 400 --project examples/orb_run
./cabal describe --category physics            # methods with their parameters
```

| Command | What it does |
| --- | --- |
| `mcp`, `serve` | the agent servers, on stdio or with `--http PORT` |
| `test [PATH]` | runs `*.test.json` play tests; exit code 1 if one fails or none are found. A test also fails when a rule reports a problem, unless `expect_problems` names it. With `picture` it asks whether a sunbeam is visible or the picture too dark |
| `play GAME.json` | plays a game in a window, on a Mac with macOS 26 and Metal 4; see [below](#play) |
| `run GAME.json` | runs a game without a window |
| `replay RECORDING.json` | replays a session and checks the hashes of the world and of physics after every `sim.step` and `sim.expect` |
| `screenshot GAME.json OUT.png` | renders a game |
| `describe`, `call METHOD` | explore the API by hand |

## Example games

Start with [**Load-bearing**](#start-the-demo) for a full shift at the mill or **Orb Run** for a small game you can [build through the API](examples/orb_run/build.py). The seven projects include ten game files. The [two standalone demos](#demo-games) also run in a browser.

From the repository root, use the file and project from the same row. These commands run without a display.

```sh
./cabal run load_bearing.game.json --project examples/load_bearing --ticks 60
./cabal test --project examples/load_bearing
```

**Can you match the rescuer’s lightest design?** Run `python3 examples/load_bearing/challenge.py` after installing Cabal. Open `build/rescue.html` locally, inspect the cutaways and choose a design before you fire the charges. The [rescue challenge](examples/load_bearing/README.md#save-the-mill) plays offline using the results of your own simulation.

To [benchmark Load-bearing](examples/load_bearing/README.md), run `python3 scripts/check_demo_replay.py ./cabal --timing` on mains power. It checks five consecutive headless plays against the recorded simulation and reports any steps over 12 ms or rewinds over 16.6 ms.

| Game | Project | File | What to try |
| --- | --- | --- | --- |
| [Load-bearing](examples/load_bearing/README.md) | `examples/load_bearing` | `load_bearing.game.json` | Evacuate 40 workers, demolish the mill, rewind and save it with steel. |
| [Mill](examples/mill/README.md) | `examples/mill` | `mill.game.json` | Fire the west or east charges and watch the tower fall. |
| [Reinforced Mill](examples/mill/README.md) | `examples/mill` | `mill_reinforced.game.json` | Compare the two attacks after reinforcement against the west charges. |
| [Textured Mill](examples/mill/README.md) | `examples/mill` | `mill_textured.game.json` | Follow brick, plank and iron patterns as the pieces break away. |
| [First Light](examples/mill/README.md#first-light) | `examples/mill` | `first_light.game.json` | Break a hole in a wall and see a sunbeam in the dust. |
| [Millhands](examples/millhands/README.md) | `examples/millhands` | `millhands.game.json` | Watch the shift at work, block a door and sound the horn. |
| [Valley](examples/valley/README.md) | `examples/valley` | `valley.game.json` | Fly over the hills, then walk from the kiln to the empty mill site. |
| [Walker](examples/walker/README.md) | `examples/walker` | `walker.game.json` | Cross stairs and rubble, take a hit from a wrecking ball and get up. |
| [Powder House](examples/powder_house/README.md) | `examples/powder_house` | `powder_house.game.json` | Light a barrel and trigger a chain reaction through a brick wall. |
| [Orb Run](examples/orb_run/README.md) | `examples/orb_run` | `orb_run.game.json` | Roll past the guard and collect three coins before time runs out. |

## Play

For an interactive window on macOS 26 with Metal 4, use `play` with the same file and project.

```sh
./cabal play mill.game.json --project examples/mill                                  # the arrow keys fire the charges
./cabal play orb_run.game.json --project examples/orb_run --http 8787 --record my.json   # with agents in the same game
```

It prints which keys, mouse buttons and gamepad controls the game has. A game says so itself with `sim.set_controls`, which is saved in the game file; without that, inputs with usual names such as `move_x`, `jump` or `fire` get the usual keys. A game without a player has a free camera: click, then fly with the mouse, W A S D, Q and E. Escape opens a menu with go on, start again, volume and quit. F1 shows the frame time and the last error, F2 stops the game and lets it go on, F3 is the free camera. Where a game has buttons, click them, or choose with the arrow keys or the gamepad and press Enter or A; Tab gives the keys to the buttons and back to the game.

- **`--http PORT`** lets agents call the same game while you play, with the token and the rules of `serve --http`: MCP at `/mcp`, JSON-RPC at `/rpc`. [Connect your own agent to the demo](#connect-your-own-agent-to-the-demo) shows how. They see what you do, and you see at once what they change.
- **`--record FILE.json`** writes what happened, and `cabal replay FILE.json` plays it to the same state hash. It holds 100,000 commands, about 14 minutes of steering with the mouse; then it is saved and the game goes on.
- **`--volume 30`** makes it quieter, `--volume 0` mutes it. A game that stands still is silent.
- **`--no-gpu`** plays without a window; the game still sounds. A computer that has nothing to draw with or no sound card plays without them and says so.
- **`--press west@30:90`** holds an input of the game or a key from one tick to another, for tries without hands.
- **`--replay FILE.json`** plays a recording of this game with pictures, instead of the keys and the mouse. Its path counts from the project folder, as with `cabal replay`. At the end it compares the state hash with the recorded one, and the exit code is 1 if they differ or if you close the window early. It can't be combined with `--press`, `--record`, `--ticks` or `--http`.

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

**High Noon Cabal** is a shooting gallery. **Cabal Arena** is a rolling-ball game. Both have standalone Mac and browser apps. For the browser, run one server and open [High Noon Cabal](http://localhost:8080) or [Cabal Arena](http://localhost:8081).

```sh
export PATH="$PWD/.toolchain/blood:$PATH"  # compiler from ./install.sh
blood build cabal_cowboy_web.main --release --lto full -o build/cabal_cowboy_web && build/cabal_cowboy_web 8080
blood build cabal_demo_web.main --release --lto full -o build/cabal_demo_web && build/cabal_demo_web 8081
scripts/build-cowboy-mac-app.sh && open dist/HighNoonCabal.app
scripts/build-mac-app.sh && open dist/CabalDemo.app
```

Start the first one from the repository root, where it finds its models in `assets/cowboy`, or set `CABAL_COWBOY_ASSETS`. The browser version draws with its own WebGL2 code, and the Mac versions project triangles on the CPU, so neither shows what a future engine GPU renderer will do.

The High Noon Cabal Mac build uses Python 3 to check the [origins of its eight models and icon](assets/cowboy/README.md). Run `scripts/build-cowboy-mac-app.sh --audit-only` to check those files offline without building the app.

Run `python3 scripts/check_cowboy_meshes.py` to check the models' [geometry and scale](assets/cowboy/README.md#geometry-and-scale). It prints each model's triangle count and dimensions in metres.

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
