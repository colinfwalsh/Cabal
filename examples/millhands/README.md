# Millhands

Forty people work in the hall of [the mill](../mill/README.md). They carry crates from two carts to four racks and back, pull the levers of six presses, turn three winches that lift sacks through the ceiling, sweep, and talk. Strike a wall, and those nearby duck, look at you and step back. Sound the horn: its lamps turn, the others grow dim, people look up, and all of them leave by the nearest door that still exists. Let the porch fall into the main door, and they take the other one. Two who heard the horn last still run to the main door, find the heap and turn round. No charge burns while anybody is near the mill.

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
| `horn` | H | its lamps turn until everybody is out. Everybody leaves. The east door opens |
| `rubble` | R | the posts of the porch break, and it falls into the main door. Not while anybody is below it |
| `fire` | F | lights the charges, if nobody is near. You have to be outside too |
| `clear` | C | everybody comes back in and goes on with their work |

| File | What it is |
| --- | --- |
| `millhands.game.json` | the game: things, rules, the machine of the figures, voxels, lamps |
| `cabal.project.json` | names the eight figures |
| `figures/*.glb` | eight builds and outfits with 20 joints and the same 30 clips each |
| `sounds/*.wav` | the horn, the east door and a press |
| `tests/people.test.json` | work, a blow at the wall, the horn with an open and with a blocked door, the two who turn round there, the one who falls and the one who helps, the yard, the lock, the way back in, and racks that stand when the horn sounds and fall on somebody when they are struck |
| `film.py` | plays the story once with the inputs of a player and writes 52 seconds of it as numbered pictures and a sound: `python3 examples/millhands/film.py build/cabal_cli build/millhands-film`. `--span 17 24` draws only these seconds. For the film the mill wears the bricks, floors, trees and light of [Load-bearing](../load_bearing/README.md) |
| `people.py` | the people, what they work with, the horns, the ways out and the lock, for the `build.py` of any game |
| `build.py` | builds this game with them through the API and saves it: the mill, the porch, the player, the charges, the board. Who stands where, what they wear and how quick they are comes from the `seed` of `SHIFT` |
| `small_game.py` | the smallest game with them, to copy from: a plain mill and fourteen people who wait in the yard until they are called in. Then a second one with racks that tip over |
| `make_figures.py` | draws the figures and their clips, from the parts of [the walker's](../walker/README.md) |
| `make_sounds.py` | calculates the sounds |

## What makes a person here

1. **A body on legs** and a machine that picks the clips, as in [the walker](../walker/README.md). Who is hit by something loose falls limp, gets up and goes on.
2. **A way.** `ai.set_ground` in `build.py` says for which box the engine works out where one can walk, and for how large a person. The action `go_to` sends somebody to an entity or to the nearest of a tag. It raises a topic when they arrive and `no_way` when they can't. When the porch falls, the ground at the door changes, and those on their way turn round.
3. **Hands.** The actions `take`, `hold` and `let_go` move a hand to a thing and the thing with the hands. The crate follows the hands, and the hands stay on its sides. The levers and cranks run on the same curves as the hands that hold them.
4. **Data.** Everybody carries `job`, `mode`, `phase`, `leg`, `pose` and `pace`. All of them share the same rules, with `each`. `wait` counts down to the next step, and its name stands in `then`.

Nobody walks in step because everyone starts somewhere else in their clip, has one of four paces, and takes some time of their own to understand the horn: `hears` and `late` in their data say after how many ticks they look up and go, `back` when they look over their shoulder, `after` what they do outside.

## The rules

| Rules | Do |
| --- | --- |
| `carry …` | a round of eight legs: take a crate from the cart, bring it to the rack, twice, and then both back |
| `pull`, `press`, `crank`, `a load goes …` | move the iron with the hands and the sacks with the cranks |
| `your turn …` | one of three speaks, the other two listen |
| `a blow nearby`, `duck`, `startle`, `dare to look`, `step back`, `look there`, `calm again` | what a blow does to those within 6 m: shoulders up and down, a look, a step away from it |
| `the horn`, `the horn is quiet` | the sound, the lamps that turn, the dim light, and the side door |
| `the horn reaches them`, `look up`, `turn to the horn`, `it dawns on them`, `put it there`, `put it down`, `drop it`, `leave`, `run`, `look over the shoulder` | after the horn: understand it, get rid of what the hands hold, and go |
| `the door comes down`, `run to the door they know`, `at the door they know`, `turn round`, `before the door`, `show the other way` | the blocked door: who stands there ducks and turns round, two come too late, and the foreman shows them the other way |
| `trip`, `come back to help`, `a hand`, `up alone` | one of these two falls on the way out, and the other helps them up. Nobody waits longer than six seconds |
| `through the gate`, `turn round`, `look at the mill`, `wait: …` | outside: a place of their own for everybody, and something to do there |
| `no way out`, `up again`, `pinned`, `on firm ground` | for those who lie among things or stand between them: they may take steps of 1.2 m until they are out |
| `wriggles out` | the last resort: whoever has tried three times and still can't get out isn't held by racks and crates any more, until they stand on firm ground |
| `count …`, `it is locked`, `it is you`, `it is open`, `not now` | the lock. It asks twice: every 10 ticks it counts who is within 17.5 m of the middle, and the zone `Danger` knows who touches it now. The board says so if the player is the only one left |
| `fire`, `burn`, `bang` | the charges. Their fuses burn only while the lock is open |

## Use the people in another game

`people.py` knows no building. A `Shift` is told what stands where, and makes the things, the people, their ways and their rules from it:

```python
people = script("people", "..", "millhands", "people.py")
SHIFT = people.Shift(seed=7, carts=[(-4.3, -6.5)], racks=[(3.9, -3.4), (3.9, -1.2)], horns={"hall": (0, 3.8, -4.4)},
                     outside=[(-3.8, -16), (3.8, -16)], gates={"south": (("z", "<", -11.5), (-9, -19), (9, -13))})
SHIFT.prepare(call, HERE)       # copies the figures and sounds into the folder of the game, and loads them
SHIFT.build(engine)             # after the building and the player. The player is called "Player"
call("ai.set_ground", min=…, max=…)
```

- **Leave out what the building doesn't have:** levers, winches, talkers, sweepers, a foreman, a second gate, a door that can be blocked.
- **A building that rises during the game** needs `waiting=True`: everybody stands outside until `clear_on` calls them in.
- **What starts the horn and the way back in** is any trigger: `horn_on=people.topic("out")` instead of a key.
- **The game raises `struck`** when the player hits something, and `crash` when the door that everybody knows is blocked. Those nearby duck, and those on their way turn round.
- **The entity `Shift`** says how it stands: `state` is `work`, `horn` or `empty`, `inside` and `near` are numbers. `people.NOBODY_NEAR` is the check for the lock of a charge.
- **If a building comes down among them,** give a collision group that the game doesn't use otherwise, as `zone_group=4`. The zone that says who is near then looks at the people and the player only. Without it, it also looks at every falling piece, which takes 6 ms of each tick in a big collapse.
- **Racks of your own:** `racks_stand=True` puts the crates on racks that the game has already. If they can tip over, say when in `racks_tip`: whoever stands among them goes down and gets up again. Stand the racks up before you call everybody back in, because they are in the way of the work.
- **A lever for the horn:** `lever` says where it stands. The game raises `pull the horn lever` when the player pulls it, and after `late` the foreman does it. `horn_on` is then `people.topic("the horn lever is down")`.
- **To hide their things at first,** `cellar=30` builds all of them 30 m lower. The game has a floor down there and lifts everything that has a tag of `people.THEIRS`.
- **Keep the ways free.** The people and what they carry stop a hammer and a player like everything else. Put carts and brooms where the player doesn't have to pass.

The names of all the parameters stand at the top of `Shift` in `people.py`. `examples/millhands/small_game.py build/cabal_cli` builds two more games this way, one plain and one with racks that tip over, a lever and a cellar, and plays them in about four seconds.

## The light of the horns

A turning light that lights a whole hall flashes for everybody who looks at it, and more than three flashes in a second are dangerous for people with photosensitive epilepsy. So a turn takes four seconds (`ROUND`), and each lamp has two beams. In the film that makes two flashes in the worst second. Count again when you make the lamps faster, brighter or more: with a turn in 1.3 seconds there were 3.5.

## Change it

Edit `build.py`, or `people.py` for what the people do, and run `python3 examples/millhands/build.py build/cabal_cli`; for other clothes or clips edit `make_figures.py` and run it first. Then run the tests again. `ai.list_walkers` says who is on the way where, and `sim.events` with `"kinds": ["arrived", "no_way"]` who got there and who didn't, and why.
