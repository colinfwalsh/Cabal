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


def element(name, parent=None, tag=None, **ui):
    """A part of the interface. `parent` is the name of the element that holds it."""
    return {"name": name, "components": {"ui": ui}, **({"parent": parent} if parent else {}), **({"tag": tag} if tag else {})}


COINS = [at(0, 0.6, 1), at(-5, 0.6, 1), at(-5, 0.6, -5)]
COIN = {
    "mesh_renderer": {"mesh_asset": "sphere", "material_slug": "brass_brushed"},
    "collider": {"shape": {"Sphere": {"radius": 0.5}}, "is_trigger": True}}
PLAYER_START, GUARD_START = at(0, 0.5, 5), at(5, 0.5, -5)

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
    {"name": "Player", "position": PLAYER_START,
     "data": {"state": "menu", "coins": 0, "seconds": 0, "result": ""}, "components": {
        "mesh_renderer": {"mesh_asset": "sphere", "material_slug": "enamel_rolled_crimson"},
        "collider": {"shape": {"Sphere": {"radius": 0.5}}},
        "rigid_body": {"linear_damping": 0.5}}},
    {"name": "Guard", "tag": "enemy", "position": GUARD_START, "components": {
        "mesh_renderer": {"mesh_asset": "cube", "material_slug": "cast_iron_painted"},
        "collider": {"shape": {"Box": {"half_extents": at(0.5, 0.5, 0.5)}}},
        "rigid_body": {"fixed_rotation": True, "friction": 0}}},
] + [
    {"name": "Coin", "tag": "coin", "position": position, "components": COIN} for position in COINS
]

# As wide as the picture lets it, because a phone held upright shows only 608 units beside each other.
CARD = {"kind": "panel", "anchor": "center", "fill": "width", "margin": 24, "max_width": 760, "arrange": "column",
        "padding": 48, "gap": 28, "radius": 28, "background": "panel"}
START = {"kind": "button", "size": 40, "focus": True, "fill": "width"}
NUMBERS = {"kind": "text", "size": 48, "bold": True, "background": "panel", "padding": 16, "radius": 16, "show": False}

# What lies on top comes last. The values in braces are read again for every picture.
INTERFACE = [
    element("Score", x=32, y=32, text="{Player.coins} of 3 coins", **NUMBERS),
    element("Clock", anchor="top_right", x=-32, y=32, text="{Player.seconds:m:ss.00}", **NUMBERS),
    element("Menu", **CARD),
    element("Title", "Menu", kind="text", size=96, bold=True, text="Orb Run"),
    element("Goal", "Menu", kind="text", size=36, wrap=True, text="Roll to the three brass coins.\nKeep away from the guard."),
    element("Keys", "Menu", kind="text", size=30, wrap=True, color="muted", text="W A S D, the arrow keys or the left stick"),
    element("Start", "Menu", tag="start", text="Start", **START),
    element("End", show=False, **CARD),
    element("Result", "End", kind="text", size=72, bold=True, text="{Player.result}"),
    element("Final score", "End", kind="text", size=40, wrap=True, text="{Player.coins} of 3 coins in {Player.seconds:m:ss.00}"),
    element("Play again", "End", tag="start", text="Play again", **START),
]

PLAYING = {"check": "data", "of": "name:Player", "key": "state", "value": "playing"}


def set_data(key, value):
    return {"action": "set_data", "target": "name:Player", "key": key, "value": value}


def show(name, shown):
    return {"action": "set_component", "target": f"name:{name}", "component": "ui", "value": {"show": shown}}


def put_back(name, position):
    """At its first place, upright and at rest."""
    rest = {"linear_vel": at(0, 0, 0), "angular_vel": at(0, 0, 0)}
    return [{"action": "set_component", "target": f"name:{name}", "component": "transform",
             "value": {"position": position, "rotation": {"x": 0, "y": 0, "z": 0, "w": 1}}},
            {"action": "set_component", "target": f"name:{name}", "component": "rigid_body", "value": rest}]


def end(state, result):
    return [set_data("state", state), set_data("result", result), {"action": "raise", "topic": state}, show("End", True)]


RULES = [
    # Both buttons, "Start" and "Play again", have the tag. A round begins the same way each time.
    {"id": "start", "on": {"event": "ui_pressed", "a": "tag:start"},
     "actions": [{"action": "despawn", "target": "tag:coin"}]
     + [{"action": "spawn_prefab", "prefab": "coin", "at": position} for position in COINS]
     + put_back("Player", PLAYER_START) + put_back("Guard", GUARD_START)
     + [set_data("coins", 0), set_data("seconds", 0), set_data("state", "playing")]
     + [show("Menu", False), show("End", False), show("Score", True), show("Clock", True)]},
    {"id": "clock", "on": {"event": "tick"}, "when": [PLAYING],
     "actions": [{"action": "add_data", "target": "name:Player", "key": "seconds", "amount": 1 / 60}]},
    {"id": "roll", "on": {"event": "tick"}, "each": "name:Player", "when": [PLAYING],
     "actions": [{"action": "drive", "speed": 5, "x_input": "move_x", "z_input": "move_z"}]},
    {"id": "chase", "on": {"event": "tick"}, "each": "tag:enemy",
     "when": [PLAYING, {"check": "near", "of": "self", "to": "name:Player", "within": 7}],
     "actions": [{"action": "move_towards", "to": "name:Player", "speed": 2.5}]},
    {"id": "take coin", "on": {"event": "touch_began", "a": "tag:coin", "b": "name:Player"}, "when": [PLAYING],
     "actions": [{"action": "add_data", "target": "name:Player", "key": "coins", "amount": 1},
                 {"action": "raise", "topic": "coin"},
                 {"action": "despawn", "target": "self"}]},
    {"id": "win", "on": {"event": "tick"},
     "when": [PLAYING, {"check": "data", "of": "name:Player", "key": "coins", "op": ">=", "value": 3}],
     "actions": end("won", "You win")},
    {"id": "lose", "on": {"event": "touch_began", "a": "tag:enemy", "b": "name:Player"}, "when": [PLAYING],
     "actions": end("lost", "Caught!")},
]


def main(binary):
    with subprocess.Popen([binary, "serve"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as engine:
        def call(method, **params):
            engine.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n")
            engine.stdin.flush()
            answer = json.loads(engine.stdout.readline())
            if "error" in answer:
                sys.exit(f"{method} {params}\n{answer['error']}")
            return answer["result"]

        for entity in ENTITIES:
            call("world.spawn", **entity)
        ids = {}
        for part in INTERFACE:
            if "parent" in part:
                part = {**part, "parent_id": ids[part["parent"]]}
                del part["parent"]
            ids[part["name"]] = call("world.spawn", **part)["entity_u64"]
        call("world.register_prefab", prefab={"name": "coin", "root_components": {
            "name": {"name": "Coin", "tag": "coin"}, **COIN}})
        for rule in RULES:
            call("logic.add_rule", rule=rule)
        scene = call("scene.save", name="orb_run")["scene"]
        engine.stdin.close()
    with open(os.path.join(HERE, "orb_run.game.json"), "w") as file:
        json.dump(scene, file, indent=1)
        file.write("\n")


if __name__ == "__main__":
    main(sys.argv[1])
