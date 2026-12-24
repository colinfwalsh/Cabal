# Orb Run

Roll the red ball to the three brass coins and stay away from the guard. The whole game is data: eleven entities, five rules and four tests.

```sh
build/cabal_cli test --project examples/orb_run
build/cabal_cli run orb_run.game.json --ticks 600 --project examples/orb_run
```

| File | What it is |
| --- | --- |
| `orb_run.game.json` | the game: entities, rules, camera and light |
| `tests/play.test.json` | plays it: win, lose, stand still, run into the walls |
| `build.py` | builds the game through the API and saves it |

## The rules

The player and the guard only move while the player's `state` is `playing`.

| Rule | Runs | Does |
| --- | --- | --- |
| `roll` | every tick | pushes the player with the inputs `move_x` and `move_z` |
| `chase` | every tick | moves the guard towards the player when they are near |
| `take coin` | when a coin touches the player | removes the coin and adds one to the player's `coins` |
| `win` | every tick | sets the player's `state` to `won` at three coins |
| `lose` | when the guard touches the player | sets `state` to `lost` |

To change the game, edit `build.py`, run it with `python3 examples/orb_run/build.py build/cabal_cli` and run the tests again. Or load the game through an agent and change it live.
