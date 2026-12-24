# Research: rendering beyond what ships today

Written on 2026-12-24 for commit `50cfacc`. The question: which new ideas could put this engine *ahead* of Unity and Unreal, and which can be tried on an M4 Max without hardware ray tracing? What already ships is in [rendering.md](rendering.md) and [voxels-and-destruction.md](voxels-and-destruction.md); this report builds on both.

Nothing was run on a GPU for this report. Every time below comes from its source, with the hardware named. "Authors" means the people who propose the idea measured it. "Estimate" and "my calculation" are mine. Numbers in brackets point to section 8.

## 1. Recommendation

1. Build the renderer of `rendering.md` first; I found nothing that should replace its base of clusters, visibility buffer and one world grid.
2. Then go further where this engine starts from a better place: agents already drive it, the GPU can read the simulation's own bricks where they lie, and the engine knows exactly what changed in each tick.
3. **First, build the judge:** a tool that takes a rewritten shader, material or detail level and decides from pictures and GPU times whether it is really faster and still looks the same.
4. **Second, try light without a memory:** a cache of bounced light that is rebuilt from nothing in every frame, so that light is right in the first frame after a wall breaks.
5. **Third, try opaque points** as a second kind of cluster for leaves, rubble and dust, drawn into the same visibility buffer and lit by the same light.
6. Take three cheap things without a bet: a change list that steers rays, better noise, and one random texture read instead of many.
7. Leave neural textures, neural materials and neural light caches until the engine runs on an M5 or later, because the M4 Max lacks the hardware they need.
8. Don't build on generated pictures (DLSS 5, world models); they are slow, tied to one vendor or have no reliable game state.
9. All three bets only draw, never touch simulation state, and need no hardware rays.
10. Before the second bet, measure how fast a compute ray through the brick grid is on this Mac, because I found no published number and most of the light design hangs on it.

## 2. Options compared

### Light transport
| Technique | What it gives | Cost, and who measured it | Needs | Maturity | Fit |
| --- | --- | --- | --- | --- | --- |
| **Light cache rebuilt every frame** (ORCA) [1] | bounced light with no history in the cache | Xbox Series X, 1536×864, hardware rays: path tracing 14.2 → 5.0 ms; F1 25 on PS5 Pro, 1080p: 38.4 → 7.4 ms (authors) | rays, integer atomics | talk 2026, tried in four in-house path tracers, no code | **Very good**, if rays are fast enough |
| Ray budget that follows change (Call of Duty) [2] | same ray count every frame, more rays where the picture changed | no times given | indirect dispatch | in a shipping game series | **Very good** |
| Radiance cascades in 3D [3][4] | bounced light without noise | RTX 3080 Laptop: Sponza 8.6 ms, San Miguel 11.5 ms, without G-buffer and shadow rays, resolution not stated (authors) | rays, sparse probe table | preprint; a phone game describes a relative of it, without numbers | Medium: leaks, blurs, no sharp reflections |
| Brick tracing in compute (NAADF) [5] | rays without ray-tracing hardware | RTX 3090 Ti: 7.0 billion first rays and 2.1 billion bounce rays per second in San Miguel; whole frame 13.5 ms (authors) | compute only | paper with MIT code | **Very good**; the grid both other reports plan |
| ReSTIR for paths and volumes [6][7] | better samples by sharing them between pixels and frames | "2 to 3 times faster" than before (NVIDIA; I read only the abstract) | rays, history | papers; direct-light form ships | Medium: most of its gain is reuse, which breaks when the world does |
| Neural radiance cache [8] | a small network learns the light while the game runs | about 2.6 ms at 1080p for training and queries on an RTX 3090, on top of the paths (NVIDIA) | fast matrix hardware, path tracer | paper 2021 | Poor on M4 |
| Spherical Gaussians for lamps and gloss [9] | less noise on glossy surfaces with many lamps | RX 7900 XTX, 3840×2160: 23–34 ms against 16–23 ms for a plain light tree (AMD) | light tree, rays | paper with AMD's own tests | Later, for reflections only |
| Surfels (light stored on surface discs) [4] | light that sticks to surfaces | no numbers in the abstract I could read | discs computed at import | shipped in a phone game | Poor: precomputed discs vanish with the wall |

### Other representations
| Technique | What it gives | Cost, and who measured it | Needs | Maturity | Fit |
| --- | --- | --- | --- | --- | --- |
| **Opaque random points** (Gaussian Point Splatting) [10] | soft, dense detail without sorting; writes depth like a triangle | RTX 4070 Ti SUPER, 1920×1080: 38 million points 10.2 ms, 168 million 29.1 ms (authors) | 64-bit atomics; the M4 has them [11] | paper, SIGGRAPH 2026 | **Good** for leaves, rubble, dust |
| Splats with one random sample (SteadySplats) [12] | the same idea with less flicker | RTX 5090 (authors) | history | preprint, October 2026 | Watch: its filter could calm our points |
| Splats turned into meshes [13][14] | captured places as ordinary opaque triangles | MacBook M4, 1080p: 190 frames per second, 100 MB (authors) | 48 minutes of training per scene | papers with viewers | Good as an *import* format |
| Splats with real light [15][16] | captured objects that take and give light | RTX 3090, 1920×1088, above 40 frames per second for five models, 1.5 million splats (authors) | rays, extra captured data | preprint | Poor: breaks when the capture isn't clean |
| Distance formulas with pruning [17] | objects described as programs, drawn or voxelised | up to 629 times faster than testing the whole formula, 6,023 parts (authors) | compute | paper with code, licence not checked | Good as a *source* for bricks, not for drawing |

### Neural rendering
| Technique | What it gives | Cost, and who measured it | Needs | Maturity | Fit |
| --- | --- | --- | --- | --- | --- |
| Neural texture compression [18][19] | textures several times smaller | +0.5 to 0.7 ms at 1440p on an RTX 5070 (independent test [19]) | NVIDIA's licence; no Metal version | SDK | Poor: 36 GB of memory isn't our shortage |
| Neural materials [20] | layered materials at a fixed price | RTX 4090, 1080p: 3.3–7.7 ms against 14.3 ms for the layered original (NVIDIA) | training per material | paper | Later |
| Small networks in Metal 4 [21][22] | a network inside a shader | Apple's sample gives no times | tensor operations; the neural accelerators start with M5 and A19 Pro [22] | system API | Later; keep the door open |
| Picture finished by a generative model (DLSS 5) [23][24] | photographic look | 40 to 60 % fewer frames per second on RTX 50 (Digital Foundry, reported in [23]) | RTX 50 | shipped in NBA 2K27 | None |
| World models [25][26] | a game "dreamed" by a network | 480p at 14–15 frames per second on an RTX 4090 [25]; 720p at 40 on eight GPUs plus one [26] (authors) | large GPUs | research | None: no state to test, save or break |

### Less work, the GPU on its own, and agents
| Technique | What it gives | Cost, and who measured it | Needs | Maturity | Fit |
| --- | --- | --- | --- | --- | --- |
| **Judge for rewritten shaders** (renderopt) [27] | faster shaders with a tested limit on the visible error | 1.12 to 2.28 times faster; Shadertoy, MaterialX and Godot shaders (authors; hardware not named) | many test pictures | web page, paper announced | **Very good**: an agent already sits at the controls |
| One random texture read [28] | one read instead of 8 or more | RTX 4090, 4K, compressed set of 9 channels: 1.66 → 0.57 ms (authors, partly NVIDIA) | a temporal filter | paper | **Good**, cheapest gain here |
| Noise made for the filter (FAST) [29] | less visible noise for the same rays | a lookup in a small texture | – | BSD 3-clause code | **Good** |
| Shading in texture space [30] | shade once, reuse in later frames | atlas below 1.5 ms for most scenes, but shading 45–134 ms in the paper's tests (authors) | texture atlas per frame | paper | Poor: new surfaces appear with every break |
| Work graphs [31] | the GPU creates its own work | no Metal version; Direct3D 12 only | Direct3D 12 | shipped API | None on Macs. Metal can fill command lists on the GPU [32], which is enough for the planned culling |
| Data shared without a copy [33][34] | the GPU reads the simulation's blocks where they are | saves the upload; no published game case found | page-aligned memory | system API | **Very good**: our blocks never change once written |
| Automatic detail levels at scale [35] | content made by anybody still runs | up to 98 % fewer triangles and 74 % fewer draw calls (Roblox, own baseline) | service | in production | Good model: benefit per byte decides |
| Agents that write materials or simplify meshes [36][37] | content as programs | about 29 % valid programs from one small general model without special training [36] | checking tools | papers | Good, once the judge exists |
| Differentiable rendering [38] | fits materials to a photo | offline; minutes to hours (estimate) | Mitsuba 3 (BSD style) | tool | Good outside the engine |

### What the authors leave out
| Idea | Left out or admitted | Repeated by others? | Moving objects, breaking world |
| --- | --- | --- | --- |
| Rebuilt cache [1] | All times use hardware rays and count only the path tracing. Sharp reflections need up to four times the paths; the voxel shape can show through | Several teams inside one company; nobody outside | Best of all: nothing old to throw away. The noise filter after it still has a history |
| Ray budget [2] | No milliseconds. The speaker says earlier ray-traced shadows weren't always better than shadow maps | Ideas from Quake II RTX and others | Made for it: finds change with extra rays |
| 3D cascades [3] | Resolution; moving objects are "future work" | One M4 Max renderer uses a screen-space relative [39] | Untested |
| NAADF [5] | Copying changes from CPU to GPU limits large edits | No | Edits and moving bodies work; light lags behind |
| Neural cache [8] | Misses contact shadows, shows faint stripes | I found no game | Adapts in about 8 frames, so an explosion lags |
| Random points [10] | No light, no shadows; still noisy at one sample; ghosts if averaged while moving | Not yet | Points can move freely; the paper's scenes are static |
| Splats as meshes [13] | Light is baked into the colours | No | Triangles can be cut, but the wound has no inside |
| Pruned formulas [17] | Compared with a slow baseline, not with triangles | No | Animation works; every edit makes the formula longer |
| Shader rewriting [27][40] | Some gains are cheats a person would also find: one 1.66 times gain came with a clear error (0.107 FLIP) from taking half the samples. In [40] models gained 19 to 24 %, a person 39 to 48 %, and wrong code had to be caught | Older genetic search found the same trade-off in 2011 [41] | Test pictures must include broken states |
| One texture read [28] | Relies on the temporal filter to hide noise | – | New surfaces are noisy for some frames |

### How this fits the renderer report
- **Its bet 1, software rasterization: more reason for doubt.** On a plain MacBook M4, ordinary hardware drew captured scenes of about 3 million vertices at 1080p in 5.3 ms, and 7 million in 6.3 ms, unlit (authors [13], my conversion from frames per second). More than twice the vertices cost a fifth more time, so vertex count doesn't look like the bottleneck at this size. That is a hint and no test of its bet. Compute drawing looks more useful for *points* (my judgement).
- **Its bet 2, one grid for all rays: possible, not proven.** One developer had a compute tracer for *triangles* on an M4 Max. Whole city frames by day with radiance cascades took 5.0 to 7.7 ms at 640×400, upscaled to 1920×1200 [39]. Our 1707×960 has 6.4 times as many pixels, so compute rays are usable but not cheap. Bricks need simpler tests than triangles, but I found no measurement on Apple hardware.
- **Its bet 3, hardware rays: this is what we give up.** In the same renderer the same frames took 2.8 to 3.8 ms with hardware rays, and a still forest 3.1 instead of 10.0 ms [39]. The developer removed the compute tracer in October 2026. So hardware rays made whole frames about two to three times faster there, and the test with the owner present is worth doing.
- **Its open question 1, shadow maps under destruction:** still unanswered. Call of Duty's speaker supports shadow maps as the base, because quarter-resolution ray shadows weren't always better [2]. The change list below says exactly which regions to redraw.
- **Its open question 2, visibility buffer or deferred shading on the M4:** I found no evidence either way. Its step 5 has to decide.
- **Its open question 3, speed of a brick ray on the M4:** no published number. Bet 2 below states how fast it must be.
- **Beyond it:** its pass 6 keeps a small light cache per brick. I propose to try a cache without history first, because the cache then has no lag to fix.

### Ranking by expected gain against risk
| Rank | Idea | Gain | Risk | Verdict |
| --- | --- | --- | --- | --- |
| 1 | Judge for rewritten drawing code | high, grows with every shader | low | bet 1 |
| 2 | Change list, better noise, one texture read | medium | low | build, no bet needed |
| 3 | Light cache rebuilt every frame on the simulation's bricks | very high | medium to high: ray speed | bet 2 |
| 4 | Opaque points as clusters | medium to high for plants and rubble | medium: noise, joining with hardware depth | bet 3 |
| 5 | Objects as distance formulas, turned into bricks | medium | medium: must give equal bits | after the voxel store |
| 6 | Captured places imported as meshes | medium | low, but baked light | optional importer |
| 7 | Small neural materials or light | unknown on Apple hardware | high on M4 | wait for M5 |
| 8 | Texture-space shading, world models, generated finish | – | – | no |

## 3. Design for this engine

### The change list
Call of Duty traces extra rays to find out where light changed [2]. This engine knows, because every change passes through a call, a rule or the solver.

- **Data.** Per tick: a list of boxes with a kind (brick edit, moved body, lamp, material, sky). It is derived from the undo journal and the moved entities, so it is no new state.
- **Limit.** `MAX_CHANGE_REGIONS` = 1,024. When it is full, neighbours are merged; at worst one box covers everything, which is slow but correct.
- **Users.** Shadow regions to redraw, pixels whose history is thrown away, and where extra rays go.
- **Gap.** A lamp changes surfaces far from its own box. So the coarsest light cells of this frame are compared with those of the last frame. The old values only *detect* change and never light anything.

### Light cache without history
Follows ORCA [1], with two changes that our grid allows.

| Part | Choice | Reason |
| --- | --- | --- |
| Key | cell position, one of 5 sizes (10 cm to 1.6 m), one of 6 faces | cells line up with voxels; the two sides of a thin wall face different ways, so they never share a cell. Large cells can still mix two rooms. ORCA uses 256 directions, which keeps gloss better but fills more cells |
| Value | three 32-bit sums (16.16 fixed point) and a count | integer sums don't depend on the order of threads |
| Table | 524,288 entries of 24 bytes = 12.6 MB, cleared each frame | 102,000 paths fill at most a fifth of it at the finest size (estimate) |
| Check | second hash in every entry, at most 8 steps of search | a full search counts as a miss and is reported in the picture's result |

Passes, replacing the bounced-light and reflection passes 6 and 7 of `rendering.md` (2.2 + 0.6 = 2.8 ms):
1. From one pixel in 16, trace a short path of two bounces with a sun or lamp ray at each, and add the light found at the first hit to the table.
2. Fill the coarser sizes from the finer ones.
3. From one pixel in four (more where the change list says so), trace one ray and read the table at its hit, small cells first. The total number of rays is fixed, so a frame with much change gets fewer rays per pixel, as in Call of Duty.
4. Filter with the normal and depth of each pixel. History is dropped in changed regions.

### Bricks shared without a copy
- **How.** Metal can wrap existing memory as a buffer if its address and length are multiples of a page [33]. On Apple silicon both processors then read the same bytes [34].
- **Why it suits us.** Apple warns that the CPU mustn't write what the GPU is reading, and advises several copies of the data [42]. Bricks are never changed after they are written; an edit makes a new brick. So only the small table of brick numbers needs a copy per frame on its way. On a PC with a separate graphics card, every change must first cross a bus.
- **Rule.** A brick used by a frame in flight isn't reused until that frame is done. The driver tells the store the number of the last finished frame. This may delay the reuse of *memory*, never a result.
- **Same idea elsewhere.** `core-performance.md` proposes entity pages that are copied only when they change. The GPU could read positions from them too, if their layout suits a shader.
- **Doubt.** One developer found that the GPU lost 0.35 ms reading 16,384 fresh light records from shared memory on an M1 Max, and nothing measurable on an M4 Max [39].

### The judge
The agent that drives the engine is already a language model, so the engine doesn't need to call one. It supplies the honest measurement, as a program `cabal tune`, because only a program may use the GPU.

- **Input:** the original, the candidate, a limit for the visible error (FLIP, BSD 3-clause [47]), and the ranges to test: camera, time, lamps, material values, broken and whole states.
- **Decision:** pictures are drawn at random points in those ranges until a statistical test is sure enough either way, as in renderopt [27]. Bad candidates fail after tens of pictures. A good one needs 916 at their fixed 99 % setting.
- **Honesty:** the test points stay secret from the agent, and every tenth accepted result is checked against the CPU path tracer. Time is measured by alternating old and new, because the GPU's clock changes.
- **Output:** a receipt as data: source hash, seed, number of pictures, error, times, GPU and system version. A refused candidate changes nothing.
- **Safety:** candidates may only contain loops with a fixed upper limit. They run on a tiny scene first, and the run stops at the first GPU error.
- **Limits:** `MAX_TUNE_CANDIDATES` = 1,000 per run, `MAX_TUNE_PICTURES` = 2,000 per candidate.
- **Order:** shaders first, then materials, then detail levels. Search programs such as ShinkaEvolve and OpenEvolve (both Apache 2.0 [43][44]) can sit on top but aren't needed.

### Point clusters
- **Data.** 128 points of 16 bytes: position in the cluster, normal, material, size. The visibility buffer keeps its layout of 25 bits cluster and 7 bits "triangle", which then means "point".
- **Detail.** The number of points drawn follows the size on screen, so detail fades and doesn't jump.
- **Drawing.** After the hardware pass, a compute kernel writes depth and id with one 64-bit atomic operation. Its depth must be merged with the hardware's depth picture; that cost is unknown.
- **Light.** Points go through the same material pass, light cache and lamps as triangles. In shadow maps they are drawn as points too. In the ray grid a tree is a set of partly filled bricks.
- **Source.** Generated plants and debris recipes, never a capture.

### Where it plugs in
| Piece | Place |
| --- | --- |
| Change list | `cabal_runtime` (filled after the tick), passed on by `render_extract.blood` |
| Light cache, point pass | `cabal_metal`, as passes of the render graph (step 3 of `rendering.md`) |
| Point clusters | built in `cabal_render` beside the triangle clusters |
| Judge | new package `cabal_tune` above `cabal_render`, command in `apps/cabal_cli` |
| Shared bricks | the brick store aligns its memory; the driver only wraps it |

### Determinism
| Piece | Simulation state? | How it stays deterministic |
| --- | --- | --- |
| Change list | no, derived | same recording gives the same list; tested by its hash |
| Light cache, points, noise, random reads | no | drawn only, may differ between machines; nothing is read back |
| Shared bricks | read only | the GPU has no write access; state hashes with and without drawing must match |
| Judge | no | results are committed as files; collision never uses a tuned mesh |
| Distance formulas as a source for bricks | **yes** | evaluated on the CPU with the same arithmetic everywhere; pruning may skip work but must give equal bricks |

### Tests without a person looking
1. **First frame.** Remove a wall. In the first frame, compare the mean brightness of every 16×16 tile with the path tracer's before and after pictures.
2. **Closed room.** A sealed room with a lamp outside stays black, with walls of one voxel.
3. **Same table twice.** The same frame drawn twice gives the same sums per cell.
4. **Change list.** Every pixel that differs between two ticks lies in a listed region or in a light cell marked as changed.
5. **Points against triangles.** The same plant as points and as triangles: mean brightness within 2 %, and less flicker along a slow camera path.
6. **Judge.** Feed it known cases: an identical shader, one with a hidden error in 2 % of the views, and a slower one. It must accept, refuse and refuse.

## 4. Build order

R means a step of `rendering.md`, V a step of `voxels-and-destruction.md`. Every step can be switched off again.

| Step | Size | Needs | Checked by |
| --- | --- | --- | --- |
| F1. Judge for shaders, with today's Metal driver | M | R1 (FLIP, times per pass, path tracer) | test 6 |
| F2. Change list | S | R3; V's edit journal for bricks | test 4 |
| F3. Noise textures; one random texture read, on voxels also one of the three projections | S | R4 (temporal filter), R7 | judge: faster, error within its limit |
| F4. Ray speed kernel, the shared experiment of all reports | S | R2; a generated grid | hits equal the CPU's; time per million rays |
| F5. Bricks shared without a copy | M | R3, V10 | same hash with and without; upload time gone |
| F6. Light cache without history | L | F4 fast enough, R8, V10 | tests 1 to 3. Takes the place of the cache in R10 |
| F7. Rays steered by the change list | S | F2, F6 | same time per frame, less error after a break |
| F8. Point clusters | M | R5, R6 | test 5 |
| F9. Judge for materials and detail levels | M | F1, R6, R7 | held-out views stay within the limit |
| F10. Objects as distance formulas, turned into bricks | M | V's store and recipes | equal bricks on all three systems |

F1 can start as soon as R1 exists. F4 should come early, because R10, V10 and F6 all depend on its answer.

## 5. Bets

All thresholds here are my own choices. Every GPU run starts with a tiny scene and stops at the first GPU error. No experiment uses hardware rays.

**1. The engine as a judge of its own code.**
- *For it:* renderopt shows gains of 1.12 to 2.28 times with a tested error limit [27]. We already have undo, scenes as data and an agent. I found no engine that offers this built in.
- *Could kill it:* well-written shaders may leave little to gain. The gains may only be fewer samples. A gain on the M4 may be a loss on another GPU.
- *One-day experiment:* ten pieces of drawing code: today's shadow filter, bloom and finish, and seven materials written by an agent. Thirty rewrites each, tested in a small separate program. At about 10 ms per pair of pictures, a candidate that passes needs 9 seconds, so the pictures take below an hour (estimate); the rest is writing time. As a control, also simply halve the samples of each shader.
- *Deciding number:* the **median speed-up on unseen views, with FLIP at most 0.02, must be at least 1.3 times** and clearly above the control. Below 1.15, keep the judge as a test tool and drop the search. Between the two, use it only for materials.

**2. Light without a memory.**
- *For it:* caches that keep history need many frames to fill [1]. A world that breaks in every fight is their worst case and this engine's main promise. The cache reads the simulation's own bricks, so no second world has to follow.
- *Could kill it:* ray speed. With one ray for every fourth pixel I count 0.8 million rays per frame, and 2.0 million with one per pixel. If 0.8 ms goes to the table and the filter, 2 ms remain for rays: 0.4 or 1.0 billion rays per second. NAADF reached 2.1 billion bounce rays on an RTX 3090 Ti [5], so the M4 Max needs a fifth or half of that (my calculation). Full ORCA scaled to our pixels would take 6.2 ms even on the Xbox's hardware rays, so only the reduced version can fit. Too few rays may also leave noise that the filter can't hide.
- *One-day experiment:* a generated building of 256×64×256 m with a lamp-lit room, in a separate program. First the ray speed alone. Then the four passes at 1707×960. Remove a wall and compare frame 1 with a CPU path tracer (R1, or a minimal one in the same program). Repeat with the same cache kept over 16 frames, which changes one line.
- *Deciding number:* **at most 2.8 ms for all four passes, with at least 90 % of the brightness change visible in frame 1.** If the time is between 2.8 and 5 ms, trace at half the density or keep the design for hardware rays. Above 5 ms, or if the version with history looks as good after two frames, drop it and use the renderer report's cache.

**3. Opaque points as clusters.**
- *For it:* leaves, rubble and dust are where triangles smaller than a pixel flicker. Points need no sorting, write normal depth and take normal light. The M4 has the full set of 64-bit atomics [11].
- *Could kill it:* noise in motion, and the cost of joining two kinds of depth. A warning from the same M4 Max renderer: far plants as voxels made its hardware-ray frames slower, not faster [39]. That was ray tracing, not drawing, but it shows that a second representation has its own price.
- *One-day experiment:* one generated tree as triangles and as points, placed 1,000 times with wind, camera moving slowly, sun only. Draw about 2 million visible points at 1707×960. The reference is the triangle version with 64 samples per pixel. At the paper's rate, 2 million points would take 0.5 ms on its RTX 4070 Ti SUPER (my calculation).
- *Deciding number:* **at most 1 ms including the merge of depth, with a lower FLIP error against the reference than the triangles have at one sample**, averaged over the moving sequence. If it is slower or flickers more, keep triangles and use points only for dust.

## 6. What not to do

- **Don't let a generative model finish the picture.** It costs 40 to 60 % of the frame rate on the newest NVIDIA cards [23], runs nowhere else, and a test can't say whether the result is right.
- **Don't build on world models.** There is no state to hash, save, undo or break.
- **Don't copy code from NVIDIA's SHaRC or neural texture SDK.** Both come under NVIDIA's own licence [18][45], which doesn't fit an MIT engine. The Metal renderer in [39] names no licence, so only its measurements are useful.
- **Don't make captured splats a main representation.** Their light is baked in, they have no inside, and agents can't describe them as data.
- **Don't wait for work graphs.** I found no Metal version [31]; commands filled in by the GPU [32] are enough.
- **Don't move shading into texture space.** Every break creates surfaces without a place in the atlas. The author of ORCA left this path after trying it: single texels claimed blocks of 8×8 and shading rose up to 64 times [1].
- **Don't put a neural network in the frame on the M4 Max.** Its GPU has no neural accelerators [22], and one developer's network gained at most 14 % from 16-bit numbers on Apple GPUs without them [39]. Look again with an M5.
- **Don't run Mitsuba's Metal version on this Mac.** It uses hardware ray tracing [38], which locked up the GPU here. The CPU versions do the same work.
- **Don't let an agent accept its own shader.** Models give up correctness for speed [40]; the judge decides.

### Statements in the repository to correct
- `docs/specs/gpu-renderer.md`, table of checks: the target names 1,000 objects with 96,000 triangles, the result names 1.1 million triangles. `rendering.md` lists the other corrections; I checked "up to 16 lights" (the code allows 32) and agree.

## 7. Open questions

**Only a measurement can answer:**
1. How many rays per second does the M4 Max trace through the brick grid in compute? (F4)
2. Can memory from Blood be aligned to pages and wrapped by Metal without a copy? (F5)
3. What does it cost on Apple's GPU to merge depth written by compute with depth from hardware? (F8)
4. How much of a shader's gain on the M4 remains on other GPUs? (F1, later on Linux)
5. How long does Unreal's light really lag after a wall breaks? I have no measurement, so "ahead of Unreal" is an aim here and not a finding.

**Only the owner can answer:**
1. May agents' rewritten shaders be committed on the judge's word, or must a person look at the first ones?
2. What may a tuning run cost in model calls?
3. Is an M5 planned? It decides when neural methods are worth a second look.

**Not verified:** times for ReSTIR PT Enhanced (abstract only), volumetric ReSTIR (project page only) and the phone game's light (abstract only); milliseconds and GPU of the pruning paper; hardware, code and licence of renderopt. The programme of HPG 2026 [46] lists a paper on tracing massive moving foliage that I couldn't open. Source [39] is one developer whose numbers nobody has repeated. Not covered: Unity's plans (I didn't find a primary source), and shading steered by eye tracking. Micro-voxels are in the voxel report.

## 8. Sources

1. [ORCA, EA SEED, SIGGRAPH 2026](https://advances.realtimerendering.com/s2026/content/ORCA%20Siggraph%20r3.4_%20Advances.pptx): cache rebuilt every frame, times, limits, texture-space experience
2. [Variable rate ray tracing in Call of Duty, SIGGRAPH 2026](https://advances.realtimerendering.com/s2026/content/SIGGRAPH2026%20-%20Micha%C5%82%20Olejnik%20-%20Variable%20Rate%20Ray%20Tracing%20in%20COD%20MW4.pdf): fixed ray budget, change detection, shadow maps against rays
3. [Split Radiance Cascades, 2026](https://arxiv.org/pdf/2607.20384): 3D cascades with a sparse table, times, limits
4. [Love and Deepspace, GDC 2026](https://gdcvault.com/play/1035619/The-Evolution-of-Real-Time): surfels and 3D cascades on phones, abstract only
5. [NAADF, 2026](https://www.cg.tuwien.ac.at/research/publications/2026/ulschmid-2026-naadf/ulschmid-2026-naadf-paper.pdf): brick tracing in compute, ray rates, limits
6. [ReSTIR PT Enhanced, NVIDIA 2026](https://research.nvidia.com/labs/rtr/publication/lin2026restirptenhanced/): the claimed speed-up
7. [Volumetric ReSTIR](https://graphics.cs.utah.edu/research/projects/volumetric-restir/): the method for smoke and fog
8. [Neural radiance caching, NVIDIA 2021](https://arxiv.org/pdf/2106.12372): times, adaptation, limits
9. [Spherical Gaussian light tree, AMD 2024](https://gpuopen.com/download/publications/Hierarchical_Light_Sampling_with_Accurate_Spherical_Gaussian_Lighting.pdf): times at 4K
10. [Gaussian Point Splatting, SIGGRAPH 2026](https://repository.tudelft.nl/file/File_a8053cca-24fa-408f-89db-f375c0cbe288): opaque points, atomics, times, limits
11. [Metal feature set tables, Apple](https://developer.apple.com/metal/Metal-Feature-Set-Tables.pdf): M4 is Apple9; 64-bit atomics
12. [SteadySplats, 2026](https://arxiv.org/pdf/2610.05576): less flicker at one sample per pixel
13. [MeshSplatting, 2025](https://arxiv.org/pdf/2512.06818): opaque meshes from photos, times on a MacBook M4
14. [Triangle Splatting+, 2025](https://arxiv.org/pdf/2509.25122): the same goal, about 400 frames per second in HD on a MacBook M4
15. [Global illumination for dynamic Gaussian scenes, 2026](https://arxiv.org/pdf/2503.17897): splats and meshes that light each other, limits
16. [Lighting of splats, NVIDIA sample](https://nvpro-samples.github.io/vk_gaussian_splatting/deep-dives/lighting_and_shadows/): why light on splats is costly and approximate
17. [Lipschitz pruning, 2025](https://wbrbr.org/publications/LipschitzPruning/): large distance formulas in real time
18. [RTX Neural Texture Compression](https://raw.githubusercontent.com/NVIDIA-RTX/RTXNTC/main/README.md): requirements and licence
19. [Test of neural texture compression, Tom's Hardware](https://www.tomshardware.com/pc-components/gpus/benchmarking-nvidias-rtx-neural-texture-compression-tech-that-can-reduce-vram-usage-by-over-80-percent): independent times
20. [Neural appearance models, NVIDIA](https://research.nvidia.com/labs/rtr/neural_appearance_models/assets/nvidia_neural_materials_author_paper.pdf): neural materials, times
21. [Training a network for irradiance, Apple sample](https://developer.apple.com/documentation/metal/training-a-neural-network-to-render-irradiance-in-real-time.md): small networks in Metal 4
22. [WWDC 2026, session 359](https://developer.apple.com/videos/play/wwdc2026/359/): neural accelerators came with M5 and A19 Pro
23. [DLSS 5, IEEE Spectrum](https://spectrum.ieee.org/neural-rendering-nvidia-dlss-5): what it does and what it costs
24. [DLSS 5 update, Tom's Hardware](https://www.tomshardware.com/pc-components/gpus/nvidia-doubles-dlss-5-performance-reduces-4k-vram-usage-by-20-percent-with-latest-model-october-update-cuts-footprint-by-24-percent-to-roughly-118-million-parameters): size of the model
25. [Interactive world model, 2026](https://arxiv.org/pdf/2606.30292): speed on one RTX 4090
26. [Matrix-Game 3.0, 2026](https://arxiv.org/pdf/2604.08995): 720p on nine GPUs
27. [renderopt](https://renderopt.github.io/): tested shader rewrites by language models
28. [Stochastic texture filtering](https://arxiv.org/pdf/2305.05810): one random read, times
29. [FAST noise, EA](https://github.com/electronicarts/fastnoise): noise made for filters, BSD 3-clause
30. [FastAtlas, 2025](https://arxiv.org/pdf/2502.17712): texture-space shading, times
31. [Work graphs specification, Microsoft](https://microsoft.github.io/DirectX-Specs/d3d/WorkGraphs.html): Direct3D 12 only
32. [Encoding commands on the GPU, Apple](https://developer.apple.com/documentation/metal/encoding-indirect-command-buffers-on-the-gpu.md): Metal's nearest counterpart
33. [Buffers without a copy, Apple](https://developer.apple.com/documentation/metal/mtldevice/makebuffer(bytesnocopy:length:options:deallocator:).md): alignment rules
34. [Storage modes, Apple](https://developer.apple.com/documentation/metal/choosing-a-resource-storage-mode-for-apple-gpus.md): memory shared by both processors
35. [SLIM, Roblox, SIGGRAPH 2026](https://advances.realtimerendering.com/s2026/content/SMAK_SIG26_SLIM-Scaling_User-Generated_3D_Worlds_on_Roblox_8_Aug_2026.pdf): automatic detail levels in production
36. [VLMaterial, 2025](https://arxiv.org/pdf/2501.18623): material programs from pictures, share of valid programs
37. [RemeshingAgent, 2026](https://arxiv.org/pdf/2611.20533): an agent that simplifies meshes to a budget
38. [Mitsuba 3 release notes](https://mitsuba.readthedocs.io/en/v3.9.1/release_notes.html): differentiable renderer, Metal version uses hardware rays ([licence](https://raw.githubusercontent.com/mitsuba-renderer/mitsuba3/master/LICENSE))
39. [MetalRenderer, one developer](https://raw.githubusercontent.com/IIMrFreemanII/MetalRenderer/HEAD/README.md): compute against hardware rays on an M4 Max, shared memory, far plants
40. [Language models optimising splat kernels, 2025](https://arxiv.org/pdf/2509.25626): gains against a person, broken results
41. [Genetic shader simplification, 2011](https://squareslab.github.io/papers-repo/pdfs/sitthiamorn_siga11.pdf): the older form of the same search
42. [Synchronizing CPU and GPU work, Apple](https://developer.apple.com/documentation/metal/synchronizing-cpu-and-gpu-work.md): why data in use mustn't change
43. [ShinkaEvolve](https://raw.githubusercontent.com/SakanaAI/ShinkaEvolve/main/README.md): search with language models, Apache 2.0
44. [OpenEvolve licence](https://raw.githubusercontent.com/codelion/openevolve/main/LICENSE): Apache 2.0
45. [SHaRC licence, NVIDIA](https://raw.githubusercontent.com/NVIDIA-RTX/SHARC/main/License.md): why its code can't be used
46. [HPG 2026 programme](https://www.highperformancegraphics.org/2026/schedule/): what was presented; foliage and small networks
47. [FLIP licence](https://raw.githubusercontent.com/NVlabs/flip/main/LICENSE): BSD 3-clause, the picture metric used here
