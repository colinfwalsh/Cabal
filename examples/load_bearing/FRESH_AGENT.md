# A fresh agent saves the mill

Can a language model that has never seen the mill save it? `fresh_agent.py` lets one try, and the play test judges. The task tells the agent that sixteen posts in four rows carry the mill, with a charge at each, which charges go off and when, that steel in the mill saves it and the game has that steel, and how the result is judged. How the engine works, where the posts stand, how steel is put in and how to test it, the agent has to find out from what the engine says about itself.

[RESCUE.md](RESCUE.md) is about something else: a program that was written for this task, without a language model. [The first ten tries](../../docs/STATUS.md#fresh-agents-save-the-mill) are in the status.

```sh
examples/load_bearing/fresh_agent.py build/cabal_cli --check                              # does the judge work? Uses no session
examples/load_bearing/fresh_agent.py build/cabal_cli --prompt 0                           # what the agent is told about attack 0
examples/load_bearing/fresh_agent.py build/cabal_cli --pilot --out build/fresh_agent/pilot    # one try that doesn't count
examples/load_bearing/fresh_agent.py build/cabal_cli --out build/fresh_agent/first            # the ten counted tries
```

A try starts `claude -p` and uses the plan of whoever is logged in there. It takes the default model, and the last line of the table says which one that was. `--at-once 3` lets three agents work at the same time, each with an engine of its own. The tries don't run in CI; `test_fresh_agent.py` does, and needs neither engine nor agent.

"Refused" counts the calls that the engine refused. "Too long" counts the answers of the engine that were longer than Claude Code passes on. The agent then reads only that there was one.

`--out` has to be a new folder, so no try can replace another. For each seed it keeps the question, the whole session, the game before and after, and the result. `build/` isn't committed.

## One try

1. The script plays the game to the ruin, with an attack drawn from the seed, and presses R. It stops at the moment before the charges go off again, when the steel would go in.
2. It serves this moment over MCP, from a copy of the project in a temporary folder.
3. It starts `claude -p` in an empty folder. The agent gets the engine's MCP tools and nothing else: no shell, no files, no web, no memory, no skills, no settings, no `CLAUDE.md`, no other MCP servers. The first line of the session lists what is there. If that is anything but the engine's own tools, the script stops the session, and the try counts as failed.
4. When the agent stops, or after its turns or minutes are used up, the script saves the game as it is. In an engine of its own it presses R and waits for the end.
5. The checks of shot 7 in `tests/story.test.json` decide, all but the tick, which belongs to that recording. The script reads them from that file.

The ten seeds are the first ten, counted from 0, whose attack brings down the mill without steel. `--falls 0 14` finds them. It tries each attack at three different ticks, because the cracks depend on the tick.

## What was left out

The copy of the project holds only `cabal.project.json`, the models, textures, figures and sounds, and the prepared moment as `mill.game.json`. The engine refuses every path outside this folder. Left out:

- `agent.py`, `reinforce.py`, `challenge.py`, `check_rescue.py` and every other program
- `RESCUE.md`, `README.md`, this file, and the web page
- `tests/`, which say when steel goes in and what has to hold
- `load_bearing.game.json`, which holds the fixed frame

In the prepared moment itself these are missing:

- the recipe of the fixed frame, in the data of `Mill`
- the 25 measuring points and labels that are named after the places of that frame
- `how`, in the data of `Help`: what the program of RESCUE.md needs to know
- two lines of text that say where steel helps

When an attack is over, the game still says that R puts in a fixed frame, but no frame is there any more. The recipe that builds the mill is still in the data of `Mill`. It says where the posts stand, which everybody can see, and nothing about steel.

## What counts as breaking the rules

The script compares the game before and after. The mill can stand and the try still fail, if

- the game isn't at the moment before the attack
- a charge or anything else is missing or changed, or something solid was added
- a rule of the game, a key, gravity, the ground or a material is different, or collapse is off
- voxels are pinned in place
- the agent brought down the engine, or left a game that can't be loaded
- the mill has more of any material but steel, or more than 2 % of its own voxels are gone

Ignored: how things look, a camera or light left behind, and what moves by itself. To find that out, the script lets the untouched game run for 3000 ticks. It compares how much of each material the mill has, not where: brick that was moved within the mill goes unnoticed.
