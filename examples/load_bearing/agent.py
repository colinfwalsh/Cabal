#!/usr/bin/env python3
"""Joins a running game, tries sixteen ways to save the building in test worlds of its own, and builds the lightest that
holds with enough reserve. It uses no language model and only the methods that `engine.describe` lists.
Any other program can take its place.

    cabal play load_bearing.game.json --http 7777       # prints a token
    CABAL_TOKEN=... examples/load_bearing/agent.py --port 7777
    examples/load_bearing/agent.py --play               # or: starts the game, too

It knows nothing about this mill. The game says what it needs (see rescue.py): which building, which entities go off, and
where a recipe goes. Where the posts are and what they carry it measures in a copy of the game. A test world is such a
copy in an engine of its own. The steel goes in and the charges go off by the game's own rules. The live game may
receive the answer on a different tick, so the program checks the result down to the last voxel.
"""

import argparse
import base64
import concurrent.futures
import http.client
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BINARY = os.path.join(HERE, "..", "..", "build", "cabal_cli")
NAME = "Rescuer"
RESERVE = 10  # Percent that the most loaded spot must have left, before the charges go off and after.
FELL = 0.05  # A building that lost this part of its voxels has fallen. Nobody has to watch the rest.
FALLING = 80  # Ticks more until the picture of one that falls.
CHUNK = 30  # Ticks from one look at a test world to the next.
LONGEST = 12000  # Ticks that a test world may take.
STUCK = 40  # Seconds after which a test world is given up.
ROUNDS = 2
AGAIN = 2  # How often it begins again because somebody changed the building.
PICTURE = (320, 180)
HOLDS, FALLS = "#2f7d4a90", "#8a2f2f90"
SIGNAL = {"r": 1.0, "g": 0.55, "b": 0.02}  # Of the steel in the pictures.
CHECK_FAILED, SOMEBODY_ELSES = -32016, -32010


class Refused(Exception):
    def __init__(self, method, error):
        super().__init__(f"{method}: {error['message']}")
        self.code, self.data = error["code"], error.get("data")


class Gone(Exception):
    """The question isn't open any more: the player went on, or there is another one."""


class Changed(Exception):
    """The building isn't the one that was copied."""


def answer_of(method, reply):
    if "error" in reply:
        raise Refused(method, reply["error"])
    return reply["result"]


class Game:
    """The running game, over HTTP."""

    def __init__(self, port, token, name=NAME):
        self.port, self.name, self.count = port, name, 0
        self.headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Cabal-Agent": name}
        self.connection = http.client.HTTPConnection("127.0.0.1", port, timeout=30)

    def call(self, method, **params):
        self.count += 1
        body = json.dumps({"jsonrpc": "2.0", "id": self.count, "method": method, "params": params})
        self.connection.request("POST", "/rpc", body, self.headers)
        return answer_of(method, json.loads(self.connection.getresponse().read()))


class World:
    """An engine of the program's own, over stdin and stdout. It gives way to everything else on the computer."""

    def __init__(self, binary, project):
        self.process = subprocess.Popen(["nice", "-n", "10", binary, "serve", "--threads", "1", "--project", project],
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.count = 0
        self.original = None

    def reset(self, scene):
        """One private engine per worker. Undo the probes or previous trial before trying the next idea."""
        if self.original is not None:
            self.call("tx.rollback")
        # A search hands every trial the same immutable copy. A different copy must be loaded in full.
        if self.original is not scene:
            self.call("scene.load", scene=scene)
        self.call("tx.begin")
        self.original = scene

    def call(self, method, **params):
        self.count += 1
        self.process.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.count, "method": method, "params": params}) + "\n")
        self.process.stdin.flush()
        line = self.process.stdout.readline()
        if not line:
            raise OSError("the test world has ended")
        return answer_of(method, json.loads(line))

    def end(self):
        self.process.kill()
        self.process.wait()
        self.process.stdin.close()
        self.process.stdout.close()


def find(call, selector):
    """The entities that `name:...` or `tag:...` means, in the order of their ids."""
    kind, _, value = selector.partition(":")
    return sorted(call("world.query", limit=256, **{kind: value})["matches"], key=lambda one: one["entity_u64"])


def data_of(call, entity):
    return call("world.get_data", entity_id=entity)["data"]


# What the building is like.

class Post:
    def __init__(self, x, z, wide, deep):
        self.x, self.z, self.wide, self.deep = x, z, wide, deep  # Metres from the volume's low corner.
        self.blown, self.load = False, 0.0

    def away(self, other):
        return abs(self.x - other.x) + abs(self.z - other.z)


class Plan:
    """What the program found out about the building by looking at slices of it, and at the loads."""

    def __init__(self, call, how):
        self.call = call
        self.building = find(call, how["building"])[0]["entity_u64"]
        about = call("voxel.describe", entity_id=self.building)
        self.size, self.voxel, self.voxels = about["size"], about["voxel_mm"] / 1000, about["voxels"]
        self.low, self.high = about["bounds"]["min"], about["bounds"]["max"]
        self.material = how["material"]
        charges = [one["position"] for one in find(call, how["charges"]) if data_of(call, one["entity_u64"]).get(how["goes_off"])]
        self.posts = self.find_posts(charges) if charges else []
        self.blown = [post for post in self.posts if post.blown]
        if self.blown:
            self.find_floors(self.blown[0], charges[0]["y"] - self.low["y"])
            self.feel(how, charges[0]["y"])

    def slice(self, axis, at, wide, high):
        """A cut through the whole building as rows of letters, a letter for each voxel, and `.` where there is none.
        The first row is the lowest one, and the first letter is at 0."""
        out = [""] * high
        for down in range(0, high, 128):
            for right in range(0, wide, 128):
                part = self.call("voxel.slice", entity_id=self.building, axis=axis, at=at, every=1, cells=128,
                                 from_across=right * self.voxel, from_along=down * self.voxel)["rows"]
                if axis != "y":
                    part = part[::-1]  # An upright cut is shown as one sees it, with the highest row first.
                for n, row in enumerate(part[:high - down]):
                    out[down + n] += row[:wide - right]
        return out

    def find_posts(self, charges):
        """In a cut at the height of the charges, a post is a small piece on its own. The ones like those that go off count."""
        wide, deep = (round(self.size[axis] / self.voxel) for axis in "xz")
        rows = self.slice("y", charges[0]["y"] - self.low["y"], wide, deep)
        seen, pieces = set(), []
        for row in range(deep):
            for column in range(wide):
                if rows[row][column] == "." or (row, column) in seen:
                    continue
                piece, todo = [], [(row, column)]
                seen.add((row, column))
                while todo:
                    at = todo.pop()
                    piece.append(at)
                    for near in ((at[0] + 1, at[1]), (at[0] - 1, at[1]), (at[0], at[1] + 1), (at[0], at[1] - 1)):
                        if near not in seen and 0 <= near[0] < deep and 0 <= near[1] < wide and rows[near[0]][near[1]] != ".":
                            seen.add(near)
                            todo.append(near)
                z0, z1, x0, x1 = min(p[0] for p in piece), max(p[0] for p in piece) + 1, min(p[1] for p in piece), max(p[1] for p in piece) + 1
                pieces.append((Post(*(round(n * self.voxel, 3) for n in ((x0 + x1) / 2, (z0 + z1) / 2, x1 - x0, z1 - z0))),
                               len(piece) == (x1 - x0) * (z1 - z0)))
        whole = [post for post, is_whole in pieces if is_whole and max(post.wide, post.deep) <= 2 * min(post.wide, post.deep)]
        for charge in charges:
            here = Post(charge["x"] - self.low["x"], charge["z"] - self.low["z"], 0, 0)
            nearest = min(whole, key=here.away, default=None)
            if nearest and here.away(nearest) <= nearest.wide + nearest.deep:
                nearest.blown = True
        models = [post for post in whole if post.blown]
        like = lambda post: any(abs(post.wide - one.wide) + abs(post.deep - one.deep) < 1.5 * self.voxel for one in models)
        return [post for post in whole if like(post)]

    def find_floors(self, post, height):
        """Goes up beside a post: `floors` are the pairs of heights between which it stands free."""
        tall, wide = round(self.size["y"] / self.voxel), round(self.size["x"] / self.voxel)
        rows = self.slice("z", post.z, wide, tall)
        middle, beside = int(post.x / self.voxel), int((post.x + post.wide / 2) / self.voxel) + 2
        free = [rows[y][middle] != "." and rows[y][beside] == "." for y in range(tall)]
        self.floors, y = [], 0
        while y < tall:
            start = y
            while y < tall and free[y] == free[start]:
                y += 1
            if free[start] and (y - start) * self.voxel >= 1:
                self.floors.append((round(start * self.voxel, 3), round(y * self.voxel, 3)))
        at = [n for n, (low, high) in enumerate(self.floors) if low <= height < high]
        if not at:
            raise ValueError("the charges are not at posts that stand free")
        self.floors = self.floors[at[0]:]
        self.floor, self.ceiling = self.floors[0]
        # Up to where the next floor's post begins, or as far as what lies on it goes.
        self.deck = self.floors[1][0] if len(self.floors) > 1 else self.ceiling
        self.top = self.floors[-1][1]

    def feel(self, how, height):
        """What each post carries, in percent of what breaks it: the action sense_load tells it to an entity at the post."""
        probes = [self.call("world.spawn", name=f"Probe {n}", tag="rescue probe", position={
            "x": post.x + self.low["x"], "y": height, "z": post.z + self.low["z"]})["entity_u64"] for n, post in enumerate(self.posts)]
        self.call("logic.add_rule", rule={"id": "rescue probe", "on": {"event": "tick"}, "actions": [
            {"action": "sense_load", "target": "tag:rescue probe", "to": how["building"], "within": self.posts[0].wide}]})
        self.call("sim.step", ticks=2)
        for post, probe in zip(self.posts, probes):
            post.load = self.call("ai.get_bb", key="load", entity_id=probe)["value"]["Num"]["v"]

    @property
    def loaded(self):
        """The posts that go off, and those that carry more than half of what the most loaded one does."""
        most = max(post.load for post in self.posts)
        return [post for post in self.posts if post.blown or post.load > most / 2]

    @property
    def around(self):
        """The posts that go off, and their nearest neighbours."""
        near = min((a.away(b) for a in self.posts for b in self.posts if a is not b), default=0)
        return [post for post in self.posts if any(post.away(one) < 1.1 * near for one in self.blown)]

    @property
    def apart(self):
        return min((a.away(b) for a in self.posts for b in self.posts if a is not b), default=4 * self.posts[0].wide)


# What can be done about it. Each shape gives the steps for one post; `size` is how thick the steel is.

def point(x, y, z):
    return {"x": round(x, 3), "y": round(y, 3), "z": round(z, 3)}


def block(plan, x, z, wide, deep, low, high, do="fill"):
    """Upright around x and z. It lies on whole voxels."""
    def whole(middle, length):
        start = round((middle - length / 2) / plan.voxel + 1e-6) * plan.voxel
        return round(start, 3), round(start + length, 3)
    (x0, x1), (z0, z1) = whole(x, wide), whole(z, deep)
    step = {"do": do, "box": {"min": point(x0, low, z0), "max": point(x1, high, z1)}}
    return step if do == "carve" else {**step, "material": plan.material}


def gone(plan, post):
    return block(plan, post.x, post.z, post.wide, post.deep, plan.floor, plan.ceiling, "carve")


def core(plan, post, size):
    return [block(plan, post.x, post.z, *size, plan.floor, plan.deck)]


def column(plan, post, size):
    return [gone(plan, post), *core(plan, post, size)]


def short_column(plan, post, size):
    return [gone(plan, post), block(plan, post.x, post.z, *size, plan.floor, plan.ceiling)]


def tall_core(plan, post, size):
    return [block(plan, post.x, post.z, *size, plan.floor, plan.top)]


def h_beam(plan, post, size):
    thick, wide, deep = plan.voxel, post.wide, post.deep
    side = (deep - thick) / 2
    return [gone(plan, post), block(plan, post.x, post.z - side, wide, thick, plan.floor, plan.deck),
            block(plan, post.x, post.z, thick, deep, plan.floor, plan.deck), block(plan, post.x, post.z + side, wide, thick, plan.floor, plan.deck)]


def jacket(plan, post, size):
    thick = plan.voxel
    x, z = (post.wide + thick) / 2, (post.deep + thick) / 2
    return [step for way in (-1, 1) for step in (
        block(plan, post.x + way * x, post.z, thick, post.deep + 2 * thick, plan.floor, plan.ceiling),
        block(plan, post.x, post.z + way * z, post.wide, thick, plan.floor, plan.ceiling))]


def frame(plan, post, size):
    """Two columns beside the post with a beam on them through its head."""
    out, high = post.wide * 1.5, 2 * plan.voxel
    return [block(plan, post.x + way * out, post.z, *size, plan.floor, plan.ceiling - high) for way in (-1, 1)] + [
        block(plan, post.x, post.z, 2 * out + size[0], 2 * size[1], plan.ceiling - high, plan.ceiling)]


def table(plan, post, size):
    out, high = post.wide * 1.5, 2 * plan.voxel
    return [block(plan, post.x + x * out, post.z + z * out, *size, plan.floor, plan.ceiling - high) for x in (-1, 1) for z in (-1, 1)] + [
        block(plan, post.x, post.z, 2 * out + size[0], 2 * out + size[1], plan.ceiling - high, plan.ceiling)]


def girder(plan, post, size):
    """A beam under the ceiling from neighbour to neighbour, without any column."""
    high = 2 * plan.voxel
    return [block(plan, post.x, post.z, 2 * plan.apart, size[1], plan.ceiling - high, plan.ceiling)]


def pillars(plan, post, size):
    """A pair of pillars beside the post on every floor, so the load finds its way down without it."""
    out = post.wide / 2 + size[0]
    return [block(plan, post.x + way * out, post.z, *size, low, high) for low, high in plan.floors for way in (-1, 1)]


WORDS = {core: "steel cores", column: "steel columns", short_column: "short columns", tall_core: "full-height cores",
         h_beam: "H-beams", jacket: "steel jackets", frame: "steel frames", table: "steel tables",
         girder: "girders", pillars: "pillars on every floor"}


class Idea:
    def __init__(self, name, shape=None, posts=(), size=(0, 0), thinner=None):
        self.name, self.shape, self.posts, self.size = name, shape, list(posts), size
        self.thinner = thinner or {}  # Another size for some of the posts.

    def recipe(self, plan):
        steps = [step for post in self.posts for step in self.shape(plan, post, self.thinner.get(post, self.size))]
        return {"steps": steps}

    def words(self):
        blown = sum(post.blown for post in self.posts)
        more = len(self.posts) - blown
        which = f"{blown} blown post{'s' * (blown != 1)}" if blown else ""
        others = f"{more} other{'s' * (more != 1)}" if more else ""
        return f"{WORDS[self.shape]} for {' and '.join(part for part in (which, others) if part)}"


def sizes(plan):
    """Thin, usual and thick, as parts of what a post measures."""
    def of(part):
        return tuple(max(plan.voxel, round(part * length / plan.voxel) * plan.voxel) for length in (plan.posts[0].wide, plan.posts[0].deep))
    usual = of(1 / 2)
    return (max(plan.voxel, usual[0] / 2), usual[1]), usual, of(3 / 4)


def first_round(plan):
    thin, usual, thick = sizes(plan)
    blown, loaded = plan.blown, plan.loaded
    return [
        Idea("No steel at all"),
        Idea("Columns, blown posts", column, blown, usual),
        Idea("Cores, blown posts", core, blown, usual),
        Idea("Thick, blown posts", column, blown, thick),
        Idea("Thin, + most loaded", column, loaded, thin),
        Idea("Columns, + most loaded", column, loaded, usual),
        Idea("Columns, + neighbours", column, plan.around, usual),
        Idea("Thin columns, all posts", column, plan.posts, thin),
        Idea("Columns, all posts", column, plan.posts, usual),
        Idea("Cores through all floors", tall_core, loaded, usual),
        Idea("H-beams", h_beam, loaded),
        Idea("Jackets round posts", jacket, loaded),
        Idea("Frames over posts", frame, loaded, usual),
        Idea("Tables over posts", table, loaded, usual),
        Idea("Girders, no columns", girder, loaded, usual),
        Idea("Pillars on every floor", pillars, blown, usual),
    ]


def next_round(plan, best):
    """Lighter versions of the best one that holds. If none does, stronger ones."""
    thin, usual, thick = sizes(plan)
    if best is None:
        return [Idea("Thick columns, all posts", column, plan.posts, thick), Idea("H-beams, all posts", h_beam, plan.posts),
                Idea("Tables, all posts", table, plan.posts, usual), Idea("Thick, all floors", tall_core, plan.posts, thick)]
    idea = best.idea
    if idea.shape is None:
        return []
    spare = sorted((post for post in idea.posts if not post.blown), key=lambda post: (post.load, post.x, post.z))
    out = []
    if idea.size in (usual, thick):
        less = thin if idea.size == usual else usual
        out += [Idea("Thinner", idea.shape, idea.posts, less),
                Idea("Thinner, other posts", idea.shape, idea.posts, idea.size, {post: less for post in spare}),
                Idea("Thinner, blown posts", idea.shape, idea.posts, idea.size, {post: less for post in idea.posts if post.blown})]
    if idea.shape is column:
        out.append(Idea("Only up to the ceiling", short_column, idea.posts, idea.size))
    if len(spare) > 1:
        out.append(Idea("Without the lesser half", idea.shape, [post for post in idea.posts if post not in spare[:len(spare) // 2]], idea.size))
    for n, post in enumerate(spare[:4]):
        out.append(Idea(f"Without one post ({n + 1})", idea.shape, [one for one in idea.posts if one is not post], idea.size))
    seen, new = {json.dumps(idea.recipe(plan))}, []
    for one in out:
        key = json.dumps(one.recipe(plan))
        if key not in seen and one.recipe(plan)["steps"]:
            seen.add(key)
            new.append(one)
    return new[:8]


# Trying it.

class Result:
    """What became of an idea in its test world."""

    def __init__(self, idea):
        self.idea, self.recipe = idea, None
        self.holds, self.tons, self.reserve, self.lost, self.hash, self.picture, self.error = False, 0.0, 0, 1.0, "", "", ""
        self.ticks, self.seconds = 0, {}

    def good(self):
        return self.holds and self.reserve >= RESERVE

    def line(self):
        if self.error:
            return "can't be built"
        tons = f"{self.tons:.{0 if self.tons >= 10 else 1}f} t"
        return f"stands, {tons}, {max(0, self.reserve or 0):.0f} % spare" if self.holds else f"falls, {tons}"


def weigh(about, material):
    return sum(one["kg"] for one in about["materials"] if one["material"] == material) / 1000


def try_out(world, copy, how, plan, idea, is_wanted, picture=PICTURE):
    """Puts the steel into a copy of the game and lets the charges go off, all by the game's own rules."""
    out, call, started = Result(idea), world.call, time.monotonic()

    def lap(name):
        nonlocal started
        now = time.monotonic()
        out.seconds[name], started = now - started, now

    def look():
        if not is_wanted():
            raise Gone()
        return data_of(call, wanted)

    world.reset(copy)
    lap("load")
    wanted = find(call, "tag:help wanted")[0]["entity_u64"]
    before = call("voxel.describe", entity_id=plan.building)
    if idea.shape:
        out.recipe = idea.recipe(plan)
        call("world.set_data", entity_id=plan.building, key=how["recipe_key"], value=out.recipe)
    call("world.set_data", entity_id=wanted, key="answer", value="build" if idea.shape else "none needed")
    ticks = 0
    while look()["stage"] != "ready":
        if ticks > 1000 or look()["stage"] == "":
            out.error = "it was never finished"
            return out
        call("sim.step", ticks=10)
        ticks += 10
    built = call("voxel.describe", entity_id=plan.building)
    out.tons = weigh(built, plan.material) - weigh(before, plan.material)
    out.reserve = call("voxel.check", entity_id=plan.building, most=1)["reserve_percent"]
    lap("build")
    call("sim.set_input", name=how["attack_input"], value=1)
    call("sim.step", ticks=1)
    call("sim.set_input", name=how["attack_input"], value=0)
    while out.ticks < LONGEST:
        call("sim.step", ticks=CHUNK)
        out.ticks += CHUNK
        now = call("voxel.describe", entity_id=plan.building, hash=True)
        out.lost, out.hash = 1 - now["voxels"] / built["voxels"], now["hash"]
        asked = look()
        if out.lost > FELL or asked["stage"] == "over":
            break
    if out.lost <= FELL and asked["stage"] == "over" and asked["result"] == "holds":
        after = call("voxel.check", entity_id=plan.building, most=1)
        out.holds, out.reserve = after["stands"], min(out.reserve, after["reserve_percent"])
    lap("attack")
    if picture:
        if out.lost > FELL:
            call("sim.step", ticks=FALLING)  # So that the picture shows it.
        out.picture = draw(call, plan, *picture)
        lap("picture")
    return out


def draw(call, plan, width, height):
    """A picture out of the test world, which nobody needs any more: without the wall on the near side and what hangs on it,
    without what stands around the posts, and with steel in a colour that can be seen in a small picture."""
    low, high = plan.low, plan.high
    front = min(post.z - post.deep for post in plan.posts)
    try:
        call("voxel.edit", entity_id=plan.building, recipe={"steps": [
            {"do": "carve", "box": {"min": point(0, 0, 0), "max": point(plan.size["x"], plan.size["y"], front)}}]})
        call("voxel.set_material", name=plan.material, look={"color": SIGNAL})
    except Refused:
        pass  # Then the picture shows less.
    for one in call("world.query", component="mesh_renderer", limit=10000)["matches"]:
        x, y, z = (one["position"][axis] - low[axis] for axis in "xyz")
        if -1 < x < plan.size["x"] and 0 <= y < plan.size["y"] and (-1 < z < front or any(
                abs(x - post.x) < post.wide and abs(z - post.z) < post.deep for post in plan.posts)):
            call("world.set_component", entity_id=one["entity_u64"], component="mesh_renderer", value={"visible": False})
    middle, wide = (low["x"] + high["x"]) / 2, high["x"] - low["x"]
    seen = call("render.screenshot", width=width, height=height, ui=False, post_fx=True, **{"from": {
        "position": {"x": middle - 0.22 * wide, "y": low["y"] + 0.2 * wide, "z": low["z"] - 0.5 * wide},
        "target": {"x": middle - 0.04 * wide, "y": low["y"] + 0.2 * wide, "z": low["z"] + 0.3 * wide}}})
    return seen["png_base64"]


def at_once(cores=None, load=None):
    """How many test worlds work at the same time: the cores that nothing else uses, without two for the game."""
    cores = cores or os.cpu_count() or 4
    load = os.getloadavg()[0] if load is None else load
    return max(1, cores // 3, min(16, int(cores - load) - 2))


class Workers:
    """Test worlds side by side. Results come in any order, but nothing that the program decides depends on it."""

    def __init__(self, binary, project, count):
        self.binary, self.project, self.count = binary, project, count
        self.pool, self.mine, self.worlds, self.wanted = concurrent.futures.ThreadPoolExecutor(count), threading.local(), [], None

    def run(self, question, work):
        """Calls `work` with a world, in one of the threads."""
        if self.wanted != question:
            raise Gone()
        if getattr(self.mine, "world", None) is None:
            self.mine.world = World(self.binary, self.project)
            self.worlds.append(self.mine.world)
        world = self.mine.world
        alarm = threading.Timer(STUCK, world.process.kill)
        alarm.start()
        try:
            return work(world)
        except (OSError, ValueError):
            self.mine.world = None
            self.worlds.remove(world)
            world.end()
            raise
        finally:
            alarm.cancel()

    def start(self, question, work):
        return self.pool.submit(self.run, question, work)

    def end(self):
        self.wanted = None
        self.pool.shutdown(cancel_futures=True)
        for world in self.worlds:
            world.end()


# Talking with the game.

class Rescuer:
    def __init__(self, game, binary, project, worlds=None, say=print):
        self.game, self.call, self.say = game, game.call, say
        self.binary, self.project, self.fixed = binary, project, worlds
        self.workers = self.wanted = self.number = None
        self.seen = self.told = 0.0
        self.report = {}

    def asked(self):
        return data_of(self.call, self.wanted)

    def tell(self, **data):
        """Writes texts where the game shows them. Every one is a sign of life, too."""
        self.told = time.monotonic()
        self.call("tx.batch", calls=[{"method": "world.set_data", "params": {"entity_id": self.wanted, "key": key, "value": value}}
                                     for key, value in {**data, "silent": 0}.items()])

    def watch(self, plan=None, copied=None):
        """Between two results: is it still wanted, and is the building still the one that was copied?"""
        now = time.monotonic()
        if now - self.seen < 0.5:
            return
        self.seen, asked = now, self.asked()
        if not asked["open"] or asked["number"] != self.number:
            raise Gone()
        if copied and self.call("voxel.describe", entity_id=plan.building, hash=True)["hash"] != copied:
            raise Changed()
        if now - self.told > 2:
            self.tell()

    def wait(self, futures, *watched):
        """Yields each future that is done, and keeps an eye on the game meanwhile."""
        left = set(futures)
        while left:
            done, left = concurrent.futures.wait(left, timeout=0.2, return_when=concurrent.futures.FIRST_COMPLETED)
            self.watch(*watched)
            yield from done

    @staticmethod
    def panel(slot, result=None, color="#ffffff10", border=0):
        """Change the labels, panel and frame together, including when the picture is missing."""
        entity = slot["entity_u64"]
        image = f"rescue {slot['data']['n']}"
        picture = result and result.picture
        calls = [{"method": "ui.give_image", "params": {"name": image, "png_base64": picture}}] if picture else []
        return calls + [
            {"method": "world.set_data", "params": {"entity_id": entity, "key": "idea", "value": result.idea.name if result else ""}},
            {"method": "world.set_data", "params": {"entity_id": entity, "key": "result", "value": result.line() if result else ""}},
            {"method": "world.set_component", "params": {"entity_id": entity, "component": "ui", "value": {
                "background": color, "border": border, "border_color": "#ffd75e"}}},
            {"method": "world.set_component", "params": {"entity_id": slot["frame"], "component": "ui", "value": {
                "image": image if picture else "", "show": bool(picture)}}}]

    def clear_board(self, slots):
        """A previous attempt or another instance of the program may have left a board behind."""
        if not slots:
            return
        given = {item["name"] for item in self.call("ui.list_files")["images"] if not item["path"]}
        calls = []
        for slot in slots:
            calls.extend(self.panel(slot))
            image = f"rescue {slot['data']['n']}"
            if image in given:
                calls.append({"method": "ui.remove_image", "params": {"name": image}})
        self.call("tx.batch", calls=calls)
        self.images = {}

    def show(self, slot, result, color="#ffffff10", border=0):
        image = f"rescue {slot['data']['n']}"
        calls = self.panel(slot, result, color, border)
        if not result.picture and image in self.images:
            calls.append({"method": "ui.remove_image", "params": {"name": image}})
        self.call("tx.batch", calls=calls)
        if result.picture:
            self.images[image] = slot["frame"]
        else:
            self.images.pop(image, None)

    def finish_board(self, slots, first, refinements, best):
        """Keep first-round positions. Offer empty places, then fallen ideas from the end, to the winner first."""
        if not slots or not best:
            return
        shown = first[:len(slots)]
        free = list(range(len(shown), len(slots)))
        free.extend(i for i in reversed(range(len(shown))) if not shown[i].holds)
        if best in shown:
            winner = shown.index(best)
        elif free:
            winner = free.pop(0)
        else:
            # All stand. Prefer replacing one that missed the reserve.
            winner = next((i for i in reversed(range(len(shown))) if not shown[i].good()), len(shown) - 1)
        self.show(slots[winner], best, HOLDS, border=4)
        others = (one for one in refinements if one is not best and one.good())
        for i, one in zip(free, others):
            self.show(slots[i], one, HOLDS)

    def forget_pictures(self):
        for image, frame in self.images.items():
            try:
                self.call("tx.batch", calls=[
                    {"method": "world.set_component", "params": {"entity_id": frame, "component": "ui", "value": {"image": "", "show": False}}},
                    {"method": "ui.remove_image", "params": {"name": image}}])
            except Refused:
                pass  # The game went back to a time before it.
        self.images = {}

    def search(self, how, slots):
        """Copies the game, tries out everything, and returns the plan, the copy's hash and all results."""
        begun = time.monotonic()
        self.tell(title="Looking at the building", says="")
        slots = [{**slot, "frame": find(self.call, f"name:{slot['data']['picture']}")[0]["entity_u64"]} for slot in slots]
        self.clear_board(slots)
        copy = self.call("scene.save", name="rescue", voxels=True, moments=False, quick=True)["scene"]
        building = find(self.call, how["building"])[0]["entity_u64"]
        question = object()
        self.workers.wanted = question

        def examine(world):
            world.reset(copy)
            copied = world.call("voxel.describe", entity_id=building, hash=True)["hash"]
            return copied, Plan(world.call, how)

        first = self.workers.start(question, examine)
        for _ in self.wait([first]):
            pass
        copied, plan = first.result()
        self.report = {"looked": time.monotonic() - begun, "worlds": self.workers.count, "rounds": []}
        if not plan.blown:
            raise ValueError("no post would go off")
        results, best, initial = [], None, []
        for turn in range(ROUNDS):
            ideas = first_round(plan) if turn == 0 else next_round(plan, best)
            if not ideas:
                break
            count = len(results) + len(ideas)
            work = {self.workers.start(question, lambda world, idea=idea: try_out(
                world, copy, how, plan, idea, lambda: self.workers.wanted is question)): (i, idea) for i, idea in enumerate(ideas)}
            tried = {}
            for future in self.wait(work, plan, copied):
                i, idea = work[future]
                try:
                    tried[idea] = future.result()
                except (OSError, Refused, ValueError) as error:
                    tried[idea] = Result(idea)
                    tried[idea].error = str(error)
                    self.say(f"  {idea.name}: {error}")
                done = tried[idea]
                if turn == 0 and i < len(slots):
                    self.show(slots[i], done, HOLDS if done.holds else FALLS)
                self.tell(title=f"{len(results) + len(tried)} of {count} tried", says=(
                    "Your charges go off in test worlds, each with other steel." if turn == 0 else "Now lighter versions of the best one." if best else "None is good enough yet. Now stronger ones."))
            fresh = [tried[idea] for idea in ideas]
            results += fresh
            if turn == 0:
                initial = fresh
            best = lightest(results)
            self.report["rounds"].append({"seconds": time.monotonic() - begun, "best": best and best.idea.name, "tons": best and best.tons})
        self.report["results"] = results
        self.finish_board(slots, initial, results[len(initial):], best)
        return plan, copied, results, best

    def answer(self, how, plan, copied, results, best):
        """Writes the steel under a lease, and only if the building is still the one that it was made for."""
        eligible = sum(one.good() for one in results)
        threshold = f"at least {RESERVE}% spare before and after the blast"
        write = lambda key, value, entity=self.wanted: {"method": "world.set_data", "params": {"entity_id": entity, "key": key, "value": value}}
        if best is None:
            near = min(results, key=lambda one: (not one.holds, -one.reserve if one.holds else one.lost, one.tons))
            what = (f"\"{near.idea.name}\" stands but has too little reserve" if near.holds
                    else f"\"{near.idea.name}\" comes nearest and still loses {100 * near.lost:.0f} % of the building")
            self.tell(title=f"None of {len(results)} is good enough", answer="nothing holds", says=f"I won't build any of them. I need {threshold}. {what}.")
            return False
        scope = {"EntitySubtree": {"root_id": plan.building}}
        if best.idea.shape:
            rank = f"the lightest of {eligible}" if eligible > 1 else "the only design"
            says = (f"I chose {best.idea.words()} ({best.tons:.1f} t, {best.reserve:.0f}% spare), "
                    f"{rank} to stand with {threshold}.")
            calls = [write(how["recipe_key"], best.recipe, plan.building), write("says", says), write("answer", "build"), write("silent", 0)]
        else:
            says = f"No steel needed. The building has {best.reserve:.0f}% spare. I require {threshold}."
            calls = [write("says", says), write("answer", "none needed"), write("silent", 0)]
        of = f"id:{self.wanted}"
        self.call("loom.claim_lease", agent=self.game.name, scope=scope, ttl_ticks=900)
        try:
            self.call("tx.batch", calls=calls, agent=self.game.name, expect=[
                {"check": "voxel_hash", "of": how["building"], "value": copied},
                {"check": "data", "of": of, "key": "open", "op": "==", "value": True}, {"check": "data", "of": of, "key": "number", "op": "==", "value": self.number}])
        except Refused:
            self.call("loom.release_lease", agent=self.game.name, scope=scope)
            raise
        self.say(says)
        while (stage := self.asked()["stage"]) in ("asking", "building"):
            time.sleep(0.2)
        self.call("loom.release_lease", agent=self.game.name, scope=scope)
        return stage in ("ready", "attack", "quiet", "over")

    def prove(self, plan, best):
        """When the charges have gone off in the game: did the same happen as in the test world?"""
        while (asked := self.asked())["number"] == self.number and asked["stage"] in ("ready", "attack", "quiet"):
            time.sleep(0.2)
        if asked["number"] != self.number or asked["stage"] != "over":
            return
        found = self.call("voxel.describe", entity_id=plan.building, hash=True)
        self.report["same"] = found["hash"] == best.hash
        self.tell(proof=(f"Exactly as in the test world: the same {found['voxels']:,} voxels, {found['hash'][:8]}." if self.report["same"]
                         else f"Not as in the test world: {found['hash'][:8]} instead of {best.hash[:8]}."))

    def help(self, asked):
        """Answers one question from beginning to end."""
        how, self.number, self.images = asked["how"], asked["number"], {}
        begun = time.monotonic()
        try:
            self.call("loom.register_agent", agent=self.game.name)
        except Refused:
            pass  # It is known already. If not, claiming the lease says so.
        self.tell(who=self.game.name, title=f"{self.game.name} has joined")
        self.say(f"question {self.number:.0f}")
        slots = [{**one, "data": data_of(self.call, one["entity_u64"])} for one in find(self.call, how["pictures"])]
        slots.sort(key=lambda one: one["data"]["n"])
        why = "The building changed while I looked"
        try:
            for _ in range(1 + AGAIN):
                self.workers = Workers(self.binary, self.project, self.fixed or at_once())
                try:
                    found = self.search(how, slots)
                    self.report["seconds"] = time.monotonic() - begun
                    plan, best = found[0], found[3]
                    self.workers.end()  # The game gets the cores back.
                    if self.answer(how, *found):
                        self.forget_pictures()
                        self.prove(plan, best)
                    return
                except Changed:
                    pass
                except Refused as error:
                    if error.code == CHECK_FAILED and self.asked()["number"] != self.number:
                        raise Gone() from error
                    if error.code == SOMEBODY_ELSES:
                        why = "Somebody else is working on the building"
                    elif error.code != CHECK_FAILED:
                        raise
                finally:
                    self.workers.end()
                self.tell(title="I begin again", says=f"{why}.")
            self.tell(title="I give up", says=f"{why}.", answer="gave up")
        except ValueError as error:
            self.tell(title="I give up", says=f"I don't understand this building: {error}.", answer="gave up")
        except Gone:
            self.say("not wanted any more")
        finally:
            self.forget_pictures()

    def stay(self, once=False):
        """Waits for questions until the game ends."""
        last = None
        while True:
            try:
                if self.wanted is None:
                    found = find(self.call, "tag:help wanted")
                    self.wanted = found[0]["entity_u64"] if found else None
                asked = self.asked() if self.wanted else {}
                if asked.get("open") and asked["number"] != last:
                    last = asked["number"]
                    self.help(asked)
                    if once:
                        return
            except Refused as error:
                self.say(error)
                self.wanted = None
            except (OSError, http.client.HTTPException):
                self.say("the game has ended")
                return
            time.sleep(0.2)


def lightest(results):
    """Of those that hold with a reserve. The order of the ideas decides between two of the same weight."""
    return min((one for one in results if one.good()), key=lambda one: round(one.tons, 3), default=None)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, help="where the game listens")
    parser.add_argument("--token", default=os.environ.get("CABAL_TOKEN"), help="what the game printed. Default: CABAL_TOKEN")
    parser.add_argument("--play", action="store_true", help="starts the game, too")
    parser.add_argument("--cabal", default=BINARY, help="the engine for the test worlds")
    parser.add_argument("--project", default=HERE, help="the folder of the game")
    parser.add_argument("--worlds", type=int, help="how many test worlds at once. Default: as many as there are free cores")
    parser.add_argument("--name", default=NAME)
    given = parser.parse_args()
    binary, playing = os.path.abspath(given.cabal), None
    if given.play:
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            given.port = given.port or free.getsockname()[1]
        given.token = given.token or secrets.token_hex(16)
        playing = subprocess.Popen([binary, "play", "load_bearing.game.json", "--project", given.project, "--http", str(given.port)],
                                   env={**os.environ, "CABAL_TOKEN": given.token}, stdout=subprocess.DEVNULL)
    if not given.port or not given.token:
        parser.error("give --port and --token, or --play")
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", given.port), timeout=1).close()
            break
        except OSError:
            time.sleep(0.2)
    try:
        Rescuer(Game(given.port, given.token, given.name), binary, given.project, given.worlds).stay()
    except KeyboardInterrupt:
        pass
    if playing:
        playing.wait()


if __name__ == "__main__":
    sys.exit(main())
