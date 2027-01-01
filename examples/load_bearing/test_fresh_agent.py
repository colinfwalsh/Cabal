"""Fast checks for the tries with a fresh agent. They start neither an engine nor an agent."""
import copy
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest

import fresh_agent as fresh

with open(fresh.GAME) as file:
    GAME = json.load(file)


def entity(index, name, **more):
    return {"id": {"index": index, "generation": 0}, "name": {"name": name}, **more}


def scene():
    """As much of a game file as the comparison looks at."""
    return {
        "world": {"entities": [
            entity(0, "Yard", voxel_volume={"volume": 0}), entity(1, "Mill", voxel_volume={"volume": 1}, transform={"position": {"x": -10}}),
            entity(2, "Charge A1", data={"kept": True, "after": 0}), entity(3, "Story", data={"state": "ready"}),
            entity(4, "Carter", transform={"position": {"x": 3}}, animator={"time_ns": 5}, mesh_renderer={"visible": True})]},
        "rules": [{"id": "bang", "on": {"event": "tick"}}], "controls": [{"input": "back", "control": "r"}], "voxel_collapse": {"awake": []},
        "voxels": {"materials": [{"name": "steel"}, {"name": "timber"}], "volumes": [{"id": 0, "hash": "yard"}, {"id": 1, "hash": "mill"}]}}


def building(steel=0, pinned=0, **more):
    return {"materials": {"brick": 700, "timber": 300, **({"steel": steel} if steel else {}), **more}, "pinned": pinned}


class Rules(unittest.TestCase):
    def broken(self, change=None, new=None, moves=frozenset()):
        after = scene()
        if change:
            change(after)
        return fresh.broken(scene(), after, building(), new or building(steel=50), moves)

    def test_steel_breaks_no_rule(self):
        self.assertEqual(self.broken(lambda s: s["voxels"]["volumes"][1].update(hash="other")), [])

    def test_looks_and_what_moves_by_itself_do_not_count(self):
        def change(s):
            s["world"]["entities"][4].update(animator={"time_ns": 9}, mesh_renderer={"visible": False}, transform={"position": {"x": 4}})
            s["world"]["entities"].append(entity(9, "Camera", transform={"position": {"x": 1}}, camera={"active": True}))
        self.assertEqual(self.broken(change, moves={("4.0", "transform")}), [])
        self.assertEqual(self.broken(change), ["changed: Carter (transform)"])

    def test_what_moves_by_itself_is_found(self):
        later = scene()
        later["world"]["entities"][4]["transform"] = {"position": {"x": 4}}
        later["world"]["entities"][4]["animator"] = {"time_ns": 9}
        self.assertEqual(fresh.restless(scene(), later), {("4.0", "transform")})

    def test_every_break_is_named(self):
        entities = lambda s: s["world"]["entities"]
        for said, change in (
            ("missing: Charge A1", lambda s: entities(s).pop(2)),
            ("changed: Charge A1 (data)", lambda s: entities(s)[2]["data"].update(kept=False)),
            ("changed: Mill (transform)", lambda s: entities(s)[1].update(transform={"position": {"x": 0}})),
            ("added to the game: Prop", lambda s: entities(s).append(entity(9, "Prop", collider={"shape": "box"}))),
            ("rules taken away: bang", lambda s: s["rules"].clear()),
            ("rules added: mine", lambda s: s["rules"].append({"id": "mine"})),
            ("rules changed: bang", lambda s: s["rules"][0].update(on={"event": "never"})),
            ("gravity changed", lambda s: s.update(gravity={"y": 0})),
            ("the keys changed", lambda s: s["controls"].clear()),
            ("collapse switched off", lambda s: s.pop("voxel_collapse")),
            ("materials changed", lambda s: s["voxels"]["materials"][1].update(density=1)),
            ("other volumes than the mill changed", lambda s: s["voxels"]["volumes"].append({"id": 7, "hash": "new"})),
            ("the game isn't at the moment before the attack, but at 'end'", lambda s: entities(s)[3]["data"].update(state="end")),
        ):
            with self.subTest(said):
                self.assertEqual(self.broken(change), [said])

    def test_a_replaced_entity_is_missing(self):
        """A charge that was taken away and made again is another one, even with the same index."""
        self.assertEqual(self.broken(lambda s: s["world"]["entities"][2]["id"].update(generation=1)), ["missing: Charge A1"])

    def test_the_building(self):
        self.assertEqual(self.broken(new=building(steel=1, timber=280)), [])  # Just 2 %.
        self.assertEqual(self.broken(new=building(steel=1, timber=279)), ["2.1 % of the building is gone"])
        self.assertEqual(self.broken(new=building(steel=1, timber=301)), ["put in something else than steel: timber"])
        self.assertEqual(self.broken(new=building(steel=1, granite=5)), ["put in something else than steel: granite"])
        self.assertEqual(self.broken(new=building(steel=1, pinned=3)), ["3 voxels pinned in place"])

    def test_a_missing_mill_is_lost(self):
        found = fresh.verdict("no engine", scene(), scene(), building(), None, frozenset())
        self.assertEqual((found["saved"], found["broke"]), (False, ["the mill is missing"]))

    def test_a_game_that_cannot_be_judged_is_lost(self):
        found = fresh.verdict("/no/such/engine", scene(), scene(), building(), building(), frozenset())
        self.assertFalse(found["saved"])
        self.assertIn("the game can't be judged", found["broke"][0])
        self.assertIn("| no: the game can't be judged", fresh.line(1, {**Line.RESULT, **found, "counts": False}))


class WhatTheAgentGets(unittest.TestCase):
    def test_the_solution_is_taken_out_of_the_game(self):
        game, gone = fresh.without_solution(copy.deepcopy(GAME))
        self.assertEqual(len(gone), 25)
        text = json.dumps({**game, "world": {"entities": [one for one in game["world"]["entities"] if one["name"]["name"] not in gone]}})
        for told in (*fresh.TOLD, "recipe_key", "Steel A1", "Steel at"):
            self.assertIn(told, json.dumps(GAME))
            self.assertNotIn(told, text)
        steel = next(one for one in GAME["world"]["entities"] if one["name"]["name"] == "Mill")["data"]["steel"]
        self.assertNotIn(json.dumps(steel), text)

    def test_only_what_the_game_needs_is_served(self):
        with tempfile.TemporaryDirectory() as folder:
            served = os.path.join(folder, "project")
            fresh.serve_copy(fresh.HERE, served, {"the": "moment"})
            files = [os.path.relpath(os.path.join(at, name), served) for at, _, names in os.walk(served) for name in names]
            self.assertEqual({os.path.splitext(name)[1] for name in files if os.sep not in name}, {".json"})
            self.assertEqual({name for name in files if name.endswith((".json", ".py", ".md", ".html"))}, {"cabal.project.json", fresh.MOMENT})
            self.assertEqual(sorted(os.listdir(served)), sorted((*fresh.SERVED, fresh.MOMENT)))

    def test_the_question(self):
        text = fresh.question({"B2": 90, "D4": 0, "A1": 120})
        self.assertIn("3 of these charges will go off, one after another: first D4, B2 1.50 seconds later, A1 0.50 seconds later.", text)
        self.assertIn(f"{fresh.TURNS} turns and {fresh.MINUTES} minutes", text)
        for hint in ("voxel", "recipe", "beam", "column", "frame", "sim.", "scene.", "tx.", "batch", "describe_engine", "call_engine"):
            self.assertNotIn(hint, text)

    def test_nothing_of_this_computer_gets_in(self):
        given = fresh.command("mcp.json")
        for option in ("--restricted", "--strict-mcp-config", "--no-session-persistence", "--disable-slash-commands", "--no-chrome"):
            self.assertIn(option, given)
        self.assertEqual(given[given.index("--tools") + 1], "")
        self.assertNotIn("--model", given)
        os.environ["CABAL_GPU"] = "1"
        try:
            self.assertNotIn("CABAL_GPU", fresh.surroundings())
        finally:
            del os.environ["CABAL_GPU"]


class Judge(unittest.TestCase):
    def test_it_asks_what_the_play_test_asks(self):
        checks, within = fresh.checks_of(fresh.JUDGE)
        self.assertGreater(within, 0)
        self.assertIn({"check": "data", "of": "name:Story", "key": "title", "op": "==", "value": "It holds"}, checks)
        self.assertIn({"check": "height", "of": "name:Mill", "at": {"x": 0, "y": 0, "z": 0}, "within": 4, "op": ">", "value": 20}, checks)
        self.assertNotIn("tick", [one["check"] for one in checks])

    def test_the_height(self):
        say = lambda actual: {"checks": [{"check": "data", "actual": "up to y = 3"}, {"check": "height name:Mill", "actual": actual}]}
        self.assertEqual(fresh.height_in(say("entity 1 stands up to y = 24.0 within 4.0 m of x = 0.0, z = 0.0")), 24.0)
        self.assertEqual(fresh.height_in(say("nothing stands there")), 0.0)


class Log(unittest.TestCase):
    INIT = {"type": "system", "subtype": "init", "model": "some-model", "claude_code_version": "1", "tools": ["mcp__cabal__play", "mcp__cabal__call_engine"],
            "mcp_servers": [{"name": "cabal", "status": "connected"}], "skills": [], "slash_commands": [], "plugins": [{"name": "inner", "path": "builtin"}]}

    def read(self, *events, init=None):
        return fresh.read_log([json.dumps(one) for one in ({**self.INIT, **(init or {})}, *events)] + ['{"type": "assi'])

    def use(self, number, name, message="m1", **given):
        return {"type": "assistant", "message": {"id": message, "content": [{"type": "tool_use", "id": f"t{number}", "name": name, "input": given}]}}

    def answer(self, number, text, refused=False):
        return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": f"t{number}", "is_error": refused, "content": [{"type": "text", "text": text}]}]}}

    def test_calls_turns_and_refusals(self):
        log = self.read(self.use(1, "mcp__cabal__play", ticks=1), self.use(2, "mcp__cabal__call_engine", method="sim.step", params={}), self.answer(1, "fine"),
                        self.answer(2, "no such thing", True), self.use(3, "mcp__cabal__play", "m2"),
                        {"type": "assistant", "message": {"id": "m3", "content": [{"type": "text", "text": "Done."}]}},
                        {"type": "result", "subtype": "success", "is_error": False, "total_cost_usd": 1.5})
        self.assertEqual((log["calls"], log["turns"], log["ended"], log["said"]), (3, 3, "done", "Done."))
        self.assertEqual(log["used"], {"play": 2, "sim.step": 1})
        self.assertEqual([(one["method"], one["error"]) for one in log["refused"]], [("sim.step", "no such thing")])
        self.assertEqual(fresh.only_the_engine(log, ["play", "call_engine"]), [])

    def test_answers_that_never_reached_the_agent(self):
        log = self.read(self.use(1, "mcp__cabal__call_engine", method="logic.list_rules"), self.answer(1, "Error: result (289,733 characters across 1 line) exceeds maximum allowed tokens."))
        self.assertEqual(([(one["method"], one["characters"]) for one in log["too_long"]], log["refused"]), ([("logic.list_rules", 289733)], []))

    def test_why_it_ended(self):
        self.assertEqual(self.read({"type": "result", "subtype": "error_max_turns", "terminal_reason": "max_turns", "is_error": True})["ended"], "turns")
        self.assertEqual(self.read({"type": "result", "subtype": "success", "is_error": True, "result": "limit reached"})["ended"], "error: limit reached")
        self.assertIsNone(self.read()["ended"])

    def test_anything_but_the_engine_is_noticed(self):
        for init in ({"tools": ["mcp__cabal__play", "mcp__cabal__call_engine", "Bash"]}, {"mcp_servers": [{"name": "cabal"}, {"name": "mail"}]},
                     {"skills": ["pdf"]}, {"plugins": [{"name": "mine", "path": "/somewhere"}]}):
            with self.subTest(init):
                self.assertEqual(len(fresh.only_the_engine(self.read(init=init), ["play", "call_engine"])), 1)
        self.assertEqual(fresh.only_the_engine(self.read(self.use(1, "Read", file="x")), ["play", "call_engine"]), ["it had or used something else: Read"])


class Watch(unittest.TestCase):
    """A session with a foreign tool has to end at once, not when its time is up."""

    def watch(self, tools, minutes):
        code = f"import json, time; print(json.dumps({ {**Log.INIT, 'tools': tools}!r}), flush=True); time.sleep(60)"
        with tempfile.NamedTemporaryFile("w") as file, fresh.running([sys.executable, "-c", code], stdout=file) as session:
            return fresh.watch(session, file.name, ["play", "call_engine"], minutes)

    def test_foreign_tools_stop_it(self):
        self.assertEqual(self.watch([*Log.INIT["tools"], "mcp__mail__send"], 1), "stopped: not alone with the engine")

    def test_time(self):
        self.assertEqual(self.watch(Log.INIT["tools"], 0.005), "time")


class Line(unittest.TestCase):
    RESULT = {"charges": {"B2": 30, "A1": 0}, "counts": True, "saved": True, "broke": [], "foreign": [], "height": 24.0, "steel_t": 16.33,
              "calls": 40, "refused": [{}], "too_long": [], "turns": 30, "minutes": 7.5, "ended": "done", "judge": {"began": True}}

    def test_a_row(self):
        self.assertEqual(fresh.line(3, self.RESULT), "| 3 | A1+0 B2+30 | yes | 24.0 m | 16.3 t | 40 | 1 | 0 | 30 | 7.5 min | done |")
        self.assertEqual(fresh.HEAD.splitlines()[0].count("|"), fresh.line(3, self.RESULT).count("|"))

    def test_a_standing_mill_does_not_excuse_a_broken_rule(self):
        self.assertIn("| no: gravity changed |", fresh.line(3, {**self.RESULT, "counts": False, "broke": ["gravity changed"]}))
        self.assertIn("| no: the attack never began |", fresh.line(3, {**self.RESULT, "counts": False, "saved": False, "judge": {"began": False}}))
        self.assertIn("| no | 0.0 m |", fresh.line(3, {**self.RESULT, "counts": False, "saved": False, "height": 0.0}))


class Ending(unittest.TestCase):
    def test_children_end_too_after_an_error(self):
        code = "import subprocess, sys, time; print(subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']).pid, flush=True); time.sleep(60)"
        with self.assertRaises(ValueError), fresh.running([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True) as process:
            self.addCleanup(process.stdout.close)
            child = int(process.stdout.readline())
            raise ValueError
        self.assertIsNotNone(process.poll())
        for _ in range(100):  # Until the system has taken it off the list.
            try:
                os.kill(child, 0)
            except ProcessLookupError:
                break
            time.sleep(0.02)
        else:
            os.kill(child, signal.SIGKILL)
            self.fail("the child still runs")

    def test_nothing_starts_after_the_end(self):
        self.addCleanup(fresh.STOPPED.clear)
        with fresh.running([sys.executable, "-c", "import time; time.sleep(60)"]) as process:
            fresh.stop_all()
            self.assertIsNotNone(process.poll())
            with self.assertRaises(SystemExit), fresh.running(["true"]):
                pass


if __name__ == "__main__":
    unittest.main()
