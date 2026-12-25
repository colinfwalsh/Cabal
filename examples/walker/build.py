#!/usr/bin/env python3
"""Builds walker.game.json by calling the engine, the way an agent would.

    examples/walker/build.py build/cabal_cli
"""
import json
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def at(x, y, z):
    return {"x": x, "y": y, "z": z}


def block(name, position, size, material, **more):
    """A solid box that never moves. The collider is scaled with the entity."""
    return {"name": name, "components": {
        "transform": {"position": position, "scale": size, **more},
        "mesh_renderer": {"mesh_asset": "cube", "material_slug": material},
        "collider": {"shape": {"Box": {"half_extents": at(0.5, 0.5, 0.5)}}}}}


# --- The yard. The way leads along x: stairs, a landing, a ramp, rubble, a wrecking ball ---

RISE, RUN, STEPS = 0.17, 0.3, 5
TOP = RISE * STEPS
RAMP_FROM, RAMP_TO = -3.5, -1.0


def ramp():
    """A plank whose upper side leads from the landing to the ground."""
    length, tilt = math.hypot(RAMP_TO - RAMP_FROM, TOP), math.atan2(TOP, RAMP_TO - RAMP_FROM)
    thick = 0.2
    middle = at((RAMP_FROM + RAMP_TO) / 2 - math.sin(tilt) * thick / 2, TOP / 2 - math.cos(tilt) * thick / 2, 0)
    turn = {"x": 0, "y": 0, "z": -math.sin(tilt / 2), "w": math.cos(tilt / 2)}
    return block("Ramp", middle, at(length, thick, 2), "oak_quartersawn", rotation=turn)


YARD = [
    {"name": "Sun", "components": {
        "transform": {"rotation": {"x": 0.38, "y": 0.2, "z": 0.3, "w": 0.85}},
        "light": {"kind": "directional", "intensity": 2.5}}},
    block("Floor", at(0, -0.5, 0), at(30, 1, 10), "paving"),
    *[block(f"Step {i}", at(-6 + RUN * (i - 0.5), RISE * i / 2, 0), at(RUN, RISE * i, 2), "oak_quartersawn")
      for i in range(1, STEPS + 1)],
    block("Landing", at((-4.5 + RAMP_FROM) / 2, TOP / 2, 0), at(RAMP_FROM + 4.5, TOP, 2), "oak_quartersawn"),
    ramp(),
]

PAVING = {"name": "paving", "color": {"r": 0.2, "g": 0.21, "b": 0.19}, "roughness": 0.9}
# Bad bricks: they come apart where they land, into pieces the size of a fist to a shoe box.
BAD_BRICK = {"name": "bad brick", "density_kg_m3": 1900, "hardness": 20, "fragment_mm": 250,
             "tension_kpa": 30, "shear_kpa": 50, "compression_kpa": 1000,
             "look": {"color": {"r": 0.3, "g": 0.1, "b": 0.06}, "inside_color": {"r": 0.36, "g": 0.15, "b": 0.1},
                      "dust": 0.05, "dust_sec": 2}}
SLABS = [("Lower slab", at(0.4, 2.0, -1.3)), ("Upper slab", at(2.2, 3.2, -1.2))]


def slab(name, position):
    """Hangs in the air when the game begins, a little tilted, and falls with the first tick."""
    size = at(3.0, 0.2, 1.7)
    return {"name": name, "size": size, "voxel_mm": 50, "grounded": False, "position": position,
            "rotation": {"x": 0.03, "y": 0.0, "z": 0.04, "w": math.sqrt(1 - 0.03 ** 2 - 0.04 ** 2)},
            "recipe": {"steps": [{"do": "fill", "material": "bad brick", "box": {"min": at(0, 0, 0), "size": size}}]}}


# A ball on a chain hangs beside a post, pulled back along the way. A rule lets it go when the walker comes near.
CHAIN, BALL_SIZE, PULLED = 3.0, 0.6, math.radians(75)
HOOK = at(8, 4.2, 0)
CRANE = [
    block("Post", at(8, 2.3, -2.5), at(0.3, 4.6, 0.3), "timber_weathered"),
    block("Beam", at(8, 4.4, -1.2), at(0.24, 0.24, 2.9), "timber_weathered"),
]
BALL = {"name": "Ball", "components": {
    "transform": {
        "position": at(HOOK["x"] + CHAIN * math.sin(PULLED), HOOK["y"] - CHAIN * math.cos(PULLED), 0),
        "rotation": {"x": 0, "y": 0, "z": math.sin(PULLED / 2), "w": math.cos(PULLED / 2)}},
    "collider": {"shape": {"Sphere": {"radius": BALL_SIZE / 2}}},
    # Kinematic: nothing moves it until the rule "let the ball go" makes it a body like any other.
    "rigid_body": {"mass": 60, "is_kinematic": True}}}
BALL_PARTS = [
    {"name": "Iron", "components": {
        "transform": {"scale": at(BALL_SIZE, BALL_SIZE, BALL_SIZE)},
        "mesh_renderer": {"mesh_asset": "sphere", "material_slug": "cast_iron_painted"}}},
    {"name": "Chain", "components": {
        "transform": {"position": at(0, CHAIN / 2, 0), "scale": at(0.04, CHAIN, 0.04)},
        "mesh_renderer": {"mesh_asset": "cylinder", "material_slug": "steel_brushed"}}},
]

# --- The walker: a capsule that walks, and a model that follows it ---

WALKER = {"name": "Walker", "position": at(-8, 0, 0), "data": {"steps": 0}, "components": {
    "transform": {"position": at(-8, 0, 0), "rotation": {"x": 0, "y": -math.sqrt(0.5), "z": 0, "w": math.sqrt(0.5)}},
    "collider": {"shape": {"Capsule": {"radius": 0.25, "half_height": 0.65}}, "offset": at(0, 0.9, 0)},
    # It stays upright, and what is lower than `step_height` it walks over instead of into.
    "rigid_body": {"mass": 70, "fixed_rotation": True, "friction": 0, "step_height": 0.35},
    "mesh_renderer": {"mesh_asset": "figure"},
    "animator": {"machine": "person"}}}

# What they carry: children of the walker that follow one of its joints.
CARRIED = [
    {"name": "Hat", "components": {
        "transform": {"scale": at(0.21, 0.13, 0.23)},
        "mesh_renderer": {"mesh_asset": "cylinder", "material_slug": "enamel_rolled_crimson"},
        "follow": {"joint": "head", "offset": at(0, 0.23, 0)}}},
    {"name": "Lamp", "components": {
        "transform": {"scale": at(0.1, 0.14, 0.1)},
        "mesh_renderer": {"mesh_asset": "sphere", "material_slug": "brass_brushed"},
        "light": {"kind": "point", "intensity": 3, "range": 4},
        "follow": {"joint": "hand_l", "offset": at(0, -0.15, 0.03)}}},
]

# What the figure does, as data. `at` is the speed at which a clip shows alone.
PERSON = {
    "name": "person", "model": "figure", "start": "ground",
    "states": [
        {"name": "ground", "by": "speed", "blend": [
            {"clip": "idle", "at": 0}, {"clip": "walk", "at": 1.2}, {"clip": "run", "at": 3}]},
        {"name": "air", "clip": "fall"},
        # Limp: no clip, the limbs are bodies on joints and fall as they like.
        {"name": "down", "limp": True},
        # On the way up it does nothing else. The clip takes 1.2 seconds like this, and that is the time to get up.
        {"name": "up", "clip": "idle", "speed": 2.5, "once": True}],
    "transitions": [
        # `hit` is how much faster a blow would make the walker, in m/s. A thrown brick gives 0.8.
        {"to": "down", "when": [{"check": "hit", "op": ">", "value": 2}]},
        # Without `when` the next state comes when this one is over: here when all limbs lie still.
        {"from": "down", "to": "up", "seconds": 1.2},
        {"from": "up", "to": "ground"},
        {"from": "ground", "to": "air", "when": [{"check": "grounded", "negate": True}], "seconds": 0.15},
        {"from": "air", "to": "ground", "when": [{"check": "grounded"}], "seconds": 0.15}],
    # The arm waves while the legs do what they do. A state without a clip leaves the arm to them.
    "layers": [{"name": "arm", "joints": ["upper_arm_r"], "start": "rest",
                "states": [{"name": "rest"}, {"name": "wave", "clip": "wave"}],
                "transitions": [
                    {"from": "rest", "to": "wave", "when": [{"check": "input", "name": "wave", "op": ">", "value": 0}]},
                    {"from": "wave", "to": "rest", "when": [{"check": "input", "name": "wave", "value": 0}]}]}],
    # Where a foot comes down.
    "markers": [{"clip": clip, "at": seconds, "raise": "step"}
                for clip, seconds in (("walk", 0.0), ("walk", 0.5), ("run", 0.0), ("run", 0.34))],
}

# --- The rules ---

CAMERA_FROM = at(0, 1.9, 5.5)
CAMERA = {"name": "Camera", "components": {
    "transform": {"position": at(-8, 1.9, 5.5), "rotation": {"x": -0.0998, "y": 0, "z": 0, "w": 0.995}},
    "camera": {"fov_deg": 45}}}

INTERFACE = [
    {"name": "Steps", "components": {"ui": {
        "kind": "text", "size": 40, "bold": True, "x": 32, "y": 32, "background": "panel", "padding": 16, "radius": 16,
        "text": "{Walker.steps} steps"}}},
    {"name": "Keys", "components": {"ui": {
        "kind": "text", "size": 30, "anchor": "bottom", "y": -32, "background": "panel", "padding": 16, "radius": 16,
        "text": "W A S D walk, Shift runs, Space jumps, 1 waves"}}},
]


def drive(speed):
    """Gets going and turns as somebody with a weight does."""
    return {"action": "drive", "x_input": "move_x", "z_input": "move_z", "speed": speed, "acceleration": 6, "turn_speed": 360}


# Not in the air, not lying down and not on the way up.
STANDS = {"check": "animating", "of": "self", "name": "ground"}
RUNS = {"check": "input", "name": "run", "op": ">", "value": 0}
RULES = [
    {"id": "slabs fall", "on": {"event": "start"}, "actions": [{"action": "set_collapse", "on": True}]},
    {"id": "walk", "on": {"event": "tick"}, "each": "name:Walker", "when": [STANDS, {**RUNS, "negate": True}],
     "actions": [drive(1.2)]},
    {"id": "run", "on": {"event": "tick"}, "each": "name:Walker", "when": [STANDS, RUNS], "actions": [drive(3)]},
    {"id": "jump", "on": {"event": "input_pressed", "name": "jump"}, "each": "name:Walker", "when": [STANDS],
     "actions": [{"action": "impulse", "impulse": at(0, 280, 0)}]},
    {"id": "let the ball go", "on": {"event": "tick"}, "each": "name:Walker", "once": True,
     "when": [{"check": "position", "axis": "x", "op": ">", "value": 6.9}],
     "actions": [{"action": "set_component", "target": "name:Ball", "component": "rigid_body",
                  "value": {"is_kinematic": False}}]},
    {"id": "count steps", "on": {"event": "topic", "topic": "step"},
     "actions": [{"action": "add_data", "target": "name:Walker", "key": "steps", "amount": 1}]},
    {"id": "over the edge", "on": {"event": "tick"}, "each": "name:Walker",
     "when": [{"check": "position", "axis": "y", "op": "<", "value": -10}],
     "actions": [{"action": "teleport", "at": WALKER["position"]}, {"action": "set_velocity", "velocity": at(0, 0, 0)}]},
    {"id": "camera", "on": {"event": "tick"},
     "actions": [{"action": "teleport", "target": "name:Camera", "to": "name:Walker", "at": CAMERA_FROM}]},
]


def main(binary):
    command = [binary, "serve", "--project", HERE]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as engine:
        def call(method, **params):
            engine.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n")
            engine.stdin.flush()
            answer = json.loads(engine.stdout.readline())
            if "error" in answer:
                sys.exit(f"{method} {params}\n{answer['error']}")
            return answer["result"]

        call("project.import_mesh", path="figure.glb")
        call("material.set", **PAVING)
        for entity in YARD + [CAMERA]:
            call("world.spawn", **entity)
        call("voxel.set_material", **BAD_BRICK)
        for name, position in SLABS:
            made = call("voxel.create", **slab(name, position))
            # Without a rigid body it would hang there for good. What it weighs is up to its voxels.
            call("world.set_rigid_body", entity_id=made["entity_u64"], friction=0.8)
        call("animator.set_machine", machine=PERSON)
        walker = call("world.spawn", **WALKER)["entity_u64"]
        for thing in CARRIED:
            call("world.spawn", **thing, parent_id=walker)
        for part in CRANE:
            call("world.spawn", **part)
        ball = call("world.spawn", **BALL)["entity_u64"]
        for part in BALL_PARTS:
            call("world.spawn", **part, parent_id=ball)
        hook = call("world.spawn", name="Hook", position=HOOK)["entity_u64"]
        # Without `body_b` it hangs from the world. The hook is `CHAIN` above the ball, seen from the ball.
        call("world.set_joint", entity_id=hook, body_a=ball, kind="hinge", anchor_a=at(0, CHAIN, 0), axis=at(0, 0, 1))
        for text in INTERFACE:
            call("world.spawn", **text)
        for rule in RULES:
            call("logic.add_rule", rule=rule)
        scene = call("scene.save", name="walker", voxels=True)["scene"]
        engine.stdin.close()
    with open(os.path.join(HERE, "walker.game.json"), "w") as file:
        json.dump(scene, file, indent=1)
        file.write("\n")


if __name__ == "__main__":
    main(sys.argv[1])
