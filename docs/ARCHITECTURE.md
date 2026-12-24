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
systems   core  physics  render  media  ai  vfx  net  assets  loom
             │
Blood     std  math  gpu  shader  materials  graph  noise  timeline  motion  audio  lz4  jsonrpc  http
```

- **System packages don't know each other.** `cabal_physics` has never heard of entities and `cabal_render` has never heard of physics. `cabal_runtime` translates between them, for example in `physics_sync.blood` and `render_extract.blood`.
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

Two limits. A saved game doesn't contain the solver's caches, so a loaded game is deterministic in itself but may drift from the session it was saved from. And a new engine version may change results, which is why recordings carry the engine version.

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

## Limits

Every size that a caller controls has a limit, listed under `limits` in `engine.describe`. Going past one returns `limit_exceeded` and doesn't crash. In Blood an integer overflow or a bad index ends the program, so inputs are checked at the door and the fuzzer looks for what slipped through.
