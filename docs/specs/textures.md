# Spec: textures and materials

**Status:** done in the software renderer. The GPU draws them too, [near the software's](gpu-renderer.md#checks). **Why:** a wall should look like brick, on the building and on every piece that breaks off, and a model should look as its maker painted it.

Make a game? Go to [the chapter for you](#using-textures). [The textured mill](../../examples/mill/README.md) shows brick, planks and iron.

## Decisions

1. **One material model for everything.** A material of a `.glb` file, one that an agent makes, and the surface of a building are the same thing in the renderer (`surface_material.blood`): numbers and up to five pictures.
2. **The engine filters by itself, in one documented way.** Every level is made and every texel mixed with sums, products and square roots, whose last bits are the same on every computer. No function of the system's maths library is used, so pictures match to the byte with every number of threads.
3. **Pictures are laid by the engine where the maker gave no coordinates.** Boxes, voxels and models without UVs get them along three axes, in metres. An agent doesn't have to unwrap anything.
4. **Voxels remember how they were built.** Only so can a fresh break show another material than a face that was always there.
5. **A missing picture is no error.** The material is drawn with its numbers, and the answers name what is missing and why.
6. **Looks never touch the simulation.** A building falls the same with and without them.

## Using textures

### A brick wall that breaks

Put pictures into the project's folder, `.png` or `.jpg`. Then:

| Method | Parameters |
| --- | --- |
| `project.import_texture` | `{"path": "textures/brick.png"}` |
| `project.import_texture` | `{"path": "textures/brick_broken.png"}` |
| `material.set` | `{"name": "brickwork", "color_texture": "brick", "repeat_m": 0.9}` |
| `material.set` | `{"name": "broken brickwork", "color_texture": "brick_broken", "repeat_m": 0.9}` |
| `voxel.set_material` | `{"name": "brick masonry", "look": {"material_slug": "brickwork", "inside_material": "broken brickwork"}}` |
| `voxel.create` | `{"name": "Wall", "size": {"x": 6.4, "y": 3.2, "z": 3.2}, "recipe": {"steps": [{"do": "fill", "material": "brick masonry", "box": {"min": {"x": 0, "y": 0, "z": 1}, "size": {"x": 6, "y": 3, "z": 0.4}}}]}}` |
| `voxel.explode` | `{"at": {"x": 3, "y": 1.6, "z": 2}, "radius": 1.2, "power": 1500}` |
| `render.screenshot` | `{"from": {"position": {"x": 3, "y": 1.7, "z": 8}, "target": {"x": 3, "y": 1.5, "z": 1.2}}}` |

A texture gets the name of its file without the ending, unless you give a `name`. `repeat_m` is the size in metres that one picture covers. The answer of `render.screenshot` lists `missing_textures` if a picture couldn't be read, and `unresolved_materials` if a name is unknown.

`examples/mill/textured.py` does this for a whole building.

### A material for anything else

`"material_slug": "brickwork"` in the `mesh_renderer` of an entity puts the material over its mesh. A `color` there tints it.

`material.set` changes the fields that you name and keeps the others. `null` takes a field away.

| Field | Default | |
| --- | --- | --- |
| `color`, `alpha` | white, 1 | multiply the colour picture |
| `color_texture` | none | colour, with alpha if the picture has it. On the ground of `ground.set` alpha is the height of the surface: where two materials meet, the higher one shows |
| `normal_texture`, `normal_strength` | none, 1 | bumps. Green points up, as in glTF and OpenGL. If bumps look like dents, turn the green channel over |
| `roughness_texture` | none | roughness in green, metal in blue, as in glTF |
| `roughness`, `metallic` | 0.9 without a picture and 1 with one, 0 | multiply that picture. For metal say `"metallic": 1` |
| `occlusion_texture`, `occlusion_strength` | none, 1 | red: how much light from around gets into the grooves |
| `glow`, `glow_texture` | none | light that the surface sends out, up to 10,000. It lights what is around it in the colour of its picture, unevenly if it is small. If the entity also has a `light` that is on, that alone lights the surroundings, and the glow is only seen: so a bulb is one lamp and not two |
| `alpha_mode`, `alpha_cutoff` | `opaque`, 0.5 | `mask`: holes where alpha is below the cutoff, for leaves and fences. `blend`: glass |
| `double_sided` | false | both sides can be seen |
| `unlit` | false | the colour as it is, without light |
| `repeat_m` | none | metres of one repeat. With it the picture is laid along three axes, even if the mesh has coordinates of its own |
| `wrap` | `repeat` | or `mirror`, `clamp` |
| `sharp` | false | texels stay squares when seen from near, for pixel art |

- **A poster:** `"wrap": "clamp"` and `repeat_m` as large as the side shows the picture once. Its lower edge lies on the lower edge of the side.
- **Without `repeat_m`** a mesh with coordinates uses them, and one without them gets a picture for each metre.
- **What is there?** `material.list` answers each material as `material.set` takes it, plus the textures that are missing. `texture.list` says size, memory and who uses a texture. A texture that a material uses can't be removed.
- **Everything can be undone,** and is part of the saved game. The game file holds the path and the hash of a picture, not the picture itself, so keep the files beside the game. A file that has changed since is reported instead of drawn.

### Models

`project.import_mesh` keeps the textures of a `.glb` file. Its answer lists as warnings what the file uses and the engine doesn't show. A file that *requires* an unknown extension is refused, with its name.

- Read are colour, normals, roughness and metal, occlusion and glow with their factors, both sets of coordinates, `alphaMode`, `doubleSided`, repeat, mirror and clamp.
- Extensions: `KHR_texture_transform`, `KHR_materials_emissive_strength`, `KHR_materials_unlit`.
- Pictures have to be inside the `.glb`, as PNG or JPEG.
- **Tangents** come from the file. If it has none, they are calculated from the positions and the coordinates of the normal picture; see [below](#tangents).

### On voxels

A `look` of `voxel.set_material` takes:

| Field | |
| --- | --- |
| `material_slug` | a material of the game, or a built-in one, for faces that were always outside |
| `inside_material` | the same for faces that something uncovered. Without it, broken places show the mean colour of the outside, a little paler |
| `repeat_m` | goes before the one of the material |
| `color`, `inside_color` | tint them |
| `roughness`, `metallic` | go before those of the material, on the outside only |

The pictures are fixed to the volume, so a piece keeps its part of the pattern while it falls and turns. `pattern` means nothing for a material of the game, and voxels are never see-through.

**What counts as broken?** Whatever an explosion, a blow or a load takes away uncovers the inside. What you carve yourself with `voxel.edit` doesn't: a window that you cut has the outside's surface. After the first break the volume remembers what it was, so from then on everything that is taken away uncovers the inside, and what you fill up again shows the outside.

### If it looks wrong

| You see | Try |
| --- | --- |
| everything dark | there is no light. Add an entity with the component `light` |
| one plain colour | `render.screenshot` names the texture in `missing_textures`, with the reason |
| bumps that look like dents | the picture is made for DirectX: turn its green channel over |
| metal that is black | metal shows what is around it. Give it light and a sky, or a lower `metallic` |
| a picture that is much too large or small | `repeat_m` |
| a pattern that doesn't go on round a corner | that is how it is laid: each side has its own place in the picture. For a pattern that goes round, use a model with coordinates |
| glass that is solid | `"alpha_mode": "blend"` besides `alpha` |

## How it works

| Part | Where |
| --- | --- |
| Reading PNG and JPEG with limits | `texture_file.blood` |
| A texture, its levels, tables of light | `texture.blood` |
| Reading a texture at a place | `texture_sample.blood` |
| Materials and the store of textures | `surface_material.blood` |
| Coordinates, normals and holes on triangles; glass | `soft_mapped.blood`, `soft_layers.blood` |
| Pictures laid along three axes | `soft_coat.blood`, `voxel_coat.blood` |
| Materials and tangents of a `.glb` file | `glb_surface.blood`, `mesh_tangents.blood` |
| The GPU's tables, draws and shaders | `gpu_textures.blood`, `gpu_glass.blood`, and `texture_shaders.blood` in `cabal_metal` |
| How a volume was built | `built.blood` in `cabal_voxel` |
| Methods, state and files | `surface_state.blood`, `surface_library.blood`, `rpc_surface.blood` in `cabal_runtime`, `surface_files.blood` in `cabal_host` |

Files without a package are in `cabal_render`.

### No shimmer

A pixel far away covers hundreds of texels. Reading one of them makes a picture that flickers when the camera moves.

- **Levels.** Each texture has copies of half the size, a quarter and so on down to one texel. An odd side is divided so that every texel counts equally.
- **Footprint.** A pixel is a parallelogram on the picture. Its short side chooses the level, between two of them it blends, and along the long side up to 8 places are read. So a floor seen at a flat angle stays sharp.
- **Colours are averaged as light,** not as sRGB numbers, and weighted with their alpha if they have one.
- **Normals are averaged as directions.** The more they differ, the shorter their mean. The fourth byte keeps that loss, and it is added to the roughness: a rough wall doesn't become a mirror in the distance. Only losses at least three texels wide count, or each rivet would get a bright ring.
- **Holes keep their size.** The cutoff of a mask is fitted for each level, so that leaves don't vanish in the distance.

### Tangents

A normal picture needs to know which way it lies on the surface. If the file has no tangents, `mesh_tangents.blood` calculates those of [MikkTSpace](http://www.mikktspace.com), as glTF asks. One rule differs: corners share a tangent if they have the same place, normal and coordinates and their triangles aren't mirrored against each other. MikkTSpace also wants them to be connected by edges, which only matters where two sheets touch in one corner. Laid pictures need no tangents, because the axes are known.

### Laid along three axes

The strongest part of the normal chooses the side, one of six, without a blend between them. On upright sides the picture stands with its foot at the lower edge. On a mirrored object the picture is mirrored too.

### Glass and holes

The nearest solid surface of a pixel lies in the visibility buffer. Blended surfaces before it are kept in a list, at most 8 for each pixel, and laid over it from the farthest to the nearest. If there are more, the farthest are left out. Light treats glass as solid where it covers at least half, so its shadow has a hard step there.

### Inside or outside?

A face of a voxel is inside exactly if the voxel that once lay before it was solid when the building was whole. So at its first break a volume keeps a copy of its voxels, and every piece refers to that copy with its own place in it. The copy shares all chunks that haven't changed.

- It is kept only in games that need it: with an `inside_material`, or a material of the game on voxels. Only then is it part of the hash and of the saved game. Nothing in the physics reads it.
- The damage of a voxel would cost nothing, but says something else. After the charges of the mill's kind, only 11% of the uncovered faces belong to a damaged voxel, and voxels at the front of a wall are damaged too.
- If all copies together would be larger than a voxel world may be, new breaks fall back to the damage.

### On the GPU

Small pictures from an M4 Max are [near the software's](gpu-renderer.md#checks): 0.54 % off for models and 1.24 % for voxels, where the textures themselves change 19 and 18 %. The mill with textures, coming down at 1920 × 1080, takes 7.0 to 7.2 ms of GPU time, about as much as without them.

- **Textures are plain buffers,** and the shader reads and mixes the texels itself with the arithmetic above. The sampler of the hardware would be faster, but no two makers filter alike, and nothing could be checked without a GPU. A slanted, bumpy surface can cost 64 texels for each picture. In the mill it is fast enough; a wall that fills the picture at a slant hasn't been measured.
- Only textures of materials that are shown are sent. A gap that a removed one leaves is closed before the buffer grows.
- Surfaces with holes have pipelines of their own, because a shader that can drop pixels makes the hardware draw hidden surfaces too.
- Glass is sorted by object, not by pixel. Objects that reach into each other can come out in the wrong order.
- The measurement of [rays](gpu-renderer.md#rays-through-voxels-a-measurement) knows only mean colours.

### Open for compression

A texture has a `format`, and so has its row on the GPU. Only `rgba8` exists. Blocks (BC5, BC7) need a new way to read one texel; everything else stays.

## What it costs

Measured on a Mac with an M-series processor while other programs ran (load average 9 to 12), release build, best of 5.

| | |
| --- | --- |
| The mill with brick, planks and iron, compared with plain colours, 1280 × 720 | 1.15 to 1.37 times as long with 1 thread, 1.10 to 1.29 times with 8 |
| Memory of a texture | 4 bytes for each texel and a third more for the levels: 0.35 MB for 256 × 256, 1.4 MB for 512 × 512, 22 MB for 2048 × 2048 |
| From a JPEG of 2048 × 2048 to a texture | 45 ms, 65 to 85 ms if it is progressive |
| Shiny metal | 35 to 40% more for the whole mill if its iron were smooth, with or without pictures, because of the mirror rays |

## Limits

| | |
| --- | --- |
| Picture file | 64 MiB, 4,096 texels on a side |
| Textures and materials of a game | 512 each |
| Textures and materials in memory, with those of models | 4,096 and 16,384 |
| Memory of all textures | 1 GiB |
| Names | 200 bytes |
| `repeat_m` | 0.01 to 1,000 |
| Glow | 10,000 in each colour |
| Blended layers of a pixel | 8 |
| On the GPU: texels, glass parts in a picture, voxels as built | 512 MiB, 4,096, 256 MiB |

**Refused:** JPEG with 12 bits, CMYK or arithmetic coding. Baseline and progressive work. The orientation in EXIF and colour profiles are ignored.

## Open

- **GPU coverage.** The [Metal checks](gpu-renderer.md#checks) cover small pictures of textured models, textured voxels and posed figures. They do not cover every material and animation combination.
- **Compressed textures** remain unsupported.
- **Pictures and `tx.batch`.** Files are read after a batch. A picture taken in the same batch as the first `material.set` that needs a texture doesn't have it yet, and says so.
- **Clear coat, transmission and the other extensions** are drawn as plain materials, with a warning.
- **Two models with the same picture** keep it twice.

## Checks

| Check | What it compares |
| --- | --- |
| `scripts/check_texture_shader.py` | the text of the shaders, run as C++, with the software renderer on the same places: colours at most 0.00006 apart, holes, sides and inside faces exactly alike |
| `cabal_bench pictures --only textures`, `--only voxel-textures` | the software renderer with the path tracer |
| `scripts/check_determinism.py` | 27 answers about textures and materials, with 1 and 8 threads. CI gets the same on Linux |
| "no broken texture file does harm", "no broken model with pictures does harm" in `cabal_render` | what the readers make of damaged files |
| Khronos sample models | 14 were drawn and compared by eye with the pictures that come with them |
