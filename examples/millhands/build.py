#!/usr/bin/env python3
"""Builds millhands.game.json by calling the engine: the hall of examples/mill with forty people at work.

    examples/millhands/build.py build/cabal_cli

The people, their work, the horns and the ways out are in people.py, for any game. Here is what this mill adds: where
everything stands, a porch that can block the main door, a player with a hammer, and charges that wait until everybody is out.
"""

import copy
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GAME = os.path.join(HERE, "millhands.game.json")
sys.path.insert(0, HERE)

from people import (  # noqa: E402
    ALL, DARK, GREEN, IRON, NOBODY_NEAR, PALE, PLAYER, Shift, add, at, block, clip, colour, counted, door_blocked, horn, keep, own, pressed, put, rounded, rule,
    script, settled, shining, thing, topic, turned)

mill = script("mill_build", "..", "mill", "build.py")
box, element = mill.box, mill.element


class Engine:
    def __init__(self, binary, *more):
        self.process = subprocess.Popen([binary, "serve", *more], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.ids = {}

    def call(self, method, **params):
        self.process.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n")
        self.process.stdin.flush()
        answer = json.loads(self.process.stdout.readline())
        if "error" in answer:
            sys.exit(f"{method} {json.dumps(params)[:2000]}\n{answer['error']}")
        return answer["result"]

    def spawn(self, thing):
        """`parent` is the name of the entity that holds it."""
        thing = dict(settled(thing, self.ids))
        parent = thing.pop("parent", None)
        made = self.call("world.spawn", **thing, **({"parent_id": self.ids[parent]} if parent else {}))["entity_u64"]
        if thing["name"] in self.ids:
            sys.exit(f"two things are called {thing['name']}")
        self.ids[thing["name"]] = made

    def volume(self, **volume):
        made = self.call("voxel.create", **volume)
        self.ids[volume["name"]] = made["entity_u64"]
        return made

    def end(self):
        self.process.stdin.close()
        self.process.wait()


# ------------------------------------------------------------------------------------------------------------- the hall

# The middles of the bays over the winches. The load goes up through a hatch there.
HATCHES = [(x, 4.2) for x in (-4.2, 0.0, 4.2)]
HATCH = 1.1
SIDE_DOOR = 4.0  # Where the window of the east wall is that reaches down to the floor, along z.


def hall():
    """The mill of the other example, with a second door and three hatches."""
    whole = copy.deepcopy(mill.MILL)
    whole["steps"].append({"do": "carve", "box": box((19.4, 0, 10 + SIDE_DOOR - 0.8), (0.6, 1, 1.6))})
    for x, z in HATCHES:
        whole["steps"].append({"do": "carve", "box": box((round(10 + x - HATCH / 2, 3), 3.8, round(10 + z - HATCH / 2, 3)), (HATCH, 0.2, HATCH))})
    return whole


def yard():
    """The yard of the other example, with a second gate across from the side door. Inside the walls of the mill it has
    boards on top, so steps sound like wood there."""
    whole = copy.deepcopy(mill.YARD)
    whole["steps"].append({"do": "carve", "box": box((39.6, 0.8, 20 + SIDE_DOOR - 1.5), (0.4, 2.4, 3))})
    whole["steps"].append({"do": "fill", "material": "timber", "box": box((10.6, 0.7, 10.6), (18.8, 0.1, 18.8))})
    return whole


# In front of the main door stands a porch of bricks on four posts of timber. Without the posts it comes down, breaks,
# and lies in the way.
PORCH = {"low": (-2.2, 3.2, -12.2), "size": (4.4, 1.0, 2.1)}
POSTS = [(x, z) for z in (-11.8, -10.75) for x in (-1.75, 1.75)]
POST = 0.3


def porch():
    wide, high, deep = PORCH["size"]
    low, least = PORCH["low"], min(z for _, z in POSTS) - POST / 2
    return [
        {"name": "Porch posts", "tag": "post", "size": at(4, low[1], 1.5), "position": rounded(-2, 0, least), "grounded": True, "recipe": {"steps": [
            {"do": "fill", "material": "timber", "box": box((round(2 + x - POST / 2, 3), 0, round(z - POST / 2 - least, 3)), (POST, low[1], POST))} for x, z in POSTS]}},
        {"name": "Porch", "tag": "porch", "size": at(wide, high, deep), "position": rounded(*low), "grounded": False, "recipe": {"steps": [
            {"do": "fill", "material": "brick masonry", "box": box((0, 0, 0), (wide, high, deep))},
            {"do": "carve", "box": box((0.3, 0.7, 0.3), (wide - 0.6, 0.3, deep - 0.3))}]}}]


LEAF = 1.8
CLOSED, OPEN = SIDE_DOOR, SIDE_DOOR + LEAF + 0.1
DOOR = [
    block("Side door", (10.08, 1.84, CLOSED), (0.12, 3.64, LEAF), solid=True, sound="timber", color=GREEN),
    *(block(f"Side door bar {n}", (0.07, y, 0), (0.03, 0.12, LEAF - 0.1), parent="Side door", color=IRON) for n, y in enumerate((-1.2, 0.2, 1.4))),
    block("Rail", (10.06, 3.74, SIDE_DOOR + 1), (0.08, 0.08, 2 * LEAF + 0.3), color=IRON),
]
SUN = thing("Sun", rotation=shining(-0.7, -0.55, 0.5), light={"kind": "directional", "intensity": 1.6, "color": colour(1.0, 0.9, 0.76)})

# Clear air outside and a little dust inside. The eye gets used to the dark, but it does not make night into day.
AIR = {"sky": {"visibility_km": 60},
       "haze": {"density": 0, "boxes": [{"low": at(-9.4, 0, -9.4), "high": at(9.4, 3.6, 9.4), "density": 0.012, "soft": 0}]}}
PICTURE = {"bloom_threshold": 0.85, "bloom_intensity": 0.35, "eye": {"makes_up": 0.8, "least": 0.1, "most": 12, "to_dark_sec": 1.5, "to_bright_sec": 0.4}}

# The charges of the mill are a metre wide, so that they are seen from the yard. Here people work between them.
CHARGES = [{**charge, "position": at(round(charge["position"]["x"] + (0.13 if charge["data"]["side"] == "west" else -0.13), 3), 1.5, charge["position"]["z"]),
            "components": {**charge["components"], "transform": {"scale": at(0.24, 0.5, 0.24)}}} for charge in mill.CHARGES]

# Lamps on cords from the planks, each where somebody works. They swing when the building is struck.
LAMPS = [(-4.2, -5.9), (4.2, -3.7), (0.3, -0.2), (-7.6, 0.6), (-4.4, 5.6), (4.4, 5.6)]
PLANKS, CORD = 3.8, 0.85
BRIGHT, DIM = 3.4, 1.1  # At work, and while the lamps of the horns turn: these hang on the same wire.


def lamp(n, x, z):
    name, unseen = f"Lamp {n}", {"cast_shadows": False}
    bulb = block(name, (x, PLANKS - CORD, z), (0.13, 0.16, 0.13), mass=2, mesh="cylinder", color=colour(1, 0.86, 0.62), tag="lamp", **unseen)
    bulb["components"]["mesh_renderer"]["material_slug"] = "lamp glass"
    bulb["components"]["rigid_body"]["angular_damping"] = 0.4
    bulb["components"]["light"] = {"kind": "point", "intensity": BRIGHT, "range": 9, "color": colour(1.0, 0.80, 0.54)}
    return [bulb, block(f"{name} shade", (0, 0.13, 0), (0.42, 0.05, 0.42), mesh="cylinder", parent=name, color=GREEN, **unseen),
            block(f"{name} cord", (0, (CORD + 0.15) / 2, 0), (0.02, CORD - 0.15, 0.02), mesh="cylinder", parent=name, color=DARK, **unseen)]


# --------------------------------------------------------------------------------------------------------- the people

def begin(n, rng):
    """The carriers stand in the aisle at first, one behind the other, but not where the columns are."""
    x, z = rng.uniform(-2.2, 1.9), -7.6 + 0.62 * n + rng.uniform(-0.15, 0.15)
    return x, min(z, -0.9 if abs(x) > 1.6 else z)


GATE = 21.3  # The gates are in the walls at 20 m.
SHIFT = Shift(
    seed=1871, zone_group=4,  # Who stands where, what they wear and how quick they are.
    carts=[(-4.3, -7.3), (-4.3, -4.5)], racks=[(3.9, z) for z in (-4.6, -2.8, -1.0, 0.8)], begin=begin,
    # Along the north wall: a lever and the press that it moves, all driven by one shaft under the ceiling.
    levers=[-7.4, -4.4, -1.5, 1.5, 4.4, 7.4], lever_z=7.45, shaft=(3.15, 8.95, 18.6),
    hatches=HATCHES, winch_z=2.4,
    talks=[(-7.7, 1.2), (0.2, -0.6), (7.7, -6.6)],
    sweeps=[
        [(-8.4, -2.0), (-8.0, -5.5), (-8.6, -8.2)],
        [(-0.6, -8.0), (-0.4, -5.2), (0.6, -3.0)],
        [(2.2, -7.9), (5.6, -7.6), (3.6, -6.4)],
        [(7.4, -3.2), (7.9, -0.2), (7.3, 1.6)],
        [(-8.2, 5.4), (-6.6, 6.1), (-8.0, 3.4)],
        [(1.2, 1.2), (-2.0, 1.0), (-4.6, 0.8)],
    ],
    foreman={"at": (1.9, -8.6), "ahead": (-0.35, 0.94), "look": (0, -2)},
    # One horn hangs over the aisle and one over the side door, which opens when they sound.
    horns={"hall": (0.0, 3.8, -4.4), "door": (10.55, 4.35, SIDE_DOOR - 1.55)}, heard_from=(0, 5, -10.5),
    with_horn=[put("tag:lamp", "light", intensity=DIM), put("tag:lamp", "mesh_renderer", material_slug="lamp glass dim"),
               {"action": "play_clip", "target": "name:Side door", "clip": "side door opens"},
               {"action": "play_sound", "clip": "door", "at": at(10, 2, SIDE_DOOR), "volume": 4, "max_distance": 40}],
    after_horn=[put("tag:lamp", "light", intensity=BRIGHT), put("tag:lamp", "mesh_renderer", material_slug="lamp glass")],
    # They make for the nearest of these places beyond the two gates, and spread over the yard on that side.
    outside=[(-3.8, -25.6), (0, -26.4), (3.8, -25.6), (25.4, 0.6), (25.8, 6.4)],
    gates={"east": (("x", ">", GATE), (23.0, -9.0), (32.5, 15.0)), "south": (("z", "<", -GATE), (-13.0, -35.5), (13.0, -23.2))},
    # Two run to the main door, whatever has happened there. If they have to turn round, one falls on the way out, beyond the
    # side door, and the other comes back to help.
    door={"at": (0, -10.4), "inside": ("z", ">", -9.8), "guide": (1.1, -7.6), "known": (-0.8, -8.0)},
    falls={"who": "Winder 1b", "helps": "Winder 1a", "beyond": ("x", ">", 13.2), "near": ("x", ">", 6)},
)
GROUND = {"min": at(-19.5, -1, -37), "max": at(34, 3.4, 19.5)}


# ----------------------------------------------------------------------------------------------------------- the rules

HAMMER = {"of": "name:Eye", "within": 3}
NOBODY_BELOW = [{"check": "touching", "of": "name:Below the porch", "to": whom, "negate": True} for whom in (ALL, PLAYER)]
YOU = {"check": "touching", "of": "name:Danger", "to": PLAYER}
UNLOCKED = {"check": "data", "of": "name:Story", "key": "lock", "value": "open"}
REFUSED = {"action": "play_sound", "target": PLAYER, "clip": "press", "pitch": 0.6}


def lock():
    """No charge goes off while anybody is in the mill or near its walls. It is asked twice: by counting every 10 ticks,
    and by the zone that knows who touches it now."""
    often = {"event": "every", "ticks": 10}
    return [
        rule("it is locked", often, keep("name:Story", lock="locked", you=""), when=[counted("near", 0, ">")]),
        rule("it is you", often, keep("name:Story", lock="locked", you="You are too near yourself."), when=[counted("near", 0), YOU]),
        *(rule(f"it is locked: {whom}", "tick", keep("name:Story", lock="locked"), when=[UNLOCKED, {"check": "touching", "of": "name:Danger", "to": whom}]) for whom in (ALL, PLAYER)),
        rule("it is open", often, keep("name:Story", lock="open", you=""), when=NOBODY_NEAR),
        rule("fire", pressed("fire"), [{"action": "set_data", "target": "tag:charge", "key": "lit", "value": True}, *keep("name:Story", said="The charges are lit")], when=NOBODY_NEAR),
        rule("not now", pressed("fire"), [REFUSED, *keep("name:Story", said="Not yet")], when=[counted("near", 0, ">")]),
        rule("not with you here", pressed("fire"), [REFUSED, *keep("name:Story", said="Not yet")], when=[counted("near", 0), YOU]),
        rule("burn", "tick", [add("fuse", -1)], each="tag:charge", when=[own("lit", True), *NOBODY_NEAR]),
        rule("bang", "tick", [{"action": "explode", "radius": 3, "power": 9000}, {"action": "despawn"}], each="tag:charge", when=[own("lit", True), own("fuse", 0, "<="), *NOBODY_NEAR]),
    ]


def playing():
    walk = {"action": "drive", "speed": 3.2, "x_input": "side", "z_input": "ahead", "facing": "name:Eye"}
    return [
        rule("weight", "start", [{"action": "set_collapse", "on": True}]),
        rule("walk", "tick", [walk], each=PLAYER),
        rule("look around", "tick", [{"action": "turn", "target": "name:Eye", "input": "yaw", "speed": 120},
                                     {"action": "turn", "target": "name:Eye", "input": "pitch", "axis": "pitch", "speed": 120, "lowest": -80, "highest": 80}]),
        rule("swing", pressed("strike"), [{"action": "play_clip", "target": "name:Arm", "clip": "swing"}], cooldown_ticks=20),
        rule("strike the wall", pressed("strike"), [{"action": "explode", "radius": 0.8, "power": 1500, "aimed": True}, {"action": "raise", "topic": "struck"}],
             aim={**HAMMER, "to": "name:Mill"}, cooldown_ticks=20),
        *(rule(f"strike: {tag}", pressed("strike"), [{"action": "impulse", "target": "other", "impulse": at(0, 0, -force), "aimed": True}, {"action": "raise", "topic": "struck"}],
               aim={**HAMMER, "to": f"tag:{tag}"}, cooldown_ticks=20) for tag, force in (("rack", 640), ("crate", 60), ("voxel_piece", 400))),
        # The jolt goes through the walls into the ceiling: the nearer a lamp hangs, the further it swings.
        *(rule(f"the lamps swing, {way}", topic("struck"), [{"action": "impulse", "impulse": push}], each="tag:lamp", when=[{"check": "near", "of": "self", "to": PLAYER, "within": near}])
          for way, near, push in (("near", 8, at(0.9, 0, 0.5)), ("far", 20, at(0.5, 0, -0.35)))),
        # The posts of the porch break, but not while anybody is below it.
        rule("rubble", pressed("rubble"), [{"action": "explode", "radius": 0.6, "power": 1200, "pieces": True, "at": at(x, y, z)} for x, z in POSTS for y in (0.6, 1.6, 2.6)] + door_blocked(),
             when=NOBODY_BELOW, once=True),
        rule("no rubble", pressed("rubble"), keep("name:Story", said="Somebody is below the porch"), when=[{**one, "negate": False} for one in NOBODY_BELOW[:1]]),
    ]


PLAYER_AT = (-8.3, 0.9, -1.4)
CAST = [
    thing("Player", PLAYER_AT, tag="player", collider={"shape": {"Capsule": {"radius": 0.3, "half_height": 0.55}}},
          rigid_body={"mass": 80, "fixed_rotation": True, "friction": 0, "step_height": 0.3}),
    thing("Eye", (0, 0.72, 0), parent="Player", rotation=turned(90), camera={"fov_deg": 65, "active": True}),
    thing("Arm", (0.42, -0.62, -0.75), parent="Eye"),
    block("Handle", (0, 0.2, 0), (0.026, 0.56, 0.026), parent="Arm", tag="hammer", color=PALE, cast_shadows=False),
    block("Head", (0, 0.48, 0), (0.06, 0.07, 0.16), parent="Arm", tag="hammer", color=IRON, cast_shadows=False),
    thing("Story", data={"lock": "locked", "you": "", "said": ""}),
    thing("Below the porch", (0, 1.6, -11.1), collider={"shape": {"Box": {"half_extents": at(2.6, 1.5, 1.6)}}, "is_trigger": True}),
]
INTERFACE = [
    element("Board", kind="panel", x=24, y=24, arrange="column", gap=4, background="panel", padding=16, radius=12),
    element("Inside", "Board", kind="text", size=34, bold=True, text="People in the mill: {Shift.inside}"),
    element("Lock", "Board", kind="text", size=26, color="muted", text="Charges {Story.lock}. People near: {Shift.near}. {Story.you} {Story.said}"),
    element("Keys", kind="text", size=26, anchor="bottom", y=-24, background="panel", padding=12, radius=12,
            text="W A S D walk · mouse looks and strikes · H horn · R the porch falls · F fire · C all clear"),
]
MOUSE = 0.07
CONTROLS = [
    ("side", "d", 1), ("side", "a", -1), ("side", "pad_left_x", 1), ("ahead", "s", 1), ("ahead", "w", -1), ("ahead", "pad_left_y", -1),
    ("yaw", "mouse_x", MOUSE), ("yaw", "right", 0.7), ("yaw", "left", -0.7), ("yaw", "pad_right_x", 1),
    ("pitch", "mouse_y", -MOUSE), ("pitch", "up", 0.5), ("pitch", "down", -0.5), ("pitch", "pad_right_y", 0.7),
    ("strike", "mouse_left", 1), ("strike", "e", 1), ("strike", "pad_right_trigger", 1),
    ("horn", "h", 1), ("horn", "pad_y", 1), ("rubble", "r", 1), ("fire", "f", 1), ("clear", "c", 1),
]


def main(binary):
    engine = Engine(binary, "--project", HERE)
    call = engine.call
    for material in mill.MATERIALS:
        call("voxel.set_material", **material)
    SHIFT.prepare(call, HERE, sounds=("horn", "door", "press"))
    call("material.set", name="lamp glass", color={"r": 1, "g": 0.86, "b": 0.62}, glow={"r": 6, "g": 4.4, "b": 2.6})
    call("material.set", name="lamp glass dim", color={"r": 1, "g": 0.80, "b": 0.5}, glow={"r": 2, "g": 1.2, "b": 0.5})
    call("render.set_air", **AIR)
    call("render.set_post_fx", config=PICTURE)

    whole = {building["name"]: building for building in mill.BUILDINGS}
    engine.volume(**{**whole["Yard"], "recipe": yard()})
    made = engine.volume(**{**whole["Mill"], "recipe": hall()})
    for part in porch():
        engine.volume(**part)
    call("world.set_component", entity_id=engine.ids["Porch"], component="rigid_body", value={"friction": 0.7})
    SHIFT.stand_racks(engine)
    fields = [{**field, "data": {**field.get("data", {}), "sound_material": "soil"}} for field in mill.FIELDS]
    things = [SUN, *fields, *DOOR, *(part for n, (x, z) in enumerate(LAMPS, 1) for part in lamp(n, x, z)), *(part for name, place in SHIFT.horns.items() for part in horn(name, *place)), *CHARGES,
              *SHIFT.things(), *CAST, *SHIFT.ways(), *INTERFACE]
    for one in things:
        engine.spawn(one)
    for n in range(1, len(LAMPS) + 1):
        lamp_id = engine.ids[f"Lamp {n}"]
        call("world.set_joint", entity_id=lamp_id, body_a=lamp_id, kind="ball", anchor_a=at(0, CORD, 0))
    call("media.add_clip", clip=clip("side door opens", 1.6, (engine.ids["Side door"], "position.z", [(0, CLOSED), (0.3, CLOSED + 0.12), (1.55, OPEN), (1.6, OPEN)]), autoplay=False))
    call("media.add_clip", clip=clip("swing", 0.33, (engine.ids["Arm"], "rotation.pitch", [(0, 0), (0.1, -63), (0.33, 0)]), autoplay=False))
    SHIFT.finish(engine)
    call("ai.set_ground", **GROUND)
    call("sim.set_controls", controls=[{"input": name, "control": control, "value": value} for name, control, value in CONTROLS])
    rules = [*playing(), *SHIFT.rules(engine.ids), *lock()]
    for one in rules:
        call("logic.add_rule", rule=one)
    with open(GAME, "w") as file:
        json.dump(call("scene.save", name="millhands")["scene"], file, indent=1)
        file.write("\n")
    found = call("voxel.check", entity_id=engine.ids["Mill"])
    print(f"{len(SHIFT.crowd)} people, {len(things)} things, {len(rules)} rules, {made['voxels']:,} voxels, the most loaded joint {found['peak_percent']} %, stands: {found['stands']}")
    print(f"{os.path.getsize(GAME) / 1024:.0f} KB")
    engine.end()


if __name__ == "__main__":
    main(sys.argv[1])
