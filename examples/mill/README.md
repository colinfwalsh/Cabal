# Mill

A brick mill of 20 × 20 m with a clock tower, 24 m high, behind a yard wall. Timber floors lie on sixteen iron columns in each of its four storeys. Charges are strapped to the columns of the ground floor. Press `west` or `east`, and eight of them go off one after the other: the mill gives way on that side, and what comes off falls onto the yard and breaks there. Rewind, and it stands again. A reinforced copy survives `west` with holes in it.

```sh
build/cabal_cli test --project examples/mill
build/cabal_cli play mill.game.json --press west@30 --ticks 960 --project examples/mill    # with --no-gpu you only listen
python3 examples/mill/build.py build/cabal_cli     # builds the game again and draws the mill before and after
python3 examples/mill/reinforce.py build/cabal_cli examples/mill/mill.game.json --building Mill --input west --ticks 200
```

The mill holds 980,808 voxels of 10 cm and weighs 1,497 t. It carries itself with a reserve of 140 %: the joint with the most load, a timber beam, carries 41.5 % of what it could.

What you see today: every part that has lost its hold is a body of its own. It falls, breaks where it lands on the yard or on other rubble, and lies still in the end. How the rubble falls depends on the tick in which you press: in 32 tries it lay still after 14 to 34 seconds, half of them within 22. The same tick always gives the same collapse.

- Both sides go the same way. The last charge goes off after 2.5 seconds. Two seconds later the building has come apart inside, though it still looks nearly whole from outside: the walls stand as large pieces on one another, like blocks without mortar. Then the tower sinks into the building and tears walls down as it goes.
- What is left differs as much from tick to tick as from side to side. Often one or two walls stay up for three or four storeys. In 9 of 32 tries most of the mill stayed up for good: cracked through everywhere, but with its walls, roof and tower still stacked on one another.
- A loose piece breaks from a blow, not from what it carries. So a strip of roof can stick out over the gap, and thin plates of timber stand on edge.
- Dust hangs where something broke, and chips lie about for a while. What you hear are the charges, what breaks, and what lands.

At most 256 pieces move at once. When more come off, the smallest turn to dust, as does a piece that is far too light for what lies on it.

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
| west, twice | less than 6 m of the tower still stands on its own ground floor, and four fifths of the mill have come off. The engine then goes back, which gives the old hash, and plays the same again, which ends with the same hash |
| west, at rest | pieces lie on the yard, and none of them moves any more |
| west | the west wall has come off while the east wall still stands |
| east | the other way round |
| reinforced, west | the tower's top stays above 20 m, and some voxels are gone |

The checks `height` and `voxels` count only what is still joined to the ground. A wall that has come off doesn't count, even if it stands on its own rubble. The pieces have the tag `voxel_piece`; `touching` and `speed` say where they are and whether they lie still.

## How the reinforcement works

`reinforce.py` knows nothing about mills. In each round it opens a transaction, takes one step that `voxel.check` advises, lets the charges go off while nothing gives way, asks `voxel.check` before and after them, and rolls everything back. If fewer joints carried too much, it takes the step for good. If no step helps by itself, it takes the least bad one and goes on from there, at most five times.

This mill needed 41 rounds and kept 12 steps: steel in place of iron at the columns that the charges reach, 995 t of it. Three of the steps didn't help at first. Without them the script gets stuck with a mill that survives the charges and gives way without them.

The advice looks at one joint at a time. It makes the mill survive the attack it was tried with, and no other: `east` still brings the reinforced mill down. Run the script again on the reinforced file with `--input east`, and it survives either side, with 4,185 t and hardly any reserve. Nor is it stronger everywhere: untouched, the reinforced mill has a reserve of only 15 %. Its weakest place is the timber under the roof, beside a steel pillar that now reaches up through all four storeys.
