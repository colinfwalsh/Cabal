#!/usr/bin/env python3
"""Run a real rescue and save a self-contained, playable comparison of the designs.

    python3 examples/load_bearing/challenge.py
    python3 examples/load_bearing/challenge.py --seed 33 --out build/second.html
"""
import argparse
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
import agent
import check_rescue
from rescue import TRIES

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def verified(report, end):
    """A prediction is usable only after the game has played it back."""
    results = report.get("results", [])
    best = agent.lightest(results)
    if (end["stage"] != "over" or end["result"] != "holds" or not report.get("same")
            or end["failed"] or end["problems"] or not best or not best.hash):
        raise ValueError(f"the game did not confirm the predicted rescue. Details: {end}")
    if len(results) < TRIES or any(r.error or not r.picture or not r.hash for r in results):
        raise ValueError("incomplete trials. Run again when the computer is less busy")
    return results, results.index(best)


def post_map(played, plan):
    """Match the agent's local coordinates to the labels on the player's board."""
    names = {}
    for charge in agent.find(played.call, "tag:charge"):
        key = tuple(round(charge["position"][axis] - plan.low[axis], 3) for axis in "xz")
        names[key] = charge["name"].split()[-1]
    if set(names) != {(post.x, post.z) for post in plan.posts}:
        raise ValueError("the charge board no longer lines up with the mill posts")
    return names


def previews(played, charges, results):
    """Render proposals after the timed search, in a throwaway copy of the standing mill."""
    played.ruin(charges)
    problems = played.press("help")
    if problems:
        raise ValueError(f"could not prepare the standing mill. Details: {problems}")
    how = played.data("Help")["how"]
    call = played.call
    plan = agent.Plan(call, how)
    names = post_map(played, plan)
    loads = {names[p.x, p.z]: round(p.load) for p in plan.posts}
    images = []
    for result in results:
        call("tx.begin")
        try:
            if result.recipe:
                call("voxel.edit", entity_id=plan.building, recipe=result.recipe)
            images.append(agent.draw(call, plan, 768, 432))
        finally:
            call("tx.rollback")
    return images, names, loads


def capture(binary, seed, worlds):
    played = check_rescue.Played(str(binary), HERE / "load_bearing.game.json")
    try:
        played.to_the_mill()
        places = sorted(one["name"].split()[-1] for one in agent.find(played.call, "tag:charge"))
        charges = check_rescue.choice(seed, places)
        print("Testing steel for", ", ".join(charges), flush=True)
        report, end = check_rescue.rescue(played, str(binary), charges, worlds)
        results, winner = verified(report, end)
        print(f"Confirmed {results[winner].idea.name} in the game. Drawing {len(results)} cutaways.", flush=True)
        initial = agent.lightest(results[:TRIES])
        designs = []
        images, names, loads = previews(played, charges, results)
        for i, (r, before) in enumerate(zip(results, images)):
            base = initial.idea.name if i >= TRIES and initial else None
            designs.append(dict(name=r.idea.name, tons=round(r.tons, 3), reserve=r.reserve if r.holds else None,
                                posts=[names[p.x, p.z] for p in r.idea.posts],
                                holds=r.holds, eligible=r.good(), base=base, before=before, after=r.picture, hash=r.hash))
        return dict(seed=seed, charges=charges, loads=loads, minimum=agent.RESERVE, winner=winner, designs=designs)
    finally:
        played.world.end()


def page(data):
    template = (HERE / "challenge.html").read_text(encoding="utf-8")
    payload = json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
    return template.replace("<!--TRIALS-->", payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cabal", type=Path, default=ROOT / "cabal")
    parser.add_argument("--seed", type=int, default=28)
    parser.add_argument("--worlds", type=int, choices=range(1, 17))
    parser.add_argument("--out", type=Path, default=ROOT / "build/rescue.html")
    args = parser.parse_args()
    if not args.cabal.is_file():
        parser.error("run ./install.sh first or use --cabal PATH to point at the CLI")
    if args.out.suffix.lower() != ".html" or args.out.resolve() == HERE / "challenge.html":
        parser.error("--out must name a separate .html file")
    try:
        html = page(capture(args.cabal.resolve(), args.seed, args.worlds))
    except (ValueError, OSError, agent.Refused) as error:
        sys.exit(f"Could not create the challenge. {error}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html, encoding="utf-8")
    print(f"Open {args.out.resolve().as_uri()}")


if __name__ == "__main__":
    main()
