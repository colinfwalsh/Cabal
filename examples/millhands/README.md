# Millhands

Forty people work in the hall of [the mill](../mill/README.md). They carry crates from two carts to four racks and back, pull the levers of six presses, turn three winches that lift sacks through the ceiling, sweep, and talk. Strike a wall, and those nearby start, look at you and step back. Sound the horn, and all of them leave by the nearest door that still exists. Let the porch fall into the main door, and they take the other one. No charge burns while anybody is near the mill.

```sh
build/cabal_cli test --project examples/millhands
build/cabal_cli screenshot millhands.game.json shot.png --ticks 300 --project examples/millhands
build/cabal_cli play millhands.game.json --project examples/millhands            # in a window, on a Mac
```

| Input | Key | Does |
| --- | --- | --- |
| `side`, `ahead` | W A S D | walk |
| `yaw`, `pitch` | the mouse or the arrow keys | look around |
| `strike` | left mouse button, E | swings the hammer at what is within 3 m: a wall breaks, a rack tips over |
| `horn` | H | everybody leaves. The east door opens |
| `rubble` | R | the posts of the porch break, and it falls into the main door. Not while anybody is below it |
| `fire` | F | lights the charges, if nobody is near. You have to be outside too |
| `clear` | C | everybody comes back in and goes on with their work |

| File | What it is |
| --- | --- |
| `millhands.game.json` | the game: things, rules, the machine of the figures, voxels, lamps |
| `cabal.project.json` | names the eight figures |
| `figures/*.glb` | eight builds and outfits with 20 joints and the same 19 clips each |
| `sounds/*.wav` | the horn, the east door and a press |
| `tests/people.test.json` | work, a blow at the wall, the horn with an open and with a blocked door, the lock, the way back in, and racks that stand when the horn sounds and fall on somebody when they are struck |
| `film.py` | plays the story once with the inputs of a player and writes 40 seconds of it as numbered pictures and a sound: `python3 examples/millhands/film.py build/cabal_cli build/millhands-film` |
| `build.py` | builds the game through the API and saves it. Who stands where, what they wear and how quick they are comes from `SEED` |
| `make_figures.py` | draws the figures and their clips, from the parts of [the walker's](../walker/README.md) |
| `make_sounds.py` | calculates the sounds |

## What makes a person here

1. **A body on legs** and a machine that picks the clips, as in [the walker](../walker/README.md). Who is hit by something loose falls limp, gets up and goes on.
2. **A way.** `ai.set_ground` in `build.py` says for which box the engine works out where one can walk, and for how large a person. The action `go_to` sends somebody to an entity or to the nearest of a tag. It raises a topic when they arrive and `no_way` when they can't. When the porch falls, the ground at the door changes, and those on their way turn round.
3. **Hands.** The actions `take`, `hold` and `let_go` move a hand to a thing and the thing with the hands. The crate follows the hands, and the hands stay on its sides. The levers and cranks run on the same curves as the hands that hold them.
4. **Data.** Everybody carries `job`, `mode`, `leg`, `pose` and `pace`. All of them share the same rules, with `each`. `wait` counts down to the next step, and its name stands in `then`.

Nobody walks in step because everyone starts somewhere else in their clip, has one of three paces, and takes some time of their own to understand the horn.

## The rules

| Rules | Do |
| --- | --- |
| `carry …` | a round of eight legs: take a crate from the cart, bring it to the rack, twice, and then both back |
| `pull`, `press`, `crank`, `a load goes …` | move the iron with the hands and the sacks with the cranks |
| `your turn …` | one of three speaks, the other two listen |
| `a blow nearby`, `startle`, `step back`, `look there`, `calm again` | what a blow does to those within 6 m |
| `heard`, `put it there`, `put it down`, `drop it`, `leave`, `run`, `safe` | after the horn: get rid of what the hands hold, and go |
| `no way out`, `up again`, `pinned`, `on firm ground` | for those who lie among things or stand between them: they may take steps of 1.2 m until they are out |
| `wriggles out` | the last resort: whoever has tried three times and still can't get out isn't held by racks and crates any more, until they stand on firm ground |
| `count …`, `it is locked`, `it is open`, `not now` | the lock. It asks twice: every 10 ticks it counts who is within 17.5 m of the middle, and the zone `Danger` knows who touches it now |
| `fire`, `burn`, `bang` | the charges. Their fuses burn only while the lock is open |

## Change it

Edit `build.py` and run `python3 examples/millhands/build.py build/cabal_cli`; for other clothes or clips edit `make_figures.py` and run it first. Then run the tests again. `ai.list_walkers` says who is on the way where, and `sim.events` with `"kinds": ["arrived", "no_way"]` who got there and who didn't, and why.
