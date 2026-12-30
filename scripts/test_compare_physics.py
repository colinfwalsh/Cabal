"""CPU-only checks for the release comparison. No Blood installation needed."""

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import compare_physics as bench


def report(case, runs):
    return {"unit": "ms", "rows": [
        dict.fromkeys(bench.COUNTS, 1) | dict(key=key, hash="a" * 64, runs=runs, runs_agree=True,
                                             largest_move_m=0.0, sleeping_on=False, average_ms=2, worst_ms=3)
        for key in bench.CASES[case]
    ]}


class ComparisonTest(unittest.TestCase):
    def test_builds_reuse_only_the_path_and_dependencies(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(bench, "ROOT", Path(tmp)):
            root = Path(tmp)
            (root / ".blood/pkgs").mkdir(parents=True)
            (root / "package.lock").write_text("lock")

            def run(cmd, cwd, **kwargs):
                self.assertEqual(cwd, root / "src")
                if cmd[0] == "tar":
                    self.assertEqual(list(cwd.iterdir()), [])
                    (cwd / "package.lock").write_text("lock")
                else:
                    self.assertIn("--release", cmd)
                    self.assertTrue((cwd / ".blood/pkgs").is_dir())
                    (cwd / ".blood/store-main").mkdir()
                    (cwd / "cabal_bench").write_bytes(b"release")

            with patch.object(bench.subprocess, "check_output", return_value=b""), patch.object(bench.subprocess, "run", run):
                for side in "AB":
                    self.assertEqual(bench.build("ref", root, side, {}).read_bytes(), b"release")
                (root / "package.lock").write_text("changed")
                with self.assertRaisesRegex(ValueError, "package.lock"):
                    bench.build("other", root, "C", {})

    def test_requires_every_row_in_order(self):
        for rows in ([], ["B8a"], ["B8b", "B8a"], ["B8a", "B8a"]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                bench.validate({"unit": "ms", "rows": [dict(key=k) for k in rows]}, "B8", 1, {})

    def test_detects_drift_across_widths_and_repetitions(self):
        reference = {}
        bench.validate(report("B8", 1), "B8", 1, reference)
        for field, bad in [("hash", "b" * 64), ("runs_agree", False), ("runs", 1),
                           ("average_ms", 0), ("worst_ms", float("nan")), ("largest_move_m", 0.5),
                           ("sleeping_on", True), *((name, 2) for name in bench.COUNTS)]:
            changed = report("B8", 5)
            changed["rows"][1][field] = bad
            with self.subTest(field=field), self.assertRaises(ValueError):
                bench.validate(changed, "B8", 5, reference)

    def test_rejects_malformed_first_observation(self):
        for field, bad in [("runs", True), ("sleeping_on", 0), ("largest_move_m", -1),
                           ("largest_move_m", None), ("largest_move_m", float("inf"))]:
            row = report("B1", 1)
            row["rows"][0][field] = bad
            with self.subTest(field=field, value=bad), self.assertRaises(ValueError):
                bench.validate(row, "B1", 1, {})

    def test_shows_when_the_first_launch_is_always_slower(self):
        def run(binary, case, threads, runs, env):
            row = report(case, runs)
            row["rows"][-1]["average_ms"] = next(times)
            return row

        times = iter([2, 1, 2, 1] * 8)
        text = io.StringIO()
        with patch.object(bench, "launch", run), contextlib.redirect_stdout(text):
            bench.compare(dict(A="A", B="B"), 2, {}, io.StringIO())
        self.assertIn("B8b 1 1 2 1.5000 / 1.5000 +25.00% -50.00% +100.00%", text.getvalue())

    def test_alternates_fresh_processes_and_separates_best_of_five(self):
        def run(cmd, cwd, env):
            self.assertEqual(cmd[0], "./cabal_bench")
            side = (cwd / cmd[0]).read_text()
            result = report(cmd[3], int(cmd[7]))
            if side == "B":
                result["rows"][-1]["average_ms"] = 1
            return json.dumps(result)

        with tempfile.TemporaryDirectory() as tmp:
            binaries = {side: Path(tmp) / side / "cabal_bench" for side in "AB"}
            for side, path in binaries.items():
                path.parent.mkdir()
                path.write_text(side)
            text, log = io.StringIO(), io.StringIO()
            with patch.object(bench.subprocess, "check_output", run), contextlib.redirect_stdout(text):
                bench.compare(binaries, 2, {}, log)
            launches = [json.loads(line) for line in log.getvalue().splitlines()]
            self.assertEqual("".join(p["side"] for p in launches), "ABBA" * 8)
            for width in (1, 8):
                for runs in (1, 5):
                    self.assertIn(f"B8b {width} {runs} 2 2.0000 / 1.0000 -50.00%", text.getvalue())


if __name__ == "__main__":
    unittest.main()
