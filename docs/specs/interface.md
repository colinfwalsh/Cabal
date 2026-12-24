# Spec: interface in the game

**Status:** proposed. **Why:** a game needs a score, a menu and a "play again" button.

## Decisions

1. **Elements are entities** with a `ui` component, so leases, undo, clips, rules and saving work without new code.
2. **A small layout model:** rows, columns, anchors, padding. No style sheets.
3. **Values are bound, not pushed.** A text can show `{Player.score}`. Rules don't have to update it.
4. **Agents can operate it.** `ui.tree` returns what is on screen with text, rectangle and state. `ui.press` works like a tap and fails if the element is covered.

## Work

1. Component `ui`: kind (text, image, bar, button, panel), anchor, size, colors, binding.
2. Text through one built-in font with Latin, then font files.
3. Drawing in both renderers after tone mapping.
4. Triggers `ui_pressed` and `ui_changed`; focus for keyboards and gamepads.
5. Checks in `sim.expect`: an element is visible, shows a text, isn't covered.

## Checks

- A play test starts a game from a menu, wins and reads the score from the screen.
- Layouts hold at 16:9, 4:3 and 9:16. A test reports text that is cut off.
