#!/usr/bin/env python3
"""End-to-end checks of the `cabal` program: the commands, MCP over stdio, and several agents over HTTP.

    scripts/smoke_test.py build/cabal_cli
"""
import http.client
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
from with_input import run_with_input  # noqa: E402

BINARY = ""
EXAMPLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "orb_run")
RUIN = os.path.join(os.path.dirname(EXAMPLE), "powder_house")
MILL = os.path.join(os.path.dirname(EXAMPLE), "mill")
LOAD_BEARING = os.path.join(os.path.dirname(EXAMPLE), "load_bearing")
WALKER = os.path.join(os.path.dirname(EXAMPLE), "walker")
MILLHANDS = os.path.join(os.path.dirname(EXAMPLE), "millhands")
MCP_VERSION = "2026-07-28"
META = {"io.modelcontextprotocol/protocolVersion": MCP_VERSION, "io.modelcontextprotocol/clientCapabilities": {}}
FLOOR = {"name": "Floor", "position": {"x": 0, "y": -0.5, "z": 0},
         "components": {"collider": {"shape": {"Box": {"half_extents": {"x": 10, "y": 0.5, "z": 10}}}}}}
BALL = {"name": "Ball", "position": {"x": 0, "y": 3, "z": 0},
        "components": {"mesh_renderer": {"mesh_asset": "sphere"}, "rigid_body": {},
                       "collider": {"shape": {"Sphere": {"radius": 0.5}}}}}


def environment(**more):
    return {**{k: v for k, v in os.environ.items() if k != "CABAL_TOKEN"}, **more}


def cabal(*args, stdin="", timeout=60):
    return run_with_input([BINARY, *args], stdin, text=True, timeout=timeout, env=environment())


def tool_call(number, name, arguments):
    return {"jsonrpc": "2.0", "id": number, "method": "tools/call",
            "params": {"_meta": META, "name": name, "arguments": arguments}}


class Commands(unittest.TestCase):
    def test_describe_lists_the_methods(self):
        known = json.loads(cabal("describe").stdout)
        self.assertEqual(known["method_count"], len(known["methods"]))
        self.assertGreater(known["method_count"], 100)

    def test_a_wrong_command_exits_with_2(self):
        self.assertEqual(cabal("bogus").returncode, 2)

    def test_a_refused_call_exits_with_1_and_says_why(self):
        done = cabal("call", "world.spawn", '{"nam":"x"}')
        self.assertEqual(done.returncode, 1)
        self.assertIn("nam", done.stdout + done.stderr)

    def test_the_examples_pass_their_tests(self):
        for folder in (EXAMPLE, RUIN, MILL, LOAD_BEARING, WALKER, MILLHANDS):
            # Load-bearing takes about 25 seconds. The limit is for a game that hangs, not for a busy computer.
            done = cabal("test", "--project", folder, timeout=240)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_the_people_of_the_mill_work_in_another_game(self):
        done = subprocess.run([sys.executable, os.path.join(MILLHANDS, "small_game.py"), os.path.abspath(BINARY)],
                              capture_output=True, text=True, timeout=240, env=environment())
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_a_folder_without_tests_fails(self):
        with tempfile.TemporaryDirectory() as empty:
            self.assertEqual(cabal("test", "--project", empty).returncode, 1)

    def test_a_screenshot_is_a_png(self):
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(EXAMPLE, "orb_run.game.json")) as game, \
                    open(os.path.join(folder, "g.game.json"), "w") as copy:
                copy.write(game.read())
            done = cabal("screenshot", "g.game.json", "shot.png", "--width", "160", "--height", "90", "--project", folder)
            self.assertEqual(done.returncode, 0, done.stderr)
            with open(os.path.join(folder, "shot.png"), "rb") as shot:
                self.assertTrue(shot.read().startswith(b"\x89PNG"))

    def test_the_tour_runs(self):
        done = cabal("demo")
        self.assertEqual(done.returncode, 0, done.stderr[-500:])


class McpOverStdio(unittest.TestCase):
    def test_an_agent_builds_and_checks_a_game(self):
        with tempfile.TemporaryDirectory() as folder:
            calls = [
                tool_call(1, "spawn_entities", {"entities": [FLOOR, BALL]}),
                tool_call(2, "expect", {"within_ticks": 240, "checks": [{"check": "grounded", "of": "name:Ball"}]}),
                tool_call(3, "save_game", {"path": "ball.game.json"}),
                tool_call(4, "save_game", {"path": "../outside.game.json"}),
            ]
            done = cabal("mcp", "--project", folder, stdin="".join(json.dumps(c) + "\n" for c in calls))
            answers = {a["id"]: a["result"] for a in map(json.loads, done.stdout.splitlines())}
            self.assertEqual([answers[n]["isError"] for n in (1, 2, 3, 4)], [False, False, False, True], answers)
            self.assertTrue(os.path.exists(os.path.join(folder, "ball.game.json")))

    def test_an_agent_goes_back_and_plays_on(self):
        calls = [("spawn_entities", {"entities": [FLOOR, BALL]})]
        calls += [("call_engine", {"method": method, "params": params}) for method, params in (
            ("sim.start_recording", {}), ("sim.keep_states", {"every": 30}), ("sim.step", {"ticks": 60}),
            ("sim.step", {"ticks": 40}), ("sim.rewind", {"tick": 45}), ("sim.rewind", {"tick": 60}),
            ("sim.step", {"ticks": 40}), ("sim.stop_recording", {}))]
        lines = "".join(json.dumps(tool_call(i, *call)) + "\n" for i, call in enumerate(calls))
        answers = {a["id"]: a["result"] for a in map(json.loads, cabal("mcp", stdin=lines).stdout.splitlines())}
        self.assertEqual([i for i in answers if answers[i]["isError"]], [5], answers)
        self.assertIn("30 and 60", json.dumps(answers[5]))
        result = {i: json.loads(answers[i]["content"][0]["text"]) for i in (3, 4, 6, 7, 8)}
        self.assertEqual(result[6]["world_hash"], result[3]["world_hash"])
        self.assertEqual(result[7], result[4])
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "back.json"), "w") as file:
                json.dump(result[8], file)
            done = cabal("replay", "--project", folder, "back.json")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


class Client:
    def __init__(self, port, token, agent=None):
        self.connection = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
        self.headers = {"Content-Type": "application/json", "Authorization": f"Bearer {token}"}
        if agent:
            self.headers["Cabal-Agent"] = agent

    def post(self, path, body, **headers):
        self.connection.request("POST", path, json.dumps(body), {**self.headers, **headers})
        response = self.connection.getresponse()
        text = response.read()
        return response.status, json.loads(text) if text else None

    def call(self, method, **params):
        _, answer = self.post("/rpc", {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
        return answer.get("result", answer.get("error"))

    def tool(self, name, **arguments):
        headers = {"MCP-Protocol-Version": MCP_VERSION, "Mcp-Method": "tools/call", "Mcp-Name": name}
        _, answer = self.post("/mcp", tool_call(1, name, arguments), **headers)
        return answer["result"]


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class AgentsOverHttp(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.port = free_port()
        self.server = subprocess.Popen([BINARY, "mcp", "--http", str(self.port), "--project", self.folder.name],
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=environment())
        self.token = self.server.stdout.readline().split()[1]
        deadline = time.monotonic() + 10
        while self.health() != 200:
            self.assertLess(time.monotonic(), deadline, "the server didn't start")
            time.sleep(0.02)

    def tearDown(self):
        self.server.kill()
        self.server.communicate()
        self.folder.cleanup()

    def health(self):
        try:
            connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            connection.request("GET", "/health")
            return connection.getresponse().status
        except OSError:
            return None

    def agent(self, name=None):
        return Client(self.port, self.token, name)

    def test_strangers_are_refused(self):
        self.assertEqual(Client(self.port, "wrong").post("/rpc", {})[0], 401)
        status, _ = self.agent().post("/rpc", {}, Origin="https://example.com")
        self.assertEqual(status, 403)
        status, _ = self.agent().post("/rpc", {}, Host="example.com")
        self.assertEqual(status, 403)

    def test_a_stranger_is_refused_before_the_body_arrives(self):
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as raw:
            raw.sendall(f"POST /rpc HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\n"
                        "Content-Type: application/json\r\nContent-Length: 90000000\r\n\r\n".encode())
            self.assertTrue(raw.recv(200).startswith(b"HTTP/1.1 401"))

    def test_an_oversized_body_is_refused(self):
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as raw:
            raw.sendall(f"POST /rpc HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nAuthorization: Bearer {self.token}\r\n"
                        "Content-Type: application/json\r\nContent-Length: 900000000\r\n\r\n".encode())
            self.assertTrue(raw.recv(200).startswith(b"HTTP/1.1 413"))

    def test_eight_agents_at_once(self):
        made = []

        def work(number):
            agent = self.agent(f"agent{number}")
            made.extend(agent.call("world.spawn", name=f"{number}-{i}")["entity_u64"] for i in range(200))

        threads = [threading.Thread(target=work, args=(n,)) for n in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(len(set(made)), 1600)
        self.assertEqual(self.agent().call("engine.status")["entity_count"], 1600)

    def test_an_open_transaction_keeps_others_from_writing(self):
        ana, bo = self.agent("ana"), self.agent("bo")
        ana.call("tx.begin", label="work")
        refused = bo.call("world.spawn", name="x")
        self.assertEqual(refused["code"], -32005)
        self.assertIn("ana", refused["message"])
        ana.call("tx.rollback")
        self.assertIn("entity_u64", bo.call("world.spawn", name="x"))

    def test_mcp_tools(self):
        agent = self.agent("ana")
        self.assertFalse(agent.tool("spawn_entities", entities=[FLOOR, BALL])["isError"])
        shot = agent.tool("screenshot", width=160, height=90)
        self.assertIn("image", [part["type"] for part in shot["content"]])

    def test_an_agent_builds_and_breaks_a_house(self):
        """Voxels from the first call to the replay of a file, with what `engine.describe` says and nothing else."""
        client = self.agent()

        def engine(method, /, **params):
            answer = client.tool("call_engine", method=method, params=params)
            self.assertFalse(answer["isError"], (method, answer))
            return json.loads(answer["content"][0]["text"])

        def world():
            return engine("engine.status")["world_hash"]

        text = engine("engine.describe", method="voxel.create")["methods"][0]["description"]
        recipe, _ = json.JSONDecoder().raw_decode(text[text.index('{"params"'):])
        engine("voxel.set_material", name="brick", density_kg_m3=1900, hardness=150)
        engine("sim.keep_states", every=10)
        engine("sim.start_recording")
        hut = engine("voxel.create", name="Hut", size={"x": 6.4, "y": 3.2, "z": 6.4}, recipe=recipe)
        look = {"entity_id": hut["entity_u64"], "axis": "z", "at": 0.1}
        front = engine("voxel.slice", **look)["rows"]
        self.assertTrue(any("a..............a" in row for row in front), front)  # a window of 1.4 m
        built = world()

        blast = {"at": {"x": 1, "y": 0.5, "z": 0}, "radius": 5, "power": 1500}
        planned = engine("voxel.explode", dry_run=True, **blast)
        self.assertEqual(world(), built)
        engine("tx.begin")
        done = engine("voxel.explode", **blast)
        self.assertGreater(done["broken"], 100)
        self.assertGreater(done["pieces_total"], 0)
        for piece in done["pieces"]:
            self.assertEqual(engine("voxel.describe", entity_id=piece.pop("entity_id"))["voxels"], piece["voxels"])
        self.assertEqual({**planned, "dry_run": False}, done)
        engine("tx.rollback")
        self.assertEqual((world(), engine("voxel.slice", **look)["rows"]), (built, front))

        engine("sim.step", ticks=10)
        engine("voxel.explode", **blast)
        broken = engine("sim.step", ticks=10)["world_hash"]
        hole = engine("voxel.slice", **look)["rows"]
        self.assertNotEqual(hole, front)
        engine("sim.rewind", tick=10)
        self.assertEqual(engine("voxel.slice", **look)["rows"], front)
        engine("voxel.explode", **blast)
        self.assertEqual(engine("sim.step", ticks=10)["world_hash"], broken)

        engine("project.save_recording", path="blast.json")
        engine("project.save_game", path="ruin.json")
        engine("scene.clear")
        self.assertNotEqual(world(), broken)
        engine("project.load_game", path="ruin.json")
        self.assertEqual((world(), engine("voxel.slice", **look)["rows"]), (broken, hole))
        self.assertTrue(engine("project.replay", path="blast.json")["ok"])
        self.assertEqual(world(), broken)
        replayed = cabal("replay", "--project", self.folder.name, "blast.json")
        self.assertEqual(replayed.returncode, 0, replayed.stdout + replayed.stderr)

    def test_health_answers_while_a_long_call_runs(self):
        self.agent().tool("spawn_entities", entities=[FLOOR, BALL])
        long_call = threading.Thread(target=lambda: self.agent().call("sim.step", ticks=36000))
        long_call.start()
        self.assertEqual(self.health(), 200)
        long_call.join()

    @unittest.skipIf(os.name == "nt", "no SIGTERM")
    def test_sigterm_ends_it_quietly(self):
        self.server.send_signal(signal.SIGTERM)
        self.assertEqual(self.server.wait(10), 0)
        self.assertEqual(self.server.stderr.read(), "")

    def test_a_taken_port_is_a_clear_failure(self):
        done = cabal("serve", "--http", str(self.port))
        self.assertEqual(done.returncode, 1)
        self.assertIn("bind", done.stderr)

    def test_a_short_token_is_refused(self):
        done = subprocess.run([BINARY, "serve", "--http", str(free_port())], capture_output=True, text=True,
                              timeout=10, env=environment(CABAL_TOKEN="short"))
        self.assertEqual(done.returncode, 1)
        self.assertIn("at least 16", done.stderr)


@unittest.skipIf(os.name == "nt", "`cabal play` watches for SIGTERM")
class APersonAndAgents(unittest.TestCase):
    """`cabal play` without its pictures: the game runs by itself while agents call it."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        shutil.copy(os.path.join(MILL, "mill.game.json"), self.folder.name)
        self.port = free_port()
        self.token = "a-token-for-the-smoke-test"
        self.game = subprocess.Popen(
            [BINARY, "play", "mill.game.json", "--no-gpu", "--http", str(self.port), "--record", "played.json",
             "--press", "enter@30", "--volume", "0", "--project", self.folder.name],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=environment(CABAL_TOKEN=self.token))
        while "JSON-RPC" not in (line := self.game.stdout.readline()):
            self.assertNotEqual(line, "", self.game.poll())

    def tearDown(self):
        self.game.kill()
        self.game.communicate()
        self.folder.cleanup()

    def agent(self, name, token=None):
        return Client(self.port, token or self.token, name)

    def test_the_game_goes_on_while_agents_look_and_change_it(self):
        ann, ben = self.agent("ann"), self.agent("ben")
        self.assertEqual(self.agent("eve", "a-wrong-token-just-as-long").post("/rpc", {})[0], 401)
        start = ann.call("sim.player")["tick"]
        made = ann.call("world.spawn", **BALL)
        self.assertIn("id", made)
        # Two agents that never pause between two calls don't stop the game, and it doesn't stop them.
        calls = [0, 0]

        def keep_calling(who, client):
            end = time.monotonic() + 1.5
            while time.monotonic() < end:
                client.call("sim.player")
                calls[who] += 1

        threads = [threading.Thread(target=keep_calling, args=(i, c)) for i, c in enumerate((ann, ben))]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        now = ben.call("sim.player")["tick"]
        self.assertGreater(now - start, 30)
        self.assertGreater(min(calls), 15)
        # What the person did reaches the agent: `left` lets the ram go.
        self.assertIn("west", json.dumps(ben.call("sim.list_controls")))

        self.assertTrue(ann.call("sim.pause", paused=True)["paused"])
        still = ann.call("sim.player")["tick"]
        time.sleep(0.5)
        self.assertEqual(ann.call("sim.player")["tick"], still)
        ann.call("sim.step", ticks=5)
        self.assertEqual(ann.call("sim.player")["tick"], still + 5)
        ann.call("sim.pause", paused=False)
        time.sleep(0.2)
        self.assertGreater(ann.call("sim.player")["tick"], still + 5)

        self.game.send_signal(signal.SIGTERM)
        out, err = self.game.communicate(timeout=20)
        self.assertEqual(self.game.returncode, 0, out + err)
        report = json.loads(out.splitlines()[-1])
        sound = report["sound"]
        # Every tick went to the sound, also those that the agent stepped, and the paused game was silent.
        self.assertEqual(sound["ticks"] + sound["lost"], report["end_tick"], sound)
        self.assertEqual(report["end_tick"], report["ticks"] + 5)
        self.assertGreater(sound["rested_seconds"], 0.2)
        self.assertEqual(sound["peak_played"], 0)
        done = cabal("replay", "played.json", "--project", self.folder.name)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


class OneProgramHasTheGpu(unittest.TestCase):
    """The lock of `pkg/cabal_metal/native/turn.c`, with real programs and without a GPU."""
    OWNER = """
#include "turn.h"
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
int main(int n, char **a) {
    uint64_t waited;
    int turn = cabal_turn_take(a[1], (uint32_t)atoi(a[2]), &waited);
    printf("%s %llu\\n", turn < 0 ? "refused" : "mine", (unsigned long long)(waited / 1000000));
    fflush(stdout);
    if (turn >= 0) sleep(20);
    return 0;
}
"""

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)
        native = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pkg", "cabal_metal", "native")
        self.program = os.path.join(self.folder, "owner")
        with open(self.program + ".c", "w") as f:
            f.write(self.OWNER)
        subprocess.run(["cc", "-Wall", "-I", native, self.program + ".c", os.path.join(native, "turn.c"),
                        "-o", self.program], check=True, timeout=60)

    def start(self, seconds):
        p = subprocess.Popen([self.program, os.path.join(self.folder, "lock"), str(seconds)],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(p.communicate)
        self.addCleanup(p.kill)
        return p

    @unittest.skipIf(shutil.which("cc") is None, "needs a C compiler")
    def test_a_killed_owner_frees_it_for_the_one_that_waits(self):
        owner = self.start(1)
        self.assertEqual(owner.stdout.readline().split()[0], "mine")
        impatient = self.start(0)
        self.assertEqual(impatient.stdout.readline().split()[0], "refused")
        patient = self.start(10)
        self.assertIn("waiting for it to end", patient.stderr.readline())
        owner.kill()
        answer, waited_ms = patient.stdout.readline().split()
        self.assertEqual(answer, "mine")
        self.assertGreaterEqual(int(waited_ms), 1000)
        self.assertLess(int(waited_ms), 5000)


class PlayingWithoutAWindow(unittest.TestCase):
    def test_a_person_starts_the_game_from_its_menu_wins_and_the_recording_goes_the_same_way(self):
        with tempfile.TemporaryDirectory() as folder:
            shutil.copy(os.path.join(EXAMPLE, "orb_run.game.json"), folder)
            # Enter presses the button "Start", which has the focus. Before that, nothing moves.
            keys = ["w@2:8", "enter@10:11", "w@11:71", "a@71:136", "w@136:200"]
            done = cabal("play", "orb_run.game.json", "--no-gpu", "--volume", "0", "--ticks", "210", "--record", "r.json",
                         *[word for key in keys for word in ("--press", key)], "--project", folder)
            self.assertEqual(done.returncode, 0, done.stderr)
            played = json.loads(done.stdout)
            replayed = cabal("replay", "r.json", "--project", folder)
            self.assertEqual(replayed.returncode, 0, replayed.stdout + replayed.stderr)
            self.assertEqual(json.loads(replayed.stdout)["actual_hash"], played["end_hash"])
            with open(os.path.join(folder, "r.json")) as file:
                recording = json.load(file)
            self.assertEqual([c["method"] for c in recording["calls"]].count("ui.press"), 1)
            lines = [json.dumps({"jsonrpc": "2.0", "id": n, "method": method, "params": params}) for n, (method, params) in enumerate([
                ("sim.replay", {"recording": recording, "keep": True}), ("ui.tree", {})])]
            shown = [json.loads(line) for line in cabal("serve", stdin="\n".join(lines) + "\n").stdout.splitlines()]
            texts = {e["name"]: e.get("text") for e in shown[1]["result"]["elements"]}
            self.assertEqual(texts["Result"], "You win")
            self.assertRegex(texts["Final score"], r"^3 of 3 coins in 0:0[23]\.\d\d$")

    @unittest.skipIf(sys.platform == "darwin", "a Mac may have what a window needs")
    def test_a_computer_without_metal_plays_all_the_same_and_says_so(self):
        done = cabal("play", "orb_run.game.json", "--ticks", "10", "--volume", "0", "--project", EXAMPLE)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stderr.count("cabal: no window: "), 1, done.stderr)
        self.assertEqual(json.loads(done.stdout)["ticks"], 10)
        measured = cabal("play", "orb_run.game.json", "--bench", "b.json", "--volume", "0", "--project", EXAMPLE)
        self.assertEqual(measured.returncode, 1)
        self.assertIn("--no-gpu", measured.stderr)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    BINARY = os.path.abspath(sys.argv.pop(1))
    unittest.main(warnings="ignore")
