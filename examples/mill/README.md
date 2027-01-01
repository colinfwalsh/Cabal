# Mill

A brick mill of 20 × 20 m with a clock tower, 24 m high, behind a yard wall. Timber floors lie on sixteen iron columns in each of its four storeys. Charges are strapped to the columns of the ground floor. Choose West or East in the menu, and eight of them go off one after the other: the mill gives way on that side, and what comes off falls onto the yard and breaks there. Rewind, and it stands again. A reinforced copy survives `west` with holes in it. Around the yard lie meadows, so what flies over the wall lands there.

```sh
build/cabal_cli test --project examples/mill
build/cabal_cli play mill.game.json --press enter@30 --ticks 960 --project examples/mill    # with --no-gpu you only listen
python3 examples/mill/build.py build/cabal_cli     # builds the game again and draws the mill before and after
python3 examples/mill/reinforce.py build/cabal_cli examples/mill/mill.game.json --building Mill --input west --ticks 200
```

The mill holds 980,808 voxels of 10 cm and weighs 1,497 t. It carries itself with a reserve of 140 %: the joint with the most load, a timber beam, carries 41.5 % of what it could.

Every part that loses its hold becomes a body of its own. It falls, breaks where it lands on the yard or on other rubble, and can move again when its support changes. The tick when you press the button determines how the mill falls. Repeating the same tick gives the same collapse.

- The side that was blown up goes first. The last charge goes off after 2.5 seconds, and less than a second later the wall on that side has come off. The other one follows, in the middle 0.6 seconds later, and never first in 64 tries. All of it still stands for a moment, large pieces on one another like blocks without mortar. Those that carry too much crack, and the tower sinks into the building. From outside the order is harder to see, because the parts of a wall that has come off still stand on one another: in 62 of 128 tries the far wall was down to half its height as soon as the near one, or sooner.
- What is left differs as much from tick to tick as from side to side. In 64 tries, 32 for each side, the rubble was 2.3 to 2.7 m high on average; the mill was 14.9 m. Here and there a corner of the walls still stands, and panels of the floors lean on the heap.
- A loose piece breaks from a blow and under what it carries, however it lies. The floors come apart into their panels, and in most tries the longest part of one is 1 to 4 m long. In one of ten tries a panel stands on edge between other pieces, higher than 4 m. Where masonry broke, its edges are rough, because single bricks came off.
- Dust hangs where something broke, and chips lie about for a while. What you hear are the charges, what breaks, and what lands.

No more than 160 pieces are to move at once, where those that hardly stir count half. When more come off, the lightest turn to rubble, up to 24 in each tick. So does a piece that is far too light for what lies on it. Rubble lands and fills the room between the pieces. When all lies still, all of the mill's mass is there: 21 % still stands, 42 % lies in pieces and 37 % as rubble. `voxel.mass` counts it.

| File | What it is |
| --- | --- |
| `mill.game.json` | the game. The mill takes little room in it: the recipe is saved, not the voxels |
| `mill_reinforced.game.json` | the same game after `reinforce.py`. Its mill was changed after it was built, so its voxels are saved, packed, and not the recipe |
| `mill_textured.game.json` | the same game with pictures on its surfaces, made by `textured.py` |
| `first_light.game.json` | the mill without charges, its windows and its door bricked up, seen from inside, made by `first_light.py` |
| `tests/mill.test.json` | plays all four |
| `build.py` | builds the game through the API and saves it. `MILL` is the recipe, with a module for each part: window, floor, column, storey, clock, tower |
| `reinforce.py` | makes a building survive an attack. It works for any game file, building and input |
| `make_textures.py` | draws the eight pictures in `textures/` from formulas and a seed, 1 MB in all |
| `textured.py` | brings the pictures into the game, makes a material for each surface, and names them in the looks of brick, timber and iron |

## Measuring first rest and later activity

From the repository root, run the release benchmark for both sides.

```sh
blood build cabal_voxel_bench.main --release --lto full -o build/cabal_voxel_bench
build/cabal_voxel_bench heap examples/mill/mill.game.json west 1 128 --follow
build/cabal_voxel_bench heap examples/mill/mill.game.json east 1 128 --follow
```

The two numbers give the first input delay in ticks and the number of runs. Each run waits one tick longer before pressing the button. Starting 361 ticks after the input, the benchmark checks for an empty structural queue, no falling rubble lots and no awake dynamic bodies. The first line reports when all three conditions first hold. If that hasn’t happened by tick 1,800, the run ends there and skips the follow-up.

`--follow` adds a second line. It counts how many of the next 120 simulation ticks (two seconds) break any of those conditions. It gives the first and last active offsets from 1 to 120 or `none`, and indicates whether offset 120 was active. A later scan may release more rubble, even after a quiet window. At each endpoint, `balanced` compares exact totals for each material with the quantities before the input. Those totals include any material that left the world, reported separately by `drifted`.

In 256 runs, half reached first rest within 13.8 seconds and the last at 29.4 seconds. Of the 202 that reached it within 15 seconds (900 ticks), 86 became active again during the next two seconds. Of the 54 that took longer, nine became active again. Every run balanced at both endpoints and none lost material to drift.

| Input | First rest within 15 s | Active again after first rest | Active at offset 120 |
| --- | ---: | ---: | ---: |
| West | 106 of 128 | 58 of 128 | 5 of 128 |
| East | 96 of 128 | 37 of 128 | 3 of 128 |

Use `--trace-rest` in place of `--follow` to see which conditions prevent rest.

```sh
build/cabal_voxel_bench heap examples/mill/mill.game.json west 43 1 --trace-rest
```

This keeps both report lines and adds a log of changes. The `ticks` line starts at 361 after the input and ends at first rest or the cap. If the heap rests, the `offsets` line starts at 1 after that rest and covers 120 ticks. Each line ends with the game and physics hashes at its own endpoint.

`S` means the structural queue has work, `F` means lots are falling and `D` means at least one dynamic body is awake. Letters can occur together. A dash means all three conditions for rest hold. Read each entry until the next change. For example, west 43 starts its follow-up with `1=- 10=F 37=-`. Only falling lots prevented rest on offsets 10 through 36. These are observations after each step. They don’t say what caused a change or whether an awake body moved.

## Its surfaces

`mill_textured.game.json` shows brickwork, planks and cast iron. The pictures lie along the voxels, so every piece keeps its part of the pattern while it falls and turns. Where a wall broke you see broken brick, which is a material of its own. Broken timber has none, so its ends show the mean colour of the planks, a little paler.

```sh
python3 examples/mill/make_textures.py                 # only if you change how the pictures are drawn
python3 examples/mill/textured.py build/cabal_cli      # makes mill_textured.game.json from mill.game.json
```

A look is only for the eye: the mill stands and falls exactly as without it, piece by piece.

## First light

`first_light.game.json` shows [air, sky and the eye](../../docs/specs/effects-and-weather.md). The ground floor is bricked up and full of dust, and only a little light of the sky comes in under the arches on the shady sides. The input `hammer` breaks a hole into the wall that the sun shines on: a beam stands in the dust, the dust of the bricks drifts through it, and the light that the floor sends back brightens the room.

```sh
python3 examples/mill/first_light.py build/cabal_cli      # makes the game, plays it, and says in numbers what one sees
```

| | Average brightness | Nearly black | Beam |
| --- | --- | --- | --- |
| Before the blow | 0.033 | 62 % | none |
| Half a second after it | 0.059 | 18 % | yes |
| 2 s | 0.129 | 1 % | yes |
| 6 s, when the dust of the bricks has thinned out | 0.320 | none | yes |

The eye makes all of these pictures 30 times brighter, the most that it may here. So the room gets brighter because light comes in, not because the eye opens. That much light in the dark also shows a weakness of the renderer: before the blow, faint square patches lie on the floor.

## The interface

A panel in the corner shows the clock, how many voxels of the mill are still joined to the ground, how many loose pieces there are, and the first eight digits of the state's hash. The texts are bound to these values, as in `{time:m:ss.00}` or `{Mill.voxels:0,000}`, so nothing has to update them. The clock shows the time of the scene and runs backwards with `sim.rewind`. Two runs of the same file that show the same digits at the same time have gone the same way.

The menu asks for the side. Its buttons do what the inputs `west` and `east` do, so scripts and tests can use either. While the menu is open, the arrow keys choose a button, Enter presses it, and the mill doesn't get them.

The end card comes when the tower has sunk to the roof, or after ten seconds if it still stands. It says how many voxels are *joined*, not how many stand: walls that have come off can still stand on one another for a few seconds. Nothing in a rule can build the mill again, so the card points to Start again in the window's menu.

## The rules

| Rule | Runs | Does |
| --- | --- | --- |
| `weight` | at the start | switches the collapse on, with the action `set_collapse` |
| `light west`, `light east` | when that input is pressed, for each charge on that side | sets `lit` |
| `burn` | every tick, for each charge that is lit | takes one from its `fuse`. The fuses are 20 ticks apart |
| `bang` | every tick, for each charge whose `fuse` is used up | explodes it and removes it |
| `button west`, `button east` | when that button is pressed, for each charge on that side | sets `lit`, like the input |
| `begin …` | when a button or an input starts it | hides the menu and starts the time |
| `seconds` | every tick while it falls | counts the time for the end card |
| `down` | when less than 6 m of the tower are joined to the ground and no loose piece is in the zone `Tower top`, 19 to 24 m up | shows the end card |
| `stands` | after ten seconds, if the tower is still joined above 20 m | shows the end card with the other result |

## The tests

| Test | Says |
| --- | --- |
| untouched | the mill is whole for 10 seconds |
| west, twice | less than 6 m of the tower still stands on its own ground floor, and four fifths of the mill have come off. The engine then goes back, which gives the old hash, and plays the same again, which ends with the same hash |
| west, at rest | pieces lie on the yard, and none of them moves any more |
| west | the west wall has come off while the east wall still stands |
| east | the other way round |
| West in the menu | the tower comes down, the menu is gone, and the end card says so with the numbers |
| East in the menu | does what the input does |
| clock | after 90 ticks it shows 0:01.50 |
| any shape, twice | at 16:9, 4:3 and 9:16, at 640 × 360 and 3840 × 2160 nothing of the interface is cut off or covered, neither with the menu nor with the end card |
| textured, west | with pictures on its walls the mill comes down as well |
| reinforced, West in the menu | the card says that the tower still stands |
| reinforced, west | the tower's top stays above 20 m, and some voxels are gone |
| first light, before the blow | the picture is nearly dark, and no beam shows |
| first light, after it | a beam stands in the air, the picture is at least three times as bright, and the mill still stands |

The checks `height` and `voxels` count only what is still joined to the ground. A wall that has come off doesn't count, even if it stands on its own rubble. The pieces have the tag `voxel_piece`; `touching` and `speed` say where they are and whether they lie still.

## How the reinforcement works

`reinforce.py` knows nothing about mills. In each round it opens a transaction, takes one step that `voxel.check` advises, lets the charges go off while nothing gives way, asks `voxel.check` before and after them, and rolls everything back. If fewer joints carried too much, it takes the step for good. If no step helps by itself, it takes the least bad one and goes on from there, at most five times.

This mill needed 24 rounds and kept 13 steps: steel in place of iron at the columns that the charges reach, 657 t of it. It stood in 40 of 40 tries that pressed `west` at different ticks.

The advice looks at one joint at a time. It makes the mill survive the attack it was tried with, and no other: `east` brings the reinforced mill down in 9 of 40 tries. Run the script again on the reinforced file with `--input east`, and it survives either side in 40 of 40, with 2,863 t in all. That run takes one step that didn't help by itself, and gets stuck without it. Nor is the mill stronger everywhere: untouched, the reinforced one has a reserve of 28 %, and the one from the recipe has more.
