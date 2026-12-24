# Research: full physics

Written 23 December 2026. Numbers in brackets such as [3] point to the list of sources. Every number says who measured it: **author** (the people who wrote the code), **vendor** (a company about its product), **third party** (somebody else) or **my estimate**. I ran no benchmark and no engine code for this report. The one calculation of my own is a one-dimensional model, marked where it is used. I opened every link in section 8.

## 1. Recommendation

1. Build a **soft-step solver** on the CPU, following the design of Box3D: soft contacts, 4 substeps with one solving and one relaxing pass each, and collision detection once per tick instead of four times.
2. Run it on several cores by colouring the contacts in a fixed order, so that the number of threads never changes a bit of the result.
3. Keep floating point: positions in `f64`, everything inside the solver in `f32`; two engines have been shown to give equal bits across threads and platforms that way [7], and fixed point costs about twice the time [10].
4. Keep these parts of today's engine: the one-value state with exact restore and hash, the special cases for boxes, spheres and capsules, the joint mathematics, the gyroscopic step and the sleeping rule.
5. Replace these: the uniform grid, matching contacts by distance, the energy limiter, the separate position pass, the sweep against all bodies, and body insertion that takes longer the more bodies there are.
6. Plan for **10,000 awake bodies with 28,000 contact pairs in 4 ms on 8 threads**, or 2,000 awake bodies in 4 ms on one thread.
7. Treat destruction in three classes: full bodies, cheap debris that never pushes anything, and pieces that are only drawn on the GPU.
8. Add ropes, cloth and soft bodies as particles inside the same substep loop (XPBD), and extra substeps for chosen groups such as ragdolls and vehicles; don't try to use one method for everything.
9. Keep fluids and sand on the GPU as drawn effects, and give the game a small deterministic water surface on the CPU.
10. Write the benchmark scenes and correctness tests of section 4 first, and run them on the present solver, because today nobody knows its results at large mass ratios, on stacks of more than 10 boxes or with long chains.

## 2. Options compared

"State" means that the technique would be part of the simulation and must give equal bits everywhere.

| Technique | What it gives | Cost | Needs | Maturity | Fit here |
| --- | --- | --- | --- | --- | --- |
| **Present solver**: hard contacts, 4 iterations and a position pass in each of 4 substeps | Works, deterministic, tested | 1.4 to 5.2 µs per box, one thread (repository) | – | In this engine | Keep parts; the loop repeats collision detection 4 times |
| **Soft step** (soft contacts, substeps, relax pass) | Stands well at low cost; the author's 2D comparison of 8 solvers ended with this choice [3] | 5,050-box pyramid: 6.2 ms, one thread, i7-13700K (third party) [6] | Colouring for threads | Box2D v3; Box3D in a game in development and in s&box [1] | **Best.** State. Same bits for any thread count [2] |
| **PGS with position pass** (Jolt) | Proven in large games, very complete feature list [11] | Same pyramid: 51.8 ms and it falls, at 1 step [6] | More iterations or substeps for tall piles | Shipped in Horizon Forbidden West, Death Stranding 2 [11] | Good source of features and tests, not of the solver |
| **TGS** (PhysX) | Better at mass ratios than PGS [14] | Same pyramid: 10.1 ms and falls at 1 step; 39.2 ms and stands best with 4 [6] | – | Shipped; the solver NVIDIA recommends [14] | Close relative of soft step, dearer in this test |
| **XPBD**, rigid and soft | One simple method for ropes, cloth and bodies [31] | 20-particle chain with 1:100,000 mass ratio: error 3.2 m with substeps, 322 m with iterations (author) [30] | Many substeps; friction is hard to get right [3] | Papers with demos; trouble at large mass ratios [29] | **Use for particles**, not for rigid stacks |
| **AVBD** | Hard contacts, stiff joints, clean breaking, made for GPUs | 110,000 bricks: 9.8 ms on an RTX 4090 (author) [25]; 10.4 ms on an M4 Max (third party) [26] | GPU; colours by body | Paper with code (2025); in Newton [28]; a CPU port repeats the demo bit for bit [27] | Bet for drawn debris (section 5) |
| **Reduced coordinates** (Featherstone, MuJoCo) | Joints without any error, large mass ratios in chains [16] | Grows with the number of joint axes; dearer than plain joints (vendor) [16] | Trees of joints; contacts still need another solver | PhysX, MuJoCo [21] | Later, only if the chain tests demand it |
| **Direct solver per group** | Stiff ragdolls, cranes, machines beside a cheap main solver | No figures published [22] | Groups chosen by the game | Shipped in Havok [22] | Good second stage after extra substeps |
| **Fixed-point rigid bodies** | Equal bits even where floats differ | 2.24× the float time, 2.13× with SIMD, worst scene 3.21× (author of the port, M3 Ultra, 4 threads) [10] | 128-bit products | Working port, MIT [10] | Not needed on CPUs |
| **GPU rigid bodies in floats** (PhysX) | Very many bodies | – | CUDA. Drops contacts with a warning when a buffer is full [15] | Shipped | Never as state: results vary between platforms [17][18] |
| **Offset geometric contact** | Cloth that never passes through itself | 246,000 vertices: 6.3 ms on average on an RTX 4090, 0.21 s on a CPU, per time step (author) [32] | Strong GPU | Paper (2025) | Drawn cloth, much later |
| **Material point method** (MPM) | Water, snow, sand, mud in one method | About 100,000 particles in real time on integrated graphics, where the same author managed 30,000 with SPH (claim, no frame time) [34] | GPU; stable large steps with PB-MPM [33] | Code from EA under BSD-3 [33] | Drawn only; better than SPH |
| **Shallow water** on a grid | Waves, floods, floating bodies | 900 × 135 cells: 19 ms with 4 threads on a CPU of 2010 (author) [35] | – | Simple and old; paper of 2010 | **Water as state**, on a small grid |

Two gaps matter. I found no comparison of AVBD with soft step by an independent party that looks at friction and stacking *quality*. And Havok, Unreal's Chaos and MuJoCo publish no time per step for scenes like ours; [22], [24] and [21] describe the methods only.

### Published timings beside ours

Milliseconds per step of 1/60 s. "Falls" means that the pyramid didn't stand.

| Scene | Engine and settings | Hardware, threads | ms | Measured by |
| --- | --- | --- | --- | --- |
| 1,000 boxes in stacks | **this engine**, 4 substeps | 14-core Apple silicon, 1 | 1.4 settled, 5.2 at first contact | `docs/STATUS.md` |
| 2,000 boxes in a pile | **this engine** | same, 1 | 3.6 settled, 12.7 at worst | `docs/STATUS.md` |
| Pyramid, 5,050 boxes, about 15,000 pairs | Box3D, 4 substeps | M2 Air, 1 / 4 · Ryzen 7950X, 1 / 8 | 9.1 / 2.8 · 5.5 / 0.88 | author [2] |
| | Box3D · Jolt · PhysX TGS · TGS with 4 substeps | i7-13700K, 1 | 6.2 · 51.8 falls · 10.1 falls · 39.2 | third party [6] |
| | Box3D · Jolt · Rapier, all as WebAssembly | 4-core cloud machine, 1 (95th percentile) | 13.3 · 80.6 · 37.5 | third party [7] |
| 196 pyramids, 10,780 boxes, about 28,000 pairs | Box3D | M2 Air, 1 / 4 · Ryzen 7950X, 1 / 8 | 19.4 / 6.3 · 12.6 / 1.65 | author [2] |
| Pile, 10,000 boxes | Box3D · Jolt · PhysX PGS · TGS | i7-13700K, 1 | 8.0 · 40.6 · 24.2 · 13.4 | third party [6] |
| 10,000 spheres, 19,800 joints | Box3D · Jolt · PhysX TGS | i7-13700K, 1 | 10.7 · 11.7 · 10.6 | third party [6] |
| Ragdoll piles, 3,680 bodies | Jolt | cloud server, 8 | 4.9× faster than with 1 thread | author [13] |
| Brick ring, 110,000 bricks | AVBD, 4 iterations | M4 Max GPU, in a browser | 10.4 | third party [26] |

- The times from [2] are my division of the published totals by the number of steps. Sleeping is off in the large pyramid and the joint scene, but on in the 196 pyramids and the hull pile of [2]. The 196 pyramids cost the same per box as the large one, so they probably stayed awake; I couldn't check that. The pair counts are mine, from the geometry; for the large pyramid they match the count published for the 2D version [4].
- The author of [6] maintains an engine derived from Box3D, so the choice of scenes may favour it. In a mixed pile measured by the author of a Rapier plugin the gap is much smaller: Rapier 11.3 ms, Jolt 13.7 ms, Box3D 9.7 ms, size and hardware not given [8].
- **An honest comparison is per contact pair.** A free stack has about one pair per box, so we need about 1.4 µs per pair when settled and 5.2 µs at first contact. Box3D needs about 0.6 µs in the large pyramid on an M2 Air, a slower computer than ours. We are more than 2 times behind per pair in the best case and about 8 times in the worst. The scenes differ, so step 0 of the build order repeats the published ones here. `docs/STATUS.md` doesn't say whether "settled" boxes were asleep; if they were, the gap is larger.

## 3. Design for this engine

### What today's code does, and what stays

`pkg/cabal_physics` has 5,900 lines. `world.step` divides a tick into 4 substeps, and **each substep repeats everything**: grid, pairs, contact points, 4 solving passes and a position pass. That is 4 collision detections, 16 solving passes and 4 position passes per tick. The new loop has 1 collision detection and 8 solving passes plus a cheap warm start per substep.

| Part | Decision | Reason |
| --- | --- | --- |
| `PhysicsWorld` as one value with exact restore and hash | **Keep** | Box3D's FAQ says it "does not have rollback determinism" [2], but its recordings contain exact snapshots now. Ours cover the whole game, not only the solids |
| Contacts of boxes, spheres, capsules, planes; block solving of joints, limits, motors | **Keep**; joints become soft | Sound; the collision spec is right to keep the special cases beside a general routine |
| `carry_spin` (gyroscopic step), own `sin_cos`; islands and sleeping | **Keep** | Box3D's author reports trees behaving wildly in an engine that lacked gyroscopic torque [1]. Islands are also the unit of work for threads |
| Grid with 4 m cells, built anew each substep; `limit_fast_motion` against all bodies | Replace both by trees | Hundreds of small pieces share one cell, and each is tested against each. The sweep costs fast bodies × all bodies |
| Matching contacts within 3 cm | Replace by feature ids | Small fragments have several contact points within 3 cm |
| `limit_energy`, scaling the impulses of a whole island | Remove | Serial, and one bad contact weakens a whole pile. The energy tests stay |
| `upsert_body` and `remove_body` | Bulk calls, stable slots | Moving the rest of the list for every piece is too slow when a wall breaks |

### One tick

1. **Commands.** Bulk insertion and removal, in id order. Freed slots are reused lowest first.
2. **Boxes and trees.** Three trees: static, moving, debris. Only awake bodies are updated.
3. **Pairs.** Each awake body asks the trees. Every pair is then tested again with its exact box plus the margin, and the list is sorted by (body, child, body, child). So the shape of a tree and its enlarged boxes **never reach the result**, and a restored world may build new trees.
4. **Contact points,** in batches of equal shape types. If two bodies have moved less than 5 cm and turned less than about 10° relative to each other, the old points are moved along instead (Box3D's *recycling*, "a large impact on performance" [2]). At most 4 points per pair, or per child.
5. **Islands,** by the existing union-find, for sleeping and for dividing work.
6. **Colours.** Go through joints, then contacts in sorted order, and give each the first of 24 colours that neither body uses; the rest go to a last group solved one by one. Contacts with static bodies are solved last.
7. **Four substeps:** velocities, warm start, solve with softness, move, relax. Particles of ropes and cloth run in the same loop.
8. **Restitution, store impulses, sweep fast bodies, events, sleep.** Events are sorted by id.

Start with Box3D's constants [2]: contact stiffness 30 Hz with damping ratio 10, twice the stiffness against static bodies, push-out speed at most 3 m/s, margin 2 cm.

### Data

- **Body, hot part** (64 bytes, own array): velocity, spin, change of position and rotation within this tick, flags; all `f32`. **Cold part:** centre of mass in `f64`, rotation, mass, principal axes, material, slot generation. Compounds and hulls need the centre of mass apart from the origin; today the two are the same.
- **Contact record** (kept between ticks): sorted key, relative pose at the last full test, normal, up to 4 points with feature id and impulses. This is state: it belongs to the hash and the snapshot, as today.
- **Contact block** (rebuilt each tick): 4 contacts side by side for `std.simd`. Hand-written SIMD made the 2D solver about 2 times faster on x86 and 1.5 times on an M2 (author) [4].
- Memory: about 0.5 KB per pair, so about 15 MB with 28,000 pairs (my estimate). A snapshot copies most of it.

**`f32` inside, `f64` outside.** All physics types are `f64` today, although they are called `Vec3f` and `Quatf`. Half the size doubles the SIMD lanes. Relative positions are calculated in `f64` and then shortened, so a large world stays exact. Box3D's documents put the price of `f64` positions at "a few percent" [2], its fixed-point port at 3 % [10].

### Deterministic on several cores

This changes a rule. `AGENTS.md` and `docs/ARCHITECTURE.md` say "no thread". It should become: **no result may depend on the number or timing of threads.** Four conditions make that true:

1. Work is cut into chunks of a constant size, never by thread count, and results are joined in chunk order.
2. Contacts of one colour share no moving body, so their order and the SIMD width don't matter.
3. The first-free-colour rule looks only at contacts that share a body. An island therefore gets the same colours alone as in the whole world, and solving island by island gives the same bits as colour by colour. The engine may choose whichever is faster.
4. No fused multiply-add unless written, no approximate reciprocals, no sums across threads, no time measurement that reduces quality. A budget is enforced by **counting** bodies.

The proof exists elsewhere: one test run gave equal hashes for Box3D and Jolt with 1 and 4 threads on Linux, macOS arm64 and Windows (third party) [7]. Rapier documents the same for its parallel solver [19]. Jolt gives the price of its cross-platform mode as about 8 % [12].

**The largest risk is Blood.** Its thread workers accept only scalars and owned values (`worker_violation`). By that rule whole islands can be moved into a worker and back. A collapsing wall is *one* island, and there the threads must write to different bodies of one shared array. `core-performance.md` has to answer whether Blood allows that; copying velocities back after each colour would cost most of the gain.

### Budget

At 60 ticks/s on the M4 Max. 8 threads leave 2 of the 10 fast cores to the game and the renderer. The numbers are targets, estimated from Box3D's results with an allowance of about 2 for a younger compiler.

| Load | Awake bodies | Pairs | 1 thread | 8 threads |
| --- | --- | --- | --- | --- |
| Normal play | 2,000 | 5,500 | 4 ms | 1 ms |
| Collapse, sustained | 10,000 | 28,000 | 20 ms | **4 ms** |
| Collapse, worst tick | 10,000 | 28,000, all new | – | 8 ms |
| Debris class, in addition | 10,000 | static world only | 5 ms | 1 ms |
| Asleep, in addition | 50,000 | 0 solved | 0.2 ms | 0.2 ms |
| Rollback, 8 ticks computed again | 1,500 | 4,500 | – | 8 ms for all 8 |
| Drawn only, on the GPU | 25,000 | – | – | 3 ms of GPU time |

- One thread is what WebAssembly builds get. They should plan with 1,000 to 1,500 awake bodies (my estimate).
- The debris row rests on Havok's claim that light particles are 4 to 6 times cheaper than bodies (vendor) [23].
- **Rollback decides how large a multiplayer battle can be.** `docs/specs/multiplayer.md` asks for 8 ticks with 500 entities in under 10 ms. With today's times, 500 boxes would take about 6 ms settled and 21 ms at first contact (my estimate, scaled from `docs/STATUS.md`), so the check would fail in exactly the interesting moment.

### Shapes and features

All rows except the last are simulation state and run on the CPU under the four conditions above.

| Feature | How | Limit |
| --- | --- | --- |
| Hull, compound | As in `docs/specs/collision.md`; face clipping with GJK for distance | 64 points, 64 children |
| Triangle mesh, height field | Static. Remove contacts whose normal no face under the body can cause. The height field reads the grid of `cabal_vfx` through `cabal_runtime` | 1,048,576 cells, as terrain today |
| Voxel shape | Contacts only from exposed faces, so inner edges can't catch a body. Rapier does this at about 1 byte per voxel and reports no ghost collisions (author) [20]. Format: `voxels-and-destruction.md` | set there |
| Debris class | Collides with the static world and with full bodies, never pushes them, no contact among debris. Every piece is independent, so threads are easy. When full, the oldest piece goes first | 16,384 |
| Character | A capsule outside the solver: sweep, collect planes, slide, step, follow the ground, push by impulse. Same scheme as Box3D's mover, which its author calls experimental [2]; Jolt has one too [11] | 1,024 |
| Ragdoll | Ball joints with cone and twist limits, soft motors towards a pose. The description is made from the skeleton by a rule, so an agent writes only exceptions | 64 bodies each |
| Groups | A joint group may ask for 2, 4 or 8 times the substeps, as Havok does [22] | factor 8 |
| Vehicle | Sweeps for wheels, spring and tyre friction as solver rows, data for engine and gears; Jolt's vehicle is the model [12] | 16 wheels |
| Ropes, cloth, soft bodies | XPBD particles with distance, bend and volume rules in the 4 substeps; two-way contact with bodies | 16,384 particles in the world |
| Breaking joints | Break when the impulse of a tick exceeds a limit. Structural strength belongs to the voxel report | – |
| Buoyancy, wind | Cut the shape at the water plane and push at the centre of the volume under water; wind is a formula of position and tick, so it needs no state | – |
| Water surface | Shallow water on a small grid; 128 × 128 should take about 1 ms on one core (my estimate from [35]) | 256 × 256 |
| **Drawn only:** dust, small pieces, splashes, snow, decorative cloth | GPU. Reads the simulation, never writes back. May differ between machines | by GPU time |

Destruction should follow Teardown: integer voxels, and each break as a **list of commands in a fixed order** [37]. VOID/BREAKER and THE FINALS are built around large destruction, but what I could open about them gives no timings [23][38]. Our whole simulation is deterministic, so we need no second mechanism for positions as Teardown did.

### Can a GPU give equal bits?

- **Not with floats across vendors.** Metal promises correctly rounded add, multiply and divide, but lets a device flush tiny numbers to zero and leaves the rounding mode open [36]. PhysX's maintainers expect different results between platforms [17]; Isaac Lab says the same for different hardware [18].
- **On one device, yes.** The browser version of AVBD repeats its bits on a given machine [26]. That is enough for tests, not for multiplayer.
- **With integers, in principle.** Integer sums don't depend on order, and GPU fluids already add up in fixed point [34]. On CPUs a fixed-point rigid solver costs about 2.1 to 2.2 times the time [10]; nobody has published the price on a GPU.
- **So decision 3** of `docs/specs/gpu-renderer.md` stays: the simulation never waits for the GPU and never reads from it. Servers have no GPU either.

### Where it plugs in

- `cabal_physics`: new files for trees, contacts, colours, solver, particles, mover and vehicles. It still knows nothing of entities. Hash name `cabal_physics.v3`.
- `cabal_runtime/physics_sync.blood`: a list of changes instead of a walk over all entities each tick. Debris bodies belong to physics; one entity owns the set. `capture_state`, `restore_state` and the scene file take the new state.
- The scene file stores only which bodies touch, not the stored impulses. A pile saved in motion and loaded can therefore continue differently from the original. Either store the contact records or say so in the documents.
- API: `sim.step` should report awake bodies, pairs, deepest overlap, largest joint error and removed debris. An agent can then judge a scene without a picture. No times in it, because they would differ between runs.
- Limits: `MAX_AWAKE_BODIES` 16,384 and `MAX_CONTACT_PAIRS` 131,072, with those in the table. A call that would exceed one is refused. Contacts are never dropped silently.

**Repository documents to correct:**
- `docs/specs/collision.md`, decision 3: contacts are sorted "by entity, child and feature … as they are now". Today they are sorted by entity pair only; children and feature ids don't exist.
- `docs/STATUS.md`: "up to about 2,000 moving bodies" is true for one thread and today's loop, not a limit of the approach. "Settled" needs a definition, and I found no script in the repository that repeats the measurements.
- `AGENTS.md` rule 4 and `docs/ARCHITECTURE.md`: "no thread", see above.

## 4. Build order

Sizes are relative. Each step leaves the engine working. Steps 1, 2, 4, 6 and 9 change results: run `check_determinism.py --write` and say why in the changelog. Steps 3 and 4 can run beside step 2, and steps 8 to 11 don't depend on each other.

| Step | Size | Needs | Done when |
| --- | --- | --- | --- |
| **0. Measure.** All scenes and tests below as programs, run on the present solver | S | – | The present numbers are in `docs/STATUS.md` |
| **1. Collision once per tick:** trees, sorted pairs, feature ids, recycling | M | 0 | B7; B5 faster than today; old tests pass |
| **2. Soft-step solver** in `f32` blocks and in colour order, one thread; energy limiter and position pass removed | L | 1 | B1, B2, B4, B5 on one thread; T1 to T4, T7; T5 and T6 without groups |
| **3. Bodies in bulk:** slots, change list, bodies owned by physics | M | 1 | B8 |
| **4. Hull, compound, height field, mesh** | L | 1, 2 | B3, B6; T8, T9 |
| **5. Threads:** islands first, then colours. Results don't change | L | 2; `core-performance.md` | B1 to B4 and B10 on 8 threads; T10 without B9 |
| **6. SIMD** for contact blocks. Results stay equal unless the order of sums inside a contact changes | M | 2 | At least 1.4× faster on B2, one thread |
| **7. Debris class, limits, voxel shape** | M | 3, 4; `voxels-and-destruction.md` | B9; T10 with B9 |
| **8. Character** | M | 4 | T11 |
| **9. Joints:** cone and twist, springs, breaking, groups; then ragdoll and vehicle | L | 2 | T5, T6 with groups; T12 |
| **10. Ropes, cloth, soft bodies** | L | 2, 5 | T13 |
| **11. Water surface, buoyancy, wind** | M | 4 | T14 |
| **12. Direct solver for joint trees** | M | 9 | Only if T6 fails with groups |
| **13. Drawn debris and fluids on the GPU** | L | 7; compute passes in the renderer | Bet 2 |

### Speed: what the finished solver must reach

On the M4 Max, release build, sleeping off, average over the scene's steps, best of 5 runs. The reference is Box3D's own result [2] on the M2 Air (1 thread) and the Ryzen 7950X (8 threads); sleeping was on there in B2 and B3.

| Scene | 1 thread | 8 threads | Reference |
| --- | --- | --- | --- |
| **B1** Pyramid, 5,050 boxes, 200 steps | ≤ 9.5 ms | ≤ 2 ms | M2 Air 9.1; 7950X 0.88 |
| **B2** 196 pyramids, 10,780 boxes, 100 steps | ≤ 20 ms | ≤ 4 ms | M2 Air 19.4; 7950X 1.65 |
| **B3** 5,120 hulls of 32 points in a pile, 500 steps | ≤ 30 ms | ≤ 6 ms | M2 Air 30.1; 7950X 1.70 |
| **B4** 10,000 spheres, 19,800 joints, 100 steps | ≤ 14 ms | ≤ 3 ms | M2 Air 11.0; 7950X 1.87 |
| **B5** 1,000 boxes in stacks, awake | ≤ 0.7 ms settled, ≤ 2 ms at first contact | – | Today 1.4 and 5.2 |
| **B6** 1,000 bodies on a mesh of 100,000 triangles | ≤ 4 ms | ≤ 1 ms | Collision spec |
| **B7** 50,000 sleeping bodies, nothing awake | ≤ 0.2 ms | – | – |
| **B8** 5,000 pieces created in one tick | ≤ 2 ms | – | – |
| **B9** A wall of 10,000 bricks hit by a 2 t ball, sleeping on | – | ≤ 4 ms on average, ≤ 8 ms at worst | – |
| **B10** Copy the state and compute 8 ticks again, 1,500 awake bodies | – | ≤ 8 ms | Multiplayer spec |

### Correctness: what it must pass

| Test | Scene | Must reach |
| --- | --- | --- |
| **T1** Stacks | 10 and 20 boxes of 1 m; 10 hulls | Stand 60 s; top moves < 1 cm sideways; asleep within 5 s |
| **T2** Pyramid | 30 boxes wide, 60 s | No box moves > 5 cm. (100 wide isn't a fair test: a note in Box3D's source says that 80 falls after 1,000 steps [2]) |
| **T3** Friction | Slope with tan = 0.5 | At friction 0.55 it moves < 5 mm in 10 s; at 0.45 its acceleration is within 2 % of the formula |
| **T4** Rolling | Ball down a slope; ball on a plane at 10 m/s | Acceleration within 1 % of 5/7 · g · sin; speed within 1 % after 10 s |
| **T5** Mass ratio | Heavy box on a light box, 10 s | Overlap < 5 mm at 10:1; < 35 mm at 100:1; < 5 mm at 100:1 in a group with 4 times the substeps |
| **T6** Joints under load | Chain of 100 links; same with a weight of 100 links at the end; scene B4 | Stretch < 1 %; < 2 % in a group; sag ≤ 1 m (Box3D 0.94 m [6]) |
| **T7** Energy | Free spinning body, 60 s; ball with restitution 1, 10 bounces; pile | Spin energy within 0.1 %; never higher than the start; total energy never rises by > 0.1 % of its first value |
| **T8** Ghost contacts | Ball, box, capsule and cylinder over flat meshes, ramps, crests and bumps, counted automatically | 0 on flat and ramp; path within 1 mm of the plane over 10 m; no count ever grows |
| **T9** Tunnels | 400 thin boxes on a wavy mesh; bodies at 100 m/s; 400 m/s at a 10 cm wall with `ccd` | 0 fall through |
| **T10** Equal bits | B2, B4, B9 with 1, 2, 4, 8 and 14 threads on all three platforms; restore at the worst tick; bodies inserted in another order | One hash each |
| **T11** Character | Stairs of 30 cm, slopes of 45° and 60°, a moving lift, a corner | Climbs, climbs, slides, stays on, doesn't shake (< 1 mm) |
| **T12** Ragdoll, vehicle | 100 ragdolls down stairs; car of 1.5 t at rest, then braking from 30 m/s | Joint error < 1 cm; at rest it drifts < 1 mm in 10 s; braking distance within 5 % of v²/(2μg) |
| **T13** Particles | Rope of 50 with a weight of 100 times its mass; cloth over a ball | Stretch < 2 %; no particle deeper than 5 mm |
| **T14** Water | Box with half the density of water; closed basin for 60 s | Floats half under water ± 1 %; volume of water within 0.1 % |

**Why T5 allows overlap.** Soft contacts give way under load. With Box3D's constants a contact sinks by about 0.28 mm times the mass ratio, so 28 mm at 100:1. With 4 times the substeps the stiffness can rise from 30 to 120 Hz, and it sinks 16 times less. I calculated this from its formula and checked it with a one-dimensional model of two bodies (0.55 mm, 3.0 mm, 27.9 mm and 276 mm at 1:1, 10:1, 100:1 and 1000:1). Real boxes with several points and tilting may be worse. The present solver has no such softness and **may be better here**; step 0 must record it before we replace it. Box3D's ghost scan and its baseline files are a good model for T8 [2].

## 5. Bets

**1. Roll back only what an input touched.** The usual rollback recomputes the whole world after a late input. Ours could store a hash per island and recompute only islands that the changed input reaches; the rest is already right to the last bit. *For it:* it needs exact determinism and exact restore, which we have and Box3D does not [2], and it could allow collapses in multiplayer far beyond the 1,500 bodies above. *Could kill it:* one large pile is one island; rules and triggers may read any entity; the test for new contacts between islands may cost too much. *Smallest experiment:* record a session with 1,000 bodies and two players, change one input 8 ticks back, and count the bodies whose state differs afterwards. Continue if it is below 20 % in most cases. No new solver needed.

**2. AVBD on the GPU for drawn pieces.** Tens of thousands of fragments that stack and roll, beside the 10,000 that count. *For it:* 110,000 bricks in 10.4 ms on an M4 Max, including collision, in a browser [26], so 25,000 might take 2 to 3 ms (my estimate, assuming linear cost). It needs no ray tracing, and the code is MIT. *Could kill it:* the renderer needs the GPU time; pieces visibly pass through things that only the simulation knows; a fault hangs the GPU, as ray tracing did here. *Smallest experiment:* 5,000 boxes on a height field in one compute pass, with a limit on the work per command buffer, stopped at the first hang. Continue below 1 ms. The owner should agree before anything runs on the GPU.

**3. An integer solver with equal bits on every GPU.** Destruction as real state with 100,000 bodies. *For it:* sums of integers don't depend on order, and the CPU price is known and bearable [10]. *Could kill it:* 32 bits may be too few for large mass ratios, and I expect 64-bit products to be slow on GPUs; servers need a CPU version with the same bits; it contradicts the decision that the simulation never reads from the GPU. *Smallest experiment:* no GPU. Write the solver for one stack and one chain with 32-bit integers on the CPU and run T1, T5 and T6. If they fail, the bet is dead at almost no cost.

## 6. What not to do

- **Don't move simulation state to a GPU in floats.** Equal bits aren't promised, and servers have no GPU.
- **Don't convert the CPU engine to fixed point.** It doubles the time and solves a problem that floats with fixed rules don't have [5][7][10].
- **Don't use one method for everything.** XPBD has trouble with friction [3]; AVBD shows softness in long chains at few iterations, as its authors say [25]. Coupling particles and bodies in one loop gives the same scenes with less risk.
- **Don't lower quality when a tick takes long.** Results would depend on the computer. Count bodies instead.
- **Don't add iterations to repair stacks.** In the authors' tests, substeps did more for the same time [3][30], and Bepu's author gives the same advice [9].
- **Don't start with articulated bodies.** Extra substeps for a group cover ragdolls and vehicles at a fraction of the work.
- **Don't bind to a C library.** Blood allows native code only in a program's `main`, and Box3D can't be restored exactly [2]. Porting ideas is fine: Box3D [2], Jolt [11] and the AVBD browser version [26] are MIT, PhysX is BSD-3 [14], Rapier Apache-2.0 [19]. Translated code must keep the notice.

## 7. Open questions

1. How does the present solver do on T1 to T7? Were the "settled" boxes in `docs/STATUS.md` asleep?
2. Can threads in Blood write to different elements of one array without copying? (`core-performance.md`)
3. Does Blood's compiler ever fuse a multiply and an add by itself? I found no statement in its reference. The equal bits on three platforms suggest that it doesn't, but SIMD code needs a test of its own.
4. How much slower than C is a contact loop in Blood? The whole budget assumes a factor of about 2.
5. How much time does copying 15 MB of contact records per tick take from rollback and undo?
6. **Owner:** is 1,500 awake bodies enough for multiplayer, or should bet 1 come early?
7. **Owner:** may debris be harmless to players and vehicles, as proposed?
8. **Owner:** may old recordings stop replaying when the solver changes, or must the old solver stay for them?

## 8. Sources

1. [Announcing Box3D](https://box2d.org/posts/2026/06/announcing-box3d/): history, features, use in games, gyroscopic trouble in another engine
2. [Box3D on GitHub](https://github.com/erincatto/box3d): source, documents, constants, benchmark files, ghost and tunnel tests; MIT. Read at commit 804557e. [Licence](https://raw.githubusercontent.com/erincatto/box3d/main/LICENSE)
3. [Solver2D](https://box2d.org/posts/2024/02/solver2d/): eight solvers compared by one author, in 2D
4. [SIMD Matters](https://box2d.org/posts/2024/08/simd-matters/): graph colouring, gain from SIMD, pair count of the pyramid
5. [Determinism](https://box2d.org/posts/2024/08/determinism/): rules for equal bits with floats
6. [aephysics, pull request 256](https://github.com/aether-lang-dev/aephysics/pull/256): Box3D, Jolt and PhysX on one computer; a ghost contact and its repair
7. [kiln, pull request 277](https://github.com/SeoJunLee-code/kiln/pull/277): WebAssembly timings; equal hashes on three systems
8. [Godot Rapier 0.35](https://godot.rapier.rs/blog/v0-35-0/): Rapier, Jolt and Box3D in Godot
9. [Bepu performance tips](https://raw.githubusercontent.com/bepu/bepuphysics2/master/Documentation/PerformanceTips.md): substeps with one iteration, cost by shape type
10. [fixed3d](https://raw.githubusercontent.com/mas-bandwidth/fixed3d/HEAD/README.md): fixed-point port of Box3D with timings; MIT
11. [Jolt Physics](https://raw.githubusercontent.com/jrouwe/JoltPhysics/master/README.md): features and games; [licence](https://raw.githubusercontent.com/jrouwe/JoltPhysics/master/LICENSE), MIT
12. [Jolt architecture](https://jrouwe.github.io/JoltPhysics/): cost of determinism, soft bodies, vehicles
13. [Jolt multicore scaling](https://jrouwe.nl/jolt/JoltPhysicsMulticoreScaling.pdf): speed by number of threads
14. [PhysX rigid bodies](https://nvidia-omniverse.github.io/PhysX/physx/5.6.1/docs/RigidBodyDynamics.html): PGS and TGS; [licence](https://raw.githubusercontent.com/NVIDIA-Omniverse/PhysX/main/LICENSE.md): BSD-3
15. [PhysX on the GPU](https://nvidia-omniverse.github.io/PhysX/physx/5.6.1/docs/GPURigidBodies.html): CUDA, buffers, dropped contacts
16. [PhysX articulations](https://nvidia-omniverse.github.io/PhysX/physx/5.6.1/docs/Articulations.html): reduced coordinates; [best practices](https://nvidia-omniverse.github.io/PhysX/physx/5.6.1/docs/BestPractices.html): when they pay
17. [PhysX discussion 99](https://github.com/NVIDIA-Omniverse/PhysX/discussions/99): a maintainer on GPU determinism
18. [Isaac Lab, reproducibility](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/features/reproducibility.html): results vary with hardware
19. [Rapier determinism](https://rapier.rs/docs/user_guides/rust/determinism/): a parallel solver equal to the serial one; [Rapier itself](https://raw.githubusercontent.com/dimforge/rapier/master/README.md): Apache-2.0
20. [Dimforge, the year 2025](https://dimforge.com/blog/2026/01/09/the-year-2025-in-dimforge/): voxel shape, rigid bodies on the GPU
21. [MuJoCo, computation](https://mujoco.readthedocs.io/en/stable/computation/index.html): reduced coordinates, determinism
22. [Havok's constraint solver](https://www.havok.com/blog/how-havoks-constraint-solver-works-pgs-baumgarte/): groups, direct solver, mass ratios
23. [Havok physics particles](https://www.havok.com/blog/havok-physics-particles-sdk/): 4 to 6 times cheaper than bodies (vendor); [Havok in VOID/BREAKER](https://www.havok.com/blog/delivering-a-destruction-spectacle-in-void-breaker/): destruction in a released game, no timings
24. [Unreal physics](https://dev.epicgames.com/documentation/en-us/unreal-engine/physics-in-unreal-engine): what Chaos covers
25. [AVBD paper](https://graphics.cs.utah.edu/research/projects/avbd/Augmented_VBD-SIGGRAPH25.pdf): method, timings, limits
26. [three-avbd](https://raw.githubusercontent.com/team-lily/three-avbd/HEAD/README.md): AVBD in a browser, measured on an M4 Max; MIT; [three-voxel-destruction](https://raw.githubusercontent.com/sbobyn/three-voxel-destruction/HEAD/README.md): 94,000 voxel bodies in a browser; MIT
27. [avbd-demo3d](https://raw.githubusercontent.com/savant117/avbd-demo3d/HEAD/README.md): the AVBD authors' demo; [avbd-unity](https://raw.githubusercontent.com/GrayDex/avbd-unity/HEAD/README.md): a CPU port with equal bits
28. [Newton, SolverVBD](https://newton-physics.github.io/newton/1.2.0/api/_generated/newton.solvers.SolverVBD.html): AVBD for rigid bodies in another engine
29. [Vertex block descent](https://arxiv.org/pdf/2403.06321): the method behind AVBD; XPBD at mass ratios
30. [Small Steps](https://diglib.eg.org/bitstreams/5ccd0aa4-edd9-48a1-8ed5-1c50d227a37a/download): substeps against iterations
31. [Rigid bodies with XPBD](https://matthias-research.github.io/pages/publications/PBDBodies.pdf): one method for joints, contacts and soft bodies
32. [Offset geometric contact](https://graphics.cs.utah.edu/research/projects/ogc/): cloth without penetration
33. [PB-MPM](https://media.contentapi.ea.com/content/dam/ea/seed/presentations/seed-siggraph2024-pbmpm-paper.pdf): stable MPM at large steps; [PB-MPM code](https://raw.githubusercontent.com/electronicarts/pbmpm/HEAD/README.md): WebGPU, BSD-3
34. [WebGPU-Ocean](https://raw.githubusercontent.com/matsuoka-601/WebGPU-Ocean/HEAD/README.md): particle counts on integrated graphics, fixed-point sums
35. [Shallow water with particles](https://matthias-research.github.io/pages/publications/hfFluid.pdf): CPU and GPU times of 2010
36. [Metal shading language](https://developer.apple.com/metal/Metal-Shading-Language-Specification.pdf): sections 8.1 to 8.4, what floats promise
37. [Teardown multiplayer](https://blog.voxagon.se/2026/03/13/teardown-multiplayer.html): integer destruction as a stream of commands; [Teardown author's new engine](https://80.lv/articles/see-what-s-new-in-teardown-creator-s-custom-voxel-physics-engine): substeps and a parallel solver chosen for voxels as well
38. [THE FINALS, GDC 2024](https://gdcvault.com/play/1034307/): fracture, replication, structural analysis (only the abstract is open)
