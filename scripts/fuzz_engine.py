#!/usr/bin/env python3
"""Fuzzes the engine's JSON-RPC API over stdio.

    scripts/fuzz_engine.py build/cabal [--seconds 40] [--workers 4] [--seed 1] [--mode all]

The calls are generated from `engine.describe`, so a new method is covered without a change here.

  crash       any call, with ordinary and extreme values and broken game files: the engine must answer
              every one of them within a few seconds
  properties  what agents rely on: a refused call or a failed batch changes nothing, `tx.rollback` and a
              rewound `sim.expect` restore every hash, a saved game loads back the same, and a recording
              replays to the same state
  protocol    malformed, truncated and deeply nested messages

A failure is written to `--out` with the calls that lead to it. `--replay FILE` runs such a file again.
Exits with 1 when anything failed. The same seed generates the same calls, but how many of them run
depends on the machine.
"""
import argparse
import base64
import json
import os
import random
import re
import select
import struct
import subprocess
import sys
import tempfile
import threading
import time

ANSWER_WITHIN = 10.0
WORDS = ["Player", "Coin", "a", "b", "", "self", "other", "id:0", "id:1", "id:2", "name:Player", "tag:coin", "x",
         "move_x", "cube", "sphere", "score", "position.x", "transform.position.y", "light.intensity", "demo", "é漢"]
IDS = [0, 1, 2, 3, 4, 5, 99, 2**64 - 1]
LARGEST = {"u8": 2**8 - 1, "u16": 2**16 - 1, "u32": 2**32 - 1, "u64": 2**64 - 1, "i32": 2**31 - 1, "i64": 2**63 - 1}
OFTEN = {"world.spawn": 6, "sim.step": 10, "world.set_component": 5, "logic.add_rule": 3, "sim.expect": 3,
         "scene.save": 2, "scene.load": 4, "sim.start_recording": 2, "sim.stop_recording": 2, "sim.replay": 3,
         "sim.keep_states": 2, "sim.rewind": 4}


class Dead(Exception):
    """The engine crashed or didn't answer in time."""


class Engine:
    def __init__(self, binary, project=None):
        args = [binary, "serve"] + (["--project", project] if project else [])
        self.process = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.unread = b""

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.process.kill()
        self.process.communicate()

    def call(self, method, params):
        message = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        try:
            self.process.stdin.write(json.dumps(message).encode() + b"\n")
            self.process.stdin.flush()
        except BrokenPipeError:
            raise Dead(self.last_words()) from None
        deadline = time.monotonic() + ANSWER_WITHIN
        while b"\n" not in self.unread:
            ready, _, _ = select.select([self.process.stdout], [], [], max(0, deadline - time.monotonic()))
            if not ready:
                raise Dead(f"no answer within {ANSWER_WITHIN:.0f} s")
            chunk = os.read(self.process.stdout.fileno(), 1 << 20)
            if not chunk:
                raise Dead(self.last_words())
            self.unread += chunk
        line, self.unread = self.unread.split(b"\n", 1)
        return json.loads(line)

    def last_words(self):
        self.process.kill()
        return self.process.stderr.read().decode(errors="replace")[:600].strip() or "crashed without a message"

    def state(self):
        status = self.call("engine.status", {})["result"]
        stored = self.call("sim.list_states", {})["result"]
        return {**{k: v for k, v in status.items() if not k.startswith("active_tx")}, "stored_states": stored}


# --- The parameter notation of engine.describe ---

def tokens(text):
    out, at = [], 0
    while at < len(text):
        found = re.compile(r"\s+|'([^']*)'|\"([^\"]*)\"|\[([^\]]*)\]|([A-Za-z_]\w*)|(.)").match(text, at)
        at = found.end()
        if found.group(1) is not None or found.group(2) is not None:
            out.append(("literal", found.group(1) if found.group(1) is not None else found.group(2)))
        elif found.group(3) is not None:
            out.append(("range", found.group(3)))
        elif found.group(4):
            out.append(("word", found.group(4)))
        elif found.group(5):
            out.append((found.group(5), found.group(5)))
    return out


class Notation:
    def __init__(self, text):
        self.tokens, self.at = tokens(text), 0

    def peek(self):
        return self.tokens[self.at][0] if self.at < len(self.tokens) else None

    def next(self):
        self.at += 1
        return self.tokens[self.at - 1]

    def type(self):
        if self.peek() == "|":
            self.next()
        choices = [self.single()]
        while self.peek() == "|":
            self.next()
            choices.append(self.single())
        return choices[0] if len(choices) == 1 else ("union", choices)

    def single(self):
        kind, text = self.next()
        if kind == "literal":
            return ("literal", text)
        if kind == "{":
            fields = []
            while self.peek() != "}":
                if self.peek() == ",":
                    self.next()
                    continue
                name, optional = self.next()[1], False
                if self.peek() == "?":
                    self.next()
                    optional = True
                self.next()
                fields.append((name, optional, self.type()))
            self.next()
            return ("object", fields)
        if kind != "word":
            raise ValueError(f"unexpected {text!r} in the notation")
        if text in ("Vec", "Map"):
            self.next()
            item = self.type()
            if self.peek() == ",":
                self.next()
                item = self.type()
            self.next()
            return ("list" if text == "Vec" else "map", item)
        limits = self.next()[1] if self.peek() == "range" else ""
        if text in ("str", "bool", "json"):
            return (text,)
        if re.fullmatch(r"[uif]\d+", text):
            return ("number", text, limits)
        return ("named", text)


class Api:
    def __init__(self, binary, project):
        self.binary, self.project = binary, project
        with self.start() as engine:
            known = engine.call("engine.describe", {})["result"]
        self.methods = {m["name"]: Notation(m["params"]).type() for m in known["methods"]}
        self.types = {t["name"]: Notation(t["notation"]).type() for t in known["types"]}

    def start(self):
        return Engine(self.binary, self.project)


# --- Values ---

class Values:
    def __init__(self, api, rng, calm=0.0):
        self.api, self.rng, self.calm = api, rng, max(rng.random(), calm)
        self.saved = {}

    def params(self, method):
        made = self.value(self.api.methods[method])
        return made if isinstance(made, dict) else {}

    def number(self, kind, limits):
        rng, whole = self.rng, kind[0] != "f"
        if rng.random() < self.calm:
            value = rng.choice([0, 1, 2, 3, 5, 10] + ([] if whole else [0.5, 0.1]))
        else:
            largest = LARGEST.get(kind, 1e308)
            value = rng.choice([0, 1, largest, largest // 2 if whole else largest / 2, 64, 65, 1000, 100_000, 1_000_000]
                               + ([] if whole else [1e-300, 1e-9, 1e18]))
        if kind[0] != "u" and rng.random() < 0.4:
            value = -value
        if ".." in limits and rng.random() < 0.95:
            low, high = limits.split("..")
            value = max(value, float(low)) if low else value
            value = min(value, float(high)) if high else value
        return int(value) if whole else float(value)

    def value(self, shape, depth=0):
        rng, kind = self.rng, shape[0]
        if rng.random() < 0.004:
            return rng.choice([None, True, "x", -1, [], {}])
        if kind == "literal":
            return shape[1]
        if kind == "str":
            return rng.choice(WORDS) if rng.random() < 0.97 else "z" * rng.choice([300, 5000, 70_000])
        if kind == "bool":
            return rng.random() < 0.5
        if kind == "json":
            return rng.choice([None, 1, -1.5, "x", [1, 2], {"hp": 5, "deep": {"k": [1]}}, {"score": 1e308}])
        if kind == "number":
            return self.number(shape[1], shape[2])
        if kind == "list":
            count = 0 if depth > 5 else rng.choice([0, 1, 1, 2, 3]) if rng.random() < 0.97 else rng.choice([40, 300])
            return [self.value(shape[1], depth + 1) for _ in range(count)]
        if kind == "map":
            return {rng.choice(WORDS): self.value(shape[1], depth + 1) for _ in range(rng.choice([0, 1, 2]))}
        if kind == "union":
            return self.value(rng.choice(shape[1]), depth + 1)
        if kind == "named":
            return self.value(self.api.types[shape[1]], depth + 1) if shape[1] in self.api.types else 0
        fields = [name for name, _, _ in shape[1]]
        made = {}
        for name, optional, field in shape[1]:
            if optional and rng.random() < (0.97 if depth > 5 else 0.9 if name == "agent" else 0.55):
                continue
            made[name] = self.field(name, field, fields, depth)
        return made

    def field(self, name, shape, siblings, depth):
        """Values that make a call likely to get past the first check."""
        rng = self.rng
        if name in ("ticks", "within_ticks"):
            return rng.choice([0, 1, 2, 5, 30])
        if name in ("width", "height"):
            return rng.choice([0, 1, 2, 16, 33, 64, 2**32 - 1])
        if name.endswith("entity_id") or (name in ("entity_u64", "id") and shape[0] == "number"):
            return rng.choice(IDS)
        if name in ("agent", "tree_name", "item_id") or (name == "name" and "nodes" in siblings):
            return rng.choice(["a", "b"])
        if name == "path" and shape[0] == "str":
            return rng.choice(["games/a.json", "games/b.json", "../a.json", "/etc/hosts", "", "a/../../b", "games"])
        if name == "glb_base64":
            return self.model()
        if name in ("scene", "recording") and shape[0] == "json":
            document = json.loads(self.saved.get(name, "{}"))
            for _ in range(rng.choice([0, 0, 1, 1, 2, 5])):
                self.damage(document)
            return document
        return self.value(shape, depth + 1)

    def damage(self, document):
        """Changes one random place in a JSON document."""
        rng, holder, key, here = self.rng, None, None, document
        while isinstance(here, (dict, list)) and here and (holder is None or rng.random() < 0.93):
            holder, key = here, rng.choice(list(here)) if isinstance(here, dict) else rng.randrange(len(here))
            here = holder[key]
        if holder is None:
            return
        if isinstance(here, bool):
            holder[key] = not here
        elif isinstance(here, (int, float)):
            holder[key] = rng.choice([0, 1, -1, 2**64 - 1, 2**53 - 1, 2**53, 2**32 - 1, 1e308, -1e308, here + 1, 0.5])
        elif isinstance(here, list):
            holder[key] = rng.choice([[], here + here, here[:1], here[::-1], here * 50 if len(here) < 5 else here])
        elif isinstance(here, str):
            holder[key] = rng.choice(WORDS)
        elif rng.random() < 0.5:
            del holder[key]
        else:
            holder[key] = rng.choice([None, 0, "x", [], {}])

    def model(self):
        rng = self.rng
        count = rng.choice([3, 3, 4, 30])
        points = b"".join(struct.pack("<fff", *(rng.uniform(-2, 2) for _ in range(3))) for _ in range(count))
        corners = b"".join(struct.pack("<H", rng.randrange(count)) for _ in range(rng.choice([6, 30])))
        document = {
            "asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}],
            "nodes": [{"mesh": 0, "scale": [2, 2, 2]}],
            "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}],
            "buffers": [{"byteLength": len(points) + len(corners)}],
            "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(points)},
                            {"buffer": 0, "byteOffset": len(points), "byteLength": len(corners)}],
            "accessors": [{"bufferView": 0, "componentType": 5126, "count": count, "type": "VEC3"},
                          {"bufferView": 1, "componentType": 5123, "count": len(corners) // 2, "type": "SCALAR"}],
        }
        for _ in range(rng.choice([0, 0, 1, 2, 4])):
            self.damage(document)
        text, binary = json.dumps(document).encode(), points + corners
        text += b" " * (-len(text) % 4)
        whole = bytearray(struct.pack("<III", 0x46546C67, 2, 28 + len(text) + len(binary))
                          + struct.pack("<II", len(text), 0x4E4F534A) + text
                          + struct.pack("<II", len(binary), 0x004E4942) + binary)
        if rng.random() < 0.2:
            whole[rng.randrange(len(whole))] = rng.randrange(256)
        if rng.random() < 0.05:
            del whole[rng.randrange(len(whole)):]
        return base64.b64encode(bytes(whole)).decode()


# --- Runs ---

class Report:
    def __init__(self, folder):
        self.folder, self.lock, self.counts, self.failures = folder, threading.Lock(), {}, {}

    def count(self, what, by=1):
        with self.lock:
            self.counts[what] = self.counts.get(what, 0) + by

    def failure(self, kind, calls, why):
        with self.lock:
            seen = self.failures[kind] = self.failures.get(kind, 0) + 1
            if seen > 3:
                return
            os.makedirs(self.folder, exist_ok=True)
            path = os.path.join(self.folder, f"{kind}-{seen}.json")
            with open(path, "w") as file:
                json.dump({"kind": kind, "why": why, "calls": calls}, file)
            print(f"FAILED {kind}: {str(why)[:400]}\n  {len(calls)} calls in {path}", flush=True)


def shorten(api, calls):
    """Leaves out calls that the crash doesn't need."""
    def crashes(some):
        with api.start() as engine:
            try:
                for method, params in some:
                    engine.call(method, params)
            except Dead:
                return True
        return False

    deadline, step = time.monotonic() + 30, max(1, len(calls) // 2)
    while step and time.monotonic() < deadline:
        at = 0
        while at < len(calls) - 1 and time.monotonic() < deadline:
            fewer = calls[:at] + calls[min(at + step, len(calls) - 1):]
            if crashes(fewer):
                calls = fewer
            else:
                at += step
        step //= 2
    return calls


def crash_run(api, rng, report, until):
    values, calls = Values(api, rng), []
    names = rng.sample(list(api.methods), rng.choice([6, 15, 40, len(api.methods)]))
    pool = [n for n in names + ["world.spawn", "sim.step", "world.set_component"] for _ in range(OFTEN.get(n, 1))]
    with api.start() as engine:
        for _ in range(250):
            if time.monotonic() > until:
                break
            method = rng.choice(pool)
            calls.append((method, values.params(method)))
            try:
                answer = engine.call(*calls[-1])
            except Dead as why:
                report.failure("crash", shorten(api, calls), f"{method}: {why}")
                break
            report.count("calls")
            if "result" in answer:
                report.count("accepted")
                if method == "scene.save":
                    values.saved["scene"] = json.dumps(answer["result"]["scene"])
                if method == "sim.stop_recording":
                    values.saved["recording"] = json.dumps(answer["result"])


class Violation(Exception):
    def __init__(self, kind, why):
        super().__init__(kind)
        self.kind, self.why = kind, why


def changed(before, after):
    return {k: (v, after.get(k)) for k, v in before.items() if v != after.get(k)}


class PropertyRun:
    def __init__(self, api, rng, report, engine):
        self.rng, self.report, self.engine, self.calls = rng, report, engine, []
        self.values = Values(api, rng, calm=0.7)
        skip = ("tx.", "scene.", "engine.", "loom.", "project.", "sim.start_recording", "sim.stop_recording", "sim.replay")
        self.pool = rng.sample([m for m in api.methods if not m.startswith(skip)], rng.choice([5, 12, 30]))
        self.pool += ["world.spawn"] * 4 + ["world.set_component"] * 4 + ["sim.step"] * 2 + ["logic.add_rule"] * 2

    def do(self, method, params=None):
        params = self.values.params(method) if params is None else params
        self.calls.append((method, params))
        self.report.count("calls")
        return self.engine.call(method, params)

    def some_calls(self):
        for _ in range(self.rng.choice([1, 4, 12])):
            method, check = self.rng.choice(self.pool), self.rng.random() < 0.5
            before = self.engine.state() if check else None
            answer = self.do(method)
            if check and "error" in answer:
                self.same(before, f"refused-{method}-changed-something", answer["error"]["message"])

    def same(self, before, kind, detail=""):
        after = self.engine.state()
        if before != after:
            raise Violation(kind, {"changed": changed(before, after), "detail": detail})

    def needed(self, answer, kind):
        if "error" in answer:
            raise Violation(kind, answer["error"])
        return answer["result"]

    def rollback(self):
        before = self.engine.state()
        self.needed(self.do("tx.begin", {}), "tx-refused")
        self.some_calls()
        self.needed(self.do("tx.rollback", {}), "rollback-refused")
        self.same(before, "rollback-left-something")

    def save_and_load(self):
        saved = self.needed(self.do("scene.save", {}), "save-refused")["scene"]
        before = self.engine.state()
        self.needed(self.do("scene.load", {"scene": saved}), "saved-game-refused")
        again = self.needed(self.do("scene.save", {}), "save-refused")["scene"]
        if saved != again:
            raise Violation("loaded-game-differs", [k for k in saved if saved[k] != again.get(k)])
        if self.engine.state()["world_hash"] != before["world_hash"]:
            raise Violation("loaded-game-differs", "world_hash")

    def record_and_replay(self):
        self.needed(self.do("sim.start_recording", {}), "recording-refused")
        self.some_calls()
        recording = self.needed(self.do("sim.stop_recording", {}), "recording-refused")
        before = self.engine.state()
        outcome = self.needed(self.do("sim.replay", {"recording": recording}), "replay-refused")
        if not outcome["ok"]:
            raise Violation("replay-diverged", outcome)
        self.same(before, "replay-changed-the-game")

    def rewound_expect(self):
        before = self.engine.state()
        self.do("sim.expect", {**self.values.params("sim.expect"), "agent": None, "rewind": True})
        self.same(before, "expect-left-something")

    def went_back(self):
        """Going back brings the old game back, and playing on from there gives the same game again."""
        self.needed(self.do("sim.keep_states", {"every": self.rng.choice([1, 7, 30])}), "keeping-states-refused")
        before, start = self.engine.state(), len(self.calls)
        first = self.do("sim.step", {"ticks": 40})
        self.some_calls()
        if any(method in ("sim.keep_states", "sim.rewind") for method, _ in self.calls[start:]):
            return  # the state that was stored at the start may be another one by now, or gone
        if before["tick"] not in [one["tick"] for one in self.engine.state()["stored_states"]["states"]]:
            return  # more than 900 ticks ago
        self.needed(self.do("sim.rewind", {"tick": before["tick"]}), "rewind-refused")
        after = self.engine.state()
        after["stored_states"] = before["stored_states"]  # later ones stay until the game goes on
        if before != after:
            raise Violation("rewind-left-something", changed(before, after))
        second = self.do("sim.step", {"ticks": 40})
        if first.get("result") != second.get("result"):
            raise Violation("rewound-game-differs", [first, second])

    def failed_batch(self):
        before = self.engine.state()
        methods = self.rng.sample([m for m in self.pool if m != "sim.step"], 3)
        calls = [{"method": m, "params": self.values.params(m)} for m in methods]
        calls.append({"method": "world.despawn", "params": {"entity_id": 987_654}})
        if "error" in self.do("tx.batch", {"calls": calls}):
            self.same(before, "failed-batch-left-something")


def property_run(api, rng, report, until):
    with api.start() as engine:
        run = PropertyRun(api, rng, report, engine)
        checks = [run.rollback, run.save_and_load, run.record_and_replay, run.rewound_expect, run.failed_batch,
                  run.went_back]
        try:
            while len(run.calls) < 160 and time.monotonic() < until:
                run.some_calls()
                rng.choice(checks)()
                report.count("property checks")
        except Violation as found:
            report.failure(found.kind, run.calls, found.why)
        except Dead as why:
            report.failure("crash", run.calls, str(why))


def message(method, params):
    return b'{"jsonrpc":"2.0","id":1,"method":"' + method + b'","params":' + params + b"}"


def protocol_messages(rng):
    for depth in (100, 20_000, 1_000_000):
        nested = b"[" * depth + b"]" * depth
        yield f"nested {depth}", [nested, b"[" * depth, message(b"world.spawn", b'{"name":"x","data":{"k":' + nested + b"}}"),
                                  message(b"scene.save", b"{}")]
    yield "not JSON", [b"", b"  ", b"[]", b"{}", b"null", b'"x"', b"[1,2]", b'{"id":{}}', b"\x00\x01", b"\xef\xbb\xbf{}",
                       b'{"jsonrpc":"2.0","id":1,"method":"\xff\xfe"}']
    yield "numbers", [message(b"world.spawn", b'{"name":"x","position":{"x":1e999,"y":0,"z":0}}'),
                      b'{"jsonrpc":"2.0","id":1e400,"method":"engine.status"}']
    yield "surrogates", [message(b"world.spawn", rb'{"name":"\ud800 \udc00\ud800 \u0000"}'), message(b"scene.save", b"{}")]
    yield "long batch", [b"[" + b",".join([message(b"engine.status", b"{}")] * 5000) + b"]"]
    yield "long text", [message(b"world.spawn", b'{"name":"' + b"a" * 20_000_000 + b'"}')]
    sound = [message(b"world.spawn", b'{"name":"x","components":{"collider":{}},"data":{"a":[1,{"b":null}]}}'),
             message(b"tools/call", b'{"name":"play","arguments":{"ticks":3}}')]
    for i in range(6):
        damaged = []
        for _ in range(3000):
            text = bytearray(rng.choice(sound))
            for _ in range(rng.choice([1, 1, 2, 8])):
                at = rng.randrange(len(text))
                text[at:at + rng.randrange(3)] = bytes(rng.choice(range(11, 256)) for _ in range(rng.randrange(3)))
                text = text or bytearray(b"x")
            damaged.append(bytes(text))
        yield f"damaged {i}", damaged


def protocol_run(api, rng, report):
    for name, lines in protocol_messages(rng):
        for command, probe in (("serve", b"engine.status"), ("mcp", b"ping")):
            last = b'{"jsonrpc":"2.0","id":"last","method":"' + probe + b'"}\n'
            try:
                done = subprocess.run([api.binary, command], input=b"\n".join(lines) + b"\n" + last,
                                      capture_output=True, timeout=60)
                why = "" if done.returncode == 0 and b'"last"' in done.stdout else done.stderr[-400:].decode(errors="replace")
                failed = bool(why) or done.returncode != 0 or b'"last"' not in done.stdout
            except subprocess.TimeoutExpired:
                failed, why = True, "no answer within 60 s"
            report.count("protocol checks")
            if failed:
                report.failure("protocol", [], f"{command}, {name}: {why}")


def replay(api, path):
    with open(path) as file:
        found = json.load(file)
    print(f"{found['kind']}: {str(found['why'])[:600]}")
    with api.start() as engine:
        for method, params in found["calls"]:
            print(f"> {method} {json.dumps(params)[:300]}")
            print(f"  {json.dumps(engine.call(method, params))[:300]}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("binary")
    parser.add_argument("--seconds", type=float, default=40)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--seed", default="1")
    parser.add_argument("--mode", choices=["all", "crash", "properties", "protocol"], default="all")
    parser.add_argument("--out", default=os.path.join("build", "fuzz"))
    parser.add_argument("--replay", metavar="FILE")
    given = parser.parse_args()

    with tempfile.TemporaryDirectory() as project:
        api, report = Api(os.path.abspath(given.binary), project), Report(given.out)
        if given.replay:
            try:
                replay(api, given.replay)
            except Dead as why:
                print(f"  CRASHED: {why}")
                return 1
            return 0
        until, runs = time.monotonic() + given.seconds, []
        if given.mode in ("all", "crash"):
            runs.append(crash_run)
        if given.mode in ("all", "properties"):
            runs.append(property_run)

        def work(worker):
            turn = 0
            while time.monotonic() < until:
                turn += 1
                kind = runs[(worker + turn) % len(runs)]
                kind(api, random.Random(f"{given.seed}-{worker}-{turn}"), report, until)

        threads = [threading.Thread(target=work, args=(w,)) for w in range(given.workers)] if runs else []
        for thread in threads:
            thread.start()
        if given.mode in ("all", "protocol"):
            protocol_run(api, random.Random(given.seed), report)
        for thread in threads:
            thread.join()
    print(", ".join(f"{count} {what}" for what, count in sorted(report.counts.items())))
    print(f"FAILED: {report.failures}" if report.failures else "ok")
    return 1 if report.failures else 0


if __name__ == "__main__":
    sys.exit(main())
