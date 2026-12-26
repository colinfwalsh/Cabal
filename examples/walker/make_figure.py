#!/usr/bin/env python3
"""Makes figure.glb: a person with 20 joints who can stand, walk, run, wave and fall.

    examples/walker/make_figure.py [FILE]

Everything comes from the numbers below, so the figure belongs to nobody else and every run gives the same bytes. It
looks along +Z, as glTF asks for, and its left is at +X. In the clips it stays on the spot: a foot on the ground moves
back as fast as the figure would walk, and the engine finds out that speed by itself.
"""

import json
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
KEYS_PER_SECOND = 30
SIDES = 12

# Where the joints are in the pose at rest, in metres, and what each hangs on.
JOINTS = [
    ("root", None, (0, 0, 0)),
    ("hips", "root", (0, 0.93, 0)),
    ("spine", "hips", (0, 1.05, 0)),
    ("chest", "spine", (0, 1.25, 0)),
    ("neck", "chest", (0, 1.48, 0)),
    ("head", "neck", (0, 1.57, 0.01)),
]
for side, s in (("l", 1), ("r", -1)):
    JOINTS += [
        (f"upper_arm_{side}", "chest", (0.178 * s, 1.395, 0)),
        (f"forearm_{side}", f"upper_arm_{side}", (0.31 * s, 1.16, -0.01)),
        (f"hand_{side}", f"forearm_{side}", (0.41 * s, 0.93, 0.01)),
        (f"thigh_{side}", "hips", (0.095 * s, 0.90, 0)),
        (f"shin_{side}", f"thigh_{side}", (0.095 * s, 0.49, 0.012)),
        (f"foot_{side}", f"shin_{side}", (0.095 * s, 0.085, 0)),
        (f"toe_{side}", f"foot_{side}", (0.095 * s, 0.025, 0.125)),
    ]
PLACE = {name: at for name, _, at in JOINTS}
PARENT = {name: parent for name, parent, _ in JOINTS}
NUMBER = {name: i for i, (name, _, _) in enumerate(JOINTS)}
HEEL_Z, BALL_Z, ANKLE_Y = -0.06, 0.125, 0.085

MATERIALS = [
    ("skin", (0.62, 0.36, 0.23), 0.55),
    ("shirt", (0.72, 0.16, 0.08), 0.85),
    ("trousers", (0.05, 0.09, 0.20), 0.9),
    ("shoes", (0.035, 0.03, 0.03), 0.5),
    ("hair", (0.06, 0.03, 0.015), 0.7),
]


# --- Vectors and turns (x, y, z, w) ---

def add(a, b): return tuple(x + y for x, y in zip(a, b))
def sub(a, b): return tuple(x - y for x, y in zip(a, b))
def scale(a, k): return tuple(x * k for x in a)
def dot(a, b): return sum(x * y for x, y in zip(a, b))
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def unit(a): return scale(a, 1 / math.sqrt(dot(a, a)))


def turn(axis, degrees):
    half = math.radians(degrees) / 2
    return (*scale(axis, math.sin(half)), math.cos(half))


def times(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz)


def back(q): return (-q[0], -q[1], -q[2], q[3])
def rotate(q, v): return times(times(q, (*v, 0)), back(q))[:3]


def angles(pitch=0, yaw=0, roll=0):
    """Degrees: pitch leans forward (about x), yaw turns to the left (about y), roll tips to the right (about z)."""
    return times(times(turn((0, 1, 0), yaw), turn((1, 0, 0), pitch)), turn((0, 0, 1), roll))


def from_axes(x, y, z):
    """The turn that takes the axes of the room to three others."""
    m = ((x[0], y[0], z[0]), (x[1], y[1], z[1]), (x[2], y[2], z[2]))
    w = math.sqrt(max(0, 1 + m[0][0] + m[1][1] + m[2][2])) / 2
    if w > 0.1:
        return ((m[2][1] - m[1][2]) / (4 * w), (m[0][2] - m[2][0]) / (4 * w), (m[1][0] - m[0][1]) / (4 * w), w)
    i = max(range(3), key=lambda k: m[k][k])
    j, k = (i + 1) % 3, (i + 2) % 3
    r = math.sqrt(1 + m[i][i] - m[j][j] - m[k][k])
    q = [0, 0, 0, (m[k][j] - m[j][k]) / (2 * r)]
    q[i], q[j], q[k] = r / 2, (m[j][i] + m[i][j]) / (2 * r), (m[k][i] + m[i][k]) / (2 * r)
    return tuple(q)


def aim(rest, now, hinge):
    """Turns a bone that points along `rest` so that it points along `now` and still bends about `hinge`."""
    def axes(along, side):
        y = unit(along)
        z = unit(cross(side, y))
        return cross(y, z), y, z
    return times(from_axes(*axes(now, hinge)), back(from_axes(*axes(rest, (1, 0, 0)))))


# --- Body ---

class Body:
    def __init__(self, materials=len(MATERIALS)):
        self.points, self.follows = [], []
        self.triangles = [[] for _ in range(materials)]

    def tube(self, rings):
        """A closed skin around rings: (centre, one half axis, the other, who it follows, material up to the next)."""
        first = len(self.points)
        for centre, u, v, follows, _ in rings:
            for i in range(SIDES):
                a = 2 * math.pi * i / SIDES
                self.points.append(add(centre, add(scale(u, math.cos(a)), scale(v, math.sin(a)))))
                self.follows.append(follows)
        for r in range(len(rings) - 1):
            for i in range(SIDES):
                a, b = first + r * SIDES + i, first + r * SIDES + (i + 1) % SIDES
                self.triangles[rings[r][4]] += [(a, b, a + SIDES), (b, b + SIDES, a + SIDES)]
        for ring, flip in ((0, True), (len(rings) - 1, False)):
            middle = len(self.points)
            self.points.append(rings[ring][0])
            self.follows.append(rings[ring][3])
            for i in range(SIDES):
                a, b = first + ring * SIDES + i, first + ring * SIDES + (i + 1) % SIDES
                self.triangles[rings[ring][4]].append((b, a, middle) if flip else (a, b, middle))

    def ball(self, centre, size, joint, material, rows=6):
        rings = []
        for r in range(rows + 1):
            a = math.pi * (0.04 + 0.92 * r / rows)
            k = math.sin(a)
            rings.append((add(centre, (0, -size[1] * math.cos(a), 0)), (0, 0, size[2] * k), (size[0] * k, 0, 0), {joint: 1}, material))
        self.tube(rings)

    def normals(self):
        sums = [(0, 0, 0)] * len(self.points)
        for t in (t for part in self.triangles for t in part):
            a, b, c = (self.points[i] for i in t)
            n = cross(sub(b, a), sub(c, a))
            for i in t:
                sums[i] = add(sums[i], n)
        return [unit(s) for s in sums]


def shared(low, high, part):
    return {low: 1 - part, high: part}


def limb(a, c, spots):
    """Rings around the way from a to c: (part of the way, radius, who it follows, material up to the next)."""
    along = unit(sub(c, a))
    v = unit(cross((0, 0, 1), along))
    u = cross(along, v)
    return [(add(a, scale(sub(c, a), t)), scale(v, r), scale(u, r), who, m) for t, r, who, m in spots]


def arm(b, side, upper, skin, sleeve=0.5, lower=None):
    """An arm with a hand. The sleeve ends at `sleeve` of the upper arm, or goes to the wrist if `lower` has a material."""
    arm, fore, hand = f"upper_arm_{side}", f"forearm_{side}", f"hand_{side}"
    bare = skin if lower is None else lower
    b.tube(limb(PLACE[arm], PLACE[fore], [
        (-0.12, 0.040, shared("chest", arm, 0.4), upper), (0.02, 0.058, shared("chest", arm, 0.6), upper),
        (0.18, 0.055, {arm: 1}, upper), (0.45, 0.053, {arm: 1}, upper), (sleeve, 0.043 if lower is None else 0.050, {arm: 1}, bare),
        (0.85, 0.039 if lower is None else 0.046, shared(arm, fore, 0.15), bare),
        (1.0, 0.038 if lower is None else 0.045, shared(arm, fore, 0.5), bare)]) + limb(PLACE[fore], PLACE[hand], [
            (0.15, 0.039 if lower is None else 0.045, shared(arm, fore, 0.85), bare), (0.4, 0.037 if lower is None else 0.042, {fore: 1}, bare),
            (0.85, 0.027 if lower is None else 0.036, shared(fore, hand, 0.1), skin),
            (1.0, 0.026, shared(fore, hand, 0.5), skin), (1.12, 0.036, {hand: 1}, skin), (1.35, 0.038, {hand: 1}, skin),
            (1.6, 0.028, {hand: 1}, skin), (1.72, 0.012, {hand: 1}, skin)]))


def trouser_leg(b, side, trousers, shoes, wide=1.0):
    thigh, shin, foot = f"thigh_{side}", f"shin_{side}", f"foot_{side}"
    b.tube(limb(PLACE[thigh], PLACE[shin], [
        (-0.08, 0.060 * wide, shared("hips", thigh, 0.4), trousers), (0.06, 0.084 * wide, shared("hips", thigh, 0.6), trousers),
        (0.2, 0.084 * wide, {thigh: 1}, trousers), (0.5, 0.073 * wide, {thigh: 1}, trousers),
        (0.88, 0.058 * wide, shared(thigh, shin, 0.15), trousers), (1.0, 0.056 * wide, shared(thigh, shin, 0.5), trousers)])
        + limb(PLACE[shin], PLACE[foot], [
            (0.12, 0.056 * wide, shared(thigh, shin, 0.85), trousers), (0.35, 0.056 * wide, {shin: 1}, trousers),
            (0.7, 0.047 * wide, {shin: 1}, trousers), (0.95, 0.046 * wide, {shin: 1}, trousers), (1.0, 0.030, shared(shin, foot, 0.5), shoes)]))


def shoe(b, side, shoes):
    """From heel to tip. The sole lies on the ground."""
    foot, toe, s = f"foot_{side}", f"toe_{side}", 1 if side == "l" else -1
    x = PLACE[foot][0]
    rings = []
    for z, high, wide, who in [
            (-0.068, 0.045, 0.022, {foot: 1}), (-0.055, 0.085, 0.036, {foot: 1}), (-0.01, 0.105, 0.041, {foot: 1}),
            (0.04, 0.088, 0.043, {foot: 1}), (0.095, 0.060, 0.049, shared(foot, toe, 0.15)), (0.125, 0.052, 0.050, shared(foot, toe, 0.5)),
            (0.155, 0.046, 0.046, shared(foot, toe, 0.9)), (0.185, 0.036, 0.034, {toe: 1}), (0.198, 0.022, 0.018, {toe: 1})]:
        rings.append(((x + 0.004 * s, high / 2, z), (wide, 0, 0), (0, high / 2, 0), who, shoes))
    b.tube(rings)
    # A round tube has a round sole: press everything near the ground flat.
    for i in range(len(b.points) - len(rings) * SIDES - 2, len(b.points)):
        px, py, pz = b.points[i]
        b.points[i] = (px, 0.0 if py < 0.013 else py, pz)


def body():
    b = Body()
    skin, shirt, trousers, shoes, hair = range(5)
    torso = [
        (0.83, 0.110, 0.085, {"hips": 1}, trousers), (0.88, 0.150, 0.105, {"hips": 1}, trousers),
        (0.95, 0.152, 0.108, {"hips": 1}, trousers), (1.00, 0.142, 0.100, shared("hips", "spine", 0.3), shirt),
        (1.05, 0.137, 0.097, shared("hips", "spine", 0.5), shirt), (1.12, 0.136, 0.096, shared("hips", "spine", 0.85), shirt),
        (1.20, 0.146, 0.102, shared("spine", "chest", 0.3), shirt), (1.28, 0.162, 0.110, shared("spine", "chest", 0.7), shirt),
        (1.36, 0.182, 0.112, {"chest": 1}, shirt), (1.41, 0.186, 0.098, {"chest": 1}, shirt),
        (1.45, 0.140, 0.078, {"chest": 1}, shirt), (1.485, 0.058, 0.060, shared("chest", "neck", 0.5), skin),
        (1.53, 0.050, 0.054, {"neck": 1}, skin), (1.58, 0.050, 0.052, shared("neck", "head", 0.5), skin),
    ]
    b.tube([((0, y, 0), (0, 0, deep), (wide, 0, 0), who, m) for y, wide, deep, who, m in torso])
    b.ball((0, 1.665, 0.015), (0.076, 0.112, 0.092), "head", skin, 8)
    b.ball((0, 1.70, -0.008), (0.083, 0.095, 0.092), "head", hair, 8)
    b.ball((0, 1.655, 0.108), (0.013, 0.022, 0.016), "head", skin, 4)
    for x in (-0.03, 0.03):
        b.ball((x, 1.685, 0.094), (0.009, 0.011, 0.012), "head", hair, 4)
    for side in ("l", "r"):
        arm(b, side, shirt, skin)
        trouser_leg(b, side, trousers, shoes)
        shoe(b, side, shoes)
    return b


# --- Movements: each gives the turns of the joints and the place of the hips at a moment from 0 to 1 ---

def between(points, t):
    """A smooth curve through (moment, value), standing still at each."""
    for (t0, a), (t1, b) in zip(points, points[1:]):
        if t <= t1:
            s = (t - t0) / (t1 - t0)
            return a + (b - a) * s * s * (3 - 2 * s)
    return points[-1][1]


class Gait:
    """Two legs that take turns. `down` is the part of the cycle for which a foot is on the ground."""

    def __init__(self, seconds, speed, down, lift, strike, push, flat, ahead):
        self.seconds, self.speed, self.down, self.lift = seconds, speed, down, lift
        self.strike, self.push, self.flat, self.ahead = strike, push, flat, ahead

    def on_ground(self, t):
        """Ankle (y, z) and pitch of a foot that has been down since 0."""
        ground = self.ahead + self.speed * self.seconds * (self.down / 2 - t)
        pitch = between([(0, self.strike), (self.flat[0], 0), (self.flat[1], 0), (self.down, self.push)], t)
        pivot = HEEL_Z if pitch < 0 else BALL_Z
        _, y, z = rotate(turn((1, 0, 0), pitch), (0, ANKLE_Y, -pivot))
        return y, ground + pivot + z, pitch

    def foot(self, t):
        t %= 1
        if t <= self.down:
            return self.on_ground(t)
        # In the air: from where it left to where it lands. It starts and ends at the speed it has there, but no faster
        # than a third of a metre per swing, or a runner's foot would shoot far ahead before it comes down.
        e = 1e-4
        length = 1 - self.down
        s = (t - self.down) / length
        out = []
        for i in range(3):
            a, before = self.on_ground(self.down)[i], self.on_ground(self.down - e)[i]
            b, after = self.on_ground(0)[i], self.on_ground(e)[i]
            va, vb = (a - before) / e * length, (after - b) / e * length
            if i == 1:
                va, vb = max(va, -0.33), max(vb, -0.33)
            out.append(a * (2 * s**3 - 3 * s**2 + 1) + va * (s**3 - 2 * s**2 + s) + b * (3 * s**2 - 2 * s**3) + vb * (s**3 - s**2))
        out[0] += self.lift * math.sin(math.pi * s) ** 2
        return tuple(out)


def leg(pose, hips_at, hips_turn, side, foot_at, pitch, toe):
    """Bends hip and knee so that the ankle is at `foot_at`."""
    thigh, shin, foot = (PLACE[f"{n}_{side}"] for n in ("thigh", "shin", "foot"))
    top = add(hips_at, rotate(hips_turn, sub(thigh, PLACE["hips"])))
    upper, lower = sub(shin, thigh), sub(foot, shin)
    a, b = math.sqrt(dot(upper, upper)), math.sqrt(dot(lower, lower))
    way = sub(foot_at, top)
    far = math.sqrt(dot(way, way))
    assert far < (a + b) * 0.9995, f"the leg is too short: {far:.3f} m of {a + b:.3f} m"
    hinge = rotate(hips_turn, (1, 0, 0))
    ahead = unit(cross(hinge, scale(way, -1)))
    c = (a * a + far * far - b * b) / (2 * a * far)
    knee = add(top, add(scale(way, c * a / far), scale(ahead, a * math.sqrt(max(0, 1 - c * c)))))
    q_thigh, q_shin = aim(upper, sub(knee, top), hinge), aim(lower, sub(foot_at, knee), hinge)
    q_foot = turn((1, 0, 0), pitch)
    pose[f"thigh_{side}"] = times(back(hips_turn), q_thigh)
    pose[f"shin_{side}"] = times(back(q_thigh), q_shin)
    pose[f"foot_{side}"] = times(back(q_shin), q_foot)
    pose[f"toe_{side}"] = turn((1, 0, 0), toe)


def arms(pose, swing, bend, out):
    """`swing` is how far the left arm is forward, in degrees; the right one is as far back."""
    for side, s in (("l", 1), ("r", -1)):
        # At rest the arms stand off by about 25 degrees.
        pose[f"upper_arm_{side}"] = times(turn((1, 0, 0), -swing * s + 4), turn((0, 0, 1), (-25 + out) * s))
        pose[f"forearm_{side}"] = times(turn((1, 0, 0), -bend - max(0, swing * s) * 0.5), turn((0, 0, 1), 6 * s))


def wave(t, k=1): return math.sin(2 * math.pi * k * t)


def moving(gait, height, bob, high_at, lean, sway, twist, swing, bend, t):
    pose = {}
    hips_at = (sway * -wave(t + 0.0), height + bob * math.cos(4 * math.pi * (t - high_at)), 0)
    hips_turn = angles(lean * 0.4, twist * -math.cos(2 * math.pi * t), 2.0 * wave(t))
    pose["hips"] = hips_turn
    for side, shift in (("r", 0), ("l", 0.5)):
        y, z, pitch = gait.foot(t + shift)
        x = PLACE[f"foot_{side}"][0] * 0.8
        leg(pose, hips_at, hips_turn, side, (x, y, z), pitch, -max(0, pitch) * (1 if (t + shift) % 1 <= gait.down else 0.3))
    pose["spine"] = angles(lean * 0.3, twist * 0.9 * math.cos(2 * math.pi * t), -1.5 * wave(t))
    pose["chest"] = angles(lean * 0.3, twist * 0.9 * math.cos(2 * math.pi * t), -0.5 * wave(t))
    pose["neck"] = angles(-lean * 0.4, -twist * 0.4 * math.cos(2 * math.pi * t))
    pose["head"] = angles(-lean * 0.5, -twist * 0.4 * math.cos(2 * math.pi * t))
    arms(pose, swing * math.cos(2 * math.pi * (t - 0.02)), bend, 8)
    return hips_at, pose


WALK = Gait(seconds=1.0, speed=1.2, down=0.6, lift=0.05, strike=-17, push=52, flat=(0.1, 0.32), ahead=-0.06)
RUN = Gait(seconds=0.68, speed=3.0, down=0.32, lift=0.20, strike=-4, push=46, flat=(0.04, 0.12), ahead=-0.10)


def idle(t):
    pose = {}
    breath = wave(t)
    hips_at = (0.012 * wave(t), 0.922 + 0.002 * breath, 0)
    pose["hips"] = angles(0, 0, 0.8 * wave(t))
    for side, s in (("l", 1), ("r", -1)):
        leg(pose, hips_at, pose["hips"], side, (0.105 * s, ANKLE_Y, 0.02 * s), 0, 0)
    pose["spine"] = angles(1.2 * breath, 0, -0.8 * wave(t))
    pose["chest"] = angles(-1.5 * breath)
    pose["head"] = angles(1, 4 * wave(t))
    arms(pose, 1.5 * wave(t + 0.2), 10, 5)
    return hips_at, pose


def walk(t): return moving(WALK, 0.885, 0.016, 0.30, 4, 0.018, 6, 24, 14, t)
def run(t): return moving(RUN, 0.862, 0.030, 0.43, 16, 0.008, 9, 42, 78, t)


def greet(t):
    """The right arm is up and the hand goes to and fro. Meant to be laid over another clip."""
    hips_at, pose = idle(0)
    pose["upper_arm_r"] = times(turn((1, 0, 0), -12), turn((0, 0, 1), -128))
    pose["forearm_r"] = turn((0, 0, 1), -32 + 24 * wave(t))
    pose["hand_r"] = turn((0, 0, 1), 12 * wave(t - 0.12))
    return hips_at, pose


def fall(t):
    """In the air: arms up and out, legs looking for the ground."""
    pose = {"hips": angles(8), "spine": angles(6), "chest": angles(4, 6 * wave(t)), "neck": angles(8), "head": angles(8)}
    for side, s, shift in (("l", 1, 0), ("r", -1, 0.5)):
        k = wave(t + shift)
        pose[f"thigh_{side}"] = times(turn((1, 0, 0), -28 - 20 * k), turn((0, 0, 1), 9 * s))
        pose[f"shin_{side}"] = turn((1, 0, 0), 48 - 18 * k)
        pose[f"foot_{side}"] = turn((1, 0, 0), 20)
        pose[f"upper_arm_{side}"] = times(turn((1, 0, 0), -20 * k), turn((0, 0, 1), (62 + 10 * wave(t + shift, 2)) * s))
        pose[f"forearm_{side}"] = times(turn((1, 0, 0), -30 + 14 * k), turn((0, 0, 1), 18 * s))
    return PLACE["hips"], pose


CLIPS = [("idle", 3.0, idle), ("walk", WALK.seconds, walk), ("run", RUN.seconds, run), ("wave", 0.8, greet), ("fall", 1.2, fall)]


# --- File ---

class File:
    def __init__(self):
        self.data, self.views, self.accessors = bytearray(), [], []

    def put(self, code, kind, rows, comp, bounds=False, whole=False):
        while len(self.data) % 4:
            self.data.append(0)
        start = len(self.data)
        for row in rows:
            self.data += struct.pack("<%d%s" % (len(row), code), *row)
        self.views.append({"buffer": 0, "byteOffset": start, "byteLength": len(self.data) - start})
        a = {"bufferView": len(self.views) - 1, "componentType": comp, "count": len(rows), "type": kind}
        if whole:
            a["normalized"] = True
        if bounds:
            real = [struct.unpack("<%df" % len(r), struct.pack("<%df" % len(r), *r)) for r in rows]
            a["min"], a["max"] = [min(c) for c in zip(*real)], [max(c) for c in zip(*real)]
        self.accessors.append(a)
        return len(self.accessors) - 1

    def floats(self, kind, rows, bounds=False):
        return self.put("f", kind, [[round(x, 6) + 0.0 for x in r] for r in rows], 5126, bounds)


def weights_of(follows):
    """Up to four joints with shares of 255 that add up to 255."""
    pairs = [(NUMBER[j], round(w * 255)) for j, w in follows.items() if w > 0]
    pairs[0] = (pairs[0][0], 255 - sum(w for _, w in pairs[1:]))
    pairs += [(0, 0)] * (4 - len(pairs))
    return [j for j, _ in pairs], [w for _, w in pairs]


def clip(out, name, seconds, movement):
    """A movement that begins again when it is over, with KEYS_PER_SECOND poses of all joints it moves."""
    keys = round(seconds * KEYS_PER_SECOND)
    poses = [movement(k / keys) for k in range(keys)]
    poses.append(poses[0])
    made = {"name": name, "samplers": [], "channels": []}
    at = out.floats("SCALAR", [(k * seconds / keys,) for k in range(keys + 1)], True)

    def track(joint, part, kind, values):
        made["channels"].append({"sampler": len(made["samplers"]), "target": {"node": NUMBER[joint], "path": part}})
        made["samplers"].append({"input": at, "output": out.floats(kind, values)})

    track("hips", "translation", "VEC3", [p[0] for p in poses])
    for joint, _, _ in JOINTS:
        if joint in poses[0][1]:
            track(joint, "rotation", "VEC4", [p[1][joint] for p in poses])
    return made


def save(path, b, materials, clips, generator, size=1):
    """Writes a body and what `clips` makes in the File it is given. `size` makes the whole person taller."""
    out = File()
    follows = [weights_of(f) for f in b.follows]
    attributes = {
        "POSITION": out.floats("VEC3", [scale(p, size) for p in b.points], True),
        "NORMAL": out.floats("VEC3", b.normals()),
        "JOINTS_0": out.put("B", "VEC4", [j for j, _ in follows], 5121),
        "WEIGHTS_0": out.put("B", "VEC4", [w for _, w in follows], 5121, whole=True),
    }
    primitives = []
    for m, triangles in enumerate(b.triangles):
        numbers = [(i,) for t in triangles for i in t]
        primitives.append({"attributes": attributes, "indices": out.put("H", "SCALAR", numbers, 5123), "material": m})
    binds = [(1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, -x * size, -y * size, -z * size, 1) for _, _, (x, y, z) in JOINTS]
    animations = clips(out)

    nodes = []
    for name, parent, at in JOINTS:
        node = {"name": name}
        if parent:
            node["translation"] = [round(x * size, 6) for x in sub(at, PLACE[parent])]
        children = [NUMBER[n] for n, p, _ in JOINTS if p == name]
        if children:
            node["children"] = children
        nodes.append(node)
    nodes.append({"name": "figure", "mesh": 0, "skin": 0})
    text = json.dumps({
        "asset": {"version": "2.0", "generator": generator},
        "scene": 0, "scenes": [{"nodes": [0, len(nodes) - 1]}], "nodes": nodes,
        "meshes": [{"name": "figure", "primitives": primitives}],
        "skins": [{"joints": list(range(len(JOINTS))), "inverseBindMatrices": out.floats("MAT4", binds)}],
        "materials": [{"name": n, "pbrMetallicRoughness": {"baseColorFactor": [*c, 1], "metallicFactor": 0, "roughnessFactor": r}}
                      for n, c, r in materials],
        "animations": animations, "accessors": out.accessors, "bufferViews": out.views,
        "buffers": [{"byteLength": len(out.data) + -len(out.data) % 4}],
    }, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    data = bytes(out.data) + bytes(-len(out.data) % 4)
    whole = struct.pack("<III", 0x46546C67, 2, 28 + len(text) + len(data))
    whole += struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(data), 0x004E4942) + data
    with open(path, "wb") as f:
        f.write(whole)
    print(f"{path}: {len(whole)} bytes, {len(b.points)} vertices, {sum(map(len, b.triangles))} triangles")


def main(path):
    save(path, body(), MATERIALS, lambda out: [clip(out, *one) for one in CLIPS], "examples/walker/make_figure.py")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "figure.glb"))
