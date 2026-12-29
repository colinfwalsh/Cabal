#!/usr/bin/env python3
"""Does the program save the mill, whatever somebody blows up? Random charges with fixed seeds go off, and `agent.py`
looks for steel while the game goes on. Its steel goes in, the charges go off again in the game, and at the end the
building has to stand and be the same as in the test world, down to the last voxel.

    examples/load_bearing/check_rescue.py build/cabal_cli                 # 3 choices
    examples/load_bearing/check_rescue.py build/cabal_cli --seeds 0:60 --json build/rescue.json
"""

import argparse
import json
import os
import random
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True

import agent  # noqa: E402

LIMIT = 30  # Seconds that an answer may take.


def choice(seed, places):
    """1 to 16 charges in a random order, with 1 to 120 ticks from one to the next."""
    chance = random.Random(seed)
    order, after, out = chance.sample(places, chance.randint(1, len(places))), 0, {}
    for place in order:
        out[place] = after
        after += chance.randint(1, 120)
    return out


class Played:
    """A game that goes on by itself, 60 ticks a second, while others call its engine."""

    def __init__(self, binary, game):
        self.world, self.lock, self.name = agent.World(binary, HERE), threading.RLock(), "Rescuer"
        # World gives way to others. A game doesn't, but here nobody plays it.
        with open(game) as file:
            self.call("scene.load", scene=json.load(file))

    def call(self, method, **params):
        with self.lock:
            return self.world.call(method, **params)

    def step(self, ticks=1):
        return self.call("sim.step", ticks=ticks).get("problems", [])

    def data(self, name):
        return agent.data_of(self.call, agent.find(self.call, f"name:{name}")[0]["entity_u64"])

    def press(self, name):
        self.call("sim.set_input", name=name, value=1)
        problems = self.step()
        self.call("sim.set_input", name=name, value=0)
        return problems

    def until(self, reached, most, otherwise):
        """Goes on until it is reached. Returns the problems."""
        problems = []
        for _ in range(0, most, 10):
            if reached():
                return problems
            problems += self.step(10)
        raise SystemExit(f"{otherwise}, after {most} ticks: {self.data('Story')}")

    def to_the_mill(self):
        """Lets the mill get built, and keeps the game as it is then."""
        self.call("ui.press", of="name:Start")
        self.until(lambda: self.data("Story")["state"] == "enter", 3000, "the mill was never finished")
        self.built = self.call("scene.save", name="built", voxels=True, quick=True)["scene"]

    def ruin(self, charges):
        """As if these charges had brought down the mill: the story goes on from there."""
        self.call("scene.load", scene=self.built)
        story = agent.find(self.call, "name:Story")[0]["entity_u64"]
        self.call("world.set_data", entity_id=story, key="state", value="ruin")
        for one in agent.find(self.call, "tag:charge"):
            place = one["name"].split()[-1]
            for key, value in (("kept", place in charges), ("after", charges.get(place, 0))):
                self.call("world.set_data", entity_id=one["entity_u64"], key=key, value=value)
        self.step()


def rescue(played, binary, charges, worlds=None, say=lambda *_: None, meanwhile=lambda ticks: None, load=True):
    """One question from G to the end. Returns what the program reported and what became of the building.
    `meanwhile` is called after every tick in which the program is still looking."""
    if load:
        played.ruin(charges)
    problems = played.press("help")
    rescuer = agent.Rescuer(played, binary, HERE, worlds, say)
    rescuer.wanted = agent.find(played.call, "tag:help wanted")[0]["entity_u64"]
    failed = []

    def work():
        try:
            rescuer.help(rescuer.asked())
        except Exception as error:  # Whatever it is, the check has to say it.
            failed.append(repr(error))

    helper = threading.Thread(target=work)
    helper.start()
    began, ticks = time.monotonic(), 0
    while (stage := played.data("Help")["stage"]) == "asking":
        late = began + ticks / 60 - time.monotonic()
        if late > 0:
            time.sleep(late)
        problems += played.step()
        ticks += 1
        meanwhile(ticks)
    ended = lambda: played.data("Help")["stage"] in ("over", "gave up", "")
    problems += played.until(lambda: ended() or played.data("Help")["stage"] == "ready", 1000, "the steel never went in")
    if not ended():
        problems += played.press("back")
        problems += played.until(ended, agent.LONGEST, "the charges never came to an end")
    stage = played.data("Help")["stage"]
    helper.join(20)
    end = played.data("Help")
    return rescuer.report, {"stage": stage, "result": end["result"], "says": end["says"], "proof": end["proof"], "problems": problems, "failed": failed}


def fixed_frame(played):
    """Tons of steel in the frame that goes in without a program."""
    mill = agent.find(played.call, "name:Mill")[0]["entity_u64"]
    about = lambda: agent.weigh(played.call("voxel.describe", entity_id=mill), "steel")
    before = about()
    played.call("voxel.edit", entity_id=mill, recipe=agent.data_of(played.call, mill)["steel"])
    return about() - before


def trouble(played, binary, worlds, only=None):
    """Disturbs the program in every way that a game can. Prints a line for each, and returns what went wrong."""
    mill = agent.find(played.call, "name:Mill")[0]["entity_u64"]
    building = lambda: played.call("voxel.describe", entity_id=mill, hash=True)["hash"]
    charges, bad = choice(3, sorted(one["name"].split()[-1] for one in agent.find(played.call, "tag:charge"))), []

    def ask(**more):
        return rescue(played, binary, charges, worlds, **more)[1]

    def chip(at):
        """Somebody takes a hand's breadth of brick away, a little higher each time."""
        old = building()
        played.call("voxel.edit", entity_id=mill, recipe={"steps": [{"do": "carve", "box": {"min": {"x": 0, "y": 3 + at / 10, "z": 0}, "max": {"x": 0.2, "y": 3.1 + at / 10, "z": 20}}}]})
        assert building() != old, "there is no wall to take anything from"
        return building()

    def once():
        """The building changes once: it begins again."""
        end = ask(meanwhile=lambda ticks: ticks == 60 and chip(0))
        return end["result"] == "holds" and "Exactly" in end["proof"], end

    def always():
        """The building keeps changing: it gives up."""
        left = []
        end = ask(meanwhile=lambda ticks: ticks % 60 == 0 and left.append(chip(len(left) % 20)))
        return end["stage"] == "gave up" and "changed while" in end["says"] and building() == left[-1], end

    def lease():
        """Somebody else is working on the building: it gives up."""
        scope = {"EntitySubtree": {"root_id": mill}}

        def claim(ticks):
            if ticks == 1:
                played.call("loom.register_agent", agent="Somebody")
                played.call("loom.claim_lease", agent="Somebody", scope=scope, ttl_ticks=10000)
        end = ask(meanwhile=claim)
        played.call("loom.release_lease", agent="Somebody", scope=scope)  # Loading the next game doesn't end it.
        return end["stage"] == "gave up" and "Somebody else" in end["says"] and building() == before, end

    def nothing():
        """Nothing is good enough: it says so and changes nothing."""
        usual, agent.RESERVE = agent.RESERVE, 1000
        end = ask()
        agent.RESERVE = usual
        return end["stage"] == "gave up" and "won't build" in end["says"] and building() == before, end

    def undo():
        """A transaction round all of it: undoing it takes everything away."""
        world = lambda: played.call("world.snapshot_hash")
        start = world()
        played.call("tx.begin", label="before the program")
        end = ask(load=False)
        changed = building() != before
        played.call("tx.rollback")
        return changed and world() == start and building() == before, end

    def reuse():
        """A worker returns to the original copy after adding a probe and putting in steel."""
        world = agent.World(binary, HERE)
        try:
            world.reset(played.built)
            start = world.call("world.snapshot_hash")
            steel = agent.data_of(world.call, mill)["steel"]
            world.call("voxel.edit", entity_id=mill, recipe=steel)
            world.call("world.spawn", name="Probe")
            world.call("sim.step", ticks=2)
            changed = world.call("world.snapshot_hash") != start
            world.reset(played.built)
            restored = world.call("world.snapshot_hash") == start
            return changed and restored, {"failed": [], "says": f"changed {changed}, restored {restored}"}
        finally:
            world.end()

    for case in (once, always, lease, nothing, undo, reuse):
        if only in (None, case.__name__):
            played.ruin(charges)
            before = building()
            is_right, end = case()
            is_right = is_right and not end["failed"]
            print(f"{'ok  ' if is_right else 'BAD '} {case.__doc__} {end['says'] if is_right else json.dumps(end)}", flush=True)
            bad += [] if is_right else [case.__name__]
    return bad


def check_timing(played, binary, places):
    """Play a chosen reinforcement against the same attack with different waits for the answer."""
    bad = 0
    for seed, first, chosen, early in (
        (28, "Columns, blown posts", "Thinner", 403),
        (33, "Thin, + most loaded", "Without the lesser half", 451),
    ):
        charges = choice(seed, places)
        played.ruin(charges)
        problems = played.press("help")
        assert not problems, problems
        wanted = agent.find(played.call, "tag:help wanted")[0]["entity_u64"]
        how = agent.data_of(played.call, wanted)["how"]
        scene = played.call("scene.save", name="rescue", voxels=True, moments=False, quick=True)["scene"]
        world = agent.World(binary, HERE)
        try:
            world.reset(scene)
            plan = agent.Plan(world.call, how)
            initial = next(i for i in agent.first_round(plan) if i.name == first)
            idea = next(i for i in agent.next_round(plan, agent.Result(initial)) if i.name == chosen)
            # Inspect the result before the cutaway for the picture changes it.
            trial = agent.try_out(world, scene, how, plan, idea, lambda: True, picture=None)
            count = world.call("voxel.describe", entity_id=plan.building)["voxels"]
            assert trial.good() and trial.recipe
        finally:
            world.end()
        print(f"Seed {seed}, {chosen}, trial {trial.hash}, {count} voxels", flush=True)
        # One tick later used to change the damage. Cross two load boundaries,
        # then let the player wait a full period after the steel goes in.
        for ticks, pause in ((1, 0), (early, 0), (early + 1, 0), (early + 8, 0), (early + 9, 0), (early, 8)):
            played.ruin(charges)
            problems = played.press("help")
            played.call("world.set_data", entity_id=wanted, key="who", value=played.name)
            problems += played.step(ticks)
            assert played.data("Help")["stage"] == "asking"
            played.call("world.set_data", entity_id=plan.building, key=how["recipe_key"], value=trial.recipe)
            played.call("world.set_data", entity_id=wanted, key="answer", value="build")
            problems += played.until(lambda: played.data("Help")["stage"] == "ready", 1000, "steel never finished")
            if pause:
                problems += played.step(pause)
            problems += played.press(how["attack_input"])
            problems += played.until(lambda: played.data("Help")["stage"] == "over", agent.LONGEST, "attack never finished")
            mill = played.call("voxel.describe", entity_id=plan.building, hash=True)
            ok = not problems and played.data("Help")["result"] == "holds" and mill["hash"] == trial.hash and mill["voxels"] == count
            bad += not ok
            print(f"{'ok' if ok else 'BAD'} answer +{ticks}, ready +{pause}, {mill['hash']}, {mill['voxels']} voxels", *problems, flush=True)
    return bad


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("binary")
    parser.add_argument("--game", default=os.path.join(HERE, "load_bearing.game.json"))
    parser.add_argument("--seeds", default="0:3", help="FROM:TO")
    parser.add_argument("--worlds", type=int)
    parser.add_argument("--timing", action="store_true", help="compare the trial with answers delivered at different ticks")
    parser.add_argument("--trouble", choices=["all", "once", "always", "lease", "nothing", "undo", "reuse"], help="disturbs the program instead, in all of these ways or in one")
    parser.add_argument("--json", help="writes every result into this file")
    given = parser.parse_args()
    binary = os.path.abspath(given.binary)
    played = Played(binary, given.game)
    played.to_the_mill()
    if given.trouble:
        bad = trouble(played, binary, given.worlds, None if given.trouble == "all" else given.trouble)
        played.world.end()
        sys.exit(1 if bad else 0)
    places = sorted(one["name"].split()[-1] for one in agent.find(played.call, "tag:charge"))
    if given.timing:
        try:
            sys.exit(1 if check_timing(played, binary, places) else 0)
        finally:
            played.world.end()
    out, bad = [], 0
    for seed in range(*map(int, given.seeds.split(":"))):
        charges = choice(seed, places)
        load = os.getloadavg()[0]
        report, end = rescue(played, binary, charges, given.worlds)
        results, rounds = report.get("results", []), report.get("rounds", [])
        best = agent.lightest(results)
        seconds = report.get("seconds")
        good = end["stage"] == "over" and end["result"] == "holds" and report.get("same") and seconds is not None and seconds <= LIMIT and not end["problems"] and not end["failed"]
        bad += not good
        first = agent.lightest(results[:16]) if len(rounds) < 2 else rounds[0]["best"]
        out.append({"seed": seed, "charges": charges, "good": bool(good), "seconds": seconds, "worlds": report.get("worlds"), "load": os.getloadavg()[0],
                    "load_start": load, "same": report.get("same"), "looked": report.get("looked"), "round_seconds": [r["seconds"] for r in rounds],
                    "tons": best and best.tons, "reserve": best and best.reserve, "idea": best and best.idea.name, "first": first if isinstance(first, str) else first and first.idea.name,
                    "first_tons": rounds and rounds[0]["tons"], "stands_without": any(one.good() and one.idea.shape is None for one in results),
                    "tries": [{"idea": one.idea.name, "holds": one.holds, "tons": one.tons, "reserve": one.reserve, "error": one.error,
                               "hash": one.hash, "seconds": one.seconds, "ticks": one.ticks} for one in results], **end})
        answer = "no answer" if seconds is None else f"{seconds:5.1f} s, " + (f"{best.line()}, {best.idea.name}" if best else "nothing holds")
        print(f"{seed:3} {len(charges):2} charges: {'ok  ' if good else 'BAD '} {answer}"
              f"{'' if good else ' ' + json.dumps(end)}", flush=True)
        if given.json:
            with open(given.json, "w") as file:
                json.dump(out, file, indent=1)
    played.call("scene.load", scene=played.built)
    fixed = fixed_frame(played)
    times = [one["seconds"] for one in out if one["seconds"] is not None]
    tons = [one["tons"] for one in out if one["tons"] is not None]
    first_won = sum(one["idea"] is not None and one["first"] == one["idea"] for one in out)
    print(f"{len(out) - bad} of {len(out)} hold and match within {LIMIT} s, {sum(t > LIMIT for t in times)} late, {len(out) - len(times)} missing")
    if times:
        print(f"Longest answer {max(times):.1f} s")
    if tons:
        print(f"{sum(tons) / len(tons):.1f} t of steel on average, the fixed frame has {fixed:.1f} t. Round one won in {first_won} of {len(tons)} choices")
    played.world.end()
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
