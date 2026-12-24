# Spec: models and animation

**Status:** proposed. **Why:** without skins, textures and animation there are no characters.

## Decisions

1. **glTF 2.0 only.** Every modeling tool exports it, and one importer can be tested well.
2. **Import once.** `assets.import_glb` checks the file and stores meshes, images, skeletons and clips under their content hash. The game file refers to the hash.
3. **Poses are simulation state.** Clip times and blend weights live in a component, advance per tick and are part of the state hash. The vertices are computed only for drawing.
4. **A state machine as data,** like rules: states, transitions with checks, blend times. Agents read and write it through the API.

## Work

1. Images: PNG and JPEG through Blood's `image`, with size limits; base color, normal, metal/roughness and emission maps in both renderers.
2. Skins: up to 4 joints per vertex and 256 joints per skeleton.
3. Clips: step, linear and cubic keys; loop, blend and additive layers.
4. Component `animator`: state, time, parameters. Rule actions `set_animation` and `raise` on clip markers.
5. Attachments: an entity can follow a joint.

## Checks

- The Khronos sample models for skins, morph-free animation and textures import and match reference pictures.
- Undo, save and replay restore a half-finished blend exactly.
- Broken files are refused with the reason; the fuzzer mutates valid ones.
