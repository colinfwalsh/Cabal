# Powder house

A brick house with a barrel in front of its wall. Light it, and it blows a hole into the wall; that lights the barrel inside. You hear the fuse, the bang and the wall. The whole game is data: a house as a recipe, two barrels, four rules, a recording and five tests.

```sh
build/cabal_cli test --project examples/powder_house
build/cabal_cli play powder_house.game.json --ticks 180 --press light@30 --project examples/powder_house   # with --no-gpu you only listen
python3 examples/powder_house/build.py build/cabal_cli     # builds the game again and draws a floor plan of the ruin
python3 examples/powder_house/build.py build/cabal_cli build   # also writes pictures: build/whole.png and build/ruin.png
```

To look at the house, call `render.screenshot`; `PICTURE` in `build.py` is a good place to stand. The materials are only named, and the engine knows what brick, concrete and soil look like. `voxel.slice` shows a layer as text, which is better for counting voxels.

| File | What it is |
| --- | --- |
| `powder_house.game.json` | the game. The house takes little room in it: the recipe is saved, not the voxels |
| `sounds/fuse.wav` | half a second of hissing that goes round and round. `build.py` makes it |
| `tests/blast.test.json` | plays it, with a light and without, and says what must be heard |
| `build.py` | builds the game through the API and saves it. `HOUSE` shows modules, repetition and sums as lengths |

## The rules

| Rule | Runs | Does |
| --- | --- | --- |
| `light` | the first time that the input `light` is pressed | sets the `lit` of the barrel outside and starts the hissing there |
| `burn` | every tick, for each barrel that is lit | takes one from its `fuse` |
| `bang` | every tick, for each barrel whose `fuse` is used up | ends its hissing, explodes it and removes it |
| `spread` | when an explosion broke voxels, topic `voxels_broke` | lights every barrel that is left, which hisses too |

## What you hear

The fuses are a recording that rules play. The bang and the wall need no rule: the engine computes the bang from the size of the explosion, and the wall from its material and how much of it broke. Without a loudspeaker, `audio.listen` lists every sound with its loudness and direction, and `project.listen` saves a WAV file. The entity `Eyes` has the camera, and whoever has the camera listens.
