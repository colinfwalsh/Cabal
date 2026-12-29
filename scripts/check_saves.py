#!/usr/bin/env python3
"""Checks that a game saved in the middle of a collapse, an evacuation or a roll down a hill goes on as if nobody had.

    scripts/check_saves.py build/cabal_cli                          eight moments of each, about 20 seconds
    scripts/check_saves.py build/cabal_cli --side east --ticks 215 255    these moments, counted from the key

The mill of examples/mill falls to the west or to the east. In evacuation.py twelve people leave a house when the horn
sounds, and rubble closes the door that they are walking to. On the hills of check_determinism.py things roll. At each moment the game is saved and loaded into a second engine,
which has one thread where the first one has two. Saved again there, it must give the same file, and both must have the
same hash at once and after 1, 31 and 181 more ticks. A state that the file leaves out shows only in those ticks.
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
           "horn": (5, 60, 131, 150, 180, 260, 420, 700), "hills": (40, 90, 160, 300, 500, 800)}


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


def trouble(binary, game, side, tick):
    """What went wrong at this moment, or None."""
    try:
        with Engine(binary, 2) as first, Engine(binary, 1) as second:
            if side in ("horn", "hills"):
                for method, params in evacuation.calls() if side == "horn" else check_determinism.on_hills():
                    first.call(method, **params)
            else:
                first.call("scene.load", scene=game)
            first.call("sim.step", ticks=30)
            if side != "hills":
                first.call("sim.set_input", name=side, value=1)
            if side == "horn" and tick > evacuation.BLAST_AFTER:
                first.call("sim.step", ticks=evacuation.BLAST_AFTER)
                first.call("sim.set_input", name="blast", value=1)
                first.call("sim.step", ticks=tick - evacuation.BLAST_AFTER)
            else:
                first.call("sim.step", ticks=tick)
            scene = saved(first)
            second.call("scene.load", scene=scene)
            if json.dumps(saved(second)) != json.dumps(scene):
                return "saved again after loading, the file is another one"
            after = 0
            for ticks in (0, 1, 30, 150):
                if ticks:
                    first.call("sim.step", ticks=ticks)
                    second.call("sim.step", ticks=ticks)
                    after += ticks
                if first.call("world.snapshot_hash") != second.call("world.snapshot_hash"):
                    return f"{after} ticks after loading, the hash is another one"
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
    moments = [(side, tick) for side in ([given.side] if given.side else ["west", "east", "horn", "hills"]) for tick in given.ticks or MOMENTS[side]]
    with concurrent.futures.ThreadPoolExecutor(given.workers) as pool:
        found = list(pool.map(lambda moment: trouble(os.path.abspath(given.binary), game, *moment), moments))
    for (side, tick), what in zip(moments, found):
        if what:
            print(f"{side}, tick {tick}: {what}")
    bad = sum(what is not None for what in found)
    print(f"{len(moments) - bad} of {len(moments)} saves in the middle of a collapse, an evacuation or a roll down a hill go on the same")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
