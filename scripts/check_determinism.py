#!/usr/bin/env python3
"""Checks that this machine computes exactly the same game as every other one.

    scripts/check_determinism.py build/cabal_cli            compare with the stored answers
    scripts/check_determinism.py build/cabal_cli --write    store new answers after an intended change

It plays one fixed session that uses physics, joints, rules, clips, navigation, crowds, particles, terrain,
inverse kinematics and the renderer. Numbers are printed with all their digits, so equal text means equal
bits. The stored answers in tests/determinism/golden.json must hold on every supported CPU and system.
"""
import hashlib
import json
import os
import math
import random
import subprocess
import sys

GOLDEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tests", "determinism", "golden.json")
NS = 1_000_000_000


def at(x, y, z):
    return {"x": x, "y": y, "z": z}


def spawn(name, position, **more):
    components = more.pop("components", {})
    rotation = more.pop("rotation", None)
    scale = more.pop("scale", None)
    transform = {"position": position}
    if rotation:
        transform["rotation"] = rotation
    if scale:
        transform["scale"] = scale
    return "world.spawn", {"name": name, "components": {"transform": transform, **components}, **more}


def session():
    """The calls. They must be the same to the last bit everywhere, so only `random`, `math.sqrt` and
    plain arithmetic are used: `sum` and `**` depend on the Python version and the system."""
    dice = random.Random(7)
    box = {"Box": {"half_extents": at(0.5, 0.4, 0.3)}}
    shapes = [(box, "cube"), ({"Sphere": {"radius": 0.45}}, "sphere"),
              ({"Capsule": {"radius": 0.3, "half_height": 0.4}}, "sphere")]
    looks = ["brass_brushed", "oak_quartersawn", "velvet_crimson", "marble_carrara"]
    calls = [
        ("sim.start_recording", {}),
        spawn("Floor", at(0, -0.5, 0), scale=at(60, 1, 60), components={
            "collider": {"shape": {"Box": {"half_extents": at(0.5, 0.5, 0.5)}}},
            "mesh_renderer": {"mesh_asset": "cube", "material_slug": "plaster_lime"}}),
    ]
    for i in range(60):
        turn = [dice.uniform(-1, 1) for _ in range(4)]
        length = math.sqrt(turn[0] * turn[0] + turn[1] * turn[1] + turn[2] * turn[2] + turn[3] * turn[3])
        shape, mesh = shapes[i % 3]
        calls.append(spawn(f"Piece {i}", at(dice.uniform(-3, 3), 1 + i * 0.6, dice.uniform(-3, 3)),
                           rotation=dict(zip("xyzw", [t / length for t in turn])),
                           components={"collider": {"shape": shape}, "rigid_body": {"restitution": 0.3},
                                       "mesh_renderer": {"mesh_asset": mesh, "material_slug": looks[i % 4]}}))
    # 61, 62: a motor on a hinge with limits. 63: moved by clips. 64: driven by rules. 65-72: a crowd.
    calls += [
        spawn("Post", at(12, 3, 0), components={"collider": {"shape": box}}),
        spawn("Door", at(13, 3, 0), components={"collider": {"shape": box}, "rigid_body": {}}),
        spawn("Platform", at(-12, 1, 0)),
        spawn("Hunter", at(-9, 1, 9), tag="hunter", components={
            "collider": {"shape": {"Sphere": {"radius": 0.4}}}, "rigid_body": {"fixed_rotation": True}}),
    ]
    calls += [spawn(f"Walker {i}", at(-8 + i, 0, -8)) for i in range(8)]
    calls += [
        ("world.set_component", {"entity_id": 62, "component": "joint", "value": {
            "body_a": 61, "body_b": 62, "kind": "hinge", "anchor_a": at(0.5, 0, 0), "anchor_b": at(-0.5, 0, 0),
            "axis": at(0, 1, 0), "limits_enabled": True, "lower_limit": -1.1, "upper_limit": 0.9,
            "motor_enabled": True, "motor_speed": 1.7, "motor_max_force": 40}}),
        ("logic.add_rule", {"rule": {"id": "hunt", "on": {"event": "tick"}, "each": "tag:hunter", "actions": [
            {"action": "move_towards", "to": "name:Piece 7", "speed": 2.3}, {"action": "face", "to": "name:Piece 7"}]}}),
        ("logic.add_rule", {"rule": {"id": "steer", "on": {"event": "every", "ticks": 7}, "actions": [
            {"action": "drive", "target": "name:Piece 9", "speed": 3.1, "x_input": "x", "z_input": "z"}]}}),
        ("media.add_clip", {"clip": {"name": "glide", "duration_ns": 3 * NS, "looping": True, "tracks": [
            {"target_entity": 63, "property": prop, "keyframes": [
                {"time_ns": 0, "value": -12.0, "ease": first}, {"time_ns": NS, "value": 3.7, "ease": second},
                {"time_ns": 3 * NS, "value": -12.0}]}
            for prop, first, second in (("position.x", "glide", "whip"), ("position.y", "crisp", "exit"),
                                        ("rotation.yaw", "snap", "linear"))]}}),
        ("media.add_spring", {"spring": {"target_entity": 63, "property": "scale.x", "current": 1.0, "target": 2.5}}),
        ("ai.bake_navmesh", {"config": {"origin_x": -20, "origin_z": -20, "cell_size": 0.5, "cols": 80, "rows": 80},
                             "obstacles": [{"min": at(-3, 0, -3), "max": at(3, 2, 1)}]}),
        ("vfx.generate_terrain", {"config": {"seed": 9, "octaves": 5, "cols": 48, "rows": 48}}),
    ]
    for name, shape in (("smoke", {"Sphere": {"radius": 0.7}}), ("jet", {"Cone": {"angle_deg": 25, "radius": 0.2}}),
                        ("dust", {"Box": {"half_extents": at(1, 0.2, 1)}})):
        calls.append(("vfx.add_emitter", {"config": {"id": name, "shape": shape, "spawn_rate": 90, "drag": 0.3,
                                                     "turbulence_strength": 1.5, "turbulence_freq": 0.7, "seed": 5}}))
    calls += [("ai.add_crowd_agent", {"entity_id": 65 + i, "position": at(-8 + i, 0, -8), "goal": at(8 - i, 0, 8)})
              for i in range(8)]
    for k in range(10):
        calls += [
            ("sim.set_input", {"name": "x", "value": dice.uniform(-1, 1)}),
            ("sim.set_input", {"name": "z", "value": dice.uniform(-1, 1)}),
            ("sim.step", {"ticks": 60}), ("vfx.step", {"dt": 1 / 60}), ("ai.step_crowd", {"dt": 1 / 60}),
            ("physics.apply_impulse", {"entity_id": 1 + k * 5, "impulse": at(dice.uniform(-4, 4), 6, dice.uniform(-4, 4))}),
            ("physics.raycast", {"origin": at(-9, dice.uniform(0, 3), dice.uniform(-3, 3)), "dir": at(1, 0.03, 0.1)}),
            ("physics.spherecast", {"origin": at(0, 30, k / 5), "dir": at(0.1, -1, 0), "radius": 0.3}),
            ("ai.find_path", {"start": at(-9, 0, -9 + k), "goal": at(9, 0, 7 - k)}),
            ("vfx.sample_terrain", {"x": k * 1.3, "z": k * 0.7}),
            ("engine.status", {}),
        ]
    calls += [("world.inspect_entity", {"entity_id": i}) for i in (1, 2, 3, 62, 63, 64, 65)]
    calls += [
        ("vfx.solve_two_bone_ik", {"root": at(0, 1, 0), "len_upper": 0.45, "len_lower": 0.4,
                                   "target": at(0.4, 0.5, 0.2), "pole_hint": at(0, 0, 1)}),
        ("vfx.solve_fabrik_ik", {"joints": [at(0, i * 0.3, 0) for i in range(6)], "target": at(0.7, 0.6, 0.4)}),
        ("media.audio_probe", {"duration_ms": 200}),
        ("sim.events", {"limit": 500}),
    ]
    view = {"position": at(6, 5, 11), "target": at(0, 0.5, 0)}
    calls += [("render.screenshot", {"width": 240, "height": 136, "view": kind, "from": view, "image": False})
              for kind in ("shaded", "unlit", "normals", "depth", "entity_id")]
    return calls + [("sim.stop_recording", {})]


def play(binary):
    calls = session()
    lines = "".join(json.dumps({"jsonrpc": "2.0", "id": i, "method": m, "params": p}) + "\n"
                    for i, (m, p) in enumerate(calls))
    done = subprocess.run([binary, "serve"], input=lines, capture_output=True, text=True, timeout=120)
    answers = [json.loads(line) for line in done.stdout.splitlines()]
    if len(answers) != len(calls):
        sys.exit(f"the engine answered {len(answers)} of {len(calls)} calls\n{done.stderr[-2000:]}")
    for (method, _), answer in zip(calls, answers):
        if "error" in answer:
            sys.exit(f"{method} was refused: {json.dumps(answer['error'])[:600]}")
    return [(method, json.dumps(answer["result"])) for (method, _), answer in zip(calls, answers)]


def main():
    if len(sys.argv) not in (2, 3) or sys.argv[2:] not in ([], ["--write"]):
        sys.exit(__doc__)
    found = play(sys.argv[1])
    digests = [[method, hashlib.sha256(text.encode()).hexdigest()[:16]] for method, text in found]
    if sys.argv[2:]:
        os.makedirs(os.path.dirname(GOLDEN), exist_ok=True)
        with open(GOLDEN, "w") as out:
            out.write("[\n" + ",\n".join(json.dumps(d) for d in digests) + "\n]\n")
        print(f"stored {len(digests)} answers")
        return
    with open(GOLDEN) as stored:
        golden = json.load(stored)
    if [d[0] for d in golden] != [d[0] for d in digests]:
        sys.exit("the session has changed since the answers were stored: run with --write")
    wrong = [i for i, (a, b) in enumerate(zip(golden, digests)) if a != b]
    for i in wrong[:12]:
        print(f"call {i} {found[i][0]}: {found[i][1][:300]}")
    if wrong:
        kinds = sorted({found[i][0] for i in wrong})
        sys.exit(f"{len(wrong)} of {len(golden)} answers differ from the stored ones: {', '.join(kinds)}")
    print(f"all {len(golden)} answers are the same, bit for bit")


if __name__ == "__main__":
    main()
