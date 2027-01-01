# Load-bearing

Forty people come to work in a brick mill that rises around you. Break a hole for the light, topple the racks and sound the horn. When everyone is clear, pick a post to blow up. Go back in time to see the same collapse, try a different post, then see whether steel can save the mill and bring everyone back to work.

```sh
build/cabal_cli test --project examples/load_bearing                    # plays the recorded tests
build/cabal_cli play load_bearing.game.json --project examples/load_bearing
python3 examples/load_bearing/make_look.py                              # draws its pictures and models again, about a minute
python3 examples/load_bearing/build.py build/cabal_cli                  # builds the game again
python3 examples/load_bearing/play.py build/cabal_cli --pictures build/demo-second   # plays it like a person and draws the shots
python3 examples/load_bearing/play.py build/cabal_cli --sounds build/sound/shots        # writes what one hears in each shot as a WAV file, and plays nothing
python3 examples/load_bearing/check_shift.py build/cabal_cli --pictures build/shift    # also drops masonry across the door
python3 scripts/check_demo.py build/cabal_cli --runs 5 --players 1       # replay, timing, memory and a random player
python3 scripts/check_demo_posts.py build/cabal_cli --pictures build/posts  # shot 4 in wide and tall frames
python3 scripts/check_demo_replay.py ./cabal                            # all 10,800 ticks with 1, 2, 4, 8 and 14 threads
python3 scripts/check_demo_pictures.py ./cabal                          # the recorded shift again, with small pictures that nobody draws
```

The game was made and tested without a window: with the inputs that the keys set, the buttons on the screen, and pictures of the software renderer. Nobody has played it with a mouse yet.

| Key | Gamepad | Does |
| --- | --- | --- |
| W A S D | left stick | walk |
| mouse, arrow keys | right stick | look |
| left mouse button, E | right trigger | strike with the hammer or pull the horn lever |
| L, held | left shoulder | show the loads in colour, first from outside, then in the hall |
| Tab | Y | open and close the board of the sixteen charges |
| R | X | go back, when the line at the top says so |
| G | B | in the second ruin and at the end: ask [a program](RESCUE.md) for better steel |

When there is something to see that the player can't see from where they stand, a second camera shows it: the mill as it rises, the racks as they fall, the red posts, each charge, and the collapse with the tower in the picture. The first step with W A S D gives the player their own eyes back, and so does the end of a view that leads there. In the replay of shot 5 the keys belong to the replay.

In shot 4, stand still with the board closed and hold L for four seconds. The camera moves through the door to show the four red posts. Let go to return to your own eyes. You can take another look until you set off the first charge.

## Save the mill

Pick the lightest reinforcement that survives the attack with at least 10% strength to spare. After [installing Cabal](../../README.md), run this from the repository root.

```sh
python3 examples/load_bearing/challenge.py
```

Open `build/rescue.html` in a browser. The plan marks the charged posts in red. Select a design to see which posts it reinforces in yellow. **Show post loads** reveals how much of each post's strength the mill uses before reinforcement. Choose **Fire charges**. Compare your pick with the rescuer's choice or inspect any other design before and after the blasts. For another attack, run `python3 examples/load_bearing/challenge.py --seed 33 --out build/second.html`.

The generator starts at the [rescue](RESCUE.md) decision with a seeded sequence of charges. Cabal tests sixteen ideas and any refinements in private worlds, then builds the winner in the game and checks the resulting mill against its prediction. The generator draws the proposals separately, after the search. The file contains all the pictures and results. You can share it and play offline without a server. Physics runs when you generate the file.

## The seven shots

| Shot | What you do | What happens |
| --- | --- | --- |
| 1 It is built | press Start | the mill rises around its yard in 20 seconds, wall by wall, and the clock in its tower starts and shows the time of the scene |
| 2 First light | go in with the shift, strike the wall | the door shuts behind the last worker. As you open a hole to let the light in, the people nearby flinch |
| 3 Weight | strike a rack near its top, then pull the lever beside the door | five racks topple. Carriers in their path drop what they hold, fall and get up. The main door opens. The horn opens the cart entry and calls everyone out |
| 4 Load-bearing | hold L, then set off charges on the board | colours show how much of its strength each part uses: green up to 10 %, yellow, orange above 20 %, red above 40 %. The board has the same colours. A green post changes nothing, the orange one takes the corner of the mill with it, a red one the mill |
| 5 Back | press R | the game goes back to before the last charge and plays your input again. The hash of the collapse is the same, and lines show where everything was the first time |
| 6 Another way | press R, choose another post | another collapse, another hash, and a line of text that says what fell |
| 7 It holds | press R, then R again | the whole mill is back, blue steel goes in beside the five posts that were orange or red, and your charges go off again, all of them. The mill stands, the screen shows what the steel carries and the shift returns |

If you leave without pulling the lever, the foreman goes to it. Walk well away from the mill. The board stays locked while anyone, including you, is within the square that reaches 17.5 m from the centre. It closes again if you come back. The same lock guards R before the final attack, including the one with the agent’s steel. If the mill falls with the steel in it, the shift stays outside.

Instead of R in shot 7 you can press G: [a program joins the game](RESCUE.md), tries sixteen ways to save the mill while you walk about, and builds the lightest that holds.

## What to know about it

- **It isn't a film.** In shot 5 the game calculates the collapse again from the same moment and the same input; the screen says "Replay" while it does. The hash is taken from all bodies and voxels when the mill has been falling for five seconds and its tower has sunk, not from a list.
- **Going back is shown,** but it isn't calculated backwards: pictures that the engine kept run in reverse for two seconds, over a mill that is whole again already.
- **The corner can fall alone.** A joint of 20 cm separates it from the mill, because what is built together falls together. Carts drive in below it, so its post A1 carries three storeys and a loft full of flour, which stands right above it. Broken off, the corner leans for some seconds before it falls.
- **What falls depends on the post, how it falls also on the tick.** In an earlier measurement before the shift joined the game, each post was blown up first at eight different moments, A1 at 384.

  | Post | Colour | What fell |
  | --- | --- | --- |
  | the eleven others | green | nothing, 88 times of 88 |
  | A1 | orange | only the corner 300 times of 384. Twice it still leaned after 15 seconds, and 82 times everything fell, 55 of them some seconds after the corner |
  | B2 | red | everything 7 times, all but the corner once |
  | B3 | red | everything 5 times, all but the corner 3 times |
  | C2 | red | everything 4 times, all but the corner 4 times |
  | C3 | red | everything 4 times, all but the corner 4 times |

  Posts that are already gone change this. The same tick and the same posts always give the same collapse.
- **The steel** is a beam with an H profile beside each post that carries more than 20 % of what breaks it. `build.py` measures the posts, puts it in, sets off all sixteen charges and refuses to save a mill that falls. 96 random attacks with 1 to 16 charges all left it standing, with at least 99 % of its voxels. In the end it carried at most 92 % of what breaks it, for a moment up to 185 %. The advice of `reinforce.py` isn't used here: on this mill, with its corner standing apart, it found nothing that holds.
- **The shift** has twelve carriers, six press operators, six sweepers, five groups of three who talk, and a foreman. The hall has two carts, 147 crates, five racks and nine lamps on chains. The line shaft turns above the six presses. The winches and hoists are in [Millhands](../millhands/README.md).
- **The budget** is a 4 ms median at work, at most 12 ms per tick during the collapse on one thread, and 2 GB including the saved moments. `scripts/check_demo.py` times the calls including hashes and measures memory without drawing. On a 14-core Mac one check of five runs in a row [met the collapse budget](../../docs/STATUS.md#the-12-ms-target) with little to spare. Later builds still missed it at times. In [another comparison](../../docs/STATUS.md#the-shift-in-load-bearing), taking each tick's best of three times gave a work median of 1.710 ms. In an earlier test at load 34, even the best of five runs missed the budget on 652 of 1,719 ticks. Peak memory in that test was 298 MB with one thread.
- **The scenery** comes from formulas and seeded generators in `make_look.py`. The [asset records](#asset-origins) also cover the figures from Millhands.
- **Everything one hears is made here too.** Bricks, beams, steel, charges, steps and the walls that rise have no recordings: the engine calculates their sound from what they are made of and how hard they meet, and the hall echoes as long as it has a roof. What it can't know comes from `make_sounds.py`, which makes the wind, bell, sliding door, lamps, switch, fuse and hammer blows. Millhands supplies the horn and presses.
- **What is still poor:** there is no music, and it is silent for the two seconds in which time runs backwards. A blow with the hammer that first meets the bricks beside a shutter sounds of brick, also where the shutter is what one sees. When the mill has come down, its dust hides the ruin until the shot ends. Close to a charge the dust is a large even area, and it hides the post that breaks. The text beside a hash can still change after the hash is taken: "all but the corner fell" becomes "everything fell" when the corner follows some seconds later. The windows of the upper floors are plain holes. A tree is a picture on a card, which shows when the mill's shadow falls straight across it. The hammer floats without hands. Dust flows through the mill's walls. In a tall window the camera sees as much from top to bottom as in a wide one, so the mill is cut off at its sides. The lines of the run before stay in the picture until the game ends.

| File | What it is |
| --- | --- |
| `load_bearing.game.json` | 1,056 entities and 598 rules. The mill starts as a recipe |
| `build.py` | builds the game through the API and saves it. The mill's walls, floors and tower come from [examples/mill](../mill/README.md), by import; its posts, its corner and its steel are its own |
| [people.py](../millhands/people.py) | the shared shift, its tools, figures, movements and ways out. `SHIFT` in `build.py` places them in this hall |
| `look.py` | what the game looks like, as data: its materials, the hour, the air, and what stands around the yard |
| `views.py` | the ways of the second camera, as places and times. Each becomes a clip of the entity `Crane` |
| `sounds.py` | what one hears beside the physics: what the things are made of that have no voxels, and the rules that start and stop the sounds |
| `make_sounds.py` | calculates nine of the eleven files in `sounds/`. Millhands makes the horn and press |
| `make_look.py` | draws `textures/` and `models/`. A change of a picture needs `build.py` afterwards, because the game knows its pictures by their hash |
| `cabal.project.json` | the project's list of its pictures and models, written by the engine |
| `play.py` | plays the game like a person, with inputs and buttons only. `--write` turns that into the play tests, `--pictures` and `--frames` draw it, `--sounds` writes what one hears |
| `tests/story.test.json` | the course: each shot goes on where the one above it ended |
| `agent.py`, `rescue.py`, `tests/rescue_*.test.json` and others | [the program that saves the mill](RESCUE.md) |
| `fresh_agent.py`, `test_fresh_agent.py` | [tries in which a language model that has never seen the mill saves it](FRESH_AGENT.md) |

## Asset origins

Run the same offline checks as CI from the repository root.

```sh
python3 scripts/audit_load_bearing.py
python3 scripts/test_audit_load_bearing.py
```

[origins.json](origins.json) groups SHA-256 hashes by Python generator. Source paths start at the repository root and output paths start here.

| Files | Source and checks |
| --- | --- |
| 24 models and 25 textures | [make_look.py](make_look.py) uses [look.py](look.py) and [Mill's texture tools](../mill/make_textures.py). The door model contains the bytes of `textures/timber.png`. |
| 8 figures | [Shift.prepare](../millhands/people.py) copies the [Millhands figures](../millhands/figures/) byte for byte. [make_figures.py](../millhands/make_figures.py) uses [the walker's joints and writer](../walker/make_figure.py). |
| 11 sounds | [make_sounds.py](make_sounds.py) uses [Millhands' sound tools](../millhands/make_sounds.py) for nine sounds. The shift runs the Millhands generator for the horn and press. Both match the WAV files in Millhands. |

The audit checks the exact inventory, the seven current source files, all 32 GLB generator tags, PNG and WAV signatures and the [repository MIT notice](../../LICENSE). It rejects symlinks, subdirectories and extra files. Limits are 64 KiB for the manifest, 1 MiB per script, 2 MiB per asset and 256 KiB for GLB JSON.

The audit runs no generator. The records identify the current recipes and bytes. They cannot prove which Python version produced a file, individual authorship or separate redistribution rights. After an intentional change, review the source and output together before updating their hashes. For new or renamed files also update the output list in [the audit](../../scripts/audit_load_bearing.py).

## Tile seams

Run the optional report and its tests from the repository root.

```sh
python3 scripts/check_load_bearing_seams.py
python3 scripts/test_load_bearing_seams.py
```

Materials with `repeat_m` in [look.py](look.py) use ten distinct pairs of colour and normal maps. The report excludes five single-use images. The crate pair covers one face, and the clock dial and both tree atlas images use clamped coordinates.

For X, the report compares the last column with the first, then divides that mean step by the mean step between **all** adjacent columns inside the image. Y does the same for rows. Each step is the mean absolute change across the three 8-bit RGB channels after palette expansion. A constant axis reads `flat`. The [proposed colour threshold](../../docs/research/characters-and-content.md#how-an-agent-judges-its-content) is strictly below 1.5×. Normal maps get the same byte comparison as a diagnostic of the encoded values.

Seven of 40 comparisons missed the threshold. The other seven material pairs were below it on both axes.

| Material | Colour X | Colour Y | Normal X | Normal Y |
| --- | ---: | ---: | ---: | ---: |
| Planks | 0.016× | **2.608×** | 0.475× | **20.474×** |
| Plaster | 0.585× | **1.922×** | 0.682× | **2.048×** |
| Stone | 0.763× | **3.025×** | **5.337×** | **8.700×** |

A wrap can land on an intentional joint. The [planks recipe](../mill/make_textures.py) draws five boards. Its normal map steps by 42.60 across the Y wrap and by 38.07 to 43.27 at the rows nearest the four internal joints. [Stone and exposed brick under plaster](make_look.py) also have mortar joints at the wrap. The stone normal map steps by 21.39 across Y and by 22.08 to 25.06 at the three internal course boundaries. These comparisons help interpret the misses without exempting them.

The report measures whole edges at the original resolution. It can miss short defects and does not measure mesh UV seams, lighting, normal angles or visibility in play. It accepts the generators' non-interlaced 8-bit RGB and indexed PNGs up to 2 MiB, with sides of 2 to 1,024 pixels, one IDAT chunk and filters None, Sub or Up. Invalid input fails the command. Threshold misses are reported and do not block CI.

## How it is made

The entity `Story` holds the state as data: which part of the game it is, the goal, the hint, and the three hashes. The texts on the screen are bound to it. `STAGES` in `build.py` lists the parts with their texts, and the function `go` moves to one: it sets the data and raises a topic with the name of the part, which other rules listen to.

| Part of the game | Made with |
| --- | --- |
| the mill rises | the action `build`: the recipe in the mill's data, spread over 1,200 ticks. `bottom_up` sorts the mill's own recipe by height |
| the second camera | `Crane` has a camera of its own. A rule puts `active` on it, starts one of its clips and notes which; a key for walking, or the topic `clip_finished`, puts `active` back on the player's eye |
| the player looks and strikes | `turn`, `drive` with `facing`, and `aim` with `explode` for bricks or `impulse` for what is loose |
| the clock | a clip that turns the hands, from the topic `built` on |
| the loads in colour | `sense_load` writes how loaded the mill is near each gauge, and rules colour the gauges |
| back in time | `keep_moment` before each charge, `go_back` with `carry` for what the story should remember, and `replay`; `backwards_sec` shows for two seconds how the mill rises again |
| two collapses in one picture | `outline_last_run` when a charge goes off: what fell in the run before is drawn as lines over this one |
| the lamps hum, the fuse burns, the wind blows | `play_sound` at a place or at the thing itself, with `looping` for what goes on, and `stop_sound` when the power fails or the charge is put out. After going back, what sounded at that moment sounds again |
| the steps, and what falls | `step_sound` for the player and the millhand animation machine, `sound_material` for doors, crates and chains |
| the hashes | `take_hash`, at the earliest five seconds after the mill gave way, when less than 6 m of its middle are joined to the ground and no loose piece is left where the tower was |
| the colours on the board | the same `sense_load`, at the sixteen posts, whenever the board opens |
| what fell | checks of the `height` that is still joined to the ground, and a trigger at the top of the corner that no loose piece touches any more |
| steel | a second recipe in the mill's data, carried out over 300 ticks. As while the mill rises, nothing gives way until all of it is there |

## The tests

To compare a release build with an older one, keep the older CLI as `build/old` and use the same game files for both.

```sh
python3 scripts/check_demo.py build/cabal_cli --compare build/old --runs 3
python3 scripts/check_proof.py build/cabal_cli --compare build/old --runs 5
```

The first command alternates which build runs first in each 60-tick section and checks both hashes at every tick. It reports the slowest collapse tick and the number over 12 ms in each run, then summarizes each tick's best time across runs. The three rewinds are excluded from the ordinary tick timings. The second command measures the time to load a game and prove a new rule at tick 600. Both run without a display.

Each shot has one to three tests that play the recorded inputs and check what is there at the end. Together they are the whole course of 9,558 ticks, and `scripts/check_determinism.py` compares their hashes on three platforms. Between them stand four tests that look at one tick only and say that nothing on the screen is covered or cut off at 16:9 and 9:16.

[`check_demo_posts.py`](../../scripts/check_demo_posts.py) follows the recorded inputs through the early look while the charges are locked and the longer look in shot 4. At three points it checks that the four red gauges are fully visible and separate in both wide and tall pictures. It also checks that walking takes control back from the crane.

`scripts/check_demo_replay.py` continues the shift for 1,242 ticks after the final shot with no further inputs. It records both the elapsed tick and the simulation tick because rewinding changes only the latter. Every 60 ticks it compares a digest of all 60 pairs of world and physics hashes and their tick numbers against [the reference](../../tests/determinism/load_bearing.txt). A failure names the first differing interval. To repeat a single run, pass `--threads 4` or the thread count that failed. After an intentional change, `--write` updates the reference only if all five runs agree.

`scripts/check_demo_pictures.py` records the 9,558 ticks with their three rewinds and compares the hash at the end with `cabal replay` and with `cabal play --replay --no-gpu`, which prepares a picture of 320 × 180 for every tick and draws none. `--keep shift.json` keeps the recording. Copied into the project folder, it plays in a window:

```sh
build/cabal_cli play load_bearing.game.json --project examples/load_bearing --replay shift.json
```

To time five consecutive plays, use a release build on mains power.

```sh
python3 scripts/check_demo_replay.py build/cabal_cli --timing
```

Each play starts a fresh one-thread process and checks all 10,800 ticks against the same reference. Each report gives the slowest step by course tick, separate peaks for the collapse in shot 4 and its replay in shot 5, and counts of ordinary steps over 12 ms and rewinds over 16.6 ms. These are wall times for individual `sim.step` calls including hashes and RPC overhead. Host load affects them. Drawing a full frame needs a separate measurement.

A replay error stops the check immediately with exit code 1. A timing miss lets all five plays finish and gives exit code 3 if all replays match. Success returns 0. The default CI check ignores timing.

In the recording D4 demonstrates a green post, B2 brings down the mill, and A1 takes just the corner on the other run. `check_shift.py` tries B2 as the very first charge. It also checks the sound at the racks and lever, the tilted racks, both ways out, and the lock when you approach an open board. In the second evacuation it drops an unsupported brick lintel outside the door and places two workers together beside the lever. The engine calculates the fall, rubble and detours. The tipping rule makes people in the path of the racks fall even when a rack leans too slowly to knock anybody over. They can slip past loose objects to get free. The normal course leaves both exits available.

After a change that alters a collapse, run `play.py --write`: the person in it looks where things are and walks there, so it usually finds its way through again. Look at the pictures afterwards. If the tests then say that all but the corner fell in shot 4, the collapse went the other of its two ways (see the table above): let the person in `play.py` hold L a little longer or shorter.
