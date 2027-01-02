# Spec: GPU renderer and player

**Status:** stages 1 and 2 are done on a Mac, behind `cabal screenshot --gpu-experimental`, and buildings of voxels are drawn. Stage 3, the window, opens and draws on a display, but nobody has played in it yet; [what is still open](#what-is-open) before it counts as done is listed. **Why:** no Cabal game can be played at 60 frames per second with the engine's own drawing.

## Decisions

1. **One scene, two renderers.** Both take the `SoftScene` that `render_extract.blood` builds. A GPU picture must look like the software picture of the same scene, which makes the software renderer the reference for tests. [Bounced light](#bounced-light-in-a-frame) is checked against the software renderer in traced mode. The same scene with `IndirectLight.Open` measures how much the effect changes the picture.
2. **A thin driver below, everything else in Blood.** What a frame does is flat data, a [list of passes](#a-frame-is-a-list), which Blood builds and checks. `cabal_metal` holds the driver, one Objective-C file that runs such a list with Metal 4, and the shaders. Blood allows native code only from a program's `main`, so the command line draws with the GPU and the engine and its servers never do.
3. **The simulation never waits for the GPU and never reads from it.** Drawing can't change a result, so determinism is untouched.
4. **`render.screenshot` always uses the software renderer.** It works on servers, and its pixels are the same everywhere. GPU pixels differ between devices, so they are compared with a tolerance and never hashed.

## Stages

1. **Offscreen on Metal.** Instanced opaque meshes, depth, metal/roughness shading, sky light, up to 32 lights, tone mapping. *Done.*
2. **Shadows and anti-aliasing.** 4× multisampling and [shadow maps](#shadows). *Done.*
3. **[The player](#the-player).** *Runs in a window. Nobody has played in it yet.*
4. **[Textures and transparency](textures.md#on-the-gpu).** *Done; [the table below](#checks) says how near the pictures are.*
5. **Linux and browsers** through WebGPU. The shaders move to one source at that point.

## A frame is a list

`FrameList` (`frame_list.blood`) names the buffers and textures of a frame, what is uploaded, and its passes in order: draw, compute and copy, each with everything it reads and writes. No type of Metal appears in it, so another driver could run the same list.

`plan_frame_list` (`frame_plan.blood`) refuses a list that can't be right and says which pass has to change: something is read that nobody wrote, an index or a size is out of range, a pass reads what it writes, a limit is passed. From a list that is right it works out who has to wait for whom, and which textures of the frame can share memory. `FrameRecorder` runs a list without a GPU and keeps what the buffers would hold. CI tests with it, and `render.plan` tells any agent what the frame of its game would be.

`GpuDevice` (`cabal_metal`) runs a checked list. It compares the slots of each pipeline with what the compiled shader really uses and keeps the time of each pass. `run` waits for the frame. `send` hands it over and goes on, with up to three frames on their way; each has its own copy of what is uploaded and of the answers that the processor reads. Buffers that only the GPU writes lie in the same memory for all frames, because each frame waits for the one before it. `GpuDevice` gives memory back that is more than twice as large as a frame needs, as after the first uploads of a game; up to 8 MiB always stay. `finish` waits for the oldest. A buffer or texture that is no longer needed stays until the last frame that uses it has ended.

- **A frame that fails or takes longer than 5 seconds ends the use of the GPU** in this program. Every later call answers with the same error, and nothing is tried again.
- **Only one Cabal program at a time gets the GPU.** The next one says after a second that it waits and gives up after eight. The lock is a file that the system frees when its owner ends, however it ends (`turn.c`).

## Tables that stay

`GpuScene` (`gpu_scene.blood`) keeps meshes, materials and instances on the GPU. `show` compares a scene with what is there and sends the difference: an unchanged scene sends 0 bytes, a thing that moves sends its row of 128 bytes. If light [bounces](#bounced-light-in-a-frame), the next `place_light` also sends the rows of the scene's tree that changed. Things that turn up twice, such as equal meshes and materials, are there once. Positions are split into two numbers of 32 bits, so that something 4,700 km from the middle of the world is still drawn in its place.

[The interface](interface.md) is one more draw at the end of the last pass, over the finished picture. In pictures from a GPU no colour is off by more than 1 of 255 ([checks](#checks)). `scripts/check_interface_shader.py` compares its shader with the software renderer on the processor, `scripts/check_texture_shader.py` does so for [textures](textures.md), and `scripts/check_skin_shader.py` for [figures](#figures). `scripts/check_shaders.sh` compiles every shader with Apple's compiler. Where that is missing, clang++ reads them with a stand-in for Metal's library, which finds wrong names and types but proves nothing about a GPU.

Which things a view sees is decided on the GPU, for the camera and for each shadow map: one pass finds the visible instances in groups of 64, one counts them, one lists them, and the draws take their counts from that list.

| Limit | |
| --- | --- |
| Instances | 1,000,000 |
| Materials | 65,536 |
| Meshes, and parts of them with a material of their own | 8,192 |
| Lights | 32 |
| Vertices with joints: kept, and moved in one picture | 2,097,152 and 1,000,000 |
| Joints of all figures in one picture | 262,144 |
| Passes of a frame | 256 |
| Texels, parts of glass in one picture, and voxels as built | 512 MiB, 4,096 and 256 MiB |
| Clusters of voxel faces that are kept, and in one picture | 524,288 and 131,072 |

What is beyond a limit is left out, and a warning in the picture's result says what.

## Figures

A mesh with [joints](models-and-animation.md) is kept once, as in its file, with four joints and weights for each vertex. Each figure has a row of 48 bytes for each joint that moves its mesh. The vertex shader mixes them and bends the vertex, for the camera, for the shadows and for the picture of ids. A figure that moves sends these rows and its own row, one that stands still sends nothing, and many figures of one mesh are one draw. Culling uses a sphere around the bent figure. Patterns and pictures that are measured in metres stay on the skin where they are in the file.

The passes that draw don't share bent vertices: each bends them again. Rays need them in a buffer, and passes of their own [write them there](#rays-through-a-whole-scene) once for each new pose.

`scripts/check_skin_shader.py` runs the vertex shaders and the lookup of patterns on the processor, with the tables that the driver would send, and compares them with the software renderer: 16 figures with 5 or 20 joints, some mirrored, some at rest. Places agree within 0.02 mm. On a GPU one figure in two moments of a step was drawn, [as in software](#checks). How long many figures take there isn't measured.

## Voxels

`GpuVoxels` (`gpu_voxels.blood`) keeps the bricks of all volumes and the faces between voxels and air, in clusters of up to 64 faces. It follows a `VoxelGeometry`: after an explosion it sends the chunks that changed, and 8 bytes for each cluster behind the first one that changed in the picture's list. The GPU drops clusters outside of a view and faces that look away. The pixel shader finds its voxel in the bricks and calculates the material's pattern as the software renderer does. Voxels cast and receive shadows like everything else.

There are no coarser versions for the distance yet. 144 mills in one picture, 61,000 clusters, take 8 to 22 ms.

## Ground

[The ground](../ARCHITECTURE.md#ground) stays on the GPU as a table (`gpu_ground.blood`): the heights, the normals and layers in up to 16 sizes, and for each corner the height from which on it sees the sun. A picture sends a list of the patches that the camera, each shadow map and each chip placement map see, 8 bytes for each, and the vertex shader finds the corners in the table. Their fineness is that of the software renderer, with quads about 8 pixels wide instead of 12. A corner on the edge of a patch that has moved wholly to the coarser ground goes to its neighbour, so that no crack is left.

| 1 km² with a cell per metre, hills of 30 m, seen from 25 m above them at 1920 × 1080 | |
| --- | --- |
| Sent once | 19.1 MB |
| Sent for each picture | 38 KB, of which 33 KB are for the three shadow maps of the sun |
| Sent when the sun moves | 4.0 MB |
| Triangles for the camera | 74,000 |
| Triangles for the three shadow maps together | 527,000 |

The shade of hills on the ground comes from the table and reaches as far as the ground does. Other things get it from the shadow maps alone, so far things stand in the sun behind a hill. GPU rays for bounced light and mirrors skip the terrain. The ground shader uses direct light and sky light. The ground has never been drawn on a GPU. `scripts/check_ground_shader.py` runs its shaders on the processor: they find the corners, looks, shade and layers that the software renderer finds, and the edges of neighbouring patches are the same to the bit.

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

## Rays through a whole scene

The software renderer's bounced light and mirrors ask two things of a ray: what it meets first, and whether anything stops it. `walk_world` in `trace_shaders.blood` answers both in a shader, for everything that a scene can hold: boxes, balls, capsules, cylinders, cones, planes, squares, meshes and volumes of voxels, turned and stretched. Glass and gratings of which light passes more than half don't stop a ray.

- **Trees, no hardware.** The scene's tree over all things is the one that the software makes for each picture, and each mesh brings its own. `gpu_ray_world.blood` puts them into tables and sends only rows that changed. The places are relative to an anchor that jumps in steps of 32 m, so that a camera that moves sends nothing, and a scene 100 km from the origin has the same numbers as one near it, to a hundredth of a millimetre.
- **Figures with joints are met in their pose,** as in software. Their triangles and trees change with every picture, so kernels in `bend_shaders.blood` make them, before the first ray of a frame, and only when a pose, a place or a mesh changed.
  - They bend each triangle with the matrices that the vertex shader uses too. The tree is the mesh's own, and only its boxes are fitted anew.
  - The software fits a tree from its leaves to its root. Threads on a GPU can't wait for each other like that. But the triangles under a node are neighbours in the table, so every eight neighbours get a box, then every eight of these, and so on. A node takes the few boxes that cover its triangles exactly.
  - The results lie behind the meshes in the tables that rays read, so nothing else in the shaders knows of figures.
  - All figures together may have 1,048,576 triangles. Light passes by those beyond that, and the frame has a warning that says how many.
- **Checked without a GPU.** `scripts/check_ray_shader.py` runs the shader's text on the processor, along about 118,000 rays through 17 scenes: from the camera, from the surfaces that it sees, and from anywhere, inside of things too. All but one meet the same thing at the same distance as the software's rays. That one passes an edge. Of 13 others that meet two things at the same distance, the shader names the other one. Shadows agree for every ray. 25 faults put into the shader on purpose were all found.
  - One scene has eleven people of two kinds in poses, among them a mirrored one, a giant and a dwarf. The check also looks at each triangle and box that the kernels made for them: every triangle is there once, and every box holds what is in it and is hardly wider.
  - Of 42 faults put into these kernels, 40 were found. Of the other two, one only changes the order of triangles, and one leaves out the slack for rounding.
- Not known yet: how fast it is on a GPU, and how long the tree takes for each picture of a large scene.

**What a ray of light finds at its end** is the next part, `follow_light` in `light_shaders.blood`: the light that leaves the place that it meets, how much of other light that place throws back, or the sky. It has the lamps with their shadows, glowing things, models with their normals, materials, voxels inside and outside of what they were built as, and the haze on the way. As in software, light goes by things with holes that cast no shadow, such as flat clouds, and a lamp's own glow doesn't count a second time. `gpu_ray_looks.blood` keeps what things look like in tables beside those of the trees, and sends what changed.

- **Colours are means.** The shader takes the mean colour, roughness and glow of a material, where the software looks at the place in its picture or pattern, and at each voxel, no two of which are quite the same. A single ray can differ there; the sum of many should not.
- **Checked without a GPU,** like the rays: `scripts/check_light_shader.py` follows about 222,000 rays through 29 scenes and compares them with the software's.
  - *Where they end:* one ray ends elsewhere. 40 end at the right distance, but light would go on from a point more than a millimetre away, or pass over another thing.
  - *Ray by ray,* in the 25 scenes without pictures and patterns: the light has to agree within 1 %, among voxels within 18 % because of their colours. 3 rays don't. What is thrown back differs for 27.
  - *Together,* the light of each scene's rays agrees within 0.4 %, and within 2 % in a scene made of nothing but patterned coats. The check allows 3 %.
  - 69 faults were put into the shader on purpose and 67 were found. The other two leave out a test that others seem to make unnecessary; no scene shows a difference.

**How light goes on from there** is the third part, the kernels in `cell_shaders.blood`. Following every ray further would take too many rays, so ends that lie near each other on the same surface share a patch, a *cell*, of at most 4,096. Each cell sends 16 or 32 rays of its own, whose ends belong to cells again, and seven passes over these links let light bounce as often. What would come after that is estimated.

- **The same bits every time.** Threads of a GPU come in any order, so a cell isn't founded by the first ray that gets there but by the one with the lowest number, in four rounds, one for each kind of place that a cell may take. The check runs every kernel with its threads forwards, backwards and shuffled and wants the same bits.
- **Light doesn't leak.** Two ends share a cell only if a ray between them meets nothing, so the two sides of a thin wall never do. An end that gets no cell has the light that falls on it from lamps, but none that bounced before.
- **The dust in the air** dims light between places too. For that a frame sends a tree of balls, one for each of its at most 256 puffs, as the software does. A tree of 600 balls takes the processor 0.13 ms. Frames without bounced light don't make it.
- **Checked without a GPU:** `scripts/check_cell_shader.py` starts with the rays of the software's probes in the same 30 scenes, about 976,000. They found about 14,100 cells.
  - *Who shares a cell:* at most 26 rays of a scene are in another cell than in software.
  - *The light in the cells* agrees within 0.1 % for each scene as a whole. The scene of patterned coats is 1 % off, because the shader takes mean colours.
  - *Everything together,* from the first ray to the last bounce, agrees within 0.5 %. The scene of patterned coats is 4.5 % off.
  - Too few places for cells do no harm: nothing is written outside of the tables.
  - 90 faults were put into the shader on purpose and 83 were found. Of the other seven, four change nothing that a picture could show, two matter only if two different places get the same 32-bit number, and one only in thicker dust than any scene has.

**Where the rays start and how pixels get the light** is the fourth part, the kernels in `probe_shaders.blood`. It works like the software's: *probes* lie on what the picture shows, one in each tile, and up to eight further ones where a tile shows more than one surface, at most 1,024 in all. Probes near each other on one surface share what their rays found, also around a bend, such as that of an arm. Where few of all these rays find light, those of the tiles spread it further among themselves. A pixel mixes the probes of the four tiles around it, 36 at most. Each counts the less the further it lies from the pixel or its surface and the more it faces elsewhere, and nothing any more where its tile drops out. So no edge of a tile shows.

- **The shaders look ahead with rays,** 69 for each tile, because they need the places before the picture is drawn. They see through glass and holes to what is behind.
- **No ray for each pixel.** The software asks with a ray whether a pixel sees a probe, where a tile shows more than one surface. It asks the probes that count most first, and leaves out the rest once they make up less than 2 %. For two million pixels even that is too much. Here 64 places of a tile ask, and a pixel goes by the four around it. They ask only where a wall may matter: rays between the probes of neighbouring tiles find out where one stands.
- **So light can get through a thin wall where a gap is narrow,** less wide than about two of those places, which are 6 pixels apart in a picture of 1920 × 1080. In a picture of 960 × 540, where they are 3 pixels apart, 29 of 4,263 pixels are more than a tenth off around a row of boards with gaps of eleven pixels.
- **Checked without a GPU:** `scripts/check_probe_shader.py` runs every kernel in 31 scenes, with 28,520 tiles.
  - *The places:* 31 of the tiles' probes and 169 of about 5,900 further ones lie elsewhere than in software. Most of these differences come from edges that a ray meets or passes by a hair.
  - *The light that probes share* is the same for the same rays.
  - *The walls* that rays between probes find stand in the same places, if the probes are the same.
  - *The pixels,* 90,457 of them: 66 are more than a tenth off, 29 of them around the row of boards. There a pixel is 1.1 % off in the mean, and the scene has 0.6 % less light. In all others a pixel is at most 0.3 % off in the mean, and the light of the scene 0.14 %.
  - *Everything together,* from the first ray to the pixel: the light of each scene agrees within 0.3 %, and that of a single pixel within 1 % in the mean. Around the row of boards it is 0.6 % and 1.2 %, and in the scene of patterned coats 2 % and 4 %.
  - 62 faults were put into the shader on purpose and 55 were found. Of the other seven, two back each other up, so that leaving out one of them does no harm, and five make no difference in any scene. That was before probes shared around bends. Of 52 faults in what came with that, 45 were found. Of the other seven, two change nothing at all, and five change a few pixels by less than the check allows.

**What shiny surfaces mirror** is the fifth part, the kernels in `mirror_shaders.blood`. It works like the software's: the picture is divided into blocks of one to a few pixels, and each block on a shiny surface sends a ray, up to three surfaces far, whose light comes from the cells. Up to 16 rays go from a block without neighbours like it, so that small rough things aren't speckled. Neighbours on the same surface share what they found, the more the rougher it is. Where a sharp mirror shows an edge, each pixel sends a ray of its own.

- **Few enough rays.** At most 65,536 blocks and 98,304 rays. The blocks are as small as that allows, 1 pixel where little is shiny and 3 where most of a small picture is.
- **A cell isn't seen as a square patch.** A mirror ray takes the light between the cells around the place it met.
- **Checked without a GPU:** `scripts/check_mirror_shader.py` follows about 14,200 mirror rays through 33 scenes and compares them with the software's one by one. It also compares, for 500 pairs of blocks and of rays, whether they count as alike.
- **Known differences from the software:**
  - A picture or pattern on a thing has its mean look in a mirror, and such a thing is shiny or not as a whole.
  - Mirror rays start without the bumps of a normal picture.
  - The picture draws a ball as a mesh, while a ray meets a true ball. So reflections of round things lie a little elsewhere at their rims.
- **Not in mirrors:** chips, dust and haze, as in software.

## Bounced light in a frame

`GpuScene.frame` lists these kernels in 71 passes before the picture, 102 with haze, and up to 8 more after figures moved, and the last one packs what pixels need into one buffer, because the shaders of surfaces have a single slot left. `gpu_bounce.blood` has the list. [Small pictures on Metal](#checks) verify the result. At 1920 × 1080 the kernels for bounced light and mirrors took an M4 Max 2.9 to 6.0 ms in [seven games](#checks), and those for [the light of the air](#light-that-the-air-throws-back) another 1.9 to 3.7 ms in the two that have haze. That was before probes shared around bends. Since then `tie_probes` finds which probes belong together and `hide_probes` which of them a pixel doesn't see. They took [another 4.4 ms in `load_bearing` and 2.0 ms in `first_light`](#checks), before the next point changed them.

- **A ray for each thread.** Threads of a GPU run in groups, and a group is done when its slowest thread is. `tie_probes` followed up to 23 rays in one thread, and a group took up to 6,700 steps through the trees of the scene where no single ray takes more than 164. Now `pair_probes` lists the pairs of probes that need a ray, each of them once, and each thread of `tie_probes` follows one ray. That is half the rays. `hide_probes` followed up to 40 in one thread, and a group took up to 5,000 steps. Now `ask_probes` lists them for it, in two rounds: looks at the picture that see hardly any of the probes that match them ask about the others too. The slowest groups of the two rounds take 362 steps together at most. What pixels read has the same bits as before, counted and compared on the processor in two pictures each of `load_bearing` and `first_light`. It hasn't run on a GPU yet.
- **When a picture has it:** with `SoftRenderOptions.indirect = .Traced`, which is the default, with shadows, and after a call of `GpuScene.place_light`. Without it, surfaces have the light of the sky as if nothing stood in its way.
- **`place_light` is a call of its own** because it needs the meshes, which belong to the engine. A window draws on while a long call holds the engine. Its light then finds things where they were placed last; the camera and the lamps are up to date.
- **What it costs the processor:** nothing when only the camera or a lamp moved. When a thing moved, all of them are placed anew: 0.12 ms for the standing building of `load_bearing`, and 0.33 ms for its 721 things in the worst moment of the collapse. That grows with the number of things.
- **Too much for the tables:** then the picture has the light of the sky and a warning that says which limit was reached.
- **Only the first 32 lamps** give bounced light, like the direct light of a frame.
- **Checked without a GPU:** `scripts/check_light_frame.py` takes the frame's own list for 38 scenes at 960 × 540, as a driver would get it, and runs all its passes on the processor, with buffers of exactly the sizes in the list and garbage in what nobody wrote. The compiler's address sanitizer stops at the first byte beside a buffer.
  - No pass reads or writes beside a buffer, and three orders of the threads give the same bits.
  - The light at 113,000 pixels differs from the software's by 0.20 % for an average scene with plain surfaces and by 1.1 % in the worst, the row of boards. For patterned coats it is 4 %.
  - What 43,000 pixels mirror differs by less than 2 % in the mean of each scene with plain surfaces, and by 3 to 4 % where the mirror or what it shows has a pattern. The same 1,646 of 1,651 blocks send a ray for each pixel. Of these pixels, 14,500 in all, 431 are more than a tenth off, all of them in the scene of balls and tubes.
  - The probes are where the software puts them, but for 86 of 7,014 further ones at edges.
  - 220 faults were put into the list on purpose, such as a pass that is missing or two buffers that change places, and 181 were found. Of the others, 28 start half of the threads, where a frame starts enough for full tables and these scenes don't fill them. The rest leave out late rounds that find nearly nothing, swap passes that don't touch each other, or shorten tables that are far from full.
  - 73 faults were put into the passes for mirrors, and this check and `check_mirror_shader.py` found 69. Of the other four, two only send rays that nobody needs, one changes nothing in these scenes, and one leaves out a single tile.

### Light that the air throws back

In haze, air gets light from the sky, from walls and from other air, and sends it on to the eye and to surfaces. Without haze a frame has none of these passes. The kernels are in `glow_shaders.blood` and do what `air_light.blood` does in software:

1. Find how far the picture's columns of air reach, and where they leave a building through an opening.
2. Place up to 642 points in that air, and send 160 rays from each.
3. Let light go from point to point, and from there to the surfaces and back, twice.
4. Write a table with nine depths for each of 9 × 5 columns, or fewer in a narrower picture. The haze in the picture and the probes read it.

`check_light_frame.py` compares this for the nine scenes with haze, five of them made for it: a room with a view into haze, the same with a wall outside, dust between two suns, banks of fog, and lamps in thick fog.

- What haze adds to the picture differs by at most 0.2 % in the mean of a scene, and what it sends to surfaces by 0.3 %. Single columns of the table are up to 1.6 % off. The largest differences are where an opening is seen, because the shader looks at every second pixel for the farthest thing and the software at all of them.
- `check_air_shader.py` compares how the picture's haze reads the table with a sum in small steps: 0.2 % off in the mean, 1 % at worst.
- 96 faults were put into these kernels on purpose. The two checks found 87. Five of the others change no result. Four are too small to see in these scenes: which of two equally far things counts, a test that saves work, and two about which ball of dust a ray asks when several are in its way.
- For each sun a ray asks one ball of dust, chosen by chance, where the software asks all. The mean is the same.
- **Dust doesn't get the light that other dust turned aside,** as in the rest of the GPU's picture. The software has it.

## The player

`cabal play GAME.json [--project DIR]` opens a window. [The architecture](../ARCHITECTURE.md#playing-in-a-window) says how its parts fit.

- **Time.** The simulation runs at 60 ticks per second, whatever the display does. Pictures lie between the last two ticks. A computer that can't keep up gets a slower game: at most four ticks between two pictures, fewer when ticks are expensive.
- **Input.** `controls` in the game file maps keys, mouse and gamepad to inputs: `{"input": "move_x", "control": "d", "value": 1}`. `sim.set_controls` sets it, refuses unknown names with a list of the right ones, and `sim.list_controls` tells what is in force. Keys mean places on the keyboard, not letters. A game without a mapping gets one from the names of its inputs, and the keys 1 to 9 for names that nobody knows.
- **Menus.** Escape opens the window's own menu, and the game stands still behind it: go on, start again, volume, quit. "Start again" loads the file as it is now, so a version that an agent saved meanwhile counts, and what wasn't saved is lost; the menu says so when there is something to lose. A file that can't be loaded changes nothing. F1 shows the times of the pictures and the last error; without it an error stands at the lower edge for 8 seconds. While a long call has the game, menu and numbers stay as they are.
- **Buttons of the game.** A click presses the button on which it began and ended. With the focus on a button, arrows, the gamepad's cross or its left stick choose, and Enter, Space or A press. A button with `focus` gets it by itself, and the mouse is free as long as it is there; Tab gives the focus otherwise. `--press enter@10:11` presses the button that has it.
- **Agents.** `--http PORT` serves the same API as `serve --http`, with the same token and the same rules about who may write. Calls run between ticks. A long one holds the game but not the window, where the free camera still moves. While a transaction is open the game stands still, for at most 10 seconds.
- **Recording.** `--record FILE` writes a file that `cabal replay` plays to the same hash. Before it has more commands than fit, it is saved and the game goes on without it. `--replay FILE` plays such a file with pictures, in a window, with `--hidden` or with `--no-gpu`, and exits with 1 unless it ends with the recorded hash. With `--bench` it measures the whole recording. A file that is damaged or begins with another game is refused before anything starts.
- **The window.** At most two pictures are on their way to the display, because each one more would show a key later. A hidden window draws nothing, a new size or another display counts from the next picture, and after the computer slept the game goes on where it was. After a failed frame the window closes with a message. A computer without Metal 4 or without a display plays without a window and says so.
- **Measuring.** `--bench OUT.json` writes the best, median, 99th percentile and worst time of each part of a picture. `gpu_passes` says what each pass of the GPU added, and what it added in the slowest twentieth of the pictures. `pipelines_after_first_picture` counts the pipelines that the driver made later than that, and is missing where no GPU drew. `--section NAME@FROM:TO` also gives all of these times for the pictures of some ticks alone, up to 32 times; sections may overlap. `--hidden` draws to a layer that isn't on any display, `--no-gpu` draws nothing, and `--pace N` takes N pictures a second by the clock instead of as many as possible. Those two are silent unless `--pace` is given. `--press NAME@FROM:TO` holds a key or an input inside the program, never in the system, from the same tick on at every pace.

### What is open

`scripts/gpu_runs.py` has the runs in their order, and [Checks](#checks) has what they gave. Not measured:

- A window that a person can see: that it takes keys, mouse and gamepad, and gets through a new size, another display and sleep. So far a program pressed the keys. On 2026-12-25 four windows drew behind others, which covered them, and a fifth drew in front for ten seconds while the mill came down: 839 of its 847 pictures got to the display, which shows 85 a second, and none was late.
- **A key that takes four pictures.** In that window 16 keys were pressed. Ten were on the display after 34 ms, which is three of its pictures, and six after 46 ms, which is four. The goal is three. A tick every 16.7 ms and a picture every 11.8 ms don't keep in step, and pictures lie between the last two ticks, so some keys wait longer.
- An hour of drawing without growing memory. Without drawing it doesn't grow.
- **A window with the passes of today.** The windows above are from 2026-12-25, before bounced light, mirrors, terrain and chips. On 2027-01-01 the games ran on a hidden screen only; the stages `front` and `windows` haven't run since.
- **A game with terrain.** None of the seven in the list has any.
- **`load_bearing` from its beginning to its end on a quiet computer.** The one play at 1920 × 1080 shared the computer with another program, so its times say nothing about the budget.
- **`load_bearing` as fast as possible.** All of its runs on a GPU took 60 pictures a second. [One such run](#checks) would show whether that makes its pictures dearer.

### What happens before a game begins

What takes long belongs into the first picture, because the clock of the game starts once that has been sent:

- **Patterns of materials** are painted in blocks of 32 rows by the `Painter`, on several threads and with the same bits for any number of them. `orb_run` has five such materials. On one thread they took 340 of the 395 ms until its first picture; now that is there after 100 ms.
- **The pipelines for dust and chips** are in the first frame of a window that shows voxels. The driver makes a pipeline when a frame first lists it. Before, that was when the first wall fell, and once a picture took 103 ms there, 98 of them for sending it. In the five collapses since, no picture took more than 31 ms to send, and that one was the 311th, long after the first dust. That is no proof, because macOS keeps pipelines that it has made once.

Pipelines for glass and for materials with holes are still made when the first such thing appears.

## Shadows

The software renderer traces a ray per pixel and light. The GPU draws the scene once from each light instead and keeps the depths, 2048 × 2048 per map. `gpu_shadow.blood` calculates the maps:

- A directional light gets three: around the near, the middle and the far part of what the camera sees, to a distance of 256 metres or more. They move in whole texels, so shadow edges don't crawl when the camera moves.
- A spot light gets one, a point light six, one for each side of a cube.
- A picture has at most 12. Lights that come after that shine without shadows, and a warning names them.

The shader reads 4 × 4 texels around a point and compares each with the depth that the lit surface itself has at that texel. So a slanted surface doesn't shadow itself, and the shadow stays where it belongs: in the example game its edge is at most one pixel row away from the ray-traced one. Edges are soft over about three texels. Far away, where a texel is large, that shows as a slightly darker row of pixels where a wall meets the ground.

## Dust and chips

Three more passes draw the dust of what broke, at half the size of the picture or less, and only when there is some. On a GPU they have drawn small pictures, which are [close to the software's](#checks), and the mill coming down on a hidden screen; [the spec for effects](effects-and-weather.md#on-the-gpu) says what they do and what was checked. Since then the second of them looks into the sun's shadow maps where a game has haze, and takes the light from around and the haze in front of the dust from the tables of the air. Both have run on a GPU, in the tests of a dusty gate and in games on a hidden screen, on 2027-01-02. In `first_light` at 1920 × 1080 the second pass took 4.5 ms, and 1.4 ms before. Since then it [does the same with less work](effects-and-weather.md#on-the-gpu), which hasn't run on a GPU yet.

The chips of what broke are placed by one pass of the GPU, on up to four maps of the ground of 1024 × 1024 that are drawn before it, and then drawn like everything else. The placement maps include terrain and its holes. They clip surfaces above the landing range so a roof cannot catch chips falling below it. The house test [compares the chip spray on Metal](#checks) with the software renderer. The terrain placement maps still need a hardware test.

[Loose rubble](rubble.md) uses ordinary box instances for its fragments and flying chips. The volume row carries a loose flag in word 18. The shader uses it to shade the broken material without wall patterns, with the same facets as in software. Only the CPU recorder and shader checks have exercised these changes.

## Lockups

The first version traced shadow rays on the GPU too. On 2026-12-23, on an M4 Max with macOS 27.3, that locked up the GPU five times ("firmware-detected lockup" in the system's `gpuEvent` reports). A lockup resets the GPU for every program: the screen can freeze, and other programs can lose work.

- Every lockup came while a scene with several objects was drawn with shadow rays, once with a single ray per pixel at 64 × 64.
- One box with one ray was fine, and so was every picture without rays.
- Metal's API and shader validation reported no mistake. Strict floating point, waiting for the acceleration structures and keeping their list alive changed nothing.
- The cause is unknown. It can be a mistake in how the driver used acceleration structures or one in macOS.

So this renderer doesn't use the ray-tracing hardware. Whoever tries it again should do so on a Mac that nobody is using, and stop at the first hang. The [rays through voxels](#rays-through-voxels-a-measurement) are ordinary compute shaders with a fixed limit of steps, and none of them has caused trouble.

## Checks

Before a changed shader gets near a GPU, `scripts/check_shaders.sh build/cabal_bench` compiles all of them with Apple's compiler. That needs no GPU. CI does it for every change, on its Mac.

`CABAL_GPU=1 blood test pkg/cabal_metal --release` runs those that need a GPU on a Mac; without `--release` the processor copies the pictures so slowly that tests run out of time. Without the variable no test uses the GPU, and CI doesn't. Results of 2026-12-24 on an M4 Max with macOS 27.3:

| Check | Result |
| --- | --- |
| Ten test scenes, two of them again 4,700 km from the middle of the world, against the software picture: mean difference below 0.4%, 1.5% for the scene full of fine textures, and the same entity on 99.8% of the pixels | at most 0.3%, and 1.2% for the textures. All ids agree |
| The mill, whole and collapsed, inside and outside, against the software picture: mean difference below 1.5%, the same entity on 99% of the pixels | at most 0.6%, ids on 99.94% |
| 1,000 objects with 1.1 million triangles at 1920 × 1080 take less than 8 ms of GPU time | 1.1 ms, or 4.7 ms while the GPU is in its slow state (below) |
| The mill at 1920 × 1080 with a sun and shadows takes less than 4 ms of GPU time | 0.7 to 0.8 ms inside, 3.0 to 3.2 ms in the slow state. On 2027-01-01, with bounced light and mirrors, no longer: 4.3 to 7.9 ms (below) |
| After an explosion in the mill, preparing and sending take less than 2 ms on the processor | 0.9 to 1.1 ms in the middle. The largest change, 955 KB, took at most 1.7 ms in four of six runs and 6 and 8 ms in two. One tick took 43 ms for 2 KB. The machine was busy with other programs |
| 100,000 instances that stay where they are | 0 bytes sent, on 2027-01-01 with bounced light too. Then it took the processor 0.3 ms when the program says that nothing changed, and 1.4 ms when the scene is compared. A picture after 100 of them moved takes it 48 ms (below) |
| A machine without a GPU, or a program built without the headers of Metal 4, answers with a clear error | the second is tested, with `-DCABAL_NO_METAL4`. The first is written for Linux and not tested there |
| `check_determinism.py` gives the same answers with and without GPU drawing | not measured. The simulation has finished before the GPU draws |

**The slow state:** the same frame takes about four times as long in some runs as in others, with this driver and with the one before it. The GPU lowers its clock when a program sends it a short frame now and then; that this is the cause is a guess. In the mill it didn't appear: in all runs on 2026-12-25, at 60 and 120 pictures a second and as fast as possible, the tenths of the standing mill's runs were all between 1.68 and 1.75 ms. `first_light` does change between two speeds, 6.9 and 9.3 ms, within a run. Haze, shadow maps and the search for what is visible take the same time in both; everything that goes over all pixels takes 1.7 times as long. That is more than the 0.7 to 0.8 ms above, which are of a view inside. On 2027-01-01 the standing mill had it too: at 60 pictures a second the medians of its runs were 6.9 to 7.9 ms, at 120 and as fast as possible 4.3 to 5.8 ms. This time all larger passes took about 1.6 times as long, also the shadow maps and the search for what is visible. `load_bearing` shows no sign of it at 1920 × 1080 ([the whole shift](#checks)).

**The run that was stopped:** on 2026-12-24 the test with 100,000 instances didn't end within 20 seconds. It had been built without `--release`, where the processor needs 1.7 s for each copy of a picture; the same test without a GPU runs out of time too. The system log, read afterwards, showed no GPU error. The test is now three, one for each number of instances, and each prints how long it waited, calculated and drew, and gives up by itself.

On 2026-12-25 the small picture of a figure was stopped in the same way, on a computer with 40 programs waiting for a processor. The first of its two pictures had come back from the GPU, 0.53 % off as before, and the log, read afterwards, showed no GPU error. The time had gone into the software renderer's pictures. `scripts/gpu_runs.py` now runs all tests with `--release`, where that part takes 2 seconds instead of 9.

`scripts/gpu_runs.py` runs everything that needs a GPU, from 64 × 64 pixels to a window. It looks for training runs before each program and for new `gpuEvent` reports before and after it, and once more ten seconds after the last. It ends each after 20 seconds, and starts nothing more after the first trouble, in no worktree of the repository. Beside each program it reads the system log as it is written. The program starts only when a line of the kernel has come, and is ended when the log has a GPU error, says that it dropped messages, or ends early. All three count as trouble. The stage `shift` plays all 9,558 ticks of Load-bearing from a recording, three times by the clock. Each of these takes about 166 seconds and may take 200, and 300 with Metal's own checks on. It needs `small` on the same commit and says if `sizes` or `hidden` are missing. Without `--start` it only shows the list. `--pretend` goes through the list without the GPU.

**What the log couldn't show before:** in all runs up to those of revision `420d070`, the script read the log only after each program. On 2027-01-01, on the same Mac, lines of the kernel were gone after a second or two: read back right after a minute, the log gave 14 of them, all from its last second, where reading along had given 2,713. So nobody knows whether the kernel wrote an error during those runs. How long its lines stayed in December isn't known either.

**The runs of 2027-01-01** used revision `e505bd9` on an M4 Max with macOS 27.3, on mains power. Every program ended by itself with the right result, and there was no new `gpuEvent` report after any of them. The log was read only after each (above). `front` and `windows` didn't run.

| Stage | Load at its start | Result |
| --- | ---: | --- |
| `small`, with Metal's own checks on | 3.5 | all 33 runs passed |
| `sizes` | 4.1 | all 3 runs passed |
| `hidden` | 4.3 | all 37 runs passed |

The longest run was the first of `hidden`, a small mill with Metal's checks on: 13.4 of the 20 seconds that a run may take, 12.4 of them until its first picture.

**Things that stay where they are**, at 1920 × 1080 with bounced light. An unchanged scene sent 0 bytes each time. The times are medians:

| Things | GPU, ms | its first picture | Processor, ms: nothing changed | the scene is compared | 100 things moved | Bytes sent for the move |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 4.0 | 15.4 | 0.3 | 0.3 | 0.8 | 29,280 |
| 10,000 | 3.8 | 20.5 | 0.3 | 0.4 | 4.1 | 23,872 |
| 100,000 | 8.3 | 52.0 | 0.3 | 1.4 | 48.0 | 49,856 |

So with 100,000 things, a picture after a move takes as long as three should. `place_light` places all things again when one has moved. The test has no limit for that time.

**Games on a hidden screen** at 1920 × 1080, 600 ticks each. The median and the slowest hundredth of each run; for more than one run, the lowest and the highest:

| | Runs | GPU, ms: median | the slowest hundredth | Processor, ms: median | the slowest hundredth | Pictures after the first with more than 16.7 ms on the processor |
| --- | ---: | --- | --- | --- | --- | --- |
| `orb_run`, as fast as possible | 1 | 5.0 | 7.6 | 1.4 | 2.6 | none |
| `powder_house`, as fast as possible | 1 | 5.7 | 7.5 | 1.3 | 2.4 | none |
| The mill, as fast as possible | 5 | 4.5 to 5.8 | 6.5 to 7.8 | 1.5 to 1.9 | 2.8 to 3.6 | none of 2,995 |
| The mill, 60 pictures a second | 6 | 6.9 to 7.9 | 11.2 to 14.7 | 2.8 to 3.0 | 4.0 to 5.1 | none of 3,606 |
| The mill, 120 pictures a second | 5 | 4.3 to 5.0 | 6.3 to 7.4 | 1.7 to 2.0 | 3.2 to 3.7 | none of 5,991 |
| The mill coming down, 60 a second | 5 | 6.8 to 7.4 | 9.5 to 12.4 | 8.0 to 8.3 | 13.0 to 13.2 | none of 3,005 |
| `mill_textured`, coming down, 60 a second | 2 | 7.0 and 7.2 | 11.1 and 13.0 | 8.3 and 8.3 | 13.8 and 13.8 | 1 in each |
| `walker`, 60 a second | 2 | 7.3 and 7.4 | 11.7 and 12.9 | 3.3 and 3.6 | 6.8 and 6.3 | 2 and none |
| `first_light`, 60 a second | 2 | 11.6 and 10.2 | 14.4 and 11.9 | 2.3 and 2.9 | 5.4 and 5.6 | 1 in each |
| `load_bearing`, 60 a second | 2 | 12.7 and 12.7 | 15.2 and 14.9 | 2.6 and 2.6 | 4.3 and 4.2 | 1 in each |

On the GPU no picture but the first of a run took more than 16.7 ms. The medians are 1.7 to 4.8 times those of 2026-12-25 (below). Bounced light and mirrors make up more than half of them, except in `first_light` and `load_bearing`. These runs compare no picture with the software's; only the small ones do.

**`load_bearing`** takes the GPU longest. Its [budget](demo.md#what-it-may-cost) is 8 ms on the GPU and 4 ms on the processor in every shot, so it misses the first by far and the second in the slowest hundredth. Start is pressed at tick 30 and the mill takes 1,200 ticks to rise, so these runs end after 570 of those. What the later shots take is in the whole shift, below. The medians of its passes, added up:

| Passes | GPU, ms |
| --- | ---: |
| Bounced light and mirrors | 4.8 |
| Scene | 2.8 |
| Light that the air throws back | 1.9 |
| Light in the air | 1.1 |
| Counting the light of all pixels, for the eye | 0.6 |
| Shadow maps | 0.4 |
| All others together | 0.4 |

Two ticks of each run began late, the slowest took 4.9 ms, and the game never fell behind. Both ended with the same hash, as did all runs of the standing mill and all of the mill coming down.

**First pictures:** the mill had its first after 97 to 112 ms. `load_bearing` needed 1.77 s the first time and 0.32 s the second, `first_light` 1.14 and 0.11 s. Most of the longer times went into sending the first frame, where the driver makes its pipelines. That macOS keeps them for the next run is a guess.

**The whole shift of `load_bearing`**, 2027-01-01, revision `420d070`, on the same M4 Max on mains power: the stage `shift` plays the recording of 9,558 ticks with its three rewinds on a hidden screen, by the clock at 60 pictures a second. `small` ran before it on the same commit, and all 33 runs passed. `sizes` and `hidden` were left out, because they had passed that day with the same drawing code. Every program ended by itself with the right result, and there was no new `gpuEvent` report after any of them. The log was read only after each ([above](#checks)).

| Run | It took | and may take | Load at its start | Pictures | First picture | Most memory |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 64 × 64 with Metal's own checks | 233 s | 300 s | 4.7 | 2,595 | 1.33 s | 2.33 GB |
| 64 × 64 | 170 s | 200 s | 3.1 | 8,937 | 1.15 s | 2.17 GB |
| 1920 × 1080 | 190 s | 200 s | 7.1, and 25 at its end | 6,321 | 0.41 s | 2.48 GB |

- **The same result.** All three ended with the hash of the recording, which is also that of `cabal replay` and of `cabal play --no-gpu`.
- **No pipeline was made after the first picture,** in any of them.
- **Memory was over its [budget](demo.md#what-it-may-cost) of 2 GB,** also at 64 × 64. It is what the system counts for the process at its highest, memory for the GPU included. Since then [it takes less](#the-shift-with-less-memory).
- **The times at 1920 × 1080 can't be compared with the budget, in either direction.** Another program began to compile and test during that play. The game fell 24 seconds behind the clock, and 3.6 at 64 × 64. The next play, [below](#the-shift-with-less-memory), had a quieter computer.
- **One play is a first look.** The measurement for the demo will be five runs on the finished engine.

The play at 1920 × 1080, in milliseconds. The pictures shown while the game goes back belong to the shot after. The processor's time includes the ticks, up to four for each picture when the game is late. The last column is the median of the play at 64 × 64:

| | Pictures | GPU: median | slowest hundredth | worst | over 16.7 | Processor: median | slowest hundredth | worst | over 16.7 | GPU at 64 × 64 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Shot 1 | 1,288 | 12.7 | 15.3 | 17.8 | 1 | 3.2 | 7.9 | 46.1 | 2 | 10.0 |
| Shot 2 | 1,412 | 28.8 | 36.4 | 38.4 | 1,143 | 5.1 | 43.6 | 84.9 | 64 | 16.3 |
| Shot 3 | 750 | 32.8 | 50.6 | 53.1 | 750 | 5.8 | 11.5 | 14.8 | 0 | 18.9 |
| Shot 4 | 999 | 23.9 | 52.3 | 55.4 | 997 | 26.9 | 204.2 | 278.1 | 642 | 14.3 |
| Shot 5 | 662 | 23.9 | 39.2 | 54.7 | 555 | 31.4 | 53.8 | 59.7 | 405 | 15.2 |
| Shot 6 | 410 | 33.4 | 43.7 | 63.2 | 410 | 17.4 | 35.4 | 45.9 | 220 | 19.8 |
| Shot 7 | 798 | 24.7 | 52.2 | 59.1 | 777 | 9.9 | 85.2 | 117.7 | 171 | 16.4 |
| The collapse, in shot 4 | 358 | 23.0 | 52.5 | 54.2 | 356 | 38.5 | 224.3 | 252.3 | 331 | 13.9 |
| The ruin, in shot 4 | 248 | 22.0 | 41.0 | 48.5 | 248 | 34.6 | 204.2 | 278.1 | 247 | 13.2 |

Shot 6 takes the GPU longest. The medians of its passes, added up, and those of shot 1:

| Passes | Shot 6 at 1920 × 1080 | at 64 × 64 | Shot 1 at 1920 × 1080 | at 64 × 64 |
| --- | ---: | ---: | ---: | ---: |
| Bounced light and mirrors | 15.6 | 7.7 | 4.9 | 4.7 |
| Light that the air throws back | 8.3 | 5.2 | 1.9 | 2.2 |
| Scene | 3.6 | 1.5 | 2.9 | 1.1 |
| Light in the air | 1.3 | 0.7 | 1.1 | 0.6 |
| Shadow maps | 0.8 | 0.5 | 0.5 | 0.4 |
| Counting the light of all pixels, for the eye | 0.4 | 0.03 | 0.5 | 0.04 |
| All others together, dust among them | 1.7 | 0.4 | 0.5 | 0.2 |

In shot 6 at 1920 × 1080 two passes take more than a third of the time: rays from places in the air 6.9 ms, rays from cells 4.8 ms.

**With the new light on people and on dust in haze**, 2027-01-02, revision `4171161`, on the same M4 Max: all 35 small tests, `sizes` and the 38 runs of `hidden` ended with the right result. Both games ended with the same hashes as on 2027-01-01. The medians at 1920 × 1080, 600 ticks by the clock at 60 pictures a second, in milliseconds:

| | `load_bearing`: 2027-01-01 | 2027-01-02 | `first_light`: 2027-01-01 | 2027-01-02 |
| --- | ---: | ---: | ---: | ---: |
| The whole picture | 12.67 | 17.02 | 11.62 | 15.23 |
| Slowest hundredth | 15.19 | 19.79 | 14.38 | 16.68 |
| Dust | 0.00 | 0.00 | 1.39 | 4.53 |
| `tie_probes` | – | 2.54 | – | 0.78 |
| `hide_probes` | – | 1.83 | – | 1.26 |
| `share_light` | 0.07 | 0.46 | 0.09 | 0.28 |
| Scene | 2.80 | 3.13 | 0.86 | 0.94 |
| `count_mirrors` | 0.00 | 0.23 | 0.00 | 0.23 |
| `send_probe_rays` | 0.63 | 0.00 | 0.44 | 0.00 |

In `load_bearing` 385 of 580 pictures took the GPU more than 16.7 ms, and 1 of 600 before. The whole shift hasn't run through with this light: the play at 64 × 64 with Metal's own checks didn't end within its 300 seconds and was stopped.

**Is 12.7 ms what the work costs, or is the GPU slow because pictures come only 60 times a second?** The reports speak for the work:

- **Some passes do the same work in every picture, so they show how fast the GPU is.** `bright` goes over all pixels with the same few steps. In the standing mill it takes 0.12 to 0.15 ms at 60 pictures a second and 0.09 to 0.10 at 120, and the other larger passes slow down by about as much. There the pace does make the picture dearer.
- **In `load_bearing` it takes 0.064 ms,** in both runs of 600 ticks and in shot 1 of the shift, where the GPU works three quarters of the time. In shot 3 it works nearly without a pause, and the pass takes 0.064 ms again. `finish`, `gather_glare` and `spread_glare` stay within 6 %, and in the shots after that all four get slower by up to 12 %, never faster. A GPU slowed down by its pauses would have become faster.
- **At 64 × 64 the GPU was slower in shot 1.** `number_mirrors` and `mix_places`, whose work hardly depends on the scene, took 1.3 and 1.4 times as long there as in the later shots. Without that the 10.0 ms would be 7 to 7.6, which is calculated, not measured. It is one reason why shot 1 costs hardly less there than at 1920 × 1080.
- **The other reason: more than half of the work hardly depends on the size of the picture.** Bounced light, mirrors and the air's light take 6.9 ms in shot 1 at either size, at 64 × 64 with the slower GPU. Up to 4,096 cells send up to 32 rays each in a picture of any size, and places in the air up to 160 each, 192 places at 64 × 64 and 312 at 1920 × 1080. Even where the number of rays differs, the time may not: `look_ahead` sends 4,416 and 63,480, and takes 0.45 and 0.41 ms.
- **Later shots have more work.** From shot 1 to shot 3 at 64 × 64 the rays from cells go from 1.0 to 4.0 ms and those from the air from 0.8 to 3.1, while the passes with the same work get faster.

What the reports can't show: the clock of the GPU, which none of them records; whether it could be faster still than in shot 3; and waiting inside a pass, because a pass counts from the end of the one before. Between the passes there is little: together they make up 97 % of shot 1, and 93 % at 64 × 64. They also don't say why the rays take longer once the mill rises.

One run would decide it: the 600 ticks of `load_bearing` above once more, as fast as possible instead of 60 pictures a second, on a quiet computer. Both show one picture for each tick, so the pictures are the same. If the median stays near 12.7 ms and `bright` near 0.064, the work costs that much. If all passes get shorter by the same factor, it was the pace. This run hasn't been made.

**An earlier try that day stopped in `sizes`**, at revision `9661a80`, after all small runs had passed. An assertion of the test with 1,000 things failed, and the mistake was in the test. It moved things without `place_light`, so the next `render` caught up and sent rows of the tree where it expected 0 bytes: it was older than bounced light. Three things were repaired before the runs above:

- The test calls `place_light` after the move, as `cabal play` does for each picture, inside the time it measures. No limit has changed. A second test checks the same with `FrameRecorder`, so CI would notice it.
- The driver took 64 pipelines in a frame, the planner 128 since light bounces. Counted on the processor at 1920 × 1080, `walker` listed 66, `first_light` 77 and `load_bearing` 90, so the driver would have refused their frames. Four kernels for probes came later. It takes 128 now, and a test compares its limits with the planner's.
- `gpu_passes` kept 48 different passes, and the same frames have up to 68 and the uploads. It left out the last ones, among them the scene itself. It keeps 128 now.

Both times that day the small pictures gave the numbers of 2026-12-25 and 2026-12-29 again, to the digits given below and as far as the tests print them, except for these. In brackets is what the dust or the bent limbs themselves change:

| Mean difference from software | Size | 2026-12-25 | 2027-01-01 |
| --- | --- | ---: | ---: |
| House without dust | 320 × 180 | 0.28% | 0.370% |
| House with dust | 64 × 64 | 0.98% (2.96%) | 0.888% (2.188%) |
| House with dust | 320 × 180 | 0.40% (1.72%) | 0.412% (1.271%) |
| Walking figure, two moments | 64 × 64 | 0.53 and 0.58% (2.8%) | 0.526 and 0.574% (2.813 and 2.842%) |
| Walking figure, two moments | 320 × 180 | 0.21 and 0.28% (1.7%) | 0.250 and 0.324% (1.763 and 1.789%) |

So the house without dust and the figure are further off at 320 × 180 than before. Both renderers have changed since, and which change did it wasn't looked into. The dust is the torn one that came after the runs of 2026-12-25. How light its darkest quarter is wasn't measured again.

**Bounced light, 2026-12-29.** The guarded small tests compared Metal to software on an M4 Max. The room with a hole differed by 1.101% at 64 × 64 and 0.268% at 320 × 180. At 320 × 180 the closed room matched the software colours exactly and the voxel room differed by 0.240%. All four agreed on entity IDs at more than 99.98% of pixels.

Three more 320 × 180 checks exercise indirect light in a mirror scene, in haze behind a hole and around animated figures. The figures use a metal floor to make their reflections visible. Each test also renders with open-sky lighting so a missing lighting pass cannot pass on a faint effect.

| Scene | Mean difference from software | Change from open-sky lighting in software | Pixels with matching entity IDs |
| --- | ---: | ---: | ---: |
| Mirrors | 0.153% | 2.926% | 100% |
| Hazy room | 0.357% | 63.041% | 99.997% |
| Posed figures | 0.494% | 6.499% | 100% |

**Exposure and fragments, 2026-12-29.** With Metal validation on an M4 Max, the 402 × 235 wall returned exposure 0.647645 against 0.647334 in software, within the 0.2% limit. The earlier zero came from reading window history after drawing a single offscreen picture. The test now reads the picture's own exposure.

The original house comparison missed the chips at 64 × 64. At that resolution the software renderer culls almost every fragment, just as Metal does. Rendering a reference at four times the resolution changes which fragments are visible. The test now uses a one-metre material size in both pictures. A CPU test checks for visible chips at native resolution. The GPU test also measures the effect of adding chips on the GPU itself. A missing pass fails even if unrelated edge differences cancel.

| House | GPU effect | Software effect | Mean difference with chips |
| --- | ---: | ---: | ---: |
| 64 × 64 | 0.668% | 0.665% | 1.133% |
| 320 × 180 | 0.366% | 0.381% | 0.555% |

**The runs of 2026-12-25** all passed in the end. The log, read after each program, showed no GPU error. In the small ones Metal's own checks were on. They cover the driver's tests, a hidden screen, a ball (0.11% off) and voxels (0.28% off, with the same entity on 99.95% of the pixels). A house without dust is 0.81% off at 64 × 64 and 0.28% at 320 × 180, nearly all of it at edges. With dust it is 0.98% off at 64 × 64, where the dust itself changes the picture by 2.96%; the darkest quarter of the dust is too light, 148 of 255 instead of 135. At 320 × 180 it is 0.40% off, where the dust makes 1.72%. That was the dust of that day; its shader has changed since, and the runs of 2027-01-01 have the new one. A walking figure is 0.53 and 0.58% off at 64 × 64 and 0.21 and 0.28% at 320 × 180, with the same entity on every pixel; its bent limbs change the picture by 2.8 and 1.7%.

Haze, a sky, the eye, textures and the interface ran on it for the first time that evening. The table says how far their pictures are from the software renderer's, and how much the thing itself changes the picture, so that a missing one would be noticed. For textures the software picture has one sample a pixel, for the others it is averaged from several.

| | Size | Different | It makes |
| --- | --- | --- | --- |
| Haze with a sunbeam | 64 × 64, 320 × 180 | 0.32 %, 0.25 % | 9.7 %, 12.4 % |
| Lamps in fog | 320 × 180 | 0.18 % | 14.4 % |
| A building in the haze of the evening | 320 × 180 | 0.26 % | 9.8 % |
| A sky and what mirrors it | 64 × 64, 320 × 180 | 0.47 %, 0.13 % | 19.1 %, 19.6 % |
| An eye that gets used to the light | 64 × 64 | 0.31 % | 6.8 % |
| Models with textures, glass and a grid with holes | 64 × 64 | 0.54 % | 19.1 % |
| Voxels with textures | 64 × 64 | 1.24 % | 17.9 % |
| The interface of `orb_run` | 64 × 64, 640 × 360 | no colour by more than 1 of 255 | |

Games on a hidden screen at 1920 × 1080, with other programs running (load 5 to 9). The times of the GPU and the processor are the median and the slowest hundredth of the run in the middle:

| | Runs of 600 ticks | GPU, ms | Processor, ms | Pictures after the first with more than 16.7 ms on the processor |
| --- | --- | --- | --- | --- |
| `orb_run` | 1 | 1.5 and 1.5 | 0.2 and 7.6 | 2 of 599 |
| `powder_house` | 1 | 1.5 and 1.6 | 0.2 and 0.3 | none |
| The mill, as fast as possible | 5 | 1.7 and 1.8 | 0.3 and 0.8 | 1 of 2,995 |
| The mill, 60 pictures a second | 6 | 1.7 and 1.7 | 0.3 and 1.5 | 2 of 3,598 |
| The mill, 120 pictures a second | 5 | 1.7 and 1.7 | 0.3 and 1.0 | none |
| The mill coming down, 60 a second | 5 | 3.5 and 3.9 | 4.6 and 9.0 | 4 of 2,996 |

Four more games followed at a load of 20 to 40, 60 pictures a second. That load says little about the processor, whose slowest hundredth was between 14 and 110 ms. The GPU hardly notices it; here are both runs of each game:

| | GPU, ms: median | the slowest hundredth |
| --- | --- | --- |
| `walker`, a figure with skin and clips | 3.3 and 3.3 | 3.4 and 3.6 |
| `load_bearing`, while the mill is built | 2.6 and 2.7 | 2.9 and 4.3 |
| `mill_textured`, coming down | 3.6 and 4.1 | 5.0 and 5.0 |
| `first_light`, a sunbeam in haze | 5.9 and 6.5 | 12.3 and 12.6 |

Each game ended with the same hash as without the GPU.

**Where the time goes in `first_light`** was measured once the report listed passes, at a load of 5 to 12 and with a haze that looks faster into the sun's maps. The slowest hundredth is now 9.4 ms in both runs:

| Pass | GPU, ms: fast | slow |
| --- | --- | --- |
| Light in the air | 3.2 | 3.2 |
| Counting the light of all pixels, for the eye | 1.1 | 2.0 |
| Scene | 1.1 | 1.9 |
| Adding up those counts | 0.3 | 0.6 |
| Dust, and the light behind it | 0.3 | 0.6 |
| All others together | 0.8 | 1.0 |

The earlier eye pass took up to 2.6 ms for a single number with one thread per row. The current pass counts squares of pixels. On 2027-01-01 it took 0.2 ms in `first_light` and 0.6 ms in `load_bearing`.

At a load of 12 to 14 the times on the GPU were the same, but the processor's weren't: in two of five collapses the simulation got so little of it that the slowest hundredth took 55 and 72 ms and the game fell up to 0.65 s behind. The other three stayed below 14 ms. All five ended with the same hash, so the work was the same. Things that stay where they are, at the same size: 1,000 with 35,000 triangles take the GPU 2.7 ms, 10,000 with 283,000 take 4.9 ms and 100,000 with 2.8 million take 4.5 ms. That is without bounced light, which came the day after.

Two things stopped these runs. The first picture of voxels was 3.5% off: when haze was added, its settings got the slot in a frame's list where the voxels' triangles were noted, so buildings were drawn with the settings of the haze as corners. The triangles have no slot any more, and a test without a GPU looks at every draw of a frame. Later the test of dust drew two sizes in one program and met the fault of macOS that the next paragraph describes. It is two tests now.

The GPU takes four samples a pixel and the software renderer one. Where a small picture is full of edges, that alone makes 1.9%, so the tests of dust compare with a software picture that is drawn four times as wide and high and averaged.

After a change to the shaders or the driver, first run the test "a small picture" with `MTL_DEBUG_LAYER=1 MTL_SHADER_VALIDATION=1`. In macOS 27.3 the second of these stops a program whose textures get other sizes from one frame to the next, with `unrecognized selector … enumerateBufferIndices`; `MTL_SHADER_VALIDATION_RESOURCE_USAGE=0` avoids it and keeps the other checks.

### The shift with less memory

2027-01-01, revision `12084b3`, the same M4 Max and the same recording. `cabal play` now uses the memory for the GPU and for its lists again from picture to picture, and gives back what only the first pictures need. `small` ran before on the same commit, and all 33 runs passed. The log was read while each program ran: no GPU error and no dropped message, and there was no new `gpuEvent` report.

| Run | It took | Load at its start | at its end | Pictures | First picture | Most memory | before, at `420d070` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 64 × 64 with Metal's own checks | 232 s | 2.3 | 2.0 | 2,574 | 1.33 s | 1.84 GB | 2.33 GB |
| 64 × 64 | 167 s | 2.0 | 3.4 | 9,153 | 1.21 s | 1.65 GB | 2.17 GB |
| 1920 × 1080 | 166 s | 3.4 | 4.8 | 6,639 | 0.38 s | 1.83 GB | 2.48 GB |

- **The same result.** All three ended with the hash of the recording. The 56 pictures that `small` writes, half of them from the GPU, are the same files, byte for byte, as with the code from before these changes (`61adec5`).
- **Sharing memory costs the GPU no time that one play would show.** At 64 × 64, where the earlier play also began on a quiet computer, the medians of the nine sections went from 15 % less to 1 % more.
- **The GPU is still far over its budget of 8 ms,** in every shot. At 1920 × 1080 the game wasn't behind the clock at the end this time.
- **This too is one play.** While it ran, another program read its memory every five seconds. No sample of the sound was missing.

The play at 1920 × 1080, in milliseconds, as above:

| | Pictures | GPU: median | slowest hundredth | worst | over 16.7 | Processor: median | slowest hundredth | worst | over 16.7 | GPU at 64 × 64 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Shot 1 | 1,289 | 12.6 | 15.0 | 16.6 | 0 | 2.6 | 4.3 | 40.7 | 1 | 8.5 |
| Shot 2 | 1,451 | 28.5 | 36.0 | 38.8 | 1,196 | 6.1 | 10.1 | 13.5 | 0 | 16.4 |
| Shot 3 | 804 | 30.8 | 51.5 | 54.3 | 801 | 7.3 | 13.9 | 18.5 | 2 | 18.9 |
| Shot 4 | 1,003 | 22.2 | 46.1 | 49.2 | 991 | 9.9 | 28.1 | 29.3 | 238 | 14.1 |
| Shot 5 | 729 | 23.7 | 35.7 | 52.4 | 564 | 15.0 | 30.3 | 38.9 | 319 | 15.3 |
| Shot 6 | 446 | 31.0 | 41.5 | 55.5 | 446 | 12.0 | 20.2 | 22.9 | 67 | 18.8 |
| Shot 7 | 915 | 23.8 | 47.1 | 50.8 | 869 | 5.3 | 11.5 | 25.4 | 1 | 15.8 |
| The collapse, in shot 4 | 306 | 22.0 | 47.1 | 49.2 | 294 | 12.5 | 25.2 | 29.3 | 63 | 13.9 |
| The ruin, in shot 4 | 256 | 20.9 | 28.1 | 28.5 | 256 | 17.4 | 28.8 | 29.1 | 175 | 13.2 |

**Where the memory is**, at the highest of 33 readings at 1920 × 1080, 1,824 MB: 603 MB are the heap, 1,212 MB graphics memory, 9 MB the rest. Our frame lists plan at most 516 MB of the graphics memory, counted without a GPU, and planned up to 881 MB before. So at least 696 MB are in none of our lists, and at least 580 MB at 64 × 64. Most of it is there after the first five seconds. It is probably the driver's own, but the system's list doesn't say what it is for.
