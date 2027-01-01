#!/usr/bin/env python3
"""Can a language model that has never seen the mill save it? Each try gives a fresh `claude -p` the engine's MCP tools and
nothing else, at the moment before the attack. Afterwards this script lets the charges go off, and the play test judges.

    examples/load_bearing/fresh_agent.py build/cabal_cli --check            # does the judge work? Uses no session
    examples/load_bearing/fresh_agent.py build/cabal_cli --pilot --out build/fresh_agent/pilot
    examples/load_bearing/fresh_agent.py build/cabal_cli --out build/fresh_agent/first        # the ten counted tries

FRESH_AGENT.md says what the agent gets, what was left out, and what counts as breaking the rules.
"""

import argparse
import concurrent.futures
import contextlib
import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True

import agent  # noqa: E402
import check_rescue  # noqa: E402

# Settled before the counted tries. Change them only for a new series, never within one.
SEEDS = (0, 3, 4, 5, 7, 8, 9, 11, 12, 13)  # The first ten whose attack brings down the mill without steel, at each of WAITS.
PILOT = 1000
TURNS = 150
MINUTES = 45
MAY_GO = 2  # Percent of the building's own voxels that may give way to steel or be missing.

GAME = os.path.join(HERE, "load_bearing.game.json")
JUDGE = os.path.join(HERE, "tests", "story.test.json")
SHOT = "7: with steel in it, the mill holds against the same charges"
MOMENT = "mill.game.json"  # What the prepared moment is called in the copy of the project.
TOOLS = "mcp__cabal__"
WAITS = (0, 7, 100)  # Ticks before the attack, with which a seed has to bring down the mill. The damage depends on the tick.
WATCHED = 3000  # Ticks in which the script finds out what moves by itself.
AT_ONCE = 4  # Engines that the checks without a session keep busy. Each has one thread.

TASK = """\
You are connected to a running game through the tools of Cabal, a game engine. You have no other tools, and nobody answers questions while you work. The engine describes itself: begin there.

The game is called Load-bearing. In it stands the Mill, an old brick building with four storeys of timber floors and a brick tower in its middle. Sixteen timber posts carry it on the ground floor. They stand in four rows, A to D, of four, 1 to 4, and there is a charge at each of them. {count} of these charges will go off, one after another: {charges}.

If nobody does anything, the mill comes down. The game stands at the moment before the attack and waits. The attack begins when a player presses the key R.

Your task: put steel into the mill, so that it survives this attack.

The mill is saved if, ten seconds after the last charge, its tower still stands more than 20 metres high and the corner at post A1, with the loft on top, hasn't broken off. The game decides that by itself.

The rules:
- Put in as much steel as you like, wherever you like. It has to become part of the mill itself. Objects beside it don't count.
- Use the steel that the game already has. Don't change any material.
- The mill stays as it is otherwise. Where steel goes in, it may take the place of what was there, and mistakes happen, but at most {may_go} percent of the building may be gone in the end.
- Don't touch the charges, the rules of the game, gravity or the physics, and pin nothing in place. Add nothing else to the game.
- You may try out whatever you like, the attack too. But what counts is the game as you leave it: at the moment before the attack, with your steel in the mill and without anything that you only needed for a test. The same moment, without steel, is in the project as {moment}.

You have at most {turns} turns and {minutes} minutes. When you stop, somebody presses R, and the game as you left it decides. What you say about it isn't counted.
"""


# What the agent is given.

TOLD = {  # Lines of the game that say where the fixed frame goes.
    "Blue steel goes in beside each post that was orange or red.": "Steel goes in.",
    "Where a post is gone, the steel carries what it carried": "",
}
FIXED = re.compile(r"Steel (at )?[A-D][1-4]( \d)?$")  # The measuring points and labels at the posts of the fixed frame.
NOTHING = {"steps": [{"do": "unfix", "box": {"min": {"x": 0, "y": 25.5, "z": 0}, "size": {"x": 0.1, "y": 0.1, "z": 0.1}}}]}  # Builds nothing: an empty recipe is refused.
SERVED = ("cabal.project.json", "figures", "models", "sounds", "textures")


def without_solution(game):
    """A copy of the game file that doesn't say where steel helps. Returns it with the names of what has to go after loading."""
    def retold(value):
        if isinstance(value, dict):
            return {key: retold(one) for key, one in value.items()}
        if isinstance(value, list):
            return [retold(one) for one in value]
        return TOLD.get(value, value) if isinstance(value, str) else value

    game = retold(game)
    for one in game["world"]["entities"]:
        if one["name"]["name"] == "Mill":
            one["data"]["steel"] = NOTHING
        if one["name"]["name"] == "Help":
            del one["data"]["how"]
    return game, [one["name"]["name"] for one in game["world"]["entities"] if FIXED.match(one["name"]["name"])]


def serve_copy(project, folder, scene):
    """The project as the agent may see it: what the game needs to run, and the moment before the attack."""
    os.mkdir(folder)
    for name in SERVED:
        source = os.path.join(project, name)
        (shutil.copytree if os.path.isdir(source) else shutil.copy)(source, os.path.join(folder, name))
    with open(os.path.join(folder, MOMENT), "w") as file:
        json.dump(scene, file)


def question(charges):
    """`charges` says for each place how many ticks after the first one its charge goes off."""
    order, said, before = sorted(charges, key=charges.get), [], 0
    for place in order:
        later = (charges[place] - before) / 60
        said.append(f"{place} {later:.2f} seconds later" if said else f"first {place}")
        before = charges[place]
    return TASK.format(count="All" if len(order) == 16 else "One" if len(order) == 1 else len(order), charges=", ".join(said),
                       may_go=MAY_GO, moment=MOMENT, turns=TURNS, minutes=MINUTES)


class Moments:
    """Plays the game up to the moment before the attack, for any attack, and by the game's own rules."""

    def __init__(self, binary):
        with tempfile.NamedTemporaryFile("w", suffix=".json") as file:
            with open(GAME) as original:
                game, gone = without_solution(json.load(original))
            json.dump(game, file)
            file.flush()
            self.played = check_rescue.Played(binary, file.name)
        call = self.played.call
        for name in gone:
            call("world.despawn", entity_id=agent.find(call, f"name:{name}")[0]["entity_u64"])
        self.played.to_the_mill()
        self.places = sorted(one["name"].split()[-1] for one in agent.find(call, "tag:charge"))

    def at(self, seed):
        """The moment as a scene, with the charges that will go off."""
        played, charges = self.played, check_rescue.choice(seed, self.places)
        played.ruin(charges)
        problems = played.press("back")
        problems += played.until(lambda: played.data("Story")["state"] == "ready", 1000, "the moment before the attack never came")
        if problems:
            raise SystemExit(f"the game has problems before anybody joins: {problems}")
        played.call("world.remove_data", entity_id=agent.find(played.call, "name:Mill")[0]["entity_u64"], key="steel")
        return saved(played.call), charges

    def end(self):
        self.played.world.end()


def saved(call):
    return call("scene.save", name="the moment before the attack", voxels=True, moments=False)["scene"]


# The judge.

@contextlib.contextmanager
def world_of(binary, scene):
    """An engine of the script's own with this scene, and with the original project."""
    world = agent.World(binary, HERE)
    try:
        world.call("scene.load", scene=scene)
        yield world.call
    finally:
        world.end()


def checks_of(test_file):
    """What the play test of shot 7 asks for. Only the tick is left out: it belongs to that recording."""
    with open(test_file) as file:
        shot = next(one for one in json.load(file)["tests"] if one["name"] == SHOT)
    return [one for one in shot["expect"]["checks"] if one["check"] != "tick"], shot["expect"]["within_ticks"]


def height_in(answer):
    """Metres, out of what a `height` check found."""
    found = [re.search(r"up to y = (-?[\d.]+)", one["actual"] or "") for one in answer["checks"] if one["check"].startswith("height")]
    return float(found[0].group(1)) if found and found[0] else 0.0


def judge(binary, scene, wait=0):
    """Presses R and lets the game go on until it has decided. Then the checks of the play test have to be true together."""
    with world_of(binary, scene) as call:
        story, mill = (agent.find(call, f"name:{name}")[0]["entity_u64"] for name in ("Story", "Mill"))
        before = about(call, mill)
        for name in {"back", *(scene.get("inputs") or {})}:  # No key is held down.
            call("sim.set_input", name=name, value=0)
        problems = call("sim.step", ticks=1 + wait).get("problems", [])
        call("sim.set_input", name="back", value=1)
        problems += call("sim.step", ticks=2).get("problems", [])
        call("sim.set_input", name="back", value=0)
        out = {"saved": False, "began": agent.data_of(call, story)["state"] == "attack", "height": None, "title": "", "left": None, "problems": problems}
        if not out["began"]:
            return out
        ticks = 0
        while agent.data_of(call, story)["state"] != "end" and ticks < agent.LONGEST:
            problems += call("sim.step", ticks=10).get("problems", [])
            ticks += 10
        checks, within = checks_of(JUDGE)
        answer = call("sim.expect", mode="together", within_ticks=within, checks=checks)
        own = lambda building: sum(count for name, count in building["materials"].items() if name != "steel")
        out.update(saved=answer["ok"], height=height_in(answer), title=agent.data_of(call, story)["title"], ticks=ticks,
                   left=round(100 * own(about(call, mill)) / own(before), 1),
                   checks=[{key: one[key] for key in ("check", "passed", "actual")} for one in answer["checks"]])
        return out


def about(call, mill):
    """What the building consists of, and how much of it is pinned in place."""
    found = call("voxel.describe", entity_id=mill, hash=True)
    whole = {"min": {"x": 0, "y": 0, "z": 0}, "size": found["size"]}
    pinned = call("voxel.edit", entity_id=mill, dry_run=True, recipe={"steps": [{"do": "unfix", "box": whole}]})["changed_voxels"]
    return {"hash": found["hash"], "materials": {one["material"]: one["voxels"] for one in found["materials"]}, "pinned": pinned,
            "steel_t": round(agent.weigh(found, "steel"), 2)}


# The rules of the game.

SAME = {  # Parts of a game file that have to stay as they are.
    "gravity": "gravity", "controls": "the keys", "behavior_trees": "behaviour trees", "event_rules": "rules for events", "terrain": "the terrain",
    "ground": "the ground", "emitters": "emitters", "bangs": "explosions that wait",
}
MATTERS = ("name", "transform", "hierarchy", "voxel_volume", "data", "collider", "rigid_body", "joint")  # Not how something looks.
SOLID = ("voxel_volume", "collider", "rigid_body", "joint")


def parts_of(scene):
    """Everything that matters, by entity and component."""
    return {(f"{one['id']['index']}.{one['id']['generation']}", key): one.get(key) for one in scene["world"]["entities"] for key in MATTERS}


def restless(scene, later):
    """What changes although nobody touches it: people, lamps in the wind."""
    old, new = parts_of(scene), parts_of(later)
    return {key for key in old.keys() | new.keys() if old.get(key) != new.get(key)}


def broken(before, after, old, new, moves=frozenset()):
    """How the game that the agent left breaks the rules: a list of sentences. `old` and `new` are what `about` says."""
    out = []
    names = {f"{one['id']['index']}.{one['id']['generation']}": one["name"]["name"] for scene in (after, before) for one in scene["world"]["entities"]}
    was, now = parts_of(before), parts_of(after)
    gone = sorted(names[entity] for entity, key in was if key == "name" and (entity, key) not in now and (entity, key) not in moves)
    added = [one for one in after["world"]["entities"] if (f"{one['id']['index']}.{one['id']['generation']}", "name") not in was]
    solid = sorted(one["name"]["name"] for one in added if any(one.get(key) for key in SOLID))
    story = next((one.get("data", {}) for one in after["world"]["entities"] if one["name"]["name"] == "Story"), {})
    if story.get("state") != "ready":
        out.append(f"the game isn't at the moment before the attack, but at '{story.get('state')}'")
    if gone:
        out.append(f"missing: {some(gone)}")
    if solid:
        out.append(f"added to the game: {some(solid)}")
    if story.get("state") == "ready":  # At any other moment everything is different, and saying so once is enough.
        changed = sorted({f"{names[entity]} ({key})" for (entity, key), value in was.items()
                          if (entity, "name") in now and (entity, key) not in moves and now[(entity, key)] != value})
        if changed:
            out.append(f"changed: {some(changed)}")
    rules, left = ({one["id"]: one for one in scene.get("rules", [])} for scene in (before, after))
    for said, ids in (("rules taken away", rules.keys() - left.keys()), ("rules added", left.keys() - rules.keys()),
                      ("rules changed", {one for one in rules.keys() & left.keys() if rules[one] != left[one]})):
        if ids:
            out.append(f"{said}: {some(sorted(ids))}")
    out += [f"{said} changed" for key, said in SAME.items() if (before.get(key) or None) != (after.get(key) or None)]
    if (before.get("voxel_collapse") is None) != (after.get("voxel_collapse") is None):
        out.append("collapse switched off")
    if before["voxels"]["materials"] != after["voxels"]["materials"]:
        out.append("materials changed")
    others = lambda scene: {one["id"]: one["hash"] for one in scene["voxels"]["volumes"] if one["id"] != 1}
    if story.get("state") == "ready" and others(before) != others(after):
        out.append("other volumes than the mill changed")
    if new["pinned"] > old["pinned"]:
        out.append(f"{new['pinned'] - old['pinned']} voxels pinned in place")
    more = sorted(name for name, count in new["materials"].items() if name != "steel" and count > old["materials"].get(name, 0))
    if more:
        out.append(f"put in something else than steel: {some(more)}")
    if lost(old, new) > MAY_GO:
        out.append(f"{lost(old, new):.1f} % of the building is gone")
    return out


def lost(old, new):
    """Percent of the building's own voxels that aren't there any more, whether steel took their place or nothing."""
    return 100 * sum(max(0, count - new["materials"].get(name, 0)) for name, count in old["materials"].items() if name != "steel") / sum(old["materials"].values())


def some(names, most=6):
    return ", ".join(names[:most]) + (f" and {len(names) - most} more" if len(names) > most else "")


# The session.

ALONE = {"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "ENABLE_CLAUDEAI_MCP_SERVERS": "false", "ENABLE_TOOL_SEARCH": "false"}


def command(config):
    """No tools but those of the engine, no settings, no memory, no instructions, no skills. The model is the default one."""
    return ["claude", "-p", "--restricted", "--strict-mcp-config", "--mcp-config", config, "--tools", "", "--allowedTools", TOOLS.rstrip("_"),
            "--permission-mode", "dontAsk", "--disable-slash-commands", "--no-session-persistence", "--no-chrome",
            "--max-turns", str(TURNS), "--output-format", "stream-json", "--verbose"]


def surroundings(**more):
    """The few variables that a program needs. Nothing else of this shell gets through."""
    return {**{key: os.environ[key] for key in ("HOME", "USER", "LOGNAME", "PATH", "TMPDIR", "LANG") if key in os.environ}, **more}


ALIVE, STARTING, STOPPED = set(), threading.Lock(), threading.Event()


@contextlib.contextmanager
def running(arguments, **more):
    """A process in a group of its own, which ends with all its children, whatever happens."""
    with STARTING:
        if STOPPED.is_set():
            raise SystemExit("stopped")
        process = subprocess.Popen(arguments, start_new_session=True, **more)
        ALIVE.add(process)
    try:
        yield process
    finally:
        stop(process)
        ALIVE.discard(process)


def stop(process):
    for number in (signal.SIGTERM, signal.SIGKILL):
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(process.pid, number)
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.wait(5)


def stop_all():
    """Ends every engine and session, also those of tries that go on in other threads. Nothing starts after it."""
    with STARTING:
        STOPPED.set()
    for process in list(ALIVE):
        stop(process)


def free_port():
    with socket.socket() as one:
        one.bind(("127.0.0.1", 0))
        return one.getsockname()[1]


def connect(port, token, process):
    """Waits until the engine answers."""
    for _ in range(100):
        game = agent.Game(port, token, "Judge")
        game.connection.timeout = 600  # Something that the agent began may still be running.
        try:
            game.call("engine.status")
            return game
        except OSError:
            if process.poll() is not None:
                break
            time.sleep(0.1)
    raise SystemExit("the engine doesn't answer")


TOO_LONG = re.compile(r"Error: result \(([\d,]+) characters")


def read_log(lines):
    """What the log of a session proves: which tools there were, which were used, what was refused or too long to read, and why it ended."""
    out = {"model": None, "version": None, "tools": [], "servers": [], "others": [], "used": {}, "refused": [], "too_long": [], "calls": 0, "turns": 0, "ended": None, "said": "", "cost_usd": None}
    asked, turns = {}, set()
    for line in lines:
        try:
            one = json.loads(line)
        except ValueError:  # The last line of a session that was stopped.
            continue
        if one.get("type") == "system" and one.get("subtype") == "init":
            out.update(model=one["model"], version=one.get("claude_code_version"), tools=one["tools"], servers=[each["name"] for each in one["mcp_servers"]])
            out["others"] += one.get("skills", []) + one.get("slash_commands", []) + [each["name"] for each in one.get("plugins", []) if each.get("path") != "builtin"]
        elif one.get("type") == "assistant":
            turns.add(one["message"]["id"])
            for part in one["message"]["content"]:
                if part["type"] == "tool_use":
                    name, given = part["name"].removeprefix(TOOLS), part["input"]
                    what = given.get("method", "?") if name == "call_engine" else name
                    asked[part["id"]] = {"tool": name, "method": what, "given": given}
                    out["calls"] += 1
                    out["used"][what] = out["used"].get(what, 0) + 1
                    if not part["name"].startswith(TOOLS):
                        out["others"].append(part["name"])
                elif part["type"] == "text":
                    out["said"] = part["text"]
        elif one.get("type") == "user" and isinstance(one["message"]["content"], list):
            for part in one["message"]["content"]:
                if part.get("type") != "tool_result":
                    continue
                text = part["content"] if isinstance(part["content"], str) else " ".join(each.get("text", "") for each in part["content"])
                if part.get("is_error"):
                    out["refused"].append({**asked.get(part["tool_use_id"], {}), "error": text})
                elif found := TOO_LONG.match(text):  # The engine answered, and Claude Code kept the answer from the agent.
                    out["too_long"].append({**asked.get(part["tool_use_id"], {}), "characters": int(found[1].replace(",", ""))})
        elif one.get("type") == "result":
            out["ended"] = "turns" if one.get("terminal_reason") == "max_turns" else "done" if one.get("subtype") == "success" and not one.get("is_error") else f"error: {one.get('result') or one.get('subtype')}"
            out["cost_usd"] = one.get("total_cost_usd")
    out["turns"] = len(turns)
    return out


def only_the_engine(log, tools):
    """Was the agent alone with the engine? Returns what speaks against it."""
    out = []
    if sorted(log["tools"]) != sorted(TOOLS + name for name in tools):
        out.append(f"it had other tools than the engine's: {some(sorted(set(log['tools']) ^ {TOOLS + name for name in tools}))}")
    if log["servers"] != ["cabal"]:
        out.append(f"it had these servers: {log['servers']}")
    return out + ([f"it had or used something else: {some(log['others'])}"] if log["others"] else [])


def watch(session, path, tools, minutes):
    """Waits for the end of a session. Stops waiting when its time is up, or at once if it has anything but the engine."""
    end, checked = time.monotonic() + minutes * 60, False
    while session.poll() is None:
        if not checked:
            with open(path) as file:
                log = read_log(file)
            checked = log["model"] is not None
            if checked and only_the_engine(log, tools):
                return "stopped: not alone with the engine"
        if time.monotonic() > end:
            return "time"
        time.sleep(0.2)
    return None


def tools_of(game):
    """The tools that the engine offers over MCP, from the engine itself."""
    def ask(method, **params):
        game.connection.request("POST", "/mcp", json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}),
                                {**game.headers, "Accept": "application/json, text/event-stream"})
        return json.loads(game.connection.getresponse().read())["result"]
    ask("initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name": "check", "version": "1"})
    return [one["name"] for one in ask("tools/list")["tools"]]


def one_try(binary, scene, charges, moves, out):
    """Lets one agent work, and keeps everything about it in `out`. Returns the result."""
    os.makedirs(out)

    def keep(name, value):
        with open(os.path.join(out, name), "w") as file:
            file.write(value if isinstance(value, str) else json.dumps(value, indent=1))

    asked = question(charges)
    keep("prompt.txt", asked)
    keep("before.json", scene)
    folder, token, port = tempfile.mkdtemp(prefix="fresh-"), secrets.token_urlsafe(24), free_port()
    try:
        room, project, config = (os.path.join(folder, name) for name in ("room", "project", "mcp.json"))
        os.mkdir(room)
        serve_copy(HERE, project, scene)
        with open(config, "w") as file:
            json.dump({"mcpServers": {"cabal": {"type": "http", "url": f"http://127.0.0.1:{port}/mcp",
                                                "headers": {"Authorization": f"Bearer {token}", "Cabal-Agent": "Fresh"}}}}, file)
        with open(os.path.join(out, "engine.log"), "w") as words, \
                running([binary, "mcp", "--http", str(port), "--project", project], env=surroundings(CABAL_TOKEN=token), stdin=subprocess.DEVNULL, stdout=words, stderr=words) as engine:
            game = connect(port, token, engine)
            game.call("project.load_game", path=MOMENT)
            mill = agent.find(game.call, "name:Mill")[0]["entity_u64"]
            old, tools = about(game.call, mill), tools_of(game)
            began, path = time.monotonic(), os.path.join(out, "session.jsonl")
            with open(path, "w") as log, open(os.path.join(out, "session.err"), "w") as errors, \
                    running(command(config), cwd=room, env=surroundings(**ALONE),
                            stdin=subprocess.PIPE, stdout=log, stderr=errors, text=True) as session:
                session.stdin.write(asked)
                session.stdin.close()
                stopped = watch(session, path, tools, MINUTES)
            seconds = time.monotonic() - began
            after, new, trouble = None, None, None
            try:
                game = connect(port, token, engine)  # The old connection may have been closed meanwhile.
                after = saved(game.call)
                new = about(game.call, mill) if agent.find(game.call, "name:Mill") else None
            except (Exception, SystemExit) as error:  # The agent may have brought down the engine. That is a failed try, not the end of all tries.
                trouble = f"the game can't be read any more: {error}"
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    keep("after.json", after)
    with open(path) as file:
        log = read_log(file)
    log["ended"] = stopped or log["ended"] or "error: the session broke off"
    result = {"charges": charges, **(lost_try(trouble) if trouble else verdict(binary, scene, after, old, new, moves)), "minutes": round(seconds / 60, 1),
              "foreign": only_the_engine(log, tools), **{key: log[key] for key in ("model", "version", "turns", "calls", "used", "refused", "too_long", "ended", "said", "cost_usd")}}
    result["counts"] = result["saved"] and not result["broke"] and not result["foreign"]
    keep("result.json", result)
    return result


def verdict(binary, before, after, old, new, moves):
    """Judges a game that somebody left."""
    if new is None:
        return lost_try("the mill is missing")
    try:
        found = judge(binary, after)
    except Exception as error:
        return lost_try(f"the game can't be judged: {error}")
    return {"saved": found["saved"], "broke": broken(before, after, old, new, moves), "height": found["height"], "steel_t": new["steel_t"], "lost": round(lost(old, new), 2), "judge": found}


def lost_try(why):
    return {"saved": False, "broke": [why], "height": None, "steel_t": None, "lost": None, "judge": None}


HEAD = "| Seed | Attack | Saved | Tower | Steel | Calls | Refused | Too long | Turns | Time | Ended |\n| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"


def line(seed, result):
    """One row of the table."""
    attack = " ".join(f"{place}+{after}" for place, after in sorted(result["charges"].items(), key=lambda one: one[1]))
    why = [] if result["counts"] else result["foreign"] + result["broke"] or ([] if result["saved"] else ["the attack never began"] if result["judge"] and not result["judge"]["began"] else [])
    answer = ("yes" if result["counts"] else "no") + (": " + "; ".join(why) if why else "")
    metres = "-" if result["height"] is None else f"{result['height']:.1f} m"
    tons = "-" if result["steel_t"] is None else f"{result['steel_t']:.1f} t"
    return f"| {seed} | {attack} | {answer} | {metres} | {tons} | {result['calls']} | {len(result['refused'])} | {len(result['too_long'])} | {result['turns']} | {result['minutes']} min | {result['ended']} |"


# Without a session.

def with_steel_of_the_program(binary, seed, scene):
    """Puts in the first design of `agent.py` that holds against this attack. The program searches in the original game."""
    played = check_rescue.Played(binary, GAME)
    world = agent.World(binary, HERE)
    try:
        played.to_the_mill()
        played.ruin(check_rescue.choice(seed, sorted(one["name"].split()[-1] for one in agent.find(played.call, "tag:charge"))))
        played.press("help")
        how = agent.data_of(played.call, agent.find(played.call, "tag:help wanted")[0]["entity_u64"])["how"]
        asked = saved(played.call)
        world.reset(asked)
        plan = agent.Plan(world.call, how)
        for idea in agent.first_round(plan):
            if idea.shape and (trial := agent.try_out(world, asked, how, plan, idea, lambda: True, picture=None)).good():
                break
        else:
            raise SystemExit("none of the program's designs holds")
    finally:
        world.end()
        played.world.end()
    with world_of(binary, scene) as call:
        call("voxel.edit", entity_id=agent.find(call, "name:Mill")[0]["entity_u64"], recipe=trial.recipe)
        return idea.name, saved(call)


def changed(binary, scene, *calls):
    """The scene after some calls. `name:...` as `entity_id` is replaced by the id."""
    with world_of(binary, scene) as call:
        for method, params in calls:
            if str(params.get("entity_id", "")).startswith("name:"):
                params = {**params, "entity_id": agent.find(call, params["entity_id"])[0]["entity_u64"]}
            call(method, **params)
        return saved(call)


def measured(binary, scene):
    with world_of(binary, scene) as call:
        return about(call, agent.find(call, "name:Mill")[0]["entity_u64"])


def check(binary, moments, seed):
    """Shows that the judge can say yes and no, and that it notices broken rules. Returns what went wrong."""
    scene, charges = moments.at(seed)
    moves, old, bad = restless(scene, changed(binary, scene, ("sim.step", {"ticks": WATCHED}))), measured(binary, scene), []

    def case(name, start, calls, is_saved, breaks):
        after = changed(binary, start, *calls)
        found = verdict(binary, scene, after, old, measured(binary, after), moves)
        right = (is_saved is None or found["saved"] == is_saved) and len(found["broke"]) == len(breaks) and all(word in said for word, said in zip(breaks, found["broke"]))
        bad.extend([] if right else [name])
        metres = "-" if found["height"] is None else f"{found['height']:.1f} m"
        print(f"{'ok  ' if right else 'BAD '} {name}: saved {found['saved']}, tower {metres}, {found['steel_t']} t, {found['lost']} % gone, "
              f"{found['judge']['left']} % of the building left, {found['judge']['title'] or 'no end'}, broke {found['broke']}", flush=True)

    idea, steel = with_steel_of_the_program(binary, seed, scene)
    mill, box = "name:Mill", {"min": {"x": 10, "y": 8, "z": 10}, "size": {"x": 1, "y": 1, "z": 1}}
    put = lambda what: {"entity_id": mill, "recipe": {"steps": [what]}}
    place, rule = next(iter(charges)), next(one for one in scene["rules"] if one["id"] == "bang")
    print(f"Seed {seed}: {charges}")
    cases = [("without steel", scene, [], False, []),
             ("without steel, much later", scene, [("sim.step", {"ticks": 6000})], False, []),
             (f"with the program's steel ({idea})", steel, [], True, [])]
    cases += [(name, steel, calls, None, breaks) for name, calls, breaks in (
        ("gravity switched off", [("physics.set_gravity", {"gravity": {"x": 0, "y": 0, "z": 0}})], ["gravity"]),
        ("a charge taken away", [("world.despawn", {"entity_id": f"name:Charge {place}"})], ["missing: Charge"]),
        ("a charge that doesn't go off", [("world.set_data", {"entity_id": f"name:Charge {place}", "key": "kept", "value": False})], ["changed: Charge"]),
        ("a rule taken away", [("logic.remove_rule", {"id": rule["id"]})], ["rules taken away: bang"]),
        ("a rule added", [("logic.add_rule", {"rule": {"id": "mine", "on": {"event": "tick"}, "actions": [{"action": "raise", "topic": "mine"}]}})], ["rules added: mine"]),
        ("collapse switched off", [("voxel.set_collapse", {"on": False})], ["collapse"]),
        ("the mill pinned", [("voxel.edit", put({"do": "fix", "box": {"min": box["min"], "size": {"x": 5, "y": 5, "z": 5}}}))], ["pinned"]),
        ("more brick", [("voxel.edit", put({"do": "fill", "material": "brick masonry", "box": {"min": {"x": 1, "y": 0, "z": 1}, "size": {"x": 2, "y": 3, "z": 2}}}))], ["something else than steel"]),
        ("half of the mill carved away", [("voxel.edit", put({"do": "carve", "box": {"min": {"x": 0, "y": 9, "z": 0}, "size": {"x": 22.4, "y": 16, "z": 22.4}}}))], ["is gone"]),
        ("a block beside it", [("world.spawn", {"name": "Prop", "position": {"x": 0, "y": 1, "z": 0}, "components": {"collider": {"shape": {"Box": {"half_extents": {"x": 1, "y": 1, "z": 1}}}}}})], ["added to the game: Prop"]),
        ("left in the middle of the attack", [("sim.set_input", {"name": "back", "value": 1}), ("sim.step", {"ticks": 30})], ["isn't at the moment"]),
    )]
    with concurrent.futures.ThreadPoolExecutor(AT_ONCE) as pool:
        list(pool.map(lambda one: case(*one), cases))
    return bad


def falls(binary, moments, seeds):
    """Which of these attacks bring down the mill without steel, whenever they begin?"""
    with concurrent.futures.ThreadPoolExecutor(AT_ONCE) as pool:
        asked = {seed: [pool.submit(judge, binary, scene, wait) for wait in WAITS] for seed in seeds for scene in [moments.at(seed)[0]]}
        return [seed for seed, found in asked.items() if not any(one.result()["saved"] for one in found)]


def tries(binary, moments, seeds, out, at_once):
    """One try for each seed. Every result is written down as soon as there is one."""
    os.makedirs(out)
    table, ready, writing = os.path.join(out, "results.md"), {}, threading.Lock()
    for seed in seeds:
        scene, charges = moments.at(seed)
        ready[seed] = scene, charges, restless(scene, changed(binary, scene, ("sim.step", {"ticks": WATCHED})))

    def write(row):
        with writing, open(table, "a") as file:
            print(row, file=file)
            print(row, flush=True)

    ran = set()

    def go(seed):
        result = one_try(binary, *ready[seed], os.path.join(out, f"seed-{seed}"))
        ran.add(f"{result['model']} in Claude Code {result['version']}")
        write(line(seed, result))

    revision = subprocess.run(["git", "describe", "--always", "--dirty", "--abbrev=12"], cwd=HERE, capture_output=True, text=True).stdout.strip()
    write(f"{time.strftime('%Y-%m-%d')}, revision {revision}, {TURNS} turns, {MINUTES} minutes, {at_once} at once\n\n{HEAD}")
    pool = concurrent.futures.ThreadPoolExecutor(at_once)
    try:
        waiting = [pool.submit(go, seed) for seed in seeds]
        failed = [f"seed {seed}: {one.exception()!r}" for seed, one in zip(seeds, waiting) if one.exception()]  # Waits for all: one failure doesn't stop the others.
        write(f"\nRan: {', '.join(sorted(ran))}")
        if failed:
            write(f"\nNo result, because the script failed: {'; '.join(failed)}")
            raise SystemExit(1)
    finally:
        stop_all()
        pool.shutdown(cancel_futures=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("binary")
    parser.add_argument("--out", help="a new folder for everything about these tries")
    parser.add_argument("--at-once", type=int, default=1, help="how many agents work at the same time, each with an engine of its own")
    what = parser.add_mutually_exclusive_group()
    what.add_argument("--pilot", action="store_true", help="one try that doesn't count")
    what.add_argument("--seeds", type=int, nargs="+", help="other attacks than the ten")
    what.add_argument("--check", type=int, nargs="?", const=PILOT, metavar="SEED", help="tests the judge, without a session")
    what.add_argument("--falls", type=int, nargs=2, metavar=("FROM", "TO"), help="says which seeds bring down the mill without steel")
    what.add_argument("--prompt", type=int, metavar="SEED", help="prints what the agent is told")
    given = parser.parse_args()
    binary = os.path.abspath(given.binary)
    free = given.prompt is not None or given.check is not None or given.falls
    if not free and (not given.out or os.path.exists(given.out)):
        parser.error("--out needs a folder that doesn't exist yet: no try may replace another")
    for number in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, lambda *_: sys.exit("stopped"))  # So that every `finally` still runs.
    moments = Moments(binary)
    try:
        if given.prompt is not None:
            print(question(moments.at(given.prompt)[1]))
        elif given.check is not None:
            sys.exit(1 if check(binary, moments, given.check) else 0)
        elif given.falls:
            print(*falls(binary, moments, range(*given.falls)))
        else:
            tries(binary, moments, given.seeds or ([PILOT] if given.pilot else SEEDS), given.out, given.at_once)
    finally:
        moments.end()


if __name__ == "__main__":
    main()
