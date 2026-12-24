# Cabal Loom: how agents share a world

Loom keeps several agents from overwriting each other's work, tells each one only what concerns it, and moves work from busy agents to idle ones. It is the package `pkg/cabal_loom` and the `loom.*` methods.

## In practice

```
loom.register_agent   {"agent":"lighting"}
loom.claim_lease      {"agent":"lighting","scope":{"Subsystem":{"name":"lighting"}},"ttl_ticks":3600}
                      -> a receipt with `epoch` (the fence) and `expires_tick`
world.set_component   {"entity_id":7, ..., "agent":"lighting"}
loom.heartbeat        {"agent":"lighting","ttl_ticks":3600}
```

The engine checks every write, whichever method makes it:

- An agent that gives its name must be registered.
- A write that touches someone else's active lease is refused with `-32010`. The error names the holder, the region and the tick at which the lease runs out.
- A caller without a name may write only where nobody holds a lease.
- A lease with `ttl_ticks` lapses unless it is renewed, so an agent that crashed blocks nobody for long. **Ticks are game ticks**: a lease doesn't run out while the simulation stands still.
- Each claim returns a new fence. An agent that was away can present its old fence to learn whether somebody else had the region in between.

Over HTTP the `Cabal-Agent` header names the agent for every call. **The name is taken on trust.** Everyone with the token can use any name, so leases prevent accidents and not attacks.

Leases cover the engine's state. They don't cover files: two agents that save the same file overwrite each other.

## 1. The Problem with Existing Multi-Agent Messaging

When several AI agents build one 3D game world at the same time, naïve messaging breaks down in four predictable ways:

1. **Broadcast Storms & Context Exhaustion**: Broadcasting chat messages to all agents floods every agent's context window with irrelevant state from unrelated subsystems or distant map regions.
2. **Scope Drift & Edit Collisions**: Without formal ownership boundaries, two agents silently mutate the same entity, transform or shader, causing lost work.
3. **Static Sharding Imbalance**: Dividing work upfront guesses task difficulty poorly — Agent A finishes in 2 minutes and sits idle while Agent B hits a deep physics/lighting rabbit hole for 20 minutes.
4. **Silent Contract Drift**: Agent A refactors a component layout or scene anchor that Agent B relies on, and Agent B only discovers the breakage after doing wasted work.

---

## 2. The Cabal Loom Protocol

**Cabal Loom** decides which agent may write to which part of a world, tells agents about changes that concern them, and hands out work. It is part of the engine (`pkg/cabal_loom`), so its leases apply to every method that writes. It covers the running world. It does not coordinate agents that edit source files; use git worktrees for that.

Loom replaces flat chat channels with **four coupled primitives**:

### 2.1 Scope Membranes (`OwnSet` + `WatchSet`)
Every participating agent registers a **Scope Membrane** with the Loom router:
- **`OwnSet` (Exclusive Write Lease)**: One or more disjoint `ScopeRegion`s that the agent holds an exclusive, epoch-stamped lease over:
  - `SpatialAabb { min, max }` — a 3D bounding volume in world space (e.g., dungeon room `[0,0,0]..[50,20,50]`).
  - `EntitySubtree { root_entity }` — an entity and its descendants in the scene graph.
  - `Subsystem { name }` — an engine domain (e.g., `"lighting"`, `"audio"`, `"physics"`, `"shaders"`).
  - `PathPrefix { prefix }` — a workspace/package directory or asset path (e.g., `"pkg/cabal_physics/"`).
  - **Invariant (Lease Exclusivity)**: Two active agents never hold overlapping `OwnSet` leases. The Loom router rejects conflicting lease claims before any mutation happens.
- **`WatchSet` (Read-Only Interest Lens)**: Regions/subsystems the agent depends on without mutating (e.g., Lighting watches `SpatialAabb` of Level Geometry; Gameplay watches `Subsystem("physics")`).

### 2.2 Messages go where they matter
Every message carries a typed **Envelope**:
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

### 2.5 Conflict pulses
A claim that overlaps someone else's lease is refused, and both sides get a **`ConflictPulse`** with the region in question, so the holder learns that someone is waiting.

---

## 3. Invariants and how they are tested

Property tests run random sequences of operations and check these after every step. They use `pkg/verify`, which shrinks a failing sequence to a short one. This is testing, not proof: it covers many sequences, not all.

1. **Leases exclude each other.** No two agents hold overlapping regions. Regions are resolved against the world, so a box and an entity standing in it count as overlapping. A separate, simpler oracle checks the result.
2. **Work is conserved.** The total weight stays the same however work is added, split and moved.
3. **Splitting a box** along its longest side gives two halves that don't overlap and together cover the box: `[min, mid)` and `[mid, max]`.
4. **Messages stay in scope.** An agent gets no message about a region that it neither holds nor watches, unless it is addressed to it.
5. **Capsule versions only go up**, and publishing an unchanged capsule tells nobody.

`scripts/smoke_test.py` runs eight agents against one server at the same time.

## 4. Not covered yet

Per-agent tokens and leases on files are on the [roadmap](ROADMAP.md).
