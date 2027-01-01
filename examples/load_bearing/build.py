#!/usr/bin/env python3
"""Builds load_bearing.game.json by calling the engine, the way an agent would. The mill is the one of examples/mill,
on posts of old timber and with a corner that stands by itself.

    examples/load_bearing/build.py build/cabal_cli
"""

import importlib.util
import json
import math
import os
import subprocess
import sys

sys.dont_write_bytecode = True  # Not beside the mill either.
HERE = os.path.dirname(os.path.abspath(__file__))
MILL_FOLDER = os.path.join(HERE, "..", "mill")
found = importlib.util.spec_from_file_location("mill_build", os.path.join(MILL_FOLDER, "build.py"))
mill = importlib.util.module_from_spec(found)
found.loader.exec_module(mill)
COLUMNS, at, box, element, joined = mill.COLUMNS, mill.at, mill.box, mill.element, mill.joined
sys.path.insert(0, HERE)
import look  # noqa: E402
import rescue  # noqa: E402
import sounds  # noqa: E402
import views  # noqa: E402

views.VIEWS.update(rescue.VIEWS)

GAME = os.path.join(HERE, "load_bearing.game.json")

# ---------------------------------------------------------------------------------------------- shot 1: it is built

# Half a metre of wall at a time. A wall of the mill runs along x with its outer face at z = 0, and three more are the
# same one turned.
COURSE = 0.5
AROUND = [(at(0, 0, 0), 0), (at(0, 0, "side"), 90), (at("side", 0, "side"), 180), (at("side", 0, 0), 270)]


SKIN = 0.1
EDGE = 0.6 - SKIN  # So far from the end of a wall its plaster begins, or it would show on the outside of the next one.


def around(module):
    return [{"do": "place", "module": module, "at": corner, "turn": turn} for corner, turn in AROUND]


def brick(low, size):
    return {"do": "fill", "material": "brick masonry", "box": box(low, size)}


def stone(low, size):
    return {"do": "paint", "material": "stone-faced brick", "box": box(low, size)}


def plastered(x, y, wide, high):
    """The inner 10 cm of a wall."""
    return {"do": "paint", "material": "plastered brick", "box": box((x, y, f"wall - {SKIN}"), (wide, high, SKIN))}


def carve(low, size):
    return {"do": "carve", "box": box(low, size)}


def old_timber(low, size):
    return {"do": "fill", "material": "old timber", "box": box(low, size)}


# More materials than in examples/mill. The posts are of timber with six tenths of its strength: a post in the middle
# carries half of what breaks it, one at the edge a twentieth, so the colours tell which one matters. Cast iron would
# carry all of it with one hundredth. Two are brick masonry, two gravel and one timber in everything but their looks.
# Steel is blue, which no load is: painted red, it looked about to break.
BRICK = {"density_kg_m3": 1800, "hardness": 150, "tension_kpa": 200, "compression_kpa": 3400, "shear_kpa": 200, "fragment_mm": 250}
GRAVEL = {"density_kg_m3": 1800, "hardness": 40, "ground": True}
MATERIALS = [{**material, "look": look.LOOKS[material["name"]]} for material in [
    *mill.MATERIALS,
    {"name": "plastered brick", **BRICK},
    {"name": "stone-faced brick", **BRICK},
    {"name": "cobbled gravel", **GRAVEL},
    {"name": "trodden gravel", **GRAVEL},
    {"name": "tarred timber", "density_kg_m3": 420, "hardness": 100, "tension_kpa": 14500, "compression_kpa": 21000, "shear_kpa": 4000,
     "bond_percent": 0, "fragment_mm": 100, "fragment_stretch": 10},
    {"name": "old timber", "density_kg_m3": 420, "hardness": 100, "tension_kpa": 8700, "compression_kpa": 12600, "shear_kpa": 2400,
     "bond_percent": 0, "fragment_mm": 100, "fragment_stretch": 10},
    {"name": "sacks of flour", "density_kg_m3": 700, "hardness": 20, "tension_kpa": 300, "compression_kpa": 3000, "shear_kpa": 300, "fragment_mm": 600},
]]

# The corner around the post A1 is a building of its own, as hoists and stairs often were: a joint of 20 cm runs through
# walls and floors. Below, carts drive in between three posts, and a loft full of flour stands on its roof. So it can
# fall while the mill stands, and stand while the mill falls. Without the joint, what is built together falls together.
CORNER, JOINT, POST, BEAM, ENTRY = 6.0, 0.2, 0.6, 0.9, 3.4  # The corner is a square of 6 m, its entry 3.4 m high.
CORNER_MODULES = {
    "joint": {"steps": [carve((f"side - {CORNER + JOINT}", 0, -0.1), (JOINT, "storey", CORNER + 0.2)),
                        carve((f"side - {CORNER + JOINT}", 0, CORNER), (CORNER + 0.2, "storey", JOINT))]},
    "entry": {"steps": [
        carve((f"side - {CORNER}", 0, 0), (CORNER, ENTRY, "wall")),
        carve(("side - wall", 0, 0), ("wall", ENTRY, CORNER)),
        *(old_timber((x, 0, z), (POST, ENTRY - BEAM, POST)) for x, z in ((f"side - {CORNER}", 0), (f"side - {POST}", 0), (f"side - {POST}", CORNER - POST))),
        {"do": "fill", "material": "timber", "box": box((f"side - {CORNER}", ENTRY - BEAM, 0), (CORNER, BEAM, "wall"))},
        {"do": "fill", "material": "timber", "box": box(("side - wall", ENTRY - BEAM, 0), ("wall", BEAM, CORNER))}]},
    # Its shell is of one material, because it has to land in one piece. With a frame painted on it, it fell apart into
    # frame, boards and sacks, and those took the whole mill along. It is narrow and stands right above A1. As a flat one
    # over the whole corner, it let the corner lean on the mill for longer, and that brought the mill down more often.
    "loft": {"steps": [
        {"do": "fill", "material": "tarred timber", "box": box((0, 0, 0), (3.8, 3.4, 3.8))},
        {"do": "fill", "material": "sacks of flour", "box": box((0.2, 0.2, 0.2), (3.4, 3.0, 3.4))}]},
}


def bottom_up():
    """The mill as a list of steps that a mason could follow: each storey from its first course to its planks, then the
    loft and the tower. The recipe of examples/mill fills a block and carves it out, which gives no building site. The
    hands of the clocks are left out, because here they move."""
    old = mill.MILL["modules"]
    window, tower = old["window"]["steps"], old["tower"]["steps"]
    first, last, pier = 1.2, 1.2, 4 - 1.6  # The windows of a wall: five, 1.6 m wide, one every 4 m.
    modules = {
        "floor": old["floor"],
        "column": {"steps": [old_timber((0, 0, 0), ("thick", "storey - planks - beam", "thick"))]},
        **CORNER_MODULES,
        "clock": {"steps": old["clock"]["steps"][:1]},
        # Half a metre of wall. The first of a storey carries a band of stone, the second the sills.
        **{name: {"steps": [brick((0, 0, 0), ("side", COURSE, "wall")), plastered(EDGE, 0, f"side - {2 * EDGE}", COURSE), stone((0, y, 0), ("side", high, EDGE))]}
           for name, y, high in (("first course", 0, 0.4), ("second course", COURSE - 0.1, 0.1))},
        # Long and short stones in turn, 40 cm high like the courses in their picture.
        "quoins": {"steps": [
            *(stone((x, 0.4, 0), (0.4, 3.6, EDGE)) for x in (0, "side - 0.4")),
            {"do": "repeat", "count": 5, "offset": at(0, 0.8, 0), "steps": [stone((x, 0.4, 0), (0.8, 0.4, EDGE)) for x in (0, "side - 0.8")]}]},
        # Beside the windows.
        "piers": {"steps": [
            brick((0, 0, 0), (first, 0.9, "wall")), plastered(EDGE, 0, round(first - EDGE, 1), 0.9),
            {"do": "repeat", "count": 4, "offset": at(4, 0, 0), "steps": [brick((first + 1.6, 0, 0), (pier, 0.9, "wall")), plastered(first + 1.6, 0, pier, 0.9)]},
            brick((f"side - {last}", 0, 0), (last, 0.9, "wall")), plastered(f"side - {last}", 0, round(last - EDGE, 1), 0.9)]},
        # Above them, with the round tops cut out below an arch of stone. It is painted as a whole ring, so what that covers
        # beside the window becomes brick again.
        "arches": {"steps": [
            brick((0, 0, 0), ("side", 1.2, "wall")), plastered(EDGE, 0, f"side - {2 * EDGE}", 1.2),
            {"do": "repeat", "count": 5, "offset": at(4, 0, 0), "steps": [
                {"do": "carve", "cylinder": {**window[1]["cylinder"], "from": at(first + 0.8, 0, -0.1), "to": at(first + 0.8, 0, 0.9)}},
                {"do": "paint", "material": "stone-faced brick", "cylinder": {"from": at(first + 0.8, 0, 0), "to": at(first + 0.8, 0, EDGE), "radius": 1.1}},
                *({"do": "paint", "material": "brick masonry", "box": box((x, -1.2, 0), (0.3, 1.2, EDGE))} for x in (round(first - 0.3, 1), first + 1.6))]}]},
        "columns": {"steps": [
            {"do": "repeat", "count": 4, "offset": at("bay", 0, 0), "steps": [
                {"do": "repeat", "count": 4, "offset": at(0, 0, "bay"), "steps": [
                    {"do": "place", "module": "column", "at": at("first", 0, "first")}]}]}]},
        "storey": {"steps": [
            *around("first course"),
            *({**step, "at": {**step["at"], "y": COURSE}} for step in around("second course")),
            {"do": "repeat", "count": 2, "offset": at(0, 0.9, 0), "steps": [
                {**step, "at": {**step["at"], "y": 1}} for step in around("piers")]},
            {"do": "place", "module": "columns"},
            *({**step, "at": {**step["at"], "y": 2.8}} for step in around("arches")),
            *around("quoins"),
            {"do": "place", "module": "floor", "at": at(0, "storey", 0)},
            {"do": "place", "module": "joint"}]},
        "tower": {**old["tower"], "steps": [
            *tower[:2],
            {"do": "repeat", "count": 14, "offset": at(0, COURSE, 0), "steps": [
                brick((0, 0, 0), ("w", COURSE, "w")),
                {"do": "carve", "box": box(("thick", 0, "thick"), ("w - 2 * thick", COURSE, "w - 2 * thick"))}]},
            *(stone((0, y, 0), ("w", high, "w")) for y, high in ((0, 0.4), (3.4, 0.2), (6.6, 0.4))),
            *tower[4:]]},
    }
    return {"params": mill.MILL["params"], "modules": modules, "steps": [
        {"do": "place", "module": "storey"},
        mill.MILL["steps"][-1],  # The door.
        {"do": "place", "module": "entry"},
        {"do": "repeat", "count": 3, "offset": at(0, "storey", 0), "steps": [
            {"do": "place", "module": "storey", "at": at(0, "storey", 0)}]},
        {"do": "place", "module": "loft", "at": at(14.1, "storeys * storey", 2.1)},
        mill.MILL["steps"][-2]]}  # The tower.


BUILD_TICKS = 1200

# Gravel with a brick wall around it, and 40 m of it in front of the door: the tower stands far behind the edge of the
# roof, so its clock shows only from there. No gate, because there is nothing outside.
YARD_SIZE = at(48, 3.2, 76)
YARD_AT = at(-24, -0.8, -52)
RUTS = [((x + side, z), (X + side, Z)) for side in (0, 1.7) for (x, z), (X, Z) in (
    ((36, 0.6), (35, 12)), ((35, 12), (33, 24)), ((33, 24), (30.4, 41)), ((35, 12), (28, 26)), ((28, 26), (18, 32)), ((18, 32), (9, 41)), ((9, 41), (7, 60)))]
YARD = {
    "params": {"wide": 48, "long": 76, "deep": 0.8, "rock": 0.3, "high": 2.4, "thick": 0.4},
    "steps": [
        {"do": "fill", "material": "gravel", "box": box((0, 0, 0), ("wide", "deep", "long"))},
        {"do": "fill", "material": "bedrock", "box": box((0, 0, 0), ("wide", "rock", "long"))},
        *({"do": "fill", "material": "brick masonry", "box": box(low, size)} for low, size in (
            ((0, "deep", 0), ("wide", "high", "thick")), ((0, "deep", "long - thick"), ("wide", "high", "thick")),
            ((0, "deep", 0), ("thick", "high", "long")), (("wide - thick", "deep", 0), ("thick", "high", "long")))),
        {"do": "paint", "material": "stone-faced brick", "box": box((0, "deep + high - 0.1", 0), ("wide", 0.1, "long"))},
        # Where carts go, from the lane to their entry and round to the door; and what is paved, up to the door and along
        # the mill.
        *({"do": "paint", "material": "trodden gravel", "capsule": {"from": at(x, "deep", z), "to": at(X, "deep", Z), "radius": 0.5}} for (x, z), (X, Z) in RUTS),
        *({"do": "paint", "material": "cobbled gravel", "box": box((x, "deep - 0.2", z), (wide, 0.2, long))} for x, z, wide, long in (
            (22.4, 0, 3.2, 40), (12.5, 39, 23, 3))),
    ],
}


def colour(red, green, blue):
    return {"r": red, "g": green, "b": blue, "a": 1}


DARK = colour(0.05, 0.05, 0.05)


def turned(degrees, axis="y"):
    half = math.radians(degrees) / 2
    return {"x": 0, "y": 0, "z": 0, "w": round(math.cos(half), 9), axis: round(math.sin(half), 9)}


def looking(yaw, pitch):
    """The rotation of an eye: first up, then round."""
    around, up = turned(yaw), turned(pitch, "x")
    return {"x": round(around["w"] * up["x"], 9), "y": round(around["y"] * up["w"], 9), "z": round(-around["y"] * up["x"], 9),
            "w": round(around["w"] * up["w"], 9)}


def shining(x, y, z):
    """The rotation of a light that shines that way. It shines along its own -y."""
    size = math.sqrt(x * x + y * y + z * z)
    x, y, z = x / size, y / size, z / size
    long = math.sqrt(z * z + x * x + (1 - y) ** 2)
    return {"x": round(-z / long, 9), "y": 0, "z": round(x / long, 9), "w": round((1 - y) / long, 9)}


def half(size):
    return at(*(side / 2 for side in size))


def block(name, position, size, tag=None, solid=None, mass=None, shown=True, parent=None, data=None, **mesh):
    """A box of `size` metres in a plain colour. `solid` gives it a collider, `mass` makes it fall."""
    parts = {"transform": {"position": at(*position)}, "mesh_renderer": {"mesh_asset": "box", "bounds_half_extents": half(size), "visible": shown, **mesh}}
    if solid or mass:
        parts["collider"] = {"shape": {"Box": {"half_extents": half(size)}}}
    if mass:
        parts["rigid_body"] = {"mass": mass, "friction": 0.6}
    more = {"tag": tag, "parent": parent, "data": data}
    return {"name": name, "components": parts, **{key: value for key, value in more.items() if value}}


# Low in the west: it lights the two sides that one sees first, and shines far into the ground floor. look.AIR says where
# it stands and gives it its light.
SUN = {"name": "Sun", "components": {"transform": {"rotation": shining(0.9, -0.2, 0.3)}, "light": {"kind": "directional"}}}

# Keeps people off the site until the mill stands.
FENCE = [block(f"Fence {side}", (x, 0.5, z), size, tag="fence", solid=True, mesh_asset="fence" if x == 0 else "fence_across")
         for side, x, z, size in (("south", 0, -11.5, (23, 0.9, 0.1)), ("north", 0, 11.5, (23, 0.9, 0.1)),
                                  ("west", -11.5, 0, (0.1, 0.9, 23)), ("east", 11.5, 0, (0.1, 0.9, 23)))]

SECOND = 1_000_000_000


def clip(name, seconds, *tracks, **more):
    """`tracks` are (entity, property, [(second, value)…])."""
    return {"name": name, "duration_ns": round(seconds * SECOND), **more, "tracks": [
        {"target_entity": target, "property": prop,
         "keyframes": [{"time_ns": round(second * SECOND), "value": value} for second, value in keys]}
        for target, prop, keys in tracks]}


def clocks():
    """A dial on each side of the tower with two hands: the long one goes round once a minute, the short one once an
    hour. They turn from the first tick on and appear with the tower, so they show the time of the scene. When the mill
    gives way, a dial comes off and falls."""
    middle, out = 4 * 4 + 7 - 2, (4.2 + 0.4) / 2 + 0.03
    things, clips = [], []
    for side, (x, z, turn) in {"south": (0, -out, 0), "north": (0, out, 180), "west": (-out, 0, 90), "east": (out, 0, -90)}.items():
        dial = block(f"Clock {side}", (x, middle, z), (3, 3, 0.04), tag="clock", solid=True, shown=False, mesh_asset="clock_face", material_slug="dial")
        dial["components"]["transform"]["rotation"] = turned(turn)
        dial["components"]["rigid_body"] = {"is_kinematic": True}
        things.append(dial)
        for hand, seconds, size in (("minute", 3600, (0.2, 0.8, 0.05)), ("second", 60, (0.12, 1.25, 0.05))):
            axis = f"Axis {side} {hand}"
            things.append({"name": axis, "parent": f"Clock {side}"})
            things.append(block(f"Hand {side} {hand}", (0, size[1] / 2 - 0.1, -0.08 if hand == "second" else -0.04), size, tag="hand",
                                parent=axis, shown=False, color=DARK, cast_shadows=False))
            # Seen from outside, along +z, a clock turns the other way than angles do.
            clips.append((f"clock {side} {hand}", seconds, (axis, "rotation.roll", [(0, 0), (seconds, 360)]), {"looping": True}))
    return things, clips


# ------------------------------------------------------------------------------------------- shots 2 and 3: the inside

sys.path.insert(0, os.path.join(HERE, "..", "millhands"))  # The people of the mill, see their README.
import people  # noqa: E402

# Iron plates in front of the windows of the ground floor. `loose` says how far each of them is on its way down.
IN_FRONT = 10 + 0.05 + 0.006  # As near to the wall as they can hang without touching it, or daylight gets in behind them.
SHUTTERS = []
for n in range(5):
    along = -10 + 1.2 + 0.8 + 4 * n
    for side, x, z, size in (("south", along, -IN_FRONT, (1.9, 2.8, 0.1)), ("north", -along, IN_FRONT, (1.9, 2.8, 0.1)),
                             ("west", -IN_FRONT, along, (0.1, 2.8, 1.9)), ("east", IN_FRONT, -along, (0.1, 2.8, 1.9))):
        if (side, n) != ("south", 2) and (side not in ("south", "east") or n < 3):  # The door, and the entry for carts.
            SHUTTERS.append(block(f"Shutter {side} {n + 1}", (x, 2.35, z), size, tag=f"shutter {side}", solid=True, shown=False,
                                  mesh_asset="shutter" if x > -10.05 and x < 10.05 else "shutter_across", material_slug="painted iron", data={"loose": False, "falls": False}))
# The entry has gates of the same iron. They open when the horn sounds: a second way out.
for n, along in enumerate((4.8, 8.3), 1):
    for side, x, z, size in (("south", along, -IN_FRONT, (3.45, 3.6, 0.1)), ("east", IN_FRONT, -along, (0.1, 3.6, 3.45))):
        SHUTTERS.append(block(f"Gate {side} {n}", (x, 1.9, z), size, tag=f"gate {side}", solid=True, shown=False,
                              mesh_asset="gate" if side == "south" else "gate_across", material_slug="painted iron", data={"loose": False, "falls": False}))
PUSHES = {"south": at(0, 0, -20), "north": at(0, 0, 20), "west": at(-20, 0, 0), "east": at(20, 0, 0)}
IRON = {**{f"shutter {side}": push for side, push in PUSHES.items()}, **{f"gate {side}": PUSHES[side] for side in ("south", "east")}}

DOOR = block("Door", (2.7, 1.55, -9.3), (2.6, 3.1, 0.12), tag="door", solid=True, mesh_asset="door")
DOOR["components"]["rigid_body"] = {"is_kinematic": True}
DOOR["data"] = {"shut": False}

# Everything that lies about in the mill waits under the yard until the walls hide it. It stands there as it will
# stand above, so it comes up asleep.
CELLAR = 60
CELLAR_FLOOR = {"name": "Cellar", "components": {"transform": {"position": at(0, -CELLAR - 0.5, 0)},
                                                 "collider": {"shape": {"Box": {"half_extents": at(12, 0.5, 12)}}}}}

RACK_SIZE = at(2.4, 2.2, 0.4)
RACK = {"params": {"wide": 2.4, "high": 2.2, "deep": 0.4, "post": 0.1}, "steps": [
    *({"do": "fill", "material": "timber", "box": box((x, 0, z), ("post", "high", "post"))}
      for x in (0, "wide - post") for z in (0, "deep - post")),
    {"do": "repeat", "count": 4, "offset": at(0, 0.6, 0), "steps": [
        {"do": "fill", "material": "timber", "box": box((0, 0.2, 0), ("wide", "post", "deep"))}]}]}
# In a row: slim and near enough to each other that one takes the next with it.
RACKS = [(3.9, z) for z in (-3.4, -1.9, -0.4, 1.1, 2.6)]
WORKED_AT = [0, 1, 3, 4]  # People work at these. What stands on their two lower shelves is what they carry.
CRATE = 0.35


def crate(n, x, y, z):
    shade = 0.8 + 0.2 * (n * 7 % 5) / 4
    out = block(f"Crate {n}", (round(x, 3), round(y - CELLAR + CRATE / 2, 3), round(z, 3)), (CRATE,) * 3, tag="crate", mass=10,
                material_slug="crate boards", color=colour(*(round(part * shade, 3) for part in (1, 0.96, 0.9))))
    out["components"]["collider"]["group"] = people.LOOSE
    return out


def crates():
    places = [(x + (column - 2) * 0.46, 0.3 + 0.6 * shelf, z) for n, (x, z) in enumerate(RACKS) for shelf in range(2 if n in WORKED_AT else 0, 4) for column in range(5)]
    # A heap: six wide, then five, down to one, and three deep.
    places += [(-4.2 + (column - (5 - row) / 2) * 0.37, row * CRATE, 4 + deep * 0.37)
               for row in range(6) for deep in range(3) for column in range(6 - row)]
    return [crate(n + 1, *place) for n, place in enumerate(places)]


# Forty people work here. They wait in the yard until the mill stands, and their things in the cellar, like everything else.
SHIFT = people.Shift(
    seed=1871, waiting=True, clear_on=people.topic("to work"), horn_on=people.topic("the horn lever is down"), cellar=CELLAR,
    with_horn=[{"action": "raise", "topic": "gates"}, {"action": "raise", "topic": "everybody out"}],
    carts=[(-5.2, -8.2), (-4.6, 1.6)], racks=[RACKS[n] for n in WORKED_AT], racks_stand=True, begin=lambda n, rng: (0, n),
    racks_tip=("tick", [{"check": "speed", "of": "tag:rack", "op": ">", "value": 0.3}, {"check": "position", "of": "tag:rack top", "axis": "y", "op": "<", "value": 2.19}]),
    levers=[-7.4, -4.4, -1.5, 1.5, 4.4, 7.4], lever_z=7.45, shaft=(3.15, 8.95, 18.6), press_volume=1.5,
    talks=[(-7.7, 1.2), (0.2, -0.6), (-8.0, -1.8), (7.6, 4.4), (-0.4, -4.6)],
    sweeps=[[(-8.4, 0.4), (-8.8, -1.6), (-8.6, 2.8)], [(-0.6, -8.0), (-0.4, -5.2), (0.6, -3.0)], [(7.2, -7.9), (6.6, -5.6), (8.2, -4.4)],
            [(1.0, 2.2), (0.6, 0.6), (1.4, -1.6)], [(-8.2, 5.4), (-6.6, 6.1), (-8.0, 3.4)], [(7.2, 1.2), (6.6, -1.0), (7.4, -2.8)]],
    # The lever is on the other side of the door. The foreman pulls it if the player has gone out without.
    foreman={"at": (1.9, -8.6), "ahead": (-0.35, 0.94), "look": (0, -2)}, horns={"hall": (0.0, 3.8, -4.4)}, heard_from=(0, 5, -10.5),
    lever={"at": (-1.9, -8.45), "ahead": (0, -1), "late": ("tick", [
        {"check": "data", "of": "name:Story", "key": "state", "op": "==", "value": "out"}, {"check": "position", "of": "name:Player", "axis": "z", "op": "<", "value": -10.5}])},
    outside=[(-3.8, -21), (0, -22), (3.8, -21), (8.5, -21)], gates={"south": (("z", "<", -15), (-14, -28), (14, -18))},
    zone_group=4)


LINK = 0.22
LINKS = 5
LAMPS = [(x, z) for x in (-4.2, 0, 4.2) for z in (-4.2, 0, 4.2)]
# They go on row by row, from the door to the back, and each takes a moment to get bright: an eye that is used to the dark
# can follow.
ROWS = sorted({z for _, z in LAMPS})
BRIGHT, ROW_TICKS, WARM_TICKS = 1.0, 30, 40
# The racks hit the floor, and the building shakes: what each row of lamps gets of it, in N·s.
JOLTS = [(2, 0, -3), (-3, 0, 1), (1, 0, 3)]


def lamps():
    """Lamps on chains: links joined by balls, on a hook that holds still while the ceiling does."""
    things, joints = [], []
    for n, (x, z) in enumerate(LAMPS, 1):
        top = 3.75 - CELLAR
        hook = f"Hook {n}"
        things.append({"name": hook, "tag": "hook", "position": at(x, top, z), "components": {
            "rigid_body": {"is_kinematic": True}, "collider": {"shape": {"Sphere": {"radius": 0.04}}, "mask": 0}}})
        above, end = hook, 0
        for k in range(LINKS):
            link = f"Link {n}.{k + 1}"
            things.append({"name": link, "tag": "link", "components": {
                "transform": {"position": at(x, round(top - LINK * (k + 0.5), 3), z)},
                "collider": {"shape": {"Capsule": {"radius": 0.03, "half_height": 0.07}}},
                "rigid_body": {"mass": 1.5, "angular_damping": 0.5},
                "mesh_renderer": {"mesh_asset": "cylinder", "bounds_half_extents": at(0.025, LINK / 2, 0.025), "color": DARK}}})
            joints.append((above, link, at(0, end, 0), at(0, LINK / 2, 0)))
            above, end = link, -LINK / 2
        lamp = block(f"Lamp {n}", (x, round(top - LINK * LINKS - 0.12, 3), z), (0.4, 0.24, 0.4), tag="lamp", mass=4, data={"row": ROWS.index(z)},
                     mesh_asset="lamp", cast_shadows=False)  # A lamp that casts shadows shades itself.
        lamp["components"]["rigid_body"]["angular_damping"] = 0.5
        lamp["components"]["light"] = {"kind": "point", "color": colour(1, 0.86, 0.66), "intensity": 0, "range": 8}
        things.append(lamp)
        joints.append((above, lamp["name"], at(0, end, 0), at(0, 0.12, 0)))
    return things, joints


# ------------------------------------------------------------------------------------------------- shots 4 to 7: loads

# A1 is at the front left for somebody who looks at the door: the letters go to the right, the numbers to the back.
PLACES = {f"{letter}{number + 1}": (x, z) for letter, x in zip("ABCD", reversed(COLUMNS)) for number, z in enumerate(COLUMNS)}
FUSE = 60
BANG = {"action": "explode", "radius": 2, "power": 9000}
CHARGES = [block(f"Charge {place}", (x, 1.5, z), (0.62, 0.4, 0.62), tag="charge", shown=False, mesh_asset="charge",
                 data={"lit": False, "fuse": FUSE, "after": 0, "kept": False, "newest": False, "waits": False})
           for place, (x, z) in PLACES.items()]


GAUGE = {"shown": False, "cast_shadows": False, "material_slug": "load glass"}
POST_SIZE = (0.5, 3.16, 0.5)


def centre_sleeves(size):
    """Only the glass changes. Keep the load sensors centred on the timber."""
    return [put(f"name:Gauge 0{place}", "mesh_renderer", bounds_half_extents=half(size)) for place in ("B2", "B3", "C2", "C3")]


def gauges():
    """What shows the loads in colour: a sleeve around each column, and a plate on each part of a wall between two
    windows."""
    out = []
    for storey in range(4):
        y = 4 * storey
        out += [block(f"Gauge {storey}{place}", (x, y + 1.6, z), POST_SIZE, tag="post gauge", **GAUGE)
                for place, (x, z) in PLACES.items()]
        for n, (middle, width) in enumerate([(-9.4, 1.2), (-6, 2.4), (-2, 2.4), (2, 2.4), (6, 2.4), (9.4, 1.2)]):
            if storey == 0 and n in (2, 3):  # Beside the door.
                south = middle * 1.1, 2.0
            else:
                south = middle, width
            for side, x, z, size in (("south", south[0], -10.03, (south[1], 2.6, 0.06)), ("north", middle, 10.03, (width, 2.6, 0.06)),
                                     ("west", -10.03, middle, (0.06, 2.6, width)), ("east", 10.03, middle, (0.06, 2.6, width))):
                if storey == 0 and (side == "south" and n > 3 or side == "east" and n < 2):
                    continue  # Here the entry is.
                out.append(block(f"Gauge {storey}{side}{n}", (round(x, 2), y + 2.3, z), size, tag="gauge", **GAUGE))
    out += [block(f"Gauge entry {n}", (x, 1.25, z), (0.7, 2.44, 0.7), tag="post gauge", **GAUGE)
            for n, (x, z) in enumerate(((4.3, -9.7), (9.7, -9.7), (9.7, -4.3)), 1)]
    return out


# From which load on, in percent of what breaks it, a part has this colour.
LOADS = [(0.5, "#2e9e5b", colour(0.03, 0.34, 0.1)), (10, "#c9c23c", colour(0.58, 0.54, 0.05)),
         (20, "#e0812b", colour(0.75, 0.22, 0.02)), (40, "#d92f26", colour(0.7, 0.03, 0.02))]
# A load is measured at the joints whose middle lies so near. Around a post the ball is small, because steel may stand
# beside it.
GAUGES = {"gauge": 0.9, "post gauge": 0.24}


# The same on the board. The letters have a contrast of at least 4.5 to 1 there.
ON_THE_BOARD = [(low, code, letters) for (low, _, _), (code, letters) in zip(LOADS, (("#1f7a45", "#ffffff"), ("#c9c23c", "#10151f"), ("#e0812b", "#10151f"), ("#c92a22", "#ffffff")))]


def carries(gauge, n):
    """Checks that a gauge has the colour `n`. The first one begins at nothing on the board, where every post is shown."""
    return [{"check": "board", "of": gauge, "key": "load", "op": ">=", "value": LOADS[n][0] if n or gauge == "self" else 0},
            *({"check": "board", "of": gauge, "key": "load", "op": "<", "value": high[0]} for high in LOADS[n + 1:n + 2])]


def beam(place):
    """Steel in front of a post, from the ground to the roof, in pieces of 2 m: two flanges of 60 cm and a web."""
    x, z = PLACES[place][0] + 10 - 0.3, PLACES[place][1] + 10 - 0.8
    return [[{"do": "fill", "material": "steel", "box": box((round(x + dx, 2), y, round(z + dz, 2)), size)}
             for dx, dz, size in ((0, 0, (0.6, 2, 0.1)), (0.2, 0.1, (0.2, 2, 0.4)), (0, 0.5, (0.6, 2, 0.1)))] for y in range(0, 16, 2)]


def collars(places):
    """Bands around the steel that show what it carries, and leave the steel itself visible."""
    return [block(f"Steel {place}" + (f" {storey}" if storey else ""), (x, 4 * storey + 1.6, z - 0.5), (0.7, 0.5, 0.7), tag="post gauge", shown=False, cast_shadows=False)
            for place in places for x, z in [PLACES[place]] for storey in range(4)]

# --------------------------------------------------------------------------------------------------- who plays, and how

START = (-9, 0.92, -45)
PLAYER = {"name": "Player", "tag": "player", "position": at(*START), "components": {
    "collider": {"shape": {"Capsule": {"radius": 0.35, "half_height": 0.55}}},
    "rigid_body": {"mass": 80, "fixed_rotation": True, "friction": 0}}}
FAR, NEAR = 44, 65  # The mill fills the picture while it is being built. Whoever walks has a wider view.
EYE = {"name": "Eye", "parent": "Player", "components": {
    "transform": {"position": at(0, 0.7, 0), "rotation": looking(191, 10)}, "camera": {"fov_deg": FAR, "active": True}}, "data": {"wide": False}}
# See views.py. It is spawned last, and `returns` in the story says whether the eyes come back when its view is over.
CRANE = {"name": "Crane", "data": {"crane": True}, "components": {"transform": {"position": at(0, 20, -40)}, "camera": {"fov_deg": views.WIDE, "active": False}}}
HAMMER = [
    {"name": "Arm", "parent": "Eye", "components": {"transform": {"position": at(0.42, -0.62, -0.75)}}},
    block("Handle", (0, 0.2, 0), (0.026, 0.56, 0.026), tag="hammer", parent="Arm", shown=False, mesh_asset="hammer_handle", cast_shadows=False),
    block("Head", (0, 0.45, 0), (0.06, 0.07, 0.16), tag="hammer", parent="Arm", shown=False, mesh_asset="hammer_head", cast_shadows=False),
    # Faint and from the side, so that the wall shows its plaster and bricks to an eye that has got used to the dark.
    {"name": "Head lamp", "parent": "Eye", "components": {"transform": {"position": at(-0.9, 0.5, 0.2)},
     "light": {"kind": "point", "color": colour(0.75, 0.85, 1), "intensity": 0, "range": 9}}},
]

MOUSE = 0.07
CONTROLS = [
    ("side", "d", 1), ("side", "a", -1), ("side", "pad_left_x", 1), ("ahead", "s", 1), ("ahead", "w", -1), ("ahead", "pad_left_y", -1),
    ("yaw", "mouse_x", MOUSE), ("yaw", "right", 0.7), ("yaw", "left", -0.7), ("yaw", "pad_right_x", 1),
    ("pitch", "mouse_y", -MOUSE), ("pitch", "up", 0.5), ("pitch", "down", -0.5), ("pitch", "pad_right_y", 0.7),
    ("strike", "mouse_left", 1), ("strike", "e", 1), ("strike", "pad_right_trigger", 1),
    ("loads", "l", 1), ("loads", "pad_left_shoulder", 1),
    ("board", "tab", 1), ("board", "pad_y", 1),
    ("back", "r", 1), ("back", "pad_x", 1),
    *rescue.CONTROLS,
]

# ------------------------------------------------------------------------------------------------------------ the story

WALK = "W A S D walk, the mouse or the arrow keys look around"
STRIKE = "Click or E strikes where you look"
LIGHT = 500  # So many voxels less let light in: about three blows.
STAGES = {
    "menu": ("", "", ""),
    "build": ("1  It is built", "Watch the mill rise.", WALK),
    "enter": ("2  First light", "Go in through the door.", WALK),
    "dark": ("2  First light", "Break through the wall on your right until light falls in.", STRIKE + ". Strike beside a hole to widen it"),
    "racks": ("3  Weight", "Topple the racks: strike one near its top.", STRIKE),
    "out": ("3  Weight", "Pull the lever beside the door: the horn calls everybody out.", STRIKE),
    "loads": ("4  Load-bearing", "Hold L: the colours show what each part carries.", "Green carries little. Red is nearly halfway to breaking"),
    "fire": ("4  Load-bearing", "Bring the mill down, one charge at a time.", "Tab opens the board of the sixteen posts. Which ones were red?"),
    "falling": ("4  Load-bearing", "It gives way.", ""),
    "fallen": ("5  Back", "Press R: back to before the last charge.", "The game then plays the same input again by itself"),
    "again": ("5  Back", "Replay: the same moment, the same input.", "The game plays what you did. Lines show where everything was the first time"),
    "same": ("6  Another way", "Press R: the same moment once more, for another post.", ""),
    "other": ("6  Another way", "Choose another post.", "The last one keeps its charge this time. Tab opens the board"),
    "more": ("6  Another way", "Bring the mill down from here.", "If it still stands, Tab opens the board again"),
    "toppling": ("6  Another way", "It gives way, another way.", "Lines show the collapse before"),
    "ruin": ("7  It holds", "Press R: back to the whole mill, and steel goes into it.", ""),
    "steel": ("7  It holds", "Blue steel goes in beside each post that was orange or red.", ""),
    "ready": ("7  It holds", "Press R: every charge you set off goes off again.", "Hold L to see the loads. The cart entry is open"),
    "attack": ("7  It holds", "Your charges, one after another.", "Where a post is gone, the steel carries what it carried"),
    "end": ("", "", ""),
    **rescue.STAGES,
}
STORY = {"name": "Story", "data": {
    "state": "menu", "shot": "", "goal": "", "hint": "", "charges": 0, "last": "-", "pause": 0, "rest": 0, "quiet": 0, "dusk": 0, "lamps": 0, "push": 0,
    "open": "no", "steel": "no", "view": "", "returns": False, "due": "", "sink": 0, "down": False, "corner": "-", "swing": 0,
    "first": "-", "second": "-", "third": "-", "first_post": "-", "first_did": "", "third_post": "another post", "third_did": "?", "verdict": "", "title": "", "text": ""}}


def set_data(key, value, target="name:Story"):
    return {"action": "set_data", "target": target, "key": key, "value": value}


def add_data(key, amount, target="name:Story"):
    return {"action": "add_data", "target": target, "key": key, "amount": amount}


def go(state):
    shot, goal, hint = STAGES[state]
    return [set_data("state", state), set_data("shot", shot), set_data("goal", goal), set_data("hint", hint), {"action": "raise", "topic": state}]


def data(key, op, value, of="name:Story", **more):
    return {"check": "data", "of": of, "key": key, "op": op, "value": value, **more}


def state(name):
    return data("state", "==", name)


def of_self(key, value):
    return data(key, "==", value, of="self")


def show(name, shown):
    return {"action": "set_component", "target": f"name:{name}", "component": "ui", "value": {"show": shown}}


def put(target, component, **value):
    return {"action": "set_component", "target": target, "component": component, "value": value}


def view(name, beside=None):
    """Shows a view of the crane, from its beginning."""
    wide, returns, _ = views.VIEWS[name]
    return [*([{"action": "teleport", "target": "name:Crane", "to": beside, "at": at(*views.BESIDE)}] if beside else []),
            put("name:Eye", "camera", active=False), put("name:Crane", "camera", active=True, fov_deg=wide),
            {"action": "play_clip", "target": "name:Crane", "clip": f"view: {name}"},
            set_data("view", name), set_data("returns", returns), show("Sight", False), show("Own eyes", name != "replay")]


def own_eyes():
    return [put("name:Crane", "camera", active=False), put("name:Eye", "camera", active=True), {"action": "stop_clip", "target": "name:Crane"},
            set_data("view", ""), show("Own eyes", False), {"action": "raise", "topic": "own eyes"}]


# Whoever walks isn't taken away from what they see.
STILL = [{"check": "input", "name": name, "op": "==", "value": 0} for name in ("side", "ahead")]


def rule(name, on, actions, when=(), **more):
    """`on` is the name of an event, or a complete trigger."""
    return {"id": name, "on": {"event": on} if isinstance(on, str) else on, "when": list(when), "actions": actions, **more}


def pressed(name):
    return {"event": "input_pressed", "name": name}


def topic(name):
    return {"event": "topic", "topic": name}


def button(name):
    return {"event": "ui_pressed", "a": f"name:{name}"}


BLOWS = {"rack": 620, "voxel_piece": 420, "crate": 60, "lamp": 14, "link": 8}  # Newton seconds.
GOODS = ["rack", "hook", "link", "lamp", *people.THEIRS]
STANDS, DOWN = joined(">", 20), joined("<", 6)
GIVES_WAY = joined("<", 20)


def corner(op, metres):
    """The same for the corner, which reaches 19 m with its loft."""
    x, z = PLACES["A1"]
    return {**joined(op, metres), "at": at(x, 0, z), "within": 2}


CORNER_STANDS, CORNER_OFF = corner(">", 14), corner("<", 8)
# Broken off, it can lean for ten seconds before it falls. So "fell" is said when no piece is left in this space.
CORNER_TOP = {"name": "Corner top", "components": {"transform": {"position": at(7, 12.5, -7)}, "collider": {"shape": {
    "Box": {"half_extents": at(2.4, 2, 2.4)}}, "is_trigger": True}}}
# What came down, as (key of Story, state in which it is said, what the corner did, what is said). The corner can follow
# seconds later, so this is looked at until the player goes back.
OUTCOMES = [(f"{key}_did", state, did, said) for key, states in (("first", ("falling", "fallen")), ("third", ("toppling", "ruin"))) for state in states
            for did, said in (("stands", "all but the corner fell"), ("loose", "all but the corner fell"), ("fell", "everything fell"), ("gone", "everything fell"))]


def steel_goes_in(key):
    """Builds the recipe that the mill has under `key`. As in shot 1 nothing gives way before all of it is there: a
    half-built beam draws load to it that it can't carry on yet."""
    return [*own_eyes(), {"action": "raise", "topic": "lamps"}, {"action": "raise", "topic": "shutters"}, {"action": "raise", "topic": "gates"}, {"action": "raise", "topic": "steel goes in"},
            {"action": "set_collapse", "on": False},
            {"action": "build", "target": "name:Mill", "key": key, "ticks": rescue.BUILD_TICKS, "topic": "steel is in"}]


def rules(voxels, ground_floor):
    """`voxels` is how many the finished mill has, `ground_floor` how many it has when the shutters can go in."""
    out = [
        *rescue.rules(sys.modules[__name__], steel_goes_in),
        *sounds.rules(sys.modules[__name__]),
        rule("remember the start", "start", [{"action": "keep_moment", "moment": "start"}]),
        # Walking and looking. The body never turns, only the eye does.
        rule("walk", "tick", [{"action": "drive", "speed": 4.5, "x_input": "side", "z_input": "ahead", "facing": "name:Eye"}], each="name:Player"),
        rule("look around", "tick", [{"action": "turn", "target": "name:Eye", "input": "yaw", "speed": 120},
                                     {"action": "turn", "target": "name:Eye", "input": "pitch", "axis": "pitch", "speed": 120, "lowest": -80, "highest": 80}]),
        rule("nobody is lost", "tick", [{"action": "teleport", "at": at(*START)}], each="name:Player",
             when=[{"check": "position", "axis": "y", "op": "<", "value": -3}]),
        # The views of the crane. In the replay the inputs are those of the first time.
        *(rule(f"own eyes: {name}", pressed(name), own_eyes(), when=[data("view", "!=", ""), data("state", "!=", "again")]) for name in ("side", "ahead")),
        rule("the view is over", topic("clip_finished"), own_eyes(), when=[of_self("crane", True), data("view", "!=", ""), data("returns", "==", True)]),
        rule("the dot again", topic("own eyes"), [show("Sight", True)], when=[data("open", "==", "no"), data("state", "!=", "end")]),
        # Shot 1. The button can be pressed twice before one tick.
        rule("see it rise", topic("build"), view("rise"), when=STILL),
        rule("begin", button("Start"), [*go("build"), show("Menu", False), show("Goal", True), show("Numbers", True), show("Sight", True),
                                        {"action": "build", "target": "name:Mill", "key": "mill", "ticks": BUILD_TICKS, "topic": "built"}],
             when=[state("menu")]),
        *(rule(f"iron in front: {tag}", "tick", [put("self", "mesh_renderer", visible=True)], each=f"tag:{tag}", once=True,
               when=[state("build"), {"check": "voxels", "of": "name:Mill", "op": ">=", "value": ground_floor}]) for tag in IRON),
        *(rule(f"bring in: {tag}", topic("built"), [{"action": "teleport", "to": "self", "at": at(0, CELLAR, 0)}], each=f"tag:{tag}") for tag in GOODS),
        *(rule(f"the clock starts: {tag}", topic("built"), [put("self", "mesh_renderer", visible=True)], each=f"tag:{tag}") for tag in ("hand", "clock")),
        rule("the fence goes", topic("built"), [{"action": "despawn"}], each="tag:fence"),
        rule("it is built", topic("built"), [*go("enter"), {"action": "set_collapse", "on": True}, {"action": "keep_moment", "moment": "built"}]),
        # They come in for the first time, and once more when the mill holds. In between they stay in the yard.
        rule("they come in", "tick", [{"action": "raise", "topic": "to work"}], when=[state("enter")], once=True),
        rule("they come back", topic("end"), [{"action": "raise", "topic": "to work"}], when=[data("title", "==", "It holds")]),
        # Shot 2.
        rule("a wider view", "tick", [set_data("wide", True, "self"), {"action": "play_clip", "target": "self", "clip": "wider"}], each="name:Eye",
             when=[of_self("wide", False), data("state", "!=", "menu"), data("state", "!=", "build"),
                   {"check": "near", "of": "name:Player", "at": at(*START), "within": 2, "negate": True}]),
        # The hammer is in the hand in the dark mill, and elsewhere only while it strikes.
        rule("a hammer", topic("dark"), [put("tag:hammer", "mesh_renderer", visible=True)]),
        rule("the hammer strikes", "tick", [add_data("swing", -1)], when=[data("swing", ">", 0)]),
        rule("the hammer goes away", "tick", [put("tag:hammer", "mesh_renderer", visible=False)],
             when=[data("swing", "==", 0), data("state", "!=", "dark"), data("state", "!=", "racks"), {"check": "input", "name": "strike", "op": "==", "value": 0}]),
        rule("inside", "tick", [*go("dark"), put("name:Head lamp", "light", intensity=0.05)],
             when=[state("enter"), {"check": "near", "of": "name:Player", "at": at(0, 0.9, 0), "within": 8}]),
        rule("swing", pressed("strike"), [{"action": "play_clip", "target": "name:Arm", "clip": "swing"}, put("tag:hammer", "mesh_renderer", visible=True), set_data("swing", 40)], when=[data("state", "!=", "menu")], cooldown_ticks=20),
        rule("strike the mill", pressed("strike"), [{"action": "explode", "radius": 0.6, "power": 1200, "aimed": True}, {"action": "raise", "topic": "struck"}],
             aim={"of": "name:Eye", "within": 3, "to": "name:Mill"}, cooldown_ticks=20, when=[data("state", "!=", "build")]),
        *(rule(f"strike: {tag}", pressed("strike"), [{"action": "impulse", "target": "other", "impulse": at(0, 0, -strength), "aimed": True}],
               aim={"of": "name:Eye", "within": 3, "to": f"tag:{tag}"}, cooldown_ticks=20)
          for tag, strength in BLOWS.items()),
        *(rule(f"{what} the horn lever", pressed("strike"), actions, aim={"of": "name:Eye", "within": 3, "to": "tag:horn lever"}, cooldown_ticks=20, when=when) for what, actions, when in (
            ("pull", [{"action": "raise", "topic": "pull the horn lever"}], [data("state", "!=", name) for name in ("enter", "dark", "racks")]),
            *((f"leave, {name}:", [set_data("hint", "That lever sounds the horn, and everybody goes out. Not yet")], [state(name)]) for name in ("enter", "dark", "racks")))),
        rule("everybody out", topic("everybody out"), [set_data("goal", "Go out too, as far from the mill as you can."), set_data("hint", WALK)], when=[state("out")]),
        *(rule(f"strike: {tag}", pressed("strike"), [{"action": "impulse", "target": "other", "impulse": at(0, 0, -200), "aimed": True}],
               aim={"of": "name:Eye", "within": 3, "to": f"tag:{tag}"}, cooldown_ticks=20, when=[data("loose", "==", True, of="other")]) for tag in IRON),
        *(rule(f"iron: {tag}", pressed("strike"), [set_data("hint", "The shutters are iron. Strike the bricks between them")],
               aim={"of": "name:Eye", "within": 3, "to": f"tag:{tag}"}, when=[state("dark")]) for tag in IRON),
        *(rule(f"the last one is in: {name}", "tick", [{"action": "play_clip", "target": "name:Door", "clip": "door shuts"},
                                                      sounds.play("door shuts", target="name:Door"), set_data("shut", True, "name:Door")],
               when=[state(name), data("shut", "==", False, of="name:Door"), data("inside", ">=", len(SHIFT.crowd), of="name:Shift")]) for name in ("dark", "racks")),
        rule("light falls in", "tick", [*go("racks"), set_data("dusk", 420), put("name:Head lamp", "light", intensity=0.02)],
             when=[state("dark"), {"check": "voxels", "of": "name:Mill", "op": "<=", "value": voxels - LIGHT}]),
        # Shot 3. For seven seconds there is only the light from the hole.
        rule("see the racks fall", "tick", [*view("racks"), put("tag:hammer", "mesh_renderer", visible=False)], once=True,
             when=[state("racks"), {"check": "position", "of": "tag:rack top", "axis": "y", "op": "<", "value": 2.1}, *STILL]),
        rule("dusk", "tick", [add_data("dusk", -1)], when=[data("dusk", ">", 0)]),
        rule("the end of dusk", "tick", [{"action": "raise", "topic": "lamps"}, put("name:Head lamp", "light", intensity=0)], when=[data("dusk", "==", 1)]),
        rule("the lamps go on", topic("lamps"), [set_data("lamps", len(ROWS) * ROW_TICKS)]),
        rule("row by row", "tick", [add_data("lamps", -1)], when=[data("lamps", ">", 0)]),
        # A rule with `each` looks for its things on every tick, so here and below a cheap one says when it is time.
        *(rule(f"time for row {row + 1}", "tick", [{"action": "raise", "topic": f"row {row + 1}"}],
               when=[data("lamps", "==", (len(ROWS) - row) * ROW_TICKS - 1)]) for row in range(len(ROWS))),
        *(rule(f"lamps of row {row + 1}", topic(f"row {row + 1}"), [put("self", "mesh_renderer", mesh_asset="lamp_lit"), {"action": "play_clip", "target": "self", "clip": "lamp"}],
               each="tag:lamp", when=[of_self("row", row)]) for row in range(len(ROWS))),
        rule("toppled", "tick", [*go("out"), {"action": "raise", "topic": "shutters"}], when=[state("racks"), {"check": "position", "of": "tag:rack top", "axis": "y", "op": "<", "value": 1.3}]),
        *(rule(f"lamps swing: row {row + 1}", topic("out"), [{"action": "impulse", "target": "self", "impulse": at(*jolt)}], each="tag:lamp",
               when=[of_self("row", row)]) for row, jolt in enumerate(JOLTS)),
        rule("the door opens", topic("out"), [{"action": "play_clip", "target": "name:Door", "clip": "door opens"},
                                               sounds.play("door opens", target="name:Door"), set_data("shut", False, "name:Door")],
             when=[data("shut", "==", True, of="name:Door")]),
        *(rule(f"the iron falls: {tag}", topic(f"{tag.split()[0]}s"),
               [put("self", "rigid_body", mass=40, friction=0.6), set_data("falls", True, "self")], each=f"tag:{tag}") for tag in IRON),
        # Two ticks later, because a body can only be pushed once physics has it.
        *(rule(f"soon a push: {what}", topic(what), [set_data("push", 2)]) for what in ("shutters", "gates")),
        rule("now a push", "tick", [{"action": "raise", "topic": "push"}], when=[data("push", "==", 1)]),
        rule("the push comes", "tick", [add_data("push", -1)], when=[data("push", ">", 0)]),
        *(rule(f"a push for each: {tag}", topic("push"), [{"action": "impulse", "target": "self", "impulse": push, "at": at(0, 1.2, 0)}, set_data("loose", True, "self")],
               each=f"tag:{tag}", when=[of_self("falls", True), of_self("loose", False)]) for tag, push in IRON.items()),
        rule("charges at the columns", topic("out"), [put("self", "mesh_renderer", visible=True)], each="tag:charge"),
        rule("outside", "tick", go("loads"), when=[state("out"), {"check": "near", "of": "name:Player", "at": at(0, 0.9, 0), "within": 30, "negate": True}]),
        # Shot 4: the loads.
        rule("measure at once", pressed("loads"), [{"action": "raise", "topic": "measure"}, show("Loads", True)], when=[data("state", "!=", "menu"), data("state", "!=", "build")]),
        rule("measure", {"event": "every", "ticks": 30}, [{"action": "raise", "topic": "measure"}],
             when=[{"check": "input", "name": "loads", "op": ">", "value": 0}, data("state", "!=", "menu"), data("state", "!=", "build")]),
        rule("see the loads", pressed("loads"), view("loads"), when=[state("loads"), *STILL]),
        # A short look while the board is locked already leads to "fire". Let the player look again
        # until the first charge, without changing the stage, opening the board or interrupting a walk.
        rule("see the loads again", pressed("loads"), view("loads"),
             when=[state("fire"), data("charges", "==", 0), data("open", "==", "no"), *STILL]),
        # Fit the glass over the straps and the cart shaft at C3. Leave 10 cm at the foot
        # of the posts so the broom on the floor at B3 doesn't cut into the colour.
        rule("glass over the charges", pressed("loads"), centre_sleeves((0.62, 3.0, 1.1)), when=[data("view", "==", "loads")]),
        rule("seen enough", {"event": "input_released", "name": "loads"}, own_eyes(), when=[data("view", "==", "loads")]),
        # Whoever asks for it, the loads are measured once in a tick: it takes some milliseconds each time.
        rule("sense the loads", topic("measure"), [*({"action": "sense_load", "target": f"tag:{tag}", "to": "name:Mill", "within": within} for tag, within in GAUGES.items()),
                                                   {"action": "raise", "topic": "measured"}], cooldown_ticks=1),
        *(rule(f"colour {n} of each {tag}", topic("measured"), [put("self", "mesh_renderer", visible=True, color=shade)], each=f"tag:{tag}",
               when=carries("self", n)) for n, (_, _, shade) in enumerate(LOADS) for tag in GAUGES),
        *(rule(f"carries nothing: {tag}", topic("measured"), [put("self", "mesh_renderer", visible=False)], each=f"tag:{tag}",
               when=[{"check": "board", "of": "self", "key": "load", "op": "<", "value": LOADS[0][0]}]) for tag in GAUGES),
        rule("put the colours away", {"event": "input_released", "name": "loads"},
             [put(f"tag:{tag}", "mesh_renderer", visible=False) for tag in GAUGES] + centre_sleeves(POST_SIZE),
             when=[data("state", "!=", "attack")]),
        rule("put the legend away", {"event": "input_released", "name": "loads"}, [show("Loads", False)], when=[data("state", "!=", "attack")]),
        rule("seen the loads", {"event": "input_released", "name": "loads"}, go("fire"), when=[state("loads")]),
        # The charges. `newest` marks the last one, and `after` counts how long after the first one each of them was set
        # off, for the attack in shot 7. A pause of more than two seconds counts as two seconds.
        *(rule(f"open the board: {name}", pressed("board"), [*own_eyes(), *board(True), set_data("open", "now")], when=[state(name), data("open", "==", "no"), *people.NOBODY_NEAR])
          for name in CHOOSING),
        *(rule(f"locked: {why}: {name}", on, [set_data("hint", said)], when=[state(name), *more, check]) for why, said, check in LOCKED for name, on, more in (
            *((name, pressed("board"), [data("open", "==", "no")]) for name in CHOOSING), ("ready", pressed("back"), []))),
        # Somebody can come near while the board is open.
        *(rule(f"locked again: {why}", "tick", [*board(False), set_data("open", "no"), set_data("hint", said)], when=[data("open", "==", "yes"), check]) for why, said, check in LOCKED),
        *(rule(f"unlocked: {why}: {name}", "tick", [set_data("hint", f"Everybody is far enough away. {press}")], when=[state(name), data("hint", "==", said), *people.NOBODY_NEAR])
          for why, said, _ in LOCKED for name, press in (*((name, "Tab opens the board") for name in CHOOSING), ("ready", "Press R"))),
        rule("close the board", pressed("board"), [*board(False), set_data("open", "no")], when=[data("open", "==", "yes")]),
        rule("the board is open", "tick", [set_data("open", "yes")], when=[data("open", "==", "now")]),
        # The board is a plan of the ground floor, in the colours of the loads.
        rule("sense the posts", topic("which post"), [{"action": "sense_load", "target": "tag:post gauge", "to": "name:Mill", "within": GAUGES["post gauge"]}]),
        *(rule(f"{place} on the board: {code}", topic("which post"), [put(f"name:Fire {place}", "ui", background=code, color=letters)],
               when=[data("kept", "==", False, of=f"name:Charge {place}"), *carries(f"name:Gauge 0{place}", n)])
          for place in PLACES for n, (_, code, letters) in enumerate(ON_THE_BOARD)),
        rule("another one", {"event": "ui_pressed", "a": "tag:fire"}, go("more"), when=[state("other"), *people.NOBODY_NEAR]),
        *(rule(f"set off {place}", button(f"Fire {place}"), [
            set_data("newest", False, "tag:charge"), set_data("newest", True, f"name:Charge {place}"),
            set_data("lit", True, f"name:Charge {place}"), set_data("kept", True, f"name:Charge {place}"),
            put(f"name:Charge {place}", "mesh_renderer", mesh_asset="charge_lit"), put(f"name:Fire {place}", "ui", enabled=False, text="–", background="disabled", color="disabled_text"),
            add_data("charges", 1), set_data("last", place), set_data("pause", 0), set_data("open", "no"), *board(False),
            {"action": "keep_moment", "moment": "last charge"}, {"action": "raise", "topic": "a charge"}], when=people.NOBODY_NEAR) for place in PLACES),
        # It is seen from near by. Then either everything comes down, or the corner, or the mill stands.
        rule("see the charge", topic("a charge"), view("charge", beside="self"), each="tag:charge", when=[of_self("newest", True), *STILL]),
        # At the loft, move outside half a second after the blast. Otherwise the first debris lands
        # right at the microphone and the cut to the yard in the middle of that hit loses its tail.
        rule("watch the loft", "tick", view("corner"), when=[data("last", "==", "A1"), data("pause", "==", FUSE + 30),
             data("view", "==", "charge"), data("state", "!=", "attack"), data("state", "!=", "again"), *STILL]),
        rule("see it stand", "tick", view("stands"), when=[data("pause", "==", 150), data("view", "==", "charge"), data("state", "!=", "attack")]),
        rule("see it fall", "tick", view("falls"), when=[data("sink", "==", 1), data("charges", ">", 0), data("state", "!=", "again"), *STILL]),
        rule("see the corner fall", topic("the corner"), view("corner"), when=[data("sink", "==", 0), data("charges", ">", 0), data("state", "!=", "again"),
             data("view", "!=", "corner"), *STILL]),
        *(rule(f"the first is {place}", button(f"Fire {place}"), [set_data("first_post", place)], when=[state("fire"), *people.NOBODY_NEAR]) for place in PLACES),
        *(rule(f"the other is {place}", button(f"Fire {place}"), [set_data("third_post", place)], when=[data("second", "!=", "-"), *people.NOBODY_NEAR]) for place in PLACES),
        rule("pause", "tick", [add_data("pause", 1)], when=[data("charges", ">", 0)]),
        # The corner can fall by itself. `corner` is "loose" when it has broken off, then "fell"; "gone" is one that fell earlier.
        rule("the corner stands", "tick", [set_data("corner", "stands")], when=[data("corner", "!=", "stands"), CORNER_STANDS]),
        rule("the corner was gone", "tick", [set_data("corner", "gone")], when=[data("corner", "==", "-"), CORNER_OFF]),
        rule("the corner falls", "tick", [set_data("corner", "fell")], when=[
            data("corner", "==", "loose"), {"check": "touching", "of": "name:Corner top", "to": "tag:voxel_piece", "negate": True}]),
        rule("the corner breaks off", "tick", [set_data("corner", "loose"), {"action": "raise", "topic": "the corner"}], when=[data("corner", "==", "stands"), CORNER_OFF]),
        rule("the lamp in the corner", "tick", [put("name:Hook 7", "rigid_body", is_kinematic=False), put("name:Lamp 7", "light", intensity=0),
                                                put("name:Lamp 7", "mesh_renderer", mesh_asset="lamp")],
             when=[data("corner", "==", "loose"), data("sink", "==", 0), {"check": "exists", "of": "name:Hook 7"}], cooldown_ticks=6000),
        *(rule(f"it stands: {name}", "tick", [set_data("hint", "It stands. That post carried little. Tab opens the board again")],
               when=[state(name), data("pause", "==", 240), data("corner", "!=", "loose"), data("corner", "!=", "fell")]) for name in ("fire", "more")),
        *(rule(f"it leans: {name}", "tick", [set_data("hint", "The corner has broken off. Wait and see")],
               when=[state(name), data("pause", "==", 240), data("corner", "==", "loose")]) for name in ("fire", "more")),
        *(rule(f"it stays leaning: {name}", "tick", [set_data("hint", "It leans, and it stays. Tab opens the board again")],
               when=[state(name), data("pause", "==", 900), data("corner", "==", "loose")]) for name in ("fire", "more")),
        rule("only the corner fell", "tick", [set_data("hint", "The corner is down, and the mill stands without it. Tab opens the board again"), set_data("corner", "gone")],
             when=[state("fire"), data("pause", ">=", 240), data("corner", "==", "fell")]),
        *(rule(f"count: {name}", "tick", [add_data("after", 1, "self")], each="tag:charge",
               when=[state(name), of_self("kept", False), data("charges", ">", 0), data("pause", "<=", 120)]) for name in CHOOSING),
        rule("burn", "tick", [add_data("fuse", -1, "self")], each="tag:charge", when=[of_self("lit", True)]),
        # A test world and its live proof fire at different ticks. Draw their fractures
        # from the charge positions alone. All other shots still use the tick as well.
        *(rule(name, "tick", [{"action": "outline_last_run"}, blast, set_data("lit", False, "self"), set_data("fuse", FUSE, "self"),
                              put("self", "mesh_renderer", visible=False)],
               each="tag:charge", when=[data("fuse", "<=", 0, of="self"), data("steel", op, "proof")])
          for name, op, blast in (("bang", "!=", BANG), ("bang in the proof", "==", dict(BANG, fracture_seed=0)))),
        # When the mill is down: nothing in the middle reaches 6 m any more, three quarters have come off, and the tower
        # has sunk. The corner alone is a fifth. Or it stopped halfway for 15 s. A wall that has come off can still stand then.
        rule("sinking", "tick", [add_data("sink", 1)], when=[GIVES_WAY, data("state", "!=", "build"), data("state", "!=", "menu")]),
        # The tower drops into the mill first, while the walls still stand. The hashes shall be those of the whole collapse.
        rule("down", "tick", [set_data("down", True)], when=[
            data("sink", ">=", 300), DOWN, {"check": "voxels", "of": "name:Mill", "op": "<=", "value": voxels // 4},
            {"check": "touching", "of": "name:Tower top", "to": "tag:voxel_piece", "negate": True}]),
        rule("halfway", "tick", [set_data("down", True)], when=[data("sink", ">=", 900)]),
        rule("the hooks let go", "tick", [put("self", "rigid_body", is_kinematic=False)], each="tag:hook", when=[data("sink", "==", 1)]),
        rule("the door lets go", "tick", [put("self", "rigid_body", is_kinematic=False, mass=80)], each="tag:door", when=[data("sink", "==", 1)]),
        rule("the dials let go", "tick", [put("self", "rigid_body", is_kinematic=False, mass=150)], each="tag:clock", when=[data("sink", "==", 1)]),
        rule("the power fails", "tick", [{"action": "raise", "topic": "no power"}], when=[data("sink", "==", 1)]),
        rule("the lamps go out", topic("no power"), [put("self", "light", intensity=0), put("self", "mesh_renderer", mesh_asset="lamp")], each="tag:lamp"),
        *(rule(f"it gives way: {name}", "tick", [*go(then), *board(False), set_data("open", "no")], when=[state(name), data("sink", ">", 0)])
          for name, then in (("fire", "falling"), ("other", "toppling"), ("more", "toppling"))),
        # This comes before the hash, which moves the story on.
        *(rule(f"what came down: {when}, the corner {did}", "tick", [set_data(key, said)], when=[state(when), data("down", "==", True), data(key, "!=", said), data("corner", "==", did)])
          for key, when, did, said in OUTCOMES),
        rule("the first collapse", "tick", [{"action": "take_hash", "target": "name:Story", "key": "first"}, *go("fallen"), show("Hashes", True)],
             when=[state("falling"), data("down", "==", True)]),
        rule("rest", "tick", [add_data("rest", 1)], when=[state("fallen")]),
        # Shot 5.
        rule("back", pressed("back"), [*go("again"), *RISEN, set_data("due", "replay"), {"action": "go_back", "moment": "last charge", "backwards_sec": BACKWARDS, "carry": ["name:Story"], "replay": True}],
             when=[state("fallen")]),
        rule("the replay shows", "tick", [show("Replay", True), show("Hashes", True)], when=[state("again")]),
        rule("see the replay", "tick", [*view("replay"), set_data("due", "")], when=[data("due", "==", "replay")]),
        rule("the same collapse", "tick", [{"action": "take_hash", "target": "name:Story", "key": "second"}],
             when=[state("again"), data("down", "==", True), data("second", "==", "-")]),
        rule("the replay goes on", "tick", [add_data("rest", -1)], when=[state("again"), data("second", "!=", "-")]),
        rule("the replay is over", "tick", [*go("same"), show("Replay", False)], when=[state("again"), data("rest", "<", -1)]),
        rule("the hashes are the same", topic("same"), [set_data("verdict", "The same input gives the same collapse.")],
             when=[{"check": "data", "of": "name:Story", "key": "second", "value_of": "first"}]),
        rule("the hashes differ", topic("same"), [set_data("verdict", "They differ. That should never happen.")],
             when=[{"check": "data", "of": "name:Story", "key": "second", "value_of": "first", "negate": True}]),
        # Shot 6. The moment begins with the last charge lit, so that one is put out first.
        rule("back once more", pressed("back"), [*go("other"), *RISEN, set_data("open", "again"), set_data("pause", 0), add_data("charges", -1),
                                                 {"action": "go_back", "moment": "last charge", "backwards_sec": BACKWARDS, "carry": ["name:Story"]}], when=[state("same")]),
        rule("put it out", "tick", [set_data("lit", False, "self"), set_data("fuse", FUSE, "self"), put("self", "mesh_renderer", mesh_asset="charge")],
             each="tag:charge", when=[state("other"), of_self("newest", True), of_self("lit", True)]),
        rule("the board again", "tick", [*own_eyes(), *board(True), show("Hashes", False), set_data("open", "yes"), {"action": "raise", "topic": "a pause"}], when=[data("open", "==", "again")]),
        # In shot 7 all of them go off as fast as they did here, but nobody can see two at once.
        rule("a pause between two", topic("a pause"), [add_data("after", 90, "self")], each="tag:charge", when=[of_self("kept", False)]),
        rule("another collapse", "tick", [{"action": "take_hash", "target": "name:Story", "key": "third"}],
             when=[state("toppling"), data("down", "==", True), data("third", "==", "-")]),
        # Or only the corner fell this time.
        rule("only the corner", "tick", [set_data("third_did", "only the corner fell"), {"action": "take_hash", "target": "name:Story", "key": "third"}, *go("toppling")],
             when=[state("more"), data("pause", ">=", 240), data("corner", "==", "fell")]),
        rule("the third hash", "tick", [*go("ruin"), show("Hashes", True)], when=[state("toppling"), data("third", "!=", "-")]),
        rule("another hash", topic("ruin"), [set_data("verdict", "Another post, another collapse.")],
             when=[{"check": "data", "of": "name:Story", "key": "third", "value_of": "first", "negate": True}]),
        # Shot 7. The charges remember what the person did.
        rule("back to the whole mill", pressed("back"), [*go("steel"), *RISEN, {"action": "go_back", "moment": "built", "backwards_sec": BACKWARDS, "carry": ["name:Story", "tag:charge"]}],
             when=[state("ruin")]),
        rule("steel", "tick", [set_data("steel", "going in"), *steel_goes_in("steel")], when=[state("steel"), data("steel", "==", "no")]),
        rule("see the steel", topic("steel goes in"), view("steel"), when=STILL),
        rule("the same charges", topic("shutters"), [put("self", "mesh_renderer", visible=True)], each="tag:charge", when=[state("steel"), of_self("kept", True)]),
        rule("steel is in", topic("steel is in"), [*go("ready"), {"action": "set_collapse", "on": True}]),
        rule("the attack", pressed("back"), go("attack"), when=[state("ready"), *people.NOBODY_NEAR]),
        rule("the loads show", topic("attack"), [{"action": "raise", "topic": "measure"}, show("Loads", True)]),
        rule("the steel shows", topic("steel is in"), [show("Steel", True)]),
        rule("the loads go on", {"event": "every", "ticks": 30}, [{"action": "raise", "topic": "measure"}], when=[state("attack")]),
        rule("they wait", topic("attack"), [set_data("waits", True, "self")], each="tag:charge", when=[of_self("kept", True)]),
        rule("wait", "tick", [add_data("after", -1, "self")], each="tag:charge", when=[of_self("waits", True)]),
        rule("their turn", "tick", [
            set_data("lit", True, "self"), set_data("waits", False, "self"), put("self", "mesh_renderer", mesh_asset="charge_lit"),
            set_data("newest", False, "tag:charge"), set_data("newest", True, "self"), {"action": "raise", "topic": "a charge"}],
             each="tag:charge", when=[of_self("waits", True), data("after", "<", 0, of="self")]),
        rule("quiet", "tick", [add_data("quiet", 1)], when=[state("attack"), data("kept", "==", True, of="tag:charge"),
             data("waits", "==", True, of="tag:charge", negate=True), data("lit", "==", True, of="tag:charge", negate=True)]),
        rule("see it hold", "tick", view("holds"), when=[state("attack"), data("quiet", "==", 70), *STILL]),
        # The end, good or bad. Nobody gets stuck.
        *the_end("it holds", [state("attack"), data("quiet", ">=", 600), STANDS, CORNER_STANDS], "It holds",
                 "All of your charges went off once more, and this time the mill stands on its steel."),
        *(end for name, sign in (("the mill", data("down", "==", True)), ("the corner", data("corner", "==", "loose"))) for end in the_end(
            f"not enough steel: {name}", [state("attack"), sign], "It fell", "This attack was more than the steel can carry.")),
        *(end for name in ("enter", "dark", "racks", "out", "loads") for end in the_end(
            f"too early: {name}", [state(name), data("down", "==", True)], "It fell too early", "The mill came down without a charge. That takes some hammering.")),
        *(rule(f"no charge left: {name}", "tick", [add_data("quiet", 1)], when=[state(name), data("kept", "==", False, of="tag:charge", negate=True)]) for name in CHOOSING),
        *(end for name in CHOOSING for end in the_end(f"still there: {name}", [state(name), data("quiet", ">=", 1200)], "It still stands",
                                                      "Sixteen charges, and the mill is still there.")),
        # Only one rule can go back in a tick. Here that is G or R if it was pressed too, and a second press of the button finds the menu.
        rule("play again", button("Again"), [set_data("state", "menu"), {"action": "go_back", "moment": "start"}], when=[state("end")]),
    ]
    return out


CHOOSING = ["fire", "other", "more"]
LOCKED = [("you", "The charges are locked: you are too near to the mill", {"check": "touching", "of": "name:Danger", "to": people.PLAYER}),
          ("somebody", "The charges are locked: not everybody is far enough away", {"check": "touching", "of": "name:Danger", "to": people.ALL}),
          ("inside", "The charges are locked: not everybody is out yet", {"check": "data", "of": "name:Shift", "key": "near", "op": ">", "value": 0})]
BACKWARDS = 2  # Seconds in which the player sees the mill rise again.
RISEN = [set_data("sink", 0), set_data("down", False), set_data("corner", "-")]


def board(is_open):
    """The dot that shows where the player looks would lie under the board."""
    return [show("Board", is_open), show("Sight", not is_open), *([{"action": "raise", "topic": "which post"}] if is_open else [])]


def the_end(name, when, title, text):
    return [rule(name, "tick", [*go("end"), set_data("title", title), set_data("text", text), show("End", True), show("Goal", False), *board(False), show("Sight", False), show("Own eyes", False)], when=when)]


# ------------------------------------------------------------------------------------------------------ the interface

# Nothing stands in front of what a shot shows: the words are on a band at the lower edge that fades into the picture,
# and what comes only sometimes lies on dark glass in a corner. White on this glass has a contrast of 5 to 1 even with
# white behind it. `tall` is the layout for a window that is taller than wide.
INK, GLASS = "#0a0e16", "#0a0e16b0"
SMALL = {"kind": "text", "size": 24, "color": "#d9dfe9"}
BAND = {"kind": "panel", "anchor": "bottom", "fill": "width", "arrange": "row", "align": "end", "gap": 40, "padding": 28,
        "background": f"{INK}00", "background_to": f"{INK}e8", "gradient": "down"}
ON_GLASS = {"kind": "panel", "padding": 14, "radius": 10, "background": GLASS, "show": False}


def line(name, label, value):
    return [element(f"{name} line", "Hashes", kind="panel", arrange="row", gap=14, align="middle"),
            element(name, f"{name} line", kind="text", size=28, bold=True, width=140, text=value),
            element(f"{name} label", f"{name} line", text=label, **SMALL)]


INTERFACE = [
    element("Sight", kind="panel", anchor="center", width=6, height=6, radius=3, background="#ffffffb0", show=False),
    element("Goal", show=False, min_height=280, **BAND, tall={"arrange": "column", "align": "start", "justify": "end", "gap": 12, "padding": 20, "min_height": 300}),
    element("Words", "Goal", kind="panel", fill="width", arrange="column", gap=2),
    element("Shot", "Words", text="{Story.shot}", **SMALL),
    element("What to do", "Words", kind="text", size=38, bold=True, wrap=True, text="{Story.goal}", tall={"size": 32}),
    element("Hint", "Words", wrap=True, text="{Story.hint}", **SMALL),
    element("Numbers", "Goal", kind="panel", arrange="column", align="end", gap=2, show=False, tall={"arrange": "row", "align": "middle", "gap": 18}),
    element("Clock", "Numbers", kind="text", size=38, bold=True, text="{time:m:ss.00}", tall={"size": 24}),
    element("Voxels", "Numbers", text="{Mill.voxels:0,000} voxels joined", **SMALL, tall={"size": 20}),
    element("Pieces", "Numbers", text="{tag:voxel_piece.count} loose pieces", **SMALL, tall={"size": 20}),
    element("Left", kind="panel", x=24, y=24, arrange="column", gap=12, tall={"x": 16, "y": 16}),
    element("Hashes", "Left", arrange="column", gap=2, **ON_GLASS, tall={"y": 56}),
    *line("First", "{Story.first_post}: {Story.first_did}", "{Story.first}"),
    *line("Second", "the same input again", "{Story.second}"),
    *line("Third", "{Story.third_post}: {Story.third_did}", "{Story.third}"),
    element("Verdict", "Hashes", text="{Story.verdict}", **SMALL),
    element("Replay", anchor="top_right", x=-24, y=24, **{**ON_GLASS, "kind": "text", "size": 30, "bold": True, "color": "warning"}, text="Replay", tall={"x": -16, "y": 16}),
    element("Own eyes", anchor="top_right", x=-24, y=24, **{**ON_GLASS, **SMALL, "size": 22, "padding": 10}, text="W A S D: your own eyes", tall={"x": -16, "y": 16, "size": 18}),
    element("Loads", "Left", arrange="column", gap=8, **ON_GLASS, tall={"y": 56}),
    element("Loads legend", "Loads", kind="panel", arrange="row", align="middle", gap=24, tall={"arrange": "column", "align": "start", "gap": 6}),
    element("Loads title", "Loads legend", kind="text", size=24, bold=True, text="Load, in % of what breaks it"),
    element("Load colours", "Loads legend", kind="panel", arrange="row", align="middle", gap=20),
    *(part for n, (low, code, _) in enumerate(LOADS) for part in (
        element(f"Load {n}", "Load colours", kind="panel", arrange="row", gap=8, align="middle"),
        element(f"Load {n} colour", f"Load {n}", kind="panel", width=30, height=22, radius=4, background=code),
        element(f"Load {n} label", f"Load {n}", text=f"{'over' if n else 'to'} {low if n else LOADS[1][0]}", **SMALL))),
    element("Steel", "Loads", kind="panel", arrange="row", align="middle", gap=20, show=False, tall={"gap": 12}),
    element("Steel title", "Steel", kind="text", size=24, bold=True, text="The steel", tall={"size": 20}),
    element("Board", anchor="right", x=-24, y=-60, arrange="column", align="middle", gap=8, **{**ON_GLASS, "padding": 18}, tall={"anchor": "bottom", "x": 0, "y": -300, "gap": 6, "padding": 12}),
    element("Board title", "Board", kind="text", size=28, bold=True, text="Which post?", tall={"size": 24}),
    *(part for number in (4, 3, 2, 1) for part in (
        element(f"Row {number}", "Board", kind="panel", arrange="row", gap=8),
        *(element(f"Fire {letter}{number}", f"Row {number}", tag="fire", kind="button", size=28, width=84, text=f"{letter}{number}", focus=True, tall={"width": 92, "size": 24})
          for letter in "ABCD"))),
    element("Board hint", "Board", text="The door is at the bottom.\nTab closes this.", **{**SMALL, "size": 20}, text_align="middle"),
    element("Menu", min_height=460, **BAND, tall={"arrange": "column", "align": "start", "justify": "end", "gap": 20, "padding": 24, "min_height": 560}),
    element("Menu words", "Menu", kind="panel", fill="width", arrange="column", gap=8),
    element("Title", "Menu words", kind="text", size=88, bold=True, text="Load-bearing", tall={"size": 72}),
    element("About", "Menu words", kind="text", size=30, wrap=True, max_width=1100,
            text="A mill of a million small blocks. Every wall and column carries what stands on it, until you take one away."),
    element("Start", "Menu", kind="button", size=38, min_width=280, text="Start", focus=True, tall={"fill": "width"}),
    # Low, so that the ground floor with its steel stays visible.
    element("End", show=False, min_height=230, **BAND, tall={"arrange": "column", "align": "start", "justify": "end", "gap": 14, "padding": 20, "min_height": 320}),
    element("End words", "End", kind="panel", fill="width", arrange="column", gap=4),
    element("End title", "End words", kind="text", size=48, bold=True, text="{Story.title}"),
    element("End text", "End words", kind="text", size=26, wrap=True, text="{Story.text}"),
    element("Again", "End", kind="button", size=30, min_width=240, text="Play again", focus=True, tall={"fill": "width"}),
    *rescue.interface(element, SMALL, ON_GLASS),
]

# ------------------------------------------------------------------------------------------------------------ building


class Engine:
    def __init__(self, binary, *more):
        """With the folder of the game as its project, because the models are there."""
        self.process = subprocess.Popen([binary, "serve", "--project", HERE, *more], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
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
        thing = sounds.dressed(dict(thing))
        parent = thing.pop("parent", None)
        self.ids[thing["name"]] = self.call("world.spawn", **thing, **({"parent_id": self.ids[parent]} if parent else {}))["entity_u64"]

    def volume(self, **volume):
        made = self.call("voxel.create", **volume)
        self.ids[volume["name"]] = made["entity_u64"]
        return made

    def end(self):
        self.process.stdin.close()
        self.process.wait()


def steel(binary, recipe):
    """Beams beside the posts that carry more than LOADS calls yellow, as a recipe that builds them all at once from the
    ground up, and the names of these posts. Whether they are enough is tried out: a charge at each of the sixteen posts,
    one every 20 ticks."""
    engine = Engine(binary)
    call = engine.call
    for material in MATERIALS:
        call("voxel.set_material", **undressed(material))
    for building in mill.BUILDINGS:
        engine.volume(**{**building, "recipe": recipe} if building["name"] == "Mill" else building)
    made = engine.ids["Mill"]
    for part in [*gauges(), *CHARGES]:
        engine.spawn(part)
    for one in [rule("feel", pressed("feel"), [{"action": "sense_load", "target": "tag:post gauge", "to": "name:Mill", "within": GAUGES["post gauge"]}]),
                rule("weight", pressed("fire"), [{"action": "set_collapse", "on": True}, set_data("lit", True, "tag:charge")]),
                rule("burn", "tick", [add_data("fuse", -1, "self")], each="tag:charge", when=[of_self("lit", True)]),
                rule("bang", "tick", [BANG, {"action": "despawn"}], each="tag:charge", when=[data("fuse", "<=", 0, of="self")])]:
        call("logic.add_rule", rule=one)
    for n, place in enumerate(PLACES):
        call("world.set_data", entity_id=engine.ids[f"Charge {place}"], key="fuse", value=20 * n + 10)

    def press(name, ticks):
        call("sim.set_input", name=name, value=1)
        call("sim.step", ticks=ticks)

    press("feel", 2)
    loads = {place: call("ai.get_bb", key="load", entity_id=engine.ids[f"Gauge 0{place}"])["value"]["Num"]["v"] for place in PLACES}
    print("load of the posts in %:", ", ".join(f"{place} {load:.0f}" for place, load in loads.items()))
    places = [place for place, load in loads.items() if load >= LOADS[2][0]]
    beams = [beam(place) for place in places]
    steps = [part for level in zip(*beams) for one in level for part in one]
    call("voxel.edit", entity_id=made, recipe={"steps": steps})
    before, check = call("voxel.describe", entity_id=made)["voxels"], call("voxel.check", entity_id=made)
    press("fire", 1200)
    after, left = call("voxel.describe", entity_id=made)["voxels"], call("voxel.check", entity_id=made)
    engine.end()
    print(f"steel beside {', '.join(places)}: at most {check['peak_percent']:.0f} % of what breaks it; after sixteen charges {left['peak_percent']:.0f} %, "
          f"{100 * after / before:.0f} % of the voxels are left")
    if not (check["stands"] and left["stands"] and after > 0.9 * before):
        sys.exit("the steel isn't enough")
    return {"steps": steps}, places


def dress(call):
    """Brings in the pictures and the models of make_look.py."""
    for name in sorted({surface[key] for surface in look.SURFACES for key in surface if key.endswith("_texture")}):
        call("project.import_texture", path=f"textures/{name}.png")
    for surface in look.SURFACES:
        call("material.set", **surface)
    for name in look.MODELS:
        call("project.import_mesh", path=f"models/{name}.glb")
    call("render.set_post_fx", config=look.PICTURE)


def undressed(material):
    return {key: value for key, value in material.items() if key != "look"}


def main(binary):
    recipe = bottom_up()
    reinforcement, reinforced = steel(binary, recipe)
    engine = Engine(binary)
    call = engine.call
    for material in MATERIALS:
        call("voxel.set_material", **undressed(material))

    # What the mill will be, to know its numbers and that it stands.
    whole = mill.BUILDINGS[1]
    made = call("voxel.create", **{**whole, "recipe": recipe})["entity_u64"]
    voxels, check = call("voxel.describe", entity_id=made)["voxels"], call("voxel.check", entity_id=made)
    print(f"{voxels} voxels, {check['weight_kg']:.0f} kg, stands: {check['stands']}, at most {check['peak_percent']:.0f} % of what breaks it")
    if not check["stands"]:
        sys.exit("the mill doesn't stand")
    engine.end()
    engine = Engine(binary)
    call = engine.call
    dress(call)
    sounds.prepare(call, HERE)
    for material in MATERIALS:
        call("voxel.set_material", **material)

    SHIFT.prepare(call, HERE)
    engine.volume(name="Yard", size=YARD_SIZE, position=YARD_AT, grounded=True, recipe=YARD)
    engine.volume(name="Mill", size=whole["size"], position=whole["position"])
    for key, value in (("mill", recipe), ("steel", reinforcement)):
        call("world.set_data", entity_id=engine.ids["Mill"], key=key, value=value)
    for thing in [SUN, *look.land(YARD_AT, YARD_SIZE), CELLAR_FLOOR, *FENCE, DOOR, *SHUTTERS]:
        engine.spawn(thing)
    call("render.set_air", **look.AIR)
    for n, (x, z) in enumerate(RACKS, 1):
        engine.volume(name=f"Rack {n}", tag="rack", size=RACK_SIZE, position=at(round(x - 1.2, 3), -CELLAR, round(z - 0.2, 3)), grounded=False, recipe=RACK)
        call("world.set_component", entity_id=engine.ids[f"Rack {n}"], component="rigid_body", value={"mass": 100, "friction": 0.6})
        call("world.set_component", entity_id=engine.ids[f"Rack {n}"], component="collider", value={"group": people.LOOSE})
        engine.spawn({"name": f"Rack top {n}", "tag": "rack top", "parent": f"Rack {n}", "position": at(1.2, 2.2, 0.2)})
    lamp_parts, joints = lamps()
    clock_parts, clips = clocks()
    for thing in [*crates(), *lamp_parts, *clock_parts, *CHARGES, *gauges(), *collars(reinforced), PLAYER, EYE, *HAMMER, STORY, rescue.HELP, *INTERFACE, mill.TOWER_TOP, CORNER_TOP]:
        engine.spawn(thing)
    for thing in [element(f"Steel at {place}", "Steel", text=f"{place} {{Steel {place}.board.load:0}} %", **SMALL, tall={"size": 20}) for place in reinforced]:
        call("ai.set_bb", entity_id=engine.ids[thing["name"].replace(" at", "")], key="load", num_val=0)  # A text needs a value from the start.
        engine.spawn(thing)
    engine.spawn(CRANE)
    for above, below, anchor_a, anchor_b in joints:
        call("world.set_joint", entity_id=engine.ids[below], body_a=engine.ids[above], body_b=engine.ids[below], kind="ball", anchor_a=anchor_a, anchor_b=anchor_b)

    def named(target, prop, keys):
        return engine.ids[target], prop, keys

    SHIFT.build(engine)
    call("ai.set_ground", min=at(-23, -1, -51), max=at(23, 3.4, 23))

    clips = [clip(name, seconds, named(*track), **more) for name, seconds, track, more in clips]
    clips += [
        clip("door shuts", 0.8, named("Door", "position.x", [(0, 2.7), (0.8, 0)]), autoplay=False),
        clip("door opens", 1.2, named("Door", "position.x", [(0, 0), (1.2, 2.7)]), autoplay=False),
        # A clip drives whoever plays it, so all nine lamps share this one.
        clip("lamp", WARM_TICKS / 60, named("Lamp 1", "light.intensity", [(0, 0), (WARM_TICKS / 60, BRIGHT)]), autoplay=False),
        clip("wider", 1.5, named("Eye", "camera.fov", [(0, FAR), (1.5, NEAR)]), autoplay=False),
        clip("swing", 0.33, named("Arm", "rotation.pitch", [(0, 0), (0.1, -63), (0.33, 0)]), autoplay=False),
    ]
    for one in [*clips, *(views.flight(name, engine.ids["Crane"]) for name in views.VIEWS)]:
        call("media.add_clip", clip=one)
    call("sim.set_controls", controls=[{"input": name, "control": control, "value": value} for name, control, value in CONTROLS])
    for one in rules(voxels, ground_floor=voxels // 5):
        call("logic.add_rule", rule=one)
    with open(GAME, "w") as file:
        json.dump(call("scene.save", name="load bearing")["scene"], file, indent=1)
        file.write("\n")
    engine.end()


if __name__ == "__main__":
    main(sys.argv[1])
