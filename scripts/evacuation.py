"""Twelve people on both floors of a small house who leave it at the sound of a horn, for check_saves.py and
check_determinism.py. The front of the house comes down on its main door while they are on their way, so whoever isn't
out by then turns round and takes the door at the side. The engine needs `--project examples/walker`, for the figure.

It is not a game to play: what a scene of people looks like shows examples/millhands."""
import json
import os

WALKER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "walker")
SIDE, HIGH, UPPER = 9.6, 6.4, 3.0


def at(x, y, z):
    return {"x": x, "y": y, "z": z}


def fill(x, y, z, wide, high, deep, material="brick masonry"):
    return {"do": "fill", "material": material, "box": {"min": at(x, y, z), "size": at(wide, high, deep)}}


def carve(x, y, z, wide, high, deep):
    return {"do": "carve", "box": {"min": at(x, y, z), "size": at(wide, high, deep)}}


def house():
    inside = SIDE - 0.8
    stairs = [fill(0.8 + 0.4 * i, 0, 7.6, 0.4, 0.3 * (i + 1), 1.6) for i in range(10)]
    return [fill(0, 0, 0, SIDE, HIGH, SIDE), carve(0.4, 0, 0.4, inside, HIGH, inside),
            fill(0, UPPER - 0.2, 0, SIDE, 0.2, SIDE, "reinforced concrete"),
            carve(1.6, UPPER - 0.2, 7.6, 3.2, 0.2, 1.6), *stairs,
            carve(4, 0, 0, 1.6, 2.2, 0.4), carve(SIDE - 0.4, 0, 5, 0.4, 2.2, 1.2)]


def person(i):
    parts = {"name": {"name": f"P{i}", "tag": "person"}, "mesh_renderer": {"mesh_asset": "figure"},
             "animator": {"machine": "person"},
             "collider": {"shape": {"Capsule": {"radius": 0.25, "half_height": 0.65}}, "offset": at(0, 0.9, 0)},
             "rigid_body": {"mass": 70, "fixed_rotation": True, "friction": 0.6, "step_height": 0.35}}
    place = at(-3 + 1.2 * (i % 6), UPPER * (i // 6), -2.4 + 0.7 * (i % 3))
    return "world.spawn", {"name": f"P{i}", "position": place, "components": parts}


def calls():
    """What builds the house and puts the people into it. The inputs `horn` and `blast` do the rest."""
    with open(os.path.join(WALKER, "walker.game.json"), encoding="utf-8") as file:
        machine = json.load(file)["figures"]["machines"][0]
    rules = [
        {"id": "falls", "on": {"event": "start"}, "actions": [{"action": "set_collapse", "on": True}]},
        {"id": "horn", "on": {"event": "input_pressed", "name": "horn"}, "actions": [
            {"action": "go_to", "target": "tag:person", "at": at(0, 0, -9), "within": 3.5, "speed": 1.6,
             "state": "ground", "topic": "out"}]},
        {"id": "blast", "on": {"event": "input_pressed", "name": "blast"}, "actions": [
            {"action": "explode", "at": at(0, 4.2, -4.7), "radius": 2.4, "power": 6000, "pieces": True}]},
        {"id": "count", "on": {"event": "topic", "topic": "out"}, "actions": [
            {"action": "add_data", "target": "name:Yard", "key": "out", "amount": 1}]}]
    return [
        ("scene.clear", {}),
        ("voxel.set_material", {"name": "brick masonry", "density_kg_m3": 1800, "hardness": 150, "tension_kpa": 200,
                                "compression_kpa": 3400, "shear_kpa": 200, "fragment_mm": 250}),
        ("voxel.set_material", {"name": "reinforced concrete", "density_kg_m3": 2500, "hardness": 1200, "tension_kpa": 5000,
                                "compression_kpa": 25000, "shear_kpa": 5600, "fragment_mm": 700}),
        ("world.spawn", {"name": "Yard", "components": {
            "transform": {"position": at(0, -0.25, 0), "scale": at(30, 0.5, 30)}, "collider": {}}}),
        ("voxel.create", {"name": "House", "size": at(SIDE, HIGH, SIDE), "position": at(-SIDE / 2, 0, -SIDE / 2),
                          "voxel_mm": 100, "grounded": True, "recipe": {"steps": house()}}),
        ("animator.set_machine", {"machine": machine}),
        *(person(i) for i in range(12)),
        ("ai.set_ground", {"min": at(-12.8, -1, -12.8), "max": at(12.8, 7, 12.8)}),
        *(("logic.add_rule", {"rule": rule}) for rule in rules)]


# How many ticks after the horn the front comes down. By then the first ones are outside.
BLAST_AFTER = 130
