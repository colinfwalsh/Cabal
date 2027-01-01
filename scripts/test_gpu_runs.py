"""Checks of the script that runs things on the GPU. Nothing here uses one, and it runs on every computer."""

import contextlib
import io
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import gpu_runs as gpu
from check_demo import Course


class Folder(unittest.TestCase):
    """Each test with a state and a STOPPED of its own, and with nothing that reads this computer or starts a program."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = folder.name
        cli = os.path.join(self.out, "cabal_cli")
        open(cli, "w").close()
        self.started = []
        for name, value in dict(OUT=self.out, CLI=cli, STATE=os.path.join(self.out, "state.json"),
                                STOPPED=os.path.join(self.out, "STOPPED")).items():
            self.change(gpu, name, value)
        self.change(sys, "platform", "darwin")
        self.change(gpu.shutil, "which", lambda name: name)
        self.change(gpu, "who_trains", lambda: [])
        self.change(gpu.fcntl, "flock", lambda *_: None)
        self.change(gpu, "prepare_shift", lambda: ["--section", "shot 1@0:9"])
        self.change(gpu, "one", lambda run, number, pretend: self.started.append(run))

    def change(self, where, name, value):
        patcher = patch.object(where, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def main(self, *args):
        """The exit code, or the message that ended the script, and what it printed."""
        said = io.StringIO()
        with patch.object(sys, "argv", ["gpu_runs.py", *args]), contextlib.redirect_stdout(said):
            try:
                return gpu.main(), said.getvalue()
            except SystemExit as end:
                return end.code, said.getvalue()

    def done(self, *stages, commit=None):
        commit = commit or subprocess.run(["git", "rev-parse", "HEAD"], cwd=gpu.ROOT, capture_output=True, text=True).stdout.strip()
        with open(gpu.STATE, "w") as f:
            json.dump({"commit": commit, "done": list(stages), "windows": 0}, f)


class StagesTest(Folder):
    def test_what_must_have_passed_before_each_stage(self):
        # Every stage needs all before it. Only the shift may come after `small` alone, and nothing waits for the shift.
        for stage in gpu.STAGES:
            before = [s for s in gpu.STAGES[:gpu.STAGES.index(stage)] if s != "shift"]
            self.assertEqual(gpu.NEEDS[stage], ["small"] if stage == "shift" else before)
            for missing in gpu.NEEDS[stage]:
                self.done(*[s for s in gpu.STAGES if s != missing])
                end, _ = self.main("--start", stage)
                self.assertIn(f"--start {missing}", end)
        self.assertEqual(self.started, [])

    def test_the_shift_says_which_stages_are_missing(self):
        self.done("small")
        end, said = self.main("--start", "shift")
        self.assertEqual((end, len(self.started)), (0, 4))
        self.assertIn("not run on this commit: sizes, hidden\n", said)
        self.assertEqual(json.load(open(gpu.STATE))["done"], ["small", "shift"])

    def test_a_stage_of_another_commit_does_not_count(self):
        self.done("small", "sizes", "hidden", commit="another")
        end, _ = self.main("--start", "shift")
        self.assertIn("--start small", end)
        self.assertEqual(self.started, [])

    def test_trouble_stops_for_good(self):
        self.done("small")

        def trouble(run, number, pretend):
            self.started.append(run)
            raise gpu.Trouble("the GPU gave an error")
        with patch.object(gpu, "one", trouble):
            self.assertEqual(self.main("--start", "shift")[0], 1)
        self.assertIn("the GPU gave an error", open(gpu.STOPPED).read())
        # Not even the recording is made again.
        with patch.object(gpu, "prepare_shift", side_effect=AssertionError("prepared")):
            self.assertIn("stopped earlier", self.main("--start", "shift")[0])
        self.assertEqual(self.main("--start", "small")[0], 3)
        self.assertEqual(len(self.started), 1)

    def test_others_on_the_gpu_come_first(self):
        self.done("small")
        with patch.object(gpu, "who_trains", lambda: ["somebody"]):
            self.assertEqual(self.main("--start", "shift")[0], 3)
        self.assertEqual(self.started, [])
        self.assertFalse(os.path.exists(gpu.STOPPED))


class ShiftTest(Folder):
    def test_from_the_smallest_and_without_a_window(self):
        first, *plays = gpu.runs("shift")
        self.assertEqual((first["test"], first["environment"]), ("the driver counts in two passes", gpu.LAYERS))
        sizes = [int(run["play"][run["play"].index("--width") + 1]) for run in plays]
        self.assertEqual(sizes, [64, 64, 1920])
        self.assertEqual([run["environment"] for run in plays], [gpu.RESIZING, {}, {}])
        for run in plays:
            self.assertIn("--hidden", run["play"])
            self.assertNotIn("--behind", run["play"])
            self.assertEqual(run["play"][run["play"].index("--replay") + 1], gpu.SHIFT)

    def test_only_the_plays_of_the_shift_have_more_time(self):
        for stage in gpu.STAGES:
            for run in gpu.runs(stage):
                expected = {"tiny shift, checked by Metal": 300, "tiny shift": 200, "shift, 60 a second": 200}.get(run["name"], 20)
                self.assertEqual(run.get("limit", gpu.LIMIT_S), expected, run["name"])
        # The ticks by the clock and three times two seconds of going back.
        self.assertLess(Course().ticks / 60 + 6, gpu.SHIFT_LIMIT_S)

    def test_every_play_measures_the_parts(self):
        self.done("small")
        self.main("--start", "shift")
        self.assertEqual([run["play"][-2:] for run in self.started if "play" in run], [["--section", "shot 1@0:9"]] * 3)

    def test_the_parts_cover_the_shift(self):
        course = Course()
        found = gpu.sections(course, 6285)
        shots = [found[f"shot {n}"] for n in range(1, 8)]
        self.assertEqual([0] + [end for _, end in shots[:-1]], [begin for begin, _ in shots])
        self.assertEqual(shots[-1][1], course.ticks)
        self.assertEqual(found["collapse"], (gpu.charge(course), 6285))
        self.assertEqual(found["ruin"], (6285, found["shot 4"][1]))
        self.assertLess(found["shot 4"][0], gpu.charge(course))
        self.assertEqual(found["back in 5"], (found["shot 5"][0], found["shot 5"][0] + 1))


class ProgramTest(Folder):
    def setUp(self):
        self.one = gpu.one
        super().setUp()

    def play(self, run, pretend=False, code=0, text=""):
        """Runs `one` with a program that only writes the report, and returns what it was called with."""
        called = {}

        def execute(command, environment, limit, output):
            called.update(command=command, environment=environment, limit=limit)
            with open(output, "w") as f:
                f.write(text)
            with open(os.path.join(self.out, "gpu_run_bench.json"), "w") as f:
                f.write("{}")
            return code
        run = {**run, "play": [self.out if before == "--project" else part for before, part in zip([""] + run["play"], run["play"])]}
        with patch.object(gpu, "execute", execute), patch.object(gpu, "look_after", lambda *_: None), \
                contextlib.redirect_stdout(io.StringIO()):
            called["result"] = self.one(run, 300, pretend)
        return called

    def test_the_limit_of_the_run_is_used(self):
        checked = gpu.runs("shift")[1]
        self.assertEqual(self.play(checked)["limit"], 300)
        self.assertEqual(self.play(gpu.play("mill", "mill", "--hidden")[0])["limit"], 20)
        with self.assertRaisesRegex(gpu.Trouble, "within 300 seconds"):
            self.play(checked, code=None)

    def test_a_shift_that_ends_differently_is_trouble(self):
        with self.assertRaisesRegex(gpu.Trouble, "ended with 1"):
            self.play(gpu.runs("shift")[2], code=1)

    def test_pretending_leaves_the_gpu_alone(self):
        command = self.play(gpu.runs("shift")[3], pretend=True)["command"]
        self.assertNotIn("--hidden", command)
        self.assertIn("--no-gpu", command)
        self.assertNotIn("--no-gpu", self.play(gpu.runs("shift")[3])["command"])

    def test_the_most_memory_gets_into_the_result(self):
        said = "        166.10 real\n   913571840  maximum resident set size\n   712345678  peak memory footprint\n"
        called = self.play(gpu.runs("shift")[2], text=said)
        self.assertEqual(called["command"][:2], ["/usr/bin/time", "-l"])
        self.assertEqual(called["result"]["peak_memory_bytes"], 712345678)

    def test_a_program_that_hangs_is_ended_with_what_it_started(self):
        log = os.path.join(self.out, "log")
        began = time.monotonic()
        code = gpu.execute(["sh", "-c", "sleep 60 & echo $!; wait"], {}, 0.5, log)
        self.assertIsNone(code)
        self.assertLess(time.monotonic() - began, 10)
        child = int(open(log).read())
        for _ in range(100):
            # It stays in the list until somebody asks how it ended.
            state = subprocess.run(["ps", "-o", "stat=", "-p", str(child)], capture_output=True, text=True).stdout.strip()
            if not state or state.startswith("Z"):
                return
            time.sleep(0.05)
        os.kill(child, signal.SIGKILL)
        self.fail("the child still runs")


if __name__ == "__main__":
    unittest.main(warnings="ignore")  # About files that the script leaves to Python to close.
