#!/usr/bin/env python3
"""Builds powder_house.game.json by calling the engine, the way an agent would, and shows the hole.

    examples/powder_house/build.py build/cabal_cli              prints a floor plan of the ruin
    examples/powder_house/build.py build/cabal_cli build/shots  and writes whole.png and ruin.png there
"""
import base64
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
    {"name": "earth", "density_kg_m3": 1600, "hardness": 40},
    {"name": "brick", "density_kg_m3": 1900, "hardness": 150},
    {"name": "concrete", "density_kg_m3": 2400, "hardness": 400},
]

# Lengths are metres from the low corner of the volume. The house stands on 0.8 m of earth. Both long walls
# have the same two windows, so the pair is a module.
HOUSE = {
    "modules": {
        "window": {"params": {"w": 1.2}, "steps": [
            {"do": "carve", "box": {"min": at(0, 0, 0), "size": at("w", 1.0, 0.2)}},
            {"do": "fill", "material": "concrete", "box": {"min": at(-0.2, 1.0, 0), "size": at("w + 0.4", 0.2, 0.2)}}]},
        "long wall": {"steps": [
            {"do": "repeat", "count": 2, "offset": {"x": 3.2}, "steps": [
                {"do": "place", "module": "window", "at": at(1.6, 1.0, 0)}]}]},
    },
    "steps": [
        {"do": "fill", "material": "earth", "box": box((0, 0, 0), (12.8, 0.8, 9.6))},
        {"do": "fill", "material": "brick", "box": box((2, 0.8, 2), (8, 3, 5))},
        {"do": "carve", "box": box((2.2, 0.8, 2.2), (7.6, 2.8, 4.6))},
        {"do": "fill", "material": "concrete", "box": box((2, 3.6, 2), (8, 0.2, 5))},
        {"do": "place", "module": "long wall", "at": at(2, 0.8, 2)},
        {"do": "place", "module": "long wall", "at": at(2, 0.8, 6.8)},
        {"do": "carve", "box": box((9.8, 0.8, 4), (0.2, 2.2, 1))},
    ],
}


def barrel(name, position, fuse_ticks):
    return {"name": name, "tag": "barrel", "position": position, "data": {"lit": False, "fuse": fuse_ticks},
            "components": {"mesh_renderer": {"mesh_asset": "cylinder", "material_slug": "enamel_rolled_crimson"}}}


BARRELS = [
    barrel("Barrel outside", at(6, 1.3, 1.5), 60),
    barrel("Barrel inside", at(3, 1.3, 6), 20),
]

# A directional light shines along its own -y axis: tilted, it lights the sides that the picture shows.
SUN = {"name": "Sun", "components": {"transform": {"rotation": {"x": -0.21, "y": 0, "z": -0.26, "w": 0.94}},
                                     "light": {"kind": "directional", "intensity": 1.5}}}

LIT = {"check": "data", "of": "self", "key": "lit", "value": True}

RULES = [
    {"id": "light", "on": {"event": "input_pressed", "name": "light"},
     "actions": [{"action": "set_data", "target": "name:Barrel outside", "key": "lit", "value": True}]},
    {"id": "burn", "on": {"event": "tick"}, "each": "tag:barrel", "when": [LIT],
     "actions": [{"action": "add_data", "key": "fuse", "amount": -1}]},
    {"id": "bang", "on": {"event": "tick"}, "each": "tag:barrel",
     "when": [{"check": "data", "of": "self", "key": "fuse", "op": "<=", "value": 0}],
     "actions": [{"action": "explode", "radius": 2, "power": 1500}, {"action": "despawn"}]},
    # The engine raises `voxels_broke` when an explosion breaks something. The next barrel catches fire.
    {"id": "spread", "on": {"event": "topic", "topic": "voxels_broke"}, "each": "tag:barrel",
     "actions": [{"action": "set_data", "key": "lit", "value": True}]},
]


# From the front, a little above. The barrel outside stands before the wall on this side.
PICTURE = {"width": 960, "height": 540, "from": {"position": at(14, 7, -8), "target": at(6, 1.8, 4)}}


def main(binary, pictures=None):
    calls = [("voxel.set_material", material) for material in MATERIALS]
    calls += [("voxel.create", {"name": "Powder house", "size": at(12.8, 6.4, 9.6), "recipe": HOUSE})]
    calls += [("world.spawn", entity) for entity in BARRELS + [SUN]]
    calls += [("logic.add_rule", {"rule": rule}) for rule in RULES]
    calls += [("scene.save", {"name": "powder_house"})]
    saved = len(calls) - 1
    if pictures:
        calls += [("render.screenshot", PICTURE)]
    calls += [("sim.set_input", {"name": "light", "value": 1}), ("sim.step", {"ticks": 100})]
    if pictures:
        calls += [("render.screenshot", PICTURE)]
    calls += [("voxel.slice", {"entity_id": None, "axis": "y", "at": 2.2, "every": 2})]
    engine = subprocess.Popen([binary, "serve"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    answers = []
    for method, params in calls:
        if "entity_id" in params:
            params["entity_id"] = answers[len(MATERIALS)]["entity_u64"]
        engine.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n")
        engine.stdin.flush()
        answer = json.loads(engine.stdout.readline())
        if "error" in answer:
            sys.exit(f"{method} {params}\n{answer['error']}")
        answers.append(answer["result"])
    engine.stdin.close()
    engine.wait()
    with open(os.path.join(HERE, "powder_house.game.json"), "w") as file:
        json.dump(answers[saved]["scene"], file, indent=1)
        file.write("\n")
    shots = [answer for (method, _), answer in zip(calls, answers) if method == "render.screenshot"]
    for name, shot in zip(("whole.png", "ruin.png"), shots):
        os.makedirs(pictures, exist_ok=True)
        with open(os.path.join(pictures, name), "wb") as file:
            file.write(base64.b64decode(shot["png_base64"]))
    print("\n".join(answers[-1]["rows"]))
    print(answers[-1]["legend"])


if __name__ == "__main__":
    main(*sys.argv[1:3])
