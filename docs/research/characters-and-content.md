# Research: characters, effects, sound, and content without artists

Written 23 and 24 December 2026. Numbers in brackets such as [3] point to the list of sources. Every number says who measured it: **author** (the people who wrote the paper or shipped the game), **vendor** (a company about its product), **third party**, or **my estimate**. I ran no GPU program, no engine code and no generator, and downloaded no assets. So every time given for this engine is an estimate, and every word about how good a source looks is my judgement from its pages. Maturity entries without a source are general knowledge.

## 1. Recommendation

1. Choose a demo that hides what agents can't make well: **one hooded, masked traveller in a hill village during a storm**, with no talking face, no visible hair and no crowd in close-up.
2. Animate with **clips, a state machine as data, inertialized transitions and foot placement**, let the physics capsule decide where the character is, and add plain motion matching later over the same clips.
3. Keep only the *inputs* of a pose in the simulation (clip, time, weights), compute the pose from them, and skin on the GPU for drawing only.
4. Split effects in two: the simulation stores **small event records** (a puff of dust, an emitter's seed, wind, wetness), and the GPU draws particles, fog, rain and leaves as a formula of those records and the tick.
5. Let physics make the sound: **contact impulses excite a bank of vibration modes per material**, and rays through the voxel grid give occlusion and echo.
6. Take surfaces, rocks and small props from **CC0 libraries**, buildings and terrain from **recipes as data**, the body from **MakeHuman's CC0 data**, motion from **CC0 and CC BY sets**, and only a few hero props, sounds and music from generative models.
7. Give every asset an **origin record** (source, licence, tool, prompt, seed, hash) and refuse to pack anything without one.
8. Keep recipes, manifests and small files in git, and put the asset pack of about 1 GB into **GitHub Releases, fetched by hash**.
9. Gate content with **computed checks** (scale, seams, texel density, interpenetration, foot sliding, loudness) and use a vision model only as an adviser, because the models tested in 2026 missed, on average, about two thirds of the defects that people mark [65].
10. Build the origin record, the content checks and the silent mixer first: they need no other topic, and everything after them needs them.

## 2. Options compared

"State" means that the technique changes the simulation and must give the same bits on every machine. "Drawn" and "heard" mean that it only reads the simulation.

### Characters

| Technique | What it gives | Cost | What it needs | Maturity | Fit |
| --- | --- | --- | --- | --- | --- |
| **Skinning in a compute pass** (drawn) | Hundreds of characters; every later pass sees plain vertices | 10,000 characters with about 300 joints each, animated and skinned on an RTX 3080 (author, no time per pass in the text [1]). I found no figure for an Apple GPU. My estimate is in section 3 | Compute in the driver | Shipped in games | **Yes** |
| **Clips, blends, state machine as data** (state) | Everything a three-minute demo needs | Small; must be measured | Importer for skins and clips | Shipped everywhere | **Yes, first** |
| **Inertialized transitions** (state) | Switch at once and let the difference decay; only one clip is evaluated during a blend [2] | About 1.5 KB per character (my estimate) | A few springs | Shipped in games | **Yes** |
| **Motion matching** (state) | Natural starts, stops and turns without drawing a graph | 90 µs per search, about 9 µs per frame when searching every 10th; 52 MB for 89,480 frames (author [3]) | 5 to 15 minutes of tagged motion | Shipped in games and in Unreal | **Yes, later** |
| Learned motion matching | The same from 5.3 MB instead of 52 | 197 µs per frame, so *slower*; 14.7 h of training (author [3]) | A trained network with repeatable arithmetic | Paper with code | No: it saves memory that we have |
| Controllers trained in a physics simulator (state) | Characters that stumble and recover | Trained with 24 A100 cards (author [5]) | NVIDIA cards; our own solver as the training world | Papers with code [5][6] | No for this demo |
| **Two-bone IK for feet, look-at, hand on wall** (state only where rules read it) | Feet on rubble | Microseconds (my estimate) | Rays into the world. The solver exists in `cabal_vfx` | Shipped | **Yes** |
| Active ragdoll | Falls and hits | See the physics report | Its step 9 | Shipped | Yes, for the fall only |
| Faces from speech | Lip movement from a sound file | Runs as ONNX, also on Macs through MLX [7] | A rig that matches its coefficients | Model under NVIDIA's open licence | Later; the mask avoids it |
| Strand hair | Real hair | 1.6 to 2.4 ms in all for about a dozen heads (author, depending on platform and resolution [8]) | Its own rasterizer | Shipped | Later; the hood avoids it |
| Cloth on the character (drawn) | A moving coat | 8 chains of 5 joints: negligible (my estimate) | Capsules on the body | Shipped | **Yes, as joint chains**, not as simulated cloth |

### Effects

| Technique | What it gives | Cost | What it needs | Maturity | Fit |
| --- | --- | --- | --- | --- | --- |
| **Particles as a formula of seed and age** (drawn) | Rain, sparks, dust, leaves; an old picture can be drawn again exactly | 262,144 particles × 48 bytes = 12.6 MB; time is open | Compute | Common practice | **Yes** |
| **Fog in cells along the view** (drawn) | Fog, light shafts, dust that catches light | 1.1 ms for 160×90 cells (author, 2014, platform not stated [9]); 1 ms on PS4, 3 ms on a GTX 970 at 8 times the cells (vendor [10]) | Compute, shadow maps | Shipped | **Yes** |
| **Smoke cards with light baked from six sides** (drawn) | Smoke that reacts to sun and lamps for the price of a texture lookup | 2 textures per effect [11] | An offline smoke simulation | "Used in multiple AAA games" (vendor [11]) | **Yes** |
| 3D smoke and fire on a grid at run time (drawn) | Smoke that flows around walls | Epic advises 3D for hero shots and film, 2D for games [12] | Much memory and time | In an engine | Bet at most |
| **Clouds as voxels** (drawn) | A storm front with lightning inside | 4 ms at 960×540 in 30 fps mode, 2.1 ms in the faster modes (author, PS5 [13]) | A cloud data set of 16.8 MB | Shipped | **Yes, but drawn into a sky map**, see section 3 |
| **Wind as one vector plus small whirls** | Grass, rain, smoke and cloth agree with each other | Hundreds of whirls summed on the GPU, no fluid solver (report on the developer's talk [14]) | Nothing | Shipped | **Yes** |
| **Plants bent in the vertex step** (drawn) | Trunk sways, leaves flutter [15] | Part of drawing | Weights per vertex | Shipped | **Yes** |
| **Wet surfaces** (drawn) | Darker, shinier ground after rain | A few instructions per pixel | One wetness value, a rule for porous materials [16] | Shipped | **Yes**; the cheapest strong weather effect |
| **Decals** (drawn from records) | Scorch marks, cracks, chips | By covered pixels | Lists per screen tile, like lamps | Shipped (no source opened) | **Yes** |

### Sound

| Technique | What it gives | Cost | What it needs | Maturity | Fit |
| --- | --- | --- | --- | --- | --- |
| **Own mixer with 64 voices** | Works in memory, so tests can check it | Target: under 5 % of a core (the spec) | Blood's `audio` | Standard | **Yes** |
| **Vibration modes excited by contacts** | Each hit sounds different, sliding and rolling included [17][18] | 64 voices × 32 modes × 48,000 = 98 million small steps per second, 1 to 3 % of a core (my estimate) | Impulse, point, slip speed, material | Papers since 2001, used in research | **Yes** |
| **Fracture sound from ellipsoids** | Hundreds of pieces with a table lookup instead of a computed model: almost 500 times faster to prepare (author [19]) | More than 300 pieces, 4,046 modes (author [19]) | Inertia of each piece, which the voxel report computes anyway | Paper only | **Yes, bet 1** |
| **Occlusion and echo from grid rays** | Muffled behind a wall; a hall opens up when its roof goes | See section 3 | The brick grid | Own design from known parts | **Yes** |
| Steam Audio | HRTF, occlusion, reflections, paths | Reflections "can be CPU intensive" (vendor [20]) | Native library; arm64 Linux isn't listed | Shipped; Apache 2.0 | No: a second scene copy and no repeatable result. Good to compare with |
| Wave simulation | The best echoes | Long bakes | Static walls | Project Acoustics is archived since July 2024 [21] | No: walls break here |
| HRTF for headphones | Up, down and behind | Not measured | SADIE II data, Apache 2.0 [22] | Standard | Later, as an option |
| **Music in layers and sections** | Music follows danger; changes on the bar [23] | 5 streams | Stems with equal length and tempo | Shipped everywhere | **Yes** |

### Where content comes from

"Repo" asks whether the file itself may lie in a public MIT repository beside its own licence note. "Video" asks about a public demo video.

| Source | Quality | Repo | Video | Runs locally | Cost |
| --- | --- | --- | --- | --- | --- |
| **Poly Haven** [24]: textures, HDRIs, scanned models | High, realistic | Yes, CC0 | Yes | API; its terms ask for a User-Agent that names the project | Free |
| **ambientCG** [25]: materials | High | Yes, CC0, raw files included | Yes | API | Free |
| Kenney [26], Quaternius [27] | Clean, low-poly | Yes, CC0; some Quaternius kits have an own licence without direct reselling | Yes | Files | Free, some kits paid |
| Fab with Megascans [29] | Highest | **No**: no free redistribution on its own | Yes, inside a project | Files | Paid and free; all Megascans free since 5 November 2026 (third party [49]) |
| **MakeHuman / MPFB** [31], **Anny** [32]: body, skins, clothes, hats, masks | Medium; needs better cloth materials | Yes, CC0 for the core and many packs, **CC BY for others**, listed pack by pack | Yes | Anny: Apache 2.0 code, 104 or 163 joints | Free |
| MetaHuman [30] | Highest | No (Unreal licence) | Yes, below US$1 M revenue | Unreal's tools | Free below that |
| **Quaternius Universal Animation Library** [33] | Good, game-ready | Yes, CC0; 120+ clips with and without root motion | Yes | Files | Part free, all paid |
| **100STYLE** [34] | Real capture, over 4 million frames at 60 fps, one actor | Yes, CC BY 4.0 with credit | Yes, with credit | Files | Free |
| LAFAN1 [35], Bandai Namco [36], AMASS [37], BONES-SEED [38] | High | **No** (non-commercial, no derivatives or no redistribution) | No, or only for small firms | – | – |
| Mixamo [39] | Good | **No** raw files | Yes | – | Free |
| **Recipes and grammars** [40], wave function collapse [41] | As good as the rules and parts | Yes, ours | Yes | Yes, in the engine | Work |
| EZ-Tree [42], Infinigen [43] | Good trees with detail levels; rich nature | Yes: MIT; BSD-3 | Yes | Yes, as outside tools | Free |
| National map of the USA [44]: heights | Real terrain | Yes, public domain | Yes | Files | Free |
| **TRELLIS.2** [45]: picture to mesh with PBR | Good props, dense mesh, no clean edge flow | Model is MIT; it needs Meta's DINOv3 under an own licence | Yes | Port for Macs: about 800,000 triangles in 5 min 13 s on an M4 Pro (author) | Free |
| Hunyuan3D 2.1 [46] | Good | **No**: licence excludes the EU, UK and South Korea | No | – | – |
| UniRig [47]: automatic skeleton | Good | MIT | Yes | Needs an NVIDIA card | Rented card |
| **FLUX.2 klein 4B** through mflux [48]: pictures | High | Apache 2.0; the 9B and dev models are non-commercial | Yes | Yes, on Macs | Free |
| Comfy Tatami [49]: picture to PBR maps | Good; gives no metal map, and normals in DirectX convention | Apache 2.0; trained on Megascans under terms that now allow it (author) | Yes | Not checked for Macs | Free |
| **Kimodo** [50]: text to motion | High; at most 10 s per prompt, feet need cleaning (vendor) | Code Apache 2.0; NVIDIA claims no rights in outputs | Yes | Tested on Linux with NVIDIA cards, 17 GB, or under 3 GB with the text part on the CPU | Rented card |
| **Freesound**, CC0 only [28] | Mixed, real | Yes, but uploads can be wrongly licensed; keep the source link | Yes | API | Free |
| Stable Audio 3 Small SFX [51] | Good for wind, rumble, rain | Doubtful: outputs are ours, but may not train rival models, which clashes with CC0 (my reading) | Yes, below US$1 M revenue | "Less than a few seconds" on an M4 MacBook Pro (vendor) | Free below that |
| **ACE-Step 1.5** [52]: music | Good; can add layers and separate stems | MIT | Yes | Yes, on Macs through MLX | Free |

An agent should know one more fact: in the United States, purely generated work is protected by copyright only where a person determined enough of its expression [53]. So label generated files "no rights claimed, as CC0", not MIT.

### Pipeline

| Part | Choice | Why |
| --- | --- | --- |
| Format | **glTF 2.0** with KHR_mesh_quantization, KHR_texture_transform, KHR_texture_basisu, KHR_materials_*, EXT_meshopt_compression, EXT_mesh_gpu_instancing [55] | All ratified. The decoder runs at about 1 GB/s (author [56]). Physics, collision and procedural texture extensions are still drafts |
| USD, MaterialX [57] | Not in the engine | Both suit studios that exchange scenes. An outside tool can convert to glTF |
| Detail levels, clusters | meshoptimizer, MIT [59] | Same choice as the rendering report |
| UVs for generated meshes | xatlas, MIT [60] | C++ without dependencies |
| Textures | BC7, BC5, BC6H, as the rendering report decides; Basis Universal (Apache 2.0) reads KTX2 files [61] | Apple's M4 supports BC [63] |
| Import check | glTF Validator, Apache 2.0, JSON report [58] | A second opinion beside our importer |

## 3. Design for this engine

### The demo and the smallest set of features

*A masked traveller walks up to a hill village in evening haze. A storm arrives. Something in the tower explodes, walls and the tower come down, dust fills the square, and the sun returns over wet rubble.*

| Needed | Feature | State or drawn | Content comes from |
| --- | --- | --- | --- |
| Traveller, about 60,000 triangles | GPU skinning, clips, state machine, foot IK, coat chains | clip inputs: state; rest drawn | MakeHuman body, CC0 suit, hood and mask; cloth textures from Poly Haven; fitted by a script |
| About 40 clips: idle, 8 directions, start, stop, turn, stairs, shield from blast, fall, stand up | Clip import, retargeting by joint names | state | Quaternius (CC0), 100STYLE (CC BY); Kimodo for what's missing |
| 12 houses, a tower, walls | Voxel recipes, detailed skins (bet of the voxel report) | state; skin drawn | Our recipe files |
| Hill, path, stream | Height field with noise, flat water | state | Recipe; real heights optional |
| About 40 surfaces | Textures along three axes, wetness | drawn | Poly Haven, ambientCG |
| About 60 props: carts, barrels, tools, rocks | glTF with textures, detail levels, hulls for physics | body: state | Mostly Poly Haven; about 10 hero props from TRELLIS.2 |
| 6 kinds of trees and bushes, grass | Wind bending, instances | wind is a formula | EZ-Tree; grass from a formula |
| Storm: clouds, rain, fog, lightning, wet ground | Weather record, cloud map, rain formula, fog cells | record: state; rest drawn | Formulas and seeds |
| Explosion, dust, smoke, sparks, fragments | Event records, particles, 6 smoke cards, decals | records: state; rest drawn | Smoke cards baked by our own offline solver |
| About 30 materials that hit, slide and break | Mode banks, contact sounds | heard | Computed; checked against CC0 recordings |
| Wind, rain, thunder, steps, cloth | `audio_source`, step markers in clips | start: state; samples heard | Freesound CC0; noise formulas |
| Music, 3 minutes, 5 layers | Sections and layers | section: state | ACE-Step 1.5 |
| Title, captions, fade | Three elements of the interface spec | drawn | A font under the Open Font License [62] |
| Camera and video | Path as a clip; frames and sound written offline | drawn | Data |

Left out on purpose: speech, faces, crowds, animals, swimming, vehicles.

### Characters

- **State per character** (component `animator`): machine id, state, up to 4 layers of {clip, time as whole ticks and fraction, speed, weight}, transition offsets, parameters. A pose is a pure function of it. Undo and replay store these numbers and no joint matrices.
- **Transitions.** On a switch, store the difference of every joint and its speed and let a spring reduce it [2]. With 64 joints that is about 1.5 KB; 1,024 characters need 1.6 MB in `capture_state`.
- **Who leads.** The capsule moves, animation follows. A "simulation bone" is computed for each clip, and the drawn body may drift from the capsule only within a limit [4]. This keeps physics simple and lets agents write speeds as data.
- **Feet.** Clips get foot-contact marks at import: a foot is down while it moves slower than 0.15 m/s and is lower than 5 cm. At run time a planted foot stays where it is, and two-bone IK bends the leg. Rays for feet run in the tick, because step sounds and dust depend on them.
- **GPU skinning.** One compute pass reads the bind-pose vertices and a matrix table and writes positions for this frame and the last one (for motion vectors). Limit: 1,000,000 skinned vertices per frame. At about 64 bytes each this moves 64 MB, or 0.16 ms at the 410 GB/s of this chip [64] (my estimate; a lower bound). It fits the 0.5 ms that the rendering report gives to its first pass. Example: 1 hero with 40,000 vertices, 30 people with 10,000 and 300 far ones with 2,000 make 940,000.
- **Distant characters** share poses: 64 phases of a walk are computed once and used by all.
- **Motion matching later.** 10 minutes at 60 Hz with 27 numbers per frame is 3.9 MB for the search and about 18 MB for 64 joints (my arithmetic). State is one frame number and a few springs. The search adds in fixed groups of four and takes the lowest index on a tie, so every machine picks the same frame.
- **Limits:** 256 joints per skeleton and 131,072 in all, 4 joints per vertex, 1,024 clips, 64 states per machine, 1,024 animated characters.
- **Same bits everywhere:** the engine's own math functions, a fixed order of layers and joints, no result from the GPU.

### Effects

- **Emitters become records.** Today `cabal_vfx` steps up to 1,048,576 particles on the CPU in every tick and hashes them. Keep that path for the few particles that rules read (`simulated: true`). For all others the state holds {kind, seed, start tick, rate, position, parent} and nothing per particle.
- **Closed formulas.** Position is a function of seed and age: start speed, gravity, drag, wind. A picture taken after undo, load or a jump in time is then right without replaying the past, and the software renderer can draw the same particles for tests. Only sparks that bounce need stored GPU state.
- **Puffs.** Every fracture, collapse or hard hit adds {tick, place, volume, material, speed}, 32 bytes, in a ring of 256. The material's `dust` row gives color and how long it hangs. The GPU turns a puff into fog density in the cells and into a few lit smoke cards near the camera.
- **Overdraw guard.** Dust close to the camera is the usual reason for a slow frame. Draw cards at half resolution and drop the smallest when the covered area exceeds 4 screens. The rendering report leaves 1.0 ms for glass, particles and hair together.
- **Clouds.** They're missing in the rendering report's budget. Draw them into a sky map of 1024×1024 and renew one sixteenth per frame. Scaled by pixels from Guerrilla's PS5 figures that is 0.3 to 0.5 ms (my estimate), out of the reserve of 1.4 ms. It works because the camera stays on the ground.
- **Weather record** (state): wind direction and strength, rain rate, wetness, cloud cover, haze, each with a target and a time to reach it. Wetness rises with rain and falls with time. Friction may read it.
- **Wind** is a formula of position and tick, as the physics report wants, plus up to 64 whirls and blast waves as records. The simulation and the shaders evaluate the same formula; only the simulation's copy must be bit-exact.
- **Rain stops under roofs.** The voxel world gives the highest solid voxel per column; a map of 1024×1024 heights covers 102 m around the camera.
- **Plants** store three weights per vertex (trunk, branch, leaf flutter). A broken tree becomes a body with the same mesh.
- **Decals:** 4,096 records with place, normal, size, kind and tick; the oldest goes first. A decal disappears when the voxel below it does.

### Sound

- **Start from what exists.** `audio_source` (clip, volume, pitch, range, loop), `media.audio_probe` and `spatial_audio.blood` are there. Add group, priority, start tick and fade.
- **Two modes of one mixer.** In tests and for `audio.listen` it renders exactly 800 samples per tick (48,000 ÷ 60) and is repeatable bit for bit. In `play` it runs on its own thread with a list of time-stamped commands, so a slow tick can't cause a click.
- **Contact sounds.** `cabal_physics.Contact` already carries point, normal and impulse. Add the slip speed and both materials. Per tick at most 256 contacts, sorted by impulse and then by id, become excitations. A small body sounds higher: frequency goes with 1 ÷ size.
- **Material row:** 16 to 32 modes as {frequency ratio, loudness, decay}, roughness for sliding, and a noise burst for breaking. An agent can write such a row, and a tool can fit one to a CC0 recording.
- **Occlusion.** For each of 64 sources 5 rays through the bricks; the thickness of each material crossed lowers volume and high notes. **Echo.** 256 rays from the listener, 32 per tick, give the mean free path and absorption, and from them the decay time and the share that escapes to the sky. They steer one echo network of 16 delay lines. If the brick walk costs 10 ns per step and 100 steps per ray, that is 0.35 ms per tick (my estimate); sources can take turns.
- **Music:** sections with tempo and bar count, layers with volumes, transitions at the next bar, short stingers. Rules choose the section; the position follows the tick.
- **Limits:** 64 voices, 256 excitations per tick, 1,024 sources, 16 music layers, 10 minutes per decoded clip.

### Assets and their origin

- **Origin record**, a new field in `cabal_assets` instead of free-text tags: source link, author, licence as SPDX id, date, hash of the original, tool and version, model and its licence, prompt, seed, input hashes, changes made, credit line, `may_redistribute`.
- **`assets.audit`** fails on a missing record, an unknown licence, or a file in the pack that may not be redistributed. It writes the credits file and the credit lines for the video. C2PA [54] can export the same facts later.
- **Where files go.** GitHub warns above 50 MiB, blocks above 100 MiB and recommends at most 10 GB for `.git` [69]. LFS gives 10 GiB of storage and 10 GiB of downloads per month for free, paid from the owner's quota [70]. Releases allow 1,000 files below 2 GiB each, without a limit on downloads [71]. So: git holds recipes, manifests, prompts and files up to 1 MB, 50 MB in all; everything else goes into a release, and `cabal assets fetch` checks every file against its BLAKE3 hash.
- **Size of the pack** (my estimate): 40 materials × 3 maps of 2048² are 640 MB in BC form; meshes 100 MB; smoke cards 64 MB; sounds 70 MB; music 90 MB as FLAC; motion 20 MB. About 1 GB.
- **Generators stay outside.** `tools/content/*.toml` lists the tool, version, inputs and seed for each generated asset. The engine never calls a model. The result counts by its hash, because generators don't repeat bit for bit across machines.

### How an agent judges its content

Three layers. Only the first can block.

| Check, by computation | First threshold (my proposal) |
| --- | --- |
| Scale: size in meters against the size in the asset's own description | within 10 %; doors 1.9 to 2.4 m |
| Mesh: closed, no flipped or empty triangles, one part or a stated number | 0 errors in validator and importer |
| Texel density: median pixels per meter, spread between neighbours | 512 for scenery, 1,024 for hero things, at most 2×. At 2 m distance and 60° view a 2560-pixel picture shows 1,109 pixels per meter |
| Seams: color step across UV borders and tile edges against the step between ordinary neighbours | below 1.5× |
| Material: base color between sRGB 30 and 240, metal 0 or 1, normals of unit length in the right convention | 99 % of texels |
| Repetition: strongest peak of the picture's self-similarity at tile distance | reported, no gate at first |
| Placement: depth of overlap between solid things, gap below resting ones | below 2 cm; below 1 cm |
| Clothes: depth of skin above cloth over all clips | below 5 mm on 99.5 % of vertices |
| Motion: speed of a planted foot, depth below ground, jump at the loop point | below 3 cm/s; 2 cm; 2° per joint |
| Sound: loudness, true peak, clipping, loop clicks, start against the contact | −1 dBTP; start within 1 tick |

**Second layer: a vision model as adviser.** 3D-DefectBench asked 12 models yes/no questions about nine defects in generated 3D models. Averaged over the judges, recall was 0.355 and precision 0.354. The best model reached a correlation of 0.40 on geometry and 0.21 on texture, a trained person 0.52 and 0.31. Six plain views did as well as more views or depth pictures (author [65]). So `content.sheet` makes one picture with six views, a 1.8 m figure and a grey ball; the agent asks fixed yes/no questions; and every batch contains planted defects, so that the agent sees how many it misses today. Pictures still help: in a benchmark of game tasks, feedback by image or video raised one model from 41.1 % to 52.0 % (author [66]).

**Third layer: references.** A board of about 20 licensed or own pictures per scene fixes mood, palette and contrast as numbers: histogram, share of dark pixels, horizon height. FLIP [67] compares a scene only with its *own* approved picture, never with a photograph. The owner looks at one contact sheet per milestone.

### Tests that need no person

1. Skinned cylinder bent by 90°: software and GPU positions agree within 0.1 mm. Khronos sample models match reference pictures.
2. Save, undo and rollback in the middle of a transition give the same state hash on all three platforms.
3. 60 s of random input: planted feet below 3 cm/s, no knee bent backwards.
4. Particles after a jump to tick N equal particles after N ticks.
5. A ball of known mass falls on steel, wood and stone: the loudest frequency, decay and start tick match the material row. A wall between source and listener lowers the level by the stated amount; removing the roof shortens the echo.
6. `audio.listen` gives the same samples on all three platforms.
7. A folder of 60 planted defects: every computed check finds its kind, and clean assets pass.
8. `assets.audit` refuses a file without a record; `fetch` refuses a changed byte.

### What should change in the three specs

| Spec | Change |
| --- | --- |
| `models-and-animation.md` | Decision 3: "the inputs of a pose are state, the pose is computed from them". Add inertialized transitions, foot marks and foot IK, capsule leads, retargeting by joint name, detail levels, origin record, compressed textures, EXT_meshopt_compression and a clear message for Draco files. Name as later: motion matching, morph targets, faces, hair. "Morph-free" in the checks can stay |
| `sound.md` | Extend `audio_source` instead of a new component `sound`. Add contact and break sounds, occlusion and echo from the grid, music sections, streaming of long files, 800 samples per tick in the silent mode, and commands with time stamps for the live mode |
| `interface.md` | Add what a film-like demo needs: captions with start tick and length, title and fade, opacity and position animated by clips, a safe area for 21:9 and 9:16, and a switch that hides the interface in recordings |
| Two new specs | `effects-and-weather.md`: emitter, puff, decal and weather records, wind, limits. `content.md`: origin record, pack, audit, checks, contact sheet |

**Statements in the documents that are wrong or outdated.** `STATUS.md` lists skeletons and blending as missing, but `cabal_vfx/src/skeleton.blood` has skeleton types, pose blending and two IK solvers; missing are clips, skins and drawing. `sound.md` proposes a component although `AudioSourceComp` exists in `cabal_core`. The skeleton code computes joint positions only, so skinning also needs rotations. The `.glb` importer warns about textures and refuses files that require meshopt or Draco compression. The roadmap's "Not planned: an asset store" stays right, but a pack with origins and hashes is needed.

## 4. Build order

| Step | Size | Needs | Checked by |
| --- | --- | --- | --- |
| 1. Origin record, `assets.audit`, manifest, `fetch` | M | – | test 8 |
| 2. Content checks for mesh, scale, placement, sound; `content.sheet`; planted defects | M | – (texture checks after 4) | test 7 |
| 3. Mixer in memory, `audio_source` heard, `audio.listen`, then CoreAudio and Linux output | M | – | test 6; stalled ticks cause no click |
| 4. PNG, JPEG and KTX2 images in the import and the software renderer | M | rendering step 7 for the GPU | sample models |
| 5. Skins and clips in the import, `animator`, state machine, transitions, attachments | L | – | tests 1 (software) and 2 |
| 6. GPU skinning | S | 5; rendering step 3 | test 1 |
| 7. Walking body: capsule leads, foot marks, foot IK, coat chains, retargeting | M | 5; character mover of the physics report | test 3 |
| 8. Contact and break sounds from material rows | M | 3; voxel steps 5 and 6 for pieces | test 5 |
| 9. Occlusion and echo from the grid; music sections; captions | M | 3; voxel step 1; interface | test 5 |
| 10. Emitters as records, puffs, GPU particles, smoke cards, decals | L | rendering steps 3 and 9 | test 4; time per pass |
| 11. Weather: wind, rain, wetness, cloud map, lightning, plants | L | 10 | fixed scenes; same hash with drawing on and off |
| 12. Village: recipes, surfaces, props, traveller, sound and music | L | 1 to 11; voxel steps 1 to 7 | audit and checks pass; owner's look |
| 13. Camera path, offline recording with sound, credits | S | 12 | same input gives the same frames from the software renderer |
| 14. Motion matching, detail levels for people, faces, hair | L | 7 | search picks equal frames on all platforms |

Steps 1, 2, 3 and 5 can start now and side by side. A rough version of step 12 (grey houses, free clips) should exist after step 7, because the scene itself decides which later step matters most.

## 5. Bets

**1. Every broken piece gets its own sound from its inertia** (heard only). Zheng and James replace each piece by an ellipsoid with the same inertia and look its modes up in a small table [19]. *For it:* the voxel solver already computes mass and inertia, so rubble would sound right without a single recording. *Could kill it:* it may sound like glass bells instead of masonry, which is mostly noise. *Smallest experiment:* in the silent mixer, 70 pieces of a recorded wall collapse with three materials; compare spectrum and decay with five CC0 recordings and let the owner listen once.

**2. A motion database made from text** (state, as fixed data). Kimodo writes clips from prompts and foot paths, on a skeleton that Anny's "soma" rig matches [32][50]. *For it:* an agent could order the missing turn instead of searching for it. *Could kill it:* sliding feet, 10-second limit, styles that don't fit together, and no tested way to run it on this Mac. *Smallest experiment:* 30 clips on a rented card (walk, run, start, stop, turn, stairs), measured with our own foot and loop checks beside 30 clips from 100STYLE.

**3. An agent that improves content with checks and critic alone** (no engine state). *For it:* computed checks don't get tired, and picture feedback helps agents [66]. *Could kill it:* critics miss most defects [65], and scores can rise while pictures get worse. In another benchmark the best agent reached 41 %, and agents struggled to deliver "sufficient content" and "coherent presentation" (author [68]). *Smallest experiment:* 20 props with three rounds each, once with checks only, once with checks and critic; the owner ranks unlabelled sheets.

## 6. What not to do

- **Don't write a talking hero.** Faces, lips and eyes are the hardest thing to judge by computation and the first thing that people notice.
- **Don't put Fab, Mixamo, LAFAN1, AMASS or BONES-SEED files into the repository.** Their terms forbid it.
- **Don't start with learned controllers or learned motion matching.** The first needs a training cluster, the second saves only memory.
- **Don't simulate smoke in 3D at run time.** Baked cards, fog cells and puffs cover the demo.
- **Don't store particles in the simulation** unless a rule reads them. They cost hash time, undo memory and tick time.
- **Don't build on Steam Audio or Project Acoustics.** One copies the world and lacks a stated arm64 Linux build, the other is archived and wants static walls.
- **Don't use USD or MaterialX as engine formats, splats for things that break, or Git LFS** for a public project whose owner pays for each download.
- **Don't let a vision model pass or fail an asset,** and don't compare renders with photographs pixel by pixel.
- **Don't mix looks.** Low-poly kits beside scanned rocks look worse than either alone. Pick realistic scans and use the low-poly kits only for tests.

## 7. Open questions

1. Owner: does the story (masked traveller, storm, falling tower) fit? A visible face adds a large topic.
2. Owner: is content from generative models welcome in the public repository and the video, and must it be marked? Poly Haven and Quaternius advertise work without it.
3. Owner: are CC BY files with a credits page fine, or CC0 only? 100STYLE depends on it.
4. Owner: is renting an NVIDIA card allowed for motion, and who may run the large generators on this Mac? They use the GPU through a different path than the one that hung, but nobody has tried them here.
5. Measurement: time per million skinned vertices, per 100,000 particles and for the fog cells on the M4 Max. I found no published figures for Apple chips.
6. Measurement: cost of a sound ray through the brick grid, and whether echo from 256 rays is steady enough when the listener walks.
7. Measurement: how much of the first ten free models passes our importer unchanged?
8. Lawyer or owner: may raw outputs of Stable Audio 3 be published as files? My reading isn't legal advice.

**Not verified.** These pages refused or failed: the CMU motion library, the Sonniss sound bundles, Adobe's own Mixamo page (I cite Adobe's community answer), the Smithsonian's CC0 terms, and Blender's licence page. I leave their contents out. I also have no primary source for the cost of decals, foot IK, character cloth and HRTF.

## 8. Sources

- **Animation.** [1] [Animating large crowds on the GPU](https://arxiv.org/html/2505.06703v1): 10,000 skinned characters; [2] [Spring roll call](https://theorangeduck.com/page/spring-roll-call): springs and inertialization, with formulas; [3] [Learned motion matching](https://www.theorangeduck.com/media/uploads/other_stuff/Learned_Motion_Matching.pdf): times and memory of both methods; [example code, MIT](https://raw.githubusercontent.com/orangeduck/Motion-Matching/main/LICENSE); [4] [Code against data driven movement](https://theorangeduck.com/page/code-vs-data-driven-displacement): simulation bone, clamping.
- **Controllers, faces, hair.** [5] [ProtoMotions](https://raw.githubusercontent.com/NVlabs/ProtoMotions/main/README.md): physical controllers, training effort; [MimicKit licence](https://raw.githubusercontent.com/xbpeng/MimicKit/main/LICENSE); [6] [PARC](https://arxiv.org/abs/2505.04002): learned climbing over terrain; [7] [Audio2Face-3D](https://huggingface.co/nvidia/Audio2Face-3D-v2.3-Mark), [port for Macs](https://huggingface.co/aufklarer/Audio2Face-3D-v2.3-Mark-MLX): faces from sound, licence; [8] [Hair in Indiana Jones](https://www.advances.realtimerendering.com/s2025/content/Strand%20Hair%20in%20IJGC%20-%20Final%20Slides%20(Post-Conference).pdf): cost of strands.
- **Fog, smoke, clouds.** [9] [Volumetric fog in Assassin's Creed 4](https://advances.realtimerendering.com/s2014/wronski/bwronski_volumetric_fog_siggraph2014.pdf): cells and cost; [10] [Volumetric fog in Unreal](https://dev.epicgames.com/documentation/en-us/unreal-engine/volumetric-fog-in-unreal-engine): cost on PS4 and GTX 970; [11] [Six-way lighting for smoke](https://unity.com/blog/engine-platform/realistic-smoke-with-6-way-lighting-in-vfx-graph): baked smoke that reacts to light; [12] [Niagara fluids](https://dev.epicgames.com/documentation/en-us/unreal-engine/niagara-fluids-reference-in-unreal-engine): 2D for games, 3D for hero shots; [13] [Nubis Cubed](https://advances.realtimerendering.com/s2023/Nubis%20Cubed%20(Advances%202023).pdf): voxel clouds, times and memory.
- **Wind, plants, wet ground.** [14] [Wind in Ghost of Tsushima](https://www.gamedeveloper.com/design/using-vorticles-to-simulate-wind-in-i-ghost-of-tsushima-i-): one wind vector and small whirls; [15] [Vegetation in Crysis](https://developer.nvidia.com/gpugems/gpugems3/part-iii-rendering/chapter-16-vegetation-procedural-animation-and-shading-crysis): trunk and leaf movement; [16] [Wet surfaces](https://seblagarde.wordpress.com/2013/04/14/water-drop-3b-physically-based-wet-surfaces/): how water changes color and gloss.
- **Sound from physics.** [17] [FoleyAutomatic](https://www.cs.mcgill.ca/~kry/pubs/foleyautomatic/foleyautomatic.pdf): hits, sliding and rolling in real time; [18] [Sounds from rigid bodies](https://escholarship.org/content/qt41k3f19n/qt41k3f19n.pdf): modes computed ahead; [19] [Fracture sound](https://research.cs.cornell.edu/FractureSound/files/fractureSound.pdf): ellipsoid tables, counts and speed.
- **Sound tools.** [20] [Steam Audio](https://raw.githubusercontent.com/ValveSoftware/steam-audio/master/README.md), [simulation guide](https://valvesoftware.github.io/steam-audio/doc/capi/simulation.html): features, platforms, cost warning; [21] [Project Acoustics](https://github.com/microsoft/ProjectAcoustics): archived; [22] [SADIE II](https://www.york.ac.uk/sadie-project/database.html): head measurements for headphones, licence; [23] [Interactive music in Wwise](https://www.audiokinetic.com/en/public-library/2024.1.19_9223/?source=Help&id=understanding_interactive_music): states and stingers.
- **Free libraries.** [24] [Poly Haven licence](https://polyhaven.com/license), [API terms](https://raw.githubusercontent.com/Poly-Haven/Public-API/master/ToS.md): CC0, User-Agent; [25] [ambientCG licence](https://docs.ambientcg.com/license/): CC0, raw files allowed; [26] [Kenney](https://kenney.nl/support): CC0; [27] [Quaternius](https://quaternius.com/faq.html): two licences, no generated work; [28] [Freesound FAQ](https://freesound.org/help/faq/): licences per sound.
- **Libraries with limits.** [29] [Fab licence](https://www.fab.com/eula): no free redistribution; [30] [MetaHuman licence](https://www.metahuman.com/license): revenue limit.
- **Bodies.** [31] [MakeHuman licence](https://static.makehumancommunity.org/about/license.html), [asset packs](https://static.makehumancommunity.org/assets/assetpacks.html): CC0 and CC BY, pack by pack; [32] [Anny](https://raw.githubusercontent.com/naver/anny/main/README.md): body model as data, rigs, licences.
- **Motion that a public project can use.** [33] [Universal Animation Library](https://quaternius.com/packs/universalanimationlibrary.html): clips, CC0; [34] [100STYLE](https://www.ianxmason.com/100style/): size, CC BY 4.0, credit line.
- **Motion that it can't.** [35] [LAFAN1](https://raw.githubusercontent.com/ubisoft/ubisoft-laforge-animation-dataset/master/README.md): non-commercial, no derivatives; [36] [Bandai Namco motion data](https://raw.githubusercontent.com/BandaiNamcoResearchInc/Bandai-Namco-Research-Motiondataset/master/README.md): non-commercial; [37] [AMASS licence](https://amass.is.tue.mpg.de/license.html): non-commercial research; [38] [BONES-SEED licence](https://bones.studio/info/seed-license): small firms and research, no redistribution; [39] [Mixamo, answer in Adobe's community](https://community.adobe.com/questions-696/mixamo-faq-licensing-royalties-ownership-eula-and-tos-589400): no raw files.
- **Procedural content.** [40] [Procedural modeling of buildings](https://peterwonka.net/Publications/pdfs/2006.SG.Mueller.ProceduralModelingOfBuildings.final.pdf): grammar for buildings; [41] [Wave function collapse](https://raw.githubusercontent.com/mxgmn/WaveFunctionCollapse/master/README.md): method, contradictions, MIT; [42] [EZ-Tree](https://raw.githubusercontent.com/dgreenheck/ez-tree/main/README.md): trees, detail levels, GLB, MIT; [43] [Infinigen](https://raw.githubusercontent.com/princeton-vl/infinigen/main/README.md), [licence](https://raw.githubusercontent.com/princeton-vl/infinigen/main/LICENSE): nature generators, BSD-3; [44] [Terms of the National Map](https://www.usgs.gov/faqs/what-are-terms-uselicensing-map-services-and-data-national-map): public domain.
- **Generated meshes.** [45] [TRELLIS.2](https://raw.githubusercontent.com/microsoft/TRELLIS.2/main/README.md), [port for Macs](https://raw.githubusercontent.com/shivampkumar/trellis-mac/main/README.md), [DINOv3 licence](https://raw.githubusercontent.com/facebookresearch/dinov3/main/LICENSE.md): the port's background remover is non-commercial, so give it cut-out pictures; [46] [Hunyuan3D 2.1 licence](https://raw.githubusercontent.com/Tencent-Hunyuan/Hunyuan3D-2.1/main/LICENSE): excluded regions; [47] [UniRig](https://raw.githubusercontent.com/VAST-AI-Research/UniRig/main/README.md): automatic rigging, MIT.
- **Generated pictures and materials.** [48] [FLUX.2 klein 4B](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B), [licences of all FLUX.2 models](https://raw.githubusercontent.com/black-forest-labs/flux2/main/README.md), [mflux](https://raw.githubusercontent.com/filipstrand/mflux/main/README.md): licence; runs on Macs; [49] [Comfy Tatami](https://huggingface.co/Comfy-Org/Comfy-Tatami), [announcement](https://blog.comfy.org/p/comfy-tatami-open-weight-pbr-material): PBR maps, licence, training data, new Megascans terms.
- **Generated motion, sound, music.** [50] [Kimodo](https://raw.githubusercontent.com/nv-tlabs/kimodo/main/README.md), [limits](https://research.nvidia.com/labs/sil/projects/kimodo/docs/key_concepts/limitations.html), [NVIDIA's open licence](https://www.nvidia.com/en-us/agreements/enterprise-software/nvidia-open-model-license/): motion from text; [51] [Stable Audio 3 Small SFX](https://huggingface.co/stabilityai/stable-audio-3-small-sfx), [licence](https://stability.ai/community-license-agreement): speed claim, revenue limit; [52] [ACE-Step 1.5](https://raw.githubusercontent.com/ace-step/ACE-Step-1.5/main/README.md): music with layers, MIT, Macs.
- **Rights and origin.** [53] [U.S. Copyright Office on generated works](https://www.copyright.gov/newsnet/2025/1060.html): what can be protected; [54] [C2PA](https://spec.c2pa.org/specifications/specifications/2.2/index.html): signed origin of media.
- **Formats.** [55] [glTF extensions](https://raw.githubusercontent.com/KhronosGroup/glTF/main/extensions/README.md): which are ratified; [56] [EXT_meshopt_compression](https://raw.githubusercontent.com/KhronosGroup/glTF/main/extensions/2.0/Vendor/EXT_meshopt_compression/README.md): decoding speed; [57] [OpenUSD](https://openusd.org/release/intro.html), [MaterialX](https://raw.githubusercontent.com/AcademySoftwareFoundation/MaterialX/main/README.md): purpose, licence; [58] [glTF Validator](https://raw.githubusercontent.com/KhronosGroup/glTF-Validator/main/README.md): checks and report.
- **Mesh, texture and font tools.** [59] [meshoptimizer](https://raw.githubusercontent.com/zeux/meshoptimizer/master/README.md): simplification, clusters; [60] [xatlas](https://raw.githubusercontent.com/jpcy/xatlas/master/README.md): UV unwrapping, MIT; [61] [Basis Universal](https://raw.githubusercontent.com/BinomialLLC/basis_universal/master/README.md): KTX2, BC7, Apache 2.0; [62] [Google Fonts](https://raw.githubusercontent.com/google/fonts/main/README.md): font licences.
- **Hardware.** [63] [Metal feature tables](https://developer.apple.com/metal/Metal-Feature-Set-Tables.pdf): BC textures on Apple9; [64] [MacBook Pro specifications](https://support.apple.com/en-us/121553): memory bandwidth.
- **Judging content.** [65] [3D-DefectBench](https://arxiv.org/pdf/2607.10826): how well vision models find defects; [66] [GameDevBench](https://arxiv.org/abs/2602.11103): effect of picture feedback; [67] [FLIP](https://raw.githubusercontent.com/NVlabs/flip/main/README.md): picture difference, BSD-3; [68] [GameCraft-Bench](https://arxiv.org/abs/2606.17861): what agents' games lack.
- **GitHub.** [69] [Large files on GitHub](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github), [repository limits](https://docs.github.com/en/repositories/creating-and-managing-repositories/repository-limits); [70] [Git LFS billing](https://docs.github.com/en/billing/concepts/product-billing/git-lfs): quota; [71] [GitHub Releases](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases): file count and size.
