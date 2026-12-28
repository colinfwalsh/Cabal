#!/usr/bin/env python3
"""Checks that this machine computes exactly the same game as every other one.

    scripts/check_determinism.py build/cabal_cli            compare with the stored answers
    scripts/check_determinism.py build/cabal_cli --threads 8    the same with 8 threads for physics and pictures
    scripts/check_determinism.py build/cabal_cli --write    store new answers after an intended change

It plays one fixed session that uses physics, joints, rules, clips, navigation, crowds, particles,
inverse kinematics, the renderer, buildings of voxels, pictures of them, sounds and interfaces. At the same time a second
engine plays examples/load_bearing from the beginning to the end, as its play tests do, and a third one shows the mill
with its textures, whole and broken. A fourth one shows the mill in haze, under several skies and as an eye sees it that
gets used to the dark. In a fifth one twelve people with legs leave a house, and rubble closes the door that they are
walking to. In a sixth one things fall on hills, and the ground changes under them. Numbers are printed with all their digits, so equal text means equal bits. The stored answers in
tests/determinism/golden.json must hold on every supported CPU and system.
"""
import argparse
import concurrent.futures
import hashlib
import json
import os
import math
import random
import sys

import evacuation

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
from with_input import run_with_input  # noqa: E402

HOME = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
GOLDEN = os.path.join(HOME, "tests", "determinism", "golden.json")
MILL = os.path.join(HOME, "examples", "mill")
ORB_RUN = os.path.join(HOME, "examples", "orb_run")
LOAD_BEARING = os.path.join(HOME, "examples", "load_bearing")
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
            ("engine.status", {}),
        ]
    calls += [("world.inspect_entity", {"entity_id": i}) for i in (1, 2, 3, 62, 63, 64, 65)]
    calls += [
        ("vfx.solve_two_bone_ik", {"root": at(0, 1, 0), "len_upper": 0.45, "len_lower": 0.4,
                                   "target": at(0.4, 0.5, 0.2), "pole_hint": at(0, 0, 1)}),
        ("vfx.solve_fabrik_ik", {"joints": [at(0, i * 0.3, 0) for i in range(6)], "target": at(0.7, 0.6, 0.4)}),
        ("audio.listen", {"ticks": 12, "rewind": True}),
        ("sim.events", {"limit": 500}),
    ]
    view = {"position": at(6, 5, 11), "target": at(0, 0.5, 0)}
    calls += [("render.screenshot", {"width": 240, "height": 136, "view": kind, "from": view, "image": False})
              for kind in ("shaded", "unlit", "normals", "depth", "entity_id")]
    return calls + [("sim.stop_recording", {})] + voxel_session() + sound_session() + interface_session()


def voxel_session():
    """Buildings of voxels: put up, looked at, blown apart, saved, taken back and replayed."""
    dice = random.Random(11)
    house, tower, barrel = 0, 1, 2  # the ids that a cleared game gives
    window = {"params": {"w": 1}, "steps": [
        {"do": "carve", "box": {"min": at(0, 1, -0.2), "size": at("w", 1, 0.8)}},
        {"do": "fill", "material": "concrete", "box": {"min": at(0, 0.8, 0), "size": at("w", 0.2, 0.4)}}]}
    storey = {"steps": [
        {"do": "fill", "material": "brick", "box": {"min": at(0, 0, 0), "size": at(9.6, 2.8, 0.4)}},
        {"do": "fill", "material": "brick", "box": {"min": at(0, 0, 9.2), "size": at(9.6, 2.8, 0.4)}},
        {"do": "fill", "material": "brick", "box": {"min": at(0, 0, 0), "size": at(0.4, 2.8, 9.6)}},
        {"do": "fill", "material": "brick", "box": {"min": at(9.2, 0, 0), "size": at(0.4, 2.8, 9.6)}},
        {"do": "fill", "material": "concrete", "box": {"min": at(0, 2.8, 0), "size": at(9.6, 0.2, 9.6)}},
        {"do": "repeat", "count": 3, "offset": at(2.6, 0, 0), "steps": [
            {"do": "place", "module": "window", "at": at(1.2, 0, 0), "with": {"w": 1.4}}]},
        {"do": "place", "module": "window", "at": at(0, 0, 6), "turn": 90}]}
    recipe = {"modules": {"window": window, "storey": storey}, "steps": [
        {"do": "repeat", "count": 2, "offset": at(0, 3, 0), "steps": [{"do": "place", "module": "storey"}]},
        {"do": "paint", "material": "steel", "sphere": {"center": at(0.3, 3, 0.3), "radius": 1.3}},
        {"do": "fix", "box": {"min": at(0, 0, 0), "size": at(9.6, 0.2, 9.6)}}]}
    round_shapes = {"steps": [
        {"do": "fill", "material": "steel",
         "cylinder": {"from": at(1.6, 0, 1.6), "to": at(2.1, 5, 1.3), "radius": 0.7}},
        {"do": "carve", "capsule": {"from": at(0.4, 1, 1.6), "to": at(3, 2.2, 1.7), "radius": 0.33}}]}
    calls = [("scene.clear", {})]
    for name, density, hardness in (("brick", 1800, 60), ("concrete", 2400, 180), ("steel", 7850, 900)):
        calls.append(("voxel.set_material", {  # all of it, because some of these names are known
            "name": name, "density_kg_m3": density, "hardness": hardness, "tension_kpa": 0, "compression_kpa": 0,
            "shear_kpa": 0, "fragment_mm": 200, "fragment_stretch": 1}))
    calls += [
        ("sim.keep_states", {"every": 5}),
        ("sim.start_recording", {}),
        ("voxel.create", {"name": "House", "size": at(9.6, 6.4, 9.6), "position": at(-3.3, 0, 1.7),
                          "rotation": {"x": 0, "y": 0.28, "z": 0, "w": 0.96}, "recipe": recipe}),
        ("voxel.create", {"name": "Tower", "size": at(3.2, 6.4, 3.2), "voxel_mm": 50, "position": at(6, 0, -4),
                          "recipe": round_shapes}),
        spawn("Barrel", at(1, 1, 1)),
        ("logic.add_rule", {"rule": {"id": "bang", "on": {"event": "every", "ticks": 12}, "actions": [
            {"action": "explode", "target": "name:Barrel", "radius": 2.5, "power": 900, "pieces": False}]}}),
        ("voxel.describe", {"entity_id": house}),
        ("voxel.describe", {"entity_id": tower}),
        ("voxel.slice", {"entity_id": house, "axis": "y", "at": 1.5}),
        ("voxel.edit", {"entity_id": house, "space": "world", "recipe": {"steps": [
            {"do": "carve", "sphere": {"center": at(0.07, 1.3, -0.45), "radius": 1.1}}]}}),
    ]
    for i in range(12):
        along, across = dice.uniform(0, 9.6), dice.choice([0.2, 4.8, 9.4])  # in the house, which is turned
        place = at(-3.3 + 0.8432 * along + 0.5376 * across, dice.uniform(0, 6),
                   1.7 - 0.5376 * along + 0.8432 * across)
        if i % 5 == 4:
            place = at(7.5 + dice.uniform(-1, 1), dice.uniform(0, 5), -2.5)  # at the tower
        calls.append(("voxel.raycast", {"origin": at(20, 9, 15), "dir": at(place["x"] - 20, place["y"] - 9,
                                                                         place["z"] - 15)}))
        calls.append(("voxel.explode", {"at": place, "radius": dice.uniform(0.5, 4), "power": dice.randint(100, 3000),
                                        "pieces": False, "dry_run": i % 4 == 3}))
        calls.append(("sim.step", {"ticks": 3}))
    return calls + [
        ("voxel.describe", {"entity_id": house}),
        ("voxel.slice", {"entity_id": tower, "axis": "x", "at": 1.6}),
        ("engine.status", {}),
        ("sim.events", {"limit": 100}),
        ("scene.save", {"voxels": True}),
        ("tx.begin", {}),
        ("voxel.explode", {"at": at(6.5, 2, -3), "radius": 3, "power": 5000, "pieces": False}),
        ("world.despawn", {"entity_id": house}),
        ("engine.status", {}),
        ("tx.rollback", {}),
        ("engine.status", {}),
        ("sim.stop_recording", {}),
        ("sim.list_states", {}),
        ("sim.rewind", {"tick": 20}),
        ("scene.save", {"voxels": True}),
        ("sim.step", {"ticks": 20}),
        ("engine.status", {}),
    ] + collapse_session()


def collapse_session():
    """A hall and a floor that is too long: checked, shot at with lumps that fly off, and falling down."""
    hall, floor = 0, 1
    walls = {"brick masonry": {"density_kg_m3": 1800, "hardness": 150, "tension_kpa": 200, "compression_kpa": 3400,
                               "shear_kpa": 200, "fragment_mm": 250},
             "reinforced concrete": {"density_kg_m3": 2500, "hardness": 1200, "tension_kpa": 5000,
                                     "compression_kpa": 25000, "shear_kpa": 5600, "fragment_mm": 700}}
    pillars = [{"do": "fill", "material": "reinforced concrete", "box": {"min": at(x, 0, z), "size": at(0.8, 2.8, 0.8)}}
               for x in (0.4, 5.2) for z in (0.4, 5.2)]
    house = pillars + [
        {"do": "fill", "material": "reinforced concrete", "box": {"min": at(0.4, 2.8, 0.4), "size": at(5.6, 0.4, 5.6)}},
        {"do": "fill", "material": "brick masonry", "box": {"min": at(0.4, 3.2, 0.4), "size": at(5.6, 2.4, 5.6)}},
        {"do": "carve", "box": {"min": at(0.8, 3.2, 0.8), "size": at(4.8, 2.4, 4.8)}}]
    span = [{"do": "fill", "material": "brick masonry", "box": {"min": at(0, 0, 0), "size": at(0.8, 3, 1.6)}},
            {"do": "fill", "material": "brick masonry", "box": {"min": at(0, 2.8, 0), "size": at(9.6, 0.2, 1.6)}}]
    shots = [{"at": at(x, 1.2, -2.4), "radius": 1.5, "power": 16000} for x in (-2.4, 2.4)]
    return [("scene.clear", {})] + [("voxel.set_material", {"name": name, **values}) for name, values in walls.items()] + [
        ("voxel.create", {"name": "Hall", "size": at(6.4, 6.4, 6.4), "position": at(-3.2, 0, -3.2),
                          "recipe": {"steps": house}}),
        ("voxel.create", {"name": "Floor", "size": at(9.6, 3.2, 3.2), "position": at(8, 0, 0),
                          "rotation": {"x": 0, "y": 0.28, "z": 0, "w": 0.96}, "recipe": {"steps": span}}),
        ("voxel.check", {"entity_id": hall}),
        ("voxel.check", {"entity_id": floor}),
        ("sim.keep_states", {"every": 10}),
        ("sim.start_recording", {}),
        ("voxel.set_collapse", {"on": True}),
        ("voxel.explode", {**shots[0], "dry_run": True}),
        ("voxel.explode", shots[0]),
        ("voxel.explode", shots[1]),
        ("sim.step", {"ticks": 10}),
        ("voxel.check", {"entity_id": hall}),
        ("sim.step", {"ticks": 20}),
        ("scene.save", {"voxels": True}),
        ("sim.step", {"ticks": 30}),
        ("sim.events", {"kinds": ["topic", "problem"], "limit": 100}),
        ("voxel.describe", {"entity_id": hall}),
        ("voxel.describe", {"entity_id": floor}),
        ("engine.status", {}),
        ("sim.stop_recording", {}),
        ("sim.rewind", {"tick": 20}),
        ("sim.step", {"ticks": 40}),
        ("engine.status", {}),
    ] + mill_session() + picture_session()


def mill_session():
    """The example of the mill: blown up, rewound, blown up the same way, then on the other side. At last the
    reinforced mill, which stands."""
    def game(name):
        with open(os.path.join(MILL, name)) as file:
            return ("scene.load", {"scene": json.load(file)})

    mill = {"entity_id": 1}
    attack = [("sim.step", {"ticks": 100}), ("sim.step", {"ticks": 200}), ("sim.step", {"ticks": 200}),
              ("voxel.describe", mill), ("engine.status", {})]
    west, east = ([("sim.set_input", {"name": side, "value": 1})] + attack for side in ("west", "east"))
    back = [("sim.rewind", {"tick": 30}), ("engine.status", {})]
    return [game("mill.game.json"), ("voxel.check", mill), ("sim.keep_states", {"every": 30}), ("sim.step", {"ticks": 30}),
            ("engine.status", {})] + west + back + west + back + east + [
        game("mill_reinforced.game.json"), ("voxel.check", mill)] + west + [("voxel.check", mill)]


def picture_session():
    """A hall that is looked at: whole, blown open with its lumps in the air, whole again, and fallen."""
    hall = 0
    looks = {"brick masonry": {}, "reinforced concrete": {"roughness": 0.5}, "moss": {"color": {"r": 0.1, "g": 0.2, "b": 0.05}}}
    pillars = [{"do": "fill", "material": "reinforced concrete", "box": {"min": at(x, 0, z), "size": at(0.8, 2.8, 0.8)}}
               for x in (0.4, 5.2) for z in (0.4, 5.2)]
    steps = pillars + [
        {"do": "fill", "material": "reinforced concrete", "box": {"min": at(0.4, 2.8, 0.4), "size": at(5.6, 0.4, 5.6)}},
        {"do": "fill", "material": "brick masonry", "box": {"min": at(0.4, 3.2, 0.4), "size": at(5.6, 2.4, 5.6)}},
        {"do": "carve", "box": {"min": at(0.8, 3.2, 0.8), "size": at(4.8, 2.4, 4.8)}},
        {"do": "paint", "material": "moss", "sphere": {"center": at(6, 3.4, 5.6), "radius": 1.2}}]
    ground = {"mesh_renderer": {"mesh_asset": "cube", "material_slug": "plaster_lime"}}
    view = {"position": at(9, 6, 13), "target": at(0, 2.2, 0)}

    def look(kind="shaded"):
        return "render.screenshot", {"width": 240, "height": 136, "view": kind, "from": view, "image": False}

    return [
        ("scene.clear", {}),
        *[("voxel.set_material", {"name": name, "density_kg_m3": 2000, "hardness": 150, "tension_kpa": 400,
                                  "compression_kpa": 9000, "shear_kpa": 500, "fragment_mm": 400, "look": look_})
          for name, look_ in looks.items()],
        ("voxel.materials", {}),
        ("voxel.create", {"name": "Hall", "size": at(6.4, 6.4, 6.4), "position": at(-3.2, 0, -3.2),
                          "recipe": {"steps": steps}}),
        spawn("Ground", at(0, -0.5, 0), scale=at(40, 1, 40), components=ground),
        look(), look("normals"), look("depth"), look("entity_id"),
        ("render.pick", {"x": 120, "y": 68, "width": 240, "height": 136, "from": view}),
        ("tx.begin", {}),
        ("voxel.explode", {"at": at(2.8, 4.4, 2.8), "radius": 1.6, "power": 3000}),
        look(), look("entity_id"),
        ("tx.rollback", {}),
        look(),
        ("voxel.set_collapse", {"on": True}),
        ("voxel.explode", {"at": at(-2.4, 1.2, 2.4), "radius": 1.5, "power": 16000}),
        ("voxel.explode", {"at": at(2.4, 1.2, 2.4), "radius": 1.5, "power": 16000}),
        ("sim.step", {"ticks": 40}),
        look(), look("entity_id"),
        ("render.screenshot", {"width": 160, "height": 90, "focus": hall, "image": False}),
        ("engine.status", {}),
    ]


def sound_session():
    """Sources that move and end, a rule that starts and stops sounds, a plate that lands, and at last the mill
    that falls. Each listening answers with the hash of its samples."""
    def box(x, y, z):
        return {"collider": {"shape": {"Box": {"half_extents": at(x, y, z)}}}}

    def sounds(name, *actions):
        return ("logic.add_rule", {"rule": {"id": name, "on": {"event": "input_pressed", "name": name}, "actions": actions}})

    source = {"clip_asset": "pad", "looping": True, "group": "music", "fade": 0.2}
    spinner = {"rigid_body": {"mass": 5, "use_gravity": False, "linear_vel": at(3, 0, 0)}, **box(0.1, 0.1, 0.1)}
    plate = {"rigid_body": {"mass": 28}, **box(0.3, 0.01, 0.15)}
    with open(os.path.join(MILL, "mill.game.json")) as file:
        mill = json.load(file)
    return [
        ("scene.clear", {}),
        spawn("Radio", at(5, 3, 10), components={"audio_source": source}),
        spawn("Bird", at(-6, 4, 6), components={"audio_source": {"clip_asset": "chip", "looping": True, "pitch": 1.7}, **spinner}),
        spawn("Floor", at(0, -0.5, 0), components=box(10, 0.5, 10), data={"sound_material": "concrete"}),
        spawn("Plate", at(0, 1.01, 0), components=plate, data={"sound_material": "steel"}),
        sounds("beep", {"action": "play_sound", "clip": "tone", "looping": True, "at": at(-4, 1, 2), "fade": 0.1}),
        sounds("hush", {"action": "stop_sound", "clip": "tone"}),
        ("audio.set_volumes", {"music": 0.5}),
        ("audio.listen", {"ticks": 20, "rewind": True}),
        ("sim.set_input", {"name": "beep", "value": 1}),
        ("audio.listen", {"ticks": 90}),
        ("sim.set_input", {"name": "hush", "value": 1}),
        ("audio.play", {"clip": "drum", "pitch": 0.7}),
        ("audio.listen", {"ticks": 60}),
        ("audio.list", {}),
        ("engine.status", {}),
        ("scene.load", {"scene": mill}),
        ("sim.step", {"ticks": 30}),
        ("sim.set_input", {"name": "west", "value": 1}),
        ("audio.listen", {"ticks": 300}),
        ("engine.status", {}),
    ]


def interface_session():
    """One interface with every kind of element, in pictures of several shapes and sizes. Then orb_run from its menu
    to "Play again", rewound to the menu and played the same way."""
    def element(name, parent=None, data=None, **ui):
        more = {"parent_id": parent} if parent is not None else {}
        return spawn(name, at(0, 0, 0), components={"ui": ui}, data=data or {}, **more)

    def trees():
        return [("ui.tree", {"width": wide, "height": high, "all": True})
                for wide, high in ((1920, 1080), (640, 360), (3840, 2160), (1024, 768), (608, 1080))]

    def picture(wide, high):
        return "render.screenshot", {"width": wide, "height": high, "ui": True, "image": False,
                                     "from": {"position": at(4, 3, 7), "target": at(0, 0, 0)}}

    with open(os.path.join(ORB_RUN, "orb_run.game.json")) as file:
        orb_run = json.load(file)

    def turn(name, value):
        return "sim.set_input", {"name": name, "value": value}

    # The way to the three coins, as in the example's own tests.
    round_won = [turn("move_z", -1), ("sim.step", {"ticks": 60}), turn("move_z", 0), turn("move_x", -1),
                 ("sim.step", {"ticks": 65}), ("ui.tree", {}), turn("move_x", 0), turn("move_z", -1),
                 ("sim.step", {"ticks": 275}), turn("move_z", 0), ("ui.tree", {}), ("engine.status", {})]
    start, again = (("ui.press", {"of": "name:" + name}) for name in ("Start", "Play again"))
    card, row, yes = 1, 5, 7
    return [
        ("scene.clear", {}),
        spawn("Player", at(0, 0, 0), data={"score": 1234.5, "health": 0.35, "label": "Áé ß – 100 %"},
              components={"mesh_renderer": {"mesh_asset": "cube", "material_slug": "brass"}}),
        ("ui.set_image", {"name": "map", "path": "map.png", "sha256": "0" * 64, "width": 300, "height": 200}),
        element("Card", kind="panel", anchor="center", fill="width", margin=24, max_width=700, arrange="column", gap=13,
                padding=31, radius=24, border=3, background="panel", background_to="raised", gradient="across"),
        element("Heading", card, kind="text", size=71, bold=True, text="Wave AV To"),
        element("Long", card, kind="text", size=33, wrap=True, text_align="middle",
                text="{Player.label}: a line that is too long for a narrow picture, and\nthe next one."),
        element("Health", card, kind="bar", value="{Player.health}", max="1", fill="width", height=22, radius=11, color="bad"),
        element("Row", card, kind="panel", arrange="row", gap=7, fill="width", justify="end", align="middle"),
        element("Map", row, kind="image", image="map", width=90, height=60),
        element("Yes", row, kind="button", text="Yes", focus=True),
        element("No", row, kind="button", text="No", enabled=False),
        element("More", row, kind="button", text="More"),
        element("Score", kind="text", x=20, y=20, size=48, text="{Player.score:0,000.0} {tick} {time:m:ss.00} {state_hash}"),
        element("Too long", kind="text", anchor="bottom_right", max_width=150, wrap=False, size=30, text="cut off at the edge"),
        element("Veil", kind="panel", anchor="bottom", width=200, height=50, opacity=0.37, background="accent"),
        ("logic.add_rule", {"rule": {"id": "yes", "on": {"event": "ui_pressed", "a": "name:Yes"}, "actions": [
            {"action": "add_data", "target": "name:Player", "key": "score", "amount": 0.1}]}}),
        *trees(), picture(640, 360), picture(270, 480),
        ("ui.next_focus", {"direction": "right"}), ("ui.next_focus", {"from": yes, "direction": "right"}),
        ("ui.press", {"entity_id": yes}), ("sim.step", {"ticks": 95}), ("ui.tree", {}), ("engine.status", {}),
        ("scene.load", {"scene": orb_run}), ("sim.keep_states", {"every": 30}), ("sim.step", {"ticks": 30}),
        *trees(), start, *round_won, *trees(), picture(640, 360), again, *round_won,
        ("sim.rewind", {"tick": 30}), start, *round_won,
    ]


def surface_session():
    """Pictures as materials: the mill in brick, planks and iron, whole and broken, and shapes with the same surfaces."""
    with open(os.path.join(MILL, "mill_textured.game.json")) as file:
        mill = ("scene.load", {"scene": json.load(file)})

    def look(position, target, kind="shaded"):
        return "render.screenshot", {"width": 240, "height": 136, "view": kind, "image": False, "ui": False,
                                     "from": {"position": position, "target": target}}

    front, inside = (at(34, 14, 38), at(4, 8, 0)), (at(6, 3, 6), at(-4, 2.2, -4))
    shapes = [spawn(mesh, at(-30 + 2 * i, 2, 0), rotation={"x": 0.6, "y": 0, "z": 0, "w": 0.8},
                    components={"mesh_renderer": {"mesh_asset": mesh, "material_slug": surface}})
              for i, (mesh, surface) in enumerate([("cube", "brickwork"), ("sphere", "rusty iron"), ("cylinder", "planks"),
                                                   ("cube", "poster")])]
    return [
        mill, ("material.list", {}), ("texture.list", {}), ("voxel.materials", {}),
        look(*front), look(*inside), look(*front, "unlit"), look(*front, "normals"),
        ("sim.keep_states", {"every": 100}),
        ("sim.set_input", {"name": "west", "value": 1}), ("sim.step", {"ticks": 200}),
        look(*front), look(*inside), ("scene.save", {"voxels": True}), ("engine.status", {}),
        ("sim.rewind", {"tick": 0}), look(*front),
        # Half seen through and glowing, then a mirror whose dull places a texture tells.
        ("material.set", {"name": "poster", "color_texture": "iron", "alpha": 0.5, "alpha_mode": "blend", "repeat_m": 0.7,
                          "wrap": "mirror", "glow": {"r": 0.2, "g": 0.1, "b": 0}}),
        *shapes, look(at(-27, 3, 7), at(-27, 2, 0)), look(at(-27, 3, 7), at(-27, 2, 0), "normals"),
        ("material.set", {"name": "poster", "sharp": True, "alpha": None, "alpha_mode": None, "glow": None, "metallic": 1,
                          "roughness": 0.4, "roughness_texture": "iron_rough_metal"}),
        look(at(-27, 3, 7), at(-27, 2, 0)), ("engine.status", {}),
    ]


def air_session():
    """The mill in haze: dark, then with a hole and a beam in the dust of the break, under other skies, with a lamp."""
    with open(os.path.join(MILL, "first_light.game.json")) as file:
        mill = ("scene.load", {"scene": json.load(file)})

    def outside(**more):
        return "render.screenshot", {"width": 240, "height": 136, "image": False, "ui": False, "post_fx": True,
                                     "from": {"position": at(34, 14, 38), "target": at(4, 8, 0)}, **more}

    def inside(**more):
        return "render.capture_fx", {"width": 240, "height": 136, **more}

    lamp = {"light": {"kind": "Point", "color": {"r": 1, "g": 0.8, "b": 0.5}, "intensity": 6, "range": 9}}
    skies = [call for word in ("clear_day", "hazy_day", "clear_evening", "hazy_evening", "foggy_morning")
             for call in (("render.set_air", {"like": word}), outside(), inside())]
    return [
        mill, ("render.get_air", {}), inside(), outside(), ("sim.keep_states", {"every": 30}),
        ("sim.step", {"ticks": 30}), ("sim.set_input", {"name": "hammer", "value": 1}), ("sim.step", {"ticks": 30}),
        inside(), outside(), ("sim.step", {"ticks": 90}), inside(),
        inside(eye_was={"factor": 2.5, "at_sec": 1.5}), *skies,
        ("render.set_air", {"like": "dusty_room", "sun": {"height_deg": -3, "compass_deg": 200}}), outside(),
        spawn("Lamp", at(-4, 2.5, 0), components=lamp), inside(),
        ("render.set_air", {"sky": None, "haze": {"density": 0.05, "base": 0, "thins_over": 3, "forward": -0.4}}),
        inside(), ("engine.status", {}), ("sim.rewind", {"tick": 60}), ("render.get_air", {}), inside(),
        ("engine.status", {}),
    ]


def course_session():
    """All seven shots of examples/load_bearing in a row, with the recorded inputs of its play tests."""
    def read(*names):
        with open(os.path.join(LOAD_BEARING, *names)) as file:
            return json.load(file)

    shots = [("sim.expect", test["expect"]) for test in read("tests", "story.test.json")["tests"]]
    story = ("world.query", {"name": "Story"})
    return [("scene.load", {"scene": read("load_bearing.game.json")}),
            *(call for shot in shots for call in (shot, ("engine.status", {}))), story]


def evacuation_session():
    """The people of evacuation.py: on the way, rewound and on the way again, and all of them outside."""
    def look(kind="shaded"):
        return "render.screenshot", {"width": 240, "height": 136, "view": kind, "image": False,
                                     "from": {"position": at(5, 5, -15), "target": at(0, 1.5, -5)}}

    step, walkers, status = (lambda n: ("sim.step", {"ticks": n})), ("ai.list_walkers", {}), ("engine.status", {})
    inside, outside = at(0, 0, -1), at(0, 0, -9)
    way = ("ai.find_way", {"from": inside, "at": outside, "within": 1})
    horn, blast = (("sim.set_input", {"name": name, "value": 1}) for name in ("horn", "blast"))
    leave = [horn, step(70), walkers, status, step(evacuation.BLAST_AFTER - 70), way, blast, step(40), look(),
             look("entity_id"), walkers, way, ("ai.ground", {}), status]
    return evacuation.calls() + [
        ("ai.ground", {}), ("sim.keep_states", {"every": 30}), step(30), status] + leave + [
        ("sim.rewind", {"tick": 30}), status] + leave + [
        ("scene.save", {"voxels": True}), step(200), way, walkers, status, step(1000), look("entity_id"), walkers, status,
        ("sim.events", {"kinds": ["arrived", "no_way", "problem"], "limit": 100})]


def on_hills():
    """Hills with everything that a ground can have, 48 things that fall on them, and somebody with legs."""
    dice = random.Random(17)
    hills = {"width": 192, "depth": 160, "seed": 21,
             "waves": [{"kind": "ridges", "height": 14, "length": 90}, {"kind": "billows", "height": 2, "length": 17}],
             "changes": [
                 {"name": "brook", "river": {"points": [{"x": -80, "z": -70}, {"x": -30, "z": 0}, {"x": -50, "z": 75}],
                                             "width": 5, "depth": 1.5, "material": "gravel"}},
                 {"name": "yard", "flat": {"x": 20, "z": 10, "width": 30, "depth": 24, "turn": 25, "edge": 8}},
                 {"name": "road", "road": {"points": [{"x": 20, "z": 10}, {"x": 60, "z": -20}, {"x": 90, "z": -70}],
                                           "width": 4, "material": "gravel"}},
                 {"name": "cellar", "hole": {"x": 20, "z": 10, "width": 4, "depth": 5}}],
             "layers": [{"material": "grass"}, {"material": "rock", "least_slope": 28},
                        {"material": "gravel", "share": 0, "patches": 9}]}
    solids = [{"Sphere": {"radius": 0.4}}, {"Box": {"half_extents": at(0.5, 0.3, 0.4)}},
              {"Capsule": {"radius": 0.3, "half_height": 0.4}}]
    calls = [("ground.set", {"ground": hills}), ("ground.get", {})]
    calls += [spawn(f"Thing {i}", at(dice.uniform(-60, 60), 24, dice.uniform(-60, 60)), components={
        "collider": {"shape": solids[i % 3]}, "rigid_body": {"mass": 3}}) for i in range(48)]
    calls += [spawn("Walker", at(20, 14, 0), components={
        "collider": {"shape": solids[2], "offset": at(0, 0.7, 0)},
        "rigid_body": {"mass": 70, "fixed_rotation": True, "step_height": 0.35, "linear_vel": at(3, 0, 1)}})]
    return calls


def ground_session():
    """Things fall on hills, the ground changes under them, and back."""
    dice = random.Random(5)
    places = [{"x": dice.uniform(-96, 96), "z": dice.uniform(-80, 80)} for _ in range(40)]
    look = [("ground.at", {"places": places}), ("engine.status", {}),
            ("physics.raycast", {"origin": at(-90, 25, -60), "dir": at(1, -0.12, 0.7), "max_dist": 400}),
            ("physics.spherecast", {"origin": at(80, 30, 60), "dir": at(-1, -0.2, -0.6), "radius": 0.6, "max_dist": 400})]
    tail = [("sim.step", {"ticks": 90}), *look]
    mound = {"name": "mound", "flat": {"x": -5, "z": -5, "width": 40, "depth": 40, "height": 15, "edge": 6}}
    return on_hills() + [
        ("sim.keep_states", {"every": 30}), ("sim.step", {"ticks": 120}), *look,
        ("ground.change", {"change": mound, "before": "road"}), *tail, ("ground.remove_change", {"name": "cellar"}), *tail,
        ("sim.rewind", {"tick": 120}), *look, *tail, ("scene.save", {}), ("ground.remove", {}), *tail[:1], ("engine.status", {})]


def play_all(binary, threads):
    with concurrent.futures.ThreadPoolExecutor() as pool:
        # The figures need their projects for joints and clips, even when there is no picture.
        parts = [pool.submit(play, binary, threads, *what)
                 for what in ((session(),), (course_session(), ("--project", LOAD_BEARING)), (surface_session(), ("--project", MILL)),
                              (air_session(), ("--project", MILL)),
                              (evacuation_session(), ("--project", evacuation.WALKER)), (ground_session(),))]
        return [answer for part in parts for answer in part.result()]


def play(binary, threads, calls, options=()):
    lines = "".join(json.dumps({"jsonrpc": "2.0", "id": i, "method": m, "params": p}) + "\n"
                    for i, (m, p) in enumerate(calls))
    # The full course now animates forty people through both collapses. This limit
    # catches a hung process on a busy host. check_demo.py measures tick times.
    done = run_with_input([binary, "serve", *options, *(["--threads", str(threads)] if threads else [])], lines,
                          text=True, timeout=360 if LOAD_BEARING in options else 120)
    answers = [json.loads(line) for line in done.stdout.splitlines()]
    if len(answers) != len(calls):
        sys.exit(f"the engine answered {len(answers)} of {len(calls)} calls\n{done.stderr[-2000:]}")
    for (method, _), answer in zip(calls, answers):
        if "error" in answer:
            sys.exit(f"{method} was refused: {json.dumps(answer['error'])[:600]}")
        if LOAD_BEARING in options and method == "sim.expect" and not answer["result"]["ok"]:
            sys.exit(f"Load-bearing failed a play test: {json.dumps(answer['result'])[:600]}")
    return [(method, json.dumps(without_sizes(method, answer["result"])))
            for (method, _), answer in zip(calls, answers)]


# How many bytes a stored state takes depends on how its structures lie in memory. Every new field in the engine
# changes that, and no game sees it. Which states are stored is compared.
SIZES = ("bytes", "state_bytes", "undo_bytes")


def without_sizes(method, result):
    if method not in ("sim.keep_states", "sim.list_states"):
        return result
    kept = {key: value for key, value in result.items() if key not in SIZES}
    if "states" in kept:
        kept["states"] = [{key: value for key, value in state.items() if key not in SIZES} for state in kept["states"]]
    return kept


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("binary")
    parser.add_argument("--threads", type=int, help="how many threads work on physics and pictures")
    parser.add_argument("--write", action="store_true")
    given = parser.parse_args()
    found = play_all(given.binary, given.threads)
    digests = [[method, hashlib.sha256(text.encode()).hexdigest()[:16]] for method, text in found]
    if given.write:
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
    how = f" with --threads {given.threads}" if given.threads else ""
    print(f"all {len(golden)} answers are the same, bit for bit{how}")


if __name__ == "__main__":
    main()
