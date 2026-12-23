# Cabal

**An agent-first 3D game engine written in [Blood](https://github.com/anomalyco/blood).**

Cabal is designed from the ground up with **AI agents as the primary control surface** while targeting full Unity & Unreal subsystem capabilities (ECS, scene graph, prefabs, deterministic 3D physics, PBR render graph + GPU submission, animation/timeline sequencer, 3D spatial audio + QA critic, content-addressed asset DAGs, and multi-agent coordination).

## Highlights

- **100% Agent-Controllable Surface (55 JSON-RPC 2.0 Methods):** Every subsystem is self-describing (`engine.describe`), inspectable, deterministic, and transactional (`tx.begin`, `tx.diff`, `tx.commit`, `tx.rollback`) over `cabal serve`.
- **Cabal Loom (`pkg/cabal_loom`):** A novel inter-agent messaging, scoping, and load-balancing protocol replacing noisy chat broadcasts with:
  - **Scope Membranes (`OwnSet` + `WatchSet`)** enforcing mutually exclusive spatial/entity/subsystem/path write leases.
  - **Interest-Filtered Coordinate Routing** delivering envelopes only to intersecting membranes (zero broadcast leakage).
  - **Boundary Capsules** deduplicating typed interface digests across scope seams.
  - **Pressure-Driven Frontier Cleaving** automatically splitting overloaded spatial regions or work queues when idle agents submit `SplitBid`s, conserving work weight and installing mutual seam watches.
- **Headless Agent Perception:** Deterministic CPU ray-cast vision previews (`render.capture` returning BLAKE3 `pixel_hash`, `visible_entity_ids`, `avg_luma`, and 32x16 ASCII previews), `pkg/gpu` `Gpu.Sim` linear-handle submission verification, and BS.1770-4 LUFS/peak spatial audio QA probes (`media.audio_probe`).
- **Formally Checked Invariants:** Unit tests + `pkg/verify` property suites proving lease mutual exclusion, exact work conservation under frontier cleaving, generational entity safety, snapshot/rollback hash invariance, acyclic asset ordering, and deterministic physics.

## Workspace Layout

| Package | Responsibility |
| --- | --- |
| `pkg/cabal_loom` | Scope Membranes, Exclusive Leases, Interest-Filtered Router, Boundary Capsules, Pressure-Driven Frontier Cleaving |
| `pkg/cabal_core` | Generational ECS, 11 JSON-deriving components, Scene Graph, Prefabs, BLAKE3 World Snapshots & Diffs |
| `pkg/cabal_assets` | Content-addressed Asset Registry, `pkg/graph` Dependency DAG, Topological Cook Order, Transitive Invalidation |
| `pkg/cabal_physics` | Deterministic 3D RigidBody Dynamics, Sphere/Box/Plane/Capsule Colliders, Spatial-Grid Broadphase, Impulse Solver, Triggers, Raycasts |
| `pkg/cabal_render` | Render Graph, 20 OpenPBR Materials (`pkg/materials`), WGSL/MSL Shader Reflection (`pkg/shader`), `pkg/gpu` Submission (`Gpu.Sim`), CPU Agent Vision Capture |
| `pkg/cabal_media` | Exact Nanosecond Timeline Sequencer (`pkg/timeline`), Springs/Easing (`pkg/motion`), 3D Spatial Audio & QA Critic (`pkg/audio`) |
| `pkg/cabal_runtime` | Unified Engine Runtime, Deterministic Multi-System Tick, Loom Scope Enforcement (`-32010`), 55-Method JSON-RPC 2.0 Control Surface |
| `apps/cabal_cli` | Native `cabal` CLI (`describe`, `demo`, `serve`) |

## Quick Start

```sh
export PATH="$HOME/.blood/bin:$PATH"

# Verify workspace (types, ownership, lint, unit + property tests)
blood check
blood lint pkg/ apps/
blood test

# Build the native CLI binary
blood build cabal_cli.main -o ./cabal

# Run the 4-agent Cabal Loom + 3D simulation + vision/audio demo
./cabal demo

# Inspect all 55 agent-accessible JSON-RPC 2.0 methods, components, materials & shaders
./cabal describe

# Start the newline-delimited JSON-RPC 2.0 agent control server on stdio
printf '{"jsonrpc":"2.0","id":1,"method":"engine.status","params":{}}\n' | ./cabal serve
```

## Documentation

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — Engine architecture, Unity/Unreal feature-parity matrix, and multi-phase roadmap
- [docs/LOOM_PROTOCOL.md](docs/LOOM_PROTOCOL.md) — Cabal Loom protocol specification and formally verified invariants
- [.cabal/loom/capsules/](.cabal/loom/capsules/) — Published Boundary Capsules for every workspace package
