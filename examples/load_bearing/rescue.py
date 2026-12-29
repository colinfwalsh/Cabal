"""Shot 9: a program joins the game and looks for the steel that saves the mill. This is the game's side of it, as data:
what a program finds out about the question, where its pictures go, and what happens if it answers, answers nonsense, or
doesn't answer. `agent.py` is such a program; the game knows nothing about it, and it knows nothing about the mill.

A program finds the entity with the tag `help wanted`. Its data say everything that it has to know:

| Key | What it means |
| --- | --- |
| `how` | never changes: the building, the key for the recipe, and so on, see HOW |
| `open`, `number` | whether a question is open, and which one. An answer to an old question changes nothing |
| `stage` | `asking`, `building`, `ready`, `attack`, `quiet` once every charge has gone off, `over`, or `gave up` |
| `result` | `holds` or `fell`, when it is over |
| `who`, `title`, `says`, `proof` | texts of the program: its name, what stands above the pictures, below them, and at the end |
| `silent` | ticks since the program last set this to 0. After SILENT of them the game goes on without it |
| `answer` | what the program decides: `build` (the recipe is there), `none needed`, `nothing holds` or `gave up` |

The game never waits for a program: whoever plays can walk about, strike the mill or put in the fixed frame with R.
"""

BUILD_TICKS = 300
PATIENCE = 60 * 60  # Ticks until the game goes on without an answer.
SILENT = 60 * 10
NOBODY = 60 * 6  # So long somebody can still join.
LOAD_TICKS = 8  # Align the load checks. The proof's blast rule separately fixes the fracture seed.
TRIES = 16
SEEN = 60 * 2  # So long the pictures stay after the answer, with the one that was taken marked.

HOW = {
    "building": "name:Mill", "recipe_key": "rescue", "material": "steel",
    "charges": "tag:charge", "goes_off": "kept",  # The entities that go off, and the key that says which of them do.
    "attack_input": "back",  # Press this when the stage is `ready`.
    "pictures": "tag:try",  # Elements for a try each: data `n`, `idea`, `result`, and the name of the one for its `picture`.
    "patience_ticks": PATIENCE, "silent_ticks": SILENT}
HELP = {"name": "Help", "tag": "help wanted", "data": {
    "how": HOW, "open": False, "number": 0, "stage": "", "answer": "", "result": "", "who": "", "title": "", "says": "", "proof": "",
    "waited": 0, "silent": 0, "kept": False, "wish": "", "why": ""}}

CONTROLS = [("help", "g", 1), ("help", "pad_b", 1)]
STAGES = {"asking": ("7  It holds", "A program looks for steel that holds your charges.", "Walk about as you like. R: don't wait, put in the fixed frame")}
# The mill in the left half of the picture, because the tries fill the other one.
VIEWS = {"ask": (70, False, [(0, (-27, 8, -31), (-10.5, 9, 3)), (30, (-31, 11, -27), (-11.5, 9, 7))])}

NOBODY_JOINED = "No program has joined, so the fixed frame goes in."
ANSWERS = ("build", "none needed", "nothing holds", "gave up")
REASONS = {"nobody": NOBODY_JOINED, "slow": "The program took too long, so the fixed frame goes in.",
           "silent": "The program doesn't answer any more, so the fixed frame goes in.",
           "nonsense": "Nobody understands the program's answer, so the fixed frame goes in.",
           "broken": "What the program wanted can't be built, so the fixed frame goes in.", "player": ""}

WIDE, HIGH = 216, 121  # Of a try's picture.
BAND, LOW_BAND = 280, 0  # The least height of the strip with the goal; the lower one leaves room for the pictures.


def interface(element, small, on_glass):
    """`small` and `on_glass` are the looks that the game has for small print and for what lies over the picture."""
    tiny = {**small, "size": 18}
    out = [
        element("Tries", anchor="top_right", x=-24, y=16, arrange="column", gap=7, **on_glass,
                tall={"anchor": "bottom", "x": 0, "y": -310, "gap": 4, "padding": 8}),
        element("Tries title", "Tries", kind="text", size=28, bold=True, text="{Help.title}", tall={"size": 22}),
    ]
    for row in range(4):
        out.append(element(f"Tries {row + 1}", "Tries", kind="panel", arrange="row", gap=10, tall={"gap": 6}))
        for n in range(4 * row + 1, 4 * row + 5):
            out += [element(f"Try {n}", f"Tries {row + 1}", tag="try", data={"n": n, "picture": f"Try {n} picture", "idea": "", "result": ""}, kind="panel", arrange="column", gap=1,
                            width=WIDE + 6, height=HIGH + 58, padding=3, radius=6, background="#ffffff10", tall={"width": 142, "height": 148}),
                    element(f"Try {n} picture", f"Try {n}", kind="image", show=False, width=WIDE, height=HIGH, tall={"width": 120, "height": 68}),
                    element(f"Try {n} idea", f"Try {n}", text=f"{{Try {n}.idea}}", **tiny, tall={"size": 13}),
                    element(f"Try {n} result", f"Try {n}", text=f"{{Try {n}.result}}", **tiny, tall={"size": 13})]
    return [
        *out,
        element("Tries say", "Tries", width=4 * (WIDE + 16) - 10, min_height=60, wrap=True, text="{Help.says}", **small, tall={"width": 586, "size": 18}),
        element("Why", "Words", show=False, wrap=True, text="{Help.says}", **small),
        element("Proof", "End words", show=False, wrap=True, text="{Help.proof}", **small),
        element("Other way", "End words", show=False, text="R goes back and puts in the fixed frame. G goes back and asks a program.", **small),
    ]


def rules(game, steel_goes_in):
    """The rules of `game`, the module that builds it. They come before its own, because the first one that applies
    changes the state, and the ones below it look at that. `steel_goes_in(key)` is what it does to put in steel."""
    rule, data, state, pressed, topic, go = game.rule, game.data, game.state, game.pressed, game.topic, game.go

    def helps(key, value):
        return game.set_data(key, value, "name:Help")

    def asks(key, value, op="=="):
        return data(key, op, value, of="name:Help")

    question = [game.add_data("number", 1, "name:Help"), helps("open", True), helps("answer", ""), helps("result", ""), helps("stage", "asking"),
                helps("title", "Waiting for a program to join"), helps("says", ""), helps("proof", ""), helps("waited", 0), helps("silent", 0)]
    carry = ["name:Story", "tag:charge", "name:Help"]

    def pictures(are_seen):
        return [game.show("Tries", are_seen), game.put("name:Goal", "ui", min_height=LOW_BAND if are_seen else BAND)]

    def fixed_frame(why):
        return [*go("steel"), game.set_data("hint", REASONS[why]), *pictures(False), helps("open", False), helps("stage", "")]

    return [
        # What this has to offer, when shot 7 begins.
        rule("help: offer", topic("ruin"), [game.set_data("hint", "Or press G: ask a program to find better steel")]),
        rule("help: ask", pressed("help"), [*go("asking"), *game.RISEN, *question, game.set_data("steel", "no"), helps("kept", False), {
            "action": "go_back", "moment": "built", "backwards_sec": game.BACKWARDS, "carry": carry}], when=[state("ruin")]),
        # The other way, after the end. Then everything is as it was before any steel, and the charges know their ticks again.
        *(rule(f"help: other way: {wish}", pressed(name), [*first, helps("wish", wish), helps("kept", True), {
            "action": "go_back", "moment": "no steel yet", "backwards_sec": game.BACKWARDS, "carry": ["name:Help"]}], when=[state("end"), asks("stage", "over")])
          for wish, name, first in (("ask", "help", question), ("steel", "back", []))),
        rule("help: wish: ask", "tick", [*go("asking"), helps("wish", "")], when=[asks("wish", "ask")]),
        rule("help: wish: steel", "tick", [*fixed_frame("player"), helps("wish", "")], when=[asks("wish", "steel")]),
        rule("help: wish: instead", "tick", [*fixed_frame("broken"), helps("wish", "")], when=[asks("wish", "instead")]),
        # The first tick without steel. It is kept, and the one after it begins what was wished for.
        rule("help: begins", "tick", [
            *game.own_eyes(), *pictures(True), game.put("name:Sight", "ui", show=False), {"action": "raise", "topic": "help is wanted"}],
             when=[state("asking"), data("steel", "==", "first")]),
        rule("help: see it", topic("help is wanted"), [*game.view("ask"), game.show("Own eyes", False)], when=game.STILL),
        rule("help: these go off", topic("help is wanted"), [game.put("self", "mesh_renderer", visible=True)], each="tag:charge", when=[game.of_self("kept", True)]),
        rule("help: now", "tick", [game.set_data("steel", "no")], when=[data("steel", "==", "first")]),
        *(rule(f"help: a way back: {name}", "tick", [game.set_data("steel", "first"), helps("kept", True), {"action": "keep_moment", "moment": "no steel yet"}],
               when=[state(name), data("steel", "==", "no"), asks("kept", False)]) for name in ("steel", "asking")),
        # Nobody has to wait for a program.
        rule("help: wait", "tick", [game.add_data("waited", 1, "name:Help"), game.add_data("silent", 1, "name:Help")], when=[asks("open", True)]),
        rule("help: never mind", pressed("back"), fixed_frame("player"), when=[state("asking")]),
        *(rule(f"help: {why}", "tick", fixed_frame(why), when=[state("asking"), asks("open", True), *late]) for why, late in (
            ("nobody", [asks("who", ""), asks("waited", NOBODY, ">=")]), ("silent", [asks("who", "", "!="), asks("silent", SILENT, ">=")]),
            ("slow", [asks("waited", PATIENCE, ">=")]), ("nonsense", [asks("answer", known, "!=") for known in ("", *ANSWERS)]))),
        # What it can answer.
        rule("help: build", "tick", [*go("steel"), game.set_data("steel", "going in"), game.set_data("goal", "The program's steel goes in."), helps("open", False), helps("stage", "building"), helps("waited", 0), *steel_goes_in(HOW["recipe_key"])],
             when=[state("asking"), asks("open", True), asks("answer", "build")]),
        rule("help: no steel in", "tick", [*go("ready"), game.set_data("goal", "Press R: no steel is needed. Every charge goes off again."), helps("stage", "ready")],
             when=[state("steel"), data("steel", "==", "none"), asks("waited", SEEN, ">=")]),
        rule("help: no steel", "tick", [*go("steel"), game.set_data("steel", "none"), helps("open", False), helps("stage", "building"), helps("waited", 0), {"action": "raise", "topic": "lamps"}, {"action": "raise", "topic": "shutters"}, {"action": "raise", "topic": "gates"}, *game.own_eyes()],
             when=[state("asking"), asks("open", True), asks("answer", "none needed")]),
        *(rule(f"help: {answer}", "tick", [helps("open", False), helps("stage", "gave up"), game.set_data("goal", "Press R: the fixed frame goes in instead."),
                                           game.set_data("hint", "Nothing about the mill has changed")],
               when=[state("asking"), asks("open", True), asks("answer", answer)]) for answer in ("nothing holds", "gave up")),
        # The pictures lie where the game says how to get back to one's own eyes.
        rule("help: look at them", "tick", [game.show("Own eyes", False)], when=[state("steel"), asks("stage", "building"), asks("waited", 1)]),
        rule("help: it was this one", "tick", [*pictures(False), game.show("Why", True)], when=[state("steel"), asks("stage", "building"), asks("waited", SEEN)]),
        rule("help: own eyes again", "tick", [game.show("Own eyes", True)],
             when=[state("steel"), asks("stage", "building"), asks("waited", SEEN), data("view", "!=", ""), data("view", "!=", "replay")]),
        # A recipe that is wrong or stops halfway never gets there. Then all of it is taken away again.
        rule("help: it goes in", "tick", [game.add_data("waited", 1, "name:Help")], when=[state("steel"), asks("stage", "building")]),
        rule("help: broken", "tick", [helps("wish", "instead"), helps("stage", ""), {"action": "go_back", "moment": "no steel yet", "carry": ["name:Help"]}],
             when=[state("steel"), asks("stage", "building"), asks("waited", BUILD_TICKS + 60, ">=")]),
        # The numbers of the fixed beams say nothing here.
        rule("help: it is in", topic("ready"), [helps("stage", "ready"), game.show("Steel", False)], when=[asks("stage", "building")]),
        rule("help: get ready", pressed("back"), [game.set_data("state", "set"), game.set_data("steel", "proof"), game.show("Why", False)],
             when=[state("ready"), asks("stage", "ready"), *game.people.NOBODY_NEAR]),
        rule("help: go", {"event": "every", "ticks": LOAD_TICKS}, go("attack"), when=[state("set"), *game.people.NOBODY_NEAR]),
        rule("help: attack", topic("attack"), [helps("stage", "attack")]),
        rule("help: quiet", "tick", [helps("stage", "quiet")], when=[state("attack"), asks("stage", "attack"), data("quiet", ">", 0)]),
        rule("help: without steel", topic("end"), [game.set_data("text", "All of your charges went off once more, and the mill stands without any steel.")],
             when=[asks("answer", "none needed"), asks("stage", "", "!="), asks("stage", "over", "!="), data("title", "==", "It holds")]),
        *(rule(f"help: over: {result}", topic("end"), [helps("stage", "over"), helps("result", result), game.show("Proof", True), game.show("Other way", True)],
               when=[asks("stage", stage), data("title", "==", title)])
          for stage in ("attack", "quiet") for result, title in (("holds", "It holds"), ("fell", "It fell"))),
    ]
