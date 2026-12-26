#!/usr/bin/env python3
"""Writes the play tests of shot 9. None of them needs the program: what a program does is in the `setup` of a test.

    examples/load_bearing/rescue_tests.py build/cabal_cli

`tests/rescue_nobody.test.json`: nobody joins. `tests/rescue_trouble.test.json`: a program dies, answers nonsense or takes
too long. `tests/rescue_session.test.json`: what `agent.py` did in a real session, with tiny pictures. It plays that
session anew each time, so run this after a change that alters a collapse.
"""

import argparse
import base64
import json
import os
import re
import struct
import sys
import threading
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True

import agent  # noqa: E402
import check_rescue  # noqa: E402
import rescue  # noqa: E402

GAME = "load_bearing.game.json"
CHARGES = {"B2": 0, "C3": 45, "B3": 80, "C2": 150}  # The posts in the middle, and the ticks at which they go off.


def data(of, key, value, op="=="):
    return {"check": "data", "of": f"name:{of}", "key": key, "op": op, "value": value}


def whole():
    return {"check": "voxels", "of": "name:Mill", "op": "==", "value": Session.voxels}


def visible(name, is_visible=True):
    return {"check": "ui_visible", "of": f"name:{name}", **({} if is_visible else {"negate": True})}


def writes(*values):
    """Calls that set data of entities by name, because their ids change when the game gets more of them. The `setup` of a
    test is a batch, so a call can use the answer of an earlier one."""
    names = list(dict.fromkeys(name for name, _, _ in values))
    return [
        *({"method": "world.query", "params": {"name": name}} for name in names),
        *({"method": "world.set_data", "params": {"entity_id": f"${names.index(name)}.matches.0.entity_u64", "key": key, "value": value}} for name, key, value in values)]


def test(name, checks, ticks, setup=(), inputs=(), problems=(), first=False):
    return {"name": name, **({"game": GAME} if first else {"continues": True}), **({"setup": list(setup)} if setup else {}), "expect": {
        "within_ticks": ticks, "mode": "together", **({"expect_problems": list(problems)} if problems else {}), "inputs": list(inputs), "checks": checks}}


def tap(name, tick=0):
    return [{"tick": tick, "name": name, "value": 1}, {"tick": tick + 2, "name": name, "value": 0}]


def built():
    return test("the mill gets built", [data("Story", "state", "enter"), whole()], 3000, inputs=[{"tick": 0, "press": "name:Start"}], first=True)


def asked(name="G asks for a program, and the mill is whole again"):
    """As if these charges had brought down the mill."""
    ruin = [("Story", "state", "ruin"), *((f"Charge {post}", key, value) for post, after in CHARGES.items() for key, value in (("kept", True), ("after", after)))]
    return test(name, [data("Story", "state", "asking"), data("Help", "stage", "asking"), data("Help", "open", True), whole(), visible("Tries")], 20,
                setup=writes(*ruin), inputs=tap("help", 5))  # The shutters of the frame get their push first.


def nobody():
    return [built(), asked(),
            test("nobody joins, so the fixed frame goes in", [data("Story", "state", "steel"), data("Story", "hint", rescue.REASONS["nobody"]), visible("Tries", False)], rescue.NOBODY + 10),
            test("and holds", [data("Story", "state", "end"), data("Story", "title", "It holds")], 3000, inputs=[one for tick in range(400, 440, 8) for one in tap("back", tick)])]


def trouble():
    joined = ("Help", "who", "Somebody")
    instead = lambda why: [data("Story", "state", "steel"), data("Story", "hint", rescue.REASONS[why]), data("Help", "open", False), visible("Tries", False), whole()]
    block = {"do": "fill", "material": "steel", "box": {"min": {"x": 9, "y": 0, "z": 9}, "max": {"x": 11, "y": 3, "z": 11}}}
    outside = {"do": "fill", "material": "no such steel", "box": {"min": {"x": 9, "y": 0, "z": 9}, "max": {"x": 11, "y": 3, "z": 11}}}
    return [
        built(), asked(),
        test("a program joins and dies", instead("silent"), rescue.SILENT + 10, setup=writes(joined, ("Help", "says", "I am looking"))),
        asked("another question"),
        test("a program gives an answer that nobody knows", instead("nonsense"), 10, setup=writes(joined, ("Help", "answer", "banana"))),
        asked("another question"),
        test("a program takes too long", instead("slow"), 60, setup=writes(joined, ("Help", "waited", rescue.PATIENCE - 50))),
        asked("another question"),
        test("a recipe that is none: all of it is gone, and the fixed frame goes in", instead("broken"), rescue.BUILD_TICKS + 70,
             setup=writes(joined, ("Mill", rescue.HOW["recipe_key"], {"steps": "steel, please"}), ("Help", "answer", "build")), problems=["is not a recipe"]),
        asked("another question"),
        test("a recipe that stops halfway", instead("broken"), rescue.BUILD_TICKS + 70,
             setup=writes(joined, ("Mill", rescue.HOW["recipe_key"], {"steps": [block, outside]}), ("Help", "answer", "build")), problems=["no such steel"]),
        asked("another question"),
        test("whoever plays doesn't want to wait", [data("Story", "state", "steel"), visible("Tries", False)], 10, setup=writes(joined), inputs=tap("back"))]


class Session(check_rescue.Played):
    """A game with the real program, which remembers what the program changes."""
    voxels = 0  # Of the whole mill, measured.

    def __init__(self, binary, game):
        self.changes = []
        super().__init__(binary, game)

    def call(self, method, **params):
        answer = super().call(method, **params)
        if threading.current_thread() is not threading.main_thread():
            self.changes += params["calls"] if method == "tx.batch" else [{"method": method, "params": params}] if method in ("ui.give_image", "voxel.edit") else []
        return answer


def dot():
    """The smallest picture. The real ones would make the test file large and say nothing more."""
    chunk = lambda kind, body: struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    return base64.b64encode(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
                            + chunk(b"IDAT", zlib.compress(b"\0\xff\xd7\x5e", 9)) + chunk(b"IEND", b"")).decode()


def natural(name):
    """Sorts "Try 2" before "Try 10"."""
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", name)]


def as_setup(changes, names):
    """The last value of everything that these calls changed, with names in place of ids.

    In the order of the names: which test world is ready first depends on the machine, and the file shouldn't.
    """
    last = {}
    for one in changes:
        method, given = one["method"], one["params"]
        if method == "ui.give_image":
            last[method, given["name"]] = {**given, "png_base64": dot()}
        elif method == "world.set_data":
            last[method, given["entity_id"], given["key"]] = given
        elif method == "world.set_component":
            key = method, given["entity_id"], given["component"]
            last[key] = {**given, "value": {**last.get(key, given)["value"], **given["value"]}}
        elif method != "ui.remove_image":
            sys.exit(f"the program calls {method}, and this script doesn't know how to write that down")
    # Pictures come first, because elements show them.
    last = dict(sorted(last.items(), key=lambda one: (one[0][0] != "ui.give_image", natural(names.get(one[0][1], str(one[0][1]))), one[0])))
    ids = list(dict.fromkeys(given["entity_id"] for given in last.values() if "entity_id" in given))
    place = {one: f"${n}.matches.0.entity_u64" for n, one in enumerate(ids)}
    return [*({"method": "world.query", "params": {"name": names[one]}} for one in ids),
            *({"method": key[0], "params": {**given, **({"entity_id": place[given["entity_id"]]} if "entity_id" in given else {})}} for key, given in last.items())]


def readable(where):
    """Nothing of the interface is cut off or covered, neither in a wide picture nor in a tall one."""
    return test(f"readable in any shape: {where}", [{"check": what, "width": width, "height": 1080} for what in ("ui_fits", "ui_uncovered") for width in (1920, 608)], 1)


def session(played, binary):
    """What the program changes until it answers, its answer, and what the game makes of it without the program."""
    report, end = check_rescue.rescue(played, binary, CHARGES)
    if end["result"] != "holds" or end["failed"] or end["problems"] or report["results"][0].holds:
        sys.exit(f"this is no session for a test: {end}")
    names = {one["entity_u64"]: one["name"] for tag in ("help wanted", "try") for one in agent.find(played.call, f"tag:{tag}")}
    names[agent.find(played.call, "name:Mill")[0]["entity_u64"]] = "Mill"
    names |= {one["entity_u64"]: one["name"] for n in range(1, 17) for one in agent.find(played.call, f"name:Try {n} picture")}
    answer = next(n for n, one in enumerate(played.changes) if one["params"].get("key") == rescue.HOW["recipe_key"])
    answered = next(n for n, one in enumerate(played.changes) if one["params"].get("key") == "answer" and n > answer) + 1
    return [
        built(), asked(),
        test("sixteen tries, each with its picture", [data("Help", "open", True), visible("Try 1"), visible("Try 16 picture"), whole()], 60, setup=as_setup(played.changes[:answer], names)),
        readable("sixteen tries"),
        test("the one it took is marked while its steel begins to go in", [data("Help", "stage", "building"), data("Help", "waited", 60), visible("Tries"), visible("Own eyes", False)], 90,
             setup=as_setup(played.changes[answer:answered], names)),
        readable("what it took"),
        test("its steel goes in", [data("Story", "state", "ready"), data("Help", "stage", "ready"), visible("Tries", False), visible("Why"), {**whole(), "op": "!="}],
             rescue.BUILD_TICKS + 60),
        readable("why"),
        test("the same charges, and it holds", [data("Story", "title", "It holds"), data("Help", "result", "holds"), {**whole(), "op": "!="}], 3000, inputs=tap("back", 20)),
        readable("the end"),
        test("back to before: the program's steel is gone, and the fixed frame goes in", [data("Story", "state", "steel"), data("Help", "stage", ""), whole()], 40, inputs=tap("back", 5))]


def write(name, tests):
    path = os.path.join(HERE, "tests", f"{name}.test.json")
    with open(path, "w") as file:
        file.write('{"format": "cabal.test", "version": 1, "tests": [\n' + ",\n".join(" " + json.dumps(one) for one in tests) + "\n]}\n")
    print(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("binary")
    parser.add_argument("--game", default=os.path.join(HERE, GAME))
    given = parser.parse_args()
    binary = os.path.abspath(given.binary)
    played = Session(binary, given.game)
    played.to_the_mill()
    Session.voxels = played.call("voxel.describe", entity_id=agent.find(played.call, "name:Mill")[0]["entity_u64"])["voxels"]
    write("rescue_nobody", nobody())
    write("rescue_trouble", trouble())
    write("rescue_session", session(played, binary))
    played.world.end()


if __name__ == "__main__":
    main()
