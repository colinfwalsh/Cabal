# Cabal — Agent-First Game Engine in Blood

> **Mission:** Build a deterministic, full-featured 3D/2D game engine with Unity & Unreal capability parity where **AI agents are the primary control surface** — not a chat sidebar bolted onto a legacy GUI editor.

## 1. Core Architectural Pillars

### 1.1 Agent-First Control Surface (Everything Addressable, Inspectable, Transactable)
In Unity and Unreal, the human GUI editor is the source of truth and programmatic automation is secondary or fragile. In **Cabal**, the inverse is true:
- **Canonical Protocol (`cabal_runtime` + `pkg/jsonrpc`)**: Every engine mutation, query, inspection, simulation step, asset import, shader parameter tweak, physics raycast, audio mix probe, and build command is a typed, versioned JSON-RPC 2.0 method derived directly from Blood structs (`@derive(std.Json)`).
- **Self-Describing Schema (`engine.describe`)**: Any agent connecting to Cabal immediately discovers every method, parameter schema, component type, material catalog entry, shader uniform, and invariant without scraping source code.
- **Transactional Dry-Runs & Time-Travel Verification**: Agents can open a transaction (`tx.begin`), apply arbitrary scene/physics/shader/audio edits, deterministically step the simulation forward `N` ticks (`sim.step`), inspect physics contacts, raycasts, rendered pixel buffers, and audio LUFS/peak metrics, verify invariants, and either `tx.commit` or `tx.rollback`.
- **Headless-First Perception**: Because Blood separates effects (`service` / `layer` / `provide`), the entire engine runs deterministically without a window or GPU (`provide { Gpu.Sim, std.sys.Clock.Test, std.sys.MemFs }`) AND renders deterministic CPU shader previews (`pkg/shader`) + audio critic metrics (`pkg/audio`) so agents can literally "see" and "hear" their changes in tests and CI before a human ever opens a window.

### 1.2 Why Blood?
Cabal exploits Blood's unique language features directly:
1. **Effect-Driven Determinism (`needs` / `provide`)**: Swap deterministic simulation layers (`Gpu.Sim`, `Clock.Test`, `MemFs`, deterministic RNG) with live native hardware layers (`Host`, Metal/Vulkan/WebGPU, CoreAudio/WASAPI) without changing a single line of engine logic.
2. **Zero-GC Ownership & Linear Handles**: GPU resources (`pkg/gpu` `Buffer`, `Texture`, `Pipeline`, `RenderPass`, `Fence`) and engine handles are statically ownership-checked with zero garbage collection pauses and `@budget(max_heap_allocs: 0)` hot loops.
3. **First-Party Batteries Included**: Native reuse of Blood's zero-FFI libraries:
   - `pkg/math`: Right-handed `+X/+Y/-Z`, column-major `Mat4`, Hamilton `Quat`, `Transform`, `Aabb`, `Ray`, zero-alloc.
   - `pkg/gpu`: Capability-safe `service Gpu`, linear handles, `LeaseTracker`, `FrameRing`, `Gpu.Sim` deterministic trace verifier.
   - `pkg/shader`: WGSL/MSL shaders as data, typed uniform schema reflection, deterministic CPU software preview renderer.
   - `pkg/materials`: 20-material SI-metre OpenPBR 1.0 catalog & seamless procedural surface recipes.
   - `pkg/motion` & `pkg/timeline`: Exact nanosecond timebases, edit clocks, time ramps, springs, and analytic easing.
   - `pkg/audio`: Zero-alloc studio DSP, polyphonic synths, convolution/FDN reverb, WAV I/O, and BS.1770-4 LUFS/peak QA critic.
   - `pkg/graph`: Dynamic SoA and static CSR directed/undirected graphs, topological sort, Tarjan SCC, Dijkstra/A* (asset dependencies, render graph, navmesh/pathfinding).
   - `pkg/jsonrpc`: Strict RFC 8259 + JSON-RPC 2.0 framing-independent protocol layer.
   - `pkg/verify`: Property-based shrinking & finite state-machine model checking for engine invariants.
4. **Incremental Sub-Second Compilation**: Agents editing game systems or engine packages get instant `blood test` feedback on only the affected test closure.

---

## 2. Workspace Package Architecture

```
Cabal/
├── workspace.blood
├── docs/
│   ├── ARCHITECTURE.md      # Engine architecture & Unity/Unreal parity roadmap
│   └── LOOM_PROTOCOL.md     # Novel inter-agent messaging, scoping & work-stealing protocol
├── .cabal/loom/             # Build-time Scope Membranes & Boundary Capsules
├── pkg/
│   ├── cabal_loom/          # Novel multi-agent messaging, Scope Membranes, Frontier Cleaving
│   ├── cabal_core/          # Generational ECS, Scene Graph, Prefabs, Snapshots, Diffs
│   ├── cabal_assets/        # Content-addressed Asset Registry, Dependency DAG, Serialization
│   ├── cabal_physics/       # Deterministic 3D RigidBody, Colliders, Broad/Narrowphase, Raycasts
│   ├── cabal_render/        # Render Graph, PBR Materials, Shaders, Lighting, Gpu.Sim + CPU Capture
│   ├── cabal_media/         # Timeline/Animation Sequencer, Springs/Blending, 3D Spatial Audio + QA
│   └── cabal_runtime/       # Unified Engine Runtime, Deterministic Loop, JSON-RPC 2.0 Control Surface
└── apps/
    └── cabal_cli/           # Native `cabal` binary (JSON-RPC stdio server, headless demo, inspector)
```

### Dependency DAG (Strictly Acyclic)
```
cabal_loom     ──► (std, math, verify)
cabal_core     ──► (std, math)
cabal_assets   ──► (std, graph)
cabal_physics  ──► (std, math)
cabal_render   ──► (std, math, gpu, shader, materials)
cabal_media    ──► (std, math, timeline, motion, audio)
cabal_runtime  ──► (cabal_core, cabal_loom, cabal_assets, cabal_physics, cabal_render, cabal_media, jsonrpc, math, gpu)
cabal_cli      ──► (cabal_runtime, jsonrpc)
```

Notice that `cabal_loom`, `cabal_core`, `cabal_assets`, `cabal_physics`, `cabal_render`, and `cabal_media` have **zero cyclic dependencies** and clean disjoint boundaries — allowing independent parallel development and verification via Cabal Loom!

---

## 3. Unity & Unreal Feature-Parity Matrix (Agent-First)

| Engine Pillar | Unity / Unreal Equivalent | Cabal Agent-First Architecture | Phase |
|---|---|---|---|
| **Scene & ECS** | GameObject/Actor + DOTS/Mass ECS | Generational `EntityId`, typed component stores, hierarchical `Transform` propagation, tags/layers, Prefabs with overrides, deterministic world snapshots & structural diffs | **Implemented (`pkg/cabal_core`)** |
| **Multi-Agent Coordination** | *(None — novel to Cabal)* | **Cabal Loom**: Scope Membranes (`OwnSet`/`WatchSet`), Interest-Filtered Coordinate Routing, Boundary Capsules, Pressure-Driven Frontier Cleaving, Commutative Overlay Merge | **Implemented (`pkg/cabal_loom`)** |
| **Agent Control Surface** | Editor Scripting / Python API | Native JSON-RPC 2.0 control plane (**89 self-describing methods**: `engine.*`, `world.*`, `tx.*`, `physics.*`, `render.*`, `media.*`, `assets.*`, `loom.*`, `ai.*`, `vfx.*`, `net.*`, `build.*`), atomic transactions, dry-run simulation | **Implemented (`pkg/cabal_runtime`, `apps/cabal_cli`)** |
| **3D Physics & Queries** | PhysX / Chaos | Deterministic 3D rigid bodies, semi-implicit Euler, AABB/Sphere/Plane/Capsule colliders, spatial-grid broadphase, contact manifolds & impulse resolution, triggers, raycast & spherecast | **Implemented (`pkg/cabal_physics`)** |
| **Rendering, Shadows, Post-FX & LOD** | URP/HDRP / Lumen+Nanite | 3-pass Render Graph (`Gpu.Sim`), 20-material OpenPBR catalog (`pkg/materials`), WGSL/MSL shader reflection (`pkg/shader`), 5-tap PCF shadow occlusion, Narkowicz ACES + Gaussian bloom + vignette, 4-tier Nanite-style LOD/meshlets, real `pkg/image` PNG export | **Implemented (`pkg/cabal_render`)** |
| **Animation & Sequencer** | Animator / Timeline / Sequencer | Exact nanosecond `timeline` tracks, `motion` closed-form springs & easing curves, keyframe clips, skeletal FK/pose blending, analytic 2-bone & FABRIK IK | **Implemented (`pkg/cabal_media`, `pkg/cabal_vfx`)** |
| **Spatial Audio & DSP** | FMOD/Wwise / MetaSounds | 3D distance attenuation & stereo panning, procedural synth/SFX score DSL (`pkg/audio`), offline stem bounce, objective BS.1770-4 LUFS/peak/click QA critic | **Implemented (`pkg/cabal_media`)** |
| **Asset Pipeline** | AssetDatabase / Content Browser | Content-addressed Asset IDs, `pkg/graph` DAG with cycle detection & transitive invalidation, prefab/scene JSON serialization, cook manifests | **Implemented (`pkg/cabal_assets`)** |
| **Native Viewport & Live UI** | Unity Editor / Unreal Viewport | Live macOS Metal GPU desktop window (`pkg/ui` + `pkg/ui/app`) visualizing entities, shadow/bloom viewport preview, and live Loom Scope Membranes with interactive `SplitBid` cleaving | **Implemented (`apps/cabal_studio`)** |
| **AI, NavMesh & Scripting** | NavMesh / Behavior Trees / Blueprints | `pkg/graph` NavMesh baker + A*/Dijkstra + supercover LOS smoothing + Jacobi RVO crowd steering, agent-authored Behavior Tree IR/debugger, cascade-guarded Reactive Event Graphs | **Implemented (`pkg/cabal_ai`)** |
| **VFX, Particles & Terrain** | VFX Graph / Niagara / Terrain | Deterministic `pkg/noise` curl-turbulence particle emitters + procedural FBM terrain heightfields, unit normals, biomes, and raycasting | **Implemented (`pkg/cabal_vfx`)** |
| **Multiplayer & Rollback** | Netcode / Replication Graph | Deterministic GGPO-style rollback sessions with `pkg/lz4` compressed checkpoints, spatial Replication Graph with delta suppression, deterministic simulated packet-loss/jitter channel | **Implemented (`pkg/cabal_net`)** |
| **Packaging & Cross-Target** | Build Settings / UAT | 5-target reproducible build planning & `pkg/lz4` bundle packaging (`MacosArm64`, `LinuxX86_64`, `LinuxArm64`, `WindowsX86_64`, `Wasm32`) | **Implemented (`pkg/cabal_net`)** |

---

## 4. Verification Strategy

Every package enforces Blood's verification discipline:
1. **Deterministic Unit & Integration Tests** (`blood test`): Every subsystem runs deterministically with fixed seeds and mock/sim layers (`Gpu.Sim`, `MemFs`, `Clock.Test`).
2. **Formal Property & Model Verification (`pkg/verify`)**: Core invariants (Loom lease exclusivity, work-weight conservation under frontier cleaving, ECS generational safety, physics determinism) are proven via `verify.property` and `verify.spec` finite-state exploration.
3. **Finish Gate**: `blood check`, `blood lint`, `blood test`, and `blood build cabal_cli.main`.
