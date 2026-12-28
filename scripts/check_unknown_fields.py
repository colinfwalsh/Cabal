#!/usr/bin/env python3
"""Checks that a file with a field that doesn't exist is refused, and that the files of older engines still load.

    scripts/check_unknown_fields.py build/cabal_cli    about a second

Puts a field called `no_such_field` once into every kind of place that the games in examples/ have. The engine must refuse each,
name the field, and still have the same world. Only where the author chooses the names may it stay. The files in
tests/saves/ were written by older engines and must load.
"""
import glob
import json
import os
import subprocess
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
STRAY = "no_such_field"
# Objects in which the author chooses the names, and what stands in them.
FREE = (".inputs", ".rules_fired", ".data", ".params", ".with")
# Here the names are the author's, but what they stand for isn't. All of them count as one place.
MODULES = ".voxels.recipes[].modules"


class Engine:
    def __init__(self, binary):
        self.process = subprocess.Popen([binary, "serve", "--threads", "2"], text=True, encoding="utf-8",
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def ask(self, method, **params):
        self.process.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n")
        self.process.stdin.flush()
        return json.loads(self.process.stdout.readline())


def places(value, path=""):
    """Every object in `value` with the kind of place where it is."""
    if path.endswith(FREE):
        return
    if isinstance(value, dict):
        kind = next((str(value[k]) for k in ("action", "check", "event", "do") if isinstance(value.get(k), str)), "")
        yield path + (f"/{kind}" if kind else ""), value
        for key, inner in value.items():
            yield from places(inner, f"{path}.*" if path == MODULES else f"{path}.{key}")
    elif isinstance(value, list):
        for inner in value:
            yield from places(inner, path + "[]")


def main():
    engine = Engine(sys.argv[1])
    wrong, seen = [], set()
    for path in sorted(glob.glob(os.path.join(ROOT, "tests/saves/*.game.json"))):
        answer = engine.ask("scene.load", scene=json.load(open(path)))
        if "error" in answer:
            wrong.append(f"{os.path.relpath(path, ROOT)} doesn't load any more: {answer['error']['message'][:300]}")
    # The small games first: most kinds of places are in them, and they load faster.
    for path in sorted(glob.glob(os.path.join(ROOT, "examples/*/*.game.json")), key=os.path.getsize):
        game, name = json.load(open(path)), os.path.basename(path)
        answer = engine.ask("scene.load", scene=game)
        if "error" in answer:
            wrong.append(f"{name} doesn't load: {answer['error']['message'][:300]}")
            continue
        before = engine.ask("engine.status")["result"]["world_hash"]
        for place, inside in places(game):
            if place in seen or place == MODULES:
                continue
            seen.add(place)
            inside[STRAY] = 1
            answer = engine.ask("scene.load", scene=game)
            del inside[STRAY]
            if STRAY not in answer.get("error", {}).get("message", ""):
                said = answer["error"]["message"][:200] if "error" in answer else "it was loaded"
                wrong.append(f"{name}: a field that doesn't exist in `{place or 'the file'}`: {said}")
                engine.ask("scene.load", scene=game)
        if engine.ask("engine.status")["result"]["world_hash"] != before:
            wrong.append(f"{name}: a refused file changed the world")
    if wrong:
        more = [f"and {len(wrong) - 20} more"] if len(wrong) > 20 else []
        sys.exit("\n".join(wrong[:20] + more))
    print(f"unknown fields: ok, refused in {len(seen)} kinds of places")


main()
