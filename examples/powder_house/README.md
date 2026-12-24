# Powder house

A brick house with a barrel in front of its wall. Light it, and it blows a hole into the wall; that lights the barrel inside. The whole game is data: a house as a recipe, two barrels, four rules and three tests.

```sh
build/cabal_cli test --project examples/powder_house
python3 examples/powder_house/build.py build/cabal_cli     # builds the game again and draws a floor plan of the ruin
python3 examples/powder_house/build.py build/cabal_cli build   # also writes pictures: build/whole.png and build/ruin.png
```

To look at the house, call `render.screenshot`; `PICTURE` in `build.py` is a good place to stand. The materials are only named, and the engine knows what brick, concrete and soil look like. `voxel.slice` shows a layer as text, which is better for counting voxels.

| File | What it is |
| --- | --- |
| `powder_house.game.json` | the game. The house takes little room in it: the recipe is saved, not the voxels |
| `tests/blast.test.json` | plays it: with a light and without |
| `build.py` | builds the game through the API and saves it. `HOUSE` shows modules, repetition and sums as lengths |

## The rules

| Rule | Runs | Does |
| --- | --- | --- |
| `light` | when the input `light` is pressed | sets the `lit` of the barrel outside |
| `burn` | every tick, for each barrel that is lit | takes one from its `fuse` |
| `bang` | every tick, for each barrel whose `fuse` is used up | explodes it and removes it |
| `spread` | when an explosion broke voxels, topic `voxels_broke` | lights every barrel that is left |
