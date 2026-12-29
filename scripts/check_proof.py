#!/usr/bin/env python3
"""Measure the time from a rule change to proof, target 4 in docs/research/targets-and-demo.md.

    python3 scripts/check_proof.py build/cabal_cli --runs 5

One fresh CLI process per trial. Timings include launch, loading the game, installing the rule,
checking for its event through tick 600 and shutdown. The fixture is built before timing starts.
"""

import argparse
import json
from pathlib import Path
import statistics
import tempfile
import time

from lib.with_input import run_with_input


def resting_game(folder):
    entities = [{"id": {"index": i, "generation": 0}, "name": {"name": f"Post {i}"},
                 "transform": {"position": {"x": i, "y": 0, "z": 0}}} for i in range(1000)]
    scene = {"format": "cabal.game", "version": 2, "name": "resting",
             "world": {"entities": entities, "slot_generations": [0] * len(entities)}}
    (folder / "resting.game.json").write_text(json.dumps(scene))


def measure(binaries, folder, name, runs, budget):
    topic = "proof complete"
    rule = {"id": "proof", "on": {"event": "tick"}, "when": [{"check": "tick", "value": 600}],
            "actions": [{"action": "raise", "topic": topic}]}
    calls = [("project.load_game", {"path": f"{name}.game.json"}),
             ("logic.add_rule", {"rule": rule}),
             ("sim.expect", {"checks": [{"check": "event", "topic": topic}], "within_ticks": 600})]
    lines = "".join(json.dumps({"jsonrpc": "2.0", "id": i, "method": m, "params": p}) + "\n"
                    for i, (m, p) in enumerate(calls))
    samples = {binary: [] for binary in binaries}
    hashes = set()
    for i in range(runs):
        for binary in (binaries if i % 2 == 0 else reversed(binaries)):
            start = time.perf_counter()
            done = run_with_input([binary, "serve", "--project", folder, "--threads", "1"], lines,
                                  text=True, timeout=60, check=True)
            samples[binary].append(time.perf_counter() - start)
            answers = [json.loads(line) for line in done.stdout.splitlines()]
            if len(answers) != len(calls) or any("error" in a for a in answers):
                raise SystemExit(f"{name} failed\n{done.stdout[-1000:]}\n{done.stderr[-500:]}")
            result = answers[-1]["result"]
            if not result["ok"] or result["ticks_run"] != 600 or result["problems"]:
                raise SystemExit(f"{name} did not prove the rule at tick 600\n{result}")
            hashes.add(result["world_hash"])
    if len(hashes) != 1:
        raise SystemExit(f"{name} ended with different hashes across runs or binaries")
    print(f"{name} ended at tick 600 with hash {hashes.pop()}")
    for binary, times in samples.items():
        print(f"  {binary} took {statistics.median(times):.3f} s median, {max(times):.3f} s worst "
              f"over {runs} runs, {sum(t <= budget for t in times)} within {budget} s")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--compare", type=Path, help="alternate with a previous build and check the hashes agree")
    args = parser.parse_args()
    binaries = [args.binary]
    if args.compare:
        if args.binary.resolve() == args.compare.resolve():
            parser.error("--compare must name another build")
        binaries.append(args.compare)
    if args.runs < 1:
        parser.error("--runs must be positive")
    measure(binaries, Path(__file__).resolve().parents[1] / "examples/load_bearing", "load_bearing", args.runs, 3)
    with tempfile.TemporaryDirectory() as folder:
        resting_game(Path(folder))
        measure(binaries, Path(folder), "resting", args.runs, 1)


if __name__ == "__main__":
    main()
