#!/usr/bin/env python3
"""Compare uninterrupted play with a save restored in a second engine.

    scripts/check_saves.py build/cabal_cli                          all scenes
    scripts/check_saves.py build/cabal_cli --side east --ticks 215 255    these moments, counted from the key

The mill falls west or east, people evacuate a house, objects roll on hills and crates settle on a plain
box floor. Each save from a two-thread engine must load and save identically on one thread. Compare
world and physics hashes immediately and after 1, 31 and 181 more ticks.
"""
import argparse
import concurrent.futures
import json
import os
import subprocess
import sys

import check_determinism
import evacuation

MILL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "mill", "mill.game.json")
MOMENTS = {"west": (150, 215, 240, 270, 330, 420, 510, 640), "east": (160, 215, 255, 300, 350, 400, 520, 700),
           "horn": (5, 60, 131, 150, 180, 260, 420, 700), "hills": (40, 90, 160, 300, 500, 800),
           "stacks": (6, 180)}


class Engine:
    def __init__(self, binary, threads):
        self.process = subprocess.Popen([binary, "serve", "--threads", str(threads), "--project", evacuation.WALKER],
                                        text=True, encoding="utf-8", stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.process.stdin.close()
        self.process.wait(10)

    def call(self, method, **params):
        self.process.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n")
        self.process.stdin.flush()
        line = self.process.stdout.readline()
        if not line:
            raise RuntimeError(f"the engine ended in {method}")
        answer = json.loads(line)
        if "error" in answer:
            raise RuntimeError(f"{method}: {answer['error']['message'][:400]}")
        return answer["result"]


def saved(engine):
    return engine.call("scene.save", voxels=True)["scene"]


def stacks():
    """Save both moving and sleeping contacts in a scene without voxel or ground data."""
    at = check_determinism.at
    floor = {"shape": {"Box": {"half_extents": at(12, 0.5, 12)}}}
    yield check_determinism.spawn("Floor", at(0, -0.5, 0), components={"collider": floor})
    box = {"shape": {"Box": {"half_extents": at(0.5, 0.5, 0.5)}}}
    for x in range(-4, 4):
        for z in range(-4, 4):
            for level in range(3):
                yield check_determinism.spawn("Crate", at(x * 2, level + 1.8, z * 2),
                                              components={"collider": box, "rigid_body": {"mass": 2}})


def trouble(binary, game, side, tick):
    """What went wrong at this moment, or None."""
    try:
        with Engine(binary, 2) as first, Engine(binary, 1) as second:
            setups = {"horn": evacuation.calls, "hills": check_determinism.on_hills, "stacks": stacks}
            if side in setups:
                for method, params in setups[side]():
                    first.call(method, **params)
            else:
                first.call("scene.load", scene=game)
            first.call("sim.step", ticks=30)
            if side not in ("hills", "stacks"):
                first.call("sim.set_input", name=side, value=1)
            if side == "horn" and tick > evacuation.BLAST_AFTER:
                first.call("sim.step", ticks=evacuation.BLAST_AFTER)
                first.call("sim.set_input", name="blast", value=1)
                first.call("sim.step", ticks=tick - evacuation.BLAST_AFTER)
            else:
                first.call("sim.step", ticks=tick)
            scene = saved(first)
            if side == "stacks" and len(scene.get("physics", "")) > 65536:
                preview = first.call("scene.save")["scene"]
                if "physics" in preview or preview.get("voxel_bytes_left_out") != len(scene["physics"]):
                    return "the preview should report the omitted solver state"
            second.call("scene.load", scene=scene)
            if json.dumps(saved(second)) != json.dumps(scene):
                return "saved again after loading, the file is another one"
            after = 0
            for ticks in (0, 1, 30, 150):
                if ticks:
                    first.call("sim.step", ticks=ticks)
                    second.call("sim.step", ticks=ticks)
                    after += ticks
                live, restored = first.call("engine.status"), second.call("engine.status")
                for key in ("tick", "world_hash", "physics_hash"):
                    if live[key] != restored[key]:
                        return f"{after} ticks after loading, {key} differs"
    except RuntimeError as error:
        return str(error)
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("binary")
    parser.add_argument("--side", choices=sorted(MOMENTS), help="only this one")
    parser.add_argument("--ticks", type=int, nargs="+", help="moments, in ticks after the key")
    parser.add_argument("--workers", type=int, default=2, help="how many moments at once")
    given = parser.parse_args()
    with open(MILL, encoding="utf-8") as file:
        game = json.load(file)
    moments = [(side, tick) for side in ([given.side] if given.side else MOMENTS) for tick in given.ticks or MOMENTS[side]]
    with concurrent.futures.ThreadPoolExecutor(given.workers) as pool:
        found = list(pool.map(lambda moment: trouble(os.path.abspath(given.binary), game, *moment), moments))
    for (side, tick), what in zip(moments, found):
        if what:
            print(f"{side}, tick {tick}: {what}")
    bad = sum(what is not None for what in found)
    print(f"{len(moments) - bad} of {len(moments)} saves matched both hashes after loading and continuing")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
