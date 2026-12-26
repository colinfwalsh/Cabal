# Walker

A person in a yard: up the stairs, down a ramp, across the rubble of two slabs of brick that fall when the game begins, and into the way of a wrecking ball. The feet stand on what is there, and who is hit falls and gets up again. Take this example as the start for a character of your own.

```sh
build/cabal_cli test --project examples/walker
build/cabal_cli screenshot walker.game.json shot.png --ticks 300 --project examples/walker
build/cabal_cli play walker.game.json --project examples/walker                  # in a window, on a Mac
```

W A S D or the arrow keys walk, Shift runs, Space jumps, 1 waves. The code that bends the figure in a window has been compared with `screenshot` on the processor and has never run on a GPU.

| File | What it is |
| --- | --- |
| `walker.game.json` | the game: entities, rules, the figure's machine, voxels, camera and light |
| `cabal.project.json` | says that the mesh `figure` comes from `figure.glb` |
| `figure.glb` | the figure: 20 joints and the clips `idle`, `walk`, `run`, `wave` and `fall` |
| `tests/walk.test.json` | walks the whole way, is hit, gets up, steps aside, runs, waves, jumps and falls off the edge |
| `build.py` | builds the game through the API and saves it |
| `make_figure.py` | draws the figure and its clips. No artist and no download was needed |

## What makes a character

1. **A body that walks.** `Walker` has a capsule and a rigid body with `fixed_rotation` and `"step_height": 0.35`. That makes legs of the lower part: the capsule is held above the ground and goes over whatever is lower than 35 cm. A rule pushes it with `drive`. Nothing about its way is animated.
2. **A machine that picks the clips.** `person` in `build.py` has four states. `ground` mixes `idle`, `walk` and `run` by the speed that the body really has, `air` plays `fall`. The check `grounded` leads from one to the other. `down` and `up` are for the fall.
3. **Feet that stand.** The engine finds the feet by the names of their joints (`foot_l`, `foot_r`) and measures in the clips when each of them is down. While a foot is down it stays where it is, and the leg bends to reach it. Nothing in this example asks for that.
4. **A state that lets go.** `down` has `"limp": true` instead of a clip: the 17 limbs of the figure become bodies on joints and fall with the speed they had. The check `hit` leads there from any other state, when a blow would make the walker faster by more than 2 m/s. When every limb lies still, `up` brings the figure back onto its feet in 1.2 seconds, from however it lies. While it lies, `Walker` goes along with its hips, so the camera and the rules find it.

The layer `arm` waves from the shoulder down while the legs go on. The markers raise the topic `step` when a foot comes down, and a rule counts them. The hat and the lamp have a component `follow` that names a joint.

## The rules

| Rule | Runs | Does |
| --- | --- | --- |
| `slabs fall` | at the start | lets voxels break, so that the slabs come apart where they land |
| `walk`, `run` | every tick in the state `ground`, so not while the walker lies or gets up | drive the walker with `move_x` and `move_z`, at 1.2 or 3 m/s. `acceleration` and `turn_speed` give them a weight |
| `jump` | when `jump` is pressed in the state `ground` | an impulse upwards |
| `let the ball go` | once, when the walker comes near | turns the ball from a body that nothing moves into one that swings on its joint |
| `count steps` | at the topic `step` | adds one to the walker's `steps`, which the text at the top shows |
| `over the edge` | below 10 m under the ground | puts the walker back to the start |
| `camera` | every tick | keeps the camera beside the walker |

## Change it

Edit `build.py`, run `python3 examples/walker/build.py build/cabal_cli` and run the tests again. For another figure put its `.glb` in place of `figure.glb`, and the names of its clips into `PERSON`. `animator.list_models` shows which clips, joints and feet the engine found in it, and `animator.look` what a figure does right now and what is wrong with it.
