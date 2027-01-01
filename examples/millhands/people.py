#!/usr/bin/env python3
"""The people of the mill, for the build.py of any game: forty at work or fewer, what they work with, the horns that send
them out, and the ways that they take.

    people = script("people", "..", "millhands", "people.py")       # like every other script of the examples
    shift = people.Shift(seed=1871, carts=[…], racks=[…], …)        # what stands where in this building
    shift.prepare(call, HERE)                                       # figures, sounds, the machine of their movements
    shift.build(engine)                                             # everything that is theirs, and their rules

`engine` is what every build.py of the examples has: `call(method, **params)`, `spawn(thing)`, `volume(**volume)`, and the
numbers of the entities by name in `ids`. The game itself spawns its player, called "Player".

A game tells the people what happens by raising a topic:

    struck      somebody hit something: whoever is near the player and at work is startled
    crash       the door that they know is blocked, see `door_blocked`

and it reads what they do from the data of the entity "Shift", or hears it as a topic:

    state       "work", "horn" from the horn until everybody is out, then "empty". The topics "horn", "empty" and "clear"
    inside      how many are within the walls
    near        how many are so near that nothing may be blown up. `NOBODY_NEAR` holds if there is nobody, nor the player
"""

import copy
import importlib.util
import json
import math
import os
import random
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SECOND = 1_000_000_000


def script(name, *path):
    """Another script of the examples, to use its parts."""
    found = importlib.util.spec_from_file_location(name, os.path.join(HERE, *path))
    module = importlib.util.module_from_spec(found)
    found.loader.exec_module(module)
    return module


figures = script("make_figures", "make_figures.py")


# ------------------------------------------------------------------------------------------------------------- helpers

def at(x, y, z):
    return {"x": x, "y": y, "z": z}


def box(low, size):
    return {"min": at(*low), "size": at(*size)}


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


def entity(name):
    """In the data of a thing: the number of this entity."""
    return {"entity": name}


def settled(thing, ids):
    """`thing` with the numbers of the entities that its data name."""
    if "data" not in thing:
        return thing
    return {**thing, "data": {key: ids[value["entity"]] if isinstance(value, dict) and set(value) == {"entity"} else value for key, value in thing["data"].items()}}


# ----------------------------------------------------------------------------------------------------------- the horns

# Beside each horn hangs a lamp of red glass with two beams that turn while it sounds and until everybody is out, so that the
# horn is seen as well as heard.
RED, BEAM = colour(1.0, 0.03, 0.01), 180
BEAMS = {"kind": "spot", "intensity": 0, "range": 17, "color": RED, "spot_angle_deg": 40}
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

# Racks and crates are in a group of their own. Whoever has tried so many times to get out from among them isn't held by them any more.
EVERYTHING, ANYBODY, LOOSE, TRIES = 0xFFFFFFFF, 1, 2, 3
THEIRS = ("crate", "broom", "horn", "hoist", "theirs")  # The tags of what can wait in a cellar.
CRATE = 0.35


def crate(rng, name, position, **more):
    shade = rng.uniform(0.8, 1.05)
    out = block(name, position, (CRATE,) * 3, tag="crate", mass=10, sound="timber",
                color=colour(*(round(part * shade, 3) for part in (0.50, 0.35, 0.19))), **more)
    out["components"]["collider"]["group"] = LOOSE
    return out


BED = 0.8  # Carts are 3.2 m long along x. Their beds are at this height, with two rows of six crates.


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


# Racks of timber that stand loose, 2.4 m along x. Their place is the middle of the back.
RACK_SIZE = at(2.4, 2.2, 0.5)
RACK = {"params": {"wide": 2.4, "high": 2.2, "deep": 0.5, "post": 0.1}, "steps": [
    *({"do": "fill", "material": "timber", "box": box((x, 0, z), ("post", "high", "post"))}
      for x in (0, "wide - post") for z in (0, "deep - post")),
    {"do": "repeat", "count": 4, "offset": at(0, 0.6, 0), "steps": [
        {"do": "fill", "material": "timber", "box": box((0, 0.2, 0), ("wide", "post", "deep"))}]}]}


def station(name, x, z, ahead=(0, 1), **more):
    """A place at which somebody stands and works, turned so that x is to their left and z ahead of them."""
    return thing(name, (x, 0, z), rotation=turned(math.degrees(math.atan2(*ahead))), **more)


RAM = 1.62  # How high the ram of a press hangs.
# Who works there. The levers and the cranks are made to measure.
PRESSERS = ["smith", "hand", "clerk", "packer", "stoker", "carter"]
WINDERS = [("carter", "clerk"), ("packer", "spinner"), ("smith", "stoker")]
SWEEPERS = ["weaver", "hand", "stoker", "spinner", "packer", "carter"]
FOREMAN = "clerk"


def press(n, x, lever_z, shaft_y, shaft_z):
    name, y, z = f"Press {n}", *figures.LEVER["pivot"][1:]
    lever, base = f"Lever {n}", (0.95, 0.75, 0.7)
    deep = z + 0.75  # Its middle, seen from whoever works there.
    return [
        station(name, x, lever_z, data={"stand": True}),
        block(f"{name} base", (0, base[1] / 2, deep), base, parent=name, solid=True, sound="cast iron", color=GREEN),
        *(block(f"{name} post {side}", (side * 0.36, 1.45, deep), (0.12, 1.4, 0.16), parent=name, color=GREEN) for side in (-1, 1)),
        block(f"{name} head", (0, 2.15, deep), (0.95, 0.24, 0.5), parent=name, color=GREEN),
        block(f"{name} table", (0, 0.79, deep), (0.5, 0.08, 0.42), parent=name, color=IRON),
        thing(f"{name} ram", (0, RAM, deep), parent=name),
        block(f"{name} rod", (0, 0.25, 0), (0.12, 0.7, 0.12), parent=f"{name} ram", mesh="cylinder", color=IRON),
        block(f"{name} stamp", (0, -0.12, 0), (0.38, 0.2, 0.34), parent=f"{name} ram", color=BRASS),
        # What the lever turns on, and the lever itself with a round grip.
        thing(f"{name} reach", parent=name, scale=SIZES[of(PRESSERS, n)]),
        block(f"{lever} foot", (0, 0.1, z), (0.24, 0.2, 0.3), parent=f"{name} reach", color=IRON),
        thing(lever, (0, y, z), parent=f"{name} reach", rotation=turned(-figures.LEVER["away"], "x")),
        block(f"{lever} bar", (0, 0.42, 0), (0.05, 0.84, 0.035), parent=lever, color=IRON),
        block(f"{lever} grip", (0, 0.93, 0), (0.045, 0.32, 0.045), parent=lever, mesh="cylinder", color=PALE),
        # A wheel on the shaft, one on the press and the belt around both.
        block(f"{name} wheel", (0.62, 1.55, deep), (0.56, 0.1, 0.56), parent=name, mesh="cylinder", rotation=turned(90, "z"), color=IRON),
        *(between(f"{name} belt {side}", (0.62, 1.55, deep + side * 0.28), (0.62, shaft_y, shaft_z - lever_z + side * 0.2), 0.03, parent=name, color=WOOD) for side in (-1, 1)),
    ]


def pull(x, z, ahead):
    """The lever that sounds the horn, made to measure for the foreman, who stands at (x, z). `ahead` is where it is from there."""
    name, y, z_ = "Horn lever", *figures.LEVER["pivot"][1:]
    return [
        station(f"{name} place", x, z, ahead),
        thing(f"{name} reach", parent=f"{name} place", scale=SIZES[FOREMAN]),
        block(f"{name} foot", (0, 0.1, z_), (0.24, 0.2, 0.3), parent=f"{name} reach", color=IRON),
        # What a game aims at, as wide and as high as the lever swings.
        thing(f"{name} box", (0, 0.65, z_), parent=f"{name} reach", tag="horn lever", collider={"shape": {"Box": {"half_extents": at(0.15, 0.65, 0.25)}}}),
        thing(name, (0, y, z_), parent=f"{name} reach", rotation=turned(-figures.LEVER["away"], "x")),
        block(f"{name} bar", (0, 0.42, 0), (0.05, 0.84, 0.035), parent=name, color=IRON),
        block(f"{name} grip", (0, 0.93, 0), (0.06, 0.32, 0.06), parent=name, mesh="cylinder", color=RED)]


def shaft(levers, y, z, long):
    """Turns by itself, about its own z: it lies along x, with its middle at x = 0."""
    out = [thing("Shaft bearing", (0, y, z), rotation=turned(90)), thing("Shaft", parent="Shaft bearing"),
           block("Shaft bar", (0, 0, 0), (0.09, long, 0.09), parent="Shaft", mesh="cylinder", rotation=turned(90, "x"), color=IRON)]
    for n, x in enumerate(levers, 1):
        # Seen from the shaft, x of the world is z.
        out.append(thing(f"Pulley {n}", (0, 0, x + 0.62), parent="Shaft"))
        out.append(block(f"Pulley {n} rim", (0, 0, 0), (0.42, 0.1, 0.42), parent=f"Pulley {n}", mesh="cylinder", rotation=turned(90, "x"), color=WOOD))
        out += [block(f"Pulley {n} spoke {k}", (0, 0, 0), (0.06, 0.40, 0.12), parent=f"Pulley {n}", rotation=turned(90 * k, "z"), color=PALE) for k in (0, 1)]
    return out


def of(those, n):
    """The n-th of them, counted from 1, and round again from the first."""
    return those[(n - 1) % len(those)]


ABREAST = 0.62  # Two people turn a winch, side by side.
LOW, HIGH = 0.42, 4.55  # How far down and up its load goes.


def winch(n, x, winch_z, hatch_z):
    """`winch_z` is where they stand. The load goes up through a hatch in the ceiling."""
    name, crank, load = f"Winch {n}", f"Crank {n}", f"Load {n}"
    _, y, z = figures.WINCH["axle"]
    size = sum(SIZES[who] for who in of(WINDERS, n)) / 2
    radius, up = figures.WINCH["radius"], hatch_z / size - winch_z / size
    pulley = 5.4  # Above the hatch, where nobody sees it.
    out = [
        station(name, x, winch_z, scale=size, collider={"shape": {"Box": {"half_extents": at(0.42, 0.55, 0.2)}}, "offset": at(0, 0.55, z)}, data={"sound_material": "timber"}),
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
BROOM_SHAPE = {"shape": {"Box": {"half_extents": at(0.17, BROOM_LONG / 2, 0.03)}}, "offset": at(0, BROOM_LONG / 2, 0)}


def in_hand(figure):
    return {"joint": "hand_r", "offset": rounded(*(SIZES[figure] * part for part in BROOM_AT)), "rotation": quat(BROOM_TURN), "carried": True}


def broom(n, x, z, lies=False):
    """It hangs on the right hand, or lies on the floor. Whoever lets go of it drops it."""
    name = f"Broom {n}"
    return [thing(name, (x, 0.05 if lies else 0.02, z), tag="broom", data={"sound_material": "timber"}, rotation=turned(90, "x") if lies else None,
                  rigid_body={"mass": 1.2, "friction": 0.6, "is_kinematic": not lies, "angular_damping": 1}, collider={**BROOM_SHAPE, "is_trigger": not lies}),
            block(f"{name} stick", (0, BROOM_LONG / 2, 0), (0.028, BROOM_LONG, 0.028), parent=name, mesh="cylinder", color=PALE),
            block(f"{name} head", (0, 0.10, 0), (0.34, 0.06, 0.05), parent=name, color=WOOD),
            block(f"{name} bristles", (0, 0.035, 0), (0.33, 0.09, 0.06), parent=name, color=ROPE)]


# ---------------------------------------------------------------------------------------------------------- the people

APART = 1.75  # Metres between two people who wait outside.
AROUND = 3.6  # So near to a place outside they are there.
WALK = 1.25
# How high a step may be: usually, and for whoever climbs out of a heap.
STEP, CLIMB = 0.35, 1.2
BESIDE = 0.85  # How near they come to what they take: half a rack, half a person, and one cell of the ground.
# From the feet to a place that is in reach: 1.1 m along the floor at the most, to the low shelf as to the other places.
IN_REACH = {"rack_a": 1.2, "rack_b": 1.5, "cart_a": 1.5, "cart_b": 1.5}
TAKE = 1.6  # From the shoulders to what they take.
# And to where they put it. The largest of them is 1.84 m from the low shelf with their feet just below ON_THE_FLOOR and as far away as IN_REACH lets them be.
PUT = 1.85
ON_THE_FLOOR = 0.4
ROUND_TRIP = ("cart_a", "rack_a", "cart_b", "rack_b", "rack_a", "cart_a", "rack_b", "cart_b")  # Where the eight legs of a carrier end.
# Metres in a second for four kinds of people when they have to get out: from a trot to a run.
PACES = (2.0, 2.4, 2.8, 3.2)
OFTEN = (0, 1, 1, 2, 2, 3)  # The paces, as often as there are such people.
FRIGHT = (14, 10, 7, 4)  # Ticks from a blow until they start.
LATE = ((55, 95), (35, 75), (22, 50), (12, 30))  # From and to how many ticks after the horn they go. Each has a number of their own.
AFTERWARDS = ("pant", "pant", "point", "hand", "up", "listen", "listen", "-")  # What they do outside.
# Two hear the horn last, over the noise of their winch. They run to the door that they know, whatever has happened there.
LAST = {"hears": 390, "late": 500, "pace": 2, "back": -1, "knows": True}


def habits(rng):
    """How quick somebody is, when they hear the horn and when they go, when they look back while they run (never, if that is
    negative), and what they do when they are out."""
    pace = rng.choice(OFTEN)
    late = rng.randint(*LATE[pace])
    return {"pace": pace, "hears": rng.randint(3, 16), "late": late, "back": rng.choice((-1, 30, 50, 75, 110)), "after": rng.choice(AFTERWARDS)}


def beyond(line, place):
    """How many metres (x, z) lies beyond a line like ("z", "<", -21.3)."""
    axis, op, value = line
    return (place["xz".index(axis)] - value) * (1 if op == ">" else -1)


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


def facing(x, z):
    """The rotation of a figure that looks in this direction."""
    return turned(round(math.degrees(math.atan2(-x, -z)), 2))


def person(rng, name, figure, x, z, ahead, job, **data):
    """`ahead` is the direction in which somebody looks at the start, as (x, z)."""
    pose = data.pop("pose", "-")
    shade = rng.uniform(0.86, 1.12)
    return thing(name, (x, 0, z), tag="person", rotation=facing(*ahead),
                 data={"job": job, "mode": "work", "pose": pose, "pose_at_work": pose, "upper": "-", "doing": "-", "wait": 0, "then": "-",
                       "head": "-", "phase": "-", "clock": 0, "knows": False, **habits(rng), **data},
                 collider={"shape": {"Capsule": {"radius": 0.25, "half_height": 0.65}}, "offset": at(0, 0.9, 0)},
                 rigid_body={"mass": 70, "fixed_rotation": True, "friction": 0.6, "step_height": STEP},
                 mesh_renderer={"mesh_asset": figure, "bounds_half_extents": at(0.6, 1, 0.6), "color": colour(*(round(shade * part, 3) for part in (1, 1, 1)))},
                 animator={"machine": "millhand", "playing": True, "state": "ground" if pose == "-" else pose,
                           "time_ns": data.get("moment", rng.randrange(SECOND)), "speed": 1})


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


def counted(key, value, op="=="):
    return {"check": "data", "of": "name:Shift", "key": key, "op": op, "value": value}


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
PLAYER = "name:Player"
NOBODY_NEAR = [counted("near", 0), *({"check": "touching", "of": "name:Danger", "to": whom, "negate": True} for whom in (ALL, PLAYER))]


def is_at(where, whom="self"):
    """`where` is (axis, operation, value), such as ("x", ">", 13)."""
    axis, op, value = where
    return {"check": "position", "of": whom, "axis": axis, "op": op, "value": value}


def door_blocked():
    """What a game does when something comes down in front of the door that they know."""
    return [*keep("name:Shift", door="blocked"), {"action": "raise", "topic": "crash"}]


def on_the_floor(shift, yes=True):
    """Whoever stands on a rack that has come down has their feet near a place and their shoulders too far above it."""
    return [{"check": "position", "of": "self", "axis": "y", "op": "<" if yes else ">=", "value": ON_THE_FLOOR}] if shift.racks_tip else []


def carrying(shift):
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
        reach = {"to": f"my:t{k}", "within": TAKE if fetches else PUT, "seconds": 0.35}
        out.append(rule(f"carry {k}: hands", topic("hands"), [{"action": "take" if fetches else "let_go", **reach}],
                        when=[AT_WORK, mine, leg, holds(not fetches), {"check": "near", "of": "self", "to": f"my:t{k}", "within": IN_REACH[spot]}, *on_the_floor(shift)]))
        done = [holds()] if fetches else []
        out.append(rule(f"carry {k}: done", topic("lifted"), [*([] if fetches else [{"action": "let_go"}]), *keep(leg=(k + 1) % 8, pose="-", doing="-"), *later(1, "go")],
                        when=[AT_WORK, mine, leg, own("doing", "-", "!="), *done]))
    out.append(rule("carry: missed", topic("lifted"), [*keep(pose="-", doing="-"), *later(30, "go")], when=[AT_WORK, mine, own("doing", "-", "!=")]))
    out += [rule(f"look at {spot}", "tick", [look_at(f"my:{spot}")], each=ALL, when=[own("doing", spot)]) for spot in ("cart_a", "cart_b", "rack_a", "rack_b")]
    return out


def working(shift, ids):
    out = [
        # Everybody counts down on their own.
        rule("time is up", "tick", [{"action": "raise", "topic": "now"}], each=ALL, when=[own("wait", 1)]),
        rule("wait a tick", "tick", [add("wait", -1)], each=ALL, when=[own("wait", 0, ">")]),
        *carrying(shift),
        # A figure that pulls or turns moves what it has in its hands: the clip of the iron starts when its own does.
        *(rule(f"pull {n}", topic("pull"), [{"action": "play_clip", "target": f"name:Lever {n}", "clip": f"lever {n}"}], when=[own("unit", n)]) for n in range(1, len(shift.levers) + 1)),
        *(rule(f"press {n}", topic("pressed"), [{"action": "play_sound", "clip": "press", "at": at(x, 0.95, shift.lever_z + figures.LEVER["pivot"][2] + 0.75), "volume": shift.press_volume, "pitch": pitch, "max_distance": 40}],
               when=[own("unit", n)]) for n, (x, pitch) in enumerate(zip(shift.levers, (1, 0.94, 1.05, 0.97, 1.09, 0.91)), 1)),
        *(rule(f"crank {n} {way}", topic("crank"),
               [{"action": "play_clip", "target": f"name:Crank {n}", "clip": f"crank {n} {way}"}, *keep("my:load", run=100)],
               when=[own("unit", n), own("lead", True), own("pose", "winch" if way == "up" else "unwind"), {"check": "data", "of": "my:load", "key": "dir", "value": way}])
          for n in range(1, len(shift.hatches) + 1) for way in ("up", "down")),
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
        # Not among racks that have tipped: one that holds somebody again who stands in it throws them down.
        *(rule(f"on firm ground{side}", {"event": "every", "ticks": 20}, [put("self", "rigid_body", step_height=STEP), put("self", "collider", mask=EVERYTHING), *keep(climbs=False, stuck=0)], each=ALL,
               when=[own("climbs", True), STANDS, {"check": "position", "of": "self", "axis": "y", "op": "<", "value": 0.1}, *beside,
                     {"check": "has_way", "of": "self", "to": "tag:outside", "within": AROUND}])  # Last, because it searches and the others only look.
          for side, beside in ([(f", {n}", [is_at(line)]) for n, line in enumerate(beside_the_racks(shift))] if shift.racks_tip else [("", [])])),
    ]
    # Whoever lies pinned or has tried often enough wriggles out: until firm ground, racks and crates don't hold them any more.
    out += [rule("pinned", {"event": "every", "ticks": 60}, [*keep(climbs=True), add("stuck", 1)], each=ALL, when=[{"check": "animating", "of": "self", "name": "down"}]),
            rule("wriggles out", {"event": "every", "ticks": 20}, [put("self", "collider", mask=EVERYTHING - LOOSE), *keep(stuck=0)], each=ALL, when=[own("stuck", TRIES, ">=")])]
    for pose in ("lever", "winch", "unwind", "talk", "explain", "listen"):
        out.append(rule(f"begin: {pose}", topic("now"), keep(pose=pose, doing="-"), when=now("begin", "work", own("pose_at_work", pose))))
    for n in range(1, len(shift.sweeps) + 1):
        sweeper, stick = ids[f"Sweeper {n}"], f"id:{ids[f'Broom {n}']}"
        out.append(rule(f"pick up broom {n}", topic("now"), [
            put(stick, "rigid_body", is_kinematic=True), put(stick, "collider", is_trigger=True), put(stick, "follow", entity=sweeper, **in_hand(of(SWEEPERS, n))),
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


def sounding(shift):
    """The horn: it is heard and its lamps turn, until everybody is out."""
    beams = [put("tag:horn beam", "light", intensity=BEAM), put("tag:horn glass", "mesh_renderer", material_slug="horn glass lit")]
    dark = [put("tag:horn beam", "light", intensity=0), put("tag:horn glass", "mesh_renderer", material_slug="horn glass")]
    return [
        rule("the horn", shift.horn_on, [{"action": "play_sound", "clip": "horn", "at": at(*shift.heard_from), "volume": 8, "max_distance": 120}, *beams,
                                           *({"action": "play_clip", "target": f"name:Horn {name} turn", "clip": f"horn {name} turns"} for name in shift.horns),
                                           {"action": "raise", "topic": "horn"}, *keep("name:Shift", state="horn"), *shift.with_horn], when=[counted("state", "work")]),
        *(rule(f"the horn is quiet, {why}", topic(why), [*dark, *({"action": "stop_clip", "target": f"name:Horn {name} turn"} for name in shift.horns), *shift.after_horn]) for why in ("empty", "clear")),
    ]


def pulling(shift):
    """The lever of the horn. The game raises "pull the horn lever" when the player pulls it, and the foreman does it if nobody
    else has when it is late."""
    event, late = shift.lever["late"]
    down, there, theirs = {"action": "raise", "topic": "the horn lever is down"}, go("name:Horn lever place", WALK, "at the horn lever", 0.12), own("mode", "signal")
    return [
        rule("a hand on the horn lever", topic("pull the horn lever"), [{"action": "play_clip", "target": "name:Horn lever", "clip": "horn lever, by hand"}, down], when=[counted("state", "work")]),
        rule("nobody pulls the horn lever", event, [*STOP, *keep(mode="signal", then="-", wait=0), there], each=ALL, when=[own("job", "watch"), own("mode", "signal", "!="), counted("state", "work"), *late]),
        rule("at the horn lever", topic("at the horn lever"), [*keep(doing="signal"), *later(20, "signal")], when=[theirs]),
        rule("look at the horn lever", "tick", [look_at("name:Horn lever")], each=ALL, when=[own("doing", "signal")]),
        rule("take the horn lever", topic("now"), keep(pose="lever"), when=now("signal", "signal")),
        rule("pull the horn lever", topic("pull"), [{"action": "play_clip", "target": "name:Horn lever", "clip": "horn lever"}], when=[theirs]),
        rule("the horn lever is down", topic("pressed"), [down], when=[theirs]),
        rule("up again, to the horn lever", topic("risen"), [*keep(pose="-", doing="-"), there], when=[theirs]),
        rule("no way to the horn lever", topic("no_way"), [down], when=[theirs]),  # They call out, and somebody else does it.
    ]


def beside_the_racks(shift):
    """Four lines around the place where racks lie once they have tipped. Whoever is past one of them is out of it."""
    (left, right), (front, back) = ((min(line), max(line)) for line in zip(*shift.racks))
    return ("x", "<", left - 1.6), ("x", ">", right + 1.6), ("z", "<", front - 0.7), ("z", ">", back + 2.6)


def tipping(shift):
    """A rack leans over slowly, so it would come to rest against whoever stands behind it. They go down, as after a hard
    blow, and get up by themselves. Racks and crates that lie around can still hold somebody who has a way and runs: after
    two seconds on the spot they climb with long steps, and after two more nothing loose holds them. Then from the beginning,
    because whom a rack doesn't hold can't climb over it either."""
    event, tips = shift.racks_tip
    (left, right), (front, back) = ((min(line), max(line)) for line in zip(*shift.racks))
    among = [is_at(line) for line in (("x", ">", left - 1.5), ("x", "<", right + 1.5), ("z", ">", front + 0.2), ("z", "<", back + 1.6))]
    return [rule("a rack comes down on them", event, [{"action": "stop_going"}, {"action": "let_go"}, {"action": "set_state", "state": "down", "seconds": 0.1},
                                                      put("self", "collider", mask=EVERYTHING - LOOSE), *keep(climbs=True)], each=ALL,
                 when=[AT_WORK, *tips, *among, {"check": "animating", "of": "self", "name": "down", "negate": True}]),
            rule("gets on", {"event": "every", "ticks": 20}, keep(wedged=0), each=ALL, when=[own("wedged", 0, ">"), {"check": "speed", "of": "self", "op": ">=", "value": 0.3}]),
            rule("wedged", {"event": "every", "ticks": 20}, [add("wedged", 1)], each=ALL, when=phase("runs", STANDS, {"check": "speed", "of": "self", "op": "<", "value": 0.3})),
            *(rule(name, {"event": "every", "ticks": 20}, [put("self", "collider", mask=mask), put("self", "rigid_body", step_height=CLIMB), *keep(climbs=False, wedged=wedged), *later(1, "run")], each=ALL,
                   when=[own("wedged", count, "==")]) for name, count, mask, wedged in (("climbs over it", 6, EVERYTHING, 7), ("squeezes out", 13, EVERYTHING - LOOSE, 0))),
            rule("nothing in the way", topic("out here"), [put("self", "collider", mask=EVERYTHING), put("self", "rigid_body", step_height=STEP)], when=[own("mode", "out")])]


def leaving(shift):
    out = [
        rule("a clock for everybody", "tick", [add("clock", 1)], each=ALL, when=[own("phase", "-", "!=")]),
        # They look up to the horn first, then those whose hands are free turn to it, and each understands it in their own time.
        rule("the horn reaches them", topic("horn"), keep(mode="leave", then="-", wait=0, phase="hears", clock=0), each=ALL, when=[own("job", "watch", "!=")] if shift.door else []),
        rule("look up", "tick", keep(head="heed"), each=ALL, when=phase("hears", due("hears"))),
        rule("stop working", "tick", [{"action": "stop_going"}, *keep(pose="-", doing="-", behavior_tree="resting")], each=ALL,
             when=phase("hears", due("hears"), own("job", "sweep", "!="), holds(False))),
        rule("turn to the horn", "tick", [look_at(f"name:Horn {next(iter(shift.horns))}", 200)], each=ALL, when=phase("hears", own("head", "heed"), holds(False), STANDS)),
        rule("it dawns on them", "tick", [*keep(phase="-"), *later(1, "leave")], each=ALL, when=phase("hears", due("late"))),
        *([rule("let it fall", topic("now"), [{"action": "let_go"}, *keep(doing="put")], when=now("leave", "leave", own("job", "carry"), holds(), *on_the_floor(shift, False)))] if shift.racks_tip else []),
        # Whoever stands with a crate where it belongs or where it has just been puts it there, everybody else down in front of
        # them. In front of a rack that would be under its lowest shelf, and the crate would lift the rack. A broom just falls.
        # On an even leg it is in their hands because they have just taken it: what `t0` fetched stood at `t5`, `t2` at `t7`…
        *(rule(f"put it there {k}: {place}", topic("now"), [{"action": "let_go", "to": f"my:t{place}", "within": PUT, "seconds": 0.35}, *keep(doing="put")],
               when=now("leave", "leave", own("job", "carry"), own("leg", k), own("doing", "put", "!="), holds(), {"check": "near", "of": "self", "to": f"my:t{place}", "within": IN_REACH[ROUND_TRIP[place]]}, *on_the_floor(shift)))
          for k in range(8) for place in ((k, (k + 4) % 8) if k % 2 else ((k + 5) % 8,))),
        rule("put it down", topic("now"), [{"action": "let_go", "to": "self", "at": at(0, CRATE / 2 + 0.01, -0.62)}],
             when=now("leave", "leave", own("job", "carry"), own("doing", "put", "!="), holds())),
        rule("drop it", topic("now"), [{"action": "let_go"}], when=now("leave", "leave", own("job", "sweep"))),
        *(rule(f"leave with {what}", topic("now"), [*STOP, *later(ticks, "run")], when=now("leave", "leave", holds(yes))) for what, yes, ticks in (("full hands", True, 26), ("free hands", False, 4))),
        *(rule(f"run, pace {pace}", topic("now"), [go("tag:outside", speed, "safe", AROUND), *keep(phase="runs", clock=0)], when=now("run", "leave", own("pace", pace), own("knows", False))) for pace, speed in enumerate(PACES)),
        rule("look over the shoulder", "tick", [{"action": "set_state", "layer": "head", "state": "glance", "seconds": 0.12}], each=ALL, when=phase("runs", due("back"), STANDS)),
        rule("no way out", topic("no_way"), [*LONG_STEPS, *later(20, "run")], when=[own("mode", "leave")]),
        # Outside, everybody has a place of their own on either side.
        *(rule(f"through the gate, {side}", "tick", [*keep(mode="out", phase="-", then="-", wait=0), go(f"my:{side}", PACES[1], "out here", 0.5)], each=ALL,
               when=[own("mode", "leave"), is_at(gate)]) for side, (gate, _, _) in shift.gates.items()),
        *(rule(f"turn round, {topic_}", topic(topic_), [*keep(doing="mill"), *later(55, "wait")], when=[own("mode", "out")]) for topic_ in ("out here", "no_way")),
        rule("look at the mill", "tick", [look_at("name:Shift", 200)], each=ALL, when=[own("doing", "mill")]),
        *(rule(f"wait: {pose}", topic("now"), keep(doing="-", pose=pose), when=now("wait", "out", own("after", pose))) for pose in ("pant", "point", "listen", "-")),
        rule("wait: a hand on the breast", topic("now"), keep(doing="-", upper="look"), when=now("wait", "out", own("after", "hand"))),
        rule("wait: look up at it", topic("now"), keep(doing="-", head="heed"), when=now("wait", "out", own("after", "up"))),
        # Those who come back begin where they stopped.
        rule("all clear", shift.clear_on, [{"action": "raise", "topic": "clear"}, *keep("name:Shift", state="work")], when=[counted("state", "work", "!=")]),
        *(rule(f"come back, pace {pace}", topic("clear"), [*STOP, *keep(mode="work", phase="-"), *later(LATE[pace][0], "resume")], each=ALL, when=[own("pace", pace)]) for pace in range(len(PACES))),
    ]
    return out


def blocked(shift):
    """What a door that is blocked does to those who are on their way to it, and what the foreman does before and after."""
    close = [{"check": "near", "of": "self", "to": "name:Main door", "within": 6}, is_at(shift.door["inside"])]
    at_the_door = own("mode", "door")
    return [
        rule("run to the door they know", topic("now"), [go("name:The door they know", PACES[2], "at the door", 1.3), *keep(phase="runs", clock=0)], when=now("run", "leave", own("knows", True))),
        *(rule(f"at the door they know, {what}", topic("at the door"), [*STOP, *keep(knows=False, **mode), *later(ticks, then)], when=[own("mode", "leave"), counted("door", what)])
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
        rule("face the hall", "tick", [look_at("name:Shift", 240)], each=ALL, when=[own("doing", "hall")]),
        rule("show the other way", topic("now"), keep(pose="turn away"), when=now("show", "guide")),
        *(rule(f"the last one goes, {why}", {"event": "every", "ticks": 10}, [*STOP, *keep(mode="leave", phase="-"), *later(12, "run")], each=ALL, when=[own("mode", "guide"), check])
          for why, check in (("all are out", counted("inside", 1, "<=")), ("it takes too long", own("clock", 1500, ">")))),
    ]


def helping(shift):
    """One falls on the way out, and one comes back and helps them up. Nobody waits for ever: after six seconds whoever fell
    gets up alone."""
    falls, helps = f"name:{shift.falls['who']}", f"name:{shift.falls['helps']}"
    mine = {"check": "near", "of": "self", "to": "my:friend", "within": 2.5}
    fallen, helper = own("mode", "fallen"), own("mode", "help")
    back = [*keep(mode="leave", phase="-"), *later(3, "run")]
    return [
        rule("trip", "tick", [{"action": "stop_going"}, {"action": "set_state", "state": "trip", "seconds": 0.06}, *keep(mode="fallen", falls=False, phase="-"), *later(360, "alone"),
                              {"action": "raise", "topic": "fell"}], each=falls,
             when=[own("mode", "leave"), own("falls", True), STANDS, is_at(shift.falls["beyond"])]),
        *(rule(f"come back to help, {mode}", topic("fell"), [{"action": "stop_going"}, *keep(mode="help", phase="-", pose="-", doing="-"), *later(14, "go there")], each=helps,
               when=[own("mode", mode), is_at(shift.falls["near"])]) for mode in ("leave", "out")),
        rule("back to them", topic("now"), [go("my:friend", 2.6, "with them", figures.APART)], when=now("go there", "help")),
        rule("bend down", topic("with them"), [{"action": "stop_going"}, *keep(doing="friend"), *later(16, "a hand")], when=[helper]),
        rule("look at each other", "tick", [look_at("my:friend", 300)], each=helps, when=[own("doing", "friend")]),
        rule("look up at them", "tick", [look_at("my:friend", 140)], each=falls, when=[fallen, mine]),
        rule("a hand", topic("now"), [{"action": "set_state", "state": "help", "seconds": 0.1}, {"action": "set_state", "target": "my:friend", "state": "helped", "seconds": 0.1},
                                      *keep("my:friend", wait=round(figures.HELP_SECONDS * 60) + 6, then="up"), *later(round(figures.HELP_SECONDS * 60) + 12, "up")], when=now("a hand", "help")),
        rule("up alone", topic("now"), [{"action": "set_state", "state": "helped", "seconds": 0.1}, *later(round(figures.HELP_SECONDS * 60) + 6, "up")], when=now("alone", "fallen")),
        *(rule(f"on, {mode}", topic("now"), [*keep(doing="-"), *back], when=now("up", mode)) for mode in ("fallen", "help")),
        rule("no way to them", topic("no_way"), [*keep(doing="-"), *back], when=[helper]),
    ]


def counting(shift):
    """How many are within the walls, and how many are near them."""
    def within(size):
        return [is_at((axis, op, middle + side * size)) for axis, middle in zip("xz", (shift.middle[0], shift.middle[2])) for op, side in ((">", -1), ("<", 1))]

    often = {"event": "every", "ticks": 10}
    return [
        rule("count anew", often, keep("name:Shift", inside=0, near=0)),
        rule("count who is inside", often, [add("inside", 1, "name:Shift")], each=ALL, when=within(shift.walls)),
        rule("count who is near", often, [add("near", 1, "name:Shift")], each=ALL, when=within(shift.danger)),
        rule("all are out", "tick", [*keep("name:Shift", state="empty"), {"action": "raise", "topic": "empty"}], when=[counted("state", "horn"), counted("inside", 0), {"check": "tick", "op": ">", "value": 20}]),
    ]


# ----------------------------------------------------------------------------------------------------------- the shift

class Shift:
    """Everybody who works in one building. Places are (x, z) on the ground, in metres, and `ahead` directions as well. What a
    building doesn't have is left out, and nobody works there.

    carts, racks    twelve crates lie on a cart. Three people work for each rack, and each two racks need a cart
    begin           begin(n, rng) says where the n-th of them stands at the start
    waiting         everybody waits in the yard at first, beyond the first of the gates, until `clear_on` calls them in: for a
                    building that rises during the game
    levers, lever_z, shaft      a press for each x, one person each, and the height, z and length of the shaft that drives them
    press_volume    volume of a press one metre away
    hatches, winch_z            a winch below each hatch, two people each, who stand at `winch_z`
    talks           three people stand together around each
    sweeps          three places for each person with a broom, who goes round them
    foreman         one who shows the way: stands `at` a place, turned `ahead`, and later looks to another place
    horns           name: (x, y, z) of what each hangs from. Everybody looks to the first
    heard_from      where the sound comes from
    horn_on, clear_on           the events that sound the horn, and that call everybody back in
    with_horn, after_horn       more actions for these moments: doors that open, lamps that go down
    outside         where they make for, more than AROUND beyond the line of a gate. Each needs 1.5 m² for everybody who chooses it
    gates           name: (where somebody is through, low, high): from there on they go to a place of their own in this rectangle
    middle, walls, danger       the middle of the building, and how far from it "inside" and "near" reach along x and z
    door            the door that they know: its place `at`, what is `inside` of it, where those run who `know` it, and
                    where the foreman stands to `guide` them. Without it nobody runs to a blocked door
    zone_group      a collision group, such as 4, for the people and the player. The zone "Danger" then looks at nothing else. Without
                    it the zone also looks at every piece of a building that comes down in it, in every tick
    lever           the lever that sounds the horn: `at` which place the foreman stands to pull it, and `ahead` of them is the lever.
                    The player pulls it when the game raises "pull the horn lever". `late` is (an event, checks) for when the
                    foreman does it, because nobody else has. `horn_on` is then the topic "the horn lever is down"
    racks_stand     the game has these racks already, and what is on their two upper shelves
    racks_tip       (an event, checks) for when the racks fall over towards +z: whoever is among them goes down and gets up again.
                    Racks that lie there are in the way of the work: stand them up before you call everybody back in
    cellar          so many metres below its place everything of theirs waits, until the game lifts all that has a tag of THEIRS.
                    It needs a floor down there, and racks of the game's own have to wait there too
    falls           `who` falls on the way out `beyond` some line, and who `helps` them once they are past another one `near` it
    """

    def __init__(self, seed, outside, gates, horns, carts=(), racks=(), begin=None, waiting=False, levers=(), lever_z=0, shaft=(3.15, 0, 18), hatches=(), winch_z=0, talks=(), sweeps=(),
                 foreman=None, heard_from=(0, 5, 0), horn_on=pressed("horn"), clear_on=pressed("clear"), with_horn=(), after_horn=(), middle=(0, 0, 0), walls=10, danger=17.5, door=None, falls=None, zone_group=None, lever=None, racks_stand=False, racks_tip=None, cellar=0,
                 press_volume=0.5):
        self.rng = random.Random(seed)
        self.outside, self.gates, self.horns, self.carts, self.racks, self.begin, self.waiting = outside, gates, horns, carts, racks, begin, waiting
        self.levers, self.lever_z, self.shaft, self.hatches, self.winch_z = levers, lever_z, shaft, hatches, winch_z
        self.press_volume = press_volume
        self.talks, self.sweeps, self.foreman, self.heard_from, self.horn_on, self.clear_on = talks, sweeps, foreman, heard_from, horn_on, clear_on
        self.with_horn, self.after_horn, self.middle, self.walls, self.danger, self.door, self.falls = with_horn, after_horn, middle, walls, danger, door, falls
        self.zone_group, self.lever, self.racks_stand, self.racks_tip, self.cellar = zone_group, lever, racks_stand, racks_tip, cellar
        self.markers, self.crowd, self.crates, self.brooms = [], [], [], []
        if len(racks) > 2 * len(carts):
            sys.exit(f"{len(racks)} racks need {(len(racks) + 1) // 2} carts, not {len(carts)}: a cart has the crates of two racks")
        for place in outside:
            if not any(beyond(gate, place) > AROUND for gate, _, _ in gates.values()):
                sys.exit(f"outside {place}: must lie more than {AROUND} m beyond the line of a gate, or they are there before they are through")
        self.people()
        for one in self.crowd if racks_tip else ():
            one["data"]["wedged"] = 0
        for one in self.crowd if zone_group else ():
            one["components"]["collider"]["group"] = ANYBODY | zone_group
        self.old_crates = [] if racks_stand else self.loose_crates()

    def on_cart(self, k):
        """The place of the k-th crate on the carts, twelve on each."""
        x, z = self.carts[k // 12]
        return x - 1.25 + 0.5 * (k % 6), BED + CRATE / 2, z + (-0.3 if k % 12 < 6 else 0.3)

    def in_rack(self, rack, shelf, column):
        x, z = self.racks[rack]
        return x + 0.7 * (column - 1), 0.3 + 0.6 * shelf + CRATE / 2, z

    def people(self):
        """Everybody, and the markers that tell them where to stand and what to look at."""
        rng, markers, crowd, crates, brooms = self.rng, self.markers, self.crowd, self.crates, self.brooms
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

        # Three for each rack carry crates from a cart to it, two each, and when both are there, back again. Half begin at the rack.
        for n in range(3 * len(self.racks)):
            name = f"Carrier {n + 1}"
            first, rack = n * 2, n // 3
            places = {"cart_a": self.on_cart(first), "cart_b": self.on_cart(first + 1),
                      "rack_a": self.in_rack(rack, 0, n % 3), "rack_b": self.in_rack(rack, 1, n % 3)}
            for key, place in places.items():
                markers.append(thing(f"{name} {key}", place))
            leg = 4 if n % 2 else 0
            full = "rack" if leg == 4 else "cart"
            crates += [crate(rng, f"Crate {n + 1}{part}", places[f"{full}_{part}"]) for part in "ab"]
            a, b = entity(f"Crate {n + 1}a"), entity(f"Crate {n + 1}b")
            targets = [a, entity(f"{name} rack_a"), b, entity(f"{name} rack_b"), a, entity(f"{name} cart_a"), b, entity(f"{name} cart_b")]
            x, z = self.begin(n, rng)
            crowd.append(person(rng, name, who(), x, z, (1 if leg == 4 else -1, rng.uniform(-0.4, 0.4)), "carry", leg=leg,
                                wait=5 + 23 * (n * 5 % 12), then="go",
                                **{f"t{k}": target for k, target in enumerate(targets)}, **{key: entity(f"{name} {key}") for key in places}))

        def posted(name, x, z, ahead, job, figure, pose, look=None, **data):
            """Somebody with a place of their own."""
            markers.append(thing(f"{name} place", (x, 0, z)))
            markers.append(thing(f"{name} view", look or (x + 3 * ahead[0], 1, z + 3 * ahead[1])))
            crowd.append(person(rng, name, figure, x, z, ahead, job, pose=pose, place=entity(f"{name} place"), view=entity(f"{name} view"), **data))

        for n, x in enumerate(self.levers, 1):
            posted(f"Presser {n}", x, self.lever_z, (0, 1), "lever", of(PRESSERS, n), "lever", unit=n,
                   moment=round((0.55 * n % 1) * figures.LEVER_SECONDS * SECOND))

        for n, (x, _) in enumerate(self.hatches, 1):
            moment = round((0.37 * n % 1) * figures.WINCH_SECONDS * SECOND)
            for side, figure in zip((1, -1), of(WINDERS, n)):
                posted(f"Winder {n}{'a' if side > 0 else 'b'}", x + side * ABREAST, self.winch_z, (0, 1), "winch", figure, "winch",
                       unit=n, lead=side > 0, load=entity(f"Load {n}"), moment=moment)

        for n, places in enumerate(self.sweeps, 1):
            name = f"Sweeper {n}"
            for k, (x, z) in enumerate(places):
                markers.append(thing(f"{name} spot {k}", (x, 0, z)))
            (x, z), (to_x, to_z) = places[0], places[1]
            crowd.append(person(rng, name, of(SWEEPERS, n), x, z, (to_x - x, to_z - z), "sweep", unit=n, upper="sweep", behavior_tree="sweeping", broom=entity(f"Broom {n}"),
                                **{f"spot{k}": entity(f"{name} spot {k}") for k in range(3)}))
            brooms += broom(n, x, z, self.waiting)

        for n, (x, z) in enumerate(self.talks, 1):
            start, seen = rng.uniform(0, 120), []
            for k in range(3):
                angle = math.radians(start + 120 * k + rng.uniform(-9, 9))
                dx, dz = 0.66 * math.sin(angle), 0.66 * math.cos(angle)
                seen.append(who(*seen))
                posted(f"Talker {n}{'abc'[k]}", x + dx, z + dz, (-dx / 0.66, -dz / 0.66), "talk", seen[-1], "listen" if k else "talk",
                       look=(x, 1.5, z), says=("talk", "explain")[(n + k) % 2])

        if self.foreman:
            (x, z), look = self.foreman["at"], self.foreman["look"]
            posted("Foreman", x, z, self.foreman["ahead"], "watch", FOREMAN, "listen", look=(look[0], 1, look[1]))
            crowd[-1]["data"]["pace"] = 3
        for k, one in enumerate(crowd):
            one["data"]["dares"] = ("look", "peer")[k % 2]  # How they look to where the noise came from: a hand on the breast or over the eyes.
            if self.falls and one["name"] in (self.falls["who"], self.falls["helps"]):
                one["data"].update(LAST, knows=bool(self.door))
        for side, (_, low, high) in self.gates.items():
            for one, (x, z) in zip(crowd, spread(rng, low, high, len(crowd))):
                markers.append(thing(f"{one['name']} {side}", (x, 0, z)))
                one["data"][side] = entity(f"{one['name']} {side}")
                if self.waiting and side == next(iter(self.gates)):
                    one["data"].update(mode="out", pose="-", upper="-", behavior_tree="resting", doing="mill")
                    one["components"]["transform"].update(position=rounded(x, 0, z), rotation=facing(self.middle[0] - x, self.middle[2] - z))
                    one["components"]["animator"]["state"] = "ground"

    def loose_crates(self):
        """What stands on the upper shelves, and nobody carries. In the middle of each top shelf there is always one."""
        rng, out = self.rng, []
        for rack in range(len(self.racks)):
            for shelf in (2, 3):
                for column in range(3):
                    top = (shelf, column) == (3, 1)
                    if rng.random() < 0.72 or top:
                        x, y, z = self.in_rack(rack, shelf, column)
                        out.append(crate(rng, f"Top crate {rack + 1}" if top else f"Old crate {len(out) + 1}", (x + rng.uniform(-0.06, 0.06), y, z)))
        return out

    def things(self):
        """What is theirs, in the order in which the engine needs it, without the racks, which are volumes."""
        out = [part for n, place in enumerate(self.carts, 1) for part in cart(n, *place)] + self.crates + self.old_crates
        out += [part for n, x in enumerate(self.levers, 1) for part in press(n, x, self.lever_z, *self.shaft[:2])]
        out += shaft(self.levers, *self.shaft) if self.levers else []
        out += [part for n, (x, z) in enumerate(self.hatches, 1) for part in winch(n, x, self.winch_z, z)]
        out += pull(*self.lever["at"], self.lever["ahead"]) if self.lever else []
        out += self.brooms
        out += [part for name, place in self.horns.items() for part in horn(name, *place)] if self.cellar else []
        out = copy.deepcopy(out)  # The shift's own crates and brooms stay where they are, or a second game built from it has them lower.
        for one in out if self.cellar else ():
            if "parent" not in one:
                one["components"]["transform"]["position"]["y"] = round(one["components"]["transform"]["position"]["y"] - self.cellar, 4)
                one.setdefault("tag", THEIRS[-1])
                assert one["tag"] in THEIRS, f"nobody would lift {one['name']} out of the cellar"
        return out + self.markers + self.crowd

    def ways(self):
        """What they and the rules find their ways with."""
        size, there = self.danger, 0 if self.waiting else len(self.crowd)
        only = {"mask": self.zone_group} if self.zone_group else {}
        out = [thing("Shift", self.middle, data={"state": "empty" if self.waiting else "work", "inside": there, "near": there, "door": "open"}),
               # Whatever touches it is near the walls. It is as high as a tower.
               thing("Danger", (self.middle[0], self.middle[1] + 12, self.middle[2]), collider={"shape": {"Box": {"half_extents": at(size, 13, size)}}, "is_trigger": True, **only})]
        if self.door:
            (x, z), (guide_x, guide_z), (known_x, known_z) = (self.door[key] for key in ("at", "guide", "known"))
            out += [thing("Main door", (x, 1.2, z)), thing("Before the door", (guide_x, 0, guide_z)), thing("The door they know", (known_x, 0, known_z))]
        return out + [thing(f"Outside {n}", (x, 0, z), tag="outside") for n, (x, z) in enumerate(self.outside, 1)]

    def clips(self, ids):
        """The iron that moves with the hands, with the same curves as the figures have, and the lamps of the horns."""
        out = [clip(f"horn {name} turns", ROUND, (ids[f"Horn {name} turn"], "rotation.yaw", [(0, 0), (ROUND, 360)]), autoplay=False, looping=True) for name in self.horns]
        out += [clip("shaft", 2.4, (ids["Shaft"], "rotation.roll", [(0, 0), (2.4, 360)]), looping=True)] if self.levers else []
        lever, ram, seconds = [], [], figures.LEVER_SECONDS
        away, pulled = figures.LEVER["away"], figures.LEVER["pulled"]
        for k in range(33):
            angle = figures.lever_angle(k / 32)
            lever.append((seconds * k / 32, -angle))
            ram.append((seconds * k / 32, RAM - 0.52 * (angle - away) / (pulled - away)))
        for n in range(1, len(self.levers) + 1):
            out.append(clip(f"lever {n}", seconds, (ids[f"Lever {n}"], "rotation.pitch", lever), (ids[f"Press {n} ram"], "position.y", ram), autoplay=False))
        if self.lever:
            by_hand = [(0, -away), (0.2, -pulled), (0.8, -pulled), (1.5, -away)]
            out += [clip("horn lever", seconds, (ids["Horn lever"], "rotation.pitch", lever), autoplay=False),
                    clip("horn lever, by hand", 1.5, (ids["Horn lever"], "rotation.pitch", by_hand), autoplay=False)]
        for n in range(1, len(self.hatches) + 1):
            for way, turn in (("up", 360), ("down", -360)):
                out.append(clip(f"crank {n} {way}", figures.WINCH_SECONDS, (ids[f"Crank {n}"], "rotation.roll", [(0, 0), (figures.WINCH_SECONDS, turn)]), autoplay=False))
        return out

    def rules(self, ids):
        out = [*working(self, ids), *fright(), *sounding(self), *leaving(self)]
        out += blocked(self) if self.door else []
        out += helping(self) if self.falls else []
        out += pulling(self) if self.lever else []
        out += tipping(self) if self.racks_tip else []
        return out + counting(self)

    def prepare(self, call, folder, sounds=("horn", "press")):
        """The figures, the sounds and the machine of their movements. `folder` is that of the game: figures and sounds are
        copied there, because a game only reads its own files. `sounds` are those that it plays, see make_sounds.py."""
        os.makedirs(os.path.join(folder, "figures"), exist_ok=True)
        os.makedirs(os.path.join(folder, "sounds"), exist_ok=True)
        for name, _, _ in figures.PEOPLE:
            if not os.path.samefile(folder, HERE):
                shutil.copy(os.path.join(HERE, "figures", f"{name}.glb"), os.path.join(folder, "figures"))
            call("project.import_mesh", path=f"figures/{name}.glb")
        call("animator.set_machine", machine=MACHINE)
        call("material.set", name="horn glass", color={"r": 0.30, "g": 0.03, "b": 0.02}, roughness=0.2)
        call("material.set", name="horn glass lit", color={"r": 1, "g": 0.2, "b": 0.1}, glow={"r": 6, "g": 0.12, "b": 0.04})
        for name, seconds in script("make_sounds", "make_sounds.py").main(os.path.join(folder, "sounds"), sounds).items():
            call("audio.set_clip", name=name, path=f"sounds/{name}.wav", seconds=seconds)

    def stand_racks(self, engine):
        for n, (x, z) in enumerate(() if self.racks_stand else self.racks, 1):
            engine.volume(name=f"Rack {n}", tag="rack", size=RACK_SIZE, position=rounded(x - 1.2, self.middle[1], z - 0.25), grounded=False, recipe=RACK)
            engine.call("world.set_component", entity_id=engine.ids[f"Rack {n}"], component="rigid_body", value={"mass": 100, "friction": 0.6})
            engine.call("world.set_component", entity_id=engine.ids[f"Rack {n}"], component="collider", value={"group": LOOSE})

    def finish(self, engine):
        """What needs the numbers of the entities: call it when everything stands."""
        call, ids = engine.call, engine.ids
        for n in range(1, len(self.sweeps) + 1) if not self.waiting else ():
            call("world.set_component", entity_id=ids[f"Broom {n}"], component="follow", value={"entity": ids[f"Sweeper {n}"], **in_hand(of(SWEEPERS, n))})
        links = [(f"Talker {n}{one}", "next", f"Talker {n}{other}") for n in range(1, len(self.talks) + 1) for one, other in ("ab", "bc", "ca")]
        if self.falls:
            who, helps = self.falls["who"], self.falls["helps"]
            links += [(who, "friend", helps), (helps, "friend", who)]
            call("world.set_data", entity_id=ids[who], key="falls", value=True)
        for one, key, other in links:
            call("world.set_data", entity_id=ids[one], key=key, value=ids[other])
        for one in self.clips(ids):
            call("media.add_clip", clip=one)
        for tree in trees():
            call("ai.register_bt", tree=tree)
        if self.zone_group:
            call("world.set_component", entity_id=ids[PLAYER.removeprefix("name:")], component="collider", value={"group": ANYBODY | self.zone_group})

    def build(self, engine):
        """Everything of theirs in one go, for a game that has nothing to put in between."""
        self.stand_racks(engine)
        horns = [] if self.cellar else [part for name, place in self.horns.items() for part in horn(name, *place)]
        for one in horns + self.things() + self.ways():
            engine.spawn(settled(one, engine.ids))
        self.finish(engine)
        for one in self.rules(engine.ids):
            engine.call("logic.add_rule", rule=one)
