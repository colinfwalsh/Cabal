#!/usr/bin/env python3
"""Plays load_bearing.game.json from the beginning to the end the way a person would: only with the inputs that keys and
the mouse set, and with the buttons on the screen.

    examples/load_bearing/play.py build/cabal_cli                       # plays, and says how each shot went
    examples/load_bearing/play.py build/cabal_cli --write               # also writes tests/story.test.json
    examples/load_bearing/play.py build/cabal_cli --pictures build/demo-grey
    examples/load_bearing/play.py build/cabal_cli --frames build/demo-grey/frames --every 6
    examples/load_bearing/play.py build/cabal_cli --sounds build/sound/after    # a WAV file of each shot, and how loud it is

After a change of the game or of the engine that changes a collapse, play it again with --write.
"""

import argparse
import base64
import json
import math
import os
import sys
import time
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "..", "scripts", "lib")]
sys.dont_write_bytecode = True

import loudness  # noqa: E402
from build import GAME, Engine  # noqa: E402

TESTS = os.path.join(HERE, "tests", "story.test.json")
VOXELS = 1019040
LEVER = (-1.9, 0.8, -9.1)  # It sounds the horn.
STEP = 4.5 / 60  # Metres that a person walks in a tick.
TURN = 2  # Degrees that a held arrow key turns in a tick, at the input 1.
LIES = 360  # Ticks after its hash was taken, when nothing of the mill moves any more.
LISTENS = 3600  # The most ticks that the engine writes into one file.
HALFWAY = 150  # Ticks after a collapse began, when the mill is on its way down. After about 210 it lies there.


class Person:
    def __init__(self, binary, *more, width=1280, height=720):
        self.engine = Engine(binary, *more)
        self.call = self.engine.call
        with open(GAME) as file:
            self.call("scene.load", scene=json.load(file))
        self.tick = 0  # How many ticks the person has played. The game's own clock goes back in shots 5 to 7.
        self.yaw, self.pitch = -11, 10  # As the eye stands in build.py; a yaw of 0 looks along +z.
        self.inputs, self.held, self.ids, self.problems = [], {}, {}, []
        self.size = {"width": width, "height": height}
        self.pictures = self.frames = self.heard = None
        self.eye = {}  # What it has got used to, from one frame of a film to the next.
        self.every = 6

    # What a person sees.

    def id(self, name):
        if name not in self.ids:
            self.ids[name] = self.call("world.query", name=name)["matches"][0]["entity_u64"]
        return self.ids[name]

    def story(self, key):
        return self.call("world.get_data", entity_id=self.id("Story"), key=key)["data"][key]

    def place(self):
        at = self.call("world.inspect_entity", entity_id=self.id("Player"))["world_transform"]["position"]
        return at["x"], at["y"], at["z"]

    def draw(self, path, **more):
        """As the player sees it: with bloom, and with an eye that got used to the light."""
        seen = self.call("render.screenshot", post_fx=True, **self.size, **more)
        with open(path, "wb") as file:
            file.write(base64.b64decode(seen["png_base64"]))
        return seen

    def picture(self, name):
        if self.pictures:
            self.draw(os.path.join(self.pictures, f"{name}.png"))

    # What a person does.

    def step(self, ticks=1):
        while ticks > 0:
            some = min(ticks, self.every - self.tick % self.every if self.frames else ticks, LISTENS if self.heard is not None else ticks)
            if self.heard is not None:
                self.listen(some)
            self.problems += self.call("sim.step", ticks=some).get("problems", [])
            self.tick += some
            ticks -= some
            if self.frames and self.tick % self.every == 0:
                self.eye = {"eye_was": self.draw(os.path.join(self.frames, f"{self.tick:06}.png"), **self.eye)["eye"]}

    def listen(self, ticks):
        """Adds to `heard` what the next ticks will sound like where the camera is. The engine writes it into the project."""
        name = f"heard-{os.getpid()}.wav"
        self.call("project.listen", path=name, ticks=ticks, go_on=self.tick > 0)
        with wave.open(os.path.join(HERE, name)) as file:
            self.heard += file.readframes(file.getnframes())
        os.remove(os.path.join(HERE, name))

    def write_heard(self, path):
        """Writes a WAV file of what was heard since the last one, and says how loud that was."""
        with wave.open(path, "wb") as file:
            file.setnchannels(2)
            file.setsampwidth(2)
            file.setframerate(loudness.RATE)
            file.writeframes(self.heard)
        self.heard = bytearray()
        steps = loudness.powers(loudness.read(path))
        seconds = [loudness.db(sum(steps[i:i + 100]) / 100) - 0.7 for i in range(0, len(steps) - 99, 100)]
        return f"{loudness.db(sum(steps) / len(steps)) - 0.7:.1f} LUFS" + (f", its seconds from {min(seconds):.1f} to {max(seconds):.1f}" if seconds else "")

    def hold(self, name, value):
        if self.held.get(name, 0) != value:
            self.held[name] = value
            self.inputs.append({"tick": self.tick, "name": name, "value": value})
            self.call("sim.set_input", name=name, value=value)

    def tap(self, name):
        self.hold(name, 1)
        self.step(2)
        self.hold(name, 0)
        self.step(2)

    def press(self, button):
        self.inputs.append({"tick": self.tick, "press": f"name:{button}"})
        self.call("ui.press", of=f"name:{button}")
        self.step()

    def look(self, x, y, z):
        here = self.place()
        dx, dy, dz = x - here[0], y - here[1] - 0.7, z - here[2]
        right = (math.degrees(math.atan2(-dx, dz)) - self.yaw + 180) % 360 - 180
        up = math.degrees(math.atan2(dy, math.hypot(dx, dz))) - self.pitch
        ticks = math.ceil(max(abs(right), abs(up)) / TURN - 1e-9)
        if ticks:
            self.hold("yaw", round(right / ticks / TURN, 4))
            self.hold("pitch", round(up / ticks / TURN, 4))
            self.step(ticks)
            self.hold("yaw", 0)
            self.hold("pitch", 0)
            self.yaw += right
            self.pitch += up

    def walk(self, x, z):
        here = self.place()
        self.look(x, here[1] + 0.7, z)
        self.hold("ahead", -1)
        self.step(round(math.hypot(x - here[0], z - here[2]) / STEP))
        self.hold("ahead", 0)
        self.step()

    def back_away(self, x, z, height):
        """Walks backwards to x, z and keeps looking the other way, at a point 20 m off at this height."""
        here = self.place()
        far = math.hypot(x - here[0], z - here[2])
        self.look(here[0] + (here[0] - x) * 20 / far, height, here[2] + (here[2] - z) * 20 / far)
        self.hold("ahead", 1)
        self.step(round(far / STEP))
        self.hold("ahead", 0)
        self.step()

    def strike(self, x, y, z):
        self.look(x, y, z)
        self.tap("strike")
        self.step(24)

    def set_off(self, post):
        for _ in range(60):  # It is locked until everybody is far enough away.
            if self.story("open") != "no":
                break
            self.tap("board")
            if self.story("open") == "no":
                self.step(30)
        if self.story("open") == "no":
            sys.exit(f"tick {self.tick}: the charge at {post} is still locked: {self.story('hint')}")
        self.press(f"Fire {post}")

    def wait_for(self, state, ticks=2500):
        until = self.tick + ticks
        while self.story("state") != state:
            if self.tick >= until:
                sys.exit(f"tick {self.tick}: still '{self.story('state')}' after {ticks} ticks, not '{state}'")
            self.step(5)

    def wait_until(self, name, key, value, ticks=2500):
        until = self.tick + ticks
        while (now := self.call("world.get_data", entity_id=self.id(name), key=key)["data"][key]) != value:
            if self.tick >= until:
                sys.exit(f"tick {self.tick}: {key} of {name} is still {now} after {ticks} ticks, not {value}")
            self.step(5)

    def pull_the_lever(self):
        """From near by, and again from elsewhere if somebody stands in front of it. The foreman would do it later."""
        for x, z in ((-0.9, -7.6), (-2.6, -7.4), (-1.9, -7.0)) * 3:
            self.get_to(x, z)
            self.strike(*LEVER)
            if self.call("world.get_data", entity_id=self.id("Shift"), key="state")["data"]["state"] != "work":
                return
        sys.exit(f"tick {self.tick}: no hand reaches the lever")

    def get_to(self, x, z):
        """Walks there, also when people are in the way."""
        for _ in range(8):
            self.walk(x, z)
            here = self.place()
            if math.hypot(x - here[0], z - here[2]) < 1:
                return
        sys.exit(f"tick {self.tick}: no way to {x}, {z}, only to {here}")


def check(what, of=None, **more):
    return {"check": what, **({"of": of} if of else {}), **more}


def story(key, value, op="=="):
    return check("data", "name:Story", key=key, op=op, value=value)


def tower(op, height):
    return check("height", "name:Mill", at={"x": 0, "y": 0, "z": 0}, within=4, op=op, value=height)


def built(p):
    p.step(30)
    p.press("Start")
    p.step(700)
    p.picture("1a-rising")
    p.wait_for("enter")
    p.step(60)
    p.picture("1b-built")


def first_light(p):
    p.walk(0, -14)
    p.walk(0, -4)
    p.wait_for("dark")
    p.wait_until("Door", "shut", True)  # Behind the last of the forty.
    p.step(60)
    p.get_to(-7.9, -6)  # From here the first collapse takes the whole mill and the third only the corner. A step further it can be otherwise.
    p.look(-9.7, 1.6, -6)
    p.step(30)
    p.picture("2a-dark")
    p.strike(-10, 1.9, -7.4)  # An iron shutter, which only answers with a hint.
    if "iron" not in p.story("hint"):
        sys.exit(f"the shutter gives no hint: {p.story('hint')}")
    for y, z in ((1.6, -6), (1.6, -6), (1.9, -5.7), (1.9, -5.7), (1.3, -6.2), (1.3, -6.2), (1.3, -5.6), (1.3, -5.6)):
        p.strike(-9.7, y, z)
        if p.story("state") == "racks":
            break
    p.wait_for("racks", 60)
    p.back_away(-4.4, -3.2, -0.6)
    p.look(-9, 0.0, -5.3)
    p.step(200)  # The dust thins out.
    p.picture("2b-light")
    p.walk(-3, -7)


def weight(p):
    p.get_to(1.5, -6.3)
    p.look(3.9, 1.4, 0)
    p.step(90)
    p.picture("3a-racks")
    p.get_to(3.9, -5.6)
    p.look(3.9, 1.95, -3.6)
    p.step(5)
    p.tap("strike")
    p.step(80)
    p.picture("3b-toppling")


def horn(p):
    p.wait_for("out", 600)
    p.step(120)
    p.pull_the_lever()
    p.picture("3c-horn")
    p.get_to(0, -8)
    p.get_to(0, -16)
    p.back_away(-6, -37, 9)
    p.wait_for("loads")


def too_early(p):
    p.look(0, 8, 0)
    p.hold("loads", 1)
    p.step(40)
    p.hold("loads", 0)
    p.wait_for("fire", 60)
    p.tap("board")
    p.picture("3d-locked")
    if p.story("open") != "no" or "locked" not in p.story("hint"):
        sys.exit(f"the charges aren't locked: {p.story('hint')}")


def one_charge(p):
    p.look(0, 8, 0)
    p.hold("loads", 1)
    p.step(440)
    p.picture("4a-loads")
    p.hold("loads", 0)
    p.step(2)
    p.wait_for("fire")
    p.set_off("D4")
    p.step(300)
    p.picture("4b-stands")


def sinks(p, ticks):
    until = p.tick + 1500
    while p.story("sink") < ticks:
        if p.tick >= until:
            sys.exit(f"tick {p.tick}: the mill is still standing after the charge at {p.story('last')}")
        p.step(5)


def another_charge(p):
    p.set_off("B2")
    sinks(p, HALFWAY)


def to_the_ground(p):
    p.wait_for("fallen")
    p.step(LIES)
    p.picture("4c-fallen")


def back(p):
    p.tap("back")
    p.wait_for("again")
    sinks(p, HALFWAY)
    p.picture("5a-replay")


def the_same(p):
    p.wait_for("same")
    p.step(60)
    p.picture("5b-same")


def the_board(p):
    p.tap("back")
    p.wait_for("other")
    p.step(25)
    p.picture("6a-board")


def another_way(p):
    p.set_off("A1")
    p.step(HALFWAY)


def to_the_ground_again(p):
    p.wait_for("ruin")
    p.picture("6b-falls")
    p.step(LIES)
    p.picture("6c-another")


def it_holds(p):
    p.tap("back")
    p.wait_for("steel")
    p.step(100)
    p.picture("7-steel")
    p.wait_for("ready")
    p.step(120)
    p.picture("7-ready")
    p.tap("back")
    p.step(130)
    p.picture("7a-attack")
    p.wait_for("end")
    p.step(5)
    p.picture("7b-holds")


def far_away(op="=="):
    return check("data", "name:Shift", key="near", op=op, value=0)


def readable(where):
    """Nothing of the interface is cut off or covered, neither in a wide picture nor in a tall one. This looks at one
    tick, because laying out the interface four times takes longer than the tick."""
    return f"readable in any shape: {where}", None, [check(what, width=width, height=1080) for what in ("ui_fits", "ui_uncovered") for width in (1920, 608)]


SHOTS = [
    ("1: the mill rises, its clock starts, and what stands in it is there", built, [
        story("state", "enter"), check("voxels", "name:Mill", op="==", value=VOXELS), check("count", "tag:fence", op="==", value=0),
        check("position", "name:Crate 1", axis="y", op=">", value=0), check("ui_text", "name:Clock", op="contains", value="0:2")]),
    readable("the goal and the numbers"),
    ("2: blows with the hammer let light fall in", first_light, [
        story("state", "racks"), check("voxels", "name:Mill", op="<=", value=VOXELS - 500), check("position", "name:Door", axis="x", op="<", value=0.01)]),
    ("3: the racks tip among the workers", weight, [
        check("animating", "tag:person", name="down"), check("data", "name:Shift", key="state", value="work")]),
    ("3: the horn calls everybody out through the door and cart entry", horn, [
        story("state", "loads"), check("position", "name:Rack top 1", axis="y", op="<", value=1.3),
        check("position", "name:Rack top 5", axis="y", op="<", value=1.3), check("position", "name:Door", axis="x", op=">", value=2.6),
        check("data", "name:Shift", key="state", op="!=", value="work"), check("data", "name:Gate south 1", key="loose", value=True)]),
    ("3: the charges are locked as long as somebody is near", too_early, [
        story("state", "fire"), story("open", "no"), story("hint", "The charges are locked: not everybody is out yet"), check("ui_visible", "name:Board", negate=True), far_away("!=")]),
    ("4: one charge at the edge leaves the mill standing", one_charge, [story("state", "fire"), tower(">", 20), story("corner", "stands"), check("data", "name:Story", key="charges", op="==", value=1), far_away()]),
    ("4: one at a post in the middle makes it give way", another_charge, [story("state", "falling"), tower("<", 20)]),
    ("4: the mill comes down, and its hash is taken", to_the_ground, [
        story("state", "fallen"), tower("<", 6), story("first", "-", "!="), story("first_did", "everything fell"), check("voxels", "name:Mill", op="<", value=VOXELS // 8)]),
    readable("the hash"),
    ("5: back in time, the same input is played again", back, [story("state", "again"), tower("<", 20), check("ui_visible", "name:Replay")]),
    ("5: the same collapse, the same hash", the_same, [
        story("state", "same"), tower("<", 6), check("data", "name:Story", key="second", value_of="first"), check("ui_visible", "name:Replay", negate=True)]),
    ("6: back once more, the board asks for another post", the_board, [story("state", "other"), check("ui_visible", "name:Board")]),
    readable("the board"),
    ("6: from the same moment, the post in the corner", another_way, [story("state", "more"), story("third_post", "A1"), tower(">", 20)]),
    ("6: another collapse, another hash: only the corner fell", to_the_ground_again, [
        story("state", "ruin"), tower(">", 20), story("corner", "fell"), story("third_did", "only the corner fell"), check("data", "name:Story", key="third", value_of="first", negate=True)]),
    ("7: with steel in it, the mill holds against the same charges", it_holds, [
        story("state", "end"), story("title", "It holds"), tower(">", 20), check("ui_visible", "name:End"), check("ui_visible", "name:Again"),
        check("data", "name:Shift", key="state", value="work")]),
    readable("the end"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("binary")
    parser.add_argument("--write", action="store_true", help="write what the person did to tests/story.test.json")
    parser.add_argument("--pictures", metavar="DIR", help="draw two pictures of each shot")
    parser.add_argument("--frames", metavar="DIR", help="draw a picture every few ticks, for films")
    parser.add_argument("--sounds", metavar="DIR", help="write what is heard in each shot, and say how loud it is")
    parser.add_argument("--every", type=int, default=6, help="ticks from one frame to the next")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--threads", type=int)
    given = parser.parse_args()
    for folder in (given.pictures, given.frames, given.sounds):
        if folder:
            os.makedirs(folder, exist_ok=True)

    person = Person(given.binary, *(["--threads", str(given.threads)] if given.threads else []), width=given.width, height=given.height)
    person.pictures, person.frames, person.every = given.pictures, given.frames, given.every
    person.heard = bytearray() if given.sounds else None
    tests = []
    for name, play, checks in SHOTS:
        begin, before, began = person.tick, len(person.inputs), time.time()
        if play:
            play(person)
        print(f"{name}: tick {begin} to {person.tick}, {time.time() - began:.1f} s", flush=True)
        seen = person.call("sim.expect", checks=checks, mode="together", within_ticks=0)
        if not seen["ok"]:
            sys.exit(f"{name}: " + "; ".join(f"{one['check']}: {one['actual']}" for one in seen["checks"] if not one["passed"]))
        if person.heard:
            file = f"{len([one for one in tests if one['expect']['within_ticks']]) + 1:02}-{play.__name__}.wav"
            print(f"    {file}: {person.write_heard(os.path.join(given.sounds, file))}", flush=True)
        tests.append({"name": name, **({"continues": True} if tests else {"game": os.path.basename(GAME)}), "expect": {
            "within_ticks": person.tick - begin, "mode": "together",
            "inputs": [{**one, "tick": one["tick"] - begin} for one in person.inputs[before:]],
            # The tick of the game, which `go_back` turns back too.
            "checks": [check("tick", op=">=", value=person.call("engine.status")["tick"]), *checks]}})
    print({key: person.story(key) for key in ("title", "first", "second", "third", "verdict")})
    if person.problems:
        sys.exit(f"{len(person.problems)} problems: {json.dumps(person.problems[:5])}")
    if given.write:
        with open(TESTS, "w") as file:
            file.write('{"format": "cabal.test", "version": 1, "tests": [\n')
            file.write(",\n".join(one_test(test) for test in tests))
            file.write("\n]}\n")
    person.engine.end()


def one_test(test):
    """A test with one check or input on each line."""
    expect = test["expect"]
    lists = ", ".join(f'"{key}": [\n    ' + ",\n    ".join(json.dumps(one) for one in expect[key]) + "]" for key in ("checks", "inputs"))
    head = json.dumps({key: value for key, value in test.items() if key != "expect"})[:-1]
    return f' {head}, "expect": {{"within_ticks": {expect["within_ticks"]}, "mode": "{expect["mode"]}", {lists}}}}}'


if __name__ == "__main__":
    main()
