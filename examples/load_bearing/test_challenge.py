"""Fast checks for the offline challenge. No running engine required."""
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

import agent
import challenge


def result(n):
    r = agent.Result(agent.Idea(f"Trial {n}"))
    r.holds, r.reserve, r.tons = True, agent.RESERVE, n
    r.picture, r.hash = "picture", "hash"
    return r


class Challenge(unittest.TestCase):
    def setUp(self):
        self.results = [result(i) for i in range(16)]
        self.report = dict(results=self.results, same=True)
        self.end = dict(stage="over", result="holds", problems=[], failed=[])

    def test_winner_is_lightest_eligible_including_refinements(self):
        self.results[0].holds = False
        self.results[1].reserve -= 1
        self.results.extend([result(1.5), result(1.5)])
        self.assertEqual(challenge.verified(self.report, self.end)[1], 16)

    def test_no_false_verification(self):
        for broken in (dict(stage="asking"), dict(result="fell"), dict(problems=["rule"]), dict(failed=["worker"])):
            with self.subTest(broken), self.assertRaises(ValueError):
                challenge.verified(self.report, {**self.end, **broken})
        for broken in (dict(same=False), dict(results=self.results[:15]), dict(results=[])):
            with self.subTest(broken), self.assertRaises(ValueError):
                challenge.verified({**self.report, **broken}, self.end)
        self.results[-1].picture = ""
        with self.assertRaises(ValueError):
            challenge.verified(self.report, self.end)

    def test_post_labels_use_world_coordinates_not_candidate_order(self):
        plan = SimpleNamespace(low={"x": -10, "z": -10}, posts=[
            agent.Post(3.7, 3.7, 0.5, 0.5), agent.Post(16.3, 3.7, 0.5, 0.5)])
        charges = [{"name": "Charge A1", "position": {"x": 6.3, "z": -6.3}},
                   {"name": "Charge D1", "position": {"x": -6.3, "z": -6.3}}]
        with patch.object(agent, "find", return_value=charges):
            self.assertEqual(challenge.post_map(Mock(), plan), {(3.7, 3.7): "D1", (16.3, 3.7): "A1"})
            charges.pop()
            with self.assertRaises(ValueError):
                challenge.post_map(Mock(), plan)

    def test_preview_rolls_back_even_if_rendering_fails(self):
        played = Mock()
        played.press.return_value = []
        played.data.return_value = {"how": {}}
        self.results[1].recipe = {"steps": [{"do": "fill"}]}
        with patch.object(agent, "Plan", return_value=SimpleNamespace(building=5, posts=[])), \
                patch.object(agent, "find", return_value=[]), \
                patch.object(agent, "draw", side_effect=["ok", OSError("closed")]), self.assertRaises(OSError):
            challenge.previews(played, {}, self.results[:2])
        self.assertEqual(played.call.call_args_list, [
            call("tx.begin"), call("tx.rollback"), call("tx.begin"),
            call("voxel.edit", entity_id=5, recipe=self.results[1].recipe), call("tx.rollback")])

    def test_page_embeds_names_as_data(self):
        data = dict(name="</script><script>bad()</script>")
        page = challenge.page(data)
        payload = page.split('type="application/json">', 1)[1].split("</script>", 1)[0]
        self.assertEqual(data, json.loads(payload))
        self.assertNotIn("<", payload)


if __name__ == "__main__":
    unittest.main()
