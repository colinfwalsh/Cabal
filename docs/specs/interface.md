# Spec: interface in the game

**Status:** done, except for the display: games show text, bars, pictures, buttons and menus in screenshots and play tests, and `cabal play` lets a person use them. The pass for the GPU has run on a hidden screen, where nobody has looked at it. **Why:** a game needs a score, a menu and a "play again" button.

Write a game? Go to [the chapter for you](#writing-an-interface). [Orb Run](../../examples/orb_run/README.md) and [the mill](../../examples/mill/README.md) use all of it.

## Decisions

1. **Elements are entities** with a component `ui`, so leases, undo, clips, rules, saving and going back work without new code. A parent holds its children.
2. **Values are bound, not pushed.** A text shows `{Player.score}`. No rule has to update it, and a name that doesn't exist is refused when the element is set.
3. **A small layout model in whole numbers:** rows, columns, anchors, padding, wrapping. Lengths are in units of a picture 1,080 high. So every computer and every size of picture gives the same rectangles, and only the ratio of width to height matters. No style sheets.
4. **It lies over the finished picture,** after tone mapping. Both renderers draw the same list of shapes, letters and pictures. A game without `ui` gives the picture it gave before, to the byte.
5. **A press is an input of the game.** It is recorded, replayed and undone like a key. What only the display knows, such as the pointer above a button, never reaches the game.
6. **Agents don't need a picture.** `ui.tree` says what is on the screen, and `ui.press` works like a tap: it is refused where a tap would do nothing.

## Writing an interface

### A menu, a score and a way to win

Spawn the elements with `world.spawn`, what holds others first. This is a menu with one button, and a score in the corner that comes when the menu goes. `parent_id` is the number that the answer for the menu named, here 1:

```json
{"name": "Player", "data": {"score": 0, "state": "menu"}}
{"name": "Menu", "components": {"ui": {"anchor": "center", "margin": 24, "fill": "width", "max_width": 700, "arrange": "column", "gap": 20, "padding": 40, "radius": 24, "background": "panel"}}}
{"name": "Title", "parent_id": 1, "components": {"ui": {"kind": "text", "text": "Star Catcher", "size": 72, "bold": true}}}
{"name": "Start", "parent_id": 1, "components": {"ui": {"kind": "button", "text": "Start", "fill": "width", "focus": true}}}
{"name": "Score", "components": {"ui": {"kind": "text", "text": "{Player.score} stars, {time:m:ss}", "anchor": "top_left", "margin": 24, "padding": 12, "radius": 12, "background": "panel", "size": 48, "show": false}}}
```

One rule makes the button work, with `logic.add_rule`. `set_component` changes the fields that you name and leaves the others:

```json
{"rule": {"id": "start", "on": {"event": "ui_pressed", "a": "name:Start"}, "actions": [
  {"action": "set_component", "target": "name:Menu", "component": "ui", "value": {"show": false}},
  {"action": "set_component", "target": "name:Score", "component": "ui", "value": {"show": true}},
  {"action": "set_data", "target": "name:Player", "key": "state", "value": "playing"}]}}
```

A play test starts it as a person would, and reads the screen:

```json
{"within_ticks": 60, "mode": "together", "inputs": [{"tick": 0, "press": "name:Start"}], "checks": [
  {"check": "ui_visible", "of": "name:Menu", "negate": true},
  {"check": "ui_text", "of": "name:Score", "value": "0 stars, 0:00"},
  {"check": "ui_fits"}]}
```

### Kinds

| `kind` | Shows | Its fields |
| --- | --- | --- |
| `panel` | a box, or nothing if it only holds others | `background` |
| `text` | words and values, on as many lines as it needs | `text`, `size`, `bold`, `color`, `text_align`, `wrap` |
| `button` | a text that can be pressed | the same, and `enabled`, `focus` |
| `bar` | how full something is | `value`, `max`, `color` |
| `image` | a picture of the project | `image` |

Every kind can have a `background`, a second colour `background_to` for a gradient `down` or `across`, a `border` with a `border_color`, round corners with `radius`, and `opacity`, which counts for everything inside too.

A colour is `#RGB`, `#RRGGBB`, `#RRGGBBAA` or a name: `text`, `muted`, `accent`, `good`, `warning`, `bad` for letters, `panel`, `raised`, `button`, `disabled`, `track` for areas, `button_text`, `disabled_text`, and `none`. The names for letters have a contrast of at least 4.5 to 1 on `panel`, `raised` and `track`, whatever shines through them, and `button_text` and `disabled_text` on their buttons; a test calculates it after WCAG 2.2. Nobody checks the colours that you choose yourself.

### Where things go

- **Without a parent** an element holds on to a point of the picture: `anchor`, from `top_left` to `bottom_right`. `margin` keeps it away from the edge, `x` and `y` move it to the right and down.
- **A parent** places its children side by side (`arrange: "row"`), below each other (`"column"`), or each at its own anchor (`"free"`). `gap` lies between them and `padding` around them. `align` places them across the row and `justify` along it: `start`, `middle` or `end`.
- **An element is as large as what it holds,** unless it has a `width` or `height`, or `fill` takes the room that is left. `min_…` and `max_…` limit both.
- **Order:** what comes later lies on top. `order` decides, then the entity's number.

A picture of 9:16 is only 608 units wide, and one of 16:9 has 1,920. A card that fits both has `"fill": "width"`, a `margin` and a `max_width`, as the menu above. A text in it breaks its lines at spaces. A word that is longer than the line isn't broken and counts as cut off.

**A second layout** goes into `tall`, for pictures that are taller than wide. It holds only what is different: `anchor`, `x`, `y`, `margin`, `padding`, `gap`, `width`, `height`, their limits, `fill`, `arrange`, `align`, `justify`, `size` and `text_align`. What an element says and whether it is shown is the same in both, so rules never have to ask what shape the window has. A list that stands at the side of a wide picture and lies above the edge of a tall one:

```json
{"anchor": "left", "margin": 40, "arrange": "column", "gap": 12, "tall": {"anchor": "bottom", "y": -240, "arrange": "row"}}
```

A call that sets `tall` sets all of it, and `null` takes it away. A clip moves the element's own `x`, `y`, `width` and `height`, so it does nothing in a tall picture if `tall` sets the same field.

Text that has no room isn't cut silently: `ui.tree` says in `cut_off` what is missing where, and the check `ui_fits` fails.

### Values

| In a text | Shows |
| --- | --- |
| `{Player.score}` | `score` in the data of the only entity named Player. `{Player.stats.hp}` goes one deeper, `{Player.board.KEY}` looks on its blackboard |
| `{name:Red door.locked}` | the same for names with spaces or other signs |
| `{tag:coin.count}` | how many entities have the tag |
| `{Cart.position.y}`, `{Cart.speed}`, `{Cart.rigid_body.mass}` | where it is, how fast it moves, and fields of its components. Data of the same name comes first. `{id:7.speed}` names it by number |
| `{Mill.voxels}`, `{Mill.height}`, `{Mill.load}` | of a building of voxels: what is still joined to the ground, how high that reaches in metres, and the load of its weakest joint in percent, while the collapse is on |
| `{self.label}` | of the element itself, so that many elements can share one text |
| `{tick}`, `{time}`, `{state_hash}` | ticks, seconds, and the first eight digits of the hash that two equal games share |

After a second colon comes the format: `{Player.score:000}`, `{Mill.voxels:0,000}`, `{Player.speed:0.0}`, `{Player.health:0%}`, and for seconds `{time:m:ss}`, `mm:ss`, `m:ss.00` or `h:mm:ss`. A clock rounds down, all others to the nearest. All figures are equally wide, so a running clock doesn't jiggle. `{{` and `}}` are braces, and `\n` starts a new line.

A bar takes the same in `value` and `max`, and needs no braces: `"value": "Player.health", "max": "100"`.

**Braces work in `text` only.** A data value that holds `{Mill.voxels}` is shown with the braces, and `ui.tree` and `engine.status` say so.

**Give data its keys from the start.** `{Player.score}` is refused while Player has no `score`, because that is what a slip of the pen looks like. If the entity goes away later, the text shows `–`, and `ui.tree` says why.

### Buttons and rules

- **`ui_pressed`** runs in the tick after the press, after the rules on `tick` and before physics. **`ui_changed`** runs when the text or value of an element is another than one tick ago. That it appears or goes away is no change, a hidden one counts too, and `{state_hash}` doesn't count.
- `self` is the element, unless the rule has `each`. Then `self` is each of those entities and the element is `other`. So one button can do something to all lamps: `"each": "tag:lamp"`.
- One rule can serve several buttons: give them a tag and write `"a": "tag:start"`.
- **`focus: true`** is for buttons of a menu. The keys and the gamepad go to it as soon as it can be pressed, and the game doesn't get the arrow keys, Enter, Space, the cross, the left stick or A until the menu is gone. In a game that holds the mouse, it also sets the pointer free. Leave it away for buttons that are there while people play.
- **The next button** for an arrow is the nearest whose middle lies in that direction. One in the same row or column comes first, and a step to the side counts three times. `ui.next_focus` tells it. It doesn't depend on the order in which elements were made.
- "Play again" is a rule with `go_back` to a moment that a rule on `start` has kept, or one that puts everything in its place, as in Orb Run. Behind Escape a person finds "Start again" in every game.
- **Clips** can move `ui.x`, `ui.y`, `ui.width`, `ui.height`, `ui.opacity` and `ui.show`.

### In a play test

| Check | Holds when |
| --- | --- |
| `ui_visible` | the element is shown, with all that holds it |
| `ui_text` | it shows this text, values included. `op` can be `==`, `!=` or `contains` |
| `ui_uncovered` | nothing covers a part of it. If something does, the answer names all of it |
| `ui_fits` | nothing of it is cut off, and no other panel or button lies partly on it and partly beside it. One that lies on it as a whole is meant. Without `of` it asks that of the whole interface |

The picture is 16:9 unless a check has a `width` and a `height`. Put the same check with 9:16 beside it if the game should run on a phone: there `tall` counts. An input `{"tick": 60, "press": "name:Start"}` presses a button.

### Fonts and pictures

The built-in font is Noto Sans, regular and bold, with the letters of most European languages that write Latin, digits and common signs. For a sign that a font lacks there is a box, and `ui.tree` counts them.

`project.import_font` takes a `.ttf` file of the project, and `project.import_image` a PNG file of at most 4,096 pixels a side. The game file remembers path and SHA-256. A file that has changed since isn't used, and `ui.list_files` says so.

### For agents

- **`ui.tree`** lists what is shown: text, rectangle, state, `covered_by`, `cut_off`, `can_press`, and a `problem` if a value is missing. `all` adds what is hidden.
- **`ui.press`** by `entity_id` or `of`. The answer to a press that can't work says why: hidden, disabled, outside of the picture, or covered and by what.
- **`render.screenshot`** shows the interface when it draws what the active camera sees. For a picture from elsewhere say `"ui": true`, and `false` leaves it out.

## How it works

| Part | Where |
| --- | --- |
| Fonts, layout, the list, drawing in software. A library that knows nothing of games | `pkg/cabal_ui` |
| Values, `ui.tree`, `ui.press`, triggers and checks | `ui_text`, `ui_screen`, `rpc_ui` in `cabal_runtime` |
| Fonts and pictures from the project | `ui_files` in `cabal_host` |
| The pass for the GPU | `gpu_interface.blood` in `cabal_render` |
| Pointer, focus, the menu behind Escape | `screen_touch` and `overlay` in `cabal_play` |

- **Letters** are outlines (`glyf`) filled with their exact coverage: how much of each pixel lies inside. There are no hints and no colour fringes. A sheet keeps each letter that was needed, for its size and four places within a pixel.
- **A font file is data from strangers.** Each offset is checked before it is followed, everything has a limit, and a test feeds the reader 1,200 damaged ones.
- **The GPU pass** is one draw over the finished picture, with an instance for each shape. The vertex and fragment functions exist twice, for Metal and in Blood. `scripts/check_interface_shader.py` runs Metal's text as C++ on the processor and compares four pictures with the software renderer: at most 1 of 255 apart.

| Limit | |
| --- | --- |
| Elements | 1,024 |
| Letters of one element, and of all | 4,000 and 40,000 |
| Values in one text | 16 |
| Size of letters | 8 to 400 |
| Presses for one tick | 64 |
| Pictures, and their pixels in memory | 256, and 268 MB |
| Font file | 4 MB |

## Open

- **On a GPU.** The pass has run without an error, but no test compares its picture with the software's, and nobody has used the window on a display.
- **Text to type.** There is no field for a name.
- **Lists that scroll.** What doesn't fit has to be left out by the game.
- **Other scripts.** A font of the project can bring Greek, Cyrillic or others that go from left to right with one shape for each letter. Arabic, Hebrew and the scripts of India need more.
- **OpenType fonts** with outlines in `CFF` are refused.
- **The gamepad** has no button that opens the window's menu.
- **The demo games and `cabal_studio`** draw no interface.

## Checks

- Play tests start Orb Run and the mill from their menus, win, and read the score from the screen. At the menu and at the end, with the numbers and the end card on the screen, nothing is cut off or covered at 16:9, 4:3 and 9:16, at 640 × 360 and at 3840 × 2160. The recording of a round replays to the same hash.
- 83 of the stored answers are about the interface, rectangles included.
- The times are in [the status](../STATUS.md#speed).
