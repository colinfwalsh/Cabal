# Voxels and destruction

Research report, 2026-12-23. The question: which world representation lets everything in a level be cut, blown up, dug through and collapse, looks good enough for a AAA demo, and stays deterministic, undoable and small enough to replay and send over a network?

How to read the numbers. **Authors** means measured by the people who made the technique. **Vendor** means a company's claim about its product. **Independent** means measured or analysed by someone else. **Prototype** means measured for this report: a throwaway C program (clang -O2, one thread, no GPU) on the M4 Max while other work kept the machine busy, median of 15 runs, run three times. **Estimate** means calculated or guessed here. The prototype is not in the repository.

## 1. Recommendation

Make a sparse grid of small voxel bricks the only truth about solid matter: 8×8×8 voxels per brick, one byte of material per voxel, 10 cm voxels for the world. Change it only through integer commands such as "carve this sphere" and "split off this piece", so that every machine gets the same bits and a recording or a network message holds the command and never the voxels. Never change a stored brick in place: an edit writes new bricks and swaps their numbers, which makes undo, rollback and saving cost as much as the change and not as much as the world. Draw it first as triangle meshes built per 3.2 m chunk, because the existing Metal driver can already draw those. Later let compute shaders trace the same bricks for shadows, ambient occlusion and bounced light, without hardware ray tracing. Teach the physics one new shape, a voxel volume, instead of turning voxels into thousands of boxes. After each edit, find the parts that lost contact with the ground, turn them into bodies with exact integer mass, and limit how many live at once. Add a load calculation over the brick graph, so that a house on one remaining voxel falls down, which Teardown never solved. Build the blocky version through to a collapsing building before starting smooth terrain, water or global illumination.

## 2. Options compared

### World representation

| Technique | What it gives | Cost | Needs | Maturity | Fit |
| --- | --- | --- | --- | --- | --- |
| **Dense bricks in a sparse grid** ([BrickMap](https://github.com/stijnherfst/BrickMap), Teardown's [next engine](https://blog.voxagon.se/2024/12/29/year-summary.html), [Donkey Kong Bananza](https://dev.classmethod.jp/en/articles/cedec-2026-voxel/)) | Direct edits, simple collision, easy to trace | 1 byte per voxel in mixed bricks. A test building with empty rooms takes 0.46 KB per m³ at 10 cm (prototype), against 1 KB dense | A brick pool | Shipped in a game (Bananza uses 8³ chunks) | **Best.** Edits cost what they touch |
| One dense grid per object ([Teardown](https://blog.voxagon.se/2020/11/18/teardown-quicksave.html)) | The simplest of all | 1 KB per m³ at 10 cm, 8 KB at 5 cm, 64 KB at 2.5 cm (arithmetic). Large levels hold about half a billion voxels (authors) | Small objects | Shipped in a game | Good for props, wasteful for a world |
| Sparse 64-tree ([guide](https://dubiousconst282.github.io/2024/10/03/voxel-ray-tracing)) | Compact, quick to trace | Bistro at about 8K: 358 M voxels in 224 MB, 0.62 bytes each, against 1.02 for an octree (author) | A pool allocator for edits | Article with code | Good later as a GPU copy |
| SVDAG, octree with shared subtrees ([Aokana](https://arxiv.org/pdf/2505.02017)) | The smallest static worlds | More than 10 billion voxels: 424 MB of GPU memory, 6 ms per frame (authors, RTX 3060 Ti, screen resolution not found) | Rebuild after a change; Aokana has no run-time edits | Paper only | Distant scenery at most |
| HashDAG, an editable SVDAG ([paper](https://raw.githubusercontent.com/Phyronnaz/HashDAG/master/ModifyingCompressedVoxels-main.pdf), [GPU version](https://diglib.eg.org/handle/10.2312/pg20241310)) | Edits and undo on a compressed world | Garbage collection 25 s at 64K (authors, i7-8700K). GPU version: 15–18 ms per frame while editing with a brush of 1140–1820 voxels radius (authors, RTX 4080) | Hash tables, garbage collection, CUDA in the published code | Paper with code | Poor: pauses, and memory layout depends on edit history |
| [NAADF](https://www.cg.tuwien.ac.at/research/publications/2026/ulschmid-2026-naadf/): 4³ blocks in 16³ chunks, empty cells store the distance to matter | Very fast tracing without ray tracing hardware | 7.0 billion primary and 2.1 billion secondary rays per second at 3840×2160, 75 MB for San Miguel (authors, RTX 3090 Ti) | 16 bits per voxel, background distance updates | Paper with code (MIT, DirectX 11) | **Good model for the GPU copy** |
| OpenVDB, [NanoVDB](https://arxiv.org/pdf/2611.08665) | Film-quality sparse volumes, smoke, fire | Grows a grid of 567 M active voxels in 2.0 ms (authors, RTX PRO 6000 Blackwell) | CUDA for the dynamic part | Shipped in engines and film tools | Ideas for smoke, too heavy as truth |
| Signed distance fields ([Lumen](https://dev.epicgames.com/documentation/en-us/unreal-engine/lumen-technical-details-in-unreal-engine)) | Smooth shapes, soft shadows, cheap long rays | Lumen: about 8 ms at 1080p internal resolution on current consoles at Epic quality (vendor) | Distances repaired after each cut | Shipped in an engine | Good for authoring and light, poor as truth: no material inside, thin walls vanish |
| Smooth surface from voxels ([surface nets](https://docs.rs/fast-surface-nets), dual contouring in Bananza, [Transvoxel](https://transvoxel.org/)) | Natural ground from the same grid | About 20 M triangles per second on one 2.5 GHz Core i7 core (author) | One density byte per voxel | Shipped in games | **Second step,** for ground and rock |
| Meshes cut on demand | Sharp cuts, any resolution | No useful published game cost found | Robust geometry code, closed meshes | Shipped in a game: [Rainbow Six Siege](https://news.ubisoft.com/en-us/article/4GHX2yepSaKkflLjLAlpwO/the-art-of-destruction-in-rainbow-six-siege-an-interview-with-julien-lheureux) breaks walls at run time by material (vendor, method not described) | Poor: precision trouble, hard to keep deterministic |

### Drawing

| Technique | What it gives | Cost | Needs | Maturity | Fit |
| --- | --- | --- | --- | --- | --- |
| **Chunk meshes, merged faces** ([binary greedy meshing](https://github.com/cgerikj/binary-greedy-meshing)) | Works with today's rasterizer, shadow maps and MSAA | 50–200 µs per 64³ chunk, 74 µs on average, 8 bytes per face (author, Ryzen 3800X, one thread) | A packed vertex format with a material per face | Meshes built from voxels shipped in Bananza; this mesher is MIT code | **First step** |
| Trace each object inside its box ([frame analysis](https://juandiegomontoya.github.io/teardown_breakdown.html)) | No meshes at all; tiny voxels | One draw of a box per object; no time published | Its own depth test in the shader, objects sorted front to back | Shipped in Teardown | Later, for many small pieces |
| **Compute rays through a brick grid** (NAADF; [40 formats compared](https://arxiv.org/pdf/2410.14128)) | Shadows, occlusion and bounced light that follow every edit | NAADF: full path-traced light with denoising in 13.45 ms at 2560×1440 (authors, RTX 3090 Ti) | Compute in the Metal driver, a denoiser | Paper with code | **Second step.** I found no Apple GPU numbers |
| World shadow volume, 1 bit per voxel ([frame teardown](https://acko.net/blog/teardown-frame-teardown/)) | Light that reacts at once | 262 MB for one level; about 50 small texture updates after an explosion (independent) | A second copy of the world | Shipped in Teardown | The idea fits; store it per brick instead |
| [Split radiance cascades](https://arxiv.org/pdf/2607.20384) | Bounced light without noise | 8.6–11.5 ms (authors, RTX 3080 Laptop, screen resolution not found); tracing is 1.3–4.5 ms of it | A ray tracer; ours would be the brick grid | Paper only | Candidate for the light topic |
| Splatting: soft points, or [sparse voxels rasterized in order](https://arxiv.org/pdf/2412.04459) | Photographic scenes learned from pictures | Made for fixed scenes; light is baked into the colours | Training per scene | Paper with code | No: nothing can be cut or lit anew |
| Hardware ray tracing (Teardown's next engine) | Best light for the least code | No time published | Hardware that has hung this Mac five times | In development | An option for later, never the only way |

### Destruction and physics

| Technique | What it gives | Cost | Needs | Maturity | Fit |
| --- | --- | --- | --- | --- | --- |
| Fracture in advance ([Chaos](https://dev.epicgames.com/documentation/en-us/unreal-engine/destruction-overview), [Blast](https://nvidia-omniverse.github.io/PhysX/blast/docs/api/extensions/ext_stress.html)) | Beautiful, controlled pieces | Memory for all pieces; the same break every time | Artists or a tool per object | Shipped in engines | Poor as a base: nothing smaller than a piece can break |
| [Fracture modes](https://arxiv.org/pdf/2111.05249) | Realistic pieces chosen by impact | 1.1–2.0 ms per impact after 0.6–12 s per mode in advance (authors, laptop i7) | A volume mesh per object | Paper with [code](https://github.com/sgsellan/fracture-modes) for non-commercial use only | Ideas for piece shapes, no code |
| **Fracture at run time on the grid** (Teardown) | Any hole anywhere; no preparation | 4 m blast in a facade: 1.1 ms for the edit and its local search (prototype) | Bricks | Shipped in a game | **Best** |
| Load through a bond graph (Blast; "Strain" in [The Finals](https://ixbt.games/en/news/2026/10/05/roman-smirnov-pokazal-ulucsennoe-razrusenie-okruzeniia-v-the-finals-suter-avtorov-arc-raiders-polucit-bolsoe-obnovlenie.html)) | Weak buildings collapse | 0.03 ms per pass over a building of 8,582 nodes and 17,691 bonds (prototype) | Strength per material | Shipped in a game | **Yes,** on bricks |
| **Contacts straight from voxels** ([Parry](https://docs.rs/crate/parry3d/latest/source/src/shape/voxels/voxels.rs), [Bonten](https://milanbonten.github.io/voxel-physics)) | No conversion after a cut; no catching on inner edges | No time published | A neighbour mask per voxel | Shipped in an engine (Rapier) | **Best** |
| Boxes merged from voxels | Works with today's box contacts | Up to hundreds of boxes per piece (estimate), rebuilt after each cut | Compound shapes | Common practice | Stopgap for props |
| Convex decomposition | Few smooth colliders | Slow, approximate, fills holes | An offline tool | Shipped in engines | No: a hole must be a hole |

## 3. Design for this engine

### The truth

A new package `pkg/cabal_voxel` holds the data and the integer algorithms and knows nothing of entities, physics or drawing. Bricks, pieces, loads, rubble and cells of water or fire are simulation state: integers, visited in a fixed order. Only the motion of bodies uses 64-bit floats, as today.

```
VoxelWorld
  volumes      Vec<Volume>, ordered by id. Volume 0 is the level; the others are props and pieces
  bricks       pool of [u8; 512] material planes, addressed by u32
  extra        optional second plane per brick: density (smooth ground) or damage
  materials    table of at most 255 entries
  journal      what each edit replaced
Volume
  voxel_mm     50, 100 or 200
  chunks       dense array of u32, one per 32³ voxels (3.2 m at 10 cm)
Chunk          64 brick numbers, 64 brick hashes, version, "changed" flag
```

- **Uniform bricks cost nothing.** Brick numbers 0–255 mean "all air" or "all material n". Solid ground needs no storage below its surface. Equal bricks from a recipe share one number.
- **Memory.** The prototype's building (20×20×24 m, 8 storeys, walls 20 cm thick) has about 8,500 mixed bricks, 4.4 MB. A hundred different buildings take about 440 MB (estimate); a hundred copies of one take little more than one until they are damaged. At 5 cm expect about four times as much, because mostly surfaces cost memory (estimate).
- **Voxel size.** 10 cm is what [Teardown uses](https://softwareengineeringdaily.com/wp-content/uploads/2024/12/SED1772-Teardown.txt). Use 5 cm for props where detail shows.

### Edits

Every change is one of a few commands: `fill` (box, sphere, cylinder, capsule), `carve`, `paint`, `explode`, `split`, `stamp`. The caller gives metres. The engine rounds them once to 1/1024 of a voxel and then uses integers only. This follows Teardown, whose destruction was rewritten in fixed-point integer mathematics so that each client can repeat it ([Gustafsson](https://blog.voxagon.se/2026/03/13/teardown-multiplayer.html)).

An explosion runs in fixed steps:

1. List the touched bricks in z, y, x order. Refuse the call if there are more than the limit.
2. Power falls with distance. One integer line per brick from the centre adds up the resistance in between, so a wall shields what is behind it.
3. Voxels whose hardness is below the power vanish. The next shell gets damage.
4. The shell is split into cells around seeded integer points. Cell size and stretch come from the material: brick breaks into small lumps, wood into long splinters.
5. Write new bricks, note the old numbers in the journal, update hashes, mark chunks as changed.

### Finding loose parts, and load

- **Two levels.** Each brick gets its own connected parts (a flood fill over 512 voxels, only for touched bricks). A union-find then joins parts across brick faces. The prototype needed 0.8 ms for 627 touched bricks and 2.5 ms to join all 29,000 filled bricks of its scene from scratch. For a whole level, store the joined parts per chunk and join chunks only; this keeps the cost near that of the prototype (estimate). Teardown's author calls the search in very large objects "a really challenging technical problem"; it was solved a few months after the first release (same interview). So do this early.
- **Load.** Nodes are brick parts, bonds are the shared faces times material strength, the ground is fixed. Each pass moves load towards the ground in integers, in a fixed order. A bond that carries more than its limit breaks. Run about 20 passes per tick on changed structures only: 0.6 ms for the test building (estimate from the measured 0.03 ms per pass). Spreading it over ticks also gives the creak before the fall.
- **What this simple model can't see** is bending. Blast solves linear and angular loads and has separate limits for tension, compression and shear. If long balconies stay up that should fall, port that model; its licence (BSD-3-Clause) allows it. The prototype timed the passes but did not check whether collapses look right.
- **Agents need this too.** Artists on Red Faction: Guerrilla ["had to become structural engineers"](https://www.cbsnews.com/news/red-faction-guerrilla-q-a) because their buildings crumbled at the start. `voxel.check` therefore reports overloaded bonds and loose parts, with positions, before the game runs.

### Pieces as bodies

- **Mass.** Sum mass, mass × position and mass × position² as 64-bit integers. This is exact, so a piece weighs the same on every machine. With at most 512 voxels per side and 65,535 g per voxel the sums stay below 2⁶², so they can't overflow. A 1.1 M voxel building took 3.4 ms (prototype); sums kept per brick would make it far cheaper.
- **Changes in `cabal_physics`.** `BodyDesc.position` is both the collider's centre and the centre of mass, and the inertia has no rotation of its principal axes (`types.blood`). Pieces need an offset and that rotation.
- **`Shape.Voxels`.** Each filled voxel has a mask of its open faces. Corner voxels test against everything, edge voxels only against edges, inner voxels only serve to push deep overlaps out. Contacts come from open faces only, so a box slides over a floor without catching on seams. Keep at most 4 contacts per pair of bricks and 16 per pair of bodies, sorted by brick, voxel and feature.
- **The level is not a body.** `advance` builds solver data for every body in every substep, static ones too. The level has to be asked directly: "which filled voxels are in this box?"
- **A piece keeps its bricks.** Only bricks shared with a neighbour are rewritten; the others change owner by number.
- **System packages don't know each other.** Treat `cabal_voxel` like Blood's `math`: a library with data and queries that physics, rendering and navigation may read. The runtime owns the world and hands it to them. This is an exception to state in `ARCHITECTURE.md`.

### Debris budget

| What | Limit | Then |
| --- | --- | --- |
| New bodies per explosion | 64, largest first (ties by position) | the rest become drawn-only fragments |
| Live pieces | 256 | the longest asleep are frozen |
| Frozen pieces | 1,024 volumes, no solver cost | the oldest are written into the level as rubble |
| Drawn-only fragments | 4,000 | the oldest fade |

Old rubble stays and can be climbed and dug. [Battlefield 6](https://www.ea.com/en/news/how-battlefield-6-redefined-destruction) keeps ruins and The Finals is adding piles that players climb (vendor statements). Writing a rotated piece into the grid changes its shape a little; round its rotation to integers first so that this is the same everywhere. All of this but the drawn-only fragments is simulation state.

### Data derived from the bricks

All of it can be thrown away and rebuilt. None of it is hashed or saved, and none flows back into the simulation, except navigation, which is built inside the tick.

| Data | Built from | When |
| --- | --- | --- |
| Meshes, 32³ voxels each, 8 bytes per face | bricks plus one voxel of border | after the tick, on worker threads |
| Far meshes at 2×, 4×, 8× voxel size | finer level, most frequent material | when idle |
| GPU brick grid: number per brick, 1 bit per voxel, distance to the next filled brick | brick numbers and masks | changed bricks only |
| Face masks for contacts | bricks | on first use after a change |
| Navigation tiles of 3.2 m | column heights and clearance | in the tick, a fixed number per tick, in order |

- **First renderer.** Extend `gpu_scene.blood`: the 24-byte vertex has no material, and `MAX_GPU_MESH_SLOTS` is 8,192. Put all chunks in a few large buffers and give each face a material number. The software renderer draws the same faces and stays the reference.
- **Look.** Colour, roughness and relief come from procedural textures projected along the three axes, as in Bananza. Broken faces show the inside of the material. Edges get a small bevel in the shading normal.
- **Light.** With shadow maps, sun and lamps react to a broken wall as soon as its mesh is new. The GPU brick grid adds occlusion and bounced light later. A level of 256×64×256 m needs about 33 MB of brick numbers and 32 MB of voxel bits for 500,000 mixed bricks (estimate). Teardown itself has [no bounced light](https://80.lv/articles/teardown-developer-breaks-down-multiplayer-and-voxel-destruction-tech), so this is where the demo can look better.
- **Smooth ground.** The density plane says how full a voxel is. Surface nets turn it into a mesh. Materials choose the style: concrete stays sharp, soil is smooth. Collision with smooth ground uses the triangles of the touched cells, computed from the same integers.

### State: undo, save, replay, network

The engine now copies its whole state for a transaction, and the multiplayer plan copies it every tick. The prototype copied 80 MB in 1.2 ms, so 440 MB would take about 7 ms per copy (estimate), and eight ticks of rollback would hold 3.5 GB. Bricks need another way.

- **Undo and rollback.** `mark()` returns a journal position; `rewind(mark)` puts the old brick numbers back in reverse order. A brick is freed when no mark and no unfinished frame can reach it. `capture_state` stores the mark, not the voxels. A 4 m explosion writes about 630 bricks, 320 KB.
- **Hash.** Each brick hash covers position and content. The world's hash is their wrapping sum plus the hash of the recipe, so it is updated and never recomputed. Hashing 627 bricks took 0.05 ms with a simple mixing function (prototype); BLAKE3 will cost more.
- **Save.** The recipe, plus changed chunks compressed with `lz4`. Don't save the command log: replaying it takes longer the longer one plays. Teardown reached 15–20 % with run-length coding (author), which makes 100 such explosions about 5–6 MB (estimate).
- **Worlds of gigabytes.** Only chunks that differ from the recipe are state. An untouched chunk is a cache: it can be dropped and built again when an edit, a body or the camera needs it. This works only if the recipe gives the same bits everywhere, so today's 32-bit noise must be rounded to integers once, in one place.
- **Replay.** Nothing new: the accepted calls and rules already produce the edits.
- **Network.** With inputs only on the wire, destruction costs no bandwidth. A late player gets the save. Teardown sends commands and has to [switch off joining](https://80.lv/articles/teardown-developer-breaks-down-multiplayer-and-voxel-destruction-tech) after too many changes; sending changed chunks avoids that.

### How an agent builds with it

- **A recipe** is a list of steps as data: primitives added, subtracted and painted; named modules with parameters ("window", "storey") and repetition; height fields; distance functions limited to integer or exactly rounded arithmetic.
- **`voxel.from_mesh`** turns an imported closed mesh into voxels. Bananza's makers report 2,000 decorative objects processed 98 % automatically (attendee report).
- **Materials** are rows of data: density, hardness, three strengths, fracture size, how it burns, look, sound and dust.
- **Looking without eyes.** `voxel.slice` prints a layer as text, `voxel.describe` counts material and parts, `voxel.raycast` answers what is where, and `voxel.explode` with `dry_run` tells what would fall.

### Water, sand, fire, smoke

- **Sand, water and fire that matter to the game** are rules on the same grid, like [Noita](https://80.lv/articles/noita-a-game-based-on-falling-sand-simulation/) in three dimensions: read the old state, write the new one, visit active bricks in order, keep amounts as whole numbers. Limit: 4,096 active bricks (2 M cells). Expect 2–4 ms per pass on one core (estimate), so run every second tick.
- **Large waves** don't come out of such rules. Treat lakes as flat surfaces with a level that rules can change.
- **Smoke and flames that are only seen** belong on the GPU once it has compute, with coarse grids shaped by the brick grid. They may differ between machines. A full fluid solver is out of reach as simulation state: 29 M particles on a sparse 512×256×512 grid took [1.8 s per frame](https://people.csail.mit.edu/kuiwu/gvdb_sim.html) (authors, 2018, Quadro GP100).

### Limits

| Constant | Value |
| --- | --- |
| `MAX_VOXEL_WORLD_CHUNKS` | 8,192,000 (1,024×256×1,024 m at 10 cm; 33 MB of chunk numbers) |
| `MAX_VOXEL_BRICKS` | 1,048,576 stored bricks (512 MB, twice that with density) |
| `MAX_VOXEL_PIECE_SIDE` | 512 voxels; larger loose parts are cut along their weakest bonds |
| `MAX_VOXEL_EDIT_BRICKS` | 8,192 per call (a sphere of about 9 m radius) |
| `MAX_VOXEL_VOLUMES` | 4,096 |
| `MAX_VOXEL_JOURNAL_BYTES` | 256 MB; a transaction that needs more is refused |

### Budget for one large explosion

Radius 4 m, 10 cm voxels, inside a building; the sphere contains 268,000 voxels.

| | Prototype | Budget in the engine |
| --- | --- | --- |
| Voxels removed | 72,000 in the facade, 184,000 in the ground | up to 268,000 |
| Bricks rewritten | 627 | 1,000 |
| CPU, simulation: edit, journal, hash | 0.4 ms | 1 ms |
| CPU, simulation: loose parts | 0.8 + 2.5 ms | 3 ms |
| CPU, simulation: fracture and new bodies | not built | 3 ms |
| CPU, simulation: load | 0.03 ms per pass | 1 ms per tick, for some ticks |
| CPU, other threads: 33 chunk meshes | 7.7 ms with a simple mesher | 2 ms with bit masks |
| GPU: upload | 5,400 faces (43 KB) and 40 KB of masks | 0.5 ms (estimate) |
| GPU: occlusion and bounced light per frame | not built | 6 ms at 1920×1080, to be measured |
| Pieces | not built | 64 bodies and up to 2,000 drawn-only fragments |

The simulation part, 8 ms, fits a 16.7 ms tick next to today's physics only if nothing else is heavy. For comparison, `STATUS.md` gives 5.2 ms for 1,000 boxes at first contact. Two explosions in one tick are spread over two ticks, in the order of their calls.

### Tests that need no person

1. Golden hashes of 200 mixed edits on macOS arm64, Linux arm64 and Linux x86-64, in `check_determinism.py`.
2. Random edits: loose parts from the fast method equal those of a plain flood fill; the running hash equals a fresh one; `rewind` restores every byte.
3. Mass, centre and inertia of a voxel box equal the formula. A cut box's parts add up to the whole.
4. The area of all mesh faces equals the count of filled–empty voxel pairs. The GPU picture agrees with the software picture within the present tolerance.
5. A box slid over a flat voxel floor keeps its height and never turns. A sealed room stays sealed.
6. A tower without its lowest storey falls. The same tower whole stands for 10,000 ticks. Removing one of four pillars has the stored result.
7. A refused edit (too large, bad material) changes no hash.
8. An explosion, undone and repeated 1,000 times, leaves memory and hash unchanged.

## 4. Build order

| Step | Size | Needs | Checked by |
| --- | --- | --- | --- |
| 1. `cabal_voxel`: bricks, edits, journal, hash, limits | M | – | tests 1, 2, 7, 8 |
| 2. Methods, recipes, save file, `voxel.slice`, voxel hash in recordings | M | 1 | save, load, same hash |
| 3. Chunk meshes in the software and Metal renderers, material per face | M | 1; rendering topic for buffers and the window | test 4 |
| 4. Physics against the voxel level: sphere, box, capsule, ray | M | 1; physics topic for the broad phase | test 5 |
| 5. Loose parts as bodies: centre of mass, inertia, piece contacts, debris budget | L | 4 | tests 2, 3 |
| 6. Explosions with fracture, material strengths, drawn-only fragments | M | 3, 5 | budget table, golden hashes |
| 7. Load and collapse, `voxel.check` | M | 5 | test 6 |
| 8. Density plane, smooth ground, digging, navigation tiles | L | 3, 4; navigation topic | digging a tunnel opens a path |
| 9. Far meshes | M | 3 | picture with and without them |
| 10. Compute in the Metal driver, GPU brick grid, occlusion, then bounced light | L | 3; rendering topic | hits equal CPU rays |
| 11. Rollback and late joining with voxels | M | 2, 5; multiplayer topic | two peers, same hashes |
| 12. Sand, water, fire | L | 1, 3 | amounts are conserved |

Steps 1 to 7 make the first convincing scene: a building that an agent describes as data, that a player blows up, and that comes down under its own weight. Step 2.1 of the roadmap (hulls and triangle meshes) is no longer needed for destruction, but still for vehicles and imported props. Step 2.2 (terrain) should wait for step 8 instead of getting its own height-field collision, unless a game needs it sooner.

## 5. Bets

**1. Detailed skin over voxel bone** (drawn only). Each building or prop also has a fine triangle mesh. Its pixels are dropped where the voxel behind them is gone, and voxel faces appear only in the wound. Undamaged things then look like any AAA asset at 10 cm voxels.
- *For it:* the choice between "destructible" and "beautiful" goes away, and agents can generate skins from the same recipe. I found no published game that does it, so check for earlier work.
- *Could kill it:* visible gaps between skin and wound, skins on hundreds of small pieces, the cost of dropping pixels.
- *Smallest experiment:* one brick wall with a window, one hole, the software renderer; count pixels where one sees through.

**2. Light from the physics' own bricks** (drawn only). Apple's GPU and CPU share memory. Because stored bricks never change, the GPU can read them while the next tick writes new ones, without a copy.
- *For it:* no second world to keep in step, and light that is right in the frame of the explosion. NAADF shows that a large desktop card is quick enough without ray tracing hardware.
- *Could kill it:* Apple's GPUs may be slow at this kind of branching; noise may need more filtering than we can afford; Blood's memory may not be mappable for Metal.
- *Smallest experiment:* a compute shader that shoots one shadow and one occlusion ray per pixel through the prototype building at 1920×1080. Continue if it takes less than 4 ms. Stop at the first GPU hang.

**3. Multiplayer destruction with nothing but inputs** (simulation state, integers throughout). Every player computes everything; a wrong guess rewinds the journal.
- *For it:* Teardown's author gave up full determinism early and [has since reevaluated that view](https://blog.voxagon.se/2026/03/13/teardown-multiplayer.html). This engine has determinism already.
- *Could kill it:* rewinding over an explosion means computing it again: 8 ms, up to eight times. Results would have to be kept and reused when the input hash is the same.
- *Smallest experiment:* after step 5, two engines in one process, 8 ticks of delay, an explosion every second; measure the longest frame and compare hashes.

## 6. What not to do

- **Don't cut triangle meshes as the truth.** Teardown's author names degenerate triangles and floating-point trouble as what voxels avoid ([interview](https://softwareengineeringdaily.com/wp-content/uploads/2024/12/SED1772-Teardown.txt)). We would also have to prove the cuts equal on three platforms.
- **Don't use a compressed octree or DAG as the truth.** It saves memory we have (36 GB, about 0.5 GB needed) and costs simple edits, stable timing and simple collision.
- **Don't clone voxels in `capture_state`,** not even in a first version. Everything built on it would have to change.
- **Don't let the GPU decide anything in the simulation.** Its results may differ between machines, and reading them back makes the tick wait.
- **Don't depend on hardware ray tracing.** It hung this Mac five times. It isn't free on Apple hardware either: one ray per pixel in Sponza took 12.66 ms in the median on an M3 ([independent](https://nelari.us/post/metal-raytracing-performance/), 2024, resolution given only as "fullscreen").
- **Don't make one body per voxel or per merged box.** The physics handles about 2,000 bodies.
- **Don't build on fracture in advance.** It needs work per object, and nothing smaller than the prepared pieces can break. Even [Voxel Plugin](https://voxelpluginvitedocs.pages.dev/2.0p7/knowledgebase/blueprints/runtime-edits-and-sculpting) for Unreal calls run-time sculpting experimental and has neither falling pieces nor replication, so there is nothing to copy there.
- **Don't choose 2.5 cm voxels for the whole world.** Edits in solid matter cost 64 times those at 10 cm.
- **Don't take code from projects without a fitting licence:** the fracture modes code (non-commercial), Illinois Voxel Sandbox (GPL-3.0), Distant Horizons (LGPL-3.0), Voxy (all rights reserved).

### Statements in the repository to correct

- `ARCHITECTURE.md` says a recording holds "every accepted call with the state hash after it". `recording.blood` stores a hash only after `sim.step` and `sim.expect`, and that hash covers the entity world. A voxel world would go unchecked until its hash is added.
- `ROADMAP.md` lists "Matching Nanite or Lumen" under "Not planned". The new goal needs at least dynamic occlusion and bounced light.
- `specs/multiplayer.md` copies the engine state every tick. That stops working with a voxel world of hundreds of megabytes; the journal replaces it.

## 7. Open questions

For a measurement:

1. How many brick rays per second does the M4 Max manage in plain compute? I found no published number for any Apple GPU.
2. How much slower than the C prototype is the same code in Blood, with overflow checks?
3. How many voxel pieces can fall at once? I found no published contact times. Teardown's author showed about 5 ms on an i9 with 32 threads for their new solver, scene size not stated ([80.lv](https://80.lv/articles/see-what-s-new-in-teardown-creator-s-custom-voxel-physics-engine)).
4. Does the simple load model give believable collapses, or is bending needed?
5. Do per-chunk parts keep the connectivity search under 3 ms in a level of a square kilometre?

For the owner:

1. Should the demo look like fine blocks, like natural smooth ground, or like ordinary meshes that break (bet 1)? This decides whether step 8 or bet 1 comes first.
2. How large is the demo level? Up to about 250 m, no streaming from disk is needed.
3. May part of the simulation use several threads if the results stay the same bit for bit? The rules forbid threads today. Connectivity and piece contacts would gain most.
4. Is destruction in multiplayer part of the demo?

## 8. Sources

I opened every link. Sources marked (abstract), (press) or (attendee) are weaker than primary ones. Licences are given where code could be used.

**Teardown.** [Multiplayer](https://blog.voxagon.se/2026/03/13/teardown-multiplayer.html): commands in fixed point, late joining. [Quicksave](https://blog.voxagon.se/2020/11/18/teardown-quicksave.html): voxel counts, compression. [2024 summary](https://blog.voxagon.se/2024/12/29/year-summary.html): 8³ chunks and hardware rays in the next engine. [Interview 2024](https://softwareengineeringdaily.com/wp-content/uploads/2024/12/SED1772-Teardown.txt): voxel size, connectivity, no structural load. [Interview 2026](https://80.lv/articles/teardown-developer-breaks-down-multiplayer-and-voxel-destruction-tech): no bounced light, joining limits. [New solver](https://80.lv/articles/see-what-s-new-in-teardown-creator-s-custom-voxel-physics-engine) (press). Independent frame analyses: [Montoya](https://juandiegomontoya.github.io/teardown_breakdown.html), [Wittens](https://acko.net/blog/teardown-frame-teardown/).

**Other games.** Bananza: [CEDEC 2026](https://dev.classmethod.jp/en/articles/cedec-2026-voxel/) (attendee) and [GDC 2026](https://www.4gamer.net/games/897/G089771/20260313041/) (press, Japanese): 8³ chunks, density and damage per voxel, 347 M voxels in one layer, 60 fps. The Finals: [talk](https://gdcvault.com/play/1034307) (abstract), [strain and gradual destruction](https://ixbt.games/en/news/2026/10/05/roman-smirnov-pokazal-ulucsennoe-razrusenie-okruzeniia-v-the-finals-suter-avtorov-arc-raiders-polucit-bolsoe-obnovlenie.html) (press), [climbable debris](https://idcgames.com/en/the-finals/news/the-finals-makes-buildings-bend,-swing-and-fight-back-in-its-biggest-destruction-upgrade-yet-2026-10-05-11-30-14024) (press). [Battlefield 6](https://www.ea.com/en/news/how-battlefield-6-redefined-destruction) (vendor): ruins stay. [Rainbow Six Siege](https://news.ubisoft.com/en-us/article/4GHX2yepSaKkflLjLAlpwO/the-art-of-destruction-in-rainbow-six-siege-an-interview-with-julien-lheureux) (vendor): procedural cutting by material. Red Faction: [Guerrilla](https://www.cbsnews.com/news/red-faction-guerrilla-q-a), stress and artists; [Armageddon](https://gamedeveloper.com/design/the-destructible-world-building-i-red-faction-armageddon-i-), shards and anchoring. [Noita](https://80.lv/articles/noita-a-game-based-on-falling-sand-simulation/): matter as cell rules. [Fluids on sparse bricks](https://people.csail.mit.edu/kuiwu/gvdb_sim.html): cost of a full solver.

**Voxel structures.** [NAADF](https://www.cg.tuwien.ac.at/research/publications/2026/ulschmid-2026-naadf/) and its [code](https://github.com/cg-tuwien/NAADF) (MIT): tracing, light, edits. [Aokana](https://arxiv.org/pdf/2505.02017): streaming, no edits. [Hybrid formats](https://arxiv.org/pdf/2410.14128): raw grids over shallow trees win (RTX 2060 Super); its [code](https://github.com/RArbore/illinois-voxel-sandbox) is GPL-3.0. [HashDAG paper](https://raw.githubusercontent.com/Phyronnaz/HashDAG/master/ModifyingCompressedVoxels-main.pdf) and [code](https://github.com/Phyronnaz/HashDAG) (MIT): edits, garbage collection. [SVDAG editing on the GPU](https://diglib.eg.org/handle/10.2312/pg20241310). [64-tree guide](https://dubiousconst282.github.io/2024/10/03/voxel-ray-tracing): bytes per voxel, traversal. [BrickMap](https://github.com/stijnherfst/BrickMap) (MIT): bricks loaded when a ray asks. [NanoVDB 2026](https://arxiv.org/pdf/2611.08665) and [OpenVDB](https://github.com/AcademySoftwareFoundation/openvdb) (Apache-2.0): dynamic sparse grids.

**Meshes and light.** [Binary greedy meshing](https://github.com/cgerikj/binary-greedy-meshing) (MIT): speed, face size. [fast-surface-nets](https://docs.rs/fast-surface-nets) and [repository](https://github.com/bonsairobo/fast-surface-nets-rs) (MIT or Apache-2.0): smooth meshes. [Transvoxel](https://transvoxel.org/): joining levels of detail. [Distant Horizons](https://modrinth.com/project/distanthorizons) (LGPL-3.0) and [Voxy](https://raw.githubusercontent.com/MCRcortex/voxy/dev/LICENSE.md) (all rights reserved): far terrain by simplified levels. [Lumen](https://dev.epicgames.com/documentation/en-us/unreal-engine/lumen-technical-details-in-unreal-engine) (vendor): distance fields without ray tracing hardware. [Split radiance cascades](https://arxiv.org/pdf/2607.20384): cost by stage. [Sparse voxel rasterization](https://arxiv.org/pdf/2412.04459): splatting with voxels. [Metal ray tracing times](https://nelari.us/post/metal-raytracing-performance/) (independent). [Voxel Plugin](https://voxelpluginvitedocs.pages.dev/2.0p7/knowledgebase/blueprints/runtime-edits-and-sculpting) (vendor): what it lacks.

**Fracture and physics.** [Chaos](https://dev.epicgames.com/documentation/en-us/unreal-engine/destruction-overview) (vendor): prepared pieces and strain. [Blast stress solver](https://nvidia-omniverse.github.io/PhysX/blast/docs/api/extensions/ext_stress.html), [licence](https://raw.githubusercontent.com/NVIDIA-Omniverse/PhysX/main/LICENSE.md) (BSD-3-Clause). [Fracture modes](https://arxiv.org/pdf/2111.05249): cost per impact. [Parry voxel shape](https://docs.rs/crate/parry3d/latest/source/src/shape/voxels/voxels.rs), [repository](https://github.com/dimforge/parry) (Apache-2.0): neighbour masks. [Bonten](https://milanbonten.github.io/voxel-physics): corner and edge rules. [Box3D](https://box2d.org/posts/2026/06/announcing-box3d/), [code](https://github.com/erincatto/box3d) (MIT, alpha): run-time meshes for voxel ground, deterministic on several platforms; a reference to compare with, because Blood allows native code only from a program's `main`.
