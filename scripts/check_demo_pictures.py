#!/usr/bin/env python3
"""Checks that a recorded shift of Load-bearing ends the same in `cabal replay` and in `cabal play --replay`.

    scripts/check_demo_pictures.py build/cabal_cli
    scripts/check_demo_pictures.py build/cabal_cli --keep shift.json  # also keeps the recording

It records the whole shift of the play tests, all seven shots with their three ways back, and compares three hashes: the
end of the shift itself, of `cabal replay` and of `cabal play --no-gpu`. The last one prepares a small picture for every
tick: it follows the camera, lists what is seen and paints the materials, so a picture that changed the game would show.
Nothing draws the picture, so this says nothing about the graphics processor or about what the pictures look like.
"""
import argparse
import concurrent.futures
import json
import os
import shutil
import subprocess
import tempfile

from check_demo import Course, DEMO, Engine

GAME, SHIFT, REPORT = "load_bearing.game.json", "shift.json", "pictures.json"
WIDTH, HEIGHT = 320, 180
STRIDE = 600  # Ticks for each call of the recording, at most.


def record(binary, project, course):
    """Plays the shift with a recording and returns the hash at its end."""
    engine = Engine(binary, project=project)
    play = course.play(engine, STRIDE, before=lambda: engine.call("sim.start_recording"))
    answer = None
    for _, answer, _ in play:
        if answer["problems"]:
            raise SystemExit(f"tick {answer['tick']}: {answer['problems']}")
    title = engine.story("title")
    engine.call("project.save_recording", path=SHIFT)
    engine.end()
    if title != "It holds":
        raise SystemExit(f"the reinforced mill did not finish the course: {title}")
    return answer["tick"], answer["world_hash"]


def run(binary, project, *args):
    done = subprocess.run([os.path.abspath(binary), *args, "--project", project], capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"cabal {' '.join(args)}: exit code {done.returncode}\n{done.stdout[-600:]}\n{done.stderr[-600:]}")
    return done.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("binary")
    parser.add_argument("--keep", metavar="FILE", help="copy the recording here")
    args = parser.parse_args()
    course = Course()
    with tempfile.TemporaryDirectory() as folder:
        # A recording must lie in the project, and the demo's own folder stays as it is.
        project = os.path.join(folder, "load_bearing")
        shutil.copytree(DEMO, project)
        tick, recorded = record(args.binary, project, course)
        if args.keep:
            shutil.copyfile(os.path.join(project, SHIFT), args.keep)
        # Side by side, because neither needs the other and no time is measured.
        with concurrent.futures.ThreadPoolExecutor() as pool:
            replay = pool.submit(run, args.binary, project, "replay", SHIFT)
            play = pool.submit(run, args.binary, project, "play", GAME, "--replay", SHIFT, "--no-gpu", "--bench", REPORT,
                               "--width", str(WIDTH), "--height", str(HEIGHT))
            replayed = json.loads(replay.result())
            play.result()
        with open(os.path.join(project, REPORT)) as file:
            played = json.load(file)
    ends = {"shift": (tick, recorded), "replay": (replayed["end_tick"], replayed["actual_hash"]),
            "play": (played["end_tick"], played["end_hash"])}
    if len(set(ends.values())) != 1 or played["ticks"] != course.ticks or not played["replay"]["ok"]:
        raise SystemExit(f"the ends differ, or ticks are missing: {ends}, {played['ticks']} of {course.ticks} ticks, {played['replay']}")
    if played["pictures"] < course.ticks:
        raise SystemExit(f"{played['pictures']} pictures for {course.ticks} ticks")
    if "pipelines_after_first_picture" in played:
        raise SystemExit("the report counts pipelines of a graphics processor that wasn't there")
    print(f"{course.ticks:,} ticks, {played['pictures']:,} pictures of {WIDTH} x {HEIGHT} prepared and none drawn, "
          f"same end in the shift, replay and play: {recorded}")


if __name__ == "__main__":
    main()
