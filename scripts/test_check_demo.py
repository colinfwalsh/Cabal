#!/usr/bin/env python3
"""Deterministic checks of the random players in check_demo.py. No live CLI or clock needed."""

import hashlib
import json
import os
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import check_demo as demo

BEGIN = 1000  # The game's tick in the saved game.


class FakeEngine:
    """Goes on by one state per tick, whatever the calls are. The class says what goes wrong, by ticks since the start."""
    slow, problems, back, falls, crash, log = {}, {}, {}, set(), None, ""
    split_matters = False
    clock, all = 0.0, []

    def __init__(self, binary, threads=1):
        self.inputs, self.sent, self.steps, self.ran, self.tick, self.state = [], [], [], 0, BEGIN, "0"
        self.process, self.killed = self, False
        FakeEngine.all.append(self)

    def call(self, method, **params):
        if method == "world.query":
            return {"matches": [{"entity_u64": 7}]}
        if method == "engine.status":
            return {"tick": self.tick}
        if method == "world.inspect_entity":
            assert params == {"entity_id": 7}
            return {"world_transform": {"position": {"y": -3.1 if self.ran in self.falls else 0.9}}}
        if method in ("sim.set_input", "ui.press"):
            self.sent.append((self.ran, method, params))
            self.inputs.append((method, params))
            if params.get("of") == "name:Again":
                raise demo.Refused("ui.press: not there")
        if method != "sim.step":
            return {}
        self.steps.append(params["ticks"])
        problems = []
        for _ in range(params["ticks"]):
            self.ran += 1
            if self.ran == self.crash:
                raise RuntimeError("the engine ended during sim.step, exit code -6")
            self.tick = self.back.get(self.ran, self.tick + 1)
            self.state = hashlib.sha256(repr((self.state, self.inputs, self.split_matters and params)).encode()).hexdigest()
            self.inputs = []
            FakeEngine.clock += self.slow.get(self.ran, 2) / 1000
            if self.ran in self.problems:
                problems.append(f"tick {self.tick}: {self.problems[self.ran]}")
        return {"tick": self.tick, "problems": problems, "world_hash": self.state, "physics_hash": self.state[:9]}

    def said(self):
        return self.log

    def end(self):
        pass

    def kill(self):
        self.killed = True

    def wait(self):
        pass


class WildPlayers(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.save = os.path.join(folder.name, "save.json")
        with open(self.save, "w") as file:
            json.dump({}, file)
        for name, value in dict(slow={}, problems={}, back={}, falls=set(), crash=None, log="", split_matters=False, clock=0.0, all=[]).items():
            setattr(FakeEngine, name, value)
        for one in (patch.object(demo, "Engine", FakeEngine), patch.object(demo.time, "perf_counter", lambda: FakeEngine.clock),
                    patch.object(demo.os, "getloadavg", lambda: (1.5, 0, 0))):
            one.start()
            self.addCleanup(one.stop)

    def player(self, ticks=400, **how):
        return demo.wild_player("cabal", self.save, 3, ticks, **how)

    def players(self, **given):
        """The lines that are printed, as (name, result, text)."""
        lines = []
        given = SimpleNamespace(**{**dict(players=2, seed=0, runs=1, workers=1, player_ticks=400, time_players=None), **given})
        demo.wild_players("cabal", dict.fromkeys(demo.STARTS, self.save), given, lambda *one: lines.append(one))
        return lines

    def test_the_usual_player_is_the_one_from_before(self):
        # Made with the script as it was before players could run longer.
        self.assertEqual(demo.PLAYER_TICKS, 400)
        self.player()
        engine = FakeEngine.all[0]
        self.assertEqual(sum(engine.steps), 400)
        self.assertEqual(hashlib.sha256(json.dumps([engine.sent, engine.steps]).encode()).hexdigest(), "8fd31fe05c446e923ecc7b9c7f061d4345a550854ecc40e674271898ad2d9554")

    def test_a_shorter_player_is_the_beginning_of_a_longer_one(self):
        self.player(ticks=1000)
        self.player(ticks=321)
        long, short = FakeEngine.all
        self.assertEqual(short.sent, [one for one in long.sent if one[0] < 321])

    def test_single_ticks_change_nothing(self):
        whole, single = self.player(), self.player(timed=range(400))
        self.assertEqual(FakeEngine.all[1].steps, [1] * 400)
        self.assertEqual(FakeEngine.all[0].sent, FakeEngine.all[1].sent)
        self.assertEqual(whole["ends"], single["ends"])
        self.assertEqual(whole["times"], [0.0] * 400)
        for ms in single["times"]:
            self.assertAlmostEqual(ms, 2)

    def test_a_difference_is_found(self):
        FakeEngine.split_matters = True
        found = self.player()
        demo.add_repeat(found, self.player(timed=range(400)))
        self.assertIn("played again, the state is another one", found["wrong"])

    def test_times_belong_to_the_ticks_of_the_player(self):
        FakeEngine.slow, FakeEngine.back = {100: 13, 250: 15}, {100: 1005}
        found = self.player(timed=range(400))
        self.assertEqual([tick for tick, ms in enumerate(found["times"], 1) if ms > 12], [100, 250])
        self.assertEqual((found["back"], found["went_back"]), ({100}, 1))
        self.assertEqual(self.player()["went_back"], 1)

    def test_a_problem_is_named_once_and_the_player_goes_on(self):
        FakeEngine.problems = dict.fromkeys((50, 51, 300), "rule play again: go_back: rule play again already goes back to start in this tick") | {60: "rule x: no clip"}
        found = self.player(timed=range(400))
        self.assertEqual(found["wrong"], {"refused rewind: rule play again: go_back: rule play again already goes back to start in this tick": 50, "rule x: no clip": 60})
        self.assertEqual(found["ends"][-1][0], 400)

    def test_names_of_problems(self):
        self.assertEqual(demo.named("tick 12: rule a: no clip (30 times)"), "rule a: no clip")
        self.assertEqual(demo.named("tick 12: rule a: go_back: no moment is called b"), "refused rewind: rule a: go_back: no moment is called b")
        self.assertEqual(demo.named("go_back: `carry` finds more than 9 entities"), "go_back: `carry` finds more than 9 entities")

    def test_single_ticks_see_a_fall_that_the_game_undoes(self):
        FakeEngine.falls = {next(tick for tick in range(100, 400) if tick not in [end[0] for end in self.player()["ends"]])}
        self.assertEqual(self.player()["wrong"], {})
        self.assertEqual(list(self.player(timed=range(400))["wrong"].values()), list(FakeEngine.falls))

    def test_a_crash_is_found_and_its_engine_ended(self):
        FakeEngine.crash = 123
        found = self.player(timed=range(400))
        self.assertEqual(found["wrong"], {"the engine ended during sim.step, exit code -6": 122})
        self.assertTrue(FakeEngine.all[0].killed)

    def test_words_in_the_log_are_a_finding(self):
        FakeEngine.log = "warning: x"
        self.assertEqual(self.player()["wrong"], {"the log says: warning: x": 400})

    def test_slow_stretches(self):
        found = {"ends": [(10,), (25,), (40,)], "times": [1.0] * 50}
        self.assertEqual(demo.slow_stretches(found), (set(), 0))
        found["times"][9], found["times"][25] = 12.5, 13.0
        self.assertEqual(demo.slow_stretches(found), ({0, 25}, 40))
        found["times"][44] = 13.0
        self.assertEqual(demo.slow_stretches(found), ({0, 25, 40}, 50))

    def test_the_best_time_counts(self):
        found, again = ({"ends": [], "times": times, "back": set(), "wrong": wrong} for times, wrong in (([0.0, 13.0, 5.0], {"a": 9}), ([4.0, 11.0, 0.0], {"a": 7, "b": 8})))
        demo.add_repeat(found, again)
        self.assertEqual((found["times"], found["wrong"]), ([4.0, 11.0, 5.0], {"a": 7, "b": 8}))

    def test_without_times_the_target_stays_open(self):
        lines = self.players()
        self.assertEqual([one[:2] for one in lines], [("Wild players", True), ("Wild players", None)])
        self.assertIn("2 players of 400 ticks", lines[0][2])
        self.assertEqual(len(FakeEngine.all), 2)

    def test_all_plays_everyone_alone_once_more(self):
        FakeEngine.slow = {77: 14}
        lines = self.players(time_players="all")
        self.assertEqual([len(set(engine.steps)) > 1 for engine in FakeEngine.all], [True, True, False, False])
        self.assertTrue(any("--seed 1, from 'enter', 400 ticks timed alone: slowest 14.0 ms in tick 77. Above 12 ms: 14.0 ms in tick 77" in one[2] for one in lines))
        self.assertTrue(any("2 of 800 ticks above 12 ms" in one[2] for one in lines))
        self.assertEqual(lines[-1][1], None)
        self.assertNotIn(False, [one[1] for one in lines])

    def test_heavy_repeats_only_the_slow_stretches_alone(self):
        FakeEngine.slow = {77: 14}
        lines = self.players(time_players="heavy", players=1)
        whole, crowd, alone = FakeEngine.all
        self.assertEqual(set(crowd.steps), {1})
        self.assertGreater(len(set(alone.steps)), 1)
        end = sum(alone.steps)
        self.assertTrue(77 <= end < 77 + 30)
        counted = next(int(one[2].split()[0]) for one in lines if "players timed alone" in one[2])
        self.assertTrue(1 <= counted <= 30)
        self.assertTrue(any(f"the other {400 - counted} ticks were timed only beside other players" in one[2] for one in lines))

    def test_more_runs_repeat_only_players_with_a_slow_tick(self):
        self.players(time_players="all", runs=3)
        self.assertEqual(len(FakeEngine.all), 4)
        FakeEngine.all, FakeEngine.slow = [], {77: 14}
        self.players(time_players="all", runs=3)
        self.assertEqual(len(FakeEngine.all), 8)

    def target(self, **given):
        with patch.object(demo, "PLAYERS", 2), patch.object(demo, "LONG_TICKS", 500):
            return self.players(**{**dict(player_ticks=500, time_players="all"), **given})[-1]

    def test_only_the_whole_run_decides(self):
        self.assertEqual(self.target()[:2], ("Wild players", True))
        self.assertEqual(self.target(time_players="heavy")[1], True)
        for less in (dict(players=1), dict(player_ticks=499), dict(time_players=None)):
            with self.subTest(less=less):
                self.assertEqual(self.target(**less)[1], None)

    def test_what_fails_the_whole_run(self):
        for name, value, result in (("slow", {77: 12.5}, False), ("crash", 77, False), ("problems", {77: "x"}, False), ("falls", {77}, False)):
            with self.subTest(name=name), patch.object(FakeEngine, name, value):
                self.assertEqual(self.target()[1], result)

    def test_a_tick_that_goes_back_may_take_longer(self):
        FakeEngine.back = {77: 1005}
        for ms, result in ((16.5, True), (16.7, False)):
            with self.subTest(ms=ms), patch.object(FakeEngine, "slow", {77: ms}):
                self.assertEqual(self.target()[1], result)


if __name__ == "__main__":
    unittest.main()
