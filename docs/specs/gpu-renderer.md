# Spec: GPU renderer and player

**Status:** stages 1 and 2 are done on a Mac, behind `cabal screenshot --gpu-experimental`, and buildings of voxels are drawn. Stage 3 is next. **Why:** no Cabal game can be played at 60 frames per second with the engine's own drawing.

## Decisions

1. **One scene, two renderers.** Both take the `SoftScene` that `render_extract.blood` builds. A GPU picture must look like the software picture of the same scene, which makes the software renderer the reference for tests. The light that walls hold back, bounced light and mirrored objects are missing on the GPU so far, so tests compare it with the software renderer's `IndirectLight.Open`. The inside of a building is therefore much brighter on the GPU than in `render.screenshot`.
2. **A thin driver below, everything else in Blood.** What a frame does is flat data, a [list of passes](#a-frame-is-a-list), which Blood builds and checks. `cabal_metal` holds the driver, one Objective-C file that runs such a list with Metal 4, and the shaders. Blood allows native code only from a program's `main`, so the command line draws with the GPU and the engine and its servers never do.
3. **The simulation never waits for the GPU and never reads from it.** Drawing can't change a result, so determinism is untouched.
4. **`render.screenshot` always uses the software renderer.** It works on servers, and its pixels are the same everywhere. GPU pixels differ between devices, so they are compared with a tolerance and never hashed.

## Stages

1. **Offscreen on Metal.** Instanced opaque meshes, depth, metal/roughness shading, sky light, up to 32 lights, tone mapping. *Done.*
2. **Shadows and anti-aliasing.** 4× multisampling and [shadow maps](#shadows). *Done.*
3. **The player** (below).
4. **Textures and transparency,** together with [models](models-and-animation.md).
5. **Linux and browsers** through WebGPU. The shaders move to one source at that point.

## A frame is a list

`FrameList` (`frame_list.blood`) names the buffers and textures of a frame, what is uploaded, and its passes in order: draw, compute and copy, each with everything it reads and writes. No type of Metal appears in it, so another driver could run the same list.

`plan_frame_list` (`frame_plan.blood`) refuses a list that can't be right and says which pass has to change: something is read that nobody wrote, an index or a size is out of range, a pass reads what it writes, a limit is passed. From a list that is right it works out who has to wait for whom, and which textures of the frame can share memory. `FrameRecorder` runs a list without a GPU and keeps what the buffers would hold. CI tests with it, and `render.plan` tells any agent what the frame of its game would be.

`GpuDevice` (`cabal_metal`) runs a checked list and waits for it. It compares the slots of each pipeline with what the compiled shader really uses, keeps the time of each pass, and gives up after 10 seconds. Only one program at a time gets the GPU: the next one waits up to 15 seconds and then says so.

## Tables that stay

`GpuScene` (`gpu_scene.blood`) keeps meshes, materials and instances on the GPU. `show` compares a scene with what is there and sends the difference: an unchanged scene sends 0 bytes, a thing that moves sends its row of 128 bytes. Things that turn up twice, such as equal meshes and materials, are there once. Positions are split into two numbers of 32 bits, so that something 4,700 km from the middle of the world is still drawn in its place.

Which things a view sees is decided on the GPU, for the camera and for each shadow map: one pass finds the visible instances in groups of 64, one counts them, one lists them, and the draws take their counts from that list.

| Limit | |
| --- | --- |
| Instances | 1,000,000 |
| Materials | 65,536 |
| Meshes, and parts of them with a material of their own | 8,192 |
| Lights | 32 |
| Passes of a frame | 256 |

| Clusters of voxel faces that are kept, and in one picture | 524,288 and 131,072 |

What is beyond a limit is left out, and a warning in the picture's result says what.

## Voxels

`GpuVoxels` (`gpu_voxels.blood`) keeps the bricks of all volumes and the faces between voxels and air, in clusters of up to 64 faces. It follows a `VoxelGeometry`: after an explosion it sends the chunks that changed, and 8 bytes for each cluster behind the first one that changed in the picture's list. The GPU drops clusters outside of a view and faces that look away. The pixel shader finds its voxel in the bricks and calculates the material's pattern as the software renderer does. Voxels cast and receive shadows like everything else.

There are no coarser versions for the distance yet. 144 mills in one picture, 61,000 clusters, take 8 to 22 ms.

## Rays through voxels, a measurement

Bounced light and reflections are planned as rays through the bricks. `GpuTracer` measures whether a compute shader is fast enough for that. No picture uses it. The shader walks from chunk to chunk, brick to brick and voxel to voxel, without ray-tracing hardware. After 1,023 steps it gives up and says so; the longest ray through the mill took 363.

It finds the voxel that `VoxelGeometry.trace` finds: for all of 100,000 rays each through a random world, the mill, the collapsed mill and its loose pieces, and for all but 9 of 2 million through the mill. Those 9 pass within a ten-thousandth of a voxel of an edge, where 32 and 64 bits round to different sides.

Rays through the main volume of the [mill](../../examples/mill/README.md), a million voxels of 10 cm, on an M4 Max with other programs running, median of 5:

| Million rays per second | From the camera | Towards the sun | Random, from surfaces |
| --- | --- | --- | --- |
| Inside | 1,340 | 4,160 | 580 |
| Outside | 3,110 | 3,200 | 1,250 |
| Inside, collapsed | 1,520 | 4,650 | 550 |

**What that means for the plan,** at 1707 × 960:

- The 2.8 ms for bounced light and reflections buy 0.9 to 1 random ray per pixel inside of a building, with nothing left for the light at their ends and for filters. Rays from probes every 16 × 16 pixels fit well: 64 for each of them take 0.7 ms, and one reflection for each of 854 × 480 pixels at most another 0.7 ms.
- The 2.4 ms for lamps fit one ray for every second pixel. It takes 0.2 ms if the rays are as orderly as those towards the sun and 1.4 ms if they are random, which is what the plan has for them.
- So the plan holds with probes, and one ray per pixel for bounced light doesn't.

Not measured: a level larger than the mill, the search for the right volume among many, reading materials and light where a ray ends, and removing the noise.

## The player

`cabal play GAME.json [--project DIR]` opens a window. The simulation runs at 60 ticks per second and drawing interpolates between ticks. Keys and gamepads set the game's named inputs through a mapping in the game file. `--record FILE` writes the session as a recording, so a person's bug report can be replayed by an agent.

## Shadows

The software renderer traces a ray per pixel and light. The GPU draws the scene once from each light instead and keeps the depths, 2048 × 2048 per map. `gpu_shadow.blood` calculates the maps:

- A directional light gets three: around the near, the middle and the far part of what the camera sees, to a distance of 256 metres or more. They move in whole texels, so shadow edges don't crawl when the camera moves.
- A spot light gets one, a point light six, one for each side of a cube.
- A picture has at most 12. Lights that come after that shine without shadows, and a warning names them.

The shader reads 4 × 4 texels around a point and compares each with the depth that the lit surface itself has at that texel. So a slanted surface doesn't shadow itself, and the shadow stays where it belongs: in the example game its edge is at most one pixel row away from the ray-traced one. Edges are soft over about three texels. Far away, where a texel is large, that shows as a slightly darker row of pixels where a wall meets the ground.

## Lockups

The first version traced shadow rays on the GPU too. On 2026-12-23, on an M4 Max with macOS 27.3, that locked up the GPU five times ("firmware-detected lockup" in the system's `gpuEvent` reports). A lockup resets the GPU for every program: the screen can freeze, and other programs can lose work.

- Every lockup came while a scene with several objects was drawn with shadow rays, once with a single ray per pixel at 64 × 64.
- One box with one ray was fine, and so was every picture without rays.
- Metal's API and shader validation reported no mistake. Strict floating point, waiting for the acceleration structures and keeping their list alive changed nothing.
- The cause is unknown. It can be a mistake in how the driver used acceleration structures or one in macOS.

So this renderer doesn't use the ray-tracing hardware. Whoever tries it again should do so on a Mac that nobody is using, and stop at the first hang. The [rays through voxels](#rays-through-voxels-a-measurement) are ordinary compute shaders with a fixed limit of steps, and none of them has caused trouble.

## Checks

`CABAL_GPU=1 blood test pkg/cabal_metal --release` runs those that need a GPU on a Mac; without `--release` the processor copies the pictures so slowly that tests run out of time. Without the variable no test uses the GPU, and CI doesn't. Results of 2026-12-24 on an M4 Max with macOS 27.3:

| Check | Result |
| --- | --- |
| Ten test scenes, two of them again 4,700 km from the middle of the world, against the software picture: mean difference below 0.4%, 1.5% for the scene full of fine textures, and the same entity on 99.8% of the pixels | at most 0.3%, and 1.2% for the textures. All ids agree |
| The mill, whole and collapsed, inside and outside, against the software picture: mean difference below 1.5%, the same entity on 99% of the pixels | at most 0.6%, ids on 99.94% |
| 1,000 objects with 1.1 million triangles at 1920 × 1080 take less than 8 ms of GPU time | 1.1 ms, or 4.7 ms while the GPU is in its slow state (below) |
| The mill at 1920 × 1080 with a sun and shadows takes less than 4 ms of GPU time | 0.7 to 0.8 ms inside, 3.0 to 3.2 ms in the slow state |
| After an explosion in the mill, preparing and sending take less than 2 ms on the processor | 0.9 to 1.1 ms in the middle. The largest change, 955 KB, took at most 1.7 ms in four of six runs and 6 and 8 ms in two. One tick took 43 ms for 2 KB. The machine was busy with other programs |
| 100,000 instances that stay where they are | 0 bytes sent. 0.2 ms on the processor when the program says that nothing changed, 1.3 ms when the scene is compared |
| A machine without a GPU, or a program built without the headers of Metal 4, answers with a clear error | the second is tested, with `-DCABAL_NO_METAL4`. The first is written for Linux and not tested there |
| `check_determinism.py` gives the same answers with and without GPU drawing | not measured. The simulation has finished before the GPU draws |

**The slow state:** the same frame takes about four times as long in some runs as in others, with this driver and with the one before it. The GPU lowers its clock when a program sends it a short frame now and then; that this is the cause is a guess. A window that draws all the time has to be measured by itself.

After a change to the shaders or the driver, first run the test "a small picture" with `MTL_DEBUG_LAYER=1 MTL_SHADER_VALIDATION=1`. In macOS 27.3 the second of these stops a program whose textures get other sizes from one frame to the next, with `unrecognized selector … enumerateBufferIndices`; `MTL_SHADER_VALIDATION_RESOURCE_USAGE=0` avoids it and keeps the other checks.
