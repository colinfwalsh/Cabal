# Working on Cabal

For agents and people who change the engine. To *use* the engine, start with [README.md](README.md). For the design, read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Commands

```sh
./install.sh                         # compiler, dependencies, release CLI and Orb Run tests
export PATH="$PWD/.toolchain/blood:$PATH"
blood check                          # types and ownership, all packages
blood test pkg/cabal_physics -k ray  # tests of one package, by name
blood lint
scripts/check.sh                     # everything CI runs
```

- Run `blood` commands one after another. A check, a build and a test at the same time cancel each other or fail oddly. Only tests of *different* packages may run in parallel.
- Keep every test under about 5 seconds. `blood test PKG --slowest 5` shows the slowest. A test that takes 14 seconds on a laptop has run into the 30-second limit in CI.
- Release builds use `--lto full`, and so do the Mac apps. Blood refuses it for WebAssembly, and for Windows it is untested. While you work, leave it out, or run `LTO=off scripts/check.sh`: the results are the same, and a build takes about a third of the time.
- After a build, `scripts/smoke_test.py build/cabal_cli` takes a second and `scripts/check_determinism.py build/cabal_cli` takes three.

## Rules

1. **A refused call changes nothing.** Check everything first, then write. No id is used up, no counter moves.
2. **An error tells the caller what to do.** Name the parameter, what came, what would be right.
3. **Every caller-controlled size has a limit,** a `MAX_` constant that `limit_docs` in `rpc_describe.blood` lists. Overflow, a bad index and a huge allocation end the process, so check before calculating.
4. **The simulation is deterministic.** No clock, no unseeded random number, no iteration in hash order. Threads only through `cabal_crew`: no result may depend on their number or timing, and block sizes never come from the number of cores. Test such code with `Crew.shuffled`. If an intended change alters results, run `scripts/check_determinism.py build/cabal_cli --write` and say why in the changelog.
5. **New engine state** goes into `capture_state`, `restore_state` and the scene file. Otherwise undo and saving lose it.
6. **A bug fix starts with a test that fails.**
7. **Documents say what is true today.** Plans belong in `docs/ROADMAP.md`. Update `docs/STATUS.md` when you close a gap.

[Add a method](docs/ARCHITECTURE.md#add-a-method) lists the steps for the API.

## Blood, for those who know Rust

The full reference is in `.agents/skills/blood/`. What surprises people most:

- `let x: u64 = 0` can be changed; there is no `let mut`. Numbers need a type: `0u64` or an annotation.
- Parameters are borrowed unless they say `mut` or `move`. The call says it too: `f(mut x)`.
- `if x is .Some(v)` gives a **copy** of the payload. To change it, take it out with `std.mem.replace`.
- No `as`, no `unwrap`, no imports. Use `x.to_u64()`, `o ?? fallback`, full names.
- `map.get(k)` fails when the key is missing; `map.lookup(k)` gives an `Option`.
- Closures can't be stored. Write a small `priv fn`.
- `$$` is a dollar sign in strings, because `${...}` inserts a value.

## Where things are

| To change | Look at |
| --- | --- |
| a method or its description | `pkg/cabal_runtime/src/api_methods*.blood`, `rpc_*.blood` |
| what happens in a tick | `pkg/cabal_runtime/src/game_loop.blood` |
| rules: triggers, checks, actions | `pkg/cabal_runtime/src/game_rules.blood` |
| who may write | `pkg/cabal_runtime/src/write_gate.blood`, `pkg/cabal_loom/src/lease.blood` |
| MCP tools | `pkg/cabal_host/src/tools.blood` |
| the command line | `apps/cabal_cli/src/main.blood` |
| screenshots | `pkg/cabal_render/src/soft_*.blood` |
