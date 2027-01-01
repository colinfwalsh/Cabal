# A program saves the mill

When the mill lies in ruins for the second time, or at the end, press G. A program joins the running game through the same methods as everybody else, tries sixteen ways to put in steel while you walk about, and builds the lightest that holds with at least 10% to spare before and after the blast. Then you set off your charges again and see whether it was right.

```sh
examples/load_bearing/agent.py --play                                        # starts the game and the program
./cabal play load_bearing.game.json --project examples/load_bearing --http 7777   # or both by hand: this prints a token
CABAL_TOKEN=... examples/load_bearing/agent.py --port 7777                   # in a second terminal, before you press G
```

`--play` keeps the token to itself. To [let your own agent in](../../README.md#connect-your-own-agent-to-the-demo) as well, start both by hand.

The game needs no program. If none joins within six seconds, the fixed frame goes in, as with R. G does nothing after the first collapse: press R, press R again and blow up a different post.

| Key | Gamepad | Does |
| --- | --- | --- |
| G | B | in the second ruin and at the end: ask a program |
| R | X | while it looks: don't wait, put in the fixed frame. At the end: go back and put in the fixed frame |

## What the program does

`agent.py` is plain Python with nothing but the standard library, and no language model. It uses only methods that `engine.describe` lists, so any other program can take its place.

1. It finds the entity with the tag `help wanted`. Its data say which building it is about, which entities go off, and where a recipe goes.
2. It copies the game with `scene.save`. Each worker starts its own low-priority engine with one thread. The default pool takes the core count minus the one-minute load and two cores for the game. It rounds down, caps this estimate at sixteen and takes at least a third of the core count rounded down, with a minimum of one. `--worlds` sets the pool size explicitly.
3. In a copy it measures the building: `voxel.describe` and `voxel.check` say where posts stand and what they carry. Nothing about this mill is written into the program, neither places nor numbers.
4. It tries sixteen ideas. Each worker loads the copy once. Before the probes or a trial it calls `tx.begin` in its private engine. Before the next trial it calls `tx.rollback` to remove the probes, steel, damage and changes made for the picture. Each candidate still builds the steel, runs the attack under the game's own rules and draws its own picture. The program sends the picture to the game with `ui.give_image`.
5. In a second round it makes the best one lighter. If none was good enough, it tries stronger ones.
6. It takes the lightest that stands with at least 10 % to spare, before the charges go off and after. It claims a lease on the building and writes the recipe in one `tx.batch`, with `expect`: the building must still have the hash of the copy, and the question must still be open. The game then builds the steel over 300 ticks.
7. When the charges have gone off, it compares the hash of the mill with the one in its test world, and the end says whether they are the same.

Each attempt starts with a clear board. First-round pictures appear in the order they finish, each in its own place. A gold border marks the winner. A winning refinement gets first pick of the places where the mill fell, starting at the bottom right. If every design stood, it replaces the last one below the reserve threshold, or the last design if all qualified. Other qualifying refinements can fill remaining places where the mill fell.

If the building changes meanwhile, it begins again, at most twice, and then gives up with a reason. If nothing qualifies, it says which idea came nearest, and changes nothing.

For a given copy, the program considers the results in candidate order, regardless of how many engines run. The live game keeps ticking while it waits. The test world and the live game both start the attack on an eight-tick load boundary. Each proof charge uses `fracture_seed: 0` so the points that divide the material into pieces depend on the blast position even when the answer or the player's R comes later. The original demolition and the fixed frame still use the tick and position. If the mill changes or a moving body hits it, the final hash check still matters.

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
python3 examples/load_bearing/test_rescue_board.py                          # live board and winner selection with controlled completion order
examples/load_bearing/rescue_tests.py build/cabal_cli                        # writes the three play tests again, about 10 seconds
examples/load_bearing/check_rescue.py build/cabal_cli --seeds 0:3            # random charges with the real program, about 15 seconds each
examples/load_bearing/check_rescue.py build/cabal_cli --trouble all          # changes, leases, nothing that holds, undo and reuse
examples/load_bearing/check_rescue.py build/cabal_cli --timing               # same steel, different waits before answering and before R
examples/load_bearing/check_rescue.py build/cabal_cli --seeds 0:60 --json build/rescue.json
```

| File | What it is |
| --- | --- |
| `agent.py` | the program |
| `rescue.py` | the game's side: its rules, its panel and what it tells a program |
| `rescue_tests.py` | writes the play tests `tests/rescue_*.test.json`. They play recorded answers, so they need no program |
| `check_rescue.py` | lets the program answer random attacks and compares each end with the test world |

The check requires an answer in 30 seconds, a standing mill with the same voxel hash as the test world, and no reported errors. It counts late and missing answers separately. The JSON includes the load at the start and end, pool size, time spent examining the copy, cumulative times at the ends of the rounds and each trial's load, build, attack and picture times. Trials overlap, so adding their times gives more than the elapsed time.

## What came out

With forty people in the yard on a 14-core Mac, **60 of 60** default requests in `--seeds 0:60` held, matched the chosen trial and answered within 30 seconds on the first run. The median answer took 7.49 seconds and the longest 10.28. The one-minute load ranged from 3.8 to 6.1, with five to eight test worlds. The same steel won for each attack as before the fracture fix.

The timing check varies when the answer arrives and when the player presses R. Previously the first blast, 61 ticks into the attack, could throw off extra steel. Seed 28 lost 14 more voxels when the answer came 404 ticks after G instead of 403. Seed 33 lost 34 more by the end at 452 ticks instead of 451. Both attacks had started on load boundaries. With the proof seed, all six waits for each attack matched the trial down to the voxel count and hash.

### Earlier runs

Before fixing the fracture seed, 58 of 60 default requests passed. All stood and answered in time, but seeds 28 and 33 differed from their trials. The same waits reproduced both failures with and without rollback.

On a 14-core Mac, seeds 17, 13, 1 and 50 were tried with four engines (the default at the time) and with eight, alternating the order. The same eight searches took 74.34 seconds in total with a fresh load for every trial, and 71.55 seconds with rollback. Both versions tried the same recipes and chose the same steel. In a separate comparison from identical saved scenes for seeds 17 and 13, all 38 trials also matched on world hashes, voxel hashes and pictures. The median time to prepare a trial after the first load went from 96 ms to 4 ms. Simulating the attacks and drawing the pictures still take most of the time.

Before rollback, with forty millhands in the game, all 60 attacks in `--seeds 0:60 --worlds 8` ended with the same mill as in the chosen test world. **59 met the 30-second limit.** The median was 7.9 seconds. Seed 17 took 32.7 seconds at load 44. Retried on its own, it gave the same result in 20.3 seconds. The one-minute load ranged from 8 to 48. This check starts each attack after construction, with the workers in the yard.

A separate run before rollback with the default four test worlds at load 24 to 432 had 30 answers on time, 20 late matches and ten requests that ended before an answer arrived. The recorded tests check the exchange with the program independently of its speed.

Before the forty workers joined the demo, the program faced 60 random attacks with 1 to 16 charges (`--seeds 0:60`) on a Mac with 14 cores and other programs running (load 9 to 29), with four test worlds at once.

| | |
| --- | --- |
| The steel held | 60 of 60, and each mill ended with the hash of its test world |
| Time from the question to the answer | best 3.3 s, median 8.1 s, longest 16.1 s |
| Steel | 9.3 t on average, 20.1 t at most. The fixed frame of R needs 125.6 t |
| Least to spare | 11 % |
| The first round had one that is good enough | 60 of 60. The second round found a lighter one in 7 |

Steel columns in place of the blown posts won 44 times. In 9 attacks the mill needed no steel at all.
