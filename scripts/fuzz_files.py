#!/usr/bin/env python3
"""Gives the engine damaged pictures, models, sounds, fonts and saved games, and uses what it accepts.

    python3 scripts/fuzz_files.py build/cabal_cli --seconds 60 --seed 7
    python3 scripts/fuzz_files.py build/cabal_cli --replay build/fuzz/files-crash-1.json

The files are made by `scripts/lib/make_files.py`, so nothing but Python is needed. Three things must hold:
the engine never crashes and answers within ten seconds, a refused file changes nothing, and whatever was
accepted can be drawn, heard and laid out.

A failing case is kept with its files. `--replay` runs it again.
"""
import argparse
import base64
import copy
import json
import math
import os
import random
import sys
import tempfile
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "lib"))
import make_files  # noqa: E402
from fuzz_engine import Dead, Engine, Report  # noqa: E402

ROOT = os.path.dirname(HERE)
CASES_PER_ENGINE = 60
SLOTS = ["color_texture", "normal_texture", "roughness_texture", "occlusion_texture", "glow_texture"]
# One of each change, so that `hurt` finds them all.
GROUND = {"width": 64, "depth": 48, "seed": 5, "waves": [{"kind": "ridges", "height": 6, "length": 30}], "changes": [
    {"name": "yard", "flat": {"x": 5, "z": 3, "width": 12, "depth": 9, "turn": 20, "edge": 4, "material": "wall"}},
    {"name": "hill", "hill": {"x": -14, "z": 8, "radius": 9, "height": 4}},
    {"name": "brook", "river": {"points": [{"x": -30, "z": -20}, {"x": 0, "z": -9}, {"x": 30, "z": -15}], "width": 3, "depth": 1}},
    {"name": "lane", "road": {"points": [{"x": -30, "z": 20}, {"x": 5, "z": 3}], "width": 4}},
    {"name": "cellar", "hole": {"x": 5, "z": 3, "width": 3, "depth": 2}},
    {"name": "gravel", "paint": {"x": 20, "z": 9, "width": 6, "depth": 6, "material": "wall"}}],
    "layers": [{"material": "wall", "least_slope": 30}, {"material": "moss", "patches": 8, "share": 0.4}]}
# Values that a file may hold where the engine expects another.
ODD = [0, 1, -1, 2, 3, 5, 2**31, 2**32 - 1, 2**32, 2**53, 2**63, 2**64 - 1, 2**64, 1e308, -1e308, 1e-300, 0.5, None, "", "t", "MASK",
       "data:image/png;base64,", "data:;base64,AAAA", "data:x", "../x.png", [], {}, True, [1e308] * 4, [0] * 9]
MODEL_PARTS = ("images", "samplers", "textures", "materials", "bufferViews", "accessors", "meshes", "nodes", "extensionsUsed")
FIGURE_PARTS = ("skins", "animations", "nodes", "accessors", "bufferViews", "meshes")


class Changed(Exception):
    """Something that should have stayed as it was, or an answer that makes no sense."""


class Run:
    """One engine with its project. It remembers everything it did, so that a failure can be repeated."""

    def __init__(self, binary, project):
        self.project, self.engine, self.steps, self.case_from = project, Engine(binary, project), [], 0

    def file(self, name, data):
        self.steps.append(["file", name, base64.b64encode(data).decode()])
        write(self.project, name, data)

    def ask(self, method, params):
        self.steps.append([method, params])
        return self.engine.call(method, params)

    def must(self, method, params):
        answer = self.ask(method, params)
        if "error" in answer:
            raise Changed(f"{method} was refused: {answer['error']}")
        return answer["result"]

    def hash(self):
        return self.must("world.snapshot_hash", {})


def write(project, name, data):
    with open(os.path.join(project, name), "wb") as file:
        file.write(data)


def damage(rnd, data):
    """Changes a few bytes, most often near the beginning, and sometimes cuts the end off or adds one."""
    data = bytearray(data)
    for _ in range(rnd.choice([1, 1, 2, 5, 20])):
        if data:
            data[rnd.randrange(min(len(data), rnd.choice([40, 200, 10**9])))] = rnd.choice([0, 1, 255, 254, 127, 128, rnd.randrange(256)])
    chance = rnd.random()
    if chance < 0.15:
        data = data[:rnd.randrange(len(data) + 1)]
    elif chance < 0.2:
        data += rnd.randbytes(50)
    return bytes(data)


def one_of(rnd, good, odd):
    """A file that is whole, or built oddly, or damaged afterwards."""
    chance = rnd.random()
    if chance < 0.2:
        return good(rnd)
    return odd(rnd) if chance < 0.6 else damage(rnd, good(rnd))


def png(rnd):
    return one_of(rnd, make_files.png, make_files.odd_png)


def jpeg(rnd):
    return one_of(rnd, make_files.jpeg, lambda r: make_files.jpeg(r, odd=True))


def paths(value, at=()):
    if at:
        yield at
    for key in value if isinstance(value, dict) else range(len(value)) if isinstance(value, list) else ():
        yield from paths(value[key], at + (key,))


def odd_value(rnd, old):
    """Most often one of the same type: another type is refused before anything looks at the value."""
    alike = [value for value in ODD if type(value) is type(old)]
    if isinstance(old, list) and old:
        alike += [old * 2, old[:-1], old[::-1], old * 3000]
    elif isinstance(old, int) and not isinstance(old, bool):
        alike += [old + 1, old - 1, old * 2, old + 4]
    elif isinstance(old, float):
        alike += [-old, old * 1000, 0]
    return copy.deepcopy(rnd.choice(alike if alike and rnd.random() < 0.9 else ODD))


def hurt(rnd, tree, parts):
    """Replaces or takes out values anywhere below `parts`."""
    tree = copy.deepcopy(tree)
    for _ in range(rnd.choice([1, 1, 2, 4])):
        found = list(paths({key: tree[key] for key in parts if key in tree}))
        if not found:
            break
        path, value = rnd.choice(found), tree
        for key in path[:-1]:
            value = value[key]
        if rnd.random() < 0.85:
            value[path[-1]] = odd_value(rnd, value[path[-1]])
        else:
            del value[path[-1]]
    return tree


# --- The kinds of files. Each function offers one file and says whether it was accepted. ---

def offer(run, method, params):
    """Imports something. If it's refused, the game has to be as it was."""
    before = run.hash()
    answer = run.ask(method, params)
    if "error" not in answer:
        return True
    if run.hash() != before:
        raise Changed(f"{method} was refused, but it changed the game: {answer['error']}")
    return False


def draw(run):
    run.must("render.capture_fx", {"width": 48, "height": 32})


def texture_case(run, rnd):
    name, make = rnd.choice([("x.png", png), ("x.jpg", jpeg)])
    run.file(name, make(rnd))
    if not offer(run, "project.import_texture", {"path": name, "name": "t"}):
        return False
    run.must("material.set", {"name": "wall", rnd.choice(SLOTS): "t", "alpha_mode": rnd.choice(["opaque", "mask", "blend"]), "repeat_m": rnd.choice([None, 0.5])})
    draw(run)
    return True


def image_case(run, rnd):
    run.file("i.png", png(rnd))
    if not offer(run, "project.import_image", {"path": "i.png", "name": "i"}):
        return False
    run.must("render.screenshot", {"width": 64, "height": 48})
    return True


def model_case(run, rnd):
    pictures = [rnd.choice([make_files.png, make_files.jpeg] * 5 + [png, jpeg])(rnd) for _ in range(rnd.randrange(1, 4))]
    tree, binary = make_files.model(rnd, pictures)
    data = make_files.glb(hurt(rnd, tree, MODEL_PARTS) if rnd.random() < 0.8 else tree, binary)
    run.file("m.glb", damage(rnd, data) if rnd.random() < 0.1 else data)
    mesh = f"m{len(run.steps)}"
    if not offer(run, "project.import_mesh", {"path": "m.glb", "name": mesh}):
        return False
    made = run.must("world.spawn", {"name": "Model", "position": {"x": -1, "y": 0, "z": 0}, "components": {"mesh_renderer": {"mesh_asset": mesh}}})
    draw(run)
    run.must("world.despawn", {"entity_id": made["entity_u64"]})
    return True


def figure_case(run, rnd):
    """A model with joints and clips. What was accepted walks, falls, is drawn, saved and loaded."""
    chance = rnd.random()
    tree, binary = make_files.figure(rnd, odd=chance < 0.45)
    data = make_files.glb(hurt(rnd, tree, FIGURE_PARTS) if 0.4 < chance < 0.85 else tree, binary)
    run.file("f.glb", damage(rnd, data) if chance > 0.95 else data)
    mesh, machine = f"f{len(run.steps)}", f"p{len(run.steps)}"
    if not offer(run, "project.import_mesh", {"path": "f.glb", "name": mesh}):
        return False
    models = run.must("animator.list_models", {"name": mesh})["models"]
    joints = [joint["name"] for model in models for joint in model["joints"]]
    # A clip or a joint that was damaged may be missing, and then the machine is refused.
    walks = offer(run, "animator.set_machine", {"machine": {
        "name": machine, "model": mesh, "start": "ground",
        "states": [{"name": "ground", "by": "speed", "blend": [{"clip": "idle", "at": 0}, {"clip": "walk", "at": 1.2}, {"clip": "run", "at": 3}]},
                   {"name": "down", "limp": True}, {"name": "up", "clip": "fall", "once": True}],
        "transitions": [{"from": "ground", "to": "down", "when": [{"check": "input", "name": "fall", "op": ">", "value": 0}]}, {"from": "down", "to": "up"}, {"from": "up", "to": "ground"}],
        "layers": [{"name": "arm", "joints": ["hand_l"], "start": "rest", "states": [{"name": "rest"}, {"name": "wave", "clip": "run"}]}]}})
    figure = run.must("world.spawn", {"name": "Figure", "position": {"x": -1, "y": 0, "z": 0}, "components": {
        "mesh_renderer": {"mesh_asset": mesh}, "animator": {"machine": machine} if walks else {"clip_name": "walk", "playing": True},
        "collider": {"shape": {"Capsule": {"radius": 0.25, "half_height": 0.65}}, "offset": {"x": 0, "y": 0.9, "z": 0}},
        "rigid_body": {"mass": 70, "fixed_rotation": True, "step_height": 0.35, "linear_vel": {"x": 0, "y": 0, "z": rnd.choice([0, -1.2, -3])}}}})["entity_u64"]
    run.must("sim.step", {"ticks": rnd.choice([1, 20])})
    draw(run)
    if walks:
        for joint in run.must("animator.look", {"entity_id": figure, "joints": joints})["joints"]:
            numbers = [*joint["position"].values(), *joint["rotation"].values()]
            if not all(isinstance(x, (int, float)) and math.isfinite(x) for x in numbers):
                raise Changed(f"a joint of a figure stands at {joint}")
    before = run.hash()
    run.must("project.save_game", {"path": "figure.json"})
    run.must("project.load_game", {"path": "figure.json"})
    if run.hash() != before:
        raise Changed("a game with a figure that was saved and loaded is another one")
    run.must("sim.set_input", {"name": "fall", "value": 1})
    run.must("sim.step", {"ticks": rnd.choice([1, 20])})
    run.must("sim.set_input", {"name": "fall", "value": 0})
    run.must("sim.step", {"ticks": rnd.choice([1, 20, 200])})
    draw(run)
    run.must("world.despawn", {"entity_id": figure})
    return True


def sound_case(run, rnd):
    name, make = rnd.choice([("s.wav", make_files.wav), ("s.flac", make_files.flac)])
    run.file(name, one_of(rnd, make, lambda r: make(r, odd=True)))
    if not offer(run, "project.import_sound", {"path": name, "name": "s"}):
        return False
    run.must("audio.play", {"clip": "s", "pitch": rnd.choice([0.0625, 1, 3.7, 8]), "looping": rnd.random() < 0.3})
    run.must("project.listen", {"path": "heard.wav", "ticks": 5})
    return True


def font_case(run, rnd):
    with open(os.path.join(ROOT, "pkg", "cabal_ui", "font", "NotoSans-Regular.ttf"), "rb") as file:
        font = bytearray(file.read())
    # The list of tables stands at the beginning. Half the damage goes into one of them, where the shapes are.
    tables = [int.from_bytes(font[12 + 16 * i + 8:12 + 16 * i + 12], "big") for i in range(int.from_bytes(font[4:6], "big"))]
    for _ in range(rnd.choice([1, 2, 8, 40])):
        at = rnd.choice([rnd.randrange(12 + 16 * len(tables)), min(rnd.choice(tables) + rnd.randrange(64), len(font) - 1), rnd.randrange(len(font))])
        font[at] = rnd.choice([0, 1, 255, 127, 128, rnd.randrange(256)])
    run.file("f.ttf", bytes(font[:rnd.randrange(len(font))] if rnd.random() < 0.1 else font))
    if not offer(run, "project.import_font", {"path": "f.ttf", "bold": rnd.random() < 0.3}):
        return False
    run.must("ui.tree", {"width": 320, "height": 200})
    run.must("render.screenshot", {"width": 160, "height": 100})
    return True


def game_case(run, rnd):
    """A saved game whose textures, materials, sky, haze or eye say something odd."""
    run.file("good.png", make_files.png(rnd))
    run.must("project.import_texture", {"path": "good.png", "name": "t"})
    run.must("material.set", {"name": "wall", "color_texture": "t", "glow": {"r": 2, "g": 1, "b": 0}, "alpha_mode": "mask"})
    run.must("render.set_air", {"like": "hazy_evening", "haze": {"boxes": [
        {"low": {"x": -2, "y": 0, "z": -2}, "high": {"x": 3, "y": 2, "z": 2}, "density": 0.2}]}})
    run.must("render.set_post_fx", {"config": {"eye": {}}})
    run.must("ground.set", {"ground": GROUND})
    run.must("world.spawn", {"name": "Ball", "position": {"x": 14, "y": 6, "z": -4}, "components": {
        "collider": {"shape": {"Sphere": {"radius": 0.4}}}, "rigid_body": {"mass": 3}}})
    run.must("sim.step", {"ticks": 40})
    run.must("project.save_game", {"path": "game.json"})
    with open(os.path.join(run.project, "game.json"), "rb") as file:
        text = file.read()
    if rnd.random() < 0.1:
        text = damage(rnd, text)
    else:
        text = json.dumps(hurt(rnd, json.loads(text), ("surfaces", "air", "post_fx", "ground", "physics"))).encode()
    run.file("hurt.json", text)
    loaded = offer(run, "project.load_game", {"path": "hurt.json"})
    if loaded:
        draw(run)
        run.must("project.save_game", {"path": "again.json"})
        before = run.hash()
        run.must("project.load_game", {"path": "again.json"})
        if run.hash() != before:
            raise Changed("a game that was loaded, saved and loaded again is another one")
    # The next cases need the scene as it was.
    run.must("project.load_game", {"path": "game.json"})
    return loaded


def heights_case(run, rnd):
    """A picture of heights with 16 bits, which has a corner on each point of the ground's cells."""
    width, height = rnd.choice([2, 9, 17, 33]), rnd.choice([2, 9, 17, 33])
    good = lambda r: make_files.png(r, width, height, 0, 16)
    run.file("heights.png", one_of(rnd, good, make_files.odd_png))
    if not offer(run, "project.import_heights", {"path": "heights.png", "low": -4, "high": rnd.choice([12, -4, 2000])}):
        return False
    run.must("ground.remove", {})
    return True


CASES = [("texture", texture_case)] * 3 + [("model", model_case)] * 3 + [("figure", figure_case)] * 3 + [("sound", sound_case)] * 2 + [("image", image_case), ("font", font_case), ("game", game_case)] + [("heights", heights_case)] * 2


# --- Running, keeping and repeating ---

def begin(run):
    run.file("i.png", make_files.png(random.Random(0)))
    run.must("project.import_image", {"path": "i.png", "name": "i"})
    eye = run.must("world.spawn", {"name": "Eye", "position": {"x": 0.5, "y": 1, "z": 6}})
    run.must("world.set_camera", {"entity_id": eye["entity_u64"], "fov_deg": 60, "active": True})
    run.must("world.spawn", {"name": "Floor", "position": {"x": 0, "y": -0.5, "z": 0}, "components": {"collider": {"shape": {"Box": {"half_extents": {"x": 50, "y": 0.5, "z": 50}}}}}})
    run.must("world.spawn", {"name": "Sun", "components": {"light": {"kind": "Directional", "intensity": 2}}})
    run.must("world.spawn", {"name": "Wall", "position": {"x": 2.5, "y": 1, "z": 0}, "components": {"mesh_renderer": {"mesh_asset": "cube", "material_slug": "wall"}}})
    run.must("world.spawn", {"name": "Words", "components": {"ui": {"kind": "text", "text": "Hamburg fjord 0123 – ÄÖÜ ß"}}})
    run.must("world.spawn", {"name": "Picture", "components": {"ui": {"kind": "image", "image": "i"}}})


def repeat(engine, project, steps, say=lambda *_: None):
    for step in steps:
        if step[0] == "file":
            say(f"> writes {step[1]}, {len(step[2]) * 3 // 4} bytes")
            write(project, step[1], base64.b64decode(step[2]))
        else:
            say(f"> {step[0]} {json.dumps(step[1])[:300]}")
            say(f"  {json.dumps(engine.call(*step))[:300]}")


def crashes(binary, steps):
    with tempfile.TemporaryDirectory() as project, Engine(binary, project) as engine:
        try:
            repeat(engine, project, steps)
        except Dead:
            return True
    return False


def worker(binary, seed, report, until):
    turn = 0
    while time.monotonic() < until:
        turn += 1
        rnd = random.Random(f"{seed}-{turn}")
        with tempfile.TemporaryDirectory() as project:
            run = Run(binary, project)
            with run.engine:
                kind = "start"
                try:
                    begin(run)
                    setup = len(run.steps)
                    for _ in range(CASES_PER_ENGINE):
                        if time.monotonic() >= until:
                            break
                        kind, case = rnd.choice(CASES)
                        run.case_from = len(run.steps)
                        report.count(f"{kind}s accepted" if case(run, rnd) else f"{kind}s refused")
                except Dead as why:
                    last = run.steps[:setup] + run.steps[run.case_from:]
                    report.failure("files-crash", last if crashes(binary, last) else run.steps, f"{kind}: {why}")
                except Changed as why:
                    report.failure("files-changed", run.steps, f"{kind}: {why}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("binary")
    parser.add_argument("--seconds", type=float, default=20)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--seed", default="1")
    parser.add_argument("--out", default=os.path.join("build", "fuzz"))
    parser.add_argument("--replay", metavar="FILE")
    given = parser.parse_args()
    binary = os.path.abspath(given.binary)

    if given.replay:
        with open(given.replay) as file:
            found = json.load(file)
        print(f"{found['kind']}: {str(found['why'])[:600]}")
        with tempfile.TemporaryDirectory() as project, Engine(binary, project) as engine:
            try:
                repeat(engine, project, found["calls"], print)
            except Dead as why:
                print(f"  CRASHED: {why}")
                return 1
        return 0

    report, until = Report(given.out), time.monotonic() + given.seconds

    def work(number):
        try:
            worker(binary, f"{given.seed}-{number}", report, until)
        except Exception:  # a mistake in this script must not pass for a good run
            report.failure("files-fuzzer", [], traceback.format_exc()[-400:])

    threads = [threading.Thread(target=work, args=(n,)) for n in range(given.workers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    print(", ".join(f"{count} {what}" for what, count in sorted(report.counts.items())))
    if report.failures:
        first = os.path.join(given.out, f"{min(report.failures)}-1.json")
        print(f"FAILED: {report.failures}\nRepeat the first one with: python3 scripts/fuzz_files.py {given.binary} --replay {first}")
        return 1
    print("ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
