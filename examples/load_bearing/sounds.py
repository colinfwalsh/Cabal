"""What is heard beside the physics. The engine makes the sounds of all that is hit, slides, breaks, walks or is built from
what it is made of, and it knows the walls and the echo. Here is what it can't know: what the things of the game are made
of, and the sounds of make_sounds.py that rules start and stop."""

import make_sounds

# What a thing is made of that has no voxels, by its tag. These are names of the engine's own sounds.
MADE_OF = {"crate": "timber", "fence": "timber", "door": "timber", "clock": "cast iron", "lamp": "steel", "link": "steel", "hook": "steel",
           "shutter south": "steel", "shutter north": "steel", "shutter west": "steel", "shutter east": "steel"}
SCENERY = {"Field": "soil", "Beams": "timber", "Cart": "timber", "Barrel": "timber", "Millstone": "concrete"}  # By the first word of its name.
STEPS = {"player": 2}  # Who has steps, and how heavy they are.

# The wind sits in the trees around the yard, and never twice at the same pitch, so nobody hears that it repeats itself.
WIND = [((-38, 7, 22), 0.94), ((-29, 5, -40), 1.09), ((9, 7, -66), 0.87), ((34, 7, -12), 1.0), ((24, 9, 41), 1.17)]
OVER_THE_DOOR = {"inside": (0, 3.6, -9.2), "outside": (0, 4.4, -10.7)}
SWITCH = (-1.9, 1.5, -9.2)
BELL = (0, 25, 0)

# How loud each of them is one metre away, as the `volume` of play_sound.
LOUD = {"wind": 0.5, "horn": 3, "door shuts": 1.2, "door opens": 1.2, "switch": 1, "hum": 0.05, "fuse": 2, "knock": 1, "clang": 1.5, "bell": 10, "result": 0.3}


def dressed(thing):
    """The same thing with what the ears need to know about it in its data."""
    tag = thing.get("tag", "")
    known = {}
    if tag in MADE_OF:
        known["sound_material"] = MADE_OF[tag]
    if tag == "scenery" and thing["name"].split()[0] in SCENERY:
        known["sound_material"] = SCENERY[thing["name"].split()[0]]
    if tag in STEPS:
        known["step_sound"] = STEPS[tag]
    if tag == "try":
        known["told"] = False
    return {**thing, "data": {**thing.get("data", {}), **known}} if known else thing


def prepare(call, folder):
    """Writes the files into the folder of the game and gives them their names."""
    for name, seconds in make_sounds.main(folder).items():
        call("audio.set_clip", name=name, path=make_sounds.path_of(name), seconds=seconds)


def play(name, reach=0, **more):
    """`reach` is where it ends, in metres. Without one it only gets quieter."""
    return {"action": "play_sound", "clip": name, "volume": LOUD[name], "max_distance": reach, **more}


def rules(game):
    """The rules of `game`, the module that builds it. None of them changes anything but what is heard, except `told`."""
    rule, data, topic, at = game.rule, game.data, game.topic, game.at
    lit = [game.of_self("newest", True), game.of_self("lit", True)]
    iron = [f"shutter {side}" for side in game.PUSHES]

    def strikes(name, tag, sound):
        return rule(f"sound: {name}: {tag}", game.pressed("strike"), [play(sound, target="other")],
                    aim={"of": "name:Eye", "within": 3, "to": f"tag:{tag}"}, cooldown_ticks=20, when=[data("state", "!=", "menu")])

    return [
        rule("sound: wind", "start", [play("wind", at=at(*place), pitch=pitch, looping=True) for place, pitch in WIND]),
        rule("sound: the clock strikes", topic("built"), [play("bell", at=at(*BELL))]),
        rule("sound: the clock strikes again", topic("end"), [play("bell", at=at(*BELL))], when=[data("title", "==", "It holds")]),
        rule("sound: the door shuts", topic("dark"), [play("door shuts", target="name:Door")]),
        rule("sound: the door opens", topic("out"), [play("door opens", target="name:Door")]),
        *(rule(f"sound: horn: {when}", topic(when), [play("horn", at=at(*OVER_THE_DOOR[side]))]) for when, side in (("out", "inside"), ("attack", "outside"))),
        *(strikes("wood", tag, "knock") for tag in ("crate", "rack")),
        *(strikes("iron", tag, "clang") for tag in iron),
        # The lamps, as long as they have current.
        *(rule(f"sound: switch {row + 1}", topic(f"row {row + 1}"), [play("switch", at=at(*SWITCH))]) for row in range(len(game.ROWS))),
        *(rule(f"sound: hum {row + 1}", topic(f"row {row + 1}"), [play("hum", target="self", looping=True, reach=12)], each="tag:lamp",
               when=[game.of_self("row", row)]) for row in range(len(game.ROWS))),
        rule("sound: no more hum", topic("no power"), [{"action": "stop_sound", "clip": "hum"}]),
        rule("sound: the lamp in the corner", topic("the corner"), [{"action": "stop_sound", "clip": "hum", "target": "name:Lamp 7"}]),
        # The fuse burns as long as its sound. The one that is put out in shot 6 is already lit when the player gets there.
        rule("sound: fuse", topic("a charge"), [play("fuse", target="self")], each="tag:charge", when=lit),
        rule("sound: put out", topic("a pause"), [{"action": "stop_sound", "clip": "fuse"}]),
        # A program has tried something, and its picture appears.
        rule("sound: a result", "tick", [play("switch", spatial=False, pitch=1.6, volume=LOUD["result"]), game.set_data("told", True, "self")], each="tag:try",
             when=[data("stage", "==", "asking", of="name:Help"), game.of_self("told", False), data("result", "!=", "", of="self")]),
    ]
