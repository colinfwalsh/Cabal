# Research

Reports from December 2026 on how to build the engine that the [roadmap](../ROADMAP.md) describes. They are the reasons behind the plan, not a description of the engine: [STATUS.md](../STATUS.md) says what exists. Times in the reports are measured only where they say so. Most budgets are estimates. They were written for commit `50cfacc`, so roadmap numbers in them mean the roadmap of that commit. The last one, `targets-and-demo`, was written for `d8149cc`.

| Report | Question |
| --- | --- |
| [core-performance](core-performance.md) | How fast is the engine's core, and how do threads fit a deterministic simulation? With measurements |
| [physics](physics.md) | Which solver, shapes and features make "full physics"? |
| [voxels-and-destruction](voxels-and-destruction.md) | How does a world break? |
| [rendering](rendering.md) | Which renderer draws it at 60 frames per second? |
| [rendering-frontier](rendering-frontier.md) | Which new ideas could put us ahead? |
| [characters-and-content](characters-and-content.md) | Characters, effects, sound, and content without artists |
| [targets-and-demo](targets-and-demo.md) | What should we claim, how is it measured, and which demo shows it? |

## Decisions where the reports disagree

| Question | Decision |
| --- | --- |
| **Light.** Voxel light (about 4.7 ms) and the renderer's own light passes (5.2 ms) don't fit one frame together | One brick grid carries all rays: bounced light, reflections and lamps without a shadow map. The budget in `rendering.md` holds. How fast the M4 traces the grid is measured before any of it is built |
| **Light cache.** With history (`rendering.md`) or rebuilt every frame (`rendering-frontier.md`) | The same experiment decides. Both use the same grid, table and tests |
| **Drawn debris.** The renderer has 0.7 ms, the physics report wants 3 ms | 0.7 ms in normal play. During an explosion the drawing resolution drops to 1280 × 720, which has 56 % of the pixels, and debris may use what that frees. The number of drawn pieces follows the GPU time of earlier frames. That is allowed because nothing in the simulation reads them |
| **Clouds** have no budget in `rendering.md` | At most 0.5 ms from its reserve of 1.4 ms, drawn into a sky map |
| **The worst tick.** 8 ms for an explosion and 8 ms for a collapse leave nothing for the rest of the game | Voxel work runs on `cabal_crew` as well. Both together get 12 ms, measured by one benchmark with both in the same tick |
| **Threads.** The rules say "no thread" | They stay as they are until the first system uses threads. Then: *no result may depend on the number or timing of threads* |
| **Cheap copies of the state.** Shared pages for components, a journal for voxels | One rule for both: `capture_state` never copies what hasn't changed. Each store may do it in its own way |
| **Ground.** A height field in the physics, or density in the voxel store | Density in the voxel store, so that ground can be dug. A height field follows only if a game needs one |
| **Particles** are simulation state today | Only those that a rule reads. All others are drawn from a small record and the tick |
| **The demo.** A traveller in a storm (`characters-and-content.md`), or a mill that is broken, rewound and saved (`targets-and-demo.md`) | The mill. It shows what others can't easily copy, and it needs no animated character, plants or weather. The storm can follow as a second demo |
| **Rewind** needs many stored states, and a large collapse may have 15 MB of contacts in each | An experiment with today's boxes comes first. Rewinding stops only at stored states, and the picture between them comes from stored positions |
| **Old recordings** | They stop replaying when the new solver arrives. Recordings already name the engine version that made them |

## What all reports advise against

- **Hardware ray tracing as a requirement.** It locked up the GPU of our test machine, and other players' machines may not have it. It can return as an option.
- **Simulation on the GPU.** Different GPUs give different bits, and servers have none.
- **Neural networks in the frame, and generated pictures.** The M4 lacks the hardware for the first. The second can't be tested.
