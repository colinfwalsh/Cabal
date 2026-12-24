#!/usr/bin/env python3
"""Builds orb_run.game.json by calling the engine, the way an agent would.

    examples/orb_run/build.py build/cabal_cli
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def at(x, y, z):
    return {"x": x, "y": y, "z": z}


def block(name, position, size, material):
    """A solid box that never moves. The collider is scaled with the entity."""
    return {"name": name, "components": {
        "transform": {"position": position, "scale": size},
        "mesh_renderer": {"mesh_asset": "cube", "material_slug": material},
        "collider": {"shape": {"Box": {"half_extents": at(0.5, 0.5, 0.5)}}}}}


ENTITIES = [
    # A directional light shines along its own -y axis: tilted, it lights the sides that the camera sees.
    {"name": "Sun", "components": {
        "transform": {"rotation": {"x": 0.38, "y": 0.2, "z": 0.3, "w": 0.85}},
        "light": {"kind": "directional", "intensity": 2.5}}},
    block("Floor", at(0, -0.5, 0), at(16, 1, 16), "terrazzo_waxed"),
    block("North wall", at(0, 0.5, -8), at(16.5, 1, 0.5), "oak_quartersawn"),
    block("South wall", at(0, 0.5, 8), at(16.5, 1, 0.5), "oak_quartersawn"),
    block("West wall", at(-8, 0.5, 0), at(0.5, 1, 16.5), "oak_quartersawn"),
    block("East wall", at(8, 0.5, 0), at(0.5, 1, 16.5), "oak_quartersawn"),
    {"name": "Player", "position": at(0, 0.5, 5), "data": {"state": "playing", "coins": 0}, "components": {
        "mesh_renderer": {"mesh_asset": "sphere", "material_slug": "enamel_rolled_crimson"},
        "collider": {"shape": {"Sphere": {"radius": 0.5}}},
        "rigid_body": {"linear_damping": 0.5}}},
    {"name": "Guard", "tag": "enemy", "position": at(5, 0.5, -5), "components": {
        "mesh_renderer": {"mesh_asset": "cube", "material_slug": "cast_iron_painted"},
        "collider": {"shape": {"Box": {"half_extents": at(0.5, 0.5, 0.5)}}},
        "rigid_body": {"fixed_rotation": True, "friction": 0}}},
] + [
    {"name": f"Coin {number}", "tag": "coin", "position": position, "components": {
        "mesh_renderer": {"mesh_asset": "sphere", "material_slug": "brass_brushed"},
        "collider": {"shape": {"Sphere": {"radius": 0.5}}, "is_trigger": True}}}
    for number, position in enumerate([at(0, 0.6, 1), at(-5, 0.6, 1), at(-5, 0.6, -5)], start=1)
]

PLAYING = {"check": "data", "of": "name:Player", "key": "state", "value": "playing"}


def end(state):
    return [{"action": "set_data", "target": "name:Player", "key": "state", "value": state},
            {"action": "raise", "topic": state}]


RULES = [
    {"id": "roll", "on": {"event": "tick"}, "each": "name:Player", "when": [PLAYING],
     "actions": [{"action": "drive", "speed": 5, "x_input": "move_x", "z_input": "move_z"}]},
    {"id": "chase", "on": {"event": "tick"}, "each": "tag:enemy",
     "when": [PLAYING, {"check": "near", "of": "self", "to": "name:Player", "within": 7}],
     "actions": [{"action": "move_towards", "to": "name:Player", "speed": 2.5}]},
    {"id": "take coin", "on": {"event": "touch_began", "a": "tag:coin", "b": "name:Player"}, "when": [PLAYING],
     "actions": [{"action": "add_data", "target": "name:Player", "key": "coins", "amount": 1},
                 {"action": "raise", "topic": "coin"},
                 {"action": "despawn", "target": "self"}]},
    {"id": "win", "on": {"event": "tick"}, "once": True,
     "when": [PLAYING, {"check": "data", "of": "name:Player", "key": "coins", "op": ">=", "value": 3}],
     "actions": end("won")},
    {"id": "lose", "on": {"event": "touch_began", "a": "tag:enemy", "b": "name:Player"}, "when": [PLAYING],
     "actions": end("lost")},
]


def main(binary):
    calls = [("world.spawn", entity) for entity in ENTITIES]
    calls += [("logic.add_rule", {"rule": rule}) for rule in RULES]
    calls += [("scene.save", {"name": "orb_run"})]
    lines = [json.dumps({"jsonrpc": "2.0", "id": i, "method": m, "params": p}) for i, (m, p) in enumerate(calls)]
    done = subprocess.run([binary, "serve"], input="\n".join(lines) + "\n", capture_output=True, text=True, check=True)
    answers = [json.loads(line) for line in done.stdout.splitlines()]
    for (method, params), answer in zip(calls, answers):
        if "error" in answer:
            sys.exit(f"{method} {params}\n{answer['error']}")
    with open(os.path.join(HERE, "orb_run.game.json"), "w") as file:
        json.dump(answers[-1]["result"]["scene"], file, indent=1)
        file.write("\n")


if __name__ == "__main__":
    main(sys.argv[1])
