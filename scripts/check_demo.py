#!/usr/bin/env python3
"""Decides how far examples/load_bearing is from finished: the lines of the table "When is the demo finished?" in
docs/research/targets-and-demo.md that need no graphics processor.

    scripts/check_demo.py build/cabal_cli
    scripts/check_demo.py build/cabal_cli --runs 5              # tick times: each tick's best of 5 runs
    scripts/check_demo.py build/cabal_cli --compare build/old --runs 3  # timings and exact hashes only
    scripts/check_demo.py build/cabal_cli --players 1 --seed 17 # one random player again
    scripts/check_demo.py build/cabal_cli --player-ticks 10800 --time-players all    # the whole target for random players
    scripts/check_demo.py build/cabal_cli --player-ticks 10800 --time-players heavy  # only the slow stretches alone
    scripts/check_demo.py build/cabal_cli --players 1 --seed 17 --player-ticks 5321  # the same player, up to this tick

It plays the course of the play tests, all seven shots with the recorded inputs, and lets random players loose on it.
A line is `ok`, `FAILED`, `report` for a number that depends on the computer and what else runs on it, or
`not checked`. Only FAILED makes the script exit with 1, and `not checked` never counts as passed.

Random players first play several at once, in calls of up to 30 ticks. That finds crashes, problems and refused
rewinds. With --time-players they play the same again in calls of one tick, and the hashes at the end of every stretch
must be those of the first time. `all` lets each play alone, with the clock on every tick. `heavy` lets them play beside
each other once more, and repeats alone only the stretches with a tick above 12 ms: what runs beside a player can slow a
tick down, but not speed it up. A tick in which the game goes back may take 16.6 ms. With --runs 3 a player with
a tick above 12 ms plays those stretches up to three times alone, and the best time counts.
Ticks of a random player count from where that player began. The game's own ticks go back with the game.
The game puts a player who fell out of the world back in the next tick. So only calls of one tick see every fall.
"""

import argparse
import concurrent.futures
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time

HOME = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DEMO = os.path.join(HOME, "examples", "load_bearing")
HASH_EVERY = 60
MOST_MEMORY = 2e9  # Bytes, with the moments for going back.
REWINDS = 100
HEAP_SECONDS = 10
STARTS = ("menu", "enter", "racks", "fire", "fallen", "ready")  # Where random players begin.
PLAYER_TICKS = 400
PLAYERS, LONG_TICKS = 200, 10_800  # The target: so many players, for three minutes each.
MOST_MS, MOST_BACK_MS = 12, 16.6  # For a tick, and for one in which the game goes back.
AXES, KEYS = ("side", "ahead", "yaw", "pitch"), ("strike", "loads", "board", "back", "help")
BUTTONS = ("Start", "Again", *(f"Fire {letter}{number}" for letter in "ABCD" for number in "1234"))
LOWEST = -3  # Metres. The cellar's floor is at -2.6. The rule "nobody is lost" puts whoever is below this back at the start.


class Refused(Exception):
    pass


class Engine:
    no_count = None  # Why the memory in use can't be counted, once that is known.

    def __init__(self, binary, threads=1, project=DEMO):
        self.log = tempfile.TemporaryFile(mode="w+")
        self.process = subprocess.Popen([binary, "serve", "--project", project, "--threads", str(threads)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=self.log, text=True)
        self.peak = 0

    def call(self, method, **params):
        self.process.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n")
        self.process.stdin.flush()
        line = self.process.stdout.readline()
        if not line:
            raise RuntimeError(f"the engine ended during {method}, exit code {self.process.wait()}: {self.said()[-600:]}")
        answer = json.loads(line)
        if "error" in answer:
            raise Refused(f"{method}: {answer['error'].get('message', answer['error'])}")
        return answer["result"]

    def said(self):
        self.log.seek(0)
        return self.log.read()

    def story(self, key):
        if not hasattr(self, "story_id"):
            self.story_id = self.call("world.query", name="Story")["matches"][0]["entity_u64"]
        return self.call("world.get_data", entity_id=self.story_id, key=key)["data"][key]

    def memory(self):
        """Bytes that the engine has in use, None where nothing can count them, and bytes that the system has given it.
        The second number also grows when the allocator only spreads the same blocks over more pages."""
        given = int(subprocess.run(["ps", "-o", "rss=", "-p", str(self.process.pid)], capture_output=True, text=True).stdout) * 1024
        if Engine.no_count:
            return None, given
        if not shutil.which("heap"):
            Engine.no_count = "that needs the tool `heap` of macOS"
            return None, given
        try:
            said = subprocess.run(["heap", "-s", str(self.process.pid)], capture_output=True, text=True, timeout=HEAP_SECONDS).stdout
        except subprocess.TimeoutExpired:  # On some Macs it never answers. It wouldn't the next time either.
            Engine.no_count = f"`heap` gave no answer within {HEAP_SECONDS} s"
            return None, given
        used = re.search(r"All zones: \d+ nodes \((\d+) bytes\)", said)
        return int(used[1]) if used else None, given

    def end(self):
        self.process.stdin.close()
        _, code, used = os.wait4(self.process.pid, 0)
        self.process.returncode = os.waitstatus_to_exitcode(code)
        self.peak = used.ru_maxrss * (1 if sys.platform == "darwin" else 1024)
        if self.process.returncode:
            raise RuntimeError(f"the engine ended with exit code {self.process.returncode}: {self.said()[-600:]}")


class Course:
    """The play tests one after another, as one stream of inputs."""

    def __init__(self):
        with open(os.path.join(DEMO, "load_bearing.game.json")) as file:
            self.scene = json.load(file)
        with open(os.path.join(DEMO, "tests", "story.test.json")) as file:
            tests = json.load(file)["tests"]
        self.inputs, self.shots, tick = [], [], 0
        for test in tests:
            self.inputs += [{**one, "tick": tick + one["tick"]} for one in test["expect"].get("inputs", [])]
            tick += test["expect"]["within_ticks"]
            if test["expect"]["within_ticks"]:
                self.shots.append((test["name"], tick))
        self.ticks = tick

    def play(self, engine, stride, until=None, before=None):
        """Yields the tick, the answer and the seconds of each call, at most `stride` ticks at a time. `before` runs when
        the game is loaded."""
        engine.call("scene.load", scene=self.scene)
        if before:
            before()
        ends, waiting, tick = {end for _, end in self.shots}, list(self.inputs), 0
        until = until or self.ticks
        while tick < until:
            while waiting and waiting[0]["tick"] == tick:
                one = waiting.pop(0)
                if "press" in one:
                    engine.call("ui.press", of=one["press"])
                else:
                    engine.call("sim.set_input", name=one["name"], value=one["value"])
            following = min([tick + stride - tick % stride, until, *(end for end in ends if end > tick), *(one["tick"] for one in waiting[:1])])
            began = time.perf_counter()
            answer = engine.call("sim.step", ticks=following - tick)
            spent, tick = time.perf_counter() - began, following
            yield tick, answer, spent

    def shot(self, tick):
        return next(name.split(":")[0] for name, end in self.shots if tick <= end)


def tower(engine, op, height, ticks=0):
    check = {"check": "height", "of": "name:Mill", "at": {"x": 0, "y": 0, "z": 0}, "within": 4, "op": op, "value": height}
    return engine.call("sim.expect", checks=[check], within_ticks=ticks, mode="always")


def whole_course(binary, course, threads, saves=None):
    """Plays everything and says what was found on the way."""
    engine = Engine(binary, threads)
    found = {"hashes": {}, "problems": [], "towers": {}, "saves": {}}
    ends = {end: name.split(":")[0] for name, end in course.shots}
    for tick, answer, _ in course.play(engine, HASH_EVERY):
        found["problems"] += answer["problems"]
        if tick % HASH_EVERY == 0 or tick in ends:
            found["hashes"][tick] = (answer["world_hash"], answer["physics_hash"])
        if saves and (stage := engine.story("state")) in STARTS and stage not in found["saves"]:
            found["saves"][stage] = os.path.join(saves, f"{stage}.json")
            with open(found["saves"][stage], "w") as file:
                json.dump(engine.call("scene.save", name=stage, voxels=True)["scene"], file)
        if tick in ends:
            found["towers"][ends[tick]] = {op: tower(engine, op, height)["ok"] for op, height in (("<", 6), (">", 20))}
    found["story"] = {key: engine.story(key) for key in ("title", "first", "second", "third", "third_did")}
    found["stands"] = tower(engine, ">", 20, 600)
    found["returned"] = engine.call("sim.expect", mode="together", within_ticks=2400, checks=[
        {"check": "data", "of": "name:Shift", "key": "inside", "value": 40},
        {"check": "data", "of": "tag:person", "key": "mode", "op": "!=", "value": "work", "negate": True},
        {"check": "animating", "of": "tag:person", "name": "lever"},
        {"check": "holding", "of": "tag:person"}])
    engine.end()
    found["log"], found["peak"] = engine.said(), engine.peak
    return found


def rewinds(binary, course):
    """Goes back again and again from the middle of a collapse, and says how much memory that takes."""
    engine = Engine(binary)
    fallen = max(end for name, end in course.shots if name.startswith("4"))
    for _ in course.play(engine, HASH_EVERY, until=fallen - 300):
        pass
    engine.call("sim.keep_states", every=900)
    tick, ends, sizes, times = engine.call("engine.status")["tick"], set(), [], []
    for n in range(REWINDS):
        ends.add(engine.call("sim.step", ticks=20)["world_hash"])
        began = time.perf_counter()
        engine.call("sim.rewind", tick=tick)
        times.append(time.perf_counter() - began)
        if n in (0, REWINDS - 1):
            sizes.append(engine.memory())
    engine.end()
    return {"ends": len(ends), "first": sizes[0], "last": sizes[1], "times": sorted(times)}


def tick_times(binary, course, runs):
    """Milliseconds of each tick, the best of all runs, with one thread and nothing else of this script running.
    What the call around a tick takes, mostly the hash of the state, is part of it."""
    best, medians, back = [], [], set()
    for _ in range(runs):
        engine, times, before = Engine(binary), [], 0
        for tick, answer, spent in course.play(engine, 1):
            times.append(spent * 1000)
            if answer["tick"] != before + 1:
                back.add(tick)
            before = answer["tick"]
        engine.end()
        best = [min(pair) for pair in zip(best, times)] if best else times
        medians.append(sorted(times)[len(times) // 2])
    return best, medians, back


def shift_times(course, best, ordinary):
    # The shift is in by the first blow. Stop counting work at the blow on the rack.
    blows = [one["tick"] for one in course.inputs if one.get("name") == "strike" and one["value"]]
    working = sorted(best[blows[0]:next(tick for tick in blows if course.shot(tick) == "3")])
    charge = max(one["tick"] for one in course.inputs if one.get("press", "").startswith("name:Fire ") and course.shot(one["tick"]) == "4")
    falling = [(ms, tick) for ms, tick in ordinary if tick > charge and course.shot(tick) in ("4", "5")]
    return working, falling


def compare_times(binary, previous, course, runs):
    """Alternate short sections of the same recording, checking both hashes after every tick."""
    best = [[], []]
    hashes = []
    back = set()
    for run in range(runs):
        engines = []
        times = [[], []]
        before = [0, 0]
        try:
            for path in (previous, binary):
                engines.append(Engine(path))
            play = [course.play(e, 1) for e in engines]
            for start in range(0, course.ticks, HASH_EVERY):
                # Switch who goes first in each section and each round. Only one engine steps at once.
                order = (0, 1) if (start // HASH_EVERY + run) % 2 == 0 else (1, 0)
                for k in order:
                    for _ in range(min(HASH_EVERY, course.ticks - start)):
                        tick, answer, spent = next(play[k])
                        if answer["problems"]:
                            raise SystemExit(f"problems in run {run + 1}, tick {tick}: {answer['problems']}")
                        times[k].append(spent * 1000)
                        if answer["tick"] != before[k] + 1:
                            back.add(tick)
                        before[k] = answer["tick"]
                        state = (answer["tick"], answer["world_hash"], answer["physics_hash"])
                        if len(hashes) < tick:
                            hashes.append(state)
                        elif hashes[tick - 1] != state:
                            raise SystemExit(f"state differs in run {run + 1}, shot {course.shot(tick)}, tick {tick}")
        finally:
            for e in engines:
                e.end()
        print(f"Run {run + 1} matched at all {course.ticks} ticks. Host load {os.getloadavg()[0]:.1f}", flush=True)
        for k, label in enumerate(("Before", "After")):
            # Keep individual runs visible. A different run can win at each tick.
            ordinary = [(ms, t) for t, ms in enumerate(times[k], 1) if t not in back]
            _, collapse = shift_times(course, times[k], ordinary)
            peak, tick = max(collapse)
            print(f"  {label}: {sum(ms > 12 for ms, _ in collapse)} of {len(collapse)} above 12 ms, "
                  f"worst {peak:.3f} ms at course tick {tick} (simulation {hashes[tick - 1][0]})", flush=True)
            best[k] = [min(pair) for pair in zip(best[k], times[k])] if run else times[k]

    for path, samples in zip((previous, binary), best):
        ordinary = sorted((ms, tick) for tick, ms in enumerate(samples, 1) if tick not in back)
        work, falling = shift_times(course, samples, ordinary)
        print(f"{path} best per tick over {runs} runs, in ms")
        print(f"  Work median {work[len(work) // 2]:.3f}, ordinary p99 {ordinary[len(ordinary) * 99 // 100][0]:.3f}")
        print(f"  Collapse median {falling[len(falling) // 2][0]:.3f}, worst {falling[-1][0]:.3f}, "
              f"{sum(ms > 12 for ms, _ in falling)} of {len(falling)} above 12 ms")
        print("  Slowest collapse ticks (course / simulation): " + ", ".join(
            f"{tick} / {hashes[tick - 1][0]} ({ms:.3f} ms)" for ms, tick in reversed(falling[-5:])))


def wild_player(binary, start, seed, ticks=PLAYER_TICKS, timed=(), until=None):
    """Somebody who does anything at all. The same start and seed do the same things, however many ticks a call has.

    A stretch lies between two handfuls of inputs. It is one call, or one for each tick if it begins at a tick in `timed`.
    Then `times` has the milliseconds of its ticks, measured as in `tick_times`, and `back` those in which the game went back.
    `wrong` says what went wrong, and after how many ticks that was first seen."""
    dice, engine = random.Random(seed), Engine(binary)
    found = {"ends": [], "times": [0.0] * ticks, "back": set(), "went_back": 0, "wrong": {}}
    tick = 0
    try:
        with open(start) as file:
            engine.call("scene.load", scene=json.load(file))
        player = engine.call("world.query", name="Player")["matches"][0]["entity_u64"]
        before = engine.call("engine.status")["tick"]
        while tick < (until or ticks):
            for _ in range(dice.randint(1, 3)):
                what = dice.random()
                if what < 0.45:
                    engine.call("sim.set_input", name=dice.choice(AXES), value=round(dice.uniform(-1, 1), 3))
                elif what < 0.8:
                    engine.call("sim.set_input", name=dice.choice(KEYS), value=dice.randint(0, 1))
                else:
                    try:
                        engine.call("ui.press", of=f"name:{dice.choice(BUTTONS)}")
                    except Refused:
                        pass  # That button isn't there now.
            stretch, one_by_one, returned = min(dice.randint(1, 30), ticks - tick), tick in timed, False
            for part in [1] * stretch if one_by_one else [stretch]:
                began = time.perf_counter()
                answer = engine.call("sim.step", ticks=part)
                spent, tick = time.perf_counter() - began, tick + part
                went_back = answer["tick"] != before + part
                before, returned = answer["tick"], returned or went_back
                if one_by_one:
                    found["times"][tick - 1] = spent * 1000
                    if went_back:
                        found["back"].add(tick)
                for problem in answer["problems"]:
                    found["wrong"].setdefault(named(problem), tick)
                if engine.call("world.inspect_entity", entity_id=player)["world_transform"]["position"]["y"] < LOWEST:
                    found["wrong"].setdefault(f"the player fell out of the world, below {LOWEST} m", tick)
            found["went_back"] += returned
            found["ends"].append((tick, answer["tick"], answer["world_hash"], answer["physics_hash"]))
        engine.end()
        if engine.said().strip():
            found["wrong"][f"the log says: {engine.said()[:300]}"] = tick
    except Exception as error:  # Each of them is a finding, whatever it is.
        found["wrong"][str(error)] = tick
        engine.process.kill()
        engine.process.wait()
    return found


def named(problem):
    """A problem without the game's tick and without how often it occurred, so that the same one is found once."""
    text = re.sub(r"^tick \d+: | \(\d+ times\)$", "", problem)
    return f"refused rewind: {text}" if re.search(r"\bgo_back: (?!`carry`)", text) else text


def slow_stretches(found):
    """Where the stretches with a tick above 12 ms begin, and where the last of them ends."""
    slow, start, until = set(), 0, 0
    # A player who ended early may have begun one more.
    for end in (*(end for end, *_ in found["ends"]), len(found["times"])):
        if max(found["times"][start:end], default=0) > MOST_MS:
            slow.add(start)
            until = end
        start = end
    return slow, until


def add_repeat(found, again):
    """Adds what came of it when a player played the same again. Each tick keeps its best time."""
    differ = next((one[0] for one, other in zip(found["ends"], again["ends"]) if one != other), None)
    if differ:
        found["wrong"].setdefault("played again, the state is another one", differ)
    for text, tick in again["wrong"].items():
        found["wrong"][text] = min(tick, found["wrong"].get(text, tick))
    found["times"] = [min(pair) if all(pair) else max(pair) for pair in zip(found["times"], again["times"])]
    found["back"] |= again["back"]


def wild_players(binary, saves, given, line):
    """Lets the random players loose, and times them if that is wanted. `line` prints."""
    seeds, ticks, runs = range(given.seed, given.seed + given.players), given.player_ticks, given.runs
    stages = {n: STARTS[n % len(STARTS)] for n in seeds}

    def play(n, timed=(), until=None):
        return wild_player(binary, saves[stages[n]], n, ticks, timed, until)

    def together(timed=()):
        with concurrent.futures.ThreadPoolExecutor(given.workers) as pool:
            return dict(zip(seeds, pool.map(lambda n: play(n, timed), seeds)))

    def findings():
        return {n: one["wrong"] for n, one in found.items() if one["wrong"]}

    def tell(wrong):
        for n, all_of_it in wrong.items():
            for text, tick in list(all_of_it.items())[:5]:
                line("", False, f"--players 1 --seed {n}, from '{stages[n]}', after {tick} ticks: {text}")
            if len(all_of_it) > 5:
                line("", False, f"and {len(all_of_it) - 5} more of --seed {n}")

    began = time.time()
    found = together()
    failed = findings()
    line("Wild players", not failed, f"{given.players} players of {ticks} ticks in {time.time() - began:.0f} s, from {len(STARTS)} places in the game: "
         f"{len(failed)} crashes, problems or falls out of the world. The game went back {sum(one['went_back'] for one in found.values())} times")
    tell(failed)
    target = f"{PLAYERS} streams of {LONG_TICKS:,} ticks, no tick above {MOST_MS} ms"
    if not given.time_players:
        return line("Wild players", None, target)

    known = {n: dict(wrong) for n, wrong in failed.items()}
    if given.time_players == "heavy":
        began = time.time()
        for n, again in together(range(ticks)).items():
            add_repeat(found[n], again)
        line("", "report", f"the same again in calls of one tick, {given.workers} players at once, in {time.time() - began:.0f} s: "
             f"{sum(ms > MOST_MS for one in found.values() for ms in one['times'])} ticks above {MOST_MS} ms beside each other")

    # From here on one player at a time, so that nothing of this script disturbs the clock.
    began, alone, load = time.time(), {}, 0
    for n, one in found.items():
        for run in range(runs):
            timed, until = (range(ticks), ticks) if given.time_players == "all" and not run else slow_stretches(one)
            if not timed:
                break
            again = play(n, timed, until)
            alone.setdefault(n, [ms > 0 for ms in again["times"]])
            add_repeat(one, again)
        load = max(load, os.getloadavg()[0])
        mine, slowest = alone.get(n, [False] * ticks), max(one["times"])
        tick = one["times"].index(slowest)
        slow = [f"{ms:.1f} ms in tick {at}{' (the game goes back)' * (at in one['back'])}" for at, ms in enumerate(one["times"], 1) if ms > MOST_MS]
        line("", "report", f"--seed {n}, from '{stages[n]}', {sum(mine)} ticks timed alone: slowest {slowest:.1f} ms in tick {tick + 1}"
             + " (beside others)" * (not mine[tick]) + f". Above {MOST_MS} ms: {', '.join(slow)}" * bool(slow))

    times = [(ms, tick in one["back"]) for one in found.values() for tick, ms in enumerate(one["times"], 1) if ms]
    late, late_back = sum(ms > MOST_MS for ms, back in times if not back), sum(ms > MOST_BACK_MS for ms, back in times if back)
    counted = sum(map(sum, alone.values()))
    line("Wild players", "report", f"{counted} ticks of {len(alone)} players timed alone in {time.time() - began:.0f} s, with one thread, best of up to {runs}. "
         f"Load of the computer: at most {load:.1f}")
    if given.time_players == "heavy":
        line("", "report", f"the other {len(times) - counted} ticks were timed only beside other players, and took at most {MOST_MS} ms there")
    line("", "report", f"{late} of {sum(not back for _, back in times)} ticks above {MOST_MS} ms, "
         f"{late_back} of {sum(back for _, back in times)} in which the game goes back above {MOST_BACK_MS} ms")
    failed = findings()
    tell({n: {text: tick for text, tick in wrong.items() if text not in known.get(n, {})} for n, wrong in failed.items()})
    if given.players < PLAYERS or ticks < LONG_TICKS:
        return line("Wild players", None, target)
    line("Wild players", not failed and not late and not late_back, f"{given.players} streams of {ticks:,} ticks: "
         f"{len(failed)} with a crash, a problem, a refused rewind or a fall, {late + late_back} ticks too slow")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("binary")
    parser.add_argument("--players", type=int, default=PLAYERS, help="how many random players")
    parser.add_argument("--player-ticks", type=int, default=PLAYER_TICKS, help=f"how long each of them plays, {PLAYER_TICKS} ticks unless given")
    parser.add_argument("--time-players", choices=("all", "heavy"), help="also time their ticks: all of them alone, or alone only where one was slow beside others")
    parser.add_argument("--seed", type=int, default=0, help="the seed of the first one; each has the next number")
    parser.add_argument("--runs", type=int, default=1, help="how often the course is played for the tick times, and at most a random player with a slow tick")
    parser.add_argument("--workers", type=int, default=6, help="how many random players at once")
    parser.add_argument("--compare", help="only compare tick times and hashes with a previous binary")
    given = parser.parse_args()
    if given.runs < 1:
        parser.error("--runs must be positive")
    if given.player_ticks < 1:
        parser.error("--player-ticks must be positive")
    if given.compare:
        return compare_times(os.path.abspath(given.binary), os.path.abspath(given.compare), Course(), given.runs)
    binary, course, failures = os.path.abspath(given.binary), Course(), 0

    def line(name, result, text):
        nonlocal failures
        failures += result is False
        word = {True: "ok", False: "FAILED", None: "not checked"}.get(result, result)
        print(f"{word:12} {name:13} {text}", flush=True)

    # First and alone, so that nothing of this script disturbs the clock.
    best, medians, back = tick_times(binary, course, given.runs)
    ordinary = sorted((ms, tick) for tick, ms in enumerate(best, 1) if tick not in back)
    line("Frame times", "report", f"ticks with one thread, best of {given.runs}: median {ordinary[len(ordinary) // 2][0]:.2f} ms, "
         f"99 % below {ordinary[len(ordinary) * 99 // 100][0]:.1f} ms, {sum(ms > 4 for ms, _ in ordinary)} of {len(best)} above 4 ms, "
         f"{sum(ms > 12 for ms, _ in ordinary)} above 12 ms. Load of the computer: {os.getloadavg()[0]:.1f}")
    line("", "report", "slowest: " + ", ".join(f"{ms:.1f} ms in shot {course.shot(tick)} (tick {tick})" for ms, tick in ordinary[:-6:-1]))
    line("", "report", "ticks in which the game goes back: " + ", ".join(f"{best[tick - 1]:.1f} ms in shot {course.shot(tick)}" for tick in sorted(back)))
    line("", "report", "medians of the runs: " + ", ".join(f"{ms:.2f} ms" for ms in medians))
    working, falling = shift_times(course, best, ordinary)
    line("Shift", "report", f"work median {working[len(working) // 2]:.2f} ms, {sum(ms > 4 for ms in working)} of {len(working)} above 4 ms")
    line("Collapse", "report", f"first fall and replay worst {falling[-1][0]:.2f} ms, {sum(ms > 12 for ms, _ in falling)} of {len(falling)} above 12 ms")
    line("Frame times", None, "pictures on the graphics processor, on mains power, five runs in a row")

    with tempfile.TemporaryDirectory() as saves:
        with concurrent.futures.ThreadPoolExecutor() as pool:
            one = pool.submit(whole_course, binary, course, 1, saves)
            eight = pool.submit(whole_course, binary, course, 8)
            again = pool.submit(rewinds, binary, course)
            one, eight, again = one.result(), eight.result(), again.result()

        differ = [tick for tick in one["hashes"] if one["hashes"][tick] != eight["hashes"].get(tick)]
        line("Replay", not differ, f"{len(one['hashes'])} hashes of the world and of physics, 1 and 8 threads: "
             + (f"differ from tick {differ[0]}, in shot {course.shot(differ[0])}" if differ else "all the same"))
        told = one["story"]
        line("", told["first"] == told["second"] != "-", f"shot 5 repeats the collapse of shot 4: {told['first']}, {told['second']}")
        line("", told["third"] not in ("-", told["first"]), f"shot 6 ends otherwise: {told['third']}")
        line("Replay", None, "other platforms (scripts/check_determinism.py does that in CI), and with the graphics processor")

        line("Story", one["towers"]["4"]["<"], "less than 6 m of the tower hold after shot 4")
        line("", one["towers"]["6"][">"] and one["story"]["third_did"] == "only the corner fell",
             "after shot 6 more than 20 m of it hold, and only the corner fell")
        line("", told["title"] == "It holds" and one["stands"]["ok"], f"shot 7 ends with '{told['title']}', and 600 ticks later more than 20 m hold")
        line("Shift", one["returned"]["ok"] and eight["returned"]["ok"], "all 40 back inside and working within 50 seconds, with 1 and 8 threads")

        said = [what for found in (one, eight) for what in found["problems"] + found["log"].strip().splitlines()]
        line("Log", not said, f"{len(said)} errors and warnings{': ' + str(said[0])[:300] if said else ''}")
        line("Log", None, "pipelines created after the first frame")

        line("Memory", one["peak"] <= MOST_MEMORY, f"at most {one['peak'] / 1e6:,.0f} MB with 1 thread, {eight['peak'] / 1e6:,.0f} MB with 8, without pictures")
        line("", again["ends"] == 1, f"{REWINDS} rewinds out of a collapse: {again['ends']} different end{'s' * (again['ends'] != 1)}")
        (used, given_first), (used_last, given_last) = again["first"], again["last"]
        if used and used_last:
            line("", used_last <= used * 1.01, f"in use after the last of them: {used_last / 1e6:,.1f} MB, {used_last / used - 1:+.2%} against after the first")
        else:
            line("Memory", None, f"what is in use after the rewinds: {Engine.no_count or '`heap` said nothing that this script understands'}")
        line("", "report", f"given by the system: {given_first / 1e6:,.0f} MB after the first rewind, {given_last / 1e6:,.0f} MB after the last")
        line("", "report", f"a rewind takes {again['times'][REWINDS // 2] * 1000:.1f} ms, at most {again['times'][-1] * 1000:.1f} ms")

        wild_players(binary, one["saves"], given, line)
    for name, what in (("Pictures", "against the software renderer and the path tracer"), ("Light", "at the moment of the first hole"),
                       ("Package", "size, and source and licence of every asset"), ("Agent", "a fresh agent reinforces the mill in 8 of 10 tries")):
        line(name, None, what)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
