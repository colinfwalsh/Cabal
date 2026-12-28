#!/usr/bin/env python3
"""The forty in Load-bearing. Repeat the evacuation with a fall across the main door.

    python3 examples/load_bearing/check_shift.py build/cabal_cli --pictures build/shift

Uses the player's inputs until the racks tip, then moves the player clear to watch each exit.
In the second trial drop loose masonry across the door, put two people together at the lever
and let the player miss the horn. Check that a single charge brings down the tower.
"""

import argparse
import json
import os
import sys

sys.dont_write_bytecode = True
import play
from build import at, box, people


class Shift(play.Person):
    def places(self, tag="person"):
        return {one["name"]: one["position"] for one in self.call("world.query", tag=tag, limit=100)["matches"]}

    def data(self, name):
        return self.call("world.get_data", entity_id=self.id(name))["data"]

    def expect(self, *checks):
        return self.call("sim.expect", checks=list(checks), mode="together", within_ticks=0)["ok"]

    def view(self, name, eye, target):
        if self.pictures:
            self.draw(os.path.join(self.pictures, name + ".png"), ui=False,
                      **{"from": {"position": at(*eye), "target": at(*target), "fov_deg": 64}})

    def picture(self, name):
        if name == "3a-racks":
            assert len(self.places()) == self.data("Shift")["inside"] == 40
            sounds = self.call("audio.listen", ticks=210, rewind=True, most=500)["sounds"]
            names = self.places()
            steps = max(s["db"] for s in sounds if s["cause"] == "step" and s.get("entity") in names)
            press = max(s["db"] for s in sounds if s.get("clip") == "press")
            hum = max(s["db"] for s in sounds if s.get("clip") == "hum")
            print("At the racks, dB", "steps", steps, "press", press, "hum", hum)
            assert press > hum and steps > -50
            self.view("work", (-2, 2.5, 2), (2, 1.3, 7.7))
        elif name == "3b-toppling":
            self.view("racks", (7.1, 2.5, -5.3), (3.8, 1, -1))
        elif name == "3c-horn":
            self.view("horn", (3, 2.3, -8), (-1, 2.4, -4.2))

    def move(self, name, x, z):
        self.call("world.set_transform", entity_id=self.id(name), position=at(x, 0.05, z))


def evacuation(p, blocked):
    p.wait_for("out", 600)
    p.step(120)
    if blocked:
        # A loose voxel volume, with no change to the ways, doors, or destinations.
        before = p.call("voxel.mass")["all"]["rubble_kg"]
        p.engine.volume(name="Lintel", size=at(4.4, 4.8, 2), position=at(-2.2, 0, -12.2), grounded=True,
                        recipe={"steps": [{"do": "fill", "material": "brick masonry", "box": box((0, 3.2, 0), (4.4, 1.6, 2))}]})
        p.step(120)
        rubble = p.call("voxel.mass")["all"]["rubble_kg"] - before
        pieces = p.call("world.query", tag="voxel_piece", limit=500)["matches"]
        fallen = [one for one in pieces if one["name"] == "Lintel piece" and one["position"]["y"] < 0.5]
        print(len(fallen), "pieces on the ground and", round(rubble), "kg more rubble")
        assert fallen and rubble > 0
        p.move("Sweeper 1", -1.55, -8.2)
        p.move("Talker 1c", -0.85, -8.2)
        p.move("Player", -6, -37)
        p.wait_until("Shift", "state", "horn", 600)
    else:
        p.pull_the_lever()
        p.picture("3c-horn")
        sounds = p.call("audio.listen", ticks=60, rewind=True, most=500)["sounds"]
        horn = max(s["db"] for s in sounds if s.get("clip") == "horn")
        print("Horn at the lever, dB", horn)
        assert horn > -35
        p.move("Player", -6, -37)

    gates = {}
    for elapsed in range(0, 2401, 10):
        places = p.places()
        for name, pos in places.items():
            if pos["z"] < -10 or pos["x"] > 10:
                gates.setdefault(name, "cart" if pos["x"] > 3 else "main")
        if blocked and elapsed == 210:
            p.view("blocked", (-4.5, 3.2, -14), (2, 1.5, -9.8))
        if p.expect(*people.NOBODY_NEAR):
            break
        p.step(10)
    main = list(gates.values()).count("main")
    print("Blocked" if blocked else "Open", elapsed, "ticks watched, main", main, "cart", len(gates) - main)
    print("Still near", [name for name, pos in places.items() if max(abs(pos[k]) for k in "xz") < 17.5])
    assert len(gates) == 40 and (main == 0 if blocked else 0 < main < 40)
    assert p.data("Shift")["state"] == "empty" and p.expect(*people.NOBODY_NEAR)
    assert not p.expect(play.check("animating", "tag:person", name="down"))
    tops = [round(pos["y"], 2) for pos in p.places("rack top").values()]
    print("Rack tops", tops)
    assert len(tops) == 5 and max(tops) < 1.5
    assert not p.problems, p.problems[:3]


def one_charge(p):
    p.tap("loads")
    p.wait_for("fire", 60)
    p.tap("board")
    assert p.story("open") == "yes"
    p.move("Player", 0, -14)
    p.step(5)
    assert p.story("open") == "no" and p.story("charges") == 0
    p.move("Player", -6, -37)
    p.step(10)
    p.set_off("B2")
    play.sinks(p, play.HALFWAY)
    assert p.story("charges") == 1 and p.expect(*people.NOBODY_NEAR)
    p.view("collapse", (-11, 5, -33), (0, 6, -6))
    p.wait_for("fallen")
    print("B2 alone", p.story("first_did"), p.story("first"))
    assert p.expect(play.tower("<", 6)) and not p.problems


def back_at_work(p):
    """Replay the ordinary course from the tipping racks, then stay after the end."""
    with open(play.TESTS) as file:
        tests = json.load(file)["tests"]
    start = next(i for i, (_, shot, _) in enumerate(play.SHOTS) if shot == play.horn)
    for test in tests[start:]:
        result = p.call("sim.expect", **test["expect"])
        assert result["ok"], (test["name"], result["checks"], result["problems"][:3])
    p.step(2500)
    inside = p.data("Shift")["inside"]
    working = sum(p.data(name)["mode"] == "work" for name in p.places())
    print("After the steel", inside, "inside,", working, "at work")
    assert inside == working == 40 and not p.problems
    p.view("again", (-6, 2.1, -4), (3, 1.1, -1))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary")
    parser.add_argument("--pictures")
    args = parser.parse_args()
    p = Shift(args.binary, "--threads", "1")
    p.pictures = args.pictures
    if args.pictures:
        os.makedirs(args.pictures, exist_ok=True)
    try:
        play.built(p)
        play.first_light(p)
        play.weight(p)
        down = [name for name in p.places() if p.expect(play.check("animating", "name:" + name, name="down"))]
        print("Fell", down)
        assert down
        scene = p.call("scene.save", name="tipping", voxels=True, quick=True)["scene"]
        evacuation(p, False)
        p.call("scene.load", scene=scene)
        evacuation(p, True)
        one_charge(p)
        if args.pictures:
            p.call("scene.load", scene=scene)
            back_at_work(p)
    finally:
        p.engine.end()


if __name__ == "__main__":
    main()
