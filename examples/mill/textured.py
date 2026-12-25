#!/usr/bin/env python3
"""Gives the mill real surfaces: brickwork, planks and cast iron outside, and broken brick wherever a wall breaks.

    examples/mill/textured.py build/cabal_cli

It takes mill.game.json, brings in the pictures of textures/, makes a material from them for each surface, names those
in the looks of the voxel materials, and saves mill_textured.game.json. Nothing about how the mill stands or falls
changes: a look is only for the eye.
"""

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# `repeat_m` is how many metres of a wall one picture covers; make_textures.py says it for each.
SURFACES = [
    {"name": "brickwork", "color_texture": "brick", "normal_texture": "brick_normal", "repeat_m": 0.9},
    {"name": "broken brickwork", "color_texture": "brick_broken", "normal_texture": "brick_broken_normal", "repeat_m": 0.9},
    {"name": "planks", "color_texture": "planks", "normal_texture": "planks_normal", "roughness": 0.7, "repeat_m": 1},
    # Its second picture has the roughness in green and the metal in blue, both multiplied by the numbers here.
    {"name": "rusty iron", "color_texture": "iron", "roughness_texture": "iron_rough_metal", "metallic": 1, "repeat_m": 0.5},
]

LOOKS = {
    "brick masonry": {"material_slug": "brickwork", "inside_material": "broken brickwork"},
    "timber": {"material_slug": "planks"},
    "timber bay": {"material_slug": "planks"},
    "cast iron": {"material_slug": "rusty iron"},
}


def main(binary):
    engine = subprocess.Popen([binary, "serve", "--project", HERE], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def call(method, **params):
        engine.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n")
        engine.stdin.flush()
        answer = json.loads(engine.stdout.readline())
        if "error" in answer:
            sys.exit(f"{method}: {answer['error']['message']}")
        return answer["result"]

    call("project.load_game", path="mill.game.json")
    names = {surface[key] for surface in SURFACES for key in surface if key.endswith("_texture")}
    for name in sorted(names):
        call("project.import_texture", path=f"textures/{name}.png")
    for surface in SURFACES:
        call("material.set", **surface)
    for name, look in LOOKS.items():
        call("voxel.set_material", name=name, look=look)

    seen = call("render.screenshot", width=320, height=180, image=False)
    missing = seen.get("missing_textures", []) + seen["unresolved_materials"]
    if missing:
        sys.exit(f"the picture lacks {missing}")
    with open(os.path.join(HERE, "mill_textured.game.json"), "w") as file:
        json.dump(call("scene.save", name="mill, textured")["scene"], file, indent=1)
        file.write("\n")


if __name__ == "__main__":
    main(sys.argv[1])
