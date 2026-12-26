#!/usr/bin/env python3
"""Checks that one hears a building fall without holes.

    scripts/check_collapse_sound.py build/cabal_cli
    scripts/check_collapse_sound.py build/cabal_cli --keep build/sound/check    also keeps the recordings
    scripts/check_collapse_sound.py build/cabal_cli --seeds 40                  more random collapses

It plays the mill, the collapses of examples/load_bearing and ten random ones: the mill, with other charges that go off
at other times. From the first piece that falls to the last large hit, no 50 ms may be more than 12 dB quieter than the
half second around them. The loudness is weighted as in ITU-R BS.1770, so a rumble that nobody hears fills no hole.
A hole counts as silence, and not as a fault, if what falls loses less than a hundredth of the energy in it that it
loses in the half second around, or next to nothing at all: a floor that has come loose and hits nothing yet. The
same holds if all of it is a single brick, next to a hundred times its energy. Silences are printed all
the same. What bodies and loose rubble do is compared with what is heard later, by the time that sound needs from
where most of it sounds at that moment. Nothing is played through the loudspeakers.
"""
import argparse
import array
import concurrent.futures
import json
import math
import os
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import wave

HOME = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
MILL = os.path.join(HOME, "examples", "mill", "mill.game.json")
sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(HOME, "scripts", "lib"), os.path.join(HOME, "examples", "load_bearing")]

import build  # noqa: E402
import loudness  # noqa: E402
import play  # noqa: E402

FRAMES = 800  # Samples in a tick.
LANDS_J = 100.0  # A piece that lands loses so much in a tick: a brick that falls from 3 m.
FALLS_J = 100.0  # Something falls once bodies have so much motion: a brick that has fallen 3 m.
MOST = 200  # Sounds that are listed, which say how far away it is.
LARGE = 0.01  # The last large hit has at least this share of the strongest tick.
TICKS_PER_M = 60 / 343  # Sound's way.
NEARLY = 6  # Ticks within which something sounds at the same moment.
NOTHING_J = 1.0  # What falls loses so little in a tick only while it flies: a brick that lands from 3 cm.
ONE_BRICK_J = 500.0  # A single brick from the top of the mill.
STILL = 0.01  # Next to nothing lands if it loses less than this share of what is lost in the half second around.
WORKERS = max(1, min(6, (os.cpu_count() or 2) // 2))


class Listener(play.Person):
    """Plays Load-bearing, and hears those shots that it is asked for as its camera does."""

    def __init__(self, binary, home):
        self.home = home
        self.sound, self.course, self.far, self.listens = array.array("h"), [], [], False
        shutil.copytree(play.HERE, home, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
        was, build.HERE = build.HERE, home
        try:
            super().__init__(binary)
        finally:
            build.HERE = was

    def step(self, ticks=1):
        if self.listens:
            heard = self.call("project.listen", path="heard.wav", ticks=ticks, most=MOST, course=True, go_on=len(self.sound) > 0)
            with wave.open(os.path.join(self.home, "heard.wav")) as file:
                self.sound.frombytes(file.readframes(file.getnframes()))
            self.far += distances(heard, len(self.course))
            self.course += zip(heard["course"]["lost_j"], heard["course"]["moving_j"])
        super().step(ticks)


def distances(heard, before=0):
    """When each sound began, in ticks of the recording, and how far away."""
    return [(before + one["began_tick"] - heard["start_tick"], one["distance"]) for one in heard["sounds"] if "distance" in one]


def as_heard(course, far):
    """What falls, put at the time when the listener hears it."""
    out = [[0.0, 0.0] for _ in course]
    usual = statistics.median([away for _, away in far] or [0.0])
    for i, (lost, moving) in enumerate(course):
        near = [away for began, away in far if abs(began - i) <= NEARLY]
        at = i + round((statistics.median(near) if near else usual) * TICKS_PER_M)
        if at < len(out):
            out[at] = [out[at][0] + lost, max(out[at][1], moving)]
    return out


def write(path, samples):
    with wave.open(path, "wb") as file:
        file.setnchannels(2)
        file.setsampwidth(2)
        file.setframerate(loudness.RATE)
        file.writeframes(samples.tobytes())


def load_bearing(binary, home, keep):
    person = Listener(binary, os.path.join(home, "load_bearing"))
    out = []
    for _, shot, _ in play.SHOTS:
        if not shot:
            continue
        # The horn, blows and people of the other shots are no collapse.
        person.listens = shot in (play.another_charge, play.to_the_ground, play.the_same, play.another_way, play.to_the_ground_again)
        if person.listens and shot in (play.another_charge, play.the_same, play.another_way):
            person.sound, person.course, person.far = array.array("h"), [], []
        shot(person)
        if shot in (play.to_the_ground, play.the_same, play.to_the_ground_again):
            path = os.path.join(keep, f"load_bearing-{shot.__name__}.wav")
            write(path, person.sound)
            out.append((f"Load-bearing, {shot.__name__}", path, as_heard(person.course, person.far)))
    person.engine.end()
    return out


def mill(binary, home, keep, name, side, wait, seed=None):
    project = os.path.join(home, name)
    os.makedirs(project)
    with open(MILL) as file:
        scene = json.load(file)
    charges = [e for e in scene["world"]["entities"] if e["name"].get("tag") == "charge"]
    if seed is not None:
        dice = random.Random(seed)
        wait, together = dice.randrange(30, 120), dice.randrange(5, 90)
        for one in charges:
            lit = dice.random() < 0.6
            one["data"] = {**one["data"], "side": side if lit else "none", "fuse": dice.randrange(1, together)}
    engine = subprocess.Popen([binary, "serve", "--project", project], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def call(method, **params):
        engine.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n")
        engine.stdin.flush()
        answer = json.loads(engine.stdout.readline())
        if "error" in answer:
            sys.exit(f"{name}: {method}: {answer['error']}")
        return answer["result"]

    call("scene.load", scene=scene)
    call("sim.step", ticks=wait)
    call("sim.set_input", name=side, value=1)
    heard = call("project.listen", path="heard.wav", ticks=720, most=MOST, course=True,
                 listener={"position": {"x": 0, "y": 1.7, "z": -40}, "look_at": {"x": 0, "y": 8, "z": 0}})
    engine.stdin.close()
    engine.wait()
    path = os.path.join(keep, f"{name}.wav")
    shutil.move(os.path.join(project, "heard.wav"), path)
    course = list(zip(heard["course"]["lost_j"], heard["course"]["moving_j"]))
    return [(name.replace("-", " "), path, as_heard(course, distances(heard)))]


def judge(name, path, course):
    """The holes of a recording as text, and how many of them are faults."""
    lost = [tick[0] for tick in course]
    strongest = max(lost, default=0.0)
    falls = [i for i, tick in enumerate(course) if tick[1] >= FALLS_J]
    large = [i for i, j in enumerate(lost) if j >= max(LANDS_J, LARGE * strongest)]
    if not falls or not large:
        return f"{name}: nothing fell", 0, 0
    per_tick = FRAMES / loudness.STEP
    first, last = int(falls[0] * per_tick), int((large[-1] + 1) * per_tick)
    power = loudness.powers(loudness.read(path))
    faults, silences, lines = 0, 0, []
    for begin, steps, deep in loudness.gaps(power, first, last):
        # The ticks that lie wholly in the gap, and the half second around it.
        inside = lost[math.ceil(begin / per_tick):max(math.ceil(begin / per_tick) + 1, int((begin + steps) / per_tick))]
        middle = int((begin + steps / 2) / per_tick)
        around = lost[max(0, middle - 15):middle + 15]
        here, there = sum(inside) / len(inside), sum(around) / len(around)
        silent = here <= max(STILL * there, NOTHING_J) or sum(inside) <= min(STILL * sum(around), ONE_BRICK_J)
        faults, silences = faults + (not silent), silences + silent
        lines.append(f"  {'silence' if silent else 'HOLE'} at {begin / 100:.2f} s for {steps * 10} ms, {deep:.0f} dB deep; what falls lost "
                     f"{here:.1f} J in a tick, and {there:.0f} J in the half second around it")
    head = f"{name}: {first / 100:.2f} s to {last / 100:.2f} s, {sum(lost) / 1000:.0f} kJ, {faults} holes, {silences} silences"
    return "\n".join([head, *lines]), faults, silences


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("binary")
    parser.add_argument("--keep", metavar="FOLDER", help="keep the recordings there")
    parser.add_argument("--seeds", type=int, default=10, help="how many random collapses")
    given = parser.parse_args()
    binary = os.path.abspath(given.binary)
    with tempfile.TemporaryDirectory(prefix="collapse-") as home:
        keep = given.keep or os.path.join(home, "sound")
        os.makedirs(keep, exist_ok=True)
        with concurrent.futures.ProcessPoolExecutor(WORKERS) as crew:
            plays = [crew.submit(load_bearing, binary, home, keep),
                     crew.submit(mill, binary, home, keep, "mill-west", "west", 60),
                     crew.submit(mill, binary, home, keep, "mill-east", "east", 60)]
            plays += [crew.submit(mill, binary, home, keep, f"random-{seed}", "west", 60, seed) for seed in range(1, given.seeds + 1)]
            judged = [crew.submit(judge, *one) for played in plays for one in played.result()]
            faults = 0
            for one in judged:
                text, bad, _ = one.result()
                print(text)
                faults += bad
    if faults:
        sys.exit(f"{faults} holes in which something lands and nothing is heard")
    print("collapses are heard without holes")


if __name__ == "__main__":
    main()
