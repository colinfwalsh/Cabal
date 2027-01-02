# Spec: effects, air and light

**Status:** in every screenshot, what breaks throws chips and gives off dust. A game can have a sky, haze with sunbeams, and an eye that gets used to the dark, and an agent can ask in numbers what a picture is like. [`examples/mill/first_light.game.json`](../../examples/mill/README.md#first-light) shows all of it. On a GPU, and so in `cabal play`, all but the chips is drawn, [near the software's](gpu-renderer.md#checks). Clouds, rain, wind, wet ground, smoke, sparks and water don't exist yet.

## Decisions

1. **The state holds what broke, not particles.** Where each chip and each bit of dust is follows from a small record and the tick. A rewind, a saved game and a replay show the same picture, to the byte, and nothing has to be stored for that.
2. **Nothing that is drawn acts on the simulation.** No chip pushes anything, and the world hash doesn't know the records.
3. **The same bits everywhere.** The software renderer uses only `+ - * /`, square roots and rounding for all of this, and gives the same picture with every number of threads.
4. **Always kept.** The engine keeps the records whether anybody looks or not. Otherwise a picture would depend on when somebody began to look.
5. **Air is state, what somebody has seen is not.** Sky and haze belong to the game and its hash. The eye that gets used to the light belongs to whoever looks.
6. **No noise.** Sunbeams come from exact shadow maps, not from single rays that later pictures would have to average. So each picture is finished by itself.

## Records

`break_records.blood` in `cabal_runtime`. A record has the tick, the place, the radius, how much broke, the material, a push, the height of the ground below, how far the way around it was open, how long it lasts, and a seed. All of them are whole numbers, so a saved game holds exactly what the engine has.

| What | When it leaves a record |
| --- | --- |
| Explosion, by a rule or by a call between two ticks | for what turned to dust, and for each place where lumps broke off |
| A blow while the collapse is on | for what it crushed and broke. A blow of 5 kJ or more also grinds the surface that it hits, even if nothing breaks |
| A building that gives way | for the faces where parts broke off |
| Rubble that is crushed or that turns to dust because too much moves | for all of it |

- **At most 256.** With the next one, those with the least dust left join the nearest of the same material, until 224 are left. The one that stays keeps its place and its way and gets the other's dust, so nothing that is seen jumps. Breaks more than 8 m apart are never joined, and a tick apart counts as 5 cm. If that isn't enough, those with the least dust go. The order is that of the records themselves, not that of the memory.
- **They end by themselves,** when the dust is gone and the chips are, after 20 seconds at the latest unless the dust hangs longer.
- **The ground below is looked at again** every 64 ticks, each record at another tick.
- **What stands in the way is looked at once,** when it breaks: in eight level directions at the height of the break, up to 12 m far. Only fixed bodies and buildings that stand still count (`break_walls.blood`).
- `engine.status` says in `voxels.dust` how many there are and how much dust is in the air.

A material's `look` says what it gives off: `dust` and `chips` from 0 to 1, `dust_sec`, and `dust_color`. Without them the kind of material decides: brick, concrete and plaster dust a lot and timber a little. Iron gives a few chips, steel nothing, and glass chips without dust.

## Chips

`soft_chips.blood`. Up to 64 for each record, fewer for small breaks. They fly along a curve with drag, turn on the way, hop once and lie there until they shrink and are gone. They are lit like the scene and leave a dark spot where they lie.

**A chip lies on what is below it in the picture.** A ray finds that out anew for each picture, from at most 2.5 m above the ground that the record knows. If the rubble under a chip moves on, the chip lies on the next thing down. It never hangs in the air, but it can change its height from one picture to the next. One that would be inside of something isn't drawn, be it voxels or a simple shape. Inside of a model made of triangles it lies at the bottom.

**A wall stops a chip.** It springs back up to 60 % of the rest of its way, most of them less, and falls down there. The record knows how far the way was open when it broke, so chips stay where they are when that wall falls later.

## Dust

`soft_dust.blood`. Each record has up to 8 balls of it that fly off, slow down, grow, rise a little, sink and thin out. A ball is thickest in the middle and has no edge. New dust needs about a quarter of a second to get thick, so no ball is there all at once. The sun lights it, and other dust and walls shade it. For each lamp a ball looks at up to 40 places for what stands in the way. They stand still in the world and count less towards the rim, so a ball that drifts behind an edge loses the light little by little.

**Much dust is heavy and rolls outwards** (`dust_flow.blood`). What falls pushes the air out of its way. So the dust of many breaks close together sinks and runs along the ground, away from where most of it is, up to 14 m. Above the ground it goes less far, and a single blow has nothing that pushes it. It follows from the records of the picture's tick alone.

**The balls are added up first and torn then** (`soft_billows.blood`). A coarse grid of rays knows for 24 distances how much dust all balls together have there. Two sizes of billows, a noise of our own that repeats after 32 steps, then decide what of it is there: thin dust gets holes and torn edges, thick dust stays whole. The billows move along with the dust, lie flatter near the ground, and shade themselves a little, so a cloud has relief instead of the outlines of balls.

Each pixel reads the grid for the distance of its own surface, so there is no line where dust meets a wall. If more than 3 million crossings of a ray with a ball come together, the rays are farther apart. A surface behind dust that lets less than a thousandth through isn't lit, because nobody sees it.

## The air of a game

`render.get_air` and `render.set_air` read and write it, in `air_state.blood`. It is state of the game: saved, undone, and part of the game's hash. `like` starts from a common case and puts numbers into the state, never the word. What the call names besides is laid over it, and `null` takes a part away.

| `like` | Sun | Sees | Haze |
| --- | --- | --- | --- |
| `clear_day` | 50° high | 100 km | none |
| `hazy_day` | 45° | 20 km | 0.002 per metre at the ground, thinner over 100 m |
| `clear_evening` | 6° | 80 km | none |
| `hazy_evening` | 8° | 25 km | 0.006, over 60 m, scatters more onward |
| `foggy_morning` | 12° | 15 km | 0.04, over 15 m |
| `dusty_room` | as it is | as it is | 0.03, the same at every height of a room |

The sun is the brightest directional light. `sun` turns that light, so there is one place where its direction is kept. A game without `air` looks as it did before there was any: background and light come from its two colours.

## Sky

`soft_sky.blood`, after Hillaire, "A scalable and production ready sky and atmosphere rendering technique" (2020). Four numbers describe it: how far one can see, how much air and how much ozone there is compared to the earth, and the colour of the ground. The colours of the sky and of the sunlight follow from them and the height of the sun. The colour of the sun's light in the game doesn't matter then, only how strong it is.

It is the background, it lights surfaces and haze, and it is seen in mirrors and through windows. The tables for one height of the sun take 0.3 ms for each picture.

## Haze

`soft_air.blood`, `air_light.blood`, `air_grid.blood`. Haze has a density (the light lost per metre), a height `base` where it is densest and below which there is none, a height over which it gets thinner, a colour, and a number `forward` for how much it scatters onward. Up to 16 boxes of denser air can be placed, for a room or a valley.

A coarse grid of rays goes through the picture. Each ray has up to 32 steps. For each step it knows how much light the air there sends to the eye: from up to 4 suns with their shadows, from up to 16 lamps, from the sky, and from light that walls sent back. Each pixel reads that up to the distance of its own surface.

A lamp counts only where the air can show it: if the densest air in its reach would take less than 1.2 % of its light over its whole range, it is left out. A wall beside such a lamp gets a hundred times as much light as the air does, and finding what stands in the way of its light took a tenth of a picture.

**Sunbeams.** The shadows of the sun come from maps with exact depths (`sun_map.blood`), not from single rays. The light on a stretch of a ray is the share of the stretch that lies in the sun. So a beam has the right width from the first picture on and needs neither noise nor earlier pictures.

**The dust of a break** takes part where a game has haze: the beam lights it, it dims the beam behind it, and it throws its shadow into the air and onto what the sun would have lit. Without haze it looks as it did.

**The sun lights dust only as far as one sees.** A ray knows the dust on it in 24 stretches, and for each the share that lies in the sun. The stretch in which the ray meets a surface counts up to there, and nothing behind it lights the dust before it. Otherwise a closed shutter of 2.4 cm with the sun behind it has a shaft of light in front of it, because a stretch is longer than that.

**Light goes astray in dust** (`spread_in_dust` in `air_dust.blood`). Of the light that a grain takes out of a beam, most goes on in nearly the same direction, and after a few grains it is somewhere beside the beam. The shadow of the dust is a grid across the sun's direction, and layer by layer a part of what the dust took from a place of it moves on to the places around. So a narrow beam ends in thick dust and leaves a soft glow, while a wide one gets through much deeper. Red, green and blue fade each at their own speed, so brick dust glows red where little light gets, and light stays longer in pale dust than in dark. How fast it fades and how long it stays follows from the theory of diffusion and the mean colour of the dust in the picture. Where light enters a cloud, much of it soon leaves again, so the sunny side has less of it than the inside. The grid begins with what the walls let in: the edge of a hole is an edge there too.

## The eye

`render.set_post_fx` has a fixed `exposure`, and `eye` for one that follows the picture. It aims at an average brightness of 0.18, leaves out the darkest and the brightest tenth, makes up for the share `makes_up` of the difference, stays between `least` and `most`, and has one speed for the dark and one for the light.

**What an eye has seen belongs to whoever looks, never to the game.** The game stores only how its eye works. So its hash doesn't depend on whether, how often, or at which size somebody draws.

| Who looks | Which picture they get |
| --- | --- |
| `render.screenshot` with `post_fx: true`, `render.capture_fx` | that of an eye which has looked at this picture for a long time. The same state, place and size give the same picture, to the byte |
| the same with `eye_was` | that of an eye which saw the earlier picture. The answer says `eye: {factor, at_sec}`; give it back as `eye_was`, and the eye moves on by the game's time between the two pictures |
| `cabal play` | the window keeps its eye from picture to picture. It moves by the game's time, never by the clock, and stands still while the game does. A replay shows the same again except for the times at which its pictures fall |
| after a rewind, and on the way back | the eye moves by how far the game's time went, in either direction. After a big jump it has settled. Another camera or another game begins with a settled eye |

A screenshot without `post_fx` leaves out exposure and eye, as before.

**Light scatters in the eye** (`soft_glare.blood`). `glare` is the share of all light that doesn't arrive where it should but around it, from 0 to 0.5; without it, none does. 0.1 to 0.2 puts a soft halo around lamps and around a hole through which the day comes into a dark room, and 0.35 already looks like fog. There is no threshold above which a thing begins to glow, so nothing jumps, and the picture as a whole gets neither brighter nor darker. The halo falls off with the square of the distance and reaches a quarter of the picture's height, at every size of picture. It lies between the exposure and the curve that fits light to the screen.

## What a picture is like, in numbers

`render.capture_fx` answers `picture`, so an agent can judge without looking (`picture_report.blood`):

- `light` is `too_dark` if at least 60 % of the pixels are nearly black (below 12 of 255), `burnt_out` if at least 25 % are nearly white (from 250), else `fine`. `dark_part` and `burnt_part` are the shares.
- `beam.visible` says whether light stands in the air: it is brighter than the air beside it by at least 0.03 of what a screen shows, in at least 0.5 % of the picture. `brighter_by`, `covers`, `x` and `y` say how much, how large and where.

The interface doesn't count. Clouds of dust, gaps between them and the edges of windows are not taken for beams. A test of a game can ask for all of this with `picture`; `examples/mill/tests/mill.test.json` has two that do.

## How right it is

The path tracer has the same air, sky and dust and is the judge. Light is the mean before tone mapping; the error is that of tiles of 16 × 16 pixels at 320 × 180, with 256 paths for each pixel; FLIP compares finished pictures, and in brackets stands what chance in the reference alone gives.

| Scene | Light | Correct | Error | FLIP | What one sees |
| --- | --- | --- | --- | --- | --- |
| A hazy room, sun through one hole | 0.025 | 0.028 | 12 % | 0.10 (0.12) | the glow around the hole is too weak |
| Lamps in fog | 0.339 | 0.304 | 12 % | 0.17 (0.04) | fog far from the lamps is too bright |
| A house in haze at noon | 0.748 | 0.745 | 2.2 % | 0.05 (0.03) | hardly anything |
| The same with a low sun | 0.480 | 0.490 | 4.0 % | 0.09 (0.04) | rooms behind the hole and the windows are too bright |
| Dust that falls through a beam | 0.020 | 0.022 | 34 % | 0.13 (0.11) | the glow around the hole is too weak, more so than in haze |
| Mirrors under a sky | 0.246 | 0.247 | 3.4 % | 0.05 (0.02) | a rough golden ball is a little too bright |
| A room lit by the sky through a hole | 0.014 | 0.014 | 6.1 % | 0.03 (0.03) | nothing that stands out from the noise |
| The mill under a sky, noon | 0.264 | 0.264 | 0.1 % | 0.01 (0.01) | nothing |
| The same with a low sun | 0.067 | 0.067 | 0.2 % | 0.01 (0.01) | nothing |

"First light" in the mill, seen by an eye that is 30 times open, with 1,024 paths:

| Moment | Light | Correct | Error | FLIP | What one sees |
| --- | --- | --- | --- | --- | --- |
| before the blow | 0.00003 | 0.00003 | 52 % | 0.03 (0.03) | nothing: both are nearly black. Only the posts are a trace too bright |
| half a second after it | 0.004 | 0.005 | 43 % | 0.24 (0.11) | the dust by the hole is an even tan and should glow, whitest at the hole |
| ten seconds after it | 0.014 | 0.014 | 5.3 % | 0.18 (0.09) | room and beam are right; a few bright specks stand on narrow edges, and only the software shows chips |

The same in [Load-bearing](../../examples/load_bearing/README.md), whose hall has pale dust and an eye that is up to 24 times open, with 128 paths. Three blows open its wall:

| Moment | Light | Correct | Error | FLIP | What one sees |
| --- | --- | --- | --- | --- | --- |
| just after the second blow | 0.009 | 0.010 | 12 % | 0.17 (0.13) | chips, which only the software shows |
| just after the third, in the thickest dust | 0.013 | 0.025 | 47 % | 0.35 (0.16) | the dust in the hole is tan and should be white, and its glow in the room is less than half as strong as it should be |
| five seconds later | 0.008 | 0.008 | 12 % | 0.19 (0.20) | nothing that stands out from the noise |
| the third blow, seen from outside | 0.210 | 0.217 | 5.7 % | 0.12 (0.06) | the cloud is a little too tan |
| the mill falls, half a second after its walls break | 0.115 | 0.114 | 5.9 % | 0.11 (0.05) | chips, which only the software shows |
| the same six seconds later, when dust covers the yard | 0.100 | 0.094 | 15 % | 0.15 (0.05) | the dust is about a fifth too bright and its edge is too sharp |

The two tables of moments are older than the last change of the bounced light, which chose other directions for its rays, and older than the rule that the sun lights dust only as far as one sees. Dark rooms may be a few points better or worse today, and dust before closed shutters is better.

`cabal_bench calm` moves the camera, or a brick through the beam, and compares pictures that follow each other. In the mill with a hole in its wall the mean FLIP value between neighbours is 0.014 with haze and 0.021 without while the camera moves, and 0.006 and 0.003 while the brick falls. In a room that is lit through a hole the bounced light holds still while the brick falls, 0.004 with haze and 0.001 without. While the camera moves it still flickers more than anything else, 0.032 and 0.034.

## What it costs in software

Time of a picture with haze as a multiple of the same picture without it. Best of 18 pictures each, in turns, on an M4 Max with other programs running (load 13 to 22).

| The mill at 1280 × 720 | 1 thread | 8 threads |
| --- | --- | --- |
| three views from outside, two from inside | 1.12 to 1.31 | 1.12 to 1.34 |
| "first light", half a second and ten seconds after the blow | 1.34 and 1.30 | 1.33 and 1.29 |
| while it falls, in up to 234 clouds of dust | 1.18 to 1.41 | 1.14 to 1.36 |

**Small pictures pay a larger share,** because much of the work doesn't depend on their size: about 70 ms with one thread and 11 ms with eight in "first light", which takes 2.1 times as long at 320 × 180.

A sky adds 4 to 5 %. An eye adds about 1.5 ms at 1280 × 720 with one thread. Without haze, sky and eye a picture costs no more than before.

## On the GPU

Everything below has run on an M4 Max, in small pictures that are [near the software's](gpu-renderer.md#checks) and in whole games, except for what came later. Chips, torn dust that rolls outwards along the ground, and the way the eye counts brightness now have run in small pictures, but not in a whole game. The glare of the eye has only been checked on the processor, as all these shaders are, and Apple's compiler accepts it in CI.

**The air** (`gpu_air.blood`, `air_shaders.blood`). One pass computes the light on 32 steps of a ray for each corner of a square of 8 × 8 pixels: the sun with its shadow maps, lamps, sky, boxes and the shadow of dust. The passes that draw surfaces and the background read it. Three more passes count the brightness of the picture and set the eye, and with `glare` a few small ones scatter its light. Its past comes from the processor and its new state goes back there, so the window and a single picture follow the same rules as in software.

`scripts/check_air_shader.py`, a part of `scripts/check.sh smoke`, compiles the text of these shaders as C++, runs them over four scenes and compares them with the software renderer. The light of the sky on surfaces and in mirrors, what haze leaves of a lamp, the eye and its glare agree to 5 or 6 digits. The light in the air differs by 0.2 to 3 % on average: a step of these rays can reach through a wall, where the software ends them at the surface. The light that a low sun's sky sends into open air differs by 11 % on average. About 20 mistakes made on purpose in the text were found.

**The dust** (`gpu_dust.blood`). It places the balls with the code of the software renderer and plans three passes: the light on each ball, all balls in a small picture, and the small picture over the scene. The small picture has half the width and height, with more dust a third or a quarter. If the balls then still cover more than four whole pictures, the smallest are left out, and the last ones fade. In the mill at 1280 × 720 the boxes around the balls cover 1 to 6 whole pictures from outside and 5 to 33 from the yard. That needs half the size from outside and a third in the thickest dust, and no ball is left out. For each pixel of the small picture the shader adds up the balls at 24 distances and tears the sum with the same billows as the software. In eight scenes, `scripts/check_air_shader.py` compares the shader on the processor with the software renderer. It measures each difference as a fraction of the mean software value for that scene. For the light on the balls the largest difference was under 0.00002. In the six scenes without haze the difference for the colour of pixels with dust averaged under 0.001 in each and peaked at 0.007.

**In haze each pixel of the dust looks for the sun itself,** in the shadow maps and up to its own surface, as in software. It looks every 0.3 m, at most four times in a stretch, and only where there is dust or next to it. Where the shadow begins between two looks, it halves the way up to three times.

**What it finds is lit by the formulas of the software for haze:** the sun and the light from around as the air gets them, in the colour that dust sends on, and dimmed by the air and the dust in front of it. The last two scenes have a closed gate of 2 cm with the sun behind it and a hole beside it, and the last also has light that surfaces throw back. There the colour is off by 0.008 and 0.003 on average, and by 2.1 and 0.9 in the worst pixel, at the edge of the beam, where the texels of the map decide. On an M4 Max, on 2027-01-02, the change that dust makes at a gate was off from the software's by at most 0.13 % of white in each colour behind the closed gate and 0.16 % in the beam at 320 × 180, and by 0.21 % and 0.31 % at 64 × 64. In `first_light` at 1920 × 1080 the pass took 4.5 ms, and 1.4 ms before it had these formulas.

Since then it finds the same light with less work: the depths of the 24 stretches and what belongs to them come in a table, the air is looked up once at each border between two stretches, and the light is found stretch by stretch, only as far as it is needed. Counted on the processor at the densest of three moments of the falling mill in `first_light`, that is 11,400 instructions for each pixel of the small picture instead of 16,900. The arrays in the shader take 1,536 bytes for each pixel instead of 2,640, and a test holds them there. How long the pass takes now hasn't been measured on a GPU.

Until 2027-01-02 the dust in haze had the formulas for clear air, and all the haze in front of it was dimmed as if it were behind it. That took the blue from the picture: two tests of a dusty gate on an M4 Max showed yellowish dust where the software's is nearly white. In the scene without light from surfaces that shader is off by 0.44 on average. Both tests passed, because they compared the mean of the three colours. Now they compare each colour, with limits that those pictures would miss.

**The chips** (`gpu_chips.blood`, `chip_shaders.blood`). The processor sends one row for each record and nothing for a chip. A pass places all of them: it throws the same dice as the software, follows the same curves, and reads what a chip comes to rest on from a map of the ground, which is the scene seen from above. A picture has at most four such maps, each for records whose ground differs by at most half a metre; chips of further records lie on the ground that the record knows. Then chips are drawn into the shadow maps and the scene like everything else. In software, chips took 6.5 to 16.5 ms of a processor for each picture of the falling mill at 640 × 360. The [small house comparisons](gpu-renderer.md#checks) passed on an M4 Max. The cost of the chip passes during the mill collapse remains unmeasured.

`scripts/check_chip_shader.py` runs them on the processor over three scenes with 5,248 chips. Dice, places in the air, sides, colours, corners and the choice of the chips that throw shadows are the software's. Two of three records in the first scene have walls around them, and chips stop there as in software. Of 2,261 chips that lie on something, 21 lie more than 3 mm elsewhere, by up to 1.4 m. Of 19 mistakes made on purpose in the lines about walls and falling, 14 were found; the other 5 can't change a picture.

**What differs from the software on purpose or for now:**

- **No light that walls send back, and nothing holds back the light of the sky.** So a closed room isn't dark on the GPU, and "first light" won't look there as it does in a screenshot. This is the largest gap.
- Light doesn't go astray in dust: its shadow is one number between that of a wide cloud and that of a narrow beam, so a narrow beam gets through too much. And what the dust turns aside doesn't light the room around it. At the dusty gate the picture lacks up to 0.12 % of white in red, 0.08 in green and 0.03 in blue for that, on average over a half of it, calculated on the processor.
- Without haze a roof above a ball of dust doesn't hold back light of the sky. As in software, the light of the sun on a ball is known at four points there, and that of a lamp everywhere at up to 40.
- Below a roof, chips lie on the ground and not on the rubble there: the map that they come to rest on is seen from above. They have no dark spot below them, only the shadows of the lights. Glass is drawn over them, and in software they are drawn over glass.

**What it costs.** In `first_light` at 1920 × 1080 the haze takes 0.8 to 0.9 ms of an M4 Max, and [the light that it throws back](gpu-renderer.md#light-that-the-air-throws-back) another 3.2 to 3.7 ms. The estimate before it ran was 0.3 to 0.5 ms at 1280 × 720 on a GPU of the M1 class, so the budget of 0.5 ms is missed by far.

What the sun's light on dust in haze costs since each pixel looks for it hasn't been measured on a GPU. Counted on the processor for 1920 × 1080, it reads the shadow maps 2.7 million times in the dark mill of Load-bearing and 3.2 million times after its fall. The pass for the air reads them 17 and 13.5 million times there.

## Limits

| Limit | |
| --- | --- |
| Records, and what a scene may have of them | 256 |
| Chips and balls of dust of one record | 64 and 8 |
| Pixels looked at for chips in one software picture | 4 whole pictures |
| Balls on the GPU, and in one tile of the picture | 2,048 and 256 |
| Chips in one picture of the GPU, and maps of the ground for them | 16,384 and 4 |
| Dust that a material may give | 60 seconds |
| Boxes of denser air | 16 |
| Suns and lamps that light the air | the brightest 4 and 16 |
| Density of haze | 10 per metre |
| How far one can see under a sky | 5 to 250 km |
| Eye | 1/1,000 to 1,000 times, 600 seconds |
| Shadows in the air | up to 1,024 m from the camera; beyond that everything counts as lit |

## What is missing or wrong

- Chips stop at walls that stood still when it broke, not at what falls or comes later. A wall lower than the break doesn't stop them, one that is only a little higher does so at every height, and between the eight directions a wall counts as straight.
- Dust flows through walls, isn't pushed by wind or by later explosions, and throws a shadow only where the game has haze.
- With the camera right in the dust, large parts of the picture are smooth.
- Where a game has no haze, the sun lights a ball of dust as a whole. One that reaches through a closed shutter is then lit on the dark side too.
- Mirrors don't show chips, dust and haze. Neither do the views for depth, normals and ids, `render.pick` and the reports: they tell what is there, not what hides it.
- How much dust a blow grinds out of a surface is a matter of looks, not of physics.
- **The haze of open land doesn't dim the sun,** neither here nor in the path tracer: the colour and strength of a light from far away are what arrives below the haze. Boxes of denser air do dim it, and a sky reddens and dims it.
- **In a very dark room an eye that opens wide shows faint soft blotches** on floor and walls, and bright specks on narrow edges. They come from the light that walls send back, for which each place looks around with only 32 rays; without air they are there too. Places near each other share what few rays found, so there are no square patches any more.
- **Right after a break, the glow in thick dust indoors is too weak:** less than half as strong as it should be in the worst moment, for a second or two. Light that dust has turned aside is known on a grid as fine as the dust's shadow, for one light from far away, and all dust in a picture counts with its mean colour.
- In thick fog, places far from a lamp are up to 1.45 times too bright. Rooms behind the windows of a hazy house are up to 1.4 times too bright when the sun is low, and single pixels at the edge of a box of air are off by 10 to 20 % of the brightest pixel.
- **The glow around a hole is too weak:** light that is scattered more than once on its way is only known at a few places. Beside the hole a finished picture is about 15 % too dark in haze and 25 to 40 % in dust.
- What sunlit dust sends to walls is only known roughly.
- A sky with the sun 4° below the horizon is up to three times too bright on its dark side, at very small values. A dim directional light can serve as a moon; there are no stars.
- The sun's disc is 30 times as bright as a white wall. The real one is 46,000 times as bright and would only be white as well.
- `beam` can miss part of a broad beam, so `covers` is a lower bound. In very dense haze the glow around a bright window can count as a beam.

## Checks

| Check | Where |
| --- | --- |
| A picture after a rewind, and one after saving and loading in the middle, is the one of that tick, to the byte | `break_picture_tests.blood` |
| Records don't depend on the order in which breaks come, stay below 256, keep nearly all dust when they join, know the walls around, and survive undo, rewind and saving | `break_tests.blood` |
| A game in which nothing breaks gives the same pictures as before | `break_picture_tests.blood`, `scripts/check_determinism.py` |
| Chips lie on what is below them and stop at walls, dust has no line at a wall, and a camera inside of dust sees only what is in front of it | `puff_tests.blood` |
| The same picture with every number of threads | `painter_tests.blood` |
| The plan for the GPU | `gpu_dust_tests.blood`, `shader_text_tests.blood` |
| Even fog leaves `exp(-density × distance)` of a lamp, sunlit fog is as bright as the formula says, and air that only scatters can't be seen in an evenly glowing room, in the path tracer and in software | `air_tests.blood`, `air_picture_tests.blood` |
| Shadow maps find what rays find | `sun_map_tests.blood` |
| Dust holds back light, throws its shadow into a beam, spreads a narrow one more than a wide one, and colours the room | `air_dust_tests.blood` |
| No sun gets through a closed gate into the dust before it, however thin it is and from wherever one looks, and the beam through the hole beside it stays | `air_dust_tests.blood` |
| The sky is as bright as 12,000 paths of light make it; the sun reddens as it sinks | `sky_tests.blood` |
| The eye is quick or slow however many pictures there are, and a viewer's eye goes by the time of the game | `eye_tests.blood`, `session_tests.blood` |
| Scattered light has a soft edge, the same shape at every size of picture, and makes no picture brighter | `glare_tests.blood` |
| Looking doesn't change the game, and the same state gives the same picture | `picture_answer_tests.blood` |
| Air in undo, rewind, hash and saved games; each word has its numbers | `air_state_tests.blood` |
| Beams are found, and clouds of dust and edges of windows aren't taken for them | `picture_report_tests.blood` |
| The shaders calculate what the software does | `scripts/check_air_shader.py`, `scripts/check_chip_shader.py`, `gpu_air_tests.blood`, `gpu_chips_tests.blood` |
| A room gets brighter and a beam stands in it when its wall breaks | `examples/mill/tests/mill.test.json` |
