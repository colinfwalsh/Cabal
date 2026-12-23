# Cabal Loom: Spatial-Semantic Scope Membranes & Frontier-Cleaving Agent Mesh

## 1. The Problem with Existing Multi-Agent Messaging

When multiple AI agents collaborate on a complex codebase or build a 3D game world simultaneously, naïve messaging breaks down in four predictable ways:

1. **Broadcast Storms & Context Exhaustion**: Broadcasting chat messages to all agents floods every agent's context window with irrelevant state from unrelated subsystems or distant map regions.
2. **Scope Drift & Edit Collisions**: Without formal ownership boundaries, two agents silently mutate the same entity, transform, shader, or source file, causing lost work or merge conflicts.
3. **Static Sharding Imbalance**: Dividing work upfront guesses task difficulty poorly — Agent A finishes in 2 minutes and sits idle while Agent B hits a deep physics/lighting rabbit hole for 20 minutes.
4. **Silent Contract Drift**: Agent A refactors a component layout or scene anchor that Agent B relies on, and Agent B only discovers the breakage after doing wasted work.

---

## 2. The Cabal Loom Protocol

**Cabal Loom** is a unified inter-agent messaging, scoping, and load-balancing protocol implemented directly in Blood (`pkg/cabal_loom`) and used at **two layers**:
- **Engine Runtime Layer**: Multiple AI agents simultaneously constructing and testing a game world (e.g., Level Architect, Lighting/Shader Artist, Physics/Gameplay Engineer, Audio Designer, QA Verifier).
- **Engine Build Layer**: Multiple Orca worker agents building Cabal's packages in parallel git worktrees.

Loom replaces flat chat channels with **four coupled primitives**:

### 2.1 Scope Membranes (`OwnSet` + `WatchSet`)
Every participating agent registers a **Scope Membrane** with the Loom router:
- **`OwnSet` (Exclusive Write Lease)**: One or more disjoint `ScopeRegion`s that the agent holds an exclusive, epoch-stamped lease over:
  - `SpatialAabb { min, max }` — a 3D bounding volume in world space (e.g., dungeon room `[0,0,0]..[50,20,50]`).
  - `EntitySubtree { root_entity }` — an entity and its descendants in the scene graph.
  - `Subsystem { name }` — an engine domain (e.g., `"lighting"`, `"audio"`, `"physics"`, `"shaders"`).
  - `PathPrefix { prefix }` — a workspace/package directory or asset path (e.g., `"pkg/cabal_physics/"`).
  - **Invariant (Lease Exclusivity)**: Two active agents can NEVER hold overlapping `OwnSet` leases on the same `(Domain, Coordinate)`. The Loom router rejects conflicting lease claims before any mutation happens.
- **`WatchSet` (Read-Only Interest Lens)**: Regions/subsystems the agent depends on without mutating (e.g., Lighting watches `SpatialAabb` of Level Geometry; Gameplay watches `Subsystem("physics")`).

### 2.2 Interest-Filtered Coordinate Routing (Zero-Broadcast)
Agents NEVER broadcast raw prose to everyone. Every message carries a typed **Envelope**:
- `id`: Monotonic message ID
- `epoch`: World/coordination tick
- `sender`: `AgentId`
- `coord`: `ScopeRegion` (where the event occurred)
- `kind`: `MessageKind` (`BoundaryCapsule`, `LeaseEvent`, `PressurePulse`, `SplitBid`, `FrontierHandoff`, `ConflictPulse`, `Directive`)
- `contract_hash`: Content hash of the payload/interface
- `payload_json`: Compact structured payload

**Routing Rule**: A message is delivered to agent `B` *if and only if*:
1. `B != sender`, AND
2. `msg.coord` intersects `B.membrane.own_set` OR `B.membrane.watch_set`, OR `msg` is explicitly targeted to `B` (e.g., a `FrontierHandoff` or `ConflictPulse`).

Result: Every agent's inbox contains **only** changes touching its exact scope or watched contracts.

### 2.3 Boundary Capsules (Typed Interface Digests)
Instead of long natural-language status updates, agents publish **Boundary Capsules** (`@derive(std.Json)`):
- `producer`: `AgentId`
- `scope`: `ScopeRegion`
- `version`: Monotonic capsule revision
- `contract_hash`: Deterministic hash of exported symbols/entities/ports
- `exports`: Compact typed list of public anchors (entity IDs + world bounds, exported function signatures, material slugs, event topics)
- `invariants`: Machine-checkable assumptions downstream agents may rely on

When a producer updates a Boundary Capsule, Loom computes whether `contract_hash` actually changed and routes a compact capsule diff ONLY to agents whose `WatchSet` subscribes to that scope.

### 2.4 Pressure-Driven Frontier Cleaving (Work-Stealing Load Balancer)
To distribute work evenly **without knowing task duration upfront**:
1. Every agent's assigned backlog is modeled as a **`SplittableFrontier`** of unclaimed `WorkItem`s, each carrying:
   - `id`: Work item ID
   - `scope`: `ScopeRegion` (sub-box, entity batch, or module slice)
   - `weight`: Positive complexity weight (`u64`, e.g., estimated entities/functions/LOC)
   - `capability_tag`: Required skill/domain tag (e.g., `"spatial"`, `"physics"`, `"shader"`, `"general"`)
   - `splittable`: Whether this item can be cleaved spatially (e.g., splitting an `Aabb` along its longest axis into two disjoint halves!) or popped from the tail of the frontier.
2. Each agent tracks a **`LoadPressure`** metric:
   - `pressure_bp = (remaining_weight * 1000) / max(1, throughput_rate)`
   - Agents periodically emit lightweight `PressurePulse` telemetry.
3. **Automatic Rebalancing via `SplitBid` + `FrontierHandoff`**:
   - Whenever an agent's pressure falls below `low_water_bp` (it finishes early or is under-loaded), it posts a `SplitBid { bidder, max_weight, capability_tags }`.
   - Loom locates the **highest-pressure donor** whose pressure exceeds `high_water_bp` and has matching unclaimed frontier work (or a splittable spatial region!).
   - Loom atomically **cleaves** up to half the donor's excess weight (splitting an `Aabb` along its longest axis if needed, or popping tail `WorkItem`s):
     1. Shrinks/releases the cleaved `ScopeRegion` from the donor's `OwnSet` lease.
     2. Grants an exclusive `OwnSet` lease for the cleaved `ScopeRegion` to the bidder.
     3. Automatically adds a mutual `WatchSet` seam between donor and bidder along the cut boundary so neither drifts!
     4. Delivers a `FrontierHandoff` message containing the cleaved items + latest Boundary Capsules.
   - **Conservation Invariant**: Total work weight before cleave == donor remaining weight + bidder received weight; no work item is ever duplicated or dropped; leases remain strictly disjoint!

### 2.5 Commutative Overlay Merging & Conflict Pulses
At engine runtime, agents submit mutations inside a **Scoped Transaction** checked against their active `ScopeLease`:
- Writes inside `OwnSet` succeed and commute cleanly with all other agents holding disjoint `OwnSet`s.
- Any attempted write outside `OwnSet` (or overlapping a boundary anchor) is rejected cleanly and emits a typed **`ConflictPulse`** routed *exclusively* to the requester and the current lease owner, containing the conflicting coordinate and suggested remediation (request temporary sub-lease, widen watch contract, or rebase).

---

## 3. Formal Invariants Verified via `pkg/verify`

`pkg/cabal_loom` proves these invariants with property-based testing and finite-state model checking:
1. **Mutual Exclusion of Leases**: For all reachable states, no two distinct active agents hold intersecting `OwnSet` regions.
2. **Work Conservation under Cleaving**: `sum(donor_weights) + sum(bidder_weights)` is invariant across arbitrary sequences of `enqueue`, `complete`, `split_bid`, and `cleave`.
3. **Spatial Split Disjointness & Coverage**: Cleaving a `SpatialAabb` along its longest axis yields two non-overlapping sub-AABBs whose union equals the original AABB (half-open split convention `[min, mid)` and `[mid, max]`).
4. **Routing Soundness & Zero Leakage**: An agent never receives an unscoped message whose coordinate is disjoint from its `OwnSet ∪ WatchSet`.
5. **Monotonic Capsule Versioning**: Contract hashes and revisions strictly advance per scope; duplicate unchanged capsules suppress redundant delivery.
