#!/usr/bin/env python3
"""Makes a building survive an attack, with nothing but the advice of `voxel.check`.

    examples/mill/reinforce.py build/cabal_cli examples/mill/mill.game.json --building Mill --input west \\
        --ticks 200 --save examples/mill/mill_reinforced.game.json

It knows neither the building nor the attack: only a name, an input that sets the attack off, and after how many
ticks the damage is done. In each round it tries one step of the advice. It opens a transaction, takes the step,
lets the attack happen while nothing gives way, and asks `voxel.check` what the damaged building would do. Then it
rolls all of that back. A step that helped is done again for good, on the undamaged building.
"""

import argparse
import json
import subprocess
import sys


class Engine:
    def __init__(self, binary):
        self.process = subprocess.Popen([binary, "serve"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def call(self, method, **params):
        self.process.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n")
        self.process.stdin.flush()
        answer = json.loads(self.process.stdout.readline())
        if "error" in answer:
            sys.exit(f"{method}: {answer['error']['message']}")
        return answer["result"]


def badness(found):
    """Smaller is better: first nothing may hang in the air, then no joint may carry too much."""
    return found["loose_parts_total"], found["joints_over"], found["peak_percent"]


def advice(found):
    return [part["help"]["step"] for part in found["loose_parts"]] + [joint["help"]["step"] for joint in found["joints"]]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("game")
    parser.add_argument("--building", required=True, help="name of the entity")
    parser.add_argument("--input", required=True, help="name of the input that starts the attack")
    parser.add_argument("--ticks", type=int, required=True, help="when the attack is over")
    parser.add_argument("--rounds", type=int, default=30)
    parser.add_argument("--save", help="where to write the game with the reinforced building")
    options = parser.parse_args()

    engine = Engine(options.binary)
    call = engine.call
    with open(options.game) as file:
        call("scene.load", scene=json.load(file))
    building = call("world.query", name=options.building)["matches"][0]["entity_u64"]

    def edit(step):
        return call("voxel.edit", entity_id=building, recipe={"steps": [step]})

    def attacked(step, collapse):
        """What `voxel.check` finds after the attack, on a building with one more step. Changes nothing."""
        before = call("tx.begin")["world_hash"]
        if step:
            edit(step)
        call("sim.step", ticks=1)  # Rules that run at the start may switch the collapse on.
        call("voxel.set_collapse", on=collapse)
        call("sim.set_input", name=options.input, value=1)
        call("sim.step", ticks=options.ticks)
        while collapse and call("voxel.set_collapse", on=True)["awake"]:
            call("sim.step", ticks=60)
        found = call("voxel.check", entity_id=building)
        if call("tx.rollback")["world_hash"] != before:
            sys.exit("the rollback didn't bring the old state back")
        return found

    found = attacked(None, False)
    kept, refused, rounds = [], [], 0
    print(f"unchanged: loose parts, joints with too much load, highest load in %: {badness(found)}")
    while not found["stands"] and rounds < options.rounds:
        step = next((s for s in advice(found) if s not in refused), None)
        if not step:
            break
        rounds += 1
        tried = attacked(step, False)
        helps = badness(tried) < badness(found)
        print(f"round {rounds}: {step['material']} from {list(step['box']['min'].values())} to "
              f"{list(step['box']['max'].values())}: {badness(tried)}{'' if helps else ', no help'}")
        if helps:
            edit(step)
            kept.append(step)
            found = tried
            refused = []  # What didn't help before may help now.
        else:
            refused.append(step)

    played = attacked(None, True)
    whole = call("voxel.check", entity_id=building)
    print(f"{rounds} rounds, {len(kept)} steps kept, {whole['weight_kg'] / 1000:,.0f} t")
    print(f"undamaged: stands {whole['stands']}, reserve {whole['reserve_percent']} %")
    print(f"after the attack: stands {played['stands']}, reserve {played['reserve_percent']} %, {played['weight_kg'] / 1000:,.0f} t")
    if not (found["stands"] and played["stands"]):
        sys.exit("The advice wasn't enough.")
    if options.save:
        with open(options.save, "w") as file:
            json.dump(call("scene.save", name=options.building + ", reinforced")["scene"], file, indent=1)
            file.write("\n")


if __name__ == "__main__":
    main()
