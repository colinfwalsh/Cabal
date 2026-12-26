#!/usr/bin/env python3
"""Builds millhands.game.json by calling the engine: the hall of examples/mill with forty people at work.

    examples/millhands/build.py build/cabal_cli
"""

import copy
import importlib.util
import json
import math
import os
import random
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GAME = os.path.join(HERE, "millhands.game.json")


def script(name, *path):
    """Another script of the examples, to use its parts."""
    found = importlib.util.spec_from_file_location(name, os.path.join(HERE, *path))
    module = importlib.util.module_from_spec(found)
    found.loader.exec_module(module)
    return module


mill = script("mill_build", "..", "mill", "build.py")
figures = script("make_figures", "make_figures.py")
at, box, element = mill.at, mill.box, mill.element
SEED = 1871  # Who stands where, what they wear and how quick they are.
SECOND = 1_000_000_000


# ------------------------------------------------------------------------------------------------------------- helpers

def colour(red, green, blue):
    return {"r": red, "g": green, "b": blue, "a": 1}


IRON, DARK, WOOD = colour(0.10, 0.11, 0.12), colour(0.045, 0.045, 0.05), colour(0.23, 0.15, 0.085)
PALE, GREEN, BRASS, ROPE = colour(0.50, 0.37, 0.21), colour(0.055, 0.12, 0.085), colour(0.45, 0.30, 0.09), colour(0.42, 0.33, 0.20)


def turned(degrees, axis="y"):
    half = math.radians(degrees) / 2
    return {"x": 0, "y": 0, "z": 0, "w": round(math.cos(half), 9), axis: round(math.sin(half), 9)}


def shining(x, y, z):
    """The rotation of a light that shines that way. It shines along its own -y."""
    size = math.sqrt(x * x + y * y + z * z)
    x, y, z = x / size, y / size, z / size
    long = math.sqrt(z * z + x * x + (1 - y) ** 2)
    return {"x": round(-z / long, 9), "y": 0, "z": round(x / long, 9), "w": round((1 - y) / long, 9)}


def quat(q):
    """What make_figures.py calls a rotation: x, y, z, w."""
    return dict(zip("xyzw", (round(part, 9) for part in q)))


SIZES = {name: size for name, size, _ in figures.PEOPLE}


def rounded(*place):
    return at(*(round(part, 4) for part in place))


def thing(name, position=(0, 0, 0), parent=None, tag=None, data=None, rotation=None, scale=1, **components):
    transform = {"position": rounded(*position), **({"rotation": rotation} if rotation else {}), **({"scale": at(scale, scale, scale)} if scale != 1 else {})}
    more = {"tag": tag, "parent": parent, "data": data}
    return {"name": name, "components": {"transform": transform, **components}, **{key: value for key, value in more.items() if value}}


def block(name, position, size, solid=False, mass=None, mesh="box", friction=0.6, sound=None, data=None, **more):
    """A box, or a cylinder along y, of `size` metres. `solid` gives it a collider, `mass` makes it fall."""
    look = {key: more.pop(key) for key in ("color", "cast_shadows", "visible") if key in more}
    half = rounded(*(side / 2 for side in size))
    parts = {"mesh_renderer": {"mesh_asset": mesh, "bounds_half_extents": half, **look}}
    if solid or mass:
        parts["collider"] = {"shape": {"Box": {"half_extents": half}}}
    if mass:
        parts["rigid_body"] = {"mass": mass, "friction": friction}
    data = {**(data or {}), **({"sound_material": sound} if sound else {})}
    return thing(name, position, data=data, **more, **parts)


def between(name, one, other, thick, **more):
    """A round bar from one point to another, in the plane of y and z."""
    (x, y1, z1), (_, y2, z2) = one, other
    middle = (x, (y1 + y2) / 2, (z1 + z2) / 2)
    return block(name, middle, (thick, math.dist(one, other), thick), mesh="cylinder",
                 rotation=turned(math.degrees(math.atan2(z2 - z1, y2 - y1)), "x"), **more)


def clip(name, seconds, *tracks, **more):
    """`tracks` are (entity, property, [(second, value)…])."""
    return {"name": name, "duration_ns": round(seconds * SECOND), **more, "tracks": [
        {"target_entity": target, "property": prop,
         "keyframes": [{"time_ns": round(second * SECOND), "value": round(value, 5)} for second, value in keys]}
        for target, prop, keys in tracks]}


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
        """`parent` is the name of the entity that holds it. Data of the form {"entity": NAME} become its number."""
        thing = dict(thing)
        parent = thing.pop("parent", None)
        if "data" in thing:
            thing["data"] = {key: self.ids[value["entity"]] if isinstance(value, dict) else value for key, value in thing["data"].items()}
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


def entity(name):
    return {"entity": name}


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

# Lamps on cords from the planks, each where somebody works. They swing when the building is struck.
# The charges of the mill are a metre wide, so that they are seen from the yard. Here people work between them.
CHARGES = [{**charge, "position": at(round(charge["position"]["x"] + (0.13 if charge["data"]["side"] == "west" else -0.13), 3), 1.5, charge["position"]["z"]),
            "components": {**charge["components"], "transform": {"scale": at(0.24, 0.5, 0.24)}}} for charge in mill.CHARGES]
LAMPS = [(-4.2, -5.9), (4.2, -3.7), (0.3, -0.2), (-7.6, 0.6), (-4.4, 5.6), (4.4, 5.6)]
PLANKS, CORD = 3.8, 0.85


def lamp(n, x, z):
    name, unseen = f"Lamp {n}", {"cast_shadows": False}
    bulb = block(name, (x, PLANKS - CORD, z), (0.13, 0.16, 0.13), mass=2, mesh="cylinder", color=colour(1, 0.86, 0.62), tag="lamp", **unseen)
    bulb["components"]["mesh_renderer"]["material_slug"] = "lamp glass"
    bulb["components"]["rigid_body"]["angular_damping"] = 0.4
    bulb["components"]["light"] = {"kind": "point", "intensity": BRIGHT, "range": 9, "color": colour(1.0, 0.80, 0.54)}
    return [bulb, block(f"{name} shade", (0, 0.13, 0), (0.42, 0.05, 0.42), mesh="cylinder", parent=name, color=GREEN, **unseen),
            block(f"{name} cord", (0, (CORD + 0.15) / 2, 0), (0.02, CORD - 0.15, 0.02), mesh="cylinder", parent=name, color=DARK, **unseen)]


# Two horns, one over the aisle and one over the side door. Beside each hangs a lamp of red glass with two beams that turn
# while it sounds and until everybody is out, so that the horn is seen as well as heard.
HORNS = {"hall": (0.0, 3.8, -4.4), "door": (10.55, 4.35, SIDE_DOOR - 1.55)}
RED, BEAM = colour(1.0, 0.03, 0.01), 180
BEAMS = {"kind": "spot", "intensity": 0, "range": 17, "color": RED, "spot_angle_deg": 40}
BRIGHT, DIM = 3.4, 1.1  # The lamps on the cords, at work and while the horn's lamps turn: these hang on the same wire.
# Seconds for one turn. More than three flashes in a second over a quarter of what somebody looks at are dangerous for people
# with photosensitive epilepsy. In the film of this scene it was 3.5 with a turn in 1.3 s, and it is 2 with this one.
ROUND = 4.0


def horn(name, x, y, z):
    """Hangs from (x, y, z)."""
    name, unseen = f"Horn {name}", {"cast_shadows": False}
    glass = block(f"{name} glass", (0, -0.27, 0), (0.24, 0.26, 0.24), mesh="cylinder", parent=name, tag="horn glass", **unseen)
    glass["components"]["mesh_renderer"]["material_slug"] = "horn glass"
    return [thing(name, (x, y, z), tag="horn"),
            block(f"{name} plate", (0, -0.07, 0), (0.34, 0.14, 0.34), mesh="cylinder", parent=name, color=IRON, **unseen), glass,
            block(f"{name} foot", (0, -0.415, 0), (0.28, 0.03, 0.28), mesh="cylinder", parent=name, color=IRON, **unseen),
            # The trumpet lies along x: a throat, and a mouth that is wider.
            *(block(f"{name} trumpet {k}", (dx, -0.13, 0), (wide, long, wide), mesh="cylinder", parent=name, rotation=turned(90, "z"), color=BRASS, **unseen)
              for k, (dx, wide, long) in enumerate(((0.27, 0.09, 0.22), (0.42, 0.15, 0.10), (0.50, 0.23, 0.08), (0.555, 0.32, 0.04)))),
            thing(f"{name} turn", (0, -0.27, 0), parent=name),
            *(thing(f"{name} beam {k}", (0, 0, 0), parent=f"{name} turn", tag="horn beam", rotation=shining(side, -0.16, 0), light=BEAMS) for k, side in enumerate((1, -1)))]


# ------------------------------------------------------------------------------------------------- what they work with

CRATE = 0.35


def crate(rng, name, position, **more):
    shade = rng.uniform(0.8, 1.05)
    out = block(name, position, (CRATE,) * 3, tag="crate", mass=10, sound="timber",
                color=colour(*(round(part * shade, 3) for part in (0.50, 0.35, 0.19))), **more)
    out["components"]["collider"]["group"] = LOOSE
    return out


# Carts are 3.2 m long along x. Their beds are at 0.8 m, with two rows of six crates.
CARTS = [(-4.3, -7.3), (-4.3, -4.5)]
BED = 0.8


def cart(n, x, z):
    name = f"Cart {n}"
    out = [thing(name, (x, 0, z), collider={"shape": {"Box": {"half_extents": at(1.6, BED / 2, 0.6)}}, "offset": at(0, BED / 2, 0)}, data={"sound_material": "timber"}),
           block(f"{name} bed", (0, BED - 0.06, 0), (3.2, 0.12, 1.2), parent=name, color=WOOD),
           *(block(f"{name} rim {side}", (0, BED + 0.05, side * 0.57), (3.2, 0.1, 0.05), parent=name, color=WOOD) for side in (-1, 1)),
           block(f"{name} shaft", (2.15, 0.52, 0), (1.3, 0.07, 0.07), parent=name, color=WOOD)]
    for wheel, (dx, dz) in enumerate(((-1.05, -0.5), (-1.05, 0.5), (1.05, -0.5), (1.05, 0.5))):
        hub = f"{name} wheel {wheel}"
        out.append(thing(hub, (dx, 0.33, dz), parent=name, rotation=turned(90, "x")))
        out.append(block(f"{hub} tyre", (0, 0, 0), (0.66, 0.06, 0.66), mesh="cylinder", parent=hub, color=IRON))
        out.append(block(f"{hub} face", (0, 0, 0), (0.56, 0.07, 0.56), mesh="cylinder", parent=hub, color=PALE))
        out.append(block(f"{hub} hub", (0, 0, 0), (0.16, 0.12, 0.16), mesh="cylinder", parent=hub, color=IRON))
    return out


def on_cart(k):
    """The place of the k-th of the 24 crates of both carts."""
    x, z = CARTS[k // 12]
    return x - 1.25 + 0.5 * (k % 6), BED + CRATE / 2, z + (-0.3 if k % 12 < 6 else 0.3)


# Racks of timber that stand loose, 2.4 m along x.
RACKS = [(3.9, z) for z in (-4.6, -2.8, -1.0, 0.8)]
RACK_SIZE = at(2.4, 2.2, 0.5)
RACK = {"params": {"wide": 2.4, "high": 2.2, "deep": 0.5, "post": 0.1}, "steps": [
    *({"do": "fill", "material": "timber", "box": box((x, 0, z), ("post", "high", "post"))}
      for x in (0, "wide - post") for z in (0, "deep - post")),
    {"do": "repeat", "count": 4, "offset": at(0, 0.6, 0), "steps": [
        {"do": "fill", "material": "timber", "box": box((0, 0.2, 0), ("wide", "post", "deep"))}]}]}


def in_rack(rack, shelf, column):
    x, z = RACKS[rack]
    return x + 0.7 * (column - 1), 0.3 + 0.6 * shelf + CRATE / 2, z


def station(name, x, z, ahead=(0, 1), **more):
    """A place at which somebody stands and works, turned so that x is to their left and z ahead of them."""
    return thing(name, (x, 0, z), rotation=turned(math.degrees(math.atan2(*ahead))), **more)


# Along the north wall: a lever and the press that it moves, all driven by one shaft under the ceiling.
LEVERS = [-7.4, -4.4, -1.5, 1.5, 4.4, 7.4]
LEVER_Z = 7.45
SHAFT_Y, SHAFT_Z = 3.15, 8.95
RAM = 1.62  # How high the ram of a press hangs.


# Who works there. The levers and the cranks are made to measure.
PRESSERS = ["smith", "hand", "clerk", "packer", "stoker", "carter"]
WINDERS = [("carter", "clerk"), ("packer", "spinner"), ("smith", "stoker")]


def press(n, x):
    name, y, z = f"Press {n}", *figures.LEVER["pivot"][1:]
    lever, base = f"Lever {n}", (0.95, 0.75, 0.7)
    deep = z + 0.75  # Its middle, seen from whoever works there.
    return [
        station(name, x, LEVER_Z, data={"stand": True}),
        block(f"{name} base", (0, base[1] / 2, deep), base, parent=name, solid=True, sound="cast iron", color=GREEN),
        *(block(f"{name} post {side}", (side * 0.36, 1.45, deep), (0.12, 1.4, 0.16), parent=name, color=GREEN) for side in (-1, 1)),
        block(f"{name} head", (0, 2.15, deep), (0.95, 0.24, 0.5), parent=name, color=GREEN),
        block(f"{name} table", (0, 0.79, deep), (0.5, 0.08, 0.42), parent=name, color=IRON),
        thing(f"{name} ram", (0, RAM, deep), parent=name),
        block(f"{name} rod", (0, 0.25, 0), (0.12, 0.7, 0.12), parent=f"{name} ram", mesh="cylinder", color=IRON),
        block(f"{name} stamp", (0, -0.12, 0), (0.38, 0.2, 0.34), parent=f"{name} ram", color=BRASS),
        # What the lever turns on, and the lever itself with a round grip.
        thing(f"{name} reach", parent=name, scale=SIZES[PRESSERS[n - 1]]),
        block(f"{lever} foot", (0, 0.1, z), (0.24, 0.2, 0.3), parent=f"{name} reach", color=IRON),
        thing(lever, (0, y, z), parent=f"{name} reach", rotation=turned(-figures.LEVER["away"], "x")),
        block(f"{lever} bar", (0, 0.42, 0), (0.05, 0.84, 0.035), parent=lever, color=IRON),
        block(f"{lever} grip", (0, 0.93, 0), (0.045, 0.32, 0.045), parent=lever, mesh="cylinder", color=PALE),
        # A wheel on the shaft, one on the press and the belt around both.
        block(f"{name} wheel", (0.62, 1.55, deep), (0.56, 0.1, 0.56), parent=name, mesh="cylinder", rotation=turned(90, "z"), color=IRON),
        *(between(f"{name} belt {side}", (0.62, 1.55, deep + side * 0.28), (0.62, SHAFT_Y, SHAFT_Z - LEVER_Z + side * 0.2), 0.03, parent=name, color=WOOD) for side in (-1, 1)),
    ]


def shaft():
    """Turns by itself, about its own z: it lies along x."""
    out = [thing("Shaft bearing", (0, SHAFT_Y, SHAFT_Z), rotation=turned(90)), thing("Shaft", parent="Shaft bearing"),
           block("Shaft bar", (0, 0, 0), (0.09, 18.6, 0.09), parent="Shaft", mesh="cylinder", rotation=turned(90, "x"), color=IRON)]
    for n, x in enumerate(LEVERS, 1):
        # Seen from the shaft, x of the world is z.
        out.append(thing(f"Pulley {n}", (0, 0, x + 0.62), parent="Shaft"))
        out.append(block(f"Pulley {n} rim", (0, 0, 0), (0.42, 0.1, 0.42), parent=f"Pulley {n}", mesh="cylinder", rotation=turned(90, "x"), color=WOOD))
        out += [block(f"Pulley {n} spoke {k}", (0, 0, 0), (0.06, 0.40, 0.12), parent=f"Pulley {n}", rotation=turned(90 * k, "z"), color=PALE) for k in (0, 1)]
    return out


# Two people turn a winch, side by side. `WINCH_Z` is where they stand.
WINCH_Z = 2.4
ABREAST = 0.62
LOW, HIGH = 0.42, 4.55


def winch(n, x, hatch_z):
    name, crank, load = f"Winch {n}", f"Crank {n}", f"Load {n}"
    _, y, z = figures.WINCH["axle"]
    size = sum(SIZES[who] for who in WINDERS[n - 1]) / 2
    radius, up = figures.WINCH["radius"], hatch_z / size - WINCH_Z / size
    pulley = 5.4  # Above the hatch, where nobody sees it.
    out = [
        station(name, x, WINCH_Z, scale=size, collider={"shape": {"Box": {"half_extents": at(0.42, 0.55, 0.2)}}, "offset": at(0, 0.55, z)}, data={"sound_material": "timber"}),
        *(between(f"{name} leg {side} {k}", (side * 0.36, 0, z + k * 0.32), (side * 0.36, y + 0.08, z), 0.09, parent=name, color=WOOD) for side in (-1, 1) for k in (-1, 1)),
        # Its own z lies along the axle.
        thing(f"{name} axle", (0, y, z), parent=name, rotation=turned(90)),
        thing(crank, parent=f"{name} axle"),
        block(f"{crank} drum", (0, 0, 0), (0.26, 0.60, 0.26), parent=crank, mesh="cylinder", rotation=turned(90, "x"), color=ROPE),
        *(block(f"{crank} cheek {side}", (0, 0, side * 0.31), (0.36, 0.03, 0.36), parent=crank, mesh="cylinder", rotation=turned(90, "x"), color=WOOD) for side in (-1, 1)),
        block(f"{crank} bar", (0, 0, 0), (0.05, 2 * 0.43, 0.05), parent=crank, mesh="cylinder", rotation=turned(90, "x"), color=IRON),
        *(block(f"{crank} arm {side}", (0, radius / 2, side * 0.42), (0.05, radius + 0.05, 0.03), parent=crank, color=IRON) for side in (-1, 1)),
        *(block(f"{crank} grip {side}", (0, radius, side * ABREAST / size), (0.04, 0.42, 0.04), parent=crank, mesh="cylinder", rotation=turned(90, "x"), color=PALE) for side in (-1, 1)),
        between(f"{name} rope", (0, y + 0.12, z), (0, pulley, up - 0.13), 0.03, parent=name, color=ROPE),
        thing(load, (x, LOW, hatch_z), tag="hoist", data={"dir": "up", "run": 0},
              rigid_body={"mass": 60, "is_kinematic": True}, collider={"shape": {"Box": {"half_extents": at(0.36, 0.36, 0.36)}}, "is_trigger": True}),
        block(f"{load} rope", (0, 0.36 + 2.2, 0), (0.03, 4.4, 0.03), parent=load, mesh="cylinder", color=ROPE),
    ]
    for k, (dx, dy, dz, wide) in enumerate(((-0.17, -0.18, 0, 0.36), (0.18, -0.19, 0.02, 0.34), (0, 0.13, 0, 0.42))):
        out.append(block(f"{load} sack {k}", (dx, dy, dz), (wide, 0.34, 0.56), parent=load, color=colour(*(round(part * (0.9 + 0.1 * k), 3) for part in (0.52, 0.45, 0.33)))))
    out.append(block(f"{load} sling", (0, 0.02, 0), (0.78, 0.74, 0.05), parent=load, color=ROPE))
    return out


BROOM_AT, BROOM_TURN = figures.broom_in_hand()
BROOM_LONG = figures.BROOM["length"]
SWEEPERS = ["weaver", "hand", "stoker", "spinner", "packer", "carter"]
BROOM_SHAPE = {"shape": {"Box": {"half_extents": at(0.17, BROOM_LONG / 2, 0.03)}}, "offset": at(0, BROOM_LONG / 2, 0)}


def in_hand(figure):
    return {"joint": "hand_r", "offset": rounded(*(SIZES[figure] * part for part in BROOM_AT)), "rotation": quat(BROOM_TURN), "carried": True}


def broom(n, x, z):
    """It hangs on the right hand. Whoever lets go of it drops it."""
    name = f"Broom {n}"
    return [thing(name, (x, 0.02, z), tag="broom", data={"sound_material": "timber"},
                  rigid_body={"mass": 1.2, "friction": 0.6, "is_kinematic": True, "angular_damping": 1}, collider={**BROOM_SHAPE, "is_trigger": True}),
            block(f"{name} stick", (0, BROOM_LONG / 2, 0), (0.028, BROOM_LONG, 0.028), parent=name, mesh="cylinder", color=PALE),
            block(f"{name} head", (0, 0.10, 0), (0.34, 0.06, 0.05), parent=name, color=WOOD),
            block(f"{name} bristles", (0, 0.035, 0), (0.33, 0.09, 0.06), parent=name, color=ROPE)]


# ---------------------------------------------------------------------------------------------------------- the people

# They make for the nearest of these places beyond the two gates. Whoever is through a gate goes on to a place of their own,
# spread over the yard on that side. The charges are locked while anybody is nearer than DANGER.
OUTSIDE = [(-3.8, -25.6), (0, -26.4), (3.8, -25.6), (25.4, 0.6), (25.8, 6.4)]
THROUGH = 21.3  # The gates are in the walls at 20 m.
YARDS = {"east": ((23.0, -9.0), (32.5, 15.0)), "south": ((-13.0, -35.5), (13.0, -23.2))}
APART = 1.75  # Metres between two of these places.
DANGER = 17.5
GROUND = {"min": at(-19.5, -1, -37), "max": at(34, 3.4, 19.5)}
WALK = 1.25
# How high a step may be: usually, and for whoever climbs out of a heap.
STEP, CLIMB = 0.35, 1.2
# Racks and crates are in a group of their own. Whoever has tried so many times to get out from among them isn't held by them any more.
EVERYTHING, LOOSE, TRIES = 0xFFFFFFFF, 2, 3
BESIDE = 0.85  # How near they come to what they take: half a rack, half a person, and one cell of the ground.
# From the feet to a place that is in reach: 1.1 m along the floor at the most, to the low shelf as to the other places.
IN_REACH = {"rack_a": 1.2, "rack_b": 1.5, "cart_a": 1.5, "cart_b": 1.5}
ROUND_TRIP = ("cart_a", "rack_a", "cart_b", "rack_b", "rack_a", "cart_a", "rack_b", "cart_b")  # Where the eight legs of a carrier end.
# Metres in a second for four kinds of people when they have to get out: from a trot to a run.
PACES = (2.0, 2.4, 2.8, 3.2)
OFTEN = (0, 1, 1, 2, 2, 3)  # The paces, as often as there are such people.
FRIGHT = (14, 10, 7, 4)  # Ticks from a blow until they start.
LATE = ((55, 95), (35, 75), (22, 50), (12, 30))  # From and to how many ticks after the horn they go. Each has a number of their own.
AFTERWARDS = ("pant", "pant", "point", "hand", "up", "listen", "listen", "-")  # What they do outside.
# Two hear the horn last, over the noise of their winch. They run to the door that they know, whatever has happened there.
# If they have to turn round, one falls on the way out, beyond the side door, and the other comes back to help.
FALLS, HELPS, FALLS_AT = "Winder 1b", "Winder 1a", 13.2
LAST = {"hears": 390, "late": 500, "pace": 2, "back": -1, "knows": True}

TALKS = [(-7.7, 1.2), (0.2, -0.6), (7.7, -6.6)]
SWEEPS = [
    [(-8.4, -2.0), (-8.0, -5.5), (-8.6, -8.2)],
    [(-0.6, -8.0), (-0.4, -5.2), (0.6, -3.0)],
    [(2.2, -7.9), (5.6, -7.6), (3.6, -6.4)],
    [(7.4, -3.2), (7.9, -0.2), (7.3, 1.6)],
    [(-8.2, 5.4), (-6.6, 6.1), (-8.0, 3.4)],
    [(1.2, 1.2), (-2.0, 1.0), (-4.6, 0.8)],
]
FOREMAN = (1.9, -8.6)


def habits(rng):
    """How quick somebody is, when they hear the horn and when they go, when they look back while they run (never, if that is
    negative), and what they do when they are out."""
    pace = rng.choice(OFTEN)
    late = rng.randint(*LATE[pace])
    return {"pace": pace, "hears": rng.randint(3, 16), "late": late, "back": rng.choice((-1, 30, 50, 75, 110)), "after": rng.choice(AFTERWARDS)}


def spread(rng, low, high, count):
    """So many places in a rectangle, none nearer than APART to another."""
    places = []
    for _ in range(20_000):
        one = tuple(round(rng.uniform(a, b), 2) for a, b in zip(low, high))
        if all(math.dist(one, other) >= APART for other in places):
            places.append(one)
            if len(places) == count:
                return places
    sys.exit(f"no room for {count} people between {low} and {high}")


def person(rng, name, figure, x, z, facing, job, **data):
    """`facing` is the direction in which somebody looks at the start, as (x, z)."""
    pose = data.pop("pose", "-")
    shade = rng.uniform(0.86, 1.12)
    return thing(name, (x, 0, z), tag="person", rotation=turned(round(math.degrees(math.atan2(-facing[0], -facing[1])), 2)),
                 data={"job": job, "mode": "work", "pose": pose, "pose_at_work": pose, "upper": "-", "doing": "-", "wait": 0, "then": "-",
                       "head": "-", "phase": "-", "clock": 0, "knows": False, **habits(rng), **data},
                 collider={"shape": {"Capsule": {"radius": 0.25, "half_height": 0.65}}, "offset": at(0, 0.9, 0)},
                 rigid_body={"mass": 70, "fixed_rotation": True, "friction": 0.6, "step_height": STEP},
                 mesh_renderer={"mesh_asset": figure, "bounds_half_extents": at(0.6, 1, 0.6), "color": colour(*(round(shade * part, 3) for part in (1, 1, 1)))},
                 animator={"machine": "millhand", "playing": True, "state": "ground" if pose == "-" else pose,
                           "time_ns": data.get("moment", rng.randrange(SECOND)), "speed": 1})


def people(rng):
    """Forty of them, and the markers that tell them where to stand and what to look at."""
    names = [name for name, _, _ in figures.PEOPLE]
    deck = []

    def who(*unlike):
        """The next figure from a shuffled pack, so that no two of the same stand together."""
        for k, name in enumerate(deck):
            if name not in unlike:
                return deck.pop(k)
        pack = names * 2
        rng.shuffle(pack)
        deck.extend(pack)
        return who(*unlike)

    markers, crowd, crates, brooms = [], [], [], []

    # Twelve carry crates from a cart to a rack, two each, and when both are there, back again. Half begin at the rack.
    for n in range(12):
        name = f"Carrier {n + 1}"
        first, rack = n * 2, n // 3
        places = {"cart_a": on_cart(first), "cart_b": on_cart(first + 1),
                  "rack_a": in_rack(rack, 0, n % 3), "rack_b": in_rack(rack, 1, n % 3)}
        for key, place in places.items():
            markers.append(thing(f"{name} {key}", place))
        leg = 4 if n % 2 else 0
        full = "rack" if leg == 4 else "cart"
        crates += [crate(rng, f"Crate {n + 1}{part}", places[f"{full}_{part}"]) for part in "ab"]
        a, b = entity(f"Crate {n + 1}a"), entity(f"Crate {n + 1}b")
        targets = [a, entity(f"{name} rack_a"), b, entity(f"{name} rack_b"), a, entity(f"{name} cart_a"), b, entity(f"{name} cart_b")]
        x, z = rng.uniform(-2.2, 1.9), -7.6 + 0.62 * n + rng.uniform(-0.15, 0.15)
        crowd.append(person(rng, name, who(), x, min(z, -0.9 if abs(x) > 1.6 else z), (1 if leg == 4 else -1, rng.uniform(-0.4, 0.4)), "carry", leg=leg,
                            wait=5 + 23 * (n * 5 % 12), then="go",
                            **{f"t{k}": target for k, target in enumerate(targets)}, **{key: entity(f"{name} {key}") for key in places}))

    def posted(name, x, z, ahead, job, figure, pose, look=None, **data):
        """Somebody with a place of their own."""
        markers.append(thing(f"{name} place", (x, 0, z)))
        markers.append(thing(f"{name} view", look or (x + 3 * ahead[0], 1, z + 3 * ahead[1])))
        crowd.append(person(rng, name, figure, x, z, ahead, job, pose=pose, place=entity(f"{name} place"), view=entity(f"{name} view"), **data))

    for n, x in enumerate(LEVERS, 1):
        posted(f"Presser {n}", x, LEVER_Z, (0, 1), "lever", PRESSERS[n - 1], "lever", unit=n,
               moment=round((0.55 * n % 1) * figures.LEVER_SECONDS * SECOND))

    for n, (x, _) in enumerate(HATCHES, 1):
        moment = round((0.37 * n % 1) * figures.WINCH_SECONDS * SECOND)
        for side, figure in zip((1, -1), WINDERS[n - 1]):
            posted(f"Winder {n}{'a' if side > 0 else 'b'}", x + side * ABREAST, WINCH_Z, (0, 1), "winch", figure, "winch",
                   unit=n, lead=side > 0, load=entity(f"Load {n}"), moment=moment)

    for n, places in enumerate(SWEEPS, 1):
        name = f"Sweeper {n}"
        for k, (x, z) in enumerate(places):
            markers.append(thing(f"{name} spot {k}", (x, 0, z)))
        (x, z), (to_x, to_z) = places[0], places[1]
        crowd.append(person(rng, name, SWEEPERS[n - 1], x, z, (to_x - x, to_z - z), "sweep", unit=n, upper="sweep", behavior_tree="sweeping", broom=entity(f"Broom {n}"),
                            **{f"spot{k}": entity(f"{name} spot {k}") for k in range(3)}))
        brooms += broom(n, x, z)

    for n, (x, z) in enumerate(TALKS, 1):
        start, seen = rng.uniform(0, 120), []
        for k in range(3):
            angle = math.radians(start + 120 * k + rng.uniform(-9, 9))
            dx, dz = 0.66 * math.sin(angle), 0.66 * math.cos(angle)
            seen.append(who(*seen))
            posted(f"Talker {n}{'abc'[k]}", x + dx, z + dz, (-dx / 0.66, -dz / 0.66), "talk", seen[-1], "listen" if k else "talk",
                   look=(x, 1.5, z), says=("talk", "explain")[(n + k) % 2])

    posted("Foreman", *FOREMAN, (-0.35, 0.94), "watch", "clerk", "listen", look=(0, 1, -2))
    crowd[-1]["data"]["pace"] = 3
    assert len(crowd) == 40, len(crowd)
    for k, one in enumerate(crowd):
        one["data"]["dares"] = ("look", "peer")[k % 2]  # How they look to where the noise came from: a hand on the breast or over the eyes.
        if one["name"] in (FALLS, HELPS):
            one["data"].update(LAST)
    for side, (low, high) in YARDS.items():
        for one, (x, z) in zip(crowd, spread(rng, low, high, len(crowd))):
            markers.append(thing(f"{one['name']} {side}", (x, 0, z)))
            one["data"][side] = entity(f"{one['name']} {side}")
    return markers, crowd, crates, brooms


def loose_crates(rng):
    """What stands on the upper shelves, and nobody carries. In the middle of each top shelf there is always one."""
    out = []
    for rack in range(len(RACKS)):
        for shelf in (2, 3):
            for column in range(3):
                top = (shelf, column) == (3, 1)
                if rng.random() < 0.72 or top:
                    x, y, z = in_rack(rack, shelf, column)
                    out.append(crate(rng, f"Top crate {rack + 1}" if top else f"Old crate {len(out) + 1}", (x + rng.uniform(-0.06, 0.06), y, z)))
    return out


def trees():
    """Sweeps from place to place, for ever. A leaf that has done its part lets the next one begin."""
    nodes = [{"id": 0, "name": "round", "kind": {"Sequence": {"children": list(range(1, 7))}}}]
    for k, spot in enumerate((1, 2, 0)):
        order = {"to": f"my:spot{spot}", "within": 0.4, "speed": 0.42, "turn_speed": 90, "acceleration": 2, "state": "ground", "topic": "swept"}
        nodes.append({"id": 2 * k + 1, "name": f"to spot {spot}", "kind": {"Action": {"name": "go_to", "arg_json": json.dumps(order)}}})
        nodes.append({"id": 2 * k + 2, "name": f"sweep to spot {spot}", "kind": {"WaitTicks": {"ticks": 560}}})
    return [{"name": "sweeping", "root": 0, "nodes": nodes},
            {"name": "resting", "root": 0, "nodes": [{"id": 0, "name": "nothing", "kind": {"WaitTicks": {"ticks": 60}}}]}]


# --------------------------------------------------------------------------------------------------------- the machine

def own(key, value, op="=="):
    return {"check": "data", "of": "self", "key": key, "op": op, "value": value}


POSES = ["talk", "explain", "listen", "lever", "winch", "unwind", "stoop", "lean", "turn away", "pant", "point"]
UPPER = ["sweep", "beckon", "look", "peer"]
TOGETHER = [{"talk", "explain", "listen"}, {"winch", "unwind"}]  # From one to another without standing up straight.
MACHINE = {
    "name": "millhand", "start": "ground", "step_sound": 3,
    "states": [
        {"name": "ground", "by": "forward", "blend": [
            {"clip": "back", "at": -0.8}, {"clip": "idle", "at": 0}, {"clip": "walk", "at": 1.2}, {"clip": "run", "at": 3}]},
        {"name": "air", "clip": "fall"},
        {"name": "down", "limp": True},
        {"name": "up", "clip": "rise", "once": True},
        # The rules put them into these. Each leads on by itself, only `knees` waits for somebody.
        {"name": "flinch", "clip": "startle", "once": True},
        {"name": "trip", "clip": "trip", "once": True}, {"name": "knees", "clip": "knees"},
        {"name": "helped", "clip": "helped", "once": True}, {"name": "help", "clip": "help", "once": True},
        *({"name": pose, "clip": pose, **({"once": True} if pose in ("stoop", "lean") else {})} for pose in POSES)],
    "transitions": [
        # `hit` is how much faster a blow would make somebody, in m/s.
        {"to": "down", "when": [{"check": "hit", "op": ">", "value": 2}]},
        {"from": "down", "to": "up", "seconds": 0.7},
        {"from": "up", "to": "ground", "seconds": 0.3},
        {"from": "trip", "to": "knees", "seconds": 0.15},
        *({"from": name, "to": "ground", "seconds": 0.3} for name in ("flinch", "helped", "help")),
        {"from": "ground", "to": "air", "when": [{"check": "grounded", "negate": True}], "seconds": 0.15},
        {"from": "air", "to": "ground", "when": [{"check": "grounded"}], "seconds": 0.15},
        *({"from": one, "to": other, "when": [own("pose", other)], "seconds": 0.12 if "unwind" in group else 0.45}
          for group in TOGETHER for one in sorted(group) for other in sorted(group) if one != other),
        *({"from": "ground", "to": pose, "when": [own("pose", pose)], "seconds": 0.3} for pose in POSES),
        *({"from": pose, "to": "ground", "when": [own("pose", pose, "!=")], "seconds": 0.3} for pose in POSES)],
    # From the spine up they do something of their own while the legs walk. The hands find a crate by themselves.
    "layers": [{"name": "upper", "joints": ["spine"], "start": "free",
                "states": [{"name": "free"}, *({"name": name, "clip": name} for name in ("carry", *UPPER))],
                "transitions": [
                    {"from": "free", "to": "carry", "when": [{"check": "holding"}, own("upper", "-")], "seconds": 0.3},
                    {"from": "carry", "to": "free", "when": [{"check": "holding", "negate": True}], "seconds": 0.3},
                    *(part for state in UPPER for part in (
                        {"from": "free", "to": state, "when": [own("upper", state)], "seconds": 0.35},
                        {"from": state, "to": "free", "when": [own("upper", state, "!=")], "seconds": 0.12 if state == "sweep" else 0.35}))]},
               # The head does something of its own even while the hands carry and the legs run.
               {"name": "head", "joints": ["neck"], "start": "free",
                "states": [{"name": "free"}, {"name": "heed", "clip": "heed"}, {"name": "glance", "clip": "glance", "once": True}],
                "transitions": [
                    {"from": "free", "to": "heed", "when": [own("head", "heed")], "seconds": 0.25},
                    {"from": "heed", "to": "free", "when": [own("head", "heed", "!=")], "seconds": 0.4},
                    {"from": "glance", "to": "free", "seconds": 0.15}]}],
    "markers": [
        *({"clip": name, "at": round(figures.STOOPED * figures.STOOP_SECONDS, 3), "raise": "hands"} for name in ("stoop", "lean")),
        *({"clip": name, "at": round(0.96 * figures.STOOP_SECONDS, 3), "raise": "lifted"} for name in ("stoop", "lean")),
        {"clip": "rise", "at": 1.4, "raise": "risen"},
        {"clip": "lever", "at": 0.02, "raise": "pull"},
        {"clip": "lever", "at": round(figures.PULLED * figures.LEVER_SECONDS, 3), "raise": "pressed"},
        *({"clip": name, "at": 0.02, "raise": "crank"} for name in ("winch", "unwind")),
        *({"clip": name, "at": round(seconds - 0.05, 3), "raise": "said"} for name, seconds, *_ in figures.CLIPS if name in ("talk", "explain"))],
}


# ----------------------------------------------------------------------------------------------------------- the rules

def rule(name, on, actions, when=(), **more):
    """`on` is the name of an event, or a complete trigger."""
    return {"id": name, "on": {"event": on} if isinstance(on, str) else on, "when": list(when), "actions": actions, **more}


def pressed(name):
    return {"event": "input_pressed", "name": name}


def topic(name):
    return {"event": "topic", "topic": name}


def put(target, component, **value):
    return {"action": "set_component", "target": target, "component": component, "value": value}


def keep(target="self", **values):
    return [{"action": "set_data", "target": target, "key": key, "value": value} for key, value in values.items()]


def add(key, amount, target="self"):
    return {"action": "add_data", "target": target, "key": key, "amount": amount}


def later(ticks, then):
    """Raises "now" for this person in so many ticks, with `then` in their data to say what for."""
    return keep(wait=ticks, then=then)


def now(then, mode, *more):
    """The time is up, and it was for this. A rule that begins the next countdown keeps the rules after it from firing."""
    return [own("then", then), own("wait", 0), own("mode", mode), *more]


def story(key, value, op="=="):
    return {"check": "data", "of": "name:Story", "key": key, "op": op, "value": value}


def holds(yes=True):
    return {"check": "holding", "of": "self", **({} if yes else {"negate": True})}


def go(to, speed, tell, within, turn_speed=300):
    return {"action": "go_to", "to": to, "within": within, "speed": speed, "turn_speed": turn_speed, "acceleration": 5, "state": "ground", "topic": tell}


def look_at(to, turn_speed=260):
    return {"action": "face", "to": to, "turn_speed": turn_speed}


ALL = "tag:person"
AT_WORK = own("mode", "work")
# Whoever has fallen or finds no way stands among what came down, and climbs out with longer steps until a way leads on.
LONG_STEPS = [put("self", "rigid_body", step_height=CLIMB), *keep(climbs=True), add("stuck", 1)]
STANDS = {"check": "animating", "of": "self", "name": "ground"}
HAMMER = {"of": "name:Eye", "within": 3}
PLAYER = "name:Player"
NOBODY_BELOW = [{"check": "touching", "of": "name:Below the porch", "to": whom, "negate": True} for whom in (ALL, PLAYER)]
NOBODY_NEAR = [story("near", 0), *({"check": "touching", "of": "name:Danger", "to": whom, "negate": True} for whom in (ALL, PLAYER))]


def carrying():
    """A round has eight legs: even ones fetch what is `t0`, `t2`… and odd ones bring it to `t1`, `t3`…"""
    mine = own("job", "carry")
    out = []
    for k in range(8):
        leg, fetches = own("leg", k), k % 2 == 0
        # Whoever has lost the crate goes back for it, and whoever has one already brings it away.
        out.append(rule(f"carry {k}: go", topic("now"), [go(f"my:t{k}", WALK, "there", BESIDE)], when=now("go", "work", mine, leg, holds(not fetches))))
        out.append(rule(f"carry {k}: otherwise", topic("now"), [add("leg", 1 if fetches else -1), *later(1, "go")], when=now("go", "work", mine, leg, holds(fetches))))
        spot = ROUND_TRIP[k]
        out.append(rule(f"carry {k}: there", topic("there"), keep(pose="stoop" if spot == "rack_a" else "lean", doing=spot), when=[AT_WORK, mine, leg]))
        reach = {"to": f"my:t{k}", "within": 1.6, "seconds": 0.35}
        out.append(rule(f"carry {k}: hands", topic("hands"), [{"action": "take" if fetches else "let_go", **reach}],
                        when=[AT_WORK, mine, leg, holds(not fetches), {"check": "near", "of": "self", "to": f"my:t{k}", "within": IN_REACH[spot]}]))
        done = [holds()] if fetches else []
        out.append(rule(f"carry {k}: done", topic("lifted"), [*([] if fetches else [{"action": "let_go"}]), *keep(leg=(k + 1) % 8, pose="-", doing="-"), *later(1, "go")],
                        when=[AT_WORK, mine, leg, own("doing", "-", "!="), *done]))
    out.append(rule("carry: missed", topic("lifted"), [*keep(pose="-", doing="-"), *later(30, "go")], when=[AT_WORK, mine, own("doing", "-", "!=")]))
    out += [rule(f"look at {spot}", "tick", [look_at(f"my:{spot}")], each=ALL, when=[own("doing", spot)]) for spot in ("cart_a", "cart_b", "rack_a", "rack_b")]
    return out


def working(engine):
    out = [
        *carrying(),
        # A figure that pulls or turns moves what it has in its hands: the clip of the iron starts when its own does.
        *(rule(f"pull {n}", topic("pull"), [{"action": "play_clip", "target": f"name:Lever {n}", "clip": f"lever {n}"}], when=[own("unit", n)]) for n in range(1, len(LEVERS) + 1)),
        *(rule(f"press {n}", topic("pressed"), [{"action": "play_sound", "clip": "press", "at": at(x, 0.95, LEVER_Z + figures.LEVER["pivot"][2] + 0.75), "volume": 0.5, "pitch": pitch, "max_distance": 40}],
               when=[own("unit", n)]) for n, (x, pitch) in enumerate(zip(LEVERS, (1, 0.94, 1.05, 0.97, 1.09, 0.91)), 1)),
        *(rule(f"crank {n} {way}", topic("crank"),
               [{"action": "play_clip", "target": f"name:Crank {n}", "clip": f"crank {n} {way}"}, *keep("my:load", run=100)],
               when=[own("unit", n), own("lead", True), own("pose", "winch" if way == "up" else "unwind"), {"check": "data", "of": "my:load", "key": "dir", "value": way}])
          for n in range(1, len(HATCHES) + 1) for way in ("up", "down")),
        *(rule(f"a load goes {way}", "tick", [{"action": "set_velocity", "velocity": at(0, speed, 0)}, add("run", -1)], each="tag:hoist", when=[own("run", 0, ">"), own("dir", way)])
          for way, speed in (("up", 0.3), ("down", -0.3))),
        rule("up there", "tick", keep(dir="down"), each="tag:hoist", when=[own("dir", "up"), {"check": "position", "of": "self", "axis": "y", "op": ">", "value": HIGH}]),
        rule("down here", "tick", keep(dir="up"), each="tag:hoist", when=[own("dir", "down"), {"check": "position", "of": "self", "axis": "y", "op": "<", "value": LOW}]),
        *(rule(f"turn {way}", topic("crank"), keep(pose=pose, pose_at_work=pose),
               when=[AT_WORK, own("pose", pose, "!="), {"check": "data", "of": "my:load", "key": "dir", "value": way}])
          for way, pose in (("up", "winch"), ("down", "unwind"))),
        # One after the other says something, and the other two listen.
        *(rule(f"your turn: {says}", topic("said"), [*keep("my:next", pose=says), *keep(pose="listen")],
               when=[AT_WORK, own("pose", "listen", "!="), {"check": "data", "of": "my:next", "key": "says", "value": says},
                     {"check": "data", "of": "my:next", "key": "mode", "value": "work"}, {"check": "data", "of": "my:next", "key": "pose", "value": "listen"}])
          for says in ("talk", "explain")),
        # Back to one's place, a look at what there is to do, and on.
        rule("back to one's place", topic("now"), [go("my:place", 1.1, "back", 0.12)], when=now("resume", "work", own("job", "carry", "!="), own("job", "sweep", "!="))),
        rule("at one's place", topic("back"), [*keep(doing="view"), *later(35, "begin")], when=[AT_WORK]),
        rule("look at the work", "tick", [look_at("my:view")], each=ALL, when=[own("doing", "view")]),
        rule("carry on", topic("now"), later(1, "go"), when=now("resume", "work", own("job", "carry"))),
        rule("a broom lies there", topic("now"), [go("my:broom", 1.1, "a broom", 0.6)], when=now("resume", "work", own("job", "sweep"), holds(False))),
        rule("stoop for it", topic("a broom"), [*keep(pose="stoop"), *later(35, "pick up")], when=[AT_WORK]),
        rule("sweep on", topic("now"), keep(upper="sweep", behavior_tree="sweeping"), when=now("resume", "work", own("job", "sweep"), holds())),
        # Whoever has no way there tries again, because heaps are cleared and doors open.
        rule("no way to work", topic("no_way"), [*LONG_STEPS, *later(150, "resume")], when=[AT_WORK, own("job", "sweep", "!=")]),
        rule("up again", topic("risen"), [*keep(pose="-", doing="-"), *LONG_STEPS, *later(25, "resume")], when=[AT_WORK]),
        *(rule(f"up again, to the door, {mode}", topic("risen"), [*LONG_STEPS, *keep(mode="leave", pose="-", doing="-", upper="-"), *later(5, "run")], when=[own("mode", mode)]) for mode in ("leave", "door", "guide", "fallen", "help")),
        rule("on firm ground", {"event": "every", "ticks": 20}, [put("self", "rigid_body", step_height=STEP), put("self", "collider", mask=EVERYTHING), *keep(climbs=False, stuck=0)], each=ALL,
             when=[own("climbs", True), STANDS, {"check": "has_way", "of": "self", "to": "tag:outside", "within": 3.6},
                   {"check": "position", "of": "self", "axis": "y", "op": "<", "value": 0.1}]),
    ]
    # Whoever lies pinned or has tried often enough wriggles out: until firm ground, racks and crates don't hold them any more.
    out += [rule("pinned", {"event": "every", "ticks": 60}, [*keep(climbs=True), add("stuck", 1)], each=ALL, when=[{"check": "animating", "of": "self", "name": "down"}]),
            rule("wriggles out", {"event": "every", "ticks": 20}, [put("self", "collider", mask=EVERYTHING - LOOSE), *keep(stuck=0)], each=ALL, when=[own("stuck", TRIES, ">=")])]
    for pose in ("lever", "winch", "unwind", "talk", "explain", "listen"):
        out.append(rule(f"begin: {pose}", topic("now"), keep(pose=pose, doing="-"), when=now("begin", "work", own("pose_at_work", pose))))
    for n in range(1, len(SWEEPS) + 1):
        sweeper, stick = engine.ids[f"Sweeper {n}"], f"id:{engine.ids[f'Broom {n}']}"
        out.append(rule(f"pick up broom {n}", topic("now"), [
            put(stick, "rigid_body", is_kinematic=True), put(stick, "collider", is_trigger=True), put(stick, "follow", entity=sweeper, **in_hand(SWEEPERS[n - 1])),
            *keep(pose="-"), *later(30, "resume")], when=now("pick up", "work", own("unit", n))))
    return out


ON_THEIR_FEET = [{"check": "animating", "of": "self", "name": name, "negate": True} for name in ("down", "up", "air")]
STOP = [{"action": "stop_going"}, *keep(pose="-", doing="-", upper="-", head="-", behavior_tree="resting")]
FLINCH = {"action": "set_state", "state": "flinch", "seconds": 0.07}


def phase(name, *more):
    return [own("phase", name), *more]


def due(key):
    """`clock` counts the ticks of a phase, and `key` in the data of everybody says how many it is for them."""
    return {"check": "data", "of": "self", "key": "clock", "op": "==", "value_of": key}


def fright():
    """Whoever is near when a wall is struck ducks, turns to it, steps back, and after a while goes on."""
    return [
        *(rule(f"a blow nearby, pace {pace}", topic("struck"), [*keep(mode="fright"), *later(FRIGHT[pace], "startle")], each=ALL,
               when=[AT_WORK, own("pace", pace), {"check": "near", "of": "self", "to": PLAYER, "within": 6}]) for pace in range(len(PACES))),
        rule("another blow", topic("struck"), later(5, "startle"), each=ALL, when=[own("mode", "fright"), own("then", "calm")]),
        rule("duck", topic("now"), [FLINCH], when=now("startle", "fright", *ON_THEIR_FEET)),
        rule("startle", topic("now"), [*STOP, *later(42, "dare")], when=now("startle", "fright")),
        *(rule(f"dare to look, {how}", topic("now"), [*keep(upper=how), *later(80, "enough")], when=now("dare", "fright", own("dares", how))) for how in ("look", "peer")),
        rule("step back", "tick", [{"action": "move_away", "to": PLAYER, "speed": 0.8, "acceleration": 4}], each=ALL,
             when=[own("mode", "fright"), own("then", "enough"), STANDS, {"check": "near", "of": "self", "to": PLAYER, "within": 5}]),
        rule("look there", "tick", [look_at(PLAYER, 300)], each=ALL, when=[own("mode", "fright"), own("then", "startle", "!=")]),
        rule("enough", topic("now"), [{"action": "stop_going"}, *later(170, "calm")], when=now("enough", "fright")),
        rule("calm again", topic("now"), [*keep(mode="work", upper="-"), *later(20, "resume")], when=now("calm", "fright")),
    ]


def sounding():
    """The horn: it is heard, its lamps turn, and the side door opens. The lamps turn until everybody is out."""
    beams = [put("tag:horn beam", "light", intensity=BEAM), put("tag:horn glass", "mesh_renderer", material_slug="horn glass lit"),
             put("tag:lamp", "light", intensity=DIM), put("tag:lamp", "mesh_renderer", material_slug="lamp glass dim")]
    dark = [put("tag:horn beam", "light", intensity=0), put("tag:horn glass", "mesh_renderer", material_slug="horn glass"),
            put("tag:lamp", "light", intensity=BRIGHT), put("tag:lamp", "mesh_renderer", material_slug="lamp glass")]
    return [
        rule("the horn", pressed("horn"), [{"action": "play_sound", "clip": "horn", "at": at(0, 5, -10.5), "volume": 8, "max_distance": 120}, *beams,
                                           *({"action": "play_clip", "target": f"name:Horn {name} turn", "clip": f"horn {name} turns"} for name in HORNS),
                                           {"action": "play_clip", "target": "name:Side door", "clip": "side door opens"},
                                           {"action": "play_sound", "clip": "door", "at": at(10, 2, SIDE_DOOR), "volume": 4, "max_distance": 40},
                                           {"action": "raise", "topic": "horn"}, *keep("name:Story", state="horn")], when=[story("state", "work")]),
        *(rule(f"the horn is quiet, {why}", topic(why), [*dark, *({"action": "stop_clip", "target": f"name:Horn {name} turn"} for name in HORNS)]) for why in ("empty", "clear")),
    ]


def leaving():
    gone = {"east": ("x", ">", THROUGH), "south": ("z", "<", -THROUGH)}
    out = [
        rule("a clock for everybody", "tick", [add("clock", 1)], each=ALL, when=[own("phase", "-", "!=")]),
        # They look up to the horn first, then those whose hands are free turn to it, and each understands it in their own time.
        rule("the horn reaches them", topic("horn"), keep(mode="leave", then="-", wait=0, phase="hears", clock=0), each=ALL, when=[own("job", "watch", "!=")]),
        rule("look up", "tick", keep(head="heed"), each=ALL, when=phase("hears", due("hears"))),
        rule("stop working", "tick", [{"action": "stop_going"}, *keep(pose="-", doing="-", behavior_tree="resting")], each=ALL,
             when=phase("hears", due("hears"), own("job", "sweep", "!="), holds(False))),
        rule("turn to the horn", "tick", [look_at("name:Horn hall", 200)], each=ALL, when=phase("hears", own("head", "heed"), holds(False), STANDS)),
        rule("it dawns on them", "tick", [*keep(phase="-"), *later(1, "leave")], each=ALL, when=phase("hears", due("late"))),
        # Whoever stands with a crate where it belongs or where it has just been puts it there, everybody else down in front of
        # them. In front of a rack that would be under its lowest shelf, and the crate would lift the rack. A broom just falls.
        # On an even leg it is in their hands because they have just taken it: what `t0` fetched stood at `t5`, `t2` at `t7`…
        *(rule(f"put it there {k}: {place}", topic("now"), [{"action": "let_go", "to": f"my:t{place}", "within": 1.6, "seconds": 0.35}, *keep(doing="put")],
               when=now("leave", "leave", own("job", "carry"), own("leg", k), own("doing", "put", "!="), holds(), {"check": "near", "of": "self", "to": f"my:t{place}", "within": IN_REACH[ROUND_TRIP[place]]}))
          for k in range(8) for place in ((k, (k + 4) % 8) if k % 2 else ((k + 5) % 8,))),
        rule("put it down", topic("now"), [{"action": "let_go", "to": "self", "at": at(0, CRATE / 2 + 0.01, -0.62)}],
             when=now("leave", "leave", own("job", "carry"), own("doing", "put", "!="), holds())),
        rule("drop it", topic("now"), [{"action": "let_go"}], when=now("leave", "leave", own("job", "sweep"))),
        *(rule(f"leave with {what}", topic("now"), [*STOP, *later(ticks, "run")], when=now("leave", "leave", holds(yes))) for what, yes, ticks in (("full hands", True, 26), ("free hands", False, 4))),
        *(rule(f"run, pace {pace}", topic("now"), [go("tag:outside", speed, "safe", 3.6), *keep(phase="runs", clock=0)], when=now("run", "leave", own("pace", pace), own("knows", False))) for pace, speed in enumerate(PACES)),
        rule("look over the shoulder", "tick", [{"action": "set_state", "layer": "head", "state": "glance", "seconds": 0.12}], each=ALL, when=phase("runs", due("back"), STANDS)),
        rule("no way out", topic("no_way"), [*LONG_STEPS, *later(20, "run")], when=[own("mode", "leave")]),
        # Outside, everybody has a place of their own on either side.
        *(rule(f"through the gate, {side}", "tick", [*keep(mode="out", phase="-", then="-", wait=0), go(f"my:{side}", PACES[1], "out here", 0.5)], each=ALL,
               when=[own("mode", "leave"), {"check": "position", "of": "self", "axis": axis, "op": op, "value": value}]) for side, (axis, op, value) in gone.items()),
        *(rule(f"turn round, {topic_}", topic(topic_), [*keep(doing="mill"), *later(55, "wait")], when=[own("mode", "out")]) for topic_ in ("out here", "no_way")),
        rule("look at the mill", "tick", [look_at("name:Story", 200)], each=ALL, when=[own("doing", "mill")]),
        *(rule(f"wait: {pose}", topic("now"), keep(doing="-", pose=pose), when=now("wait", "out", own("after", pose))) for pose in ("pant", "point", "listen", "-")),
        rule("wait: a hand on the breast", topic("now"), keep(doing="-", upper="look"), when=now("wait", "out", own("after", "hand"))),
        rule("wait: look up at it", topic("now"), keep(doing="-", head="heed"), when=now("wait", "out", own("after", "up"))),
        # Those who come back begin where they stopped.
        rule("all clear", pressed("clear"), [{"action": "raise", "topic": "clear"}, *keep("name:Story", state="work")], when=[story("state", "work", "!=")]),
        *(rule(f"come back, pace {pace}", topic("clear"), [*STOP, *keep(mode="work", phase="-"), *later(LATE[pace][0], "resume")], each=ALL, when=[own("pace", pace)]) for pace in range(len(PACES))),
    ]
    return out


def blocked():
    """What the porch does to those who are on their way to it when it comes down, and what the foreman does before and after."""
    close = [{"check": "near", "of": "self", "to": "name:Main door", "within": 6}, {"check": "position", "of": "self", "axis": "z", "op": ">", "value": -9.8}]
    at_the_door = own("mode", "door")
    return [
        rule("run to the door they know", topic("now"), [go("name:The door they know", PACES[2], "at the door", 1.3), *keep(phase="runs", clock=0)], when=now("run", "leave", own("knows", True))),
        *(rule(f"at the door they know, {what}", topic("at the door"), [*STOP, *keep(knows=False, **mode), *later(ticks, then)], when=[own("mode", "leave"), story("door", what)])
          for what, mode, ticks, then in (("open", {}, 1, "run"), ("blocked", {"mode": "door", "phase": "-"}, 20, "stare"))),
        rule("no way to the door they know", topic("no_way"), keep(knows=False), when=[own("mode", "leave")]),
        rule("the door comes down", topic("crash"), [*STOP, *keep(mode="door", phase="-"), *later(12, "startle")], each=ALL, when=[own("mode", "leave"), *close]),
        rule("duck at the door", topic("now"), [FLINCH, *later(45, "stare")], when=now("startle", "door", *ON_THEIR_FEET)),
        rule("no way there", "tick", [look_at("name:Main door", 300)], each=ALL, when=[at_the_door]),
        rule("a hand on the breast", topic("now"), [*keep(upper="look"), *later(50, "turn round")], when=now("stare", "door")),
        rule("turn round", topic("now"), [*STOP, *keep(mode="leave"), *later(4, "run")], when=now("turn round", "door")),
        # The foreman stands by the door and shows the way out, then away from it, and goes when nearly everybody has gone.
        rule("this way", topic("horn"), [*keep(mode="guide", pose="-", upper="beckon", phase="guides", clock=0)], each=ALL, when=[own("job", "watch")]),
        rule("not this way", topic("crash"), [FLINCH, *keep(upper="-"), *later(50, "stand")], each=ALL, when=[own("mode", "guide")]),
        rule("before the door", topic("now"), [go("name:Before the door", 1.6, "posted", 0.3)], when=now("stand", "guide")),
        rule("turn to the hall", topic("posted"), [*keep(doing="hall"), *later(30, "show")], when=[own("mode", "guide")]),
        rule("face the hall", "tick", [look_at("name:Story", 240)], each=ALL, when=[own("doing", "hall")]),
        rule("show the other way", topic("now"), keep(pose="turn away"), when=now("show", "guide")),
        *(rule(f"the last one goes, {why}", {"event": "every", "ticks": 10}, [*STOP, *keep(mode="leave", phase="-"), *later(12, "run")], each=ALL, when=[own("mode", "guide"), check])
          for why, check in (("all are out", story("inside", 1, "<=")), ("it takes too long", own("clock", 1500, ">")))),
    ]


def helping():
    """One falls on the way out, and one comes back and helps them up. Nobody waits for ever: after six seconds whoever fell
    gets up alone."""
    mine = {"check": "near", "of": "self", "to": "my:friend", "within": 2.5}
    fallen, helper = own("mode", "fallen"), own("mode", "help")
    back = [*keep(mode="leave", phase="-"), *later(3, "run")]
    return [
        rule("trip", "tick", [{"action": "stop_going"}, {"action": "set_state", "state": "trip", "seconds": 0.06}, *keep(mode="fallen", falls=False, phase="-"), *later(360, "alone"),
                              {"action": "raise", "topic": "fell"}], each=f"name:{FALLS}",
             when=[own("mode", "leave"), own("falls", True), STANDS, {"check": "position", "of": "self", "axis": "x", "op": ">", "value": FALLS_AT}]),
        *(rule(f"come back to help, {mode}", topic("fell"), [{"action": "stop_going"}, *keep(mode="help", phase="-", pose="-", doing="-"), *later(14, "go there")], each=f"name:{HELPS}",
               when=[own("mode", mode), {"check": "position", "of": "self", "axis": "x", "op": ">", "value": 6}]) for mode in ("leave", "out")),
        rule("back to them", topic("now"), [go("my:friend", 2.6, "with them", figures.APART)], when=now("go there", "help")),
        rule("bend down", topic("with them"), [{"action": "stop_going"}, *keep(doing="friend"), *later(16, "a hand")], when=[helper]),
        rule("look at each other", "tick", [look_at("my:friend", 300)], each=f"name:{HELPS}", when=[own("doing", "friend")]),
        rule("look up at them", "tick", [look_at("my:friend", 140)], each=f"name:{FALLS}", when=[fallen, mine]),
        rule("a hand", topic("now"), [{"action": "set_state", "state": "help", "seconds": 0.1}, {"action": "set_state", "target": "my:friend", "state": "helped", "seconds": 0.1},
                                      *keep("my:friend", wait=round(figures.HELP_SECONDS * 60) + 6, then="up"), *later(round(figures.HELP_SECONDS * 60) + 12, "up")], when=now("a hand", "help")),
        rule("up alone", topic("now"), [{"action": "set_state", "state": "helped", "seconds": 0.1}, *later(round(figures.HELP_SECONDS * 60) + 6, "up")], when=now("alone", "fallen")),
        *(rule(f"on, {mode}", topic("now"), [*keep(doing="-"), *back], when=now("up", mode)) for mode in ("fallen", "help")),
        rule("no way to them", topic("no_way"), [*keep(doing="-"), *back], when=[helper]),
    ]


REFUSED = {"action": "play_sound", "target": PLAYER, "clip": "press", "pitch": 0.6}


def lock():
    """No charge goes off while anybody is in the mill or near its walls. It is asked twice: by counting every 10 ticks,
    and by the zone that knows who touches it now."""
    inside = [{"check": "position", "of": "self", "axis": axis, "op": op, "value": side * 10} for axis in "xz" for op, side in ((">", -1), ("<", 1))]
    near = [{"check": "position", "of": "self", "axis": axis, "op": op, "value": side * DANGER} for axis in "xz" for op, side in ((">", -1), ("<", 1))]
    often = {"event": "every", "ticks": 10}
    return [
        rule("count anew", often, keep("name:Story", inside=0, near=0, you="")),
        rule("count who is inside", often, [add("inside", 1, "name:Story")], each=ALL, when=inside),
        rule("count who is near", often, [add("near", 1, "name:Story")], each=ALL, when=near),
        rule("all are out", "tick", [*keep("name:Story", state="empty"), {"action": "raise", "topic": "empty"}], when=[story("state", "horn"), story("inside", 0), {"check": "tick", "op": ">", "value": 20}]),
        rule("it is locked", often, keep("name:Story", lock="locked"), when=[story("near", 0, ">")]),
        rule("it is you", often, keep("name:Story", you="You are too near yourself."), when=[story("near", 0), {"check": "touching", "of": "name:Danger", "to": PLAYER}]),
        *(rule(f"it is locked: {whom}", "tick", keep("name:Story", lock="locked"), when=[story("lock", "open"), {"check": "touching", "of": "name:Danger", "to": whom}]) for whom in (ALL, PLAYER)),
        rule("it is open", often, keep("name:Story", lock="open"), when=NOBODY_NEAR),
        rule("fire", pressed("fire"), [{"action": "set_data", "target": "tag:charge", "key": "lit", "value": True}, *keep("name:Story", said="The charges are lit")], when=NOBODY_NEAR),
        rule("not now", pressed("fire"), [REFUSED, *keep("name:Story", said="Not yet")], when=[story("near", 0, ">")]),
        rule("not with you here", pressed("fire"), [REFUSED, *keep("name:Story", said="Not yet")], when=[story("near", 0), {"check": "touching", "of": "name:Danger", "to": PLAYER}]),
        rule("burn", "tick", [add("fuse", -1)], each="tag:charge", when=[own("lit", True), *NOBODY_NEAR]),
        rule("bang", "tick", [{"action": "explode", "radius": 3, "power": 9000}, {"action": "despawn"}], each="tag:charge", when=[own("lit", True), own("fuse", 0, "<="), *NOBODY_NEAR]),
    ]


def playing():
    walk = {"action": "drive", "speed": 3.2, "x_input": "side", "z_input": "ahead", "facing": "name:Eye"}
    return [
        rule("weight", "start", [{"action": "set_collapse", "on": True}]),
        # Everybody counts down on their own.
        rule("time is up", "tick", [{"action": "raise", "topic": "now"}], each=ALL, when=[own("wait", 1)]),
        rule("wait a tick", "tick", [add("wait", -1)], each=ALL, when=[own("wait", 0, ">")]),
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
        rule("rubble", pressed("rubble"), [{"action": "explode", "radius": 0.6, "power": 1200, "pieces": True, "at": at(x, y, z)} for x, z in POSTS for y in (0.6, 1.6, 2.6)] + [*keep("name:Story", door="blocked"), {"action": "raise", "topic": "crash"}],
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
    thing("Story", data={"state": "work", "inside": 40, "near": 40, "lock": "locked", "door": "open", "you": "", "said": ""}),
    # Whatever touches it is near the walls. It is as high as the tower.
    thing("Danger", (0, 12, 0), collider={"shape": {"Box": {"half_extents": at(DANGER, 13, DANGER)}}, "is_trigger": True}),
    thing("Below the porch", (0, 1.6, -11.1), collider={"shape": {"Box": {"half_extents": at(2.6, 1.5, 1.6)}}, "is_trigger": True}),
    thing("Main door", (0, 1.2, -10.4)),
    thing("Before the door", (1.1, 0, -7.6)),
    thing("The door they know", (-0.8, 0, -8.0)),
    *(thing(f"Outside {n}", (x, 0, z), tag="outside") for n, (x, z) in enumerate(OUTSIDE, 1)),
]
INTERFACE = [
    element("Board", kind="panel", x=24, y=24, arrange="column", gap=4, background="panel", padding=16, radius=12),
    element("Inside", "Board", kind="text", size=34, bold=True, text="People in the mill: {Story.inside}"),
    element("Lock", "Board", kind="text", size=26, color="muted", text="Charges {Story.lock}. People near: {Story.near}. {Story.you} {Story.said}"),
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


def clips(ids):
    """The iron that moves with the hands, with the same curves as the figures have."""
    out = [clip("side door opens", 1.6, (ids["Side door"], "position.z", [(0, CLOSED), (0.3, CLOSED + 0.12), (1.55, OPEN), (1.6, OPEN)]), autoplay=False),
           clip("swing", 0.33, (ids["Arm"], "rotation.pitch", [(0, 0), (0.1, -63), (0.33, 0)]), autoplay=False),
           *(clip(f"horn {name} turns", ROUND, (ids[f"Horn {name} turn"], "rotation.yaw", [(0, 0), (ROUND, 360)]), autoplay=False, looping=True) for name in HORNS),
           clip("shaft", 2.4, (ids["Shaft"], "rotation.roll", [(0, 0), (2.4, 360)]), looping=True)]
    lever, ram, seconds = [], [], figures.LEVER_SECONDS
    away, pulled = figures.LEVER["away"], figures.LEVER["pulled"]
    for k in range(33):
        angle = figures.lever_angle(k / 32)
        lever.append((seconds * k / 32, -angle))
        ram.append((seconds * k / 32, RAM - 0.52 * (angle - away) / (pulled - away)))
    for n in range(1, len(LEVERS) + 1):
        out.append(clip(f"lever {n}", seconds, (ids[f"Lever {n}"], "rotation.pitch", lever), (ids[f"Press {n} ram"], "position.y", ram), autoplay=False))
    for n in range(1, len(HATCHES) + 1):
        for way, turn in (("up", 360), ("down", -360)):
            out.append(clip(f"crank {n} {way}", figures.WINCH_SECONDS, (ids[f"Crank {n}"], "rotation.roll", [(0, 0), (figures.WINCH_SECONDS, turn)]), autoplay=False))
    return out


def main(binary):
    rng = random.Random(SEED)
    engine = Engine(binary, "--project", HERE)
    call = engine.call
    for material in mill.MATERIALS:
        call("voxel.set_material", **material)
    for name, _, _ in figures.PEOPLE:
        call("project.import_mesh", path=f"figures/{name}.glb")
    call("animator.set_machine", machine=MACHINE)
    call("material.set", name="lamp glass", color={"r": 1, "g": 0.86, "b": 0.62}, glow={"r": 6, "g": 4.4, "b": 2.6})
    call("material.set", name="lamp glass dim", color={"r": 1, "g": 0.80, "b": 0.5}, glow={"r": 2, "g": 1.2, "b": 0.5})
    call("material.set", name="horn glass", color={"r": 0.30, "g": 0.03, "b": 0.02}, roughness=0.2)
    call("material.set", name="horn glass lit", color={"r": 1, "g": 0.2, "b": 0.1}, glow={"r": 6, "g": 0.12, "b": 0.04})
    call("render.set_air", **AIR)
    call("render.set_post_fx", config=PICTURE)
    for name, seconds in script("make_sounds", "make_sounds.py").main(os.path.join(HERE, "sounds")).items():
        call("audio.set_clip", name=name, path=f"sounds/{name}.wav", seconds=seconds)

    whole = {building["name"]: building for building in mill.BUILDINGS}
    engine.volume(**{**whole["Yard"], "recipe": yard()})
    made = engine.volume(**{**whole["Mill"], "recipe": hall()})
    for part in porch():
        engine.volume(**part)
    call("world.set_component", entity_id=engine.ids["Porch"], component="rigid_body", value={"friction": 0.7})
    for n, (x, z) in enumerate(RACKS, 1):
        engine.volume(name=f"Rack {n}", tag="rack", size=RACK_SIZE, position=rounded(x - 1.2, 0, z - 0.25), grounded=False, recipe=RACK)
        call("world.set_component", entity_id=engine.ids[f"Rack {n}"], component="rigid_body", value={"mass": 100, "friction": 0.6})
        call("world.set_component", entity_id=engine.ids[f"Rack {n}"], component="collider", value={"group": LOOSE})
    markers, crowd, crates, brooms = people(rng)
    fields = [{**field, "data": {**field.get("data", {}), "sound_material": "soil"}} for field in mill.FIELDS]
    things = [SUN, *fields, *DOOR, *(part for n, (x, z) in enumerate(LAMPS, 1) for part in lamp(n, x, z)), *(part for name, place in HORNS.items() for part in horn(name, *place)), *CHARGES, *(part for n, (x, z) in enumerate(CARTS, 1) for part in cart(n, x, z)), *crates, *loose_crates(rng),
              *(part for n, x in enumerate(LEVERS, 1) for part in press(n, x)), *shaft(),
              *(part for n, (x, z) in enumerate(HATCHES, 1) for part in winch(n, x, z)), *brooms, *markers, *crowd, *CAST, *INTERFACE]
    for one in things:
        engine.spawn(one)
    for n in range(1, len(LAMPS) + 1):
        lamp_id = engine.ids[f"Lamp {n}"]
        call("world.set_joint", entity_id=lamp_id, body_a=lamp_id, kind="ball", anchor_a=at(0, CORD, 0))
    for n in range(1, len(SWEEPS) + 1):
        call("world.set_component", entity_id=engine.ids[f"Broom {n}"], component="follow", value={"entity": engine.ids[f"Sweeper {n}"], **in_hand(SWEEPERS[n - 1])})
    for n in range(1, len(TALKS) + 1):
        for one, other in ("ab", "bc", "ca"):
            call("world.set_data", entity_id=engine.ids[f"Talker {n}{one}"], key="next", value=engine.ids[f"Talker {n}{other}"])
    for one, other in ((FALLS, HELPS), (HELPS, FALLS)):
        call("world.set_data", entity_id=engine.ids[one], key="friend", value=engine.ids[other])
    call("world.set_data", entity_id=engine.ids[FALLS], key="falls", value=True)
    for one in clips(engine.ids):
        call("media.add_clip", clip=one)
    for tree in trees():
        call("ai.register_bt", tree=tree)
    call("ai.set_ground", **GROUND)
    call("sim.set_controls", controls=[{"input": name, "control": control, "value": value} for name, control, value in CONTROLS])
    rules = [*playing(), *working(engine), *fright(), *sounding(), *leaving(), *blocked(), *helping(), *lock()]
    for one in rules:
        call("logic.add_rule", rule=one)
    with open(GAME, "w") as file:
        json.dump(call("scene.save", name="millhands")["scene"], file, indent=1)
        file.write("\n")
    found = call("voxel.check", entity_id=engine.ids["Mill"])
    print(f"{len(crowd)} people, {len(things)} things, {len(rules)} rules, {made['voxels']:,} voxels, the most loaded joint {found['peak_percent']} %, stands: {found['stands']}")
    print(f"{os.path.getsize(GAME) / 1024:.0f} KB")
    engine.end()


if __name__ == "__main__":
    main(sys.argv[1])
