# Spec: GPU renderer and player

**Status:** stages 1 and 2 are done on a Mac, behind `cabal screenshot --gpu-experimental`. Stage 3 is next. **Why:** no Cabal game can be played at 60 frames per second with the engine's own drawing.

## Decisions

1. **One scene, two renderers.** Both take the `SoftScene` that `render_extract.blood` builds. A GPU picture must look like the software picture of the same scene, which makes the software renderer the reference for tests. The light that walls hold back, bounced light and mirrored objects are missing on the GPU so far, so tests compare it with the software renderer's `IndirectLight.Open`.
2. **A thin driver below, everything else in Blood.** Blood's `gpu` package defines the `Gpu` service but has no driver for real hardware. A new package `cabal_metal` holds one Objective-C file and the shaders. Scene preparation, sorting and culling stay in Blood. Blood allows native code only from a program's `main`, so the command line draws with the GPU and the engine and its servers never do.
3. **The simulation never waits for the GPU and never reads from it.** Drawing can't change a result, so determinism is untouched.
4. **`render.screenshot` always uses the software renderer.** It works on servers, and its pixels are the same everywhere. GPU pixels differ between devices, so they are compared with a tolerance and never hashed.

## Stages

1. **Offscreen on Metal.** Instanced opaque meshes, depth, metal/roughness shading, sky light, up to 32 lights, tone mapping. *Done.*
2. **Shadows and anti-aliasing.** 4× multisampling and [shadow maps](#shadows). *Done.*
3. **The player** (below).
4. **Textures and transparency,** together with [models](models-and-animation.md).
5. **Linux and browsers** through WebGPU. The shaders move to one source at that point.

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

So this renderer traces no rays. Whoever tries it again should do so on a Mac that nobody is using, and stop at the first hang.

## Checks

`CABAL_GPU=1 blood test pkg/cabal_metal` runs the first two on a Mac. Without the variable no test uses the GPU, and CI doesn't. Results of 2026-12-23 on an M4 Max. The highlights of the software renderer have been corrected since then, which changes its pictures of these scenes by up to 0.7%; the GPU's highlights and these results are from before that:

| Check | Result |
| --- | --- |
| On ten test scenes the mean difference to the software picture is below 4%, and the entity ids agree on 99% of the pixels | at most 1.3% (textured walls; the others are below 0.3%), and all ids agree |
| 1,000 objects with at least 96,000 triangles at 1920 × 1080 take less than 8 ms of GPU time | 1.4 to 4.0 ms. The test's scene has 1.1 million triangles, more than the check asks for. The time depends on the GPU's clock and on what other programs draw. Reading the picture back and preparing it take another 10 ms, which a window won't need in full |
| A machine without a GPU answers with a clear error | written for Linux, not tested there |
| `check_determinism.py` gives the same answers with and without GPU drawing | not measured. The simulation has finished before the GPU draws |
