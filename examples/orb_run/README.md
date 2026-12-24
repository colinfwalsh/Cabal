# Orb Run

Roll the red ball to the three brass coins and stay away from the guard. A menu starts it, the score and a clock run along, and at the end you can play again. The whole game is data: 22 entities, half of them its interface, seven rules and ten tests.

```sh
build/cabal_cli test --project examples/orb_run
build/cabal_cli play orb_run.game.json --project examples/orb_run                 # in a window, on a Mac
build/cabal_cli run orb_run.game.json --ticks 600 --project examples/orb_run      # nobody presses Start, so the menu stays
```

| File | What it is |
| --- | --- |
| `orb_run.game.json` | the game: entities, rules, camera and light |
| `tests/play.test.json` | plays it from its menu: win, win again, lose, stand still, run into the walls, and looks at the screen in five sizes |
| `build.py` | builds the game through the API and saves it |

## The rules

The player's `state` is `menu`, `playing`, `won` or `lost`. The player and the guard only move while it is `playing`.

| Rule | Runs | Does |
| --- | --- | --- |
| `start` | when Start or Play again is pressed | puts everything back, lays out three coins, sets the numbers to zero and `state` to `playing` |
| `clock` | every tick | counts the player's `seconds` |
| `roll` | every tick | pushes the player with the inputs `move_x` and `move_z` |
| `chase` | every tick | moves the guard towards the player when they are near |
| `take coin` | when a coin touches the player | removes the coin and adds one to the player's `coins` |
| `win` | every tick | sets the player's `state` to `won` at three coins and shows the end card |
| `lose` | when the guard touches the player | sets `state` to `lost` and shows the end card |

## The interface

Menu, score, clock and end card are entities with a component `ui`. Their texts are bound to the player's data, as in `{Player.coins}`, so no rule writes a text. Both buttons have the tag `start`, and one rule serves them. `ui.tree` shows an agent what is on the screen, and `ui.press` presses a button.

## Change it

To change the game, edit `build.py`, run it with `python3 examples/orb_run/build.py build/cabal_cli` and run the tests again. Or load the game through an agent and change it live.
