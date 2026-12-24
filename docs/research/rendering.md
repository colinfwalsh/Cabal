# Research: the renderer

Written 23 and 24 December 2026. Numbers in brackets such as [3] point to the list of sources. Every number says who measured it: **author** (the people who wrote the code or shipped the game), **vendor** (a company about its product), **third party** (somebody else) or **my estimate**. I ran no GPU program and no engine code for this report, so every time given for this engine is an estimate until step 1 of the build order measures it.

## 1. Recommendation

1. Replace the forward renderer with a **GPU-driven visibility-buffer renderer**: the GPU decides what is visible, a first pass stores only "which triangle is in this pixel", and compute passes shade each pixel once.
2. Store every mesh as **clusters of up to 128 triangles with a hierarchy of detail levels**, built with meshoptimizer (MIT), so that the triangle count drawn follows the number of pixels and not the size of the scene.
3. Render at about **1707×960 and let MetalFX's temporal upscaler produce 1440p**, because current games on this chip don't reach 60 fps at 1440p without upscaling [12].
4. Light with a **clustered light list and randomly chosen lamps, one for every second pixel**, and shadow with cached shadow maps for the sun and the most important lamps.
5. Build bounced light, reflections and the shadows of all other lamps on **rays traced in compute through one world grid**, the same brick grid that the voxel report proposes; nothing may depend on hardware ray tracing.
6. Write the new driver on **Metal 4** only, never mixing it with Metal 3 inside a frame, and describe each frame as a real render graph, so that the same passes can later run on Vulkan.
7. Write new shaders in **Slang**, translate them with a pinned tool during development, and commit the generated Metal source, after a small trial against WGSL through naga.
8. Keep a **simple forward path** for transparency, browsers and older GPUs.
9. Build the measuring tools first: GPU time per pass, a picture-difference metric and a small CPU path tracer that shows what correct light looks like.
10. Leave software rasterization, virtual shadow map pages and hardware rays for later, because the evidence that they pay off on this Mac is weak or negative.

## 2. Options compared

"Fit" means: fits the M4 Max, generated content, destruction, and no hardware rays.

### Geometry

| Technique | What it gives | Cost | What it needs | Maturity | Fit |
| --- | --- | --- | --- | --- | --- |
| Forward, one draw per mesh (today) | Simple; Apple GPUs shade only the front surface by themselves [17] | CPU work and draw calls grow with the scene | – | Shipped in games | Keep as the simple path only |
| Forward or deferred, GPU-driven | No CPU work per object | One-pixel triangles: forward 10.55 ms, deferred 7.01, visibility 4.72 (author, RTX 3070, 1080p, test scene [7]) | Indirect draws | Shipped in games | Not enough for dense meshes |
| **Visibility buffer** [44] | Shading cost nearly independent of triangle density | Dense scene with detail levels: 1.67 ms against 1.94 deferred and 2.47 forward for material and light (same source [7]); **slower** with large triangles: 2.95 against 2.19 | Compute shading, own derivatives | Shipped in DOOM: The Dark Ages [10] and in Unreal | **Yes** |
| **Mesh shaders, culling per meshlet** | Fine culling without index buffers | Shipped in Alan Wake 2 with culling "down to a single-pixel precision" (vendor [52]) | Apple9 also has mesh draws in indirect command buffers [16] | Shipped in a game | **Yes** |
| **Cluster hierarchy with detail levels** (Nanite) | About 25 million triangles drawn whatever the scene holds | 2.5 ms for the visibility buffer, about 2 ms for materials (author, PS5, about 2496×1404 [1]) | Import-time build; crack-free cuts | Shipped in Unreal; Bevy's version still experimental [32] | **Yes** |
| **Two-pass occlusion culling** | Hidden clusters cost almost nothing, no lag errors | Bevy: whole frame of 3,375 dense bunnies 4.97 → 0.93 ms after several changes (author, RTX 3080, 2240×1260 [32]) | A depth pyramid | Shipped | **Yes**; a broken wall reveals the room in the same frame |
| Software rasterization of small triangles | About 3× faster than hardware for small triangles (author, PS5 [1]) | On an M4 Max: 3.17 against 3.23 ms and 4.13 against 4.13 for whole frames (one developer [13]) | 64-bit atomics; M4 has them on buffers and textures [16] | Shipped in Unreal | Bet 1 |
| Everything rasterized in compute | 1.6 billion triangles without detail levels | 67 ms at 3840×2160 (author, RTX 5090 [15]) | CUDA | Paper with code | No |
| Nanite Foliage (voxels far away, assemblies) | Forests; a tree of 3.5 GB becomes 29 MB (vendor [29]) | Not published | Cluster hierarchy, bones for wind | In an engine, experimental | Later; the assemblies suit generated plants |

### Light

| Technique | What it gives | Cost | What it needs | Maturity | Fit |
| --- | --- | --- | --- | --- | --- |
| **Clustered lights** | Thousands of lights, each pixel sees only its own | Building the lists: 0.2 ms on consoles with a limit of 4,000 lights (author [4]) | Compute | Shipped | **Yes** |
| **Stochastic lights** (MegaLights and relatives) | Constant cost for any number of lights | 5.51 ms for 941 shadowed area lights (author, PS5, 1080p, 1 sample [3]) | A visibility test per sample, a denoiser | Shipped in Unreal with hardware rays; HypeHype built a small one for phones [9] | **Yes, with our own visibility test** |
| **Cached shadow cascades** | Stable sun shadow, static parts drawn once | No published time found | Lists of what moved | Shipped | **Yes** |
| Virtual shadow maps | 16,384² per light, only the 128² pages that are seen [26] | Moving geometry redraws its pages; no time in the docs | Cluster culling, page table | Shipped in Unreal; "Beta support" on Macs from M2 [24] | Later, if cached cascades look too coarse |
| Probe grid (DDGI) | Smooth bounced light | 6 ms (author, RTX 2080 Ti, 1920×1080, hardware rays [43]) | Rays; leaks through thin walls | Shipped | As the far part only |
| **Screen rays, then a distance field** (Lumen's software path) | Bounced light without hardware rays | 2.77 ms and 4.29 ms in two scenes at 60 fps settings (author, PS5, 1080p [2]) | A distance field; foliage and characters are weak | Shipped in Unreal | **Yes, as the model** |
| Brixelizer GI | The same idea with the field built on the GPU at run time, so nothing is precomputed | No times in its docs | HLSL for DirectX 12 and Vulkan, MIT; must be ported [33] | In an SDK | **Yes, as an open example** |
| Hardware ray tracing | The most accurate | Tracing part of Lumen's gather: 1.21 ms by field, 1.41 by hardware in one scene; 0.94 against 10.03 with many overlapping meshes (author, PS5 [2]) | Hardware that hung this Mac five times | Shipped | Bet 3, never the only way |
| Baked light | Cheap | Assassin's Creed Shadows ships it in its 60 fps console modes (author [6]) | Long bakes, static walls | Shipped | No: walls break here |

### Published frame costs, for scale

| Game or demo | Hardware, resolution | Time |
| --- | --- | --- |
| Cyberpunk 2077, Ultra, no upscaling | M4 Max with 40 cores, 2560×1440 | 53.8 fps, or 18.6 ms; this Mac's 32-core version is 20 % slower in 3DMark Steel Nomad (third party [12]) |
| The Witcher 4 demo | PS5, 800p to 1080p drawn, 4K shown | GPU about 16 ms (vendor data in the press [11]) |
| Bounced light in DOOM: The Dark Ages | PS5, 1440p, hardware rays | 2.05 ms (author [4]) |
| Bounced light in Frostbite (Skate) | Xbox Series X, 1440p, hardware rays | 3.2 ms, later 2.5 (author [5]) |
| Bounced light per pixel, Assassin's Creed Shadows | PS5, 1440p, quarter-resolution rays, 30 fps mode | 7.12 ms, 4.58 with async compute (author [6]) |
| Hair in Indiana Jones | PS5, 1800p | 1.95 ms (author [8]) |
| Sky; volumetric fog in Assassin's Creed 4 | GTX 1080, 1280×720; platform not stated, 160×90 cells | 0.31 ms; 1.1 ms (authors [42]) |
| Variable-rate shading in compute, DOOM | consoles, 60 fps | saves 1 to 2 ms (vendor and author [10]) |

I found no controlled comparison of visibility buffer and deferred shading on Apple GPUs. The nearest one is a browser test with grass cards on an M-series Mac: the visibility buffer won at 50,000 plants (4.13 against 5.51 ms) and lost at 200,000 (7.80 against 5.44), because Apple's hardware already shades only the front surface, and because the shading pass read its data in random order (one developer [14]). This is why the design sorts pixels by material and keeps alpha-tested cards rare.

## 3. Design for this engine

### Data on the GPU

Everything lives in a few large buffers that stay between frames. Only changes are uploaded.

| Table | Entry | First limit |
| --- | --- | --- |
| Instances | present and previous matrix, mesh, material offset, entity id, flags: 128 bytes | 1,000,000 (128 MB) |
| Clusters | up to 128 triangles and 128 packed vertices; sphere, normal cone, own error, parent's error | 6 GB pool |
| Hierarchy | tree over cluster groups, 8 children per node | with the clusters |
| Materials | class, factors, texture numbers: 128 bytes | 65,536 |
| Lights | 64 bytes; type, reach, shadow slot | 16,384; today 32 |
| Visibility buffer | depth, and a 32-bit id: 25 bits visible cluster, 7 bits triangle (Nanite uses 27 and 7 [1]) | 1,000,000 visible clusters |

**Memory.** Nanite's in-memory format took 7.67 GB for 433 million source triangles including all detail levels, or 17.7 bytes per source triangle (my division of the author's figures [1]). At that density 300 million *unique* triangles need 5.3 GB. A first format of ours will be less tight, perhaps twice as large (my estimate). Both fit in 36 GB of shared memory, so streaming can come late. Repeated objects cost only their instance entry. **Every limit** is a `MAX_` constant listed in `limit_docs`. A change that would exceed instances, lights or materials is refused before anything is written; a full internal table draws what fits and adds a warning to the picture's result, as today.

### One frame at 1440p in 16.6 ms

Drawn at 1707×960 (1.64 million pixels), shown at 2560×1440, on this M4 Max with 32 GPU cores. **All budgets are my estimates.** The last column names the measurement that each one leans on.

| # | Pass | Resolution | Budget | Leans on |
| --- | --- | --- | --- | --- |
| 1 | Upload changes, skin characters in compute, update the world grid | – | 0.5 ms | voxel report's upload estimate |
| 2 | Cull and draw clusters, depth pyramid, cull and draw again | 1707×960 | 2.2 ms | 2.5 ms on PS5 with twice the pixels [1] |
| 3 | Shadow maps: only regions that changed | 6 sun levels of 2048², lamp atlas 4096² | 1.8 ms | nothing published; the riskiest number here |
| 4 | Sort pixels by material class, shade into a thin G-buffer, motion vectors | 1707×960 | 1.5 ms | about 2 ms on PS5 [1] |
| 5 | Sun and lamps: light lists, one random lamp for every second pixel, visibility, denoise | 1707×960 | 2.4 ms | 5.51 ms on PS5 for every pixel at 1080p with hardware rays, fog and glass included [3]; see below |
| 6 | Bounced light: rays from a probe every 16×16 pixels, cache, filter | probes 107×60 | 2.2 ms | 2.77 to 4.29 ms on PS5 at 1080p, reflections included [2] |
| 7 | Reflections: screen, then grid; rough surfaces reuse pass 6 | 854×480 | 0.6 ms | 0.23 ms on PS5 [2] |
| 8 | Sky and fog | small tables; 160×90×64 cells | 0.5 ms | [42] |
| 9 | Glass, particles, hair | 1707×960 | 1.0 ms | hair alone took 1.95 ms on PS5 at 1800p [8] |
| 10 | Drawn-only debris and fluids | – | 0.7 ms | see below |
| 11 | MetalFX temporal upscaler | 1707×960 → 2560×1440 | 1.0 ms | about 0.6 ms to 1920×1200 on an M4 Max (my calculation from one developer's table [13]) |
| 12 | Bloom, motion blur, exposure, tone mapping, interface | 2560×1440 | 0.8 ms | – |
| | **Sum** | | **15.2 ms** | |
| | Reserve | | 1.4 ms | |

- **When it doesn't fit,** the drawing resolution drops in steps from 1707×960 to 1280×720. MetalFX accepts a changing input size. The decision uses the GPU time of earlier frames and never touches the game.
- **Other reports ask for more.** The voxel report plans 6 ms at 1920×1080 for light through the brick grid. That is about 4.7 ms at this resolution (scaled by pixels), nearly all of passes 5 to 7 (5.2 ms), so the grid has to *replace* other tracing and can't come on top. The physics report plans 3 ms for 25,000 drawn-only pieces; this budget has 0.7 ms. During an explosion the resolution must drop, or the pieces must be fewer.
- **Lamps are the tightest pass.** On an M4 Max with 1,024 lamps at 640×400, one developer measured 1.08 ms with three hardware rays per pixel and 0.43 ms with one, before denoising [13]. Scaled by pixels that is 6.9 and 2.8 ms here (my calculation). So the design samples every second pixel (1.4 ms) and lets the denoiser fill the rest (0.96 ms on PS5 at 1080p [3]). Whether rays through our own grid are as fast as hardware rays is open (bet 2).

### Geometry

- **Build.** meshoptimizer's `clusterlod.h` groups clusters, simplifies each group with its border locked, and repeats [30]. Version 1.3 also builds the tree used for culling [31]. A test scene of 1.64 billion triangles took 3 min 20 s on 16 cores of a Ryzen 7950X, without attributes or compression (author [31]). The result is stored under the hash of the mesh, like other imports.
- **Selection.** A cluster is drawn when its own error is below one pixel and its parent's isn't. The tree is walked **level by level** with one indirect dispatch per level. Nanite's single long-running shader needs a promise of progress between threads that only Apple11 GPUs give; the M4 is Apple9 [16].
- **Drawing.** One indirect mesh-shader draw per raster state. The M4 can't change cull mode or depth bias inside an indirect command buffer (Apple10 can [18]), so two-sided and shadow draws get their own lists.
- **Voxel chunks** use the same path as clusters without a hierarchy; the 2×, 4× and 8× meshes from the voxel report are their detail levels. A new chunk mesh and the removal of the old one go into the same frame's change list.
- **Characters** are skinned in compute first and then drawn as clusters whose bounds cover the pose. The simplified levels reuse the source's vertices, so one skinned buffer serves all of them. Unreal draws skinned meshes through Nanite without separate geometry levels too [25].
- **Tile memory** (vendor [17]). Most bandwidth goes into loading and storing attachments, so neighbouring draws share a pass, and depth or MSAA that nobody reads later never leaves the chip. Before the M5, textures written by compute shaders aren't compressed [18]. Step 5 therefore tries the shading pass both in compute and as full-screen draws per material class.
- **Mesh shader outputs** stay small, and hidden triangles are left out instead of being marked (vendor [17]).
- **Plants** use modelled leaves instead of cut-out cards. Generated plants are parts placed many times, which matches instances.

### Light and shadow

- **Sun.** Extend `gpu_shadow.blood` from 3 cascades to 6 levels and keep them between frames. Moving or broken objects mark their region, and only clusters that touch it are redrawn.
- **Lamps.** The most important lamps get tiles of 64² to 1024² in an atlas, with a fixed number of tiles redrawn per frame. All other lamps are tested with a short screen ray and a ray through the world grid.
- **World grid.** The brick grid from the voxel report, extended by coarser levels around the camera. Triangle meshes are turned into voxels on the GPU when they load, as Brixelizer does with distances [33]. Hits read a small cache of light per brick. Thin walls can leak light; Epic lists this limit too [27]. Screen rays hide part of it, and test scenes measure the rest.
- **Fog and sky** are described by a few physical numbers [42], so an agent sets "hazy evening" as data.

### Materials

- **Model.** Metal/roughness plus the glTF extensions for coat, sheen, transmission and subsurface, evaluated as OpenPBR arranges its layers [49]. At most 16 shading classes. Skin uses separable subsurface scattering in two passes [46]. Hair is its own rasterizer in compute, later: 3.1 ms against 13.6 with mesh shaders for 127,000 strands (author, RTX 5080, 1080p [8]).
- **Procedural materials.** Blood's `shader` package already runs small effects on the CPU and prints Metal code. It can't express textures, buffers or compute, so it suits formulas that an agent writes and tests, not the renderer.
- **Textures.** BC7, BC5 and BC6H, because the M4 [16] and desktop GPUs on Linux read them; ASTC only if phones come. `bc7enc_rdo` (public domain or MIT-style) and `astcenc` (Apache 2.0) can encode [51]. Which mip levels are needed is recorded while shading, as Unreal's streaming virtual textures do [48].
- **Transparency** goes through the forward path, sorted, lit by the same light lists. Call of Duty's order-independent method [45] is an option when sorting fails.

### The final picture

- **One temporal filter:** MetalFX on Macs, FSR 3.1 on Linux. FSR 3.1's source is MIT but has no Metal version, and needs 106 MB at 1440p output (vendor [34]). Without upscaling, the simple path keeps MSAA.
- **Frame generation** exists in MetalFX. It needs two finished frames and adds delay [20], so it is an option for 120 Hz screens and never counts towards the 60 fps goal.
- **Exposure and tone mapping** take the brightest value the display can show as a parameter. macOS reports that headroom, and it changes with the screen's brightness [23]. Gran Turismo 7's curve covers normal and HDR screens [47]. Comparison pictures always use the normal range.

### Metal 4, shaders and other systems

- **What Metal 4 changes (vendor [19]):** command memory that the program reuses, one table of arguments, explicit barriers instead of automatic tracking, one encoder for compute and copies, and sparse memory placed by the program. It does **not** make frames faster by itself: one renderer measured the same times within 0.01 ms on an M4 Max, and 0.2 to 0.5 ms more where a part such as MetalFX's denoiser still ran through Metal 3 [13]. MetalFX's temporal scaler works directly in Metal 4 there.
- **Why use it anyway:** its explicit barriers and single table look like Vulkan's, so a render graph written for it is most of the way to Linux [41].
- **Offline compiler.** It isn't needed for this design: `MTL4Compiler` accepts source text at run time (SDK header `MTL4LibraryDescriptor`), and small networks inside shaders do too. It *is* needed for whole neural networks on the GPU timeline, which must be converted to a package [21], and for shipping without compile stalls. On this Mac it is one component download away.
- **Shader language.** Slang (Apache 2.0 with LLVM exception) has the better language and is strong on Vulkan, but calls its Metal and WGSL output experimental [35]. naga (MIT or Apache 2.0) calls its Metal output primary and has mesh shaders and 64-bit texture atomics as extensions [36]. HLSL through DXC and SPIRV-Cross [37] is the fallback. A trial with two real shaders decides, see step 2. Generated Metal and SPIR-V files are committed, so nobody needs the tool to build the engine.
- **Vulkan on Linux** needs mesh shaders, 64-bit image atomics and descriptor indexing or the new descriptor heap [39], a window, and FSR instead of MetalFX. KosmicKrisp passes the Vulkan 1.4 tests on top of Metal 4 [40] and could run this driver on the Mac; whether it has mesh shaders is unverified.
- **WebGPU** has neither mesh shaders nor bindless resources in its standard; 64-bit atomics are a proposal [38]. Browsers get the simple forward path.
- **Blood's `gpu` package** can't carry this renderer today. It lacks indirect draws, several colour targets with depth, mesh shaders, bindless tables, samplers, 3D textures, 64-bit formats and barriers, and its handles can't be created outside the package. Use an own narrow service with similar names, and move over if the package grows.

### Where it plugs in

| Package | Change |
| --- | --- |
| `cabal_render` | New: scene tables with change lists, cluster format, render graph (order, barriers and shared memory for temporary textures), CPU path tracer, picture metric. `gpu_scene.blood` becomes the simple path |
| `cabal_runtime` | `render_extract.blood` reports what changed since the last frame. After undo, load or a camera cut it says "everything", and temporal history is dropped |
| `cabal_metal` | `draw(...)` with its many arrays becomes: create buffer, texture and pipeline; upload; run a list of passes; read back; times per pass. The list is flat data, so a Vulkan driver implements the same service |
| `cabal_assets` and import | Runs the cluster build (native code, given by the program's `main` like `MetalC`) and texture encoding |
| `cabal_cli` | `cabal play`, GPU pictures and benchmarks. `render.screenshot` keeps the software renderer |

### Determinism

Nothing here touches simulation state. Data flows from the finished tick to the picture and never back, as decision 3 of the renderer's spec says.

- Detail levels are for drawing only. Collision uses the source mesh or bricks, never a level that the renderer chose, and a cluster file never enters the state hash.
- The world grid is a copy of the bricks. Drawn-only debris and fluids read the simulation and may differ between machines.
- Resolution, upscaling and interpolation between ticks use a clock that only the player program has.
- New settings that a game can save (sky, fog, exposure) are normal engine state and belong in `capture_state`, `restore_state` and the scene file.
- **Test:** the same recording gives the same state hash with no renderer, the software renderer and the GPU renderer.

### Tests without a person looking

1. **Same shapes as the software renderer.** Upscaling and jitter off, full detail: at least 99 % of pixels name the same entity and the mean difference stays below 4 %, the thresholds that `metal_tests.blood` uses today. The ids come from the visibility buffer, so the separate id pass goes away.
2. **Detail levels.** The same picture with full detail and with chosen levels, compared with FLIP (BSD 3-clause [50]), a metric that predicts visible differences. Also: no hole along cluster borders, tested on closed meshes against a bright background.
3. **Culling.** Draw with and without culling along a camera path. The ids must be equal in every pixel.
4. **Light against a path tracer.** A CPU path tracer uses `bvh.blood` and the same `SoftScene`, with random numbers from pixel and sample number, so its pictures repeat exactly. It is checked first itself: a white object in a white room must vanish, and one lamp over a plane has a known formula. Then direct light, bounced light and reflections are compared separately, before tone mapping: mean brightness against the reference, error per 16×16 tile, and FLIP on the final picture. The software renderer stays the reference for shape and direct light; the path tracer is the reference for bounced light, which the software renderer doesn't have.
5. **Motion.** Still camera: flicker between frames. Moving camera: each frame against a slow, clean picture of the same moment. Lamp off, wall gone: frames until 90 % of the change is visible.
6. **Speed.** GPU time per pass as JSON for fixed scenes, medians of three alternating runs. macOS 27 adds command-line tools for captures and metrics (`gpucapture`, `gpudebug`, `metalperftrace --json` [22]).
7. **Safety.** Every new kernel first runs on a tiny scene, and a run stops at the first GPU error. GPU tests stay behind `CABAL_GPU=1`.

## 4. Build order

Sizes are relative to each other. Every step leaves the present renderer or its successor working.

| Step | Size | Needs | Checked by |
| --- | --- | --- | --- |
| 1. Measuring: times per pass as JSON, FLIP, CPU path tracer, scenes for density, many lamps and a broken wall | M | – | known formulas; repeated runs give equal pictures |
| 2. Shader trial (Slang against naga, one mesh shader and one compute kernel with 64-bit atomics), then the new driver on Metal 4 with a list of passes | L | 1 | today's ten scenes keep their results |
| 3. Render graph; scene tables that stay on the GPU; large shared buffers | M | 2 | an unchanged frame uploads nothing; 100,000 instances. Unlocks step 3 of the voxel report |
| 4. Window with `cabal play`, motion vectors, MetalFX, HDR | M | 3 | test 5; same recording, same hash |
| 5. Visibility buffer, GPU culling in two passes, material classes, with today's meshlets | L | 3 | tests 1 and 3 |
| 6. Cluster hierarchy in the import, selection on the GPU | L | 5 | test 2; 300 million source triangles in the 2.2 ms of pass 2 |
| 7. Textures and glTF materials, block compression | L | 5 | tests 1 and 4 |
| 8. Light lists, cached sun levels, lamp atlas, random lamps with a denoiser | L | 4, 5 | test 4 with 4,096 lamps |
| 9. Sky, fog, glass, particles, bloom, exposure | M | 4, 7 | test 4; furnace scene keeps its brightness |
| 10. World grid, bounced light, reflections | L | 8; step 10 of the voxel report (same grid) | tests 4 and 5 with the broken wall |
| 11. Streaming of clusters and textures | M | 6, 7 | a pool of 1 GB draws the same after settling |
| 12. Vulkan driver for Linux, FSR 3.1 | L | 6; better after 8 | tests 1 to 4 on a Linux GPU |
| 13. Simple path through WebGPU | M | 2, 7 | test 1 in a browser |
| 14. Skin, hair, dense plants | L | 6, 8; characters topic | tests 2, 4 and 6 |

Steps 1 to 5 don't depend on other topics. The physics report's step 13 (debris and fluids on the GPU) needs step 3. Steps 7 and 8 can swap or run side by side.

## 5. Bets

**1. Software rasterization on the M4.** *For it:* three times faster than hardware for small triangles on PS5 [1], and the M4 has the atomics [16]. *Against it:* the only M4 Max measurement I found shows whole frames within 2 % of the hardware path [13], and Apple's tile memory helps only the hardware path. *Smallest experiment:* after step 6, draw the same cluster list both ways and time only the raster pass, for triangles of 1, 4 and 16 pixels.

**2. One grid for all rays.** Bounced light, far shadows and reflections through 10 cm bricks. *For it:* it follows every explosion without precomputation, and software fields already ship in Unreal [2]. *Against it:* nobody has published times for it on an Apple GPU, and thin walls leak. *Smallest experiment:* 1.6 million rays through a generated 256×64×256 m level in a compute kernel, time and hit distances against the CPU. If it takes more than 3 ms, use distances per voxel, fewer probes, or DDGI-style probes updated slowly.

**3. Hardware rays as a quality option.** *For it:* another renderer traces every pixel with them on an M4 Max, in whole frames of about 2 to 7 ms (640×400 upscaled to 1920×1200 [13]). It also met GPU hangs in ray-tracing passes. 16 of 30 runs hung until a Metal 3 command buffer was committed only after the Metal 4 work before it had finished (then 1 of 60), and 4 of 60 until retired acceleration structures left the residency set at once (then 0 of 120). *Against it:* neither cause is ours. Our first driver used a single Metal 3 queue and no residency set. One difference is left to test: it traced from a **fragment shader** inside a render pass, the other renderer traces in compute (my reading of both; not a proven cause). *What kills it:* one more lockup. *Smallest experiment:* only with the owner present, in a separate program: the same rays from a compute kernel, one difference at a time, stop at the first hang.

## 6. What not to do

- **Don't render at 2560×1440.** A current game needs 18.6 ms for that on the larger M4 Max [12].
- **Don't copy MegaLights as it is.** Epic says it needs hardware ray tracing and wants shadow maps used sparingly with it [28].
- **Don't copy Nanite's persistent culling loop.** The M4 gives no guarantee that it finishes [16].
- **Don't add a depth prepass for opaque meshes in the forward path.** Apple's hardware already removes hidden surfaces (vendor [17]).
- **Don't mix Metal 3 and Metal 4 queues in one frame.** It costs time and was one cause of hangs elsewhere [13].
- **Don't use code without a clear licence.** The Metal renderer in [13] names none, so only its measurements are useful. For FSR, plan with 3.1 in the MIT-licensed SDK 1.1.4; AMD's present SDK calls only its samples open source [34].
- **Don't let MetalFX's machine-learning denoiser carry the design.** On an M4 Max it cost 1.0 to 1.5 ms more than a classic filter and scored 3.4 to 5.9 dB lower (one developer [13]).
- **Don't build two world structures for rays,** a distance field here and a brick grid in the voxel topic.

### Statements in the repository to correct

- `docs/ROADMAP.md` lists "Matching Nanite or Lumen" under "Not planned". The new goal replaces that.
- `docs/specs/gpu-renderer.md` says "up to 16 lights". `gpu_scene.blood` allows 32.
- `frame_graph.blood` plans a single pass and isn't a render graph. `lod_meshlets.blood` only counts meshlets, and its chosen level is always 0.
- "Blood has no Windows toolchain yet": Blood's own skill file mentions experimental support for Windows 10 and 11 on x86-64. I haven't tried it.
- Correct as written: the offline Metal compiler isn't installed on this Mac.

## 7. Open questions

**Only a measurement can answer:**
1. What does pass 3, shadow maps under constant destruction, really cost? Nothing published fits.
2. Does the visibility buffer beat deferred shading on the M4 for our scenes? Step 5 can compare both, because only pass 4 differs.
3. How fast is a compute ray through the brick grid on the M4 (bet 2)?
4. How good is MetalFX from 960 lines without its machine-learning version? Apple describes its redesigned, neural upscaler for M5 Pro and M5 Max only (vendor [20]).
5. Is the generated Metal code of Slang as fast as hand-written code?

**Only the owner can answer:**
1. Is 1440p from 960 lines "AAA quality" for the demo, or should 30 fps with more light be a second mode?
2. May the import depend on C++ code (meshoptimizer, MIT), or must the cluster build be written in Blood?
3. May the Metal toolchain be installed? It removes compile stalls and allows neural networks on the GPU timeline.
4. Is another Mac available for the ray-tracing test, so that a lockup doesn't hit the work machine?
5. Which comes first after the Mac: Linux with Vulkan, or browsers?

**Not verified:** times for virtual shadow maps, Brixelizer and FSR 3.1; mesh shaders in KosmicKrisp; how large our own cluster format gets; whether Apple's new command-line tools work without Xcode. The slides of id Software's talk on DOOM's visibility buffer were no longer at their address, so I cite Microsoft's summary [10]. Sources [13] and [14] are single developers, and I found nobody who repeated their measurements.

## 8. Sources

1. [Nanite, SIGGRAPH 2021](https://advances.realtimerendering.com/s2021/Karis_Nanite_SIGGRAPH_Advances_2021_final.pdf): clusters, software raster, PS5 times, memory
2. [Lumen, SIGGRAPH 2022](https://advances.realtimerendering.com/s2022/SIGGRAPH2022-Advances-Lumen-Wright%20et%20al.pdf): software path and its PS5 times
3. [MegaLights, SIGGRAPH 2025](https://advances.realtimerendering.com/s2025/content/MegaLights_Stochastic_Direct_Lighting_2025.pdf): stochastic lights, PS5 times
4. [idTech 8, SIGGRAPH 2025](https://advances.realtimerendering.com/s2025/content/SOUSA_SIGGRAPH_2025_Final.pdf): bounced light and clustering at 60 Hz
5. [GIBS 2, SIGGRAPH 2024](https://advances.realtimerendering.com/s2024/content/EA-GIBS2/Apers_Advances-s2024_Shipping-Dynamic-GI.pdf): Frostbite's budget for bounced light
6. [Assassin's Creed Shadows, SIGGRAPH 2025](https://advances.realtimerendering.com/s2025/content/Advances%202025%20-%20Raytracing%20the%20world%20of%20Assassin's%20Creed%20Shadows.pdf): baked and traced light per console mode
7. [Visibility buffer with variable rate, SIGGRAPH 2024](https://advances.realtimerendering.com/s2024/content/Hable/Advances_SIGGRAPH_2024_VisibilityVRS-SIGGRAPH_Advances_2024.pptx): forward, deferred and visibility compared
8. [Hair in Indiana Jones, SIGGRAPH 2025](https://advances.realtimerendering.com/s2025/content/Strand%20Hair%20in%20IJGC%20-%20Final%20Slides%20(Post-Conference).pdf): strand rasterizer times; [software rasterization against mesh shaders](https://www.cg.tuwien.ac.at/research/publications/2026/LIPP-2026-HAIR/LIPP-2026-HAIR-paper.pdf)
9. [HypeHype's stochastic lights, SIGGRAPH 2025](https://advances.realtimerendering.com/s2025/content/s2025_stb_lighting_v1.1_notes.pdf): the idea on phones
10. [Variable-rate compute in DOOM: The Dark Ages](https://developer.microsoft.com/en-us/games/articles/2026/04/variable-rate-compute-shaders-doom-the-dark-ages/): shipped visibility buffer, savings
11. [The Witcher 4 demo on PS5](https://www.pcgamer.com/hardware/i-think-its-a-safe-bet-the-witcher-4-will-run-just-as-well-as-its-tech-demo-after-talking-with-ue5-devs-and-analyzing-unreal-fest-tech-data): frame time and resolutions
12. [Games on the M4 Max](https://www.notebookcheck.net/Cyberpunk-AC-Shadows-on-Apple-M4-Max-Gaming-performance-comparable-to-the-RTX-5060-Laptop.1166765.0.html): independent frame rates; [32 against 40 cores](https://www.notebookcheck.net/Apple-M4-40-core-GPU-Benchmarks-and-Specs.920457.0.html)
13. [A Metal 4 renderer's README](https://raw.githubusercontent.com/IIMrFreemanII/MetalRenderer/HEAD/README.md): M4 Max times, Metal 3 against 4, hangs and their fixes; [its software rasterizer](https://github.com/IIMrFreemanII/MetalRenderer/pull/70): hardware against software on an M4 Max
14. [Visibility buffer in a browser](https://app.cinevva.com/blog/2026-05-06-open-world-browser-part-21-visibility-buffer): grass on an M-series Mac
15. [CuRast](https://arxiv.org/pdf/2604.21749): compute rasterization of huge scenes
16. [Metal feature set tables](https://developer.apple.com/metal/Metal-Feature-Set-Tables.pdf): what Apple9, 10 and 11 support
17. [Metal on Apple GPUs](https://developer.apple.com/videos/play/wwdc2020/10602/) and [optimizing for them](https://developer.apple.com/videos/play/wwdc2020/10632/): hidden surface removal, tile memory; [mesh shaders on M3 GPUs](https://developer.apple.com/videos/play/tech-talks/111375/)
18. [M5 GPUs](https://developer.apple.com/videos/play/tech-talks/111431/): raster state in indirect draws, visibility buffer advice
19. [Metal 4 core API](https://developer.apple.com/tutorials/data/documentation/metal/understanding-the-metal-4-core-api.json), [introduction](https://developer.apple.com/videos/play/wwdc2025/205/), [games](https://developer.apple.com/videos/play/wwdc2025/254/): commands, tables, barriers
20. [MetalFX in Metal 4 games](https://developer.apple.com/videos/play/wwdc2025/211/) and [2026 session](https://developer.apple.com/videos/play/wwdc2026/357/), [2026 guide](https://developer.apple.com/wwdc26/guides/metal/): upscaling, frame generation, delay, M5 only parts
21. [Machine learning with Metal 4](https://developer.apple.com/videos/play/wwdc2025/262/): packages and networks in shaders
22. [Metal tools for the command line](https://developer.apple.com/videos/play/wwdc2026/388/): captures and metrics for automation
23. [HDR in a Metal layer](https://developer.apple.com/tutorials/data/documentation/metal/displaying-hdr-content-in-a-metal-layer.json): headroom
24. [Unreal's requirements on macOS](https://dev.epicgames.com/documentation/en-us/unreal-engine/macos-development-requirements-for-unreal-engine): which features run on which Mac
25. [Nanite documentation](https://dev.epicgames.com/documentation/en-us/unreal-engine/nanite-virtualized-geometry-in-unreal-engine): present limits
26. [Virtual shadow maps](https://dev.epicgames.com/documentation/en-us/unreal-engine/virtual-shadow-maps-in-unreal-engine): pages, caching, invalidation
27. [Lumen technical details](https://dev.epicgames.com/documentation/en-us/unreal-engine/lumen-technical-details-in-unreal-engine): limits of the software path
28. [MegaLights documentation](https://dev.epicgames.com/documentation/en-us/unreal-engine/megalights-in-unreal-engine): needs hardware rays
29. [Nanite Foliage](https://dev.epicgames.com/documentation/en-us/unreal-engine/nanite-foliage): assemblies, voxels, bones
30. [meshoptimizer's clusterlod.h](https://raw.githubusercontent.com/zeux/meshoptimizer/master/demo/clusterlod.h), [licence](https://raw.githubusercontent.com/zeux/meshoptimizer/master/LICENSE.md): the cluster build, MIT
31. [Billions of triangles in minutes](https://zeux.io/2025/09/30/billions-of-triangles-in-minutes/) and [its sequel](https://zeux.io/2026/09/30/billions-of-triangles-redux/): build time, sizes, version 1.3
32. [Virtual geometry in Bevy 0.15](https://jms55.github.io/posts/2024-11-14-virtual-geometry-bevy-0-15), [0.16](https://jms55.github.io/posts/2025-03-27-virtual-geometry-bevy-0-16), [Bevy 0.17](https://bevy.org/news/bevy-0-17/): an open version, its times and gaps
33. [Brixelizer](https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/v1.1.4/docs/techniques/brixelizer.md), [Brixelizer GI](https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/v1.1.4/docs/techniques/brixelizer-gi.md), [licence](https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/v1.1.4/LICENSE.txt): distance fields built at run time, MIT
34. [FSR 3.1 upscaler](https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/v1.1.4/docs/techniques/super-resolution-upscaler.md), [present SDK](https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/main/readme.md): memory, inputs, what ships as a library
35. [Slang](https://raw.githubusercontent.com/shader-slang/slang/master/README.md), [Metal](https://raw.githubusercontent.com/shader-slang/slang/master/docs/user-guide/a2-02-metal-target-specific.md), [WGSL](https://raw.githubusercontent.com/shader-slang/slang/master/docs/user-guide/a2-03-wgsl-target-specific.md), [licence](https://raw.githubusercontent.com/shader-slang/slang/master/LICENSE): state of its targets
36. [naga](https://raw.githubusercontent.com/gfx-rs/wgpu/trunk/naga/README.md), [wgpu changes](https://raw.githubusercontent.com/gfx-rs/wgpu/trunk/CHANGELOG.md), [licence](https://raw.githubusercontent.com/gfx-rs/wgpu/trunk/LICENSE.MIT): targets and extensions
37. [SPIRV-Cross](https://raw.githubusercontent.com/KhronosGroup/SPIRV-Cross/main/README.md), [DXC](https://raw.githubusercontent.com/microsoft/DirectXShaderCompiler/main/README.md): the HLSL route, the fallback if both trials fail
38. [WebGPU proposals](https://api.github.com/repos/gpuweb/gpuweb/contents/proposals), [WebGPU standard](https://www.w3.org/TR/webgpu/): what browsers lack
39. Vulkan: [mesh shaders](https://raw.githubusercontent.com/KhronosGroup/Vulkan-Docs/main/appendices/VK_EXT_mesh_shader.adoc), [64-bit image atomics](https://raw.githubusercontent.com/KhronosGroup/Vulkan-Docs/main/appendices/VK_EXT_shader_image_atomic_int64.adoc), [descriptor heap](https://raw.githubusercontent.com/KhronosGroup/Vulkan-Docs/main/appendices/VK_EXT_descriptor_heap.adoc)
40. [KosmicKrisp](https://docs.mesa3d.org/drivers/kosmickrisp.html), [Khronos on Vulkan for Apple](https://khronos.org/blog/from-portability-to-conformance-a-new-chapter-for-layered-vulkan-on-apple): Vulkan on Metal 4
41. [Render graphs and Vulkan](https://themaister.net/blog/2017/08/15/render-graphs-and-vulkan-a-deep-dive/), [No Graphics API](https://www.sebastianaaltonen.com/blog/no-graphics-api): graph design, binding by pointer
42. [A scalable sky](https://sebh.github.io/publications/egsr2020.pdf): tables, times, parameters; [volumetric fog in Assassin's Creed 4](https://bartwronski.files.wordpress.com/2014/08/bwronski_volumetric_fog_siggraph2014.pdf): fog cells and cost
43. [DDGI](https://jcgt.org/published/0008/02/01/paper.pdf): probes with visibility
44. [The visibility buffer](https://jcgt.org/published/0002/02/04/paper.pdf): the original paper
45. [Adaptive transparency in Call of Duty](https://advances.realtimerendering.com/s2025/content/AVBOIT_SIG2025_MDROBOT-final.pdf): glass and smoke without sorting
46. [Separable subsurface scattering](https://www.iryoku.com/separable-sss/): skin in two passes
47. [Gran Turismo 7's tone mapping](https://blog.selfshadow.com/publications/s2025-shading-course/pdi/s2025_pbs_pdi_slides.pdf): normal and HDR screens
48. [Unreal's streaming virtual textures](https://dev.epicgames.com/documentation/en-us/unreal-engine/streaming-virtual-texturing-in-unreal-engine): model for step 11
49. [OpenPBR](https://academysoftwarefoundation.github.io/OpenPBR/): layered material model
50. [FLIP](https://raw.githubusercontent.com/NVlabs/flip/main/README.md), [licence](https://raw.githubusercontent.com/NVlabs/flip/main/LICENSE): picture difference
51. [bc7enc_rdo](https://raw.githubusercontent.com/richgel999/bc7enc_rdo/master/README.md), [licence](https://raw.githubusercontent.com/richgel999/bc7enc_rdo/master/LICENSE), [astcenc](https://raw.githubusercontent.com/ARM-software/astc-encoder/main/README.md): texture encoders
52. [Alan Wake 2's renderer](https://www.remedygames.com/article/how-northlight-makes-alan-wake-2-shine): mesh shaders in a shipped game
