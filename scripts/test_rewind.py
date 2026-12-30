"""Deterministic checks of the rewind benchmark. No live CLI or clock needed."""

import contextlib
import io
import unittest
from unittest.mock import patch

import check_rewind as bench


def history(start=0):
    states = [dict(tick=tick, bytes=100) for tick in range(start, start + 901, 30)]
    return dict(states=states, state_count=31, tick=start + 900, every=30,
                max_ticks=900, bytes=3100, max_bytes=256 * 1024**2)


class RewindTest(unittest.TestCase):
    def test_full_window_including_both_endpoints(self):
        for start in (0, 5730):
            ticks = list(range(start, start + 901, 30))
            self.assertEqual(bench.history_ticks(history(start), ticks, True), ticks)

    def test_old_build_may_keep_a_suffix(self):
        h = history()
        ticks = list(range(0, 901, 30))
        h.update(states=h["states"][1:], state_count=30, bytes=3000)
        self.assertEqual(bench.history_ticks(h, ticks, False), ticks[1:])
        with self.assertRaisesRegex(bench.BudgetError, "memory.*30.*31"):
            bench.history_ticks(h, ticks, True)
        h["states"][1]["tick"] = 30
        with self.assertRaises(bench.BudgetError):
            bench.history_ticks(h, ticks, False)

    def test_history_limits_and_accounting(self):
        h = history()
        ticks = list(range(0, 901, 30))
        h["bytes"] = h["max_bytes"]
        h["states"][0]["bytes"] = h["bytes"] - 3000
        self.assertEqual(bench.history_ticks(h, ticks, True), ticks)
        for change in [dict(bytes=1), dict(max_bytes=1), dict(max_ticks=899), dict(every=29),
                       dict(states=[], state_count=0, bytes=0), dict(state_count=30), dict(tick=870)]:
            with self.subTest(change=change), self.assertRaisesRegex(bench.BudgetError, "memory"):
                bench.history_ticks(dict(h, **change), ticks, True)
        h["bytes"] += 1
        h["states"][0]["bytes"] += 1
        with self.assertRaisesRegex(bench.BudgetError, "memory"):
            bench.history_ticks(h, ticks, True)

    def test_exact_frame_and_repeated_tick(self):
        self.assertEqual(bench.frame_misses([30, 60, 60], [16666666, 16666667, 20000000]),
                         [(60, 16666667), (60, 20000000)])

    def test_mill_timing_failure_only_in_strict_mode(self):
        h = history(5730)
        expected = {s["tick"]: ("world", "physics") for s in h["states"]}

        def reply(method, **params):
            if method == "sim.rewind":
                return dict(tick=params["tick"], world_hash="world", physics_hash="physics")
            if method == "sim.list_states":
                return h
            self.assertEqual(method, "sim.keep_states")

        # The mill always restores the final tick last. Only that request misses.
        for options in ([], ["--strict"]):
            err = io.StringIO()
            clock = [0, 16666666] * 99 + [0, 16666667]
            with patch.object(bench, "Engine") as engine, patch.object(bench, "mill_history", return_value=expected), \
                    patch.object(bench.time, "perf_counter_ns", side_effect=clock), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                engine.return_value.call.side_effect = reply
                engine.return_value.memory.return_value = (100, 200)
                status = bench.main([*options, "--mill", "current"])
                engine.return_value.end.assert_called_once()
            if options:
                self.assertEqual(status, 1)
                self.assertIn("timing: 1/100", err.getvalue())
                self.assertIn("tick 6630 (16.666667 ms)", err.getvalue())
            else:
                self.assertEqual(status, 0)
                self.assertEqual(err.getvalue(), "")

    def test_ticks_still_compares_two_builds(self):
        with patch.object(bench, "compare_ticks") as compare:
            self.assertEqual(bench.main(["--ticks", "old", "current"]), 0)
            self.assertEqual([args.args for args in compare.call_args_list],
                             [(["old", "current"], 1000), (["old", "current"], 5000)])

    def test_strict_is_a_single_current_build_check(self):
        for args in [["--strict", "a", "b"], ["--strict", "--ticks", "a", "b"]]:
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as err:
                bench.main(args)
            self.assertEqual(err.exception.code, 2)

    def test_strict_reports_both_box_failures(self):
        failures = [bench.BudgetError("memory failure"), bench.BudgetError("timing failure")]
        err = io.StringIO()
        with patch.object(bench, "run", side_effect=failures), contextlib.redirect_stderr(err):
            self.assertEqual(bench.main(["--strict", "current"]), 1)
        self.assertIn("awake=1000 memory failure", err.getvalue())
        self.assertIn("awake=5000 timing failure", err.getvalue())


if __name__ == "__main__":
    unittest.main()
