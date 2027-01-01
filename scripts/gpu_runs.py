#!/usr/bin/env python3
"""The runs that need the GPU of a Mac, from the smallest to a window, with checks between them.

    scripts/gpu_runs.py                     shows the runs and starts nothing
    scripts/gpu_runs.py --pretend STAGE     tries this script: the same runs without the GPU and without a window
    scripts/gpu_runs.py --start STAGE       uses the GPU. Stages in their order: small, sizes, hidden, shift,
                                            front, windows

A mistake on the GPU can lock up the whole Mac, for every program on it. So one program runs at a time, each with
a time limit, and before and after each this looks for training runs, GPU errors in the system log and new
gpuEvent reports. At the first trouble it stops for good: build/gpu_runs/STOPPED says why, and nothing starts
again until a person has read it and deleted it. Build first: scripts/check.sh build

`shift` plays all of Load-bearing from a recording, which it makes before, without the GPU. A recording that ends
differently with pictures is trouble like any other.
"""
import argparse
import datetime
import fcntl
import glob
import json
import os
import re
import shutil
import signal
import statistics
import subprocess
import sys
import time

from check_demo import Course, DEMO, Engine
from check_demo_pictures import GAME, SHIFT, record

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "build", "gpu_runs")
STOPPED = os.path.join(OUT, "STOPPED")
STATE = os.path.join(OUT, "state.json")
CLI = os.path.join(ROOT, "build", "cabal_cli")
REPORTS = "/Library/Logs/DiagnosticReports/gpuEvent*"
# "front" opens one window over everything else, for ten seconds: only then does a display show the pictures, so that the
# time from a key to its picture is a real one. Ask the person at the Mac first. The windows of "windows" stay behind.
STAGES = ["small", "sizes", "hidden", "shift", "front", "windows"]
# What must have passed on the same commit. The shift draws what `hidden` draws, only for longer. So it may come without
# `sizes` and `hidden` when they passed with the same drawing code; the script says that they are missing.
NEEDS = {"small": [], "sizes": ["small"], "hidden": ["small", "sizes"], "shift": ["small"],
         "front": ["small", "sizes", "hidden"], "windows": ["small", "sizes", "hidden", "front"]}
MAX_WINDOWS = 5
# A program that takes longer has hung.
LIMIT_S = 20
# The shift has 9,558 ticks and shows three times for two seconds how it goes back: 166 s by the clock, on every GPU that
# needs less than four ticks for a picture, 66 ms. With Metal's checks a picture took 47 ms while the mill rises, the
# slowest hundredth 84 ms, and a first picture up to 12 s. 2,750 pictures as slow as that hundredth take 243 s.
SHIFT_LIMIT_S = 200
SHIFT_CHECKED_LIMIT_S = 300
SHIFT_PROJECT = os.path.join("build", "gpu_runs", "load_bearing")
GPU_ERRORS = ('(process == "kernel" AND (eventMessage CONTAINS[c] "gpu" OR eventMessage CONTAINS[c] "agx")) '
              'OR eventMessage CONTAINS[c] "GPUCommandBuffer"')
LAYERS = {"MTL_DEBUG_LAYER": "1", "MTL_SHADER_VALIDATION": "1"}
# macOS 27.3 stops a program whose textures change their size under this one check.
RESIZING = {**LAYERS, "MTL_SHADER_VALIDATION_RESOURCE_USAGE": "0"}


def test(name, environment):
    return {"name": name, "test": name, "environment": environment}


def play(name, game, *options, environment=None, times=1):
    folder, _, file = game.rpartition("/")
    line = ["play", f"{file}.game.json", "--project", f"examples/{folder or file}", *options]
    return [{"name": name, "play": line, "environment": environment or {}}] * times


def whole_shift(name, *options, limit, environment=None):
    line = ["play", GAME, "--project", SHIFT_PROJECT, "--replay", SHIFT, "--hidden", "--pace", "60", *options]
    return {"name": name, "play": line, "environment": environment or {}, "limit": limit, "memory": True}


def runs(stage):
    if stage == "small":
        return [
            test("the driver counts in two passes", LAYERS),
            test("the driver paints, resolves and reuses memory", LAYERS),
            test("the driver refuses what the shaders contradict", LAYERS),
            test("the driver keeps a buffer until", LAYERS),
            test("three frames are on their way at once", LAYERS),
            test("a hidden screen takes pictures", RESIZING),
            test("a small picture has the ball", LAYERS),
            test("a small picture of voxels", LAYERS),
            # Before any game in which something breaks.
            test("a small picture of dust", LAYERS),
            test("a larger picture of dust", LAYERS),
            test("a small picture of chips", LAYERS),
            test("a larger picture of chips", LAYERS),
            test("a small picture of a figure", LAYERS),
            test("a larger picture of a figure", LAYERS),
            *[test(name, LAYERS) for name in (
                "a small interface", "a small picture of haze", "a small picture of a sky", "a small picture for an eye",
                "an eye that looks at", "a small picture of textured models", "a small picture of textured voxels",
                "a larger interface", "a larger picture of haze", "lamps in fog", "voxels in haze", "a larger picture of a sky",
                "a small picture of bounced light", "a larger picture of bounced light", "a closed room is as dark", "voxels with bounced light",
                "mirrors with indirect light", "haze with indirect light", "posed figures with indirect light")],
        ]
    if stage == "sizes":
        return [test(f"{n} things that stay", {}) for n in ("a thousand", "ten thousand", "a hundred thousand")]
    tiny = ["--width", "64", "--height", "64"]
    full = ["--width", "1920", "--height", "1080", "--ticks", "600"]
    down = ["--press", "enter@30"]  # The button West has the focus.
    if stage == "hidden":
        return [
            *play("tiny, checked by Metal", "mill", "--hidden", *tiny, "--ticks", "120", environment=RESIZING),
            *play("tiny", "mill", "--hidden", *tiny, "--ticks", "600"),
            *play("orb_run, free", "orb_run", "--hidden", *full),
            *play("powder_house, free", "powder_house", "--hidden", *full),
            *play("mill, free", "mill", "--hidden", *full, times=5),
            # A minute altogether.
            *play("mill, 60 a second", "mill", "--hidden", "--pace", "60", *full, times=6),
            *play("mill, 120 a second", "mill", "--hidden", "--pace", "120", *full, times=5),
            *play("mill comes down, 60 a second", "mill", "--hidden", "--pace", "60", *full, *down, times=5),
            # Figures, haze and textures, first as small as possible.
            *[run for name, game, more in (
                ("walker", "walker", ["--press", "jump@60"]),
                ("first light", "mill/first_light", ["--press", "hammer@30"]),
                ("load_bearing", "load_bearing", ["--press", "enter@30"]),
                ("textured mill", "mill/mill_textured", down),
            ) for run in [
                *play(f"tiny {name}, checked by Metal", game, "--hidden", *tiny, "--ticks", "120", *more, environment=RESIZING),
                *play(f"{name}, 60 a second", game, "--hidden", "--pace", "60", *full, *more, times=2),
            ]],
        ]
    if stage == "shift":
        return [
            test("the driver counts in two passes", LAYERS),
            whole_shift("tiny shift, checked by Metal", *tiny, environment=RESIZING, limit=SHIFT_CHECKED_LIMIT_S),
            whole_shift("tiny shift", *tiny, limit=SHIFT_LIMIT_S),
            whole_shift("shift, 60 a second", "--width", "1920", "--height", "1080", limit=SHIFT_LIMIT_S),
        ]
    if stage == "front":
        keys = [part for tick in range(120, 570, 30) for part in ("--press", f"d@{tick}:{tick + 6}")]
        return play("window in front, mill comes down", "mill", "--width", "960", "--height", "540", "--ticks", "600", *down, *keys)
    small = ["--behind", "--width", "960", "--height", "540", "--ticks", "600"]
    return [
        *play("window, orb_run and a key", "orb_run", *small, "--press", "enter@30", "--press", "d@60:90"),
        *play("window, mill", "mill", *small),
        *play("window, mill comes down", "mill", *small, *down, times=2),
    ]


def sections(course, fallen):
    """The ticks of each shot, of the first collapse from its charge on, and of the ruin until the game goes back."""
    found, begin = {}, 0
    for name, end in course.shots:
        shot = "shot " + name.split(":")[0]
        found[shot] = (found[shot][0] if shot in found else begin, end)
        begin = end
    found["collapse"] = (charge(course), fallen)
    found["ruin"] = (fallen, found["shot 4"][1])
    # The last three shots begin with going back. All pictures of that belong to one tick.
    for shot in ("5", "6", "7"):
        begin = found[f"shot {shot}"][0]
        found[f"back in {shot}"] = (begin, begin + 1)
    return found


def charge(course):
    return max(one["tick"] for one in course.inputs
               if one.get("press", "").startswith("name:Fire ") and course.shot(one["tick"]) == "4")


def prepare_shift():
    """Copies the demo, records its shift there and gives the options that measure its parts. All on the processor."""
    course, project = Course(), os.path.join(ROOT, SHIFT_PROJECT)
    shutil.rmtree(project, ignore_errors=True)
    shutil.copytree(DEMO, project)
    tick, end = record(CLI, project, course)
    print(f"recorded: {course.ticks} ticks, ends on tick {tick} with {end}", flush=True)
    # The story says when the mill is down. Until then the game never went back, so its ticks are those of the course.
    engine = Engine(CLI)
    for _ in course.play(engine, 600, until=charge(course)):
        pass
    engine.call("ui.press", of=next(one["press"] for one in course.inputs if one["tick"] == charge(course)))
    fallen = {"check": "data", "of": "name:Story", "key": "state", "op": "==", "value": "fallen"}
    found = engine.call("sim.expect", checks=[fallen], within_ticks=600)
    if not found["ok"]:
        raise SystemExit(f"the mill doesn't come down after the charge at tick {charge(course)}: {found}")
    tick = engine.call("engine.status")["tick"]
    engine.end()
    return [word for name, (begin, end) in sections(course, tick).items() for word in ("--section", f"{name}@{begin}:{end}")]


class Trouble(Exception):
    """Stop for good."""


class NotNow(Exception):
    """Nothing is wrong, but the GPU isn't free."""


def who_trains():
    lines = subprocess.run(["ps", "-axo", "pid,etime,%cpu,command"], capture_output=True, text=True).stdout.splitlines()
    # A compiler matches when a file that it compiles has such a name.
    compiler = re.compile(r"^\s*\d+\s+\S+\s+\S+\s+\S*/(swift-frontend|clang|swiftc|swift-driver|ld|cc1) ")
    return [line.strip()[:160] for line in lines
            if re.search(r"train|torch|mlx", line, re.I) and not compiler.match(line) and " grep " not in line]


def look_before():
    if os.path.exists(STOPPED):
        raise NotNow(f"stopped earlier. Read {STOPPED}, and delete it only when it is clear what happened:\n"
                     + open(STOPPED).read())
    busy = who_trains()
    if busy:
        raise NotNow("somebody else computes on the GPU, so try again when it has ended:\n  " + "\n  ".join(busy))
    folder = subprocess.run(["getconf", "DARWIN_USER_TEMP_DIR"], capture_output=True, text=True).stdout.strip()
    lock = os.path.join(folder, "cabal-gpu.lock")
    if folder and os.path.exists(lock):
        with open(lock) as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise NotNow("another Cabal program uses the GPU; wait until it has ended")


def look_after(start, reports):
    # The system writes both a little later.
    time.sleep(2)
    new = sorted(set(glob.glob(REPORTS)) - reports)
    if new:
        raise Trouble("new reports of a GPU fault: " + ", ".join(new))
    form = "%Y-%m-%d %H:%M:%S"
    end = datetime.datetime.now() + datetime.timedelta(seconds=1)
    log = subprocess.run(["/usr/bin/log", "show", "--start", start.strftime(form), "--end", end.strftime(form),
                          "--style", "compact", "--predicate", GPU_ERRORS], capture_output=True, text=True, timeout=60)
    if log.returncode != 0:
        raise Trouble("the system log can't be read, so nobody would see an error: " + log.stderr[:300])
    lines = [line for line in log.stdout.splitlines() if re.match(r"\d{4}-", line)]
    if lines:
        raise Trouble("GPU errors in the system log:\n  " + "\n  ".join(line[:300] for line in lines[:10]))


def execute(command, environment, limit, output):
    """Runs a program and ends it, with everything it started, when it takes too long."""
    clean = {k: v for k, v in os.environ.items() if k != "CABAL_GPU" and not k.startswith("MTL_")}
    with open(output, "w") as f:
        p = subprocess.Popen(command, cwd=ROOT, env={**clean, **environment}, stdin=subprocess.DEVNULL, stdout=f,
                             stderr=subprocess.STDOUT, start_new_session=True)
        try:
            return p.wait(timeout=limit)
        except BaseException as e:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
            if isinstance(e, subprocess.TimeoutExpired):
                return None
            raise


def one(run, number, pretend):
    stem = os.path.join(OUT, f"{number:02}-" + re.sub(r"\W+", "-", run["name"]))
    environment = dict(run["environment"])
    bench = stem + ".json"
    if "test" in run:
        command = ["blood", "test", "pkg/cabal_metal", "-k", run["test"], "--release", "--show-output",
                   "--timeout", "15"]
        # Compiling takes longer than the test and doesn't belong into its time. Optimised, because the pictures of the
        # software renderer to compare with would otherwise take most of the time, on a busy computer all of it.
        if execute(command, {}, 300, stem + ".build.log") != 0:
            raise NotNow(f"the test doesn't build or doesn't exist: {stem}.build.log")
        environment["BLOOD_NO_VERDICT_CACHE"] = "1"
        if not pretend:
            environment["CABAL_GPU"] = "1"
        environment["CABAL_PICTURES"] = OUT
    else:
        # A game writes only below its project folder.
        project = os.path.join(ROOT, run["play"][run["play"].index("--project") + 1])
        written = os.path.join(project, "gpu_run_bench.json")
        command = [CLI, *run["play"], "--volume", "0", "--bench", os.path.basename(written)]
        if pretend:
            command = [part for part in command if part not in ("--hidden", "--behind")] + ["--no-gpu"]
        for old in (bench, written):
            if os.path.exists(old):
                os.remove(old)
        if run.get("memory"):
            command = ["/usr/bin/time", "-l", *command]
    limit = run.get("limit", LIMIT_S)
    reports = set(glob.glob(REPORTS))
    start = datetime.datetime.now()
    before = time.monotonic()
    code = execute(command, environment, limit, stem + ".log")
    took = time.monotonic() - before
    text = open(stem + ".log", errors="replace").read()
    if code is None:
        raise Trouble(f"it didn't end within {limit} seconds and was killed; {stem}.log")
    if code != 0:
        raise Trouble(f"it ended with {code} after {took:.1f} s; {stem}.log:\n{text[-1500:]}")
    if "test" in run and " passed=1 " not in text:
        raise Trouble(f"not exactly one test passed; {stem}.log:\n{text[-800:]}")
    look_after(start, reports)
    print(f"  ok, {took:.1f} s", flush=True)
    if "test" in run:
        for line in text.splitlines():
            if " ms" in line or " % different" in line:
                print("    " + line.strip()[:230])
        return None
    shutil.move(written, bench)
    result = json.load(open(bench))
    peak = re.search(r"(\d+)\s+peak memory footprint", text)
    if peak:
        result["peak_memory_bytes"] = int(peak[1])
        with open(bench, "w") as f:
            json.dump(result, f)
    return result


def table(results):
    print(f"\n{'':32}{'':4} {'GPU, ms':^15}  {'processor, ms':^23}  {'whole picture, ms':^30}  first")
    print(f"{'':32}{'runs':4} {'best':>7} {'median':>7}  {'median':>7} {'99 %':>7} {'worst':>7}  "
          f"{'median':>7} {'99 %':>7} {'worst':>7} {'>16.7':>6}  ms")
    for name in dict.fromkeys(name for name, _ in results):
        all_runs = [r for n, r in results if n == name]
        gpu = [r["parts"]["gpu"]["median"] for r in all_runs]

        def three(part):
            times = [r["parts"][part] for r in all_runs]
            return (f"{statistics.median(x['median'] for x in times):7.2f} {statistics.median(x['p99'] for x in times):7.2f} "
                    f"{max(x['worst'] for x in times):7.1f}")
        above = sum(r["parts"]["whole"]["above_16_7"] for r in all_runs)
        # By the clock, a picture is as long as the clock says, and how late the system wakes the program.
        above = "-" if any(r["pace"] == "clock" for r in all_runs) else above
        print(f"{name:32}{len(all_runs):4} {min(gpu):7.2f} {statistics.median(gpu):7.2f}  {three('processor')}  "
              f"{three('whole')} {above:>6}  {min(r['first_picture_ms'] for r in all_runs):.0f}")
        slow = max((r["parts"]["processor"] for r in all_runs), key=lambda x: x["worst"])
        print(f"{'':39}  the processor's worst: picture {slow['worst_picture']}")
        if any(r["mode"] == "window" for r in all_runs):
            drawn, unseen = (sum(r[key] for r in all_runs) for key in ("pictures", "unseen_pictures"))
            print(f"{'':39}  on the display: {drawn - unseen} of {drawn} pictures"
                  + (", other windows covered the rest" if unseen else ""))
        tenths = [x for r in all_runs for x in r["gpu_tenths"]]
        if tenths:
            print(f"{'':39}  tenths of the runs, GPU: {min(tenths):.2f} to {max(tenths):.2f}")
        passes = [p for r in all_runs for p in r["gpu_passes"]]
        dearest = sorted(dict.fromkeys(p["name"] for p in passes), reverse=True,
                         key=lambda name: max(p["in_slowest"] for p in passes if p["name"] == name))
        for name in dearest[:6]:
            same = [p for p in passes if p["name"] == name]
            print(f"{'':39}  {name}: median {statistics.median(p['median'] for p in same):.2f}, "
                  f"in the slowest pictures {statistics.median(p['in_slowest'] for p in same):.2f}")
        keys = sorted(x for r in all_runs for x in r["press_to_picture_ms"])
        if keys:
            print(f"{'':39}  from a key to its picture: median {statistics.median(keys):.1f}, worst {keys[-1]:.1f} "
                  f"at {all_runs[0]['display_rate']} pictures a second")
    print("GPU: the medians of the runs, the best and the middle one. A slow state shows as a gap between runs.\n"
          "Processor: without waiting. For the others: the middle run, and the worst of all.")


def parts_table(name, result):
    """A play with sections: each of them, and the passes of the shot that takes the GPU longest."""
    print(f"\n{name}: {result['ticks']} ticks, {result['pictures']} pictures in {result['seconds']:.1f} s, "
          f"ends with {result['end_hash']}")
    print(f"first picture after {result['first_picture_ms']:.0f} ms, {result.get('pipelines_after_first_picture', '-')} pipelines "
          f"made after it, {result.get('peak_memory_bytes', 0) / 1e6:.0f} MB of memory at most, "
          f"{result['behind_ms']:.0f} ms behind the clock")
    print(f"{'':12}{'pictures':>9}  {'GPU, ms: median':>16} {'99 %':>7} {'worst':>7} {'>16.7':>6}  "
          f"{'processor, ms: median':>22} {'99 %':>7} {'worst':>7} {'>16.7':>6}")
    for one in result["sections"]:
        gpu, processor = one["parts"]["gpu"], one["parts"]["processor"]
        print(f"{one['name']:12}{one['pictures']:9}  {gpu['median']:16.2f} {gpu['p99']:7.2f} {gpu['worst']:7.2f} {gpu['above_16_7']:6}  "
              f"{processor['median']:22.2f} {processor['p99']:7.2f} {processor['worst']:7.2f} {processor['above_16_7']:6}")
    dearest = max((one for one in result["sections"] if one["name"].startswith("shot ")), key=lambda one: one["parts"]["gpu"]["median"])
    if not dearest["gpu_passes"]:
        return
    print(f"passes of {dearest['name']}, which takes the GPU longest in the middle, ms: median, in the slowest twentieth")
    for one in sorted(dearest["gpu_passes"], key=lambda one: -one["median"])[:15]:
        print(f"  {one['name']:40}{one['median']:7.2f} {one['in_slowest']:7.2f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--start", choices=STAGES)
    parser.add_argument("--pretend", choices=STAGES)
    parser.add_argument("--only", metavar="TEXT", help="only the runs whose name has this in it; the stage isn't done then")
    given = parser.parse_args()
    if not given.start and not given.pretend:
        for stage in STAGES:
            print(stage)
            for name in dict.fromkeys(r["name"] for r in runs(stage)):
                same = [r for r in runs(stage) if r["name"] == name]
                print(f"  {len(same)} x {name}" + (f": {' '.join(same[0]['play'][2:])}" if "play" in same[0] else ""))
        print("\nNothing was started. See --help.")
        return 0
    if sys.platform != "darwin":
        sys.exit("this is for a Mac")
    stage = given.start or given.pretend
    pretend = given.start is None
    os.makedirs(OUT, exist_ok=True)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    if state.get("commit") != commit:
        # The windows count for the person at the Mac, whatever was built.
        state = {"commit": commit, "done": [], "windows": state.get("windows", 0)}
    if not pretend:
        for earlier in NEEDS[stage]:
            if earlier not in state["done"]:
                sys.exit(f"first run the stage before it on this commit: --start {earlier}")
        left_out = [s for s in STAGES[:STAGES.index(stage)] if s not in state["done"]]
        if left_out:
            print(f"not run on this commit: {', '.join(left_out)}")
    if stage in ("hidden", "shift", "front", "windows") and not os.path.exists(CLI):
        sys.exit("build/cabal_cli is missing: run scripts/check.sh build")
    if stage in ("small", "sizes", "shift") and shutil.which("blood") is None:
        sys.exit('blood is not on the PATH: export PATH="$PWD/.toolchain/blood:$PATH"')
    print(subprocess.run(["uptime"], capture_output=True, text=True).stdout.strip())
    results = []
    todo = [r for r in runs(stage) if given.only is None or given.only.lower() in r["name"].lower()]
    if not todo:
        sys.exit(f"no run of this stage has {given.only!r} in its name")
    if pretend:
        # Once each is enough to try the script.
        todo = list({r["name"]: r for r in todo}.values())
    if stage == "shift" and any("play" in run for run in todo):
        if os.path.exists(STOPPED):
            sys.exit(f"stopped earlier. Read {STOPPED}, and delete it only when it is clear what happened")
        parts = prepare_shift()
        todo = [{**run, "play": run["play"] + parts} if "play" in run else run for run in todo]
    for i, run in enumerate(todo):
        number = 100 * STAGES.index(stage) + i
        print(f"{i + 1} of {len(todo)}: {run['name']}, load {os.getloadavg()[0]:.1f}", flush=True)
        try:
            look_before()
            if stage in ("front", "windows") and not pretend:
                if state["windows"] >= MAX_WINDOWS:
                    raise NotNow(f"{MAX_WINDOWS} windows were opened already, and the person at this Mac was promised no more")
                state["windows"] += 1
                json.dump(state, open(STATE, "w"))
            result = one(run, number, pretend)
        except NotNow as e:
            print(f"not now: {e}")
            return 3
        except Trouble as e:
            why = f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}, stage {stage}, {run['name']}: {e}\n"
            if not pretend:
                with open(STOPPED, "w") as f:
                    f.write(why)
            print(f"STOP. Don't use the GPU any more.\n{why}")
            return 1
        if result:
            results.append((run["name"], result))
    if results:
        table(results)
    for name, result in results:
        if result.get("sections"):
            parts_table(name, result)
    print(subprocess.run(["uptime"], capture_output=True, text=True).stdout.strip())
    if not pretend and given.only is None:
        state["done"].append(stage)
        json.dump(state, open(STATE, "w"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
