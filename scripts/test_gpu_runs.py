"""Checks of the script that runs things on the GPU. Nothing here uses one, and it runs on every computer."""

import contextlib
import io
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import gpu_runs as gpu
from check_demo import Course

# What `log stream` prints at first, and a line as it writes them. The texts below are from a real log.
STREAM = """
import datetime, os, sys, time
def line(text, process="kernel[0:51d05f5]"):
    print(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S.%f}"[:23] + " E  " + process, text, flush=True)
def lines(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        line("WARNING: more than 80 pids in coalition 4209")
        time.sleep(0.02)
print('Filtering the log data using "process == "kernel" OR composedMessage CONTAINS[c] "GPUCommandBuffer""', flush=True)
print("Timestamp               Ty Process[PID:TID]", flush=True)
"""
LINES = "lines(60)"
ERROR = "(AGXG16X) agx: firmware-detected lockup"
SANDBOX = "[com.apple.sandbox.reporting:violation] Sandbox: com.apple.WebKit.GPU(60466) deny(1) mach-lookup com.apple.diagnosticd"
STATISTICS = "(CoreAnalyticsFamily) void CoreAnalyticsEventRatePolicy::zeroOutPerEventCounts()::136:event "
DROPPED = "=== Messages dropped during live streaming (use `log show` to see what they were)"


def stream(script):
    return [sys.executable, "-c", STREAM + script]


def gone(pid):
    """Whether a process ends within five seconds."""
    for _ in range(100):
        # It stays in the list until somebody asks how it ended.
        state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
        if not state or state.startswith("Z"):
            return True
        time.sleep(0.05)
    return False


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
                                STOPPED=os.path.join(self.out, "STOPPED"), REPORTS=os.path.join(self.out, "gpuEvent*"),
                                LAST_S=0).items():
            self.change(gpu, name, value)
        self.change(sys, "platform", "darwin")
        self.change(gpu.shutil, "which", lambda name: name)
        self.change(gpu, "who_trains", lambda: [])
        self.change(gpu, "worktrees", lambda: [])
        self.change(gpu.fcntl, "flock", lambda *_: None)
        self.change(gpu, "prepare_shift", lambda: ["--section", "shot 1@0:9"])
        self.change(gpu, "one", lambda run, number, pretend, reports: self.started.append(run))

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

        def trouble(run, number, pretend, reports):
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

        def execute(command, environment, limit, output, watch=None):
            called.update(command=command, environment=environment, limit=limit)
            with open(output, "w") as f:
                f.write(text)
            with open(os.path.join(self.out, "gpu_run_bench.json"), "w") as f:
                f.write("{}")
            return code
        run = {**run, "play": [self.out if before == "--project" else part for before, part in zip([""] + run["play"], run["play"])]}
        with patch.object(gpu, "execute", execute), patch.object(gpu, "look_after", lambda *_: []), \
                patch.object(gpu, "log_stream", lambda _: stream(LINES)), contextlib.redirect_stdout(io.StringIO()):
            called["result"] = self.one(run, 300, pretend, set())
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
        if not gone(child):
            os.kill(child, signal.SIGKILL)
            self.fail("the child still runs")


    def test_a_program_that_ends_just_before_it_is_killed(self):
        # macOS then refuses the signal. That must not end this script before it has written STOPPED.
        for error in (PermissionError, ProcessLookupError):
            with patch.object(gpu.os, "killpg", side_effect=error):
                self.assertIsNone(gpu.execute(["sleep", "0.4"], {}, 0.2, os.path.join(self.out, "log")))


class WatchTest(Folder):
    """The system log beside a program. The stream and the program are real processes, but neither is the real one."""

    def setUp(self):
        one = gpu.one
        super().setUp()
        self.change(gpu, "one", one)
        self.change(gpu, "LATER_S", 0.2)
        self.change(gpu, "QUIET_S", 10)
        run = {"name": "a game", "play": ["play", "a.game.json", "--project", self.out], "environment": {}}
        self.change(gpu, "runs", lambda _: [run])
        self.change(gpu, "table", lambda _: None)

    def run_beside(self, script, seconds=0.5, code=0):
        """The exit code and the output of a stage with one program, which takes some time, and with this log."""
        ran, ended = os.path.join(self.out, "ran"), os.path.join(self.out, "ended")
        with open(gpu.CLI, "w") as f:
            f.write(f"#!/bin/sh\ntouch '{ran}'\nsleep {seconds}\necho '{{}}' > '{self.out}/gpu_run_bench.json'\ntouch '{ended}'\nexit {code}\n")
        os.chmod(gpu.CLI, 0o755)
        note = f"open({os.path.join(self.out, 'stream')!r}, 'w').write(str(os.getpid()))\n"
        with patch.object(gpu, "log_stream", lambda _: stream(note + script)):
            end, said = self.main("--start", "small")
        self.ran, self.ended = os.path.exists(ran), os.path.exists(ended)
        self.assertTrue(gone(int(open(os.path.join(self.out, "stream")).read())), "the stream still runs")
        return end, said

    def assertStopped(self, text):
        self.assertIn(text, open(gpu.STOPPED).read())

    def test_a_quiet_log_lets_the_program_pass(self):
        end, said = self.run_beside(LINES)
        self.assertEqual((end, self.ended), (0, True), said)
        self.assertFalse(os.path.exists(gpu.STOPPED))
        self.assertIn("more than 80 pids", open(os.path.join(self.out, "00-a-game.system.log")).read())

    def test_an_error_in_the_middle_of_a_long_run(self):
        # Hundreds of lines come after it, and the program would go on for half a minute.
        began = time.monotonic()
        end, _ = self.run_beside(f"lines(0.5); line({ERROR!r}); " + LINES, seconds=30)
        self.assertEqual((end, self.ran, self.ended), (1, True, False))
        self.assertStopped("firmware-detected lockup")
        self.assertLess(time.monotonic() - began, 10)

    def test_an_error_that_comes_a_little_later(self):
        self.change(gpu, "LATER_S", 1)
        ended = os.path.join(self.out, "ended")
        later = f"while not os.path.exists({ended!r}): lines(0.1)\nlines(0.3); line({ERROR!r}); " + LINES
        for code in (0, 7):
            with self.subTest(code):
                end, _ = self.run_beside(later, code=code)
                self.assertEqual((end, self.ended), (1, True))
                self.assertStopped("firmware-detected lockup")
                # If the program failed too, both are there to read.
                self.assertEqual("it ended with 7" in open(gpu.STOPPED).read(), code == 7)
                os.remove(gpu.STOPPED)
                os.remove(ended)

    def test_a_line_of_the_sandbox_is_no_error_but_is_shown(self):
        end, said = self.run_beside(f"lines(0.2); line({SANDBOX!r}); line({SANDBOX!r}); " + LINES)
        self.assertEqual(end, 0, said)
        self.assertIn("left out, because they are no GPU errors: 2;", said)
        self.assertIn("com.apple.WebKit.GPU(60466) deny(1)", said)

    def test_a_stream_that_ends_early(self):
        end, _ = self.run_beside("lines(0.5)", seconds=30)
        self.assertEqual((end, self.ran, self.ended), (1, True, False))
        self.assertStopped("ended early")

    def test_a_stream_that_drops_messages(self):
        end, _ = self.run_beside(f"lines(0.5); print({DROPPED!r}, flush=True); " + LINES, seconds=30)
        self.assertEqual((end, self.ran, self.ended), (1, True, False))
        self.assertStopped("dropped messages")

    def test_a_stream_that_falls_silent(self):
        self.change(gpu, "QUIET_S", 2)
        end, _ = self.run_beside("lines(0.4); time.sleep(60)")
        self.assertEqual((end, self.ended), (1, True))
        self.assertStopped("no line of the kernel")

    def test_nothing_starts_before_the_log_delivers(self):
        self.change(gpu, "QUIET_S", 1)
        # Its first two lines come from `log` itself. Neither they nor a line of a program prove that the kernel's come.
        for script in ("time.sleep(60)", "line('hello', 'Safari[812:51d05f5]'); time.sleep(60)", "sys.exit('no right to do that')",
                       f"print({DROPPED!r}, flush=True); " + LINES):
            with self.subTest(script):
                end, said = self.run_beside(script)
                self.assertEqual((end, self.ran), (3, False), said)
                self.assertFalse(os.path.exists(gpu.STOPPED))

    def test_an_error_before_the_start_is_trouble(self):
        self.assertEqual((self.run_beside(f"line({ERROR!r}); " + LINES)[0], self.ran), (1, False))
        self.assertStopped("firmware-detected lockup")

    def test_only_its_own_stream_is_ended(self):
        # Also after Ctrl-C. Another stream with the same command line goes on.
        other = subprocess.Popen(stream(LINES), stdout=subprocess.DEVNULL)
        self.addCleanup(other.wait)
        self.addCleanup(other.kill)
        self.change(gpu, "execute", lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
        with self.assertRaises(KeyboardInterrupt):
            self.run_beside(LINES)
        self.assertTrue(gone(int(open(os.path.join(self.out, "stream")).read())))
        self.assertIsNone(other.poll())

    def test_the_file_has_a_limit_but_the_watch_goes_on(self):
        self.change(gpu, "MAX_LOG_BYTES", 2000)
        end, _ = self.run_beside(f"[line('x' * 90) for _ in range(300)]; lines(0.5); line({ERROR!r}); " + LINES, seconds=30)
        self.assertEqual(end, 1)
        self.assertStopped("firmware-detected lockup")
        self.assertLess(os.path.getsize(os.path.join(self.out, "00-a-game.system.log")), 2500)

    def test_which_lines_are_errors(self):
        def found(*lines):
            watch = gpu.Watch(os.path.join(self.out, "log"), 1)
            for line in lines:
                watch.check(line + "\n")
            return len(watch.errors), len(watch.left_out)
        at = "2027-01-01 16:31:15.631 E  "
        kernel = at + "kernel[0:51d05f5] "
        hang = "Execution of the command buffer was aborted due to an error during execution. Caused GPU Hang Error (IOGPUCommandBufferCallbackErrorHang)"
        own = ("[com.apple.log:] log run noninteractively, parent: 67472 (zsh), args: '/usr/bin/log' 'show' '--predicate' "
               "'eventMessage CONTAINS[c] \"GPUCommandBuffer\"'")
        for lines, expected in [
            ([kernel + ERROR], (1, 0)),
            ([kernel + "(IOGPUFamily) something"], (1, 0)),
            ([kernel + "WARNING: more than 80 pids in coalition 4209"], (0, 0)),
            ([at + "Google Chrome He[812:51d05f5] (Metal) " + hang], (1, 0)),
            ([at + "Google Chrome He[812:51d05f5] the GPU process started"], (0, 0)),
            # The rest of a message with several lines belongs to whoever wrote its first.
            ([kernel + "panic report:", "  agx: stuck"], (1, 0)),
            ([at + "Safari[812:51d05f5] settings:", "  gpu = on"], (0, 0)),
            (['Filtering the log data using "composedMessage CONTAINS[c] "GPUCommandBuffer""'], (0, 0)),
            # The sandbox, but only the kernel's own words about it.
            ([kernel + SANDBOX], (0, 1)),
            ([kernel + "[com.apple.sandbox.reporting:violation] agx: stuck"], (1, 0)),
            ([kernel + SANDBOX.replace("com.apple.sandbox.reporting", "com.apple.xnu")], (1, 0)),
            ([at + "kernel[812:51d05f5] " + SANDBOX + " GPUCommandBuffer"], (1, 0)),
            ([kernel + SANDBOX.replace("Sandbox:", "1 duplicate report for Sandbox:")], (0, 1)),
            ([kernel + SANDBOX.replace("Sandbox:", "13 duplicate reports for Sandbox:")], (0, 1)),
            ([kernel + SANDBOX.replace("Sandbox:", "duplicate report for Sandbox:")], (1, 0)),
            ([kernel + SANDBOX.replace("Sandbox:", "1 duplicate report for agx:")], (1, 0)),
            # What the kernel counted in the last hour, unless a GPU was restarted in it.
            ([kernel + STATISTICS + "com.apple.agx.ctxswitchlatency count 3"], (0, 1)),
            ([kernel + STATISTICS + "com.apple.agx.restartreport count 0"], (0, 1)),
            ([kernel + STATISTICS + "com.apple.agx.restartreport count 1"], (1, 0)),
            ([kernel + STATISTICS + "com.apple.agx.restartreport count 10"], (1, 0)),
            ([kernel + STATISTICS + "com.apple.agx.GPURestart count 2"], (1, 0)),
            ([kernel + STATISTICS + "com.apple.agx.ctxswitchlatency count 3, GPU stuck"], (1, 0)),
            ([kernel + "(CoreAnalyticsFamily) event com.apple.agx.ctxswitchlatency count 3"], (1, 0)),
            ([at + "kernel[812:51d05f5] " + STATISTICS + "GPUCommandBuffer count 0"], (1, 0)),
            # `log` notes with what it was called.
            ([at + "log[67584:51f21bb] " + own], (0, 1)),
            ([at + "logger[67584:51f21bb] " + own], (1, 0)),
            ([at + "log[67584:51f21bb] " + hang], (1, 0)),
        ]:
            with self.subTest(lines):
                self.assertEqual(found(*lines), expected)

    def runs_and_reports(self, late):
        """Two programs. `late` is called after the first, when its own checks are over."""
        real, names = gpu.one, []

        def one(run, *rest):
            names.append(run["name"])
            result = real(run, *rest)
            if len(names) == 1:
                os.remove(os.path.join(self.out, "ran"))
                late()
            return result
        run = gpu.runs("small")[0]
        with patch.object(gpu, "runs", lambda _: [run, {**run, "name": "the next game"}]), patch.object(gpu, "one", one):
            return self.run_beside(LINES, seconds=0.1)

    def report(self, name="gpuEvent-cabal_cli-2027-01-01-170000.ips"):
        # A timer may come after the end of a test that has failed already.
        if os.path.isdir(self.out):
            open(os.path.join(self.out, name), "w").close()

    def test_a_report_from_before_the_script_is_no_trouble(self):
        self.report()
        self.assertEqual(self.runs_and_reports(lambda: None)[0], 0)
        self.assertTrue(self.ran)

    def test_a_report_that_comes_between_two_programs(self):
        end, _ = self.runs_and_reports(self.report)
        self.assertEqual((end, self.ran), (1, False))
        self.assertStopped("gpuEvent-cabal_cli-2027-01-01-170000.ips")

    def test_a_report_that_comes_after_the_last_program(self):
        self.change(gpu, "LAST_S", 1)
        real = gpu.one

        def one(*given):
            result = real(*given)
            threading.Timer(0.3, self.report).start()
            return result
        with patch.object(gpu, "one", one):
            end, _ = self.run_beside(LINES)
        self.assertEqual((end, self.ended), (1, True))
        self.assertStopped("gpuEvent-cabal_cli-2027-01-01-170000.ips")
        self.assertFalse(os.path.exists(gpu.STATE) and json.load(open(gpu.STATE))["done"])

    def test_a_report_that_comes_when_the_next_program_may_not_start(self):
        self.change(gpu, "LAST_S", 1)

        def late():
            self.change(gpu, "who_trains", lambda: ["somebody"])
            threading.Timer(0.3, self.report).start()
        self.assertEqual(self.runs_and_reports(late)[0], 1)
        self.assertStopped("gpuEvent-cabal_cli-2027-01-01-170000.ips")

    def test_the_real_stream_asks_for_the_kernel_and_ends_by_itself(self):
        command = gpu.log_stream(200)
        self.assertEqual(command[:4], ["/usr/bin/log", "stream", "--style", "compact"])
        self.assertIn('process == "kernel" OR ', command[command.index("--predicate") + 1])
        # If this script is killed, nobody else ends it. But it must last longer than any program.
        self.assertGreater(int(command[command.index("--timeout") + 1].removesuffix("s")), 200 + gpu.LATER_S + 2 * gpu.QUIET_S)


class StoppedTest(Folder):
    def test_a_stop_in_another_worktree_counts(self):
        # They share one GPU.
        other = os.path.join(self.out, "other")
        os.makedirs(os.path.join(other, "build", "gpu_runs"))
        with open(os.path.join(other, "build", "gpu_runs", "STOPPED"), "w") as f:
            f.write("the other one had an error")
        with patch.object(gpu, "worktrees", lambda: [gpu.ROOT, other]):
            end, said = self.main("--start", "small")
            self.assertEqual((end, self.started), (3, []))
            self.assertIn("the other one had an error", said)
            self.done("small")
            with patch.object(gpu, "prepare_shift", side_effect=AssertionError("prepared")):
                self.assertIn(other, self.main("--start", "shift")[0])


    def test_nothing_starts_when_the_others_are_unknown(self):
        self.done("small")
        with patch.object(gpu, "worktrees", side_effect=gpu.NotNow("git doesn't list them")), \
                patch.object(gpu, "prepare_shift", side_effect=AssertionError("prepared")):
            for stage in ("small", "shift"):
                end, said = self.main("--start", stage)
                self.assertEqual((end, self.started), (3, []))
                self.assertIn("git doesn't list them", said)
        self.assertFalse(os.path.exists(gpu.STOPPED))


class WorktreesTest(unittest.TestCase):
    def test_a_folder_without_git(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(gpu, "ROOT", folder):
            with self.assertRaisesRegex(gpu.NotNow, "not a git repository"):
                gpu.worktrees()

    def test_a_list_without_this_one(self):
        for listed in ("", "worktree /somewhere/else\nHEAD 0154823\n"):
            with patch.object(gpu.subprocess, "run", lambda *_, **__: subprocess.CompletedProcess([], 0, listed, "")):
                with self.assertRaisesRegex(gpu.NotNow, "doesn't list"):
                    gpu.worktrees()

    def test_this_one_is_among_them(self):
        self.assertIn(os.path.realpath(gpu.ROOT), [os.path.realpath(path) for path in gpu.worktrees()])


if __name__ == "__main__":
    unittest.main(warnings="ignore")  # About files that the script leaves to Python to close.
