# A program saves the mill

When the mill lies in ruins, press G. A program joins the running game through the same methods as everybody else, tries sixteen ways to put in steel while you walk about, and builds the lightest that holds. Then you set off your charges again and see whether it was right.

```sh
examples/load_bearing/agent.py --play                                        # starts the game and the program
build/cabal_cli play load_bearing.game.json --project examples/load_bearing --http 7777   # or both by hand: this prints a token
CABAL_TOKEN=... examples/load_bearing/agent.py --port 7777
```

The game needs no program. If none joins within six seconds, the fixed frame goes in, as with R.

| Key | Gamepad | Does |
| --- | --- | --- |
| G | B | in the ruin and at the end: ask a program |
| R | X | while it looks: don't wait, put in the fixed frame. At the end: go back and put in the fixed frame |

## What the program does

`agent.py` is plain Python with nothing but the standard library, and no language model. It uses only methods that `engine.describe` lists, so any other program can take its place.

1. It finds the entity with the tag `help wanted`. Its data say which building it is about, which entities go off, and where a recipe goes.
2. It copies the game with `scene.save` and starts engines of its own with the copy: as many as there are cores that nothing else uses, minus two, each with one thread and a low priority (`nice`).
3. In a copy it measures the building: `voxel.describe` and `voxel.check` say where posts stand and what they carry. Nothing about this mill is written into the program, neither places nor numbers.
4. It tries sixteen ideas. In each test world the steel goes in and the charges go off, by the game's own rules and at the same ticks. A picture of the end goes into the game with `ui.give_image`.
5. In a second round it makes the best one lighter. If none was good enough, it tries stronger ones.
6. It takes the lightest that stands with at least 10 % to spare, before the charges go off and after. It claims a lease on the building and writes the recipe in one `tx.batch`, with `expect`: the building must still have the hash of the copy, and the question must still be open. The game then builds the steel over 300 ticks.
7. When the charges have gone off, it compares the hash of the mill with the one in its test world, and the end says whether they are the same.

If the building changes meanwhile, it begins again, at most twice, and then gives up with a reason. If nothing holds, it says which idea came nearest, and changes nothing.

How many test worlds work at once changes only how long it takes, never what it finds.

## The sixteen ideas

"Blown posts" are those with a charge. "Most loaded" adds those that carry more than half of what the most loaded post carries.

| Idea | What goes in |
| --- | --- |
| No steel at all | nothing: some attacks don't need any |
| Columns, blown posts | a steel column in place of each |
| Cores, blown posts | a steel core inside each |
| Thick, blown posts | columns three quarters as thick as the post instead of half |
| Thin, + most loaded | thin columns, at more posts |
| Columns, + most loaded | columns, at more posts |
| Columns, + neighbours | columns, also at the posts next to those that go off |
| Thin columns, all posts | thin columns everywhere |
| Columns, all posts | columns everywhere |
| Cores through all floors | a core from the lowest floor to the highest |
| H-beams | a beam with an H profile in place of the post |
| Jackets round posts | a plate on each side of the post |
| Frames over posts | two columns beside the post and a beam over them |
| Tables over posts | four columns round the post and a plate over them |
| Girders, no columns | only a beam under the ceiling, from neighbour to neighbour |
| Pillars on every floor | two pillars beside the post, on every floor |

The second round tries thinner columns, columns that end at the ceiling instead of the floor above it, and fewer posts. If nothing was good enough, it tries thick columns, H-beams, tables and cores at all posts.

## What the game does

[rescue.py](rescue.py) is the game's side, as data, and says what each key of `help wanted` means. The game never waits. It goes on with the fixed frame and one line of reason if nobody joins, if the program is silent for ten seconds or needs more than a minute, if its answer makes no sense, or if its recipe can't be built.

The pictures are part of the interface while they are needed. The program removes them after its answer. A recording of the session holds what the program changed, so `cabal replay` gives the same hash without it. Going back takes its steel away like everything else.

## The checks

```sh
examples/load_bearing/rescue_tests.py build/cabal_cli                        # writes the three play tests again, about 10 seconds
examples/load_bearing/check_rescue.py build/cabal_cli --seeds 0:3            # random charges with the real program, about 15 seconds each
examples/load_bearing/check_rescue.py build/cabal_cli --trouble all          # changes, leases, nothing that holds, undo: about a minute
```

| File | What it is |
| --- | --- |
| `agent.py` | the program |
| `rescue.py` | the game's side: its rules, its panel and what it tells a program |
| `rescue_tests.py` | writes the play tests `tests/rescue_*.test.json`. They play recorded answers, so they need no program |
| `check_rescue.py` | lets the program answer random attacks and compares each end with the test world |

## What came out

With forty workers in the game, all 60 attacks in `--seeds 0:60 --worlds 8` ended with the same mill as in the chosen test world. **59 met the 30-second limit.** The median was 7.9 seconds. Seed 17 took 32.7 seconds at load 44. Retried on its own, it gave the same result in 20.3 seconds. The Mac had 14 cores and the one-minute load ranged from 8 to 48. This check starts each attack after construction, with the workers in the yard.

An earlier run with the default four test worlds at load 24 to 432 had 30 answers on time, 20 late matches and ten requests that ended before an answer arrived. The recorded tests check the exchange with the program independently of its speed.

Before the forty workers joined the demo, the program faced 60 random attacks with 1 to 16 charges (`--seeds 0:60`) on a Mac with 14 cores and other programs running (load 9 to 29), with four test worlds at once.

| | |
| --- | --- |
| The steel held | 60 of 60, and each mill ended with the hash of its test world |
| Time from the question to the answer | best 3.3 s, median 8.1 s, longest 16.1 s |
| Steel | 9.3 t on average, 20.1 t at most. The fixed frame of R needs 125.6 t |
| Least to spare | 11 % |
| The first round had one that is good enough | 60 of 60. The second round found a lighter one in 7 |

Steel columns in place of the blown posts won 44 times. In 9 attacks the mill needed no steel at all.
