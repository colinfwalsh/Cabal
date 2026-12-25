#!/usr/bin/env python3
"""Builds mill.game.json by calling the engine, the way an agent would, and draws the mill as text.

    examples/mill/build.py build/cabal_cli
"""

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def at(x, y, z):
    return {"x": x, "y": y, "z": z}


def box(low, size):
    return {"min": at(*low), "size": at(*size)}


MATERIALS = [
    {"name": "brick masonry"},
    {"name": "timber"},
    {"name": "cast iron"},
    {"name": "steel"},
    {"name": "plaster", "density_kg_m3": 1200, "hardness": 60, "tension_kpa": 500, "compression_kpa": 5000, "shear_kpa": 500},
    {"name": "gravel", "density_kg_m3": 1800, "hardness": 40, "ground": True},
    # Under the gravel, so that no charge blows a hole into the bottom of the world.
    {"name": "bedrock"},
    # The same as timber. Beams and planks end over the columns, and their ends only lie beside each other: the panels
    # between the columns are of the two in turn, like a chessboard, so a floor that comes down falls apart into them.
    {"name": "timber bay", "density_kg_m3": 420, "hardness": 100, "tension_kpa": 14500, "compression_kpa": 21000, "shear_kpa": 4000,
     "split_kpa": 400, "fragment_mm": 100, "fragment_stretch": 10, "bond_percent": 0},
]


def bays(own, next_one, x, wide):
    """What is between two rows of columns: panels of planks on four beams that run along x. A panel ends in the middle
    of a beam. The beam belongs to the panel before it, the next panel only lies on it."""
    def panels(material, z, deep):
        return {"do": "fill", "material": material, "box": box((x, "-planks", z), (wide, "planks", deep))}
    def beams(material, z):
        return {"do": "repeat", "count": 2, "offset": at(0, 0, "2 * bay"), "steps": [
            {"do": "fill", "material": material, "box": box((x, "-planks - beam", z), (wide, "beam", "thick"))}]}
    return [panels(own, "wall / 2", "side - wall"),
            {"do": "repeat", "count": 2, "offset": at(0, 0, "2 * bay"), "steps": [panels(next_one, "first + thick / 2", "bay")]},
            beams(own, "first"), beams(next_one, "first + bay")]


def roof_quarter(material, x, z):
    """A quarter of the roof of the tower, which rises in three steps. (x, z) is its corner: 0 or the middle."""
    def step(edge, y, high):
        size = f"w / 2 - {edge}"
        return {"do": "fill", "material": material, "box": box(
            (x or edge, f"tower + {y}", z or edge), (size, high, size))}
    return [step(0, 0, 0.4), step(0.8, 0.4, 0.4), step(1.6, 0.8, 0.2)]


# Lengths are metres from the low corner of the volume, y up. The mill is 20 m wide and deep. Four storeys of 4 m
# stand on each other, each with sixteen iron columns that stand on those below. The tower stands on the inner four.
MILL = {
    "params": {"side": 20, "storey": 4, "storeys": 4, "wall": 0.6, "planks": 0.2, "beam": 0.4,
               "first": 3.5, "bay": 4.2, "thick": 0.4, "tower": 7},
    "modules": {
        # An arched window, cut into a wall that runs along x with its outer face at z = 0.
        "window": {"steps": [
            {"do": "carve", "box": box((0, 0, -0.1), (1.6, 1.8, 1))},
            {"do": "carve", "cylinder": {"from": at(0.8, 1.8, -0.1), "to": at(0.8, 1.8, 0.9), "radius": 0.8}}]},
        "row of windows": {"steps": [
            {"do": "repeat", "count": 5, "offset": at(4, 0, 0), "steps": [
                {"do": "place", "module": "window", "at": at(1.2, 1, 0)}]}]},
        # It rests in the walls and on the columns. (0, 0, 0) is the corner of the planks' top.
        "floor": {"steps": [
            *bays("timber", "timber bay", "wall / 2", "first + thick / 2 - wall / 2"),
            {"do": "repeat", "count": 2, "offset": at("2 * bay", 0, 0),
             "steps": bays("timber bay", "timber", "first + thick / 2", "bay")},
            *bays("timber", "timber bay", "first + thick / 2 + bay", "bay"),
            *bays("timber", "timber bay", "first + thick / 2 + 3 * bay", "side - wall / 2 - first - thick / 2 - 3 * bay")]},
        "column": {"steps": [
            {"do": "fill", "material": "cast iron", "box": box((0, 0, 0), ("thick", "storey - planks - beam", "thick"))}]},
        "storey": {"steps": [
            {"do": "carve", "box": box(("wall", 0, "wall"), ("side - 2 * wall", "storey", "side - 2 * wall"))},
            {"do": "place", "module": "floor", "at": at(0, "storey", 0)},
            {"do": "place", "module": "row of windows", "at": at(0, 0, 0)},
            {"do": "place", "module": "row of windows", "at": at(0, 0, "side"), "turn": 90},
            {"do": "place", "module": "row of windows", "at": at("side", 0, "side"), "turn": 180},
            {"do": "place", "module": "row of windows", "at": at("side", 0, 0), "turn": 270},
            {"do": "repeat", "count": 4, "offset": at("bay", 0, 0), "steps": [
                {"do": "repeat", "count": 4, "offset": at(0, 0, "bay"), "steps": [
                    {"do": "place", "module": "column", "at": at("first", 0, "first")}]}]}]},
        # Three o'clock.
        "clock": {"steps": [
            {"do": "fill", "material": "plaster", "cylinder": {"from": at(0, 0, 0), "to": at(0, 0, 0.2), "radius": 1.5}},
            {"do": "fill", "material": "cast iron", "box": box((-0.1, 0, 0), (0.2, 1.2, 0.1))},
            {"do": "fill", "material": "cast iron", "box": box((-0.8, -0.1, 0), (0.8, 0.2, 0.1))}]},
        "tower": {"params": {"w": "bay + thick"}, "steps": [
            {"do": "fill", "material": "cast iron", "box": box((0, "-planks - beam", 0), ("w", "planks + beam", "w"))},
            {"do": "carve", "box": box(("thick", "-planks - beam", "thick"), ("w - 2 * thick", "beam", "w - 2 * thick"))},
            {"do": "fill", "material": "brick masonry", "box": box((0, 0, 0), ("w", "tower", "w"))},
            {"do": "carve", "box": box(("thick", 0, "thick"), ("w - 2 * thick", "tower", "w - 2 * thick"))},
            *roof_quarter("timber", 0, 0), *roof_quarter("timber bay", "w / 2", 0),
            *roof_quarter("timber bay", 0, "w / 2"), *roof_quarter("timber", "w / 2", "w / 2"),
            {"do": "place", "module": "clock", "at": at("w / 2", "tower - 2", 0)},
            {"do": "place", "module": "clock", "at": at(0, "tower - 2", "w / 2"), "turn": 90},
            {"do": "place", "module": "clock", "at": at("w / 2", "tower - 2", "w"), "turn": 180},
            {"do": "place", "module": "clock", "at": at("w", "tower - 2", "w / 2"), "turn": 270}]},
    },
    "steps": [
        {"do": "fill", "material": "brick masonry", "box": box((0, 0, 0), ("side", "storeys * storey", "side"))},
        {"do": "repeat", "count": "storeys", "offset": at(0, "storey", 0), "steps": [{"do": "place", "module": "storey"}]},
        {"do": "place", "module": "tower", "at": at("first + bay", "storeys * storey", "first + bay")},
        {"do": "carve", "box": box((8.8, 0, 0), (2.4, 3, "wall"))},
    ],
}

# Gravel with a brick wall around it, 40 m square. The gate is in front of the mill's door.
YARD = {
    "params": {"side": 40, "deep": 0.8, "rock": 0.3, "high": 2.4, "thick": 0.4, "gate": 5},
    "steps": [
        {"do": "fill", "material": "gravel", "box": box((0, 0, 0), ("side", "deep", "side"))},
        {"do": "fill", "material": "bedrock", "box": box((0, 0, 0), ("side", "rock", "side"))},
        {"do": "fill", "material": "brick masonry", "box": box((0, "deep", 0), ("side", "high", "side"))},
        {"do": "carve", "box": box(("thick", "deep", "thick"), ("side - 2 * thick", "high", "side - 2 * thick"))},
        {"do": "carve", "box": box(("side / 2 - gate / 2", "deep", 0), ("gate", "high", "thick"))},
    ],
}

# The middle of the mill is the middle of the world, and its ground floor is at y = 0.
BUILDINGS = [
    {"name": "Yard", "size": at(40, 3.2, 40), "position": at(-20, -0.8, -20), "grounded": True, "recipe": YARD},
    {"name": "Mill", "size": at(20, 24, 20), "position": at(-10, 0, -10), "recipe": MILL},
]

# Where the columns stand, along x and along z.
COLUMNS = [-6.3, -2.1, 2.1, 6.3]


def charges(side, rows, outward):
    """Eight charges, strapped to two rows of columns on the ground floor. The outer row goes first, one charge
    every 20 ticks, and each row begins in its middle."""
    places = [(row, z) for row in rows for z in (1, 2, 0, 3)]
    return [{"name": f"Charge {side} {n + 1}", "tag": "charge", "position": at(round(COLUMNS[row] + outward, 3), 1.5, COLUMNS[z]),
             "data": {"side": side, "lit": False, "fuse": 20 * n + 10},
             "components": {"mesh_renderer": {"mesh_asset": "cylinder", "material_slug": "enamel_rolled_crimson"}}}
            for n, (row, z) in enumerate(places)]


CHARGES = charges("west", (0, 1), -0.5) + charges("east", (3, 2), 0.5)


# A directional light shines along its own -y axis. This one stands low in the west, so that dust and edges show.
SUN = {"name": "Sun", "components": {"transform": {"rotation": {"x": 0.42, "y": 0, "z": 0.36, "w": 0.83}},
                                     "light": {"kind": "directional", "intensity": 1.6, "color": {"r": 1.0, "g": 0.9, "b": 0.76, "a": 1.0}}}}


def light(side):
    return {"id": f"light {side}", "on": {"event": "input_pressed", "name": side}, "each": "tag:charge",
            "when": [{"check": "data", "of": "self", "key": "side", "value": side}],
            "actions": [{"action": "set_data", "key": "lit", "value": True}]}

# A zone that only notices what is in it. The tower reaches up to 24 m.
TOWER_TOP = {"name": "Tower top", "components": {
    "transform": {"position": at(0, 21.5, 0)},
    "collider": {"shape": {"Box": {"half_extents": at(4, 2.5, 4)}}, "is_trigger": True}}}


def field(name, x, z, wide, long):
    """A meadow beside the yard, as high as its gravel. What flies over the wall lands here."""
    return {"name": f"Field {name}", "components": {
        "transform": {"position": at(x, -1, z)},
        "collider": {"shape": {"Box": {"half_extents": at(wide / 2, 1, long / 2)}}},
        "mesh_renderer": {"mesh_asset": "box", "bounds_half_extents": at(wide / 2, 1, long / 2),
                          "color": {"r": 0.2, "g": 0.22, "b": 0.16, "a": 1}, "cast_shadows": False}}}


# Around the yard and not under it, or it would show in the craters.
FIELDS = [field("south", 0, -70, 240, 100), field("north", 0, 70, 240, 100),
          field("west", -70, 0, 100, 40), field("east", 70, 0, 100, 40)]


def element(name, parent=None, tag=None, data=None, **ui):
    """A part of the interface. `parent` is the name of the element that holds it."""
    more = {"parent": parent, "tag": tag, "data": data}
    return {"name": name, "components": {"ui": ui}, **{key: value for key, value in more.items() if value}}


def number(name, value, label):
    """A line of the numbers in the corner. All digits are equally wide and end at the same place, so nothing jiggles."""
    return [element(f"{name} line", "Numbers", kind="panel", arrange="row", gap=16, align="middle"),
            element(name, f"{name} line", kind="text", size=32, bold=True, width=152, text_align="end", text=value),
            element(f"{name} label", f"{name} line", kind="text", size=28, color="muted", text=label)]


CARD = {"kind": "panel", "anchor": "bottom", "y": -32, "fill": "width", "margin": 24, "max_width": 880, "arrange": "column",
        "padding": 32, "gap": 16, "radius": 24, "background": "panel"}
SIDE = {"kind": "button", "size": 36, "fill": "width"}

# The values in braces are read again for every picture. The clock shows the time of the scene, so it runs backwards
# with sim.rewind.
INTERFACE = [
    element("Numbers", kind="panel", x=32, y=32, arrange="column", gap=4, background="panel", padding=20, radius=16),
    element("Clock", "Numbers", kind="text", size=72, bold=True, text="{time:m:ss.00}"),
    *number("Voxels", "{Mill.voxels:0,000}", "voxels joined"),
    *number("Pieces", "{tag:voxel_piece.count:0,000}", "loose pieces"),
    *number("State", "{state_hash}", "state"),
    element("Menu", **CARD),
    element("Title", "Menu", kind="text", size=56, bold=True, text="The Mill"),
    element("Goal", "Menu", kind="text", size=30, wrap=True,
            text="Every wall and floor carries its own weight. Which side do the charges go off on?"),
    element("Sides", "Menu", kind="panel", arrange="row", gap=16, fill="width"),
    element("West", "Sides", tag="start", text="West", focus=True, **SIDE),
    element("East", "Sides", tag="start", text="East", **SIDE),
    element("End", data={"state": "menu", "seconds": 0, "result": ""}, show=False, **CARD),
    element("Result", "End", kind="text", size=56, bold=True, text="{End.result}"),
    element("Score", "End", kind="text", size=30, wrap=True,
            text="After {End.seconds:0.0} seconds. {Mill.voxels:0,000} of 980,808 voxels are still joined to the ground."),
    element("Again", "End", kind="text", size=26, wrap=True, color="muted", text="Escape, then Start again, brings it back."),
]


def pressed(side):
    """The button does what the input does."""
    return {**light(side), "id": f"button {side}", "on": {"event": "ui_pressed", "a": f"name:{side.capitalize()}"}}


def begin(name, trigger):
    return {"id": f"begin {name}", "on": trigger, "when": [state("menu")],
            "actions": [set_data("state", "falling"), show("Menu", False)]}


def state(name):
    return {"check": "data", "of": "name:End", "key": "state", "value": name}


def set_data(key, value):
    return {"action": "set_data", "target": "name:End", "key": key, "value": value}


def show(name, shown):
    return {"action": "set_component", "target": f"name:{name}", "component": "ui", "value": {"show": shown}}


def end(name, when, result):
    return {"id": name, "on": {"event": "tick"}, "when": [state("falling"), *when],
            "actions": [set_data("state", name), set_data("result", result), {"action": "raise", "topic": name}, show("End", True)]}


def joined(op, metres):
    """How high the middle of the mill reaches with what is still joined to the ground."""
    return {"check": "height", "of": "name:Mill", "at": at(0, 0, 0), "within": 4, "op": op, "value": metres}


RULES = [
    # Buildings carry their weight from the first tick on, and give way when they can't.
    {"id": "weight", "on": {"event": "start"}, "actions": [{"action": "set_collapse", "on": True}]},
    light("west"),
    light("east"),
    {"id": "burn", "on": {"event": "tick"}, "each": "tag:charge",
     "when": [{"check": "data", "of": "self", "key": "lit", "value": True}],
     "actions": [{"action": "add_data", "key": "fuse", "amount": -1}]},
    {"id": "bang", "on": {"event": "tick"}, "each": "tag:charge",
     "when": [{"check": "data", "of": "self", "key": "fuse", "op": "<=", "value": 0}],
     "actions": [{"action": "explode", "radius": 3, "power": 9000}, {"action": "despawn"}]},
    # The interface.
    pressed("west"),
    pressed("east"),
    begin("with a button", {"event": "ui_pressed", "a": "tag:start"}),
    begin("with west", {"event": "input_pressed", "name": "west"}),
    begin("with east", {"event": "input_pressed", "name": "east"}),
    {"id": "seconds", "on": {"event": "tick"}, "when": [state("falling")],
     "actions": [{"action": "add_data", "target": "name:End", "key": "seconds", "amount": 1 / 60}]},
    # A tower that has come loose can stay where it is for a while.
    end("down", [joined("<", 6), {"check": "touching", "of": "name:Tower top", "to": "tag:voxel_piece", "negate": True}],
        "The tower is down"),
    end("stands", [joined(">", 20), {"check": "data", "of": "name:End", "key": "seconds", "op": ">=", "value": 10}],
        "The tower still stands"),
]


def main(binary):
    engine = subprocess.Popen([binary, "serve"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def call(method, **params):
        engine.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n")
        engine.stdin.flush()
        answer = json.loads(engine.stdout.readline())
        if "error" in answer:
            sys.exit(f"{method} {params}\n{answer['error']}")
        return answer["result"]

    for material in MATERIALS:
        call("voxel.set_material", **material)
    made = [call("voxel.create", **building) for building in BUILDINGS]
    for entity in CHARGES + [SUN, TOWER_TOP] + FIELDS:
        call("world.spawn", **entity)
    # Last, so that the numbers of the other entities don't depend on them.
    ids = {}
    for part in INTERFACE:
        parent = part.pop("parent", None)
        ids[part["name"]] = call("world.spawn", **part, **({"parent_id": ids[parent]} if parent else {}))["entity_u64"]
    for rule in RULES:
        call("logic.add_rule", rule=rule)
    with open(os.path.join(HERE, "mill.game.json"), "w") as file:
        json.dump(call("scene.save", name="mill")["scene"], file, indent=1)
        file.write("\n")

    mill = made[-1]
    found = call("voxel.check", entity_id=mill["entity_u64"])
    print(f"{mill['voxels']:,} voxels, {mill['kg'] / 1000:,.0f} t, reserve {found['reserve_percent']} %, "
          f"most loaded joint {found['peak_percent']} %")
    # A cut through the second row of columns, before and after an attack.
    for side in (None, "west"):
        if side:
            call("sim.set_input", name=side, value=1)
            call("sim.step", ticks=600)
            print(f"\n10 s after the input {side}:")
        cut = call("voxel.slice", entity_id=mill["entity_u64"], axis="z", at=7.8, every=4)
        print("\n".join(cut["rows"]))
    print(cut["legend"])
    engine.stdin.close()
    engine.wait()


if __name__ == "__main__":
    main(sys.argv[1])
