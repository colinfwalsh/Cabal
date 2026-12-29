"""Exercise replay failures using two seconds of synthetic engine replies."""
import unittest
from unittest.mock import Mock, patch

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


if __name__ == "__main__":
    unittest.main()
