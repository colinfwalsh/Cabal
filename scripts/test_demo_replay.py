"""Exercise replay failures using two seconds of synthetic engine replies."""
import unittest
from io import StringIO
from unittest.mock import Mock, call, patch

import check_demo_replay as check


class DemoReplay(unittest.TestCase):
    def setUp(self):
        self.steps = [(i, {"tick": i if i < 80 else i - 30, "world_hash": "world",
                           "physics_hash": "physics", "problems": []}, 0.0) for i in range(1, 121)]

    def run_course(self):
        course = Mock()
        course.play.return_value = self.steps
        with patch.object(check, "Engine") as engine, patch.object(check, "TICKS", 120):
            engine.return_value.story.return_value = "It holds"
            engine.return_value.said.return_value = ""
            return check.replay("cabal", course, 4)

    def test_transient_difference_before_a_rewind(self):
        expected = self.run_course()
        for field, value in (("world_hash", "other"), ("physics_hash", "other"), ("tick", 12)):
            with self.subTest(field=field), patch.dict(self.steps[64][1], {field: value}):
                with self.assertRaisesRegex(SystemExit, "61–120"):
                    check.compare(expected, self.run_course(), 4)

    def test_missing_tick(self):
        del self.steps[70]
        with self.assertRaisesRegex(SystemExit, "expected course tick 71"):
            self.run_course()

    def test_truncated_course(self):
        self.steps.pop()
        with self.assertRaisesRegex(SystemExit, "got 119"):
            self.run_course()

    def test_problem_even_when_hashes_match(self):
        self.steps[82][1]["problems"] = ["failed rule"]
        with self.assertRaisesRegex(SystemExit, "83.*failed rule"):
            self.run_course()

    def timing_course(self):
        course = Mock(ticks=100, inputs=[{"tick": 10, "name": "strike", "value": 1},
                                         {"tick": 20, "name": "strike", "value": 1},
                                         {"tick": 40, "press": "name:Fire A1"}])
        course.shot.side_effect = lambda t: "3" if t <= 20 else "4" if t < 80 else "5"
        return course

    @patch.object(check, "TICKS", 120)
    def test_timing_limits_and_windows(self):
        samples = [(a["tick"], 0.0) for _, a, _ in self.steps]
        for tick, ms in [(40, 12), (41, 9), (80, 16.6), (81, 11), (120, 12)]:
            samples[tick - 1] = (samples[tick - 1][0], ms / 1000)
        with patch("sys.stdout", new_callable=StringIO) as out:
            self.assertTrue(check.report_timing(self.timing_course(), samples))
        self.assertIn("collapse 9.000 ms at 41", out.getvalue())
        self.assertIn("replay 11.000 ms at 81", out.getvalue())
        self.assertIn("worst step 16.600 ms at 80", out.getvalue())
        self.assertIn("rewind 16.600 ms at 80, 0/1 over 16.6 ms", out.getvalue())
        with self.assertRaisesRegex(SystemExit, "119"):
            check.report_timing(self.timing_course(), samples[:-1])
        samples[79] = (50, None)
        with self.assertRaisesRegex(SystemExit, "course tick 80"):
            check.report_timing(self.timing_course(), samples)
        samples[79] = (50, 0.016601)
        with patch("sys.stdout", new_callable=StringIO):
            self.assertFalse(check.report_timing(self.timing_course(), samples))

    def test_one_slow_tail_step_fails_timing_after_all_five_plays(self):
        expected = self.run_course()
        course = self.timing_course()
        slow = self.steps[:-1] + [(120, self.steps[-1][1], 0.013)]
        course.play.side_effect = [self.steps, slow, self.steps, self.steps, self.steps]
        with patch.object(check, "Engine") as engine, patch.object(check, "TICKS", 120), \
                patch("sys.stdout", new_callable=StringIO) as out:
            engine.return_value.story.return_value = "It holds"
            engine.return_value.said.return_value = ""
            with self.assertRaises(SystemExit) as failure:
                check.time_replays("cabal", course, expected)
        self.assertEqual(failure.exception.code, 3)
        self.assertEqual(engine.call_args_list, [call("cabal", 1)] * 5)
        self.assertEqual(out.getvalue().count("ordinary 13.000 ms at 120, 1/119 over 12 ms"), 1)
        self.assertIn("Timing FAILED in 1/5 runs", out.getvalue())

    def test_replay_mismatch_stops_even_after_a_timing_miss(self):
        expected = self.run_course()
        course = self.timing_course()
        slow = self.steps[:-1] + [(120, self.steps[-1][1], 0.013)]
        wrong = [(1, dict(self.steps[0][1], physics_hash="changed"), 0.0)] + self.steps[1:]
        course.play.side_effect = [slow, wrong]
        with patch.object(check, "Engine") as engine, patch.object(check, "TICKS", 120), \
                patch("sys.stdout", new_callable=StringIO) as out:
            engine.return_value.story.return_value = "It holds"
            engine.return_value.said.return_value = ""
            with self.assertRaisesRegex(SystemExit, "first difference in course ticks 1–60"):
                check.time_replays("cabal", course, expected)
        self.assertEqual(engine.call_count, 2)
        self.assertIn("Timing FAILED", out.getvalue())
        self.assertNotIn("All five replays matched", out.getvalue())

    def test_timing_cannot_replace_the_reference_or_change_threads(self):
        for option in (["--write"], ["--threads", "8"]):
            with self.subTest(option=option), patch("sys.stderr", new_callable=StringIO), \
                    patch("sys.argv", ["check_demo_replay.py", "cabal", "--timing", *option]), \
                    patch.object(check, "REFERENCE") as reference, self.assertRaises(SystemExit) as failure:
                check.main()
            self.assertEqual(failure.exception.code, 2)
            reference.write_text.assert_not_called()


if __name__ == "__main__":
    unittest.main()
