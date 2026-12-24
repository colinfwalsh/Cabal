# Mill

A brick mill of 20 × 20 m with a clock tower, 24 m high, behind a yard wall. Timber floors lie on sixteen iron columns in each of its four storeys. Charges are strapped to the columns of the ground floor. Press `west` or `east`, and eight of them go off one after the other: the mill comes down, first on that side. Rewind, and it stands again. A reinforced copy survives `west` with holes in it.

```sh
build/cabal_cli test --project examples/mill
python3 examples/mill/build.py build/cabal_cli     # builds the game again and draws the mill before and after
python3 examples/mill/reinforce.py build/cabal_cli examples/mill/mill.game.json --building Mill --input west --ticks 200
```

The mill holds 980,808 voxels of 10 cm and weighs 1,497 t. It carries itself with a reserve of 140 %: the joint with the most load, a timber beam, carries 41.5 % of what it could.

What you see today: a part that has lost its hold comes off as an entity of its own and stays where it was. It doesn't fall yet, because loose parts have no bodies. So in a screenshot the mill looks almost whole after an attack, apart from the ground floor; `voxel.slice` shows as text what is gone inside.

| File | What it is |
| --- | --- |
| `mill.game.json` | the game. The mill takes little room in it: the recipe is saved, not the voxels |
| `mill_reinforced.game.json` | the same game after `reinforce.py`. Its mill was changed after it was built, so its voxels are saved, packed, and not the recipe |
| `tests/mill.test.json` | plays both |
| `build.py` | builds the game through the API and saves it. `MILL` is the recipe, with a module for each part: window, floor, column, storey, clock, tower |
| `reinforce.py` | makes a building survive an attack. It works for any game file, building and input |

## The rules

| Rule | Runs | Does |
| --- | --- | --- |
| `weight` | at the start | switches the collapse on, with the action `set_collapse` |
| `light west`, `light east` | when that input is pressed, for each charge on that side | sets `lit` |
| `burn` | every tick, for each charge that is lit | takes one from its `fuse`. The fuses are 20 ticks apart |
| `bang` | every tick, for each charge whose `fuse` is used up | explodes it and removes it |

## The tests

| Test | Says |
| --- | --- |
| untouched | the mill is whole for 10 seconds |
| west, twice | the tower's top is below 6 m and four fifths of the mill are gone. The engine then goes back, which gives the old hash, and plays the same again, which ends with the same hash |
| west | the west wall is down while the east wall still stands |
| east | the other way round |
| reinforced, west | the tower's top stays above 20 m, and some voxels are gone |

They ask with the checks `height` and `voxels`, which count only what still stands. So they stay right when loose parts begin to fall.

## How the reinforcement works

`reinforce.py` knows nothing about mills. In each round it opens a transaction, takes one step that `voxel.check` advises, lets the charges go off while nothing gives way, asks `voxel.check` again, and rolls everything back. If fewer joints carried too much, it takes the step for good. This mill needed 15 rounds and kept 11 steps: steel in place of iron at the columns that the charges reach, 392 t of it.

The advice looks at one joint at a time. It makes the mill survive the attack it was tried with, and no other: `east` still brings the reinforced mill down. Run the script again on the reinforced file with `--input east`, and it survives either side. Nor is it stronger everywhere: untouched, the reinforced mill has a reserve of only 31 %. Its weakest place is the timber under the roof, beside a steel pillar that now reaches up through all four storeys.
