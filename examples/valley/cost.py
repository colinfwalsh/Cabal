#!/usr/bin/env python3
"""Compare processor time over the same flight, once over terrain and once with just an invisible plane."""
import json
import shutil
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

from build import GAME, HERE, v


def compare(binary, root):
    for folder in ("models", "textures"):
        shutil.copytree(HERE / folder, root / folder)
    shutil.copyfile(HERE / "cabal.project.json", root / "cabal.project.json")
    game = json.loads((HERE / GAME).read_text())
    (root / GAME).write_text(json.dumps(game))
    # Leave the walker standing where the camera will land. Retain all the scenery,
    # materials, particle emitters and animation. Stop before the first walking tick.
    del game["ground"]
    entities = {e["name"]["name"]: e for e in game["world"]["entities"]}
    level = entities["Walker"]["transform"]["position"]["y"] - .04
    entities["Ground"]["collider"]["shape"] = dict(Plane=dict(normal=v(0, 1, 0), offset=level))
    plane = "plane.game.json"
    (root / plane).write_text(json.dumps(game))
    runs = []
    for index, name in enumerate((plane, GAME, GAME, plane, plane, GAME, GAME, plane)):
        path = f"run{index}.json"
        subprocess.run([binary, "play", name, "--project", root, "--no-gpu", "--no-sound",
                        "--bench", path, "--threads", "8", "--width", "1920", "--height", "1080",
                        "--ticks", "1199"], stdout=subprocess.DEVNULL, check=True)
        run = json.loads((root / path).read_text())
        assert run["device"] == "none" and run["ticks"] == 1199
        runs.append(run)
    for name in (plane, GAME):
        assert len({run["end_hash"] for run in runs if run["file"] == name}) == 1
    result = {}
    for key in ("simulation", "preparing", "sending", "processor"):
        medians = [statistics.median(r["parts"][key]["median"] for r in runs if r["file"] == name)
                   for name in (plane, GAME)]
        result[key] = dict(plane=medians[0], valley=medians[1], extra=medians[1]-medians[0])
    return dict(median_ms=result, runs=runs)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        print(json.dumps(compare(sys.argv[1], Path(folder)), indent=2))
