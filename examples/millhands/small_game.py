#!/usr/bin/env python3
"""The smallest game with people of the mill in it, to copy from and to check that people.py works for other buildings: the
plain mill of examples/mill, and fourteen people who wait in the yard until they are called in.

    examples/millhands/small_game.py build/cabal_cli

Calls them in, lets them work, sounds the horn, and says when they were in and out. It ends with an error if they weren't.
Then the same with what else a game can have: racks of its own that tip over, a lever for the horn, and a cellar in which
everything waits at first.
"""

import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from build import Engine, mill  # noqa: E402
from people import LOOSE, NOBODY_NEAR, PLAYER, RACK, RACK_SIZE, THEIRS, Shift, at, pressed, rule, thing, topic  # noqa: E402

PLACES = dict(
    seed=7, waiting=True, carts=[(-4.3, -6.5)], begin=lambda n, rng: (0, n),
    levers=[-4.4, 4.4], lever_z=7.45, shaft=(3.15, 8.95, 14),
    talks=[(-7.7, 1.2)], sweeps=[[(-8.4, -2.0), (-8.0, -5.5), (-8.6, -8.2)], [(4.0, 3.0), (-2.0, 1.0), (-4.6, 0.8)]],
    foreman={"at": (1.9, -8.6), "ahead": (-0.35, 0.94), "look": (0, -2)}, horns={"hall": (0, 3.8, -4.4)},
    outside=[(-3.8, -16), (3.8, -16)], gates={"south": (("z", "<", -11.5), (-9, -19), (9, -13))},
    danger=12, zone_group=4)
SHIFT = Shift(racks=[(3.9, -3.4), (3.9, -1.2)], **PLACES)

# They work at the first and the last.
RACKS = [(3.9, -3.4), (3.9, -1.9), (3.9, -0.4)]
CELLAR = 30
PUSHES = 400, 1000  # On the top of each rack, in Ns. Each push lays the racks and the people down differently.
# A rack is 2.2 m high. Leaning so far that its top is lower than this, it no longer stands up again.
TIPS = [{"check": "speed", "of": "tag:rack", "op": ">", "value": 0.3}, {"check": "position", "of": "tag:rack top", "axis": "y", "op": "<", "value": 2.19}]
TIPPING = Shift(racks=[RACKS[0], RACKS[2]], racks_stand=True, racks_tip=("tick", TIPS), cellar=CELLAR,
                lever={"at": (-1.9, -8.45), "ahead": (0, -1), "late": (pressed("late"), [])}, horn_on=topic("the horn lever is down"), **PLACES)


class Game:
    """The plain mill with a shift in it."""

    def __init__(self, binary, folder, shift, more=lambda engine: None, rules=()):
        self.shift, self.engine = shift, Engine(binary, "--project", folder)
        engine = self.engine
        for material in mill.MATERIALS:
            engine.call("voxel.set_material", **material)
        shift.prepare(engine.call, folder)
        for building in mill.BUILDINGS:
            engine.volume(**building)
        engine.spawn(thing(PLAYER.removeprefix("name:"), (12, 1, -15), collider={"shape": {"Capsule": {"radius": 0.3, "half_height": 0.55}}},
                           rigid_body={"mass": 80, "fixed_rotation": True}))
        more(engine)
        shift.build(engine)
        engine.call("ai.set_ground", min=at(-19, -1, -19), max=at(19, 3.4, 19))
        for one in rules:
            engine.call("logic.add_rule", rule=one)

    def state(self):
        return self.engine.call("world.get_data", entity_id=self.engine.ids["Shift"])["data"]

    def until(self, what, done, seconds, watch=lambda: None):
        """Plays until it is so, and says how long it took."""
        for tick in range(0, seconds * 60, 10):
            problems = self.engine.call("sim.step", ticks=10)["problems"]
            state = self.state()
            watch()
            if problems:
                sys.exit(f"{what}: {problems[0]}")
            if done(state):
                return print(f"{what} after {(tick + 10) / 60:.0f} s")
        sys.exit(f"{what}: not within {seconds} s. {state}")

    def press(self, name):
        for value in (1, 0):
            self.engine.call("sim.set_input", name=name, value=value)
            self.engine.call("sim.step", ticks=1)

    def called_in(self):
        everybody = len(self.shift.crowd)
        self.press("clear")
        self.until(f"all {everybody} are in", lambda state: state["inside"] == everybody, 40)

    def all_out(self, watch=lambda: None):
        self.until("all are out", lambda state: state["state"] == "empty", 40, watch)

    def doing(self):
        """What everybody's figure does, by name."""
        return {one["name"]: self.engine.call("world.inspect_entity", entity_id=self.engine.ids[one["name"]])["snapshot"]["animator"]["state"] for one in self.shift.crowd}

    def expect(self, checks, ticks):
        return self.engine.call("sim.expect", checks=checks, mode="together", within_ticks=ticks)["ok"]


def plain(binary, folder):
    game = Game(binary, folder, SHIFT)
    game.until("still outside", lambda state: state["inside"] == 0, 2)
    game.called_in()
    game.engine.call("sim.step", ticks=1200)
    print(f"{sum(state != 'ground' for state in game.doing().values())} of them stand at some work, the others walk")
    if not game.expect([{"check": "touching", "of": "name:Danger", "to": "tag:person"}], 2):
        sys.exit("the zone near the walls doesn't notice the people")
    game.press("horn")
    game.all_out()
    if not game.expect(NOBODY_NEAR, 20 * 60):
        sys.exit("the charges stay locked although nobody is near")
    game.engine.call("world.set_component", entity_id=game.engine.ids["Player"], component="transform", value={"position": at(11, 1, -11)})
    game.engine.call("sim.step", ticks=1)
    if game.expect(NOBODY_NEAR, 2 * 60):
        sys.exit("the charges aren't locked although the player is near")
    print("the charges are locked as long as somebody is near")
    game.engine.end()


def tipping(binary, folder, push):
    def racks(engine):
        engine.spawn(thing("Cellar", (0, -CELLAR - 0.5, 0), collider={"shape": {"Box": {"half_extents": at(12, 0.5, 12)}}}))
        for n, (x, z) in enumerate(RACKS, 1):
            engine.volume(name=f"Rack {n}", tag="rack", size=RACK_SIZE, position=at(x - 1.2, -CELLAR, z - 0.25), grounded=False, recipe=RACK)
            engine.call("world.set_component", entity_id=engine.ids[f"Rack {n}"], component="rigid_body", value={"mass": 100, "friction": 0.6})
            engine.call("world.set_component", entity_id=engine.ids[f"Rack {n}"], component="collider", value={"group": LOOSE})
            engine.spawn({"name": f"Rack top {n}", "tag": "rack top", "parent": f"Rack {n}", "position": at(1.2, 2.2, 0.2)})

    game = Game(binary, folder, TIPPING, racks, [
        *(rule(f"lift: {tag}", pressed("lift"), [{"action": "teleport", "to": "self", "at": at(0, CELLAR, 0)}], each=f"tag:{tag}") for tag in ("rack", *THEIRS)),
        rule("the player pulls the lever", pressed("pull"), [{"action": "raise", "topic": "pull the horn lever"}])])
    call, ids = game.engine.call, game.engine.ids

    def heights(tags):
        return [call("world.inspect_entity", entity_id=one["entity_u64"])["world_transform"]["position"]["y"] for tag in tags for one in call("world.query", tag=tag, limit=500)["matches"]]

    call("sim.step", ticks=30)
    if max(heights(THEIRS)) > -CELLAR / 2:
        sys.exit("something of theirs isn't in the cellar")
    game.press("lift")
    call("sim.step", ticks=2)
    if min(heights(THEIRS)) < -0.1:
        sys.exit(f"something of theirs stays in the cellar, at a height of {min(heights(THEIRS))}")
    print("everything waits in the cellar until the game lifts it")
    game.called_in()
    game.press("late")
    game.until("the foreman pulls the lever", lambda state: state["state"] == "horn", 20)
    game.all_out()
    game.called_in()
    call("sim.step", ticks=600)
    for name, x in ("Talker 1a", 3.4), ("Talker 1b", 4.4):  # Right behind the first one.
        call("world.set_transform", entity_id=ids[name], position=at(x, 0.05, RACKS[0][1] + 0.75))
    for n, (x, z) in enumerate(RACKS, 1):
        call("physics.apply_impulse", entity_id=ids[f"Rack {n}"], impulse=at(0, 0, push), at=at(x, 2.1, z - 0.2))
    down = set()
    for _ in range(40):
        call("sim.step", ticks=10)
        down |= {name for name, state in game.doing().items() if state == "down"}
    tops = heights(["rack top"])
    if not down or max(tops) > 1.5:
        sys.exit(f"the racks don't fall among the people: {sorted(down)} went down, the tops are at {tops}")
    print(f"the racks tip over, and {len(down)} people with them")
    game.press("pull")
    if game.state()["state"] != "horn":
        sys.exit("the player pulls the lever, and no horn sounds")
    before, again = game.doing(), []

    def watch():
        now = game.doing()
        again.extend(name for name in now if now[name] == "down" != before[name])
        before.update(now)

    game.all_out(watch)
    if again:
        sys.exit(f"a rack that lies there throws people down once more: {again}")
    if not game.expect(NOBODY_NEAR, 20 * 60):
        sys.exit("somebody stays among the racks")
    game.engine.end()


def main(binary):
    for game, *how in (plain,), *((tipping, push) for push in PUSHES):
        with tempfile.TemporaryDirectory() as folder:  # Where a game has its figures and sounds. Here they are only needed while it runs.
            game(binary, folder, *how)


if __name__ == "__main__":
    main(sys.argv[1])
