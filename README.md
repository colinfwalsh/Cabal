# Cabal

**An agent-first 3D game engine written in [Blood](https://github.com/anomalyco/blood).**

Cabal is designed from the ground up with **AI agents as the primary control surface**, implementing full Unity & Unreal subsystem parity across **12 Blood workspace packages**, **89 self-describing JSON-RPC 2.0 methods**, **143 verified unit & formal property tests**, a headless CLI/RPC server (`cabal`), and a native macOS Metal GPU editor (`cabal_studio`).

![Cabal Pure-Blood Shadowed OpenPBR + ACES + Bloom Demo Render](docs/assets/demo_render.png)

## Highlights

- **100% Agent-Controllable Surface (89 JSON-RPC 2.0 Methods):** Every subsystem is self-describing (`engine.describe`), inspectable, deterministic, and transactional (`tx.begin`, `tx.diff`, `tx.commit`, `tx.rollback`) over `cabal serve`.
- **Cabal Loom (`pkg/cabal_loom`):** A novel inter-agent messaging, scoping, and load-balancing protocol replacing noisy chat broadcasts with:
  - **Scope Membranes (`OwnSet` + `WatchSet`)** enforcing mutually exclusive spatial/entity/subsystem/path write leases (`-32010` + targeted `ConflictPulse` on violation).
  - **Interest-Filtered Coordinate Routing** delivering envelopes only to intersecting membranes (zero broadcast leakage).
  - **Boundary Capsules** deduplicating typed interface digests across scope seams.
  - **Pressure-Driven Frontier Cleaving** automatically splitting overloaded spatial regions or work queues when idle agents submit `SplitBid`s, conserving work weight and installing mutual seam watches.
- **AAA Rendering & Headless Agent Perception (`pkg/cabal_render`):** 20 OpenPBR procedural materials (`pkg/materials`), WGSL/MSL shader reflection (`pkg/shader`), 5-tap PCF shadow occlusion, Narkowicz ACES filmic tonemapping + 5-tap Gaussian bloom + vignette, 4-tier Nanite-style LOD/meshlets, 3-pass `pkg/gpu` `Gpu.Sim` linear-handle verification, and real `pkg/image` PNG screenshot export (`cabal render-png`).
- **AI, Skeletal IK, VFX & Terrain (`pkg/cabal_ai`, `pkg/cabal_vfx`):** `pkg/graph` NavMesh baker + A*/Dijkstra + supercover LOS smoothing + RVO crowd steering, Behavior Tree IR/debugger + Blueprint-style Event Graphs, FK/pose blending + 2-bone analytic & FABRIK IK, `pkg/noise` turbulence VFX particles, and procedural FBM terrain/biomes/raycasting.
- **Deterministic Rollback Netcode & Cross-Platform Packaging (`pkg/cabal_net`):** `pkg/lz4` compressed snapshot checkpoints, misprediction rollback planning, spatial Replication Graph with delta suppression, deterministic simulated packet-loss/jitter channel, and 5-target build packaging (`MacosArm64`, `LinuxX86_64`, `LinuxArm64`, `WindowsX86_64`, `Wasm32`).
- **Native Metal GPU Studio (`apps/cabal_studio`):** Real macOS Metal desktop editor built on Blood's `pkg/ui` + `pkg/ui/app`, featuring live scene hierarchy/inspector, interactive viewport + shadow/bloom toggles, and a live **Cabal Loom Scope Membrane Visualizer** with one-click `SplitBid` frontier cleaving.

## Workspace Layout

| Package | Responsibility | Tests |
| --- | --- | --- |
| `pkg/cabal_loom` | Scope Membranes, Exclusive Leases, Interest-Filtered Router, Boundary Capsules, Pressure-Driven Frontier Cleaving | 19 (5 `verify`) |
| `pkg/cabal_core` | Generational ECS, 11 JSON-deriving components, Scene Graph, Prefabs, BLAKE3 World Snapshots & Diffs | 11 (2 `verify`) |
| `pkg/cabal_assets` | Content-addressed Asset Registry, `pkg/graph` Dependency DAG, Topological Cook Order, Transitive Invalidation | 4 (1 `verify`) |
| `pkg/cabal_physics` | Deterministic 3D RigidBody Dynamics, Sphere/Box/Plane/Capsule Colliders, Spatial-Grid Broadphase, Impulse Solver, Triggers, Raycasts | 16 (2 `verify`) |
| `pkg/cabal_render` | Render Graph, 20 OpenPBR Materials, WGSL/MSL Shaders, PCF Shadows, ACES/Bloom Post-FX, Nanite-style LOD/Meshlets, 3-Pass `Gpu.Sim`, PNG Export | 18 |
| `pkg/cabal_media` | Exact Nanosecond Timeline Sequencer (`pkg/timeline`), Springs/Easing (`pkg/motion`), 3D Spatial Audio & BS.1770-4 QA Critic (`pkg/audio`) | 8 |
| `pkg/cabal_ai` | NavMesh Baker, `pkg/graph` A* + Supercover LOS Smoothing, RVO Crowd Steering, Behavior Tree IR/Debugger, Reactive Event Graphs | 14 (3 `verify`) |
| `pkg/cabal_vfx` | Skeletal FK/Pose Blending, Analytic 2-Bone & FABRIK IK, `pkg/noise` Curl-Turbulence VFX Particles, Procedural FBM Terrain & Biomes | 16 (4 `verify`) |
| `pkg/cabal_net` | `pkg/lz4` Compressed Snapshots, Rollback Netcode, Spatial Replication Graph, Deterministic `SimNetChannel`, 5-Target Build Packager | 17 (3 `verify`) |
| `pkg/cabal_runtime` | Unified Engine Runtime, Deterministic Multi-System Tick, Loom Scope Enforcement, 89-Method JSON-RPC 2.0 Control Surface | 14 |
| `apps/cabal_cli` | Native `cabal` CLI (`describe`, `demo`, `render-png`, `serve`) | — |
| `apps/cabal_studio` | Native Metal GPU Desktop Editor & Live Loom Membrane Visualizer (`pkg/ui` + `pkg/ui/app`) | 6 (headless UI) |

## Quick Start

```sh
export PATH="$HOME/.blood/bin:$PATH"

# Verify entire 12-package workspace (types, ownership, 0 lint findings, 143 tests)
blood check
blood lint pkg/ apps/
blood test

# Build the native CLI & RPC server binary
blood build cabal_cli.main -o ./cabal

# Run the full Phase 1+2+3 multi-agent parity demo (94 JSON-RPC calls)
./cabal demo

# Render a real shadowed + ACES + bloom PNG screenshot of the 3D scene
./cabal render-png ./demo.png 256 240

# Inspect all 89 agent-accessible JSON-RPC 2.0 methods, components, materials & shaders
./cabal describe

# Start the newline-delimited JSON-RPC 2.0 agent control server on stdio
printf '{"jsonrpc":"2.0","id":1,"method":"engine.status","params":{}}\n' | ./cabal serve

# Build & launch the native macOS Metal GPU Studio editor
blood build cabal_studio.main -o ./cabal-studio
./cabal-studio
```

## Documentation

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — Engine architecture and Unity/Unreal feature-parity matrix
- [docs/LOOM_PROTOCOL.md](docs/LOOM_PROTOCOL.md) — Cabal Loom protocol specification and formally verified invariants
- [.cabal/loom/capsules/](.cabal/loom/capsules/) — Published Boundary Capsules for every workspace package
