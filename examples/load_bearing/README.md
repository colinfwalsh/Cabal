# Load-bearing

A game of seven shots in plain colours. A brick mill rises around you, you break light into it, topple what stands in it, look at what each of its parts carries, and bring it down with charges at columns that you choose. Then you go back in time and see the same collapse again, choose another column for another collapse, and in the end the mill gets steel and survives the same charges. A line at the top says what to do next. Nothing goes on because time has passed, only because you did something.

```sh
build/cabal_cli test --project examples/load_bearing                    # plays all of it, about 20 seconds
build/cabal_cli play load_bearing.game.json --project examples/load_bearing
python3 examples/load_bearing/build.py build/cabal_cli                  # builds the game again
python3 examples/load_bearing/play.py build/cabal_cli --pictures build/demo-grey   # plays it like a person and draws 14 pictures
python3 scripts/check_demo.py build/cabal_cli                           # how far it is from finished, about 70 seconds
```

The game was made and tested without a window: with the inputs that the keys set, the buttons on the screen, and pictures of the software renderer. Nobody has played it with a mouse yet.

| Key | Gamepad | Does |
| --- | --- | --- |
| W A S D | left stick | walk |
| mouse, arrow keys | right stick | look |
| left mouse button, E | right trigger | strike with the hammer |
| L, held | left shoulder | show the loads in colour |
| Tab | Y | open and close the board of the sixteen charges |
| R | X | go back, when the line at the top says so |

## The seven shots

| Shot | What you do | What happens |
| --- | --- | --- |
| 1 It is built | press Start | the mill rises around its yard in 20 seconds, wall by wall, and the clock in its tower starts and shows the time of the scene |
| 2 First light | go in, strike the wall | the door shuts, it is nearly dark, and three or four blows open a hole that the sun falls through |
| 3 Weight | strike a rack near its top | five racks with crates topple like dominoes, the lamps on their chains go on, the shutters fall and the door opens |
| 4 Load-bearing | hold L, then set off charges on the board | colours show in every storey how much of its strength the most loaded part uses: green up to 5 %, yellow, orange above 15 %, red above 50 %. One of the four columns in the middle is enough to bring the mill down, the twelve others aren't |
| 5 Back | press R | the game goes back to before the last charge and plays your input again. The hash of the collapse is the same |
| 6 Another way | press R, choose another column | another collapse, another hash |
| 7 It holds | press R, then R again | the whole mill is back, steel goes in where the engine advised it, and your charges go off again, all of them. The mill stands |

If the mill falls with the steel in it, or before it is in, the end says that instead.

## What to know about it

- **It isn't a film.** In shot 5 the game calculates the collapse again from the same moment and the same input; the screen says "Replay" while it does. The hash is taken from all bodies and voxels when the tower has sunk, not from a list.
- **Going back is a jump.** The mill doesn't rise backwards; it is back in one tick.
- **How it falls depends on the tick** in which the charge goes off, and on the column. The same tick and column always give the same collapse.
- **The steel** is what `reinforce.py` of [the mill](../mill/README.md#how-the-reinforcement-works) found, tried against a charge at each of the sixteen columns. 48 random attacks with 1 to 16 charges all left the mill standing. It can't be seen from outside.
- **163 crates,** five racks and nine lamps on chains stand in the hall. Up to about 600 crates can fall in a heap beside them before a tick with one thread takes more than 4 ms, and 1,000 take 4.1 ms (median) to 4.6 ms (slowest). Release build, 14-core Apple silicon Mac, best of 5 runs, with a load of 8 from other programs.
- **The collapse takes longer than 4 ms per tick.** With one thread the median of the whole course is 1.0 ms, but 18 % of its ticks take more than 4 ms and the slowest 14.1 ms (same computer, best of 5 runs, with a load of 25). `scripts/check_demo.py` prints the numbers for your computer.
- Dust is made of round blobs, lamps have no glow, and people have no hands: it is the demo in grey.

| File | What it is |
| --- | --- |
| `load_bearing.game.json` | the game: 535 entities and 145 rules. The mill is in it as a recipe, not as voxels |
| `build.py` | builds the game through the API and saves it. The mill's parts, its charges and its reinforcement come from [examples/mill](../mill/README.md), by import |
| `play.py` | plays the game like a person, with inputs and buttons only. `--write` turns that into the play tests, `--pictures` and `--frames` draw it |
| `tests/story.test.json` | the course: each shot goes on where the one above it ended |

## How it is made

The entity `Story` holds the state as data: which part of the game it is, the goal, the hint, and the three hashes. The texts on the screen are bound to it. `STAGES` in `build.py` lists the parts with their texts, and the function `go` moves to one: it sets the data and raises a topic with the name of the part, which other rules listen to.

| Part of the game | Made with |
| --- | --- |
| the mill rises | the action `build`: the recipe in the mill's data, spread over 1,200 ticks. `bottom_up` sorts the mill's own recipe by height |
| the player looks and strikes | `turn`, `drive` with `facing`, and `aim` with `explode` for bricks or `impulse` for what is loose |
| the clock | a clip that turns the hands, from the topic `built` on |
| the loads in colour | `sense_load` writes how loaded the mill is near each gauge, and rules colour the gauges |
| back in time | `keep_moment` before each charge, `go_back` with `carry` for what the story should remember, and `replay`; `backwards_sec` shows for two seconds how the mill rises again |
| two collapses in one picture | `outline_last_run` when a charge goes off: what fell in the run before is drawn as lines over this one |
| the hashes | `take_hash`, in the tick in which less than 6 m of the tower are joined to the ground and no loose piece is left at its top |
| steel | the steps of `reinforce.py` as a recipe, carried out over 300 ticks |

## The tests

Each shot has one to three tests that play the recorded inputs and check what is there at the end. Together they are the whole course of about 7,000 ticks, and `scripts/check_determinism.py` compares their hashes on three platforms. Between them stand four tests that look at one tick only and say that nothing on the screen is covered or cut off at 16:9 and 9:16.

After a change that alters a collapse, run `play.py --write`: the person in it looks where things are and walks there, so it usually finds its way through again. Look at the pictures afterwards.
