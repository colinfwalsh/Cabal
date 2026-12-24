# Spec: GPU renderer and player

**Status:** paused, because shadow rays lock up the GPU (see [Lockups](#lockups)). **Why:** no Cabal game can be played at 60 frames per second with the engine's own drawing.

## Decisions

1. **One scene, two renderers.** Both take the `SoftScene` that `render_extract.blood` builds. A GPU picture must look like the software picture of the same scene, which makes the software renderer the reference for tests.
2. **A thin driver below, everything else in Blood.** Blood's `gpu` package defines the `Gpu` service but has no driver for real hardware. A new package `cabal_metal` holds one Objective-C file and the shaders. Scene preparation, sorting and culling stay in Blood. Blood allows native code only from a program's `main`, so the command line draws with the GPU and the engine and its servers never do.
3. **The simulation never waits for the GPU and never reads from it.** Drawing can't change a result, so determinism is untouched.
4. **`render.screenshot` always uses the software renderer.** It works on servers, and its pixels are the same everywhere. GPU pixels differ between devices, so they are compared with a tolerance and never hashed.

## Stages

1. **Offscreen on Metal.** Instanced opaque meshes, depth, metal/roughness shading, sky light, up to 16 lights, tone mapping. *Written; `cabal screenshot --gpu-experimental` drew the example game, without shadows.*
2. **Shadows and anti-aliasing.** 4× multisampling is written. Shadows were written as rays traced in the pixel shader and are switched off. The alternative is one shadow map for the main directional light, which needs no ray tracing.
3. **The player** (below).
4. **Textures and transparency,** together with [models](models-and-animation.md).
5. **Linux and browsers** through WebGPU. The shaders move to one source at that point.

## The player

`cabal play GAME.json [--project DIR]` opens a window. The simulation runs at 60 ticks per second and drawing interpolates between ticks. Keys and gamepads set the game's named inputs through a mapping in the game file. `--record FILE` writes the session as a recording, so a person's bug report can be replayed by an agent.

## Lockups

On 2026-12-23, on an M4 Max with macOS 27.3, four runs of the comparison test with four shadow rays per light each ended in a GPU lockup ("firmware-detected lockup" in the system's `gpuEvent` reports). A lockup resets the GPU for every program: the screen can freeze, and other programs can lose work.

- Runs with 0 rays before that drew without an error. Another program was using the GPU heavily during the lockups.
- Waiting for each mesh's acceleration structure before using it, and keeping the instance list alive, did not end them. The cause is unknown.
- The driver has not run since those two changes, not even with 0 rays.

Until the cause is known, `GPU_SHADOW_RAYS` stays 0, a test guards that, and no test uses the GPU. The next attempt belongs on a Mac that nobody is using, with Metal's API and shader validation on, starting with one ray and one object. Stop at the first hang.

## Checks

None of these has been met yet. Without shadows, entity ids agreed on every pixel in the scenes that were read, and colours differed by up to 19%.


- On ten test scenes the mean difference to the software picture is below 4% per channel, and the entity-id views agree on 99% of the pixels.
- 1,000 objects with 96,000 triangles at 1920 × 1080 take less than 8 ms on an M-series Mac.
- A machine without a GPU answers with a clear error.
- `check_determinism.py` gives the same answers with and without GPU drawing.
