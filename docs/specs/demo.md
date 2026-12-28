# The demo, second version

[Load-bearing](../../examples/load_bearing/README.md) can be played through today, in plain colours and without people. This is the plan for the version that shows the whole engine. What the first version does stays, and its tests go on passing.

**The rule:** the player does everything that happens, the engine calculates it at that moment, and the same input gives the same hash. No shot is a film.

**What people should remember** is one thing: a building full of people that you break with your own hands, and a program that watches you, tries sixteen ways to save it while you wait, and builds the one that holds.

## The course

About five minutes. The shots in **bold** are new, the others get people, light and sound.

| Shot | What you do | What happens |
| --- | --- | --- |
| **1 The valley** | nothing yet | first light over hills, haze in the river bed, birds. The camera comes down to an empty yard |
| 2 It is built | press Start | the mill rises wall by wall |
| **3 The shift** | walk in with forty people | they carry crates, turn the winch, sweep and talk. A line shaft drives the machines, a hoist lifts sacks |
| 4 First light | strike the wall | the sun falls through your hole into the dust, and your eyes get used to it. Those nearby look up |
| 5 Weight | strike a rack | the racks topple. Whoever is hit falls and gets up again |
| **6 The horn** | pull the lever | everybody leaves by the nearest way. Rubble blocks the main door, so they take the other. The charges are locked until the last one is out |
| 7 Load-bearing | choose posts, set off charges | the mill comes down, and its dust rolls through the yard |
| 8 Back, and another way | press R | time runs back, the same collapse has the same hash, another post gives another one |
| **9 The agent** | press G | a program joins the running game through its public interface. Sixteen small pictures show sixteen test worlds in which it sets off your charges against sixteen ways to put in steel. It says why it takes one, and builds it |
| 10 It holds | set off everything | the mill stands, and the people come back in |
| **The end** | look | the time of every picture you saw as a curve, the hash of the course, how many people, voxels and bodies there were, and where to get all of it |
| **After it** | play | the yard with switches: no gravity, night with a hundred lamps, a thousand boxes, glass, slow motion |

**Two players:** the same course in two programs with 100 ms between them. Both strike the same wall, and both have the same hash at the end. This comes last, because matches can't be played through the API yet.

## Which part of the engine is seen where

"All features" shall be something that a script can count: every kind of component, action, check and trigger, and every group of methods in `engine.describe` is used by the game, by its agent or by its tests. `scripts/check_demo.py` lists what is missing. On December 26 the game used 21 of 34 actions, textures, haze and a sky, and no figures yet.

| Part | Shot | Today |
| --- | --- | --- |
| Voxels, recipes, charges, loads, slices | 2, 4, 7 to 10 | in the game |
| Moments, replay, hashes, lines of the last run | 8 | in the game |
| Bodies, stacks, joints with motors and limits | 3, 5, 7 | lamps on chains only |
| Figures, state machines, hands that reach, falls | 3, 5, 6, 10 | works in [Walker](../../examples/walker/README.md) |
| Ways, crowds, behavior trees, blackboards | 3, 6 | a mesh of one level that doesn't follow what breaks |
| Sky, haze, sunbeams, dust, the eye | all | software renderer and GPU, whose pictures are less than 0.6 % apart |
| Textures, normal maps, glass, cut-outs, recipes for materials | all | software renderer and shaders |
| Ground from noise, particles | 1, after it | [Valley](../../examples/valley/README.md) has walkable hills, planted trees, a fenced road and a kiln with smoke and sparks. Leaves fall in the wind. The mill site is empty |
| Sound with voices, hits, slides and rubble, walls that muffle, echo | all | in the game; music is missing |
| Interface, own font, pictures, focus, gamepad | all | text and buttons only |
| Prefabs, springs, clips | 3, 5 | one clip |
| Agents: leases, watches, capsules, tasks, expectations, undo | 9 | works, not in a game |
| Packets, delay, rolling back | two players | methods without a match |
| Project, recording, film, play tests, export | the end | works, except for a program to download |

## Steps

Each leaves a demo that can be played, and passes `scripts/check.sh`.

| | Step | Done when |
| --- | --- | --- |
| D1 | **Rubble that stays and rests** | half of the mill's mass or more lies there afterwards, and everything rests within 15 seconds |
| D2 | **Looks:** textures, light, dust, glare | pictures of all shots by day, in haze and at dusk, from the software renderer |
| D3 | **People,** in a scene of their own | forty people work and find their way out, also when the door is blocked |
| D4 | **The same on the GPU:** haze, sky, eye, textures, figures, chips, glare, light that bounces through the bricks, dark closed rooms | each effect is as near to the software renderer as the plain picture is, and the collapse takes at most 8 ms of GPU time at 1920 × 1080 on an M4 Max |
| D5 | **The valley:** ground that is seen, collided with and walked on, trees and fences as prefabs, smoke, leaves and sparks as particles | the player can walk from the hill to the mill, and nothing outside the wall falls through the ground |
| D6 | **The agent:** test worlds beside the running game, their pictures on the screen, steel, a recorded session | it finds steel that holds for 60 random choices of posts, in at most 30 seconds each, while the game goes on at 60 pictures a second. The program is a script without a language model, so that anybody can run it, and any agent can take its place |
| D7 | **All of it together:** the ten shots, the end, the yard with switches, play tests | `check_demo.py` finds nothing missing, and 200 random players finish without an error |
| D8 | **Sound:** a collapse without gaps, echo of the hall, walls that muffle | measured loudness in each shot, and people who listen |
| D9 | **Two players** | same hash after the whole course with 100 ms delay and 2 % lost packets |
| D10 | **To take home:** a film of 1920 × 1080 with 60 pictures a second from a recording, a program to download, the origin of every asset | somebody who has never seen Cabal starts it with one command |

D1 to D3 can go on at the same time, and so can D5, D6 and D8. D4 needs a Mac whose GPU is free, one program at a time, smallest first.

## What it may cost

On an M4 Max at 1920 × 1080, with 60 pictures a second:

- **A tick:** at most 4 ms while people work, 12 ms at worst while the mill comes down, with one thread.
- **A picture:** at most 8 ms on the GPU and 4 ms on the processor, in every shot.
- **Memory:** at most 2 GB, with the moments kept for going back.
- **The start:** at most 2 seconds until the first picture.

`check_demo.py` measures each of them, and the end of the demo shows them for the computer that it runs on.

## What it won't claim

- It isn't as rich as a scene by artists with scanned objects. All of its content is made by scripts in this repository.
- It isn't proof that the engine is faster than others. That takes the same scene in each of them.
- **No one dies in it.** People fall and get up, and the building is empty before anything goes off.
