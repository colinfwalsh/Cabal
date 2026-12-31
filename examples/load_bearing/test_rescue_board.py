"""Run with python3 -m unittest discover -s examples/load_bearing -p test_rescue_board.py."""

import unittest
from concurrent.futures import Future
from types import SimpleNamespace
from unittest.mock import patch

if __package__:
    from . import agent
else:
    import agent


def trial(name, tons, reserve=10, picture=True):
    result = agent.Result(agent.Idea(name, agent.column, [agent.Post(0, 0, 1, 1)]))
    result.holds, result.tons, result.reserve = reserve is not None, tons, reserve or 0
    result.picture = name if picture else ""
    return result


class Game:
    """Apply the board's RPC writes to panels 1..16 and picture frames 101..116."""
    name = "Test"

    def __init__(self):
        self.panels = {n: {} for n in range(1, 17)}
        self.frames = {100 + n: {} for n in self.panels}
        self.images = {}
        self.help, self.building = {}, {}
        self.on_save = lambda: None

    def call(self, method, **params):
        if method == "scene.save":
            self.on_save()
            return {"scene": {}}
        if method == "world.query":
            return {"matches": [{"entity_u64": int(params["name"])}]}
        if method == "ui.list_files":
            return {"images": [{"name": name, "path": ""} for name in self.images]}
        if method == "tx.batch":
            for call in params["calls"]:
                self.call(call["method"], **call["params"])
        elif method == "world.set_data":
            target = self.panels.get(params["entity_id"], self.help if params["entity_id"] == 0 else self.building)
            target[params["key"]] = params["value"]
        elif method == "world.set_component":
            target = self.frames if params["entity_id"] > 100 else self.panels
            target[params["entity_id"]].update(params["value"])
        elif method == "ui.give_image":
            self.images[params["name"]] = params["png_base64"]
        elif method == "ui.remove_image":
            del self.images[params["name"]]
        elif method == "world.get_data":
            return {"data": {"stage": "ready"}}
        elif method not in ("loom.claim_lease", "loom.release_lease"):
            raise AssertionError(method)


class Board(unittest.TestCase):
    def setUp(self):
        self.game = Game()
        self.helper = agent.Rescuer(self.game, "", "", say=lambda _: None)
        self.helper.wanted, self.helper.images = 0, {}
        self.slots = [{"entity_u64": n, "data": {"n": n, "picture": str(n + 100)}} for n in self.game.panels]
        self.how = {"building": "name:300", "recipe_key": "recipe"}

    def search(self, first, second=(), reverse=False, size=16):
        # Complete the same jobs in either order, without sleeps or worker threads.
        answers = iter([("hash", SimpleNamespace(blown=True)), *first, *second])

        def start(question, work):
            future = Future()
            future.set_result(next(answers))
            return future

        self.helper.workers = SimpleNamespace(count=2, start=start)

        def wait(work, *args):
            for future in reversed(list(work)) if reverse else work:
                yield future
                done = future.result()
                if done in first[:size]:
                    n = first.index(done) + 1
                    self.assertEqual(self.game.panels[n]["idea"], done.idea.name)

        with patch.object(self.helper, "wait", wait), \
                patch.object(agent, "first_round", return_value=[r.idea for r in first]), \
                patch.object(agent, "next_round", return_value=[r.idea for r in second]):
            _, _, results, best = self.helper.search(self.how, self.slots[:size])
        self.assertEqual(results, [*first, *second])
        marked = [p["idea"] for p in list(self.game.panels.values())[:size] if p.get("border")]
        self.assertEqual(marked, [best.idea.name] if best and size else [])
        return [p.get("idea") for p in list(self.game.panels.values())[:size]]

    def test_completion_order_changes_neither_positions_nor_winner(self):
        first = [trial(str(i), 10, None if i in (3, 9, 14) else 20) for i in range(1, 17)]
        second = [trial("lighter", 7), trial("tie", 7)]
        board = self.search(first, second)
        self.assertEqual(board, self.search(first, second, reverse=True))
        self.assertEqual([board[2], board[8], board[13]], ["3", "tie", "lighter"])

    def test_last_refinement_wins_even_with_one_or_no_falls(self):
        for falls in (1, 0):
            with self.subTest(falls=falls):
                first = [trial(str(i), 10, None if i < falls else 20) for i in range(16)]
                board = self.search(first, [trial("early", 8), trial("best", 6)])
                self.assertEqual(sum(name != str(i) for i, name in enumerate(board)), 1)

    def test_short_or_absent_board_keeps_the_choice(self):
        first = [trial("too little reserve", 1, 9), trial("winner", 4)]
        self.assertEqual(self.search(first, size=1), ["winner"])
        self.assertEqual(self.search(first, size=0), [])

    def test_use_a_vacancy_then_prefer_displacing_an_ineligible_design(self):
        first = [trial("low", 1, 9), trial("enough", 5)]
        second = [trial("better", 4)]
        self.assertEqual(self.search(first, second, size=3), ["low", "enough", "better"])
        first.append(trial("heaviest", 6))
        self.assertEqual(self.search(first, second, size=3), ["better", "enough", "heaviest"])
        self.assertEqual(self.game.images["rescue 1"], "better")

    def test_pictureless_replacement_hides_the_previous_frame(self):
        self.search([trial("fell", 4, None)], [trial("winner", 3, picture=False)], size=1)
        self.assertFalse(self.game.frames[101]["show"])
        self.assertEqual(self.game.frames[101]["image"], "")
        self.assertEqual(self.game.images, {})

    def test_retry_and_new_agent_start_with_empty_panels(self):
        self.game.images["other"] = "keep"
        for restart in (False, True):
            self.game.on_save = lambda: None
            self.search([trial("old", 2)])
            if restart:
                self.helper = agent.Rescuer(self.game, "", "", say=lambda _: None)
                self.helper.wanted, self.helper.images = 0, {}

            def check():
                panel = self.game.panels[1]
                self.assertEqual((panel["idea"], panel["result"], panel["border"]), ("", "", 0))
                self.assertFalse(self.game.frames[101]["show"])
                self.assertEqual(self.game.images, {"other": "keep"})

            self.game.on_save = check
            self.search([trial("fell", 5, None, False)])

    def test_explanation_counts_only_eligible_options(self):
        first = [trial("too little reserve", 1, 9), trial("winner", 4), trial("heavier", 5, 12)]
        plan = SimpleNamespace(building=300)
        self.helper.answer(self.how, plan, "hash", first, agent.lightest(first))
        says = self.game.help["says"]
        self.assertIn("lightest of 2", says)
        self.assertIn("at least 10%", says)
        self.assertIn("before and after", says)

    def test_explanation_when_no_design_qualifies_or_no_steel_is_needed(self):
        plan = SimpleNamespace(building=300)
        low = trial("too little reserve", 1, 9)
        self.assertFalse(self.helper.answer(self.how, plan, "hash", [low], None))
        self.assertIn("at least 10%", self.game.help["says"])
        bare = trial("No steel at all", 0)
        bare.idea = agent.Idea("No steel at all")
        self.assertTrue(self.helper.answer(self.how, plan, "hash", [bare], bare))
        self.assertIn("at least 10%", self.game.help["says"])
        self.assertEqual(self.game.building, {})


if __name__ == "__main__":
    unittest.main()
