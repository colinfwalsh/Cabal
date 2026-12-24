# Spec: effects

**Status:** what breaks throws chips and gives off dust in every screenshot. The passes for the GPU, and with them for `cabal play`, are written and have never run on a GPU. Weather, smoke, sparks and water don't exist yet.

## Decisions

1. **The state holds what broke, not particles.** Where each chip and each bit of dust is follows from a small record and the tick. A rewind, a saved game and a replay show the same picture, to the byte, and nothing has to be stored for that.
2. **Nothing that is drawn acts on the simulation.** No chip pushes anything, and the world hash doesn't know the records.
3. **The same bits everywhere.** The software renderer uses only `+ - * /`, square roots and rounding for all of this, and gives the same picture with every number of threads.
4. **Always kept.** The engine keeps the records whether anybody looks or not. Otherwise a picture would depend on when somebody began to look.

## Records

`break_records.blood` in `cabal_runtime`. A record has the tick, the place, the radius, how much broke, the material, a push, the height of the ground below, how long it lasts, and a seed. All of them are whole numbers, so a saved game holds exactly what the engine has.

| What | When it leaves a record |
| --- | --- |
| Explosion, by a rule or by a call between two ticks | for what turned to dust, and for each place where lumps broke off |
| A blow while the collapse is on | for what it crushed and broke. A blow of 5 kJ or more also grinds the surface that it hits, even if nothing breaks |
| A building that gives way | for the faces where parts broke off |
| Rubble that is crushed or that turns to dust because too much moves | for all of it |

- **At most 256.** The next one joins those that are close together in place and time and have the same material, until 208 are left. Breaks more than 4 m apart are never joined, and a tick apart counts as 10 cm. If that isn't enough, the oldest go. The order is that of the records themselves, not that of the memory.
- **They end by themselves,** when the dust is gone and the chips are, after 20 seconds at the latest unless the dust hangs longer.
- **The ground below is looked at again** every 64 ticks, each record at another tick.
- `engine.status` says in `voxels.dust` how many there are and how much dust is in the air.

A material's `look` says what it gives off: `dust` and `chips` from 0 to 1, `dust_sec`, and `dust_color`. Without them the kind of material decides: brick, concrete and plaster dust a lot and timber a little. Iron gives a few chips, steel nothing, and glass chips without dust.

## Chips

`soft_chips.blood`. Up to 64 for each record, fewer for small breaks. They fly along a curve with drag, turn on the way, hop once and lie there until they shrink and are gone. They are lit like the scene and leave a dark spot where they lie.

**A chip lies on what is below it in the picture.** A ray finds that out anew for each picture, from at most 2.5 m above the ground that the record knows. If the rubble under a chip moves on, the chip lies on the next thing down. It never hangs in the air, but it can change its height from one picture to the next. One that would be inside of something isn't drawn.

## Dust

`soft_dust.blood`. Each record has up to 8 balls of it that fly off, slow down, grow, rise a little, sink and thin out. A ball is thickest in the middle, has no edge, and billows. The sun lights it, and other dust and walls shade it.

A coarse grid of rays knows for 24 distances how much light gets through and how much the dust adds. Each pixel reads that for the distance of its own surface, so there is no line where dust meets a wall. If more than 3 million crossings of a ray with a ball come together, the rays are farther apart.

## On the GPU

`gpu_dust.blood` places the balls with the code of the software renderer and plans three passes: the light on each ball, all balls in a small picture, and the small picture over the scene. The small picture has half the width and height, with more dust a third or a quarter. If the balls then still cover more than four whole pictures, the smallest are left out, and the last ones fade.

In the mill at 1280 × 720 the boxes around the balls cover 1 to 6 whole pictures from outside and 5 to 33 from the yard. That needs half the size from outside and a third in the thickest dust, and no ball is left out.

**It has never run on a GPU,** and Metal's compiler hasn't seen it. All shaders are compiled together, so a mistake in this text would stop every picture of the GPU, and `cabal play` draws dust as soon as something breaks. The first thing to run is the stage `small` of `scripts/gpu_runs.py`, which ends with a small picture of dust. What was checked without a GPU:

- The plan, the lists of balls and the sizes, with the stand-in for a GPU.
- Each pipeline names a shader that exists, and the slots that its text reads.
- Once, by hand: the text of the shaders, compiled as C++ and run on the processor over the depths of the software renderer. It differed from the software picture by 3 of 255 on average where there is dust, and by 21 at most. Shadow maps were replaced by something simple.

It differs from the software renderer on purpose: a roof above the dust doesn't hold back light of the sky, and the light on a ball is known at four points. **It draws no chips.** They would need a list of small boxes for each picture, about 16,000 at most, with their places from the processor, and one more draw call; the rays that let them lie on rubble cost the processor time in every picture.

## Limits

| Limit | |
| --- | --- |
| Records, and what a scene may have of them | 256 |
| Chips and balls of dust of one record | 64 and 8 |
| Pixels looked at for chips in one software picture | 4 whole pictures |
| Balls on the GPU, and in one tile of the picture | 2,048 and 256 |
| Dust that a material may give | 60 seconds |

## What is missing or wrong

- Chips fly through walls that stand in their way.
- Dust doesn't flow around walls, isn't pushed by wind or by later explosions, and throws no shadow on the ground.
- Mirrors don't show chips and dust. Neither do the views for depth, normals and ids, `render.pick` and the reports: they tell what is there, not what hides it.
- How much dust a blow grinds out of a surface is a matter of looks, not of physics.
- From far away, many small breaks at once look like balls of cotton.

## Checks

| Check | Where |
| --- | --- |
| A picture after a rewind, and one after saving and loading in the middle, is the one of that tick, to the byte | `break_picture_tests.blood` |
| Records don't depend on the order in which breaks come, stay below 256, and survive undo, rewind and saving | `break_tests.blood` |
| A game in which nothing breaks gives the same pictures as before | `break_picture_tests.blood`, `scripts/check_determinism.py` |
| Chips lie on what is below them, dust has no line at a wall, and a camera inside of dust sees only what is in front of it | `puff_tests.blood` |
| The same picture with every number of threads | `painter_tests.blood` |
| The plan for the GPU | `gpu_dust_tests.blood`, `shader_text_tests.blood` |
