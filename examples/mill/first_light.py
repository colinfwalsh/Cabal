#!/usr/bin/env python3
"""Builds the game "first light": the mill with its ground floor bricked up, nearly dark and dusty, and a hammer.

    examples/mill/first_light.py build/cabal_cli

The input `hammer` breaks a hole into the wall that the sun shines on. The mill and the yard are those of build.py,
with bricks in the windows and in the door. The only light is the sun: what comes in under the arches on the shady
sides is light of the sky.

It saves first_light.game.json, plays it, and says in numbers what a person at the camera sees.
"""

import json
import math
import os
import subprocess
import sys

from build import HERE, MATERIALS, MILL, SUN, YARD, at, box


def bricks(low, size):
    return {"do": "fill", "material": "brick masonry", "box": box(low, size)}


# The arches of the windows end 3.6 m above the floor. On the two sides that never see the sun their tops stay open.
SLIT = 3.2
BRICKED_UP = [
    bricks((0, 0, "side - wall"), ("side", 3.6, "wall")),
    bricks((0, 0, 0), ("wall", 3.6, "side")),
    bricks((0, 0, 0), ("side", SLIT, "wall")),
    bricks(("side - wall", 0, 0), ("wall", SLIT, "side")),
]

BUILDINGS = [
    {"name": "Yard", "size": at(40, 3.2, 40), "position": at(-20, -0.8, -20), "grounded": True, "recipe": YARD},
    {"name": "Mill", "size": at(20, 24, 20), "position": at(-10, 0, -10),
     "recipe": {**MILL, "steps": MILL["steps"] + BRICKED_UP}},
]

# The person stands inside and looks along the sunny wall, across the light that will come in.
TURNED = math.radians(107.5)
PERSON = {"name": "Person", "position": at(3.2, 1.7, 3), "components": {
    "transform": {"rotation": {"x": 0, "y": round(math.sin(TURNED / 2), 6), "z": 0, "w": round(math.cos(TURNED / 2), 6)}}}}

RULES = [
    {"id": "weight", "on": {"event": "start"}, "actions": [{"action": "set_collapse", "on": True}]},
    # Three blows at once, from the outside of the wall to its inside.
    {"id": "hammer", "on": {"event": "input_pressed", "name": "hammer"},
     "actions": [{"action": "explode", "at": at(-3, 2.2, z), "radius": 1.1, "power": 1500} for z in (10, 9.7, 9.5)]},
]

# Clear air outside, and inside as much dust as a room holds in which somebody has been working.
AIR = {"sky": {"visibility_km": 60},
       "haze": {"density": 0, "boxes": [{"low": at(-9.4, 0, -9.4), "high": at(9.4, 3.6, 9.4), "density": 0.03, "soft": 0}]}}

# The eye makes a dark picture at most 30 times brighter. That is where it stays in here, so the dark stays dark, and
# when the room gets brighter, it is the light that came in.
EYE = {"makes_up": 0.8, "least": 0.1, "most": 30, "to_dark_sec": 1.5, "to_bright_sec": 0.4}


def main(binary):
    engine = subprocess.Popen([binary, "serve"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def call(method, **params):
        engine.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n")
        engine.stdin.flush()
        answer = json.loads(engine.stdout.readline())
        if "error" in answer:
            sys.exit(f"{method}: {answer['error']['message']}")
        return answer["result"]

    for material in MATERIALS:
        call("voxel.set_material", **material)
    for building in BUILDINGS:
        call("voxel.create", **building)
    call("world.spawn", **SUN)
    person = call("world.spawn", **PERSON)["entity_u64"]
    call("world.set_camera", entity_id=person, fov_deg=60, active=True)
    for rule in RULES:
        call("logic.add_rule", rule=rule)
    call("render.set_air", **AIR)
    call("render.set_post_fx", config={"bloom_threshold": 0.85, "bloom_intensity": 0.35, "eye": EYE})
    with open(os.path.join(HERE, "first_light.game.json"), "w") as file:
        json.dump(call("scene.save", name="first light")["scene"], file, indent=1)
        file.write("\n")

    # The eye goes on from picture to picture, as that of a person would.
    was = {}
    for ticks, what in ((0, "before"), (30, "0.5 s after the blow"), (90, "2 s"), (240, "6 s"), (360, "12 s"), (780, "25 s")):
        if ticks == 30:
            call("sim.set_input", name="hammer", value=1)
        if ticks:
            call("sim.step", ticks=ticks)
        seen = call("render.capture_fx", width=640, height=360, **was)
        was = {"eye_was": seen["eye"]}
        light, beam = seen["picture"], seen["picture"]["beam"]
        print(f"{what:>21}: average {seen['avg_luma']:.3f}, {light['dark_part']:4.0%} nearly black ({light['light']}), "
              f"beam {'yes' if beam['visible'] else 'no'} (+{beam['brighter_by']:.2f}, {beam['covers']:.1%}), "
              f"the eye makes it {seen['eye']['factor']:.1f} times brighter")
    engine.stdin.close()
    engine.wait()


if __name__ == "__main__":
    main(sys.argv[1])
