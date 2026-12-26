#!/usr/bin/env python3
"""The smallest game with people of the mill in it, to copy from and to check that people.py works for other buildings: the
plain mill of examples/mill, and fourteen people who wait in the yard until they are called in.

    examples/millhands/small_game.py build/cabal_cli

Calls them in, lets them work, sounds the horn, and says when they were in and out. It ends with an error if they weren't.
"""

import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from build import Engine, mill  # noqa: E402
from people import NOBODY_NEAR, PLAYER, Shift, at, thing  # noqa: E402

SHIFT = Shift(
    seed=7, waiting=True,
    carts=[(-4.3, -6.5)], racks=[(3.9, -3.4), (3.9, -1.2)], begin=lambda n, rng: (0, n),
    levers=[-4.4, 4.4], lever_z=7.45, shaft=(3.15, 8.95, 14),
    talks=[(-7.7, 1.2)], sweeps=[[(-8.4, -2.0), (-8.0, -5.5), (-8.6, -8.2)], [(4.0, 3.0), (-2.0, 1.0), (-4.6, 0.8)]],
    foreman={"at": (1.9, -8.6), "ahead": (-0.35, 0.94), "look": (0, -2)}, horns={"hall": (0, 3.8, -4.4)},
    outside=[(-3.8, -16), (3.8, -16)], gates={"south": (("z", "<", -11.5), (-9, -19), (9, -13))},
    danger=12, zone_group=4,
)


def main(binary):
    with tempfile.TemporaryDirectory() as folder:  # Where a game has its figures and sounds. Here they are only needed while it runs.
        engine = Engine(binary, "--project", folder)
        for material in mill.MATERIALS:
            engine.call("voxel.set_material", **material)
        SHIFT.prepare(engine.call, folder)
        for building in mill.BUILDINGS:
            engine.volume(**building)
        engine.spawn(thing(PLAYER.removeprefix("name:"), (12, 1, -15), collider={"shape": {"Capsule": {"radius": 0.3, "half_height": 0.55}}},
                           rigid_body={"mass": 80, "fixed_rotation": True}))
        SHIFT.build(engine)
        engine.call("ai.set_ground", min=at(-19, -1, -19), max=at(19, 3.4, 19))

        def until(what, done, seconds):
            """Plays until it is so, and says how long it took."""
            for tick in range(0, seconds * 60, 10):
                problems = engine.call("sim.step", ticks=10)["problems"]
                state = engine.call("world.get_data", entity_id=engine.ids["Shift"])["data"]
                if problems:
                    sys.exit(f"{what}: {problems[0]}")
                if done(state):
                    return print(f"{what} after {(tick + 10) / 60:.0f} s")
            sys.exit(f"{what}: not within {seconds} s. {state}")

        def press(name):
            for value in (1, 0):
                engine.call("sim.set_input", name=name, value=value)
                engine.call("sim.step", ticks=1)

        everybody = len(SHIFT.crowd)
        until("still outside", lambda state: state["inside"] == 0, 2)
        press("clear")
        until(f"all {everybody} are in", lambda state: state["inside"] == everybody, 40)
        engine.call("sim.step", ticks=1200)
        busy = sum(engine.call("world.inspect_entity", entity_id=engine.ids[one["name"]])["snapshot"]["animator"]["state"] != "ground" for one in SHIFT.crowd)
        print(f"{busy} of them stand at some work, the others walk")
        if not engine.call("sim.expect", checks=[{"check": "touching", "of": "name:Danger", "to": "tag:person"}], within_ticks=2)["ok"]:
            sys.exit("the zone near the walls doesn't notice the people")
        press("horn")
        until("all are out", lambda state: state["state"] == "empty", 40)

        def opens(seconds):
            """Whether the lock of the charges opens in that time."""
            return engine.call("sim.expect", checks=NOBODY_NEAR, mode="together", within_ticks=seconds * 60)["ok"]

        if not opens(20):
            sys.exit("the charges stay locked although nobody is near")
        engine.call("world.set_component", entity_id=engine.ids["Player"], component="transform", value={"position": at(11, 1, -11)})
        engine.call("sim.step", ticks=1)
        if opens(2):
            sys.exit("the charges aren't locked although the player is near")
        print("the charges are locked as long as somebody is near")
        engine.end()


if __name__ == "__main__":
    main(sys.argv[1])
