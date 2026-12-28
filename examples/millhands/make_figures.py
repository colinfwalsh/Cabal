#!/usr/bin/env python3
"""Makes the eight people of the mill, figures/*.glb: builds and clothes of their own, and one set of clips for all.

    examples/millhands/make_figures.py [DIRECTORY]

Everything comes from the numbers below and from examples/walker/make_figure.py, whose joints they share, so the people
belong to nobody else and every run gives the same bytes. The clips that work on something fit the lever, the winch and
the broom that build.py makes: both take the measures from here.
"""

import functools
import importlib.util
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("walker_figure", os.path.join(HERE, "..", "walker", "make_figure.py"))
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)
add, sub, scale, dot, cross, unit = w.add, w.sub, w.scale, w.dot, w.cross, w.unit
turn, times, back, rotate, angles, wave, between = w.turn, w.times, w.back, w.rotate, w.angles, w.wave, w.between
PLACE, ANKLE = w.PLACE, w.ANKLE_Y


SIDE = {"l": 1, "r": -1}


# --- Arms and legs that get to a place ---

def shoulder(pose, side):
    """Where an upper arm begins. "shrug" in a pose is how many metres the shoulders are drawn up, and a third of that ahead."""
    up = pose.get("shrug", 0)
    return add(PLACE[f"upper_arm_{side}"], (-0.15 * up * SIDE[side], up, up / 3))


def placed(hips_at, pose):
    """Where every joint is, and how it is turned."""
    out = {"root": ((0, 0, 0), (0, 0, 0, 1))}
    for name, parent, at in w.JOINTS[1:]:
        up, turned = out[parent]
        if name.startswith("upper_arm"):
            at = shoulder(pose, name[-1])
        here = hips_at if name == "hips" else add(up, rotate(turned, sub(at, PLACE[parent])))
        out[name] = here, times(turned, pose.get(name, (0, 0, 0, 1)))
    return out


GRIP = 0.075  # Metres from the wrist to the middle of a closed hand.
FINGERS = {s: unit(sub(PLACE[f"hand_{s}"], PLACE[f"forearm_{s}"])) for s in "lr"}  # Where the hand points at rest.


def reach(pose, hips_at, side, wrist, elbow, hand=None):
    """Bends shoulder and elbow so that the wrist is at `wrist`; the elbow points along `elbow`. `hand` is how the hand is
    turned in the room; without it, it goes on as the forearm does."""
    upper, fore, end = (PLACE[f"{n}_{side}"] for n in ("upper_arm", "forearm", "hand"))
    joints = placed(hips_at, pose)
    chest_at, chest = joints["chest"]
    top = add(chest_at, rotate(chest, sub(shoulder(pose, side), PLACE["chest"])))
    first, second = sub(fore, upper), sub(end, fore)
    a, b = math.sqrt(dot(first, first)), math.sqrt(dot(second, second))
    way = sub(wrist, top)
    far = math.sqrt(dot(way, way))
    if far > (a + b) * 0.995:  # Too far: the arm points there.
        way = scale(way, (a + b) * 0.995 / far)
        far = (a + b) * 0.995
        wrist = add(top, way)
    c = (a * a + far * far - b * b) / (2 * a * far)
    out = unit(sub(elbow, scale(way, dot(elbow, way) / (far * far))))
    bend = add(top, add(scale(way, c * a / far), scale(out, a * math.sqrt(max(0, 1 - c * c)))))
    hinge = unit(cross(sub(wrist, bend), sub(bend, top)))
    q_upper, q_fore = w.aim(first, sub(bend, top), hinge), w.aim(second, sub(wrist, bend), hinge)
    pose[f"upper_arm_{side}"] = times(back(chest), q_upper)
    pose[f"forearm_{side}"] = times(back(q_upper), q_fore)
    if hand:
        pose[f"hand_{side}"] = times(back(q_fore), hand)


def fist(side, along, stick):
    """How a hand is turned that points along `along` and closes around something that goes along `stick`."""
    along = unit(sub(along, scale(stick, dot(along, stick))))
    return w.aim(FINGERS[side], along, cross(scale(along, -1), stick)), along


def grab(pose, hips_at, side, at, stick, along, elbow):
    """A hand around a bar through `at`."""
    turned, points = fist(side, along, stick)
    reach(pose, hips_at, side, sub(at, scale(points, GRIP)), elbow, turned)


def stand(pose, hips_at, left, right, heel=0.0):
    """Both feet on the ground at (x, z)."""
    for side, (x, z) in (("l", left), ("r", right)):
        lift = heel if side == "r" else 0
        _, y, back_by = rotate(turn((1, 0, 0), lift), (0, ANKLE, -w.BALL_Z))
        w.leg(pose, hips_at, pose["hips"], side, (x, y, z + w.BALL_Z + back_by), lift, -lift)


def back_bent(pose, forward, yaw=0, roll=0, head=0.0):
    """Leans hips, spine and chest forward by so many degrees in all; `head` is what the head makes up for."""
    pose["hips"] = angles(forward * 0.4, yaw * 0.3, roll * 0.4)
    pose["spine"] = angles(forward * 0.35, yaw * 0.35, roll * 0.3)
    pose["chest"] = angles(forward * 0.25, yaw * 0.35, roll * 0.3)
    pose["neck"] = angles(-head * 0.45, -yaw * 0.4)
    pose["head"] = angles(-head * 0.55, -yaw * 0.4)


FEET = (0.105, 0.03), (-0.105, -0.03)


# --- What they work with, as seen from where they stand: x to the left, y up, z ahead ---

LEVER_SECONDS = 3.2
PULLED = 0.38  # When the lever is all the way down, as a part of the clip.
LEVER = {"pivot": (0, 0.2, 0.68), "length": 1.05, "away": -8, "pulled": 24}
WINCH_SECONDS = 1.6
WINCH = {"axle": (0, 1.02, 0.62), "radius": 0.25}
SWEEP_SECONDS = 1.7
# Where the hands hold it, in metres from the bristles, how near those come, and how far a push goes.
BROOM = {"length": 1.5, "right": 1.0, "left": 1.38, "near": 0.50, "push": 0.41}


def lever_angle(t):
    """Degrees from upright towards whoever pulls: a pull, a stop, and back."""
    return between([(0, LEVER["away"]), (PULLED, LEVER["pulled"]), (0.52, LEVER["pulled"]), (0.86, LEVER["away"]), (1, LEVER["away"])], t)


def lever_at(t, up):
    a = math.radians(lever_angle(t))
    x, y, z = LEVER["pivot"]
    return (x, y + up * math.cos(a), z - up * math.sin(a)), (0, math.cos(a), -math.sin(a))


def crank_at(t):
    a = 2 * math.pi * t
    x, y, z = WINCH["axle"]
    return x, y + WINCH["radius"] * math.cos(a), z + WINCH["radius"] * math.sin(a)


def broom_at(t):
    """The bristles and the way the stick points: a push over the floor, and back through the air."""
    push = between([(0, 0), (0.56, 1), (0.62, 1), (1, 0)], t)
    lift = 0.07 * math.sin(math.pi * min(1, max(0, (t - 0.60) / 0.38))) ** 2
    end = (-0.06 + 0.05 * wave(t), lift, BROOM["near"] + BROOM["push"] * push)
    top = (0.11, 1.22 - 0.05 * push, 0.10 + 0.20 * push)
    return end, unit(sub(top, end))


# --- Movements, as in walker/make_figure.py: moment from 0 to 1 -> (place of the hips, turns of the joints) ---

BACK = w.Gait(seconds=1.05, speed=0.8, down=0.64, lift=0.05, strike=-6, push=34, flat=(0.12, 0.40), ahead=-0.03)


def step_back(t):
    """Walking backwards: a careful walk the other way round."""
    return w.moving(BACK, 0.885, 0.010, 0.30, -3, 0.022, 4, 10, 24, 1 - t)


def idle(t):
    """Stands on one leg more than on the other, and changes now and then."""
    pose = {}
    side = between([(0, -1), (0.35, -1), (0.5, 1), (0.85, 1), (1, -1)], t)
    hips_at = (0.030 * side, 0.918 + 0.002 * wave(t, 3), 0)
    pose["hips"] = angles(0, 2 * side, 1.6 * side)
    stand(pose, hips_at, *FEET)
    pose["spine"] = angles(1.2 * wave(t, 3), 0, -1.6 * side)
    pose["chest"] = angles(-1.5 * wave(t, 3), -3 * side, -0.6 * side)
    pose["head"] = angles(2, 10 * wave(t) + 5 * wave(t, 2))
    w.arms(pose, 2 * wave(t + 0.2), 12, 5)
    return hips_at, pose


def talk(t):
    """One hand speaks, the other is on the hip."""
    pose = {}
    beat = max(0, wave(t, 4)) * (0.45 + 0.55 * max(0, wave(t + 0.1)))
    hips_at = (-0.028, 0.918, 0)
    back_bent(pose, 3 + 3 * beat, 6 * wave(t), -1.5)
    pose["head"] = angles(-2 + 5 * beat, 12 * wave(t + 0.15), 3 * wave(t, 2))
    stand(pose, hips_at, *FEET)
    reach(pose, hips_at, "l", (0.215, 1.00, 0.02), (1, -0.1, -0.7))
    reach(pose, hips_at, "r", (-0.24 - 0.10 * wave(t, 2), 1.10 + 0.19 * beat, 0.27 + 0.08 * beat), (-0.6, -1, -0.5))
    pose["hand_r"] = angles(-18 + 30 * beat, 0, 12 * wave(t, 2))
    return hips_at, pose


def explain(t):
    """Both hands show how big it was."""
    pose = {}
    wide = 0.5 - 0.5 * math.cos(2 * math.pi * t)
    high = 0.5 + 0.5 * wave(t, 2)
    hips_at = (0.02 * wave(t), 0.916, 0)
    back_bent(pose, 4, 7 * wave(t))
    pose["head"] = angles(3 * wave(t, 2), 14 * wave(t), 2)
    stand(pose, hips_at, *FEET)
    for side, s in SIDE.items():
        reach(pose, hips_at, side, (s * (0.13 + 0.23 * wide), 1.08 + 0.20 * high * (0.4 + 0.6 * wide), 0.33 - 0.05 * wide), (0.7 * s, -1, -0.4))
        pose[f"hand_{side}"] = angles(-20, 0, 16 * s * wide)
    return hips_at, pose


def listen(t):
    """Arms folded; a nod now and then."""
    pose = {}
    nod = max(0, wave(t, 3)) * (1 if 0.3 < t < 0.7 else 0)
    hips_at = (0.030, 0.917, 0)
    back_bent(pose, -2, 0, 1.6)
    pose["head"] = angles(3 + 9 * nod, 5 * wave(t), -3)
    stand(pose, hips_at, *FEET)
    up = 0.006 * wave(t, 2)
    reach(pose, hips_at, "r", (0.040, 1.205 + up, 0.205), (-1, -0.7, 0.1))
    pose["hand_r"] = angles(0, 24)
    reach(pose, hips_at, "l", (-0.030, 1.155 + up, 0.180), (1, -0.7, 0.1))
    pose["hand_l"] = angles(0, -24)
    return hips_at, pose


def lever(t):
    """Pulls with the whole weight, one foot in front."""
    pose = {}
    pull = (lever_angle(t) - LEVER["away"]) / (LEVER["pulled"] - LEVER["away"])
    hips_at = (0, 0.862 - 0.03 * pull, 0.06 - 0.19 * pull)
    back_bent(pose, 22 - 30 * pull, 0, 0, 10 - 14 * pull)
    stand(pose, hips_at, (0.11, 0.17), (-0.11, -0.20), 16 * (1 - pull))
    for side, s in SIDE.items():
        at, stick = lever_at(t, LEVER["length"] - (0.06 if side == "r" else 0.17))
        grab(pose, hips_at, side, at, stick, (-0.35 * s, 0, 1), (0.7 * s, -1, -0.3))
    return hips_at, pose


def winch(t):
    """Both hands on the handle of a crank, and the back goes along."""
    pose = {}
    x, y, z = crank_at(t)
    up, ahead = (y - WINCH["axle"][1]) / WINCH["radius"], (z - WINCH["axle"][2]) / WINCH["radius"]
    hips_at = (0, 0.835 + 0.025 * up, 0.02 + 0.06 * ahead)
    back_bent(pose, 24 - 9 * up + 9 * ahead, 0, 0, 12)
    stand(pose, hips_at, (0.13, 0.19), (-0.13, -0.17), 8 + 8 * ahead)
    for side, s in SIDE.items():
        grab(pose, hips_at, side, (0.09 * s, y, z), (s, 0, 0), (0, -0.25, 1), (0.8 * s, -0.8, -0.3))
    return hips_at, pose


def unwind(t):
    """The other way round, to let the load down."""
    return winch(1 - t)


def sweep(t):
    """Meant to be laid over a walk, from the spine up: the legs do what they do."""
    end, stick = broom_at(t)
    push = (end[2] - BROOM["near"]) / BROOM["push"]
    hips_at, pose = (0, 0.90, 0), {}
    stand_still = angles(4)
    pose["hips"] = stand_still
    pose["spine"] = angles(6 + 8 * push, 6 + 7 * push)  # The right shoulder goes with the push.
    pose["chest"] = angles(6 + 8 * push, 6 + 7 * push)
    pose["neck"] = angles(6)
    pose["head"] = angles(8 - 10 * push, -10 - 10 * push)
    for side, along, elbow in (("r", (0.25, -0.1, 1), (-0.8, -0.8, -0.5)), ("l", (-0.5, 0.1, 0.9), (1, -0.5, -0.2))):
        grab(pose, hips_at, side, add(end, scale(stick, BROOM["right" if side == "r" else "left"])), stick, along, elbow)
    return hips_at, pose


def startle(t):
    """The noise goes through the whole body: down into the knees, the shoulders up to the ears, the hands before the chest.
    Then the head comes out again."""
    k = between([(0, 0), (0.16, 1), (0.45, 0.92), (1, 0.12)], t)
    out = between([(0, 0), (0.45, 0), (1, 1)], t)  # How far the head is out again.
    pose = {"shrug": 0.075 * k}
    hips_at = (0, 0.918 - 0.15 * k, -0.07 * k)
    back_bent(pose, 26 * k)
    pose["neck"], pose["head"] = angles(20 * k * (1 - out)), angles(-16 * k * (1 - out) - 12 * out)  # Drawn in like a tortoise.
    stand(pose, hips_at, (0.12, 0.10 * k + 0.03), (-0.12, -0.12 * k - 0.03), 12 * k)
    for side, s in SIDE.items():
        reach(pose, hips_at, side, (s * (0.25 - 0.13 * k), 0.96 + 0.14 * k, 0.04 + 0.22 * k), (0.35 * s, -1, -0.5))
        pose[f"hand_{side}"] = angles(-20 * k)
    return hips_at, pose


def look(t):
    """Looks at what has happened, one hand on the breast, the shoulders not quite down again."""
    hips_at, pose = idle(0)
    pose["shrug"] = 0.022
    pose["spine"], pose["chest"] = angles(-3), angles(-4 + wave(t, 2))
    pose["neck"], pose["head"] = angles(-3, 4 * wave(t)), angles(-5, 8 * wave(t))
    reach(pose, hips_at, "r", (-0.065, 1.245 + 0.005 * wave(t, 2), 0.165), (-0.7, -1, 0), w.aim(FINGERS["r"], (0.85, 0.5, 0.05), (0, 0, -1)))
    reach(pose, hips_at, "l", (0.27, 0.93, 0.08), (0.6, -0.5, -1))
    return hips_at, pose


def peer(t):
    """The same without a hand: leans to one side to see past something, and to the other."""
    hips_at, pose = idle(0)
    side = between([(0, 0), (0.2, 1), (0.45, 1), (0.65, -0.7), (0.88, -0.7), (1, 0)], t)
    pose["shrug"] = 0.03
    pose["spine"], pose["chest"] = angles(5, 0, -7 * side), angles(4, 0, -7 * side)
    pose["neck"], pose["head"] = angles(4, 0, 3 * side), angles(-9, 4 * side, 5 * side)
    for which, s in SIDE.items():
        reach(pose, hips_at, which, (s * 0.26 + 0.04 * side, 0.94, 0.14), (0.6 * s, -0.5, -1))
    return hips_at, pose


def heed(t):
    """Meant for the neck up: the head goes up to where the horn hangs, to one side of it and to the other."""
    hips_at, pose = idle(0)
    pose["neck"], pose["head"] = angles(-14, 5 * wave(t)), angles(-15, 11 * wave(t), 3 * wave(t))
    return hips_at, pose


def glance(t):
    """Meant for the neck up, once: a look over the shoulder while the legs go on."""
    hips_at, pose = idle(0)
    k = between([(0, 0), (0.25, 1), (0.7, 1), (1, 0)], t)
    pose["neck"], pose["head"] = angles(-4 * k, 36 * k), angles(-6 * k, 48 * k)
    return hips_at, pose


TRIP_SECONDS, HELP_SECONDS = 1.1, 1.7
APART = 1.12  # Metres between somebody on their knees and somebody who helps them up. Their right hands meet in the middle.


def on_knees(k, hand=0.0, breath=0.0, low=0.0):
    """From standing (0) to one knee (1). `hand` is how far the right hand is held out, `low` how near the left one is to the floor."""
    pose = {"shrug": 0.02 * k}
    hips_at = (0, 0.918 - 0.40 * k, -0.02 * k)
    back_bent(pose, (30 + 3 * breath) * k * (1 - 0.6 * hand) + 42 * low, 0, 0, 16 * k + 24 * hand * k + 24 * low)
    for side, x, z, heel in (("l", 0.11, 0.03 - 0.40 * k, 78 * k), ("r", -0.12, -0.03 + 0.30 * k, 0)):
        _, y, back_by = rotate(turn((1, 0, 0), heel), (0, ANKLE, -w.BALL_Z))
        w.leg(pose, hips_at, pose["hips"], side, (x, y, z + w.BALL_Z + back_by), heel, -0.6 * heel)
    rest = (0.25 - 0.09 * k, 0.95 - 0.36 * k, 0.05 + 0.09 * k)  # On the thigh.
    reach(pose, hips_at, "l", tuple(a + (b - a) * low for a, b in zip(rest, (0.24, 0.12, 0.52))), (1, 0, -0.6))
    knee = (-0.25 + 0.10 * k, 0.95 - 0.36 * k, 0.05 + 0.26 * k)
    reach(pose, hips_at, "r", tuple(a + (b - a) * hand for a, b in zip(knee, (0, 0.92 + 0.14 * (1 - k), APART / 2 - 0.05))), (-0.8, -0.6, -0.3))
    return hips_at, pose


def trip(t):
    """Down on one knee and one hand, fast, and back up from the hand."""
    return on_knees(between([(0, 0), (0.42, 1), (1, 1)], t), low=between([(0, 0), (0.45, 1), (0.6, 1), (1, 0)], t))


def knees(t):
    """Stays there and gets some breath."""
    return on_knees(1, breath=wave(t))


def helped(t):
    """The right hand goes out, is taken, and up it goes."""
    return on_knees(between([(0, 1), (0.42, 1), (0.92, 0), (1, 0)], t), between([(0, 0), (0.26, 1), (0.84, 1), (1, 0)], t))


def help_up(t):
    """The other one of the two: bends down, takes the hand, and leans back to pull."""
    k = between([(0, 0), (0.26, 1), (0.42, 1), (0.9, 0), (1, 0)], t)
    hand = between([(0, 0), (0.26, 1), (0.84, 1), (1, 0)], t)
    up = between([(0, 1), (0.42, 1), (0.92, 0), (1, 0)], t)
    pose = {}
    hips_at = (0, 0.916 - 0.11 * k, -0.10 * k)
    back_bent(pose, 38 * k, 0, 0, 10 * k)
    stand(pose, hips_at, (0.12, 0.14 * k + 0.03), (-0.12, -0.16 * k - 0.03), 10 * k)
    there = (0, 0.92 + 0.14 * (1 - up), APART / 2 - 0.05)
    reach(pose, hips_at, "r", tuple(a + (b - a) * hand for a, b in zip((-0.25, 0.95, 0.05), there)), (-0.8, -0.6, -0.3))
    reach(pose, hips_at, "l", tuple(a + (b - a) * hand for a, b in zip((0.25, 0.95, 0.05), (0.13, there[1] + 0.05, there[2] + 0.02))), (0.8, -0.6, -0.3))
    return hips_at, pose


def turn_away(t):
    """Not here: one hand stops, the other arm shows to the left, again and again."""
    pose = {}
    k = 0.5 - 0.5 * math.cos(2 * math.pi * t)
    hips_at = (0.02, 0.905, 0)
    back_bent(pose, 6, 16 * k, 0, 4)
    pose["head"] = angles(0, 14 - 20 * k)
    stand(pose, hips_at, (0.15, 0.08), (-0.13, -0.08))
    reach(pose, hips_at, "l", (0.36 + 0.40 * k, 1.36 + 0.10 * k, 0.36 - 0.22 * k), (0.6, -1, -0.3))
    pose["hand_l"] = angles(0, 0, 10 * k)
    reach(pose, hips_at, "r", (-0.20, 1.36, 0.46), (-0.7, -1, 0))
    pose["hand_r"] = angles(-60)
    return hips_at, pose


def pant(t):
    """Out of breath, the hands on the knees, and the head comes up to look."""
    pose = {}
    breath = wave(t, 3)
    up = between([(0, 0), (0.35, 0), (0.5, 1), (0.8, 1), (1, 0)], t)
    hips_at = (0, 0.835, -0.15)
    back_bent(pose, 50 - 6 * up + 3 * breath, 0, 0, 22 + 26 * up)
    stand(pose, hips_at, (0.15, 0.02), (-0.15, 0.0))
    for side, s in SIDE.items():
        reach(pose, hips_at, side, (s * 0.15, 0.60, 0.13), (0.9 * s, 0.2, -0.5))
        pose[f"hand_{side}"] = angles(20)
    return hips_at, pose


def point(t):
    """Look there: one arm out, and the head goes from the others to it."""
    pose = {}
    k = between([(0, 0), (0.12, 1), (0.62, 1), (0.78, 0), (1, 0)], t)
    hips_at = (0.028, 0.917, 0)
    back_bent(pose, 2 * k, 10 * k, 1.5)
    pose["head"] = angles(-10 * k, 26 * (1 - k) - 4)
    stand(pose, hips_at, *FEET)
    reach(pose, hips_at, "r", (-0.26 + 0.10 * k, 0.95 + 0.62 * k, 0.05 + 0.50 * k), (-0.8, -1, -0.2))
    reach(pose, hips_at, "l", (0.215, 1.00, 0.02), (1, -0.1, -0.7))
    return hips_at, pose


def carry(t):
    """Leans against the weight in front. The hands find the crate by themselves."""
    hips_at, pose = idle(0)
    pose["spine"], pose["chest"], pose["neck"], pose["head"] = angles(-4), angles(-4), angles(4), angles(5)
    for side, s in SIDE.items():
        reach(pose, hips_at, side, (s * 0.2, 1.04, 0.30), (0.8 * s, -1, -0.5))
    return hips_at, pose


def beckon(t):
    """This way: the arm goes up and out, and in."""
    hips_at, pose = idle(0)
    k = 0.5 - 0.5 * math.cos(2 * math.pi * t)
    pose["spine"], pose["chest"], pose["head"] = angles(2, -8), angles(2, -8), angles(-4, 10)
    reach(pose, hips_at, "r", (-0.52 + 0.34 * k, 1.52 + 0.14 * math.sin(2 * math.pi * t), 0.20 + 0.16 * k), (-1, -0.6, -0.4))
    reach(pose, hips_at, "l", (0.215, 1.00, 0.02), (1, -0.1, -0.7))
    return hips_at, pose


STOOP_SECONDS, STOOPED = 1.3, 0.42  # The hands are at their lowest at that part of it.


def stoop(t, deep=1.0):
    """Down with bent knees, a moment there, and up. For taking and putting down."""
    k = deep * between([(0, 0), (STOOPED, 1), (0.55, 1), (1, 0)], t)
    pose = {}
    hips_at = (0, 0.920 - 0.26 * k, -0.14 * k)
    back_bent(pose, 46 * k, 0, 0, 22 * k)
    stand(pose, hips_at, (0.12, 0.05), (-0.12, -0.05), 14 * k)
    for side, s in SIDE.items():
        reach(pose, hips_at, side, (s * (0.27 - 0.06 * k), 0.95 - 0.33 * k, 0.05 + 0.46 * k), (0.8 * s, -0.6, -0.8))
    return hips_at, pose


def lean(t):
    """The same for what stands at the height of a table."""
    return stoop(t, 0.34)


def rise(t):
    """The end of getting up: from a crouch with the hands on the knees."""
    k = between([(0, 1), (0.25, 0.95), (1, 0)], t)
    pose = {}
    hips_at = (0, 0.919 - 0.42 * k, -0.10 * k)
    back_bent(pose, 52 * k, 0, 0, 20 * k - 4)
    stand(pose, hips_at, (0.13, 0.16 * k + 0.03), (-0.13, -0.14 * k - 0.03), 30 * k)
    for side, s in SIDE.items():
        reach(pose, hips_at, side, (s * (0.27 - 0.11 * k), 0.95 - 0.33 * k, 0.05 + 0.34 * k), (0.9 * s, -0.2, -0.8))
    return hips_at, pose


# Name, seconds, movement, whether it begins again, and the joint from which on it matters.
CLIPS = [
    ("idle", 7.0, idle, True, None), ("walk", w.WALK.seconds, w.walk, True, None), ("run", w.RUN.seconds, w.run, True, None),
    ("back", BACK.seconds, step_back, True, None), ("fall", 1.2, w.fall, True, None),
    ("talk", 5.0, talk, True, None), ("explain", 4.2, explain, True, None), ("listen", 6.0, listen, True, None),
    ("lever", LEVER_SECONDS, lever, True, None), ("winch", WINCH_SECONDS, winch, True, None),
    ("unwind", WINCH_SECONDS, unwind, True, None),
    ("stoop", STOOP_SECONDS, stoop, False, None), ("lean", STOOP_SECONDS, lean, False, None), ("rise", 1.5, rise, False, None),
    ("startle", 0.8, startle, False, None), ("trip", TRIP_SECONDS, trip, False, None), ("knees", 1.6, knees, True, None),
    ("helped", HELP_SECONDS, helped, False, None), ("help", HELP_SECONDS, help_up, False, None),
    ("turn away", 1.1, turn_away, True, None), ("pant", 4.4, pant, True, None), ("point", 4.6, point, True, None),
    ("sweep", SWEEP_SECONDS, sweep, True, "spine"), ("look", 3.0, look, True, "spine"), ("peer", 3.6, peer, True, "spine"),
    ("carry", 0.5, carry, True, "spine"), ("beckon", 1.1, beckon, True, "spine"),
    ("heed", 2.6, heed, True, "neck"), ("glance", 1.1, glance, False, "neck"),
]


def broom_in_hand():
    """Where the bristles are and how the stick is turned, as seen from the right hand: the same at every moment."""
    seen = []
    for k in range(20):
        hips_at, pose = sweep(k / 20)
        end, stick = broom_at(k / 20)
        at, hand = placed(hips_at, pose)["hand_r"]
        ahead = unit(cross(cross(stick, (0, 0, 1)), stick))  # Where the broom's own z goes, so that its head lies across.
        turned = w.from_axes(cross(stick, ahead), stick, ahead)
        seen.append((rotate(back(hand), sub(end, at)), times(back(hand), turned)))
    first = seen[0]
    for at, _ in seen:
        assert math.dist(at, first[0]) < 0.01, "the hand slips along the broom"
    return seen[7]


# --- The file: as few keys as the movement needs ---

EXACT = 0.35  # Degrees by which a joint may be off between two keys.


def joints_below(name):
    out = {name}
    for joint, parent, _ in w.JOINTS:
        if parent in out:
            out.add(joint)
    return out


def apart(a, b):
    return math.degrees(2 * math.acos(min(1, abs(dot(a, b)))))


def middle(a, b, t):
    if dot(a, b) < 0:
        b = scale(b, -1)
    return unit(add(scale(a, 1 - t), scale(b, t)))


@functools.cache
def thinned(seconds, movement, again, first):
    """The poses of a movement at 60 a second, those of them that are enough for EXACT, and the joints that turn."""
    fine = max(8, round(seconds * 60))
    poses = [movement(k / fine) for k in range(fine)]
    poses.append(poses[0] if again else movement(1))
    joints = [j for j, _, _ in w.JOINTS if j in poses[0][1] and (first is None or j in joints_below(first))]
    keys = 1
    while True:
        spots = [round(k * fine / keys) for k in range(keys + 1)]
        worst = 0
        for a, b in zip(spots, spots[1:]):
            for i in range(a + 1, b):
                t = (i - a) / (b - a)
                worst = max(worst, max(apart(middle(poses[a][1][j], poses[b][1][j], t), poses[i][1][j]) for j in joints))
        if worst <= EXACT or keys == fine:
            return fine, poses, spots, joints
        keys += 1


def thin_clip(out, size, name, seconds, movement, again, first):
    """All tracks share their moments, and there are as few of these as EXACT allows."""
    fine, poses, spots, joints = thinned(seconds, movement, again, first)
    made = {"name": name, "samplers": [], "channels": []}
    at = out.floats("SCALAR", [(k * seconds / fine,) for k in spots], True)

    def track(joint, part, values):
        made["channels"].append({"sampler": len(made["samplers"]), "target": {"node": w.NUMBER[joint], "path": part}})
        made["samplers"].append({"input": at, "output": values})

    if first is None:
        track("hips", "translation", out.floats("VEC3", [scale(poses[k][0], size) for k in spots]))
    if any(poses[k][1].get("shrug") for k in spots):
        for side in SIDE:
            track(f"upper_arm_{side}", "translation", out.floats("VEC3", [scale(sub(shoulder(poses[k][1], side), PLACE["chest"]), size) for k in spots]))
    for joint in joints:
        turns = [poses[k][1][joint] for k in spots]
        if first is None and all(apart(q, (0, 0, 0, 1)) < 0.05 for q in turns):
            continue
        for k in range(1, len(turns)):
            if dot(turns[k], turns[k - 1]) < 0:
                turns[k] = scale(turns[k], -1)
        track(joint, "rotation", out.put("h", "VEC4", [[round(x * 32767) for x in q] for q in turns], 5122, whole=True))
    return made


# --- Bodies ---

SKINS = {"pale": (0.70, 0.43, 0.31), "ruddy": (0.62, 0.33, 0.22), "olive": (0.47, 0.28, 0.17), "brown": (0.23, 0.115, 0.06), "dark": (0.10, 0.05, 0.03)}
HAIRS = {"black": (0.02, 0.015, 0.012), "brown": (0.08, 0.04, 0.02), "fair": (0.42, 0.26, 0.10), "red": (0.30, 0.09, 0.03), "grey": (0.38, 0.37, 0.35)}


def ring_around(b, y, wide, deep, ahead, follows, spread=(0, 2 * math.pi), sides=16):
    """Points around the body, each with the joints it follows by its own place."""
    first = len(b.points)
    whole = spread[1] - spread[0] >= 2 * math.pi - 1e-6
    for i in range(sides):
        a = spread[0] + (spread[1] - spread[0]) * i / (sides if whole else sides - 1)
        x, z = wide * math.sin(a), ahead + deep * math.cos(a)
        b.points.append((x, y, z))
        b.follows.append(follows(x / wide))
    return first


def legs_share(hips, shin):
    """What a skirt or an apron follows at some height: the hips by `hips`, and of the rest the leg that is nearer."""
    def follows(x):
        left = 0.5 + 0.5 * math.sin(math.pi / 2 * max(-1, min(1, x * 1.15)))
        out = {"thigh_l": (1 - hips) * left * (1 - shin), "thigh_r": (1 - hips) * (1 - left) * (1 - shin),
               "shin_l": (1 - hips) * left * shin, "shin_r": (1 - hips) * (1 - left) * shin}
        if hips:  # A corner can follow four joints. Whoever is near the hips has no use for the shins.
            assert not shin
            out["hips"] = hips
        return {j: s for j, s in out.items() if s > 0.004}
    return follows


# Height, half the width and the depth of a skirt, and how far it follows the hips and the shins.
SKIRT = [(1.03, 0.148, 0.106, 0.9, 0), (0.95, 0.170, 0.128, 0.85, 0), (0.86, 0.188, 0.148, 0.6, 0), (0.74, 0.200, 0.165, 0.36, 0),
         (0.60, 0.212, 0.182, 0.12, 0), (0.46, 0.226, 0.200, 0, 0.3)]


def skirt(b, material, hem=0.23, wide=1.0):
    """From the waist to the hem, closed below, so that nobody sees that it is hollow."""
    rows = [*SKIRT, (0.36, 0.236, 0.212, 0, 0.6), (hem, 0.246, 0.222, 0, 0.7)]
    rings = [ring_around(b, y, x * (1 + (wide - 1) * (1.03 - y)), z * (1 + (wide - 1) * (1.03 - y)), 0, legs_share(hips, shin)) for y, x, z, hips, shin in rows]
    for above, below in zip(rings, rings[1:]):
        for i in range(16):
            j = (i + 1) % 16
            b.triangles[material] += [(above + i, below + i, above + j), (above + j, below + i, below + j)]
    b.points.append((0, hem + 0.12, 0))
    b.follows.append({"thigh_l": 0.2, "thigh_r": 0.2, "shin_l": 0.3, "shin_r": 0.3})
    b.triangles[material] += [(rings[-1] + i, len(b.points) - 1, rings[-1] + (i + 1) % 16) for i in range(16)]


def shoulder_of(b, side, material):
    """A round shoulder and the slope from the neck to it, so that no gap opens when an arm goes up or ahead."""
    s, arm = SIDE[side], f"upper_arm_{side}"
    at = PLACE[arm]
    first = len(b.points)
    b.ball(add(at, (-0.010 * s, -0.006, 0)), (0.064, 0.066, 0.064), arm, material, 6)
    for i in range(first, len(b.points)):
        b.follows[i] = w.shared("chest", arm, 0.55)
    b.tube([(at_, (0, 0, deep), (-0.35 * high, -s * high, 0), who, material) for at_, high, deep, who in [
        ((0.035 * s, 1.468, -0.006), 0.030, 0.046, {"chest": 1}), ((0.085 * s, 1.440, -0.006), 0.036, 0.056, w.shared("chest", arm, 0.15)),
        ((0.130 * s, 1.415, -0.004), 0.040, 0.058, w.shared("chest", arm, 0.35)), ((0.172 * s, 1.395, 0), 0.044, 0.056, w.shared("chest", arm, 0.55))]])


def thumb(b, side, material):
    """Lies beside the palm, on the side that is ahead when the arms hang."""
    hand = f"hand_{side}"
    along = unit(sub(PLACE[hand], PLACE[f"forearm_{side}"]))
    at = add(PLACE[hand], (0, 0, 0.026))
    b.tube(w.limb(at, add(at, add(scale(along, 0.075), (0, 0, 0.022))), [(0, 0.012, {hand: 1}, material), (0.5, 0.013, {hand: 1}, material), (0.9, 0.010, {hand: 1}, material), (1.05, 0.004, {hand: 1}, material)]))


def stocking(b, side, material):
    """A leg from the knee down. Nobody sees more of it under a skirt, and a bent thigh would push through."""
    shin, foot = f"shin_{side}", f"foot_{side}"
    b.tube(w.limb(w.PLACE[shin], w.PLACE[foot], [(0.1, 0.046, {shin: 1}, material), (0.35, 0.056, {shin: 1}, material), (0.7, 0.046, {shin: 1}, material),
                                                 (0.95, 0.040, w.shared(shin, foot, 0.2), material), (1.05, 0.040, w.shared(shin, foot, 0.5), material)]))


def apron(b, material, girth, over_skirt=False, hem=0.42, bib=True):
    """A cloth before the belly and the legs. Over a skirt it is a part of the same surface, further out: with other corners
    or another share of the legs the skirt would show through where a leg bends."""
    up = lambda low, high, part: lambda x: w.shared(low, high, part)
    rows = [(1.34, 0.100, 0.122, up("spine", "chest", 0.9), 0.75)] if bib else []
    rows += [(1.22, 0.150, 0.112, up("spine", "chest", 0.35), 1.0), (1.10, 0.150, 0.108, up("hips", "spine", 0.75), 1.25), (1.00, 0.160, 0.112, up("hips", "spine", 0.25), 1.35)]
    if over_skirt:
        rows = [(*row[:-1], 3 * math.pi / 8) for row in rows[:-1]] + [(y, x + 0.012, z + 0.012, legs_share(hips, shin), 3 * math.pi / 8) for y, x, z, hips, shin in SKIRT]
    else:
        rows += [(0.88, 0.172, 0.126, legs_share(0.75, 0), 1.35), (0.74, 0.180, 0.142, legs_share(0.4, 0), 1.3), (0.58, 0.186, 0.152, legs_share(0.22, 0), 1.25), (hem, 0.192, 0.160, legs_share(0, 0.25), 1.2)]
    outer, inner, corners = [], [], 7 if over_skirt else 9
    for y, x, z, follows, reach_round in rows:
        g = 1 + (girth - 1) * max(0, 1 - abs(y - 1.05) / 0.4)
        outer.append(ring_around(b, y, x * g + 0.012, z * g + 0.014, 0, follows, (-reach_round, reach_round), corners))
        inner.append(ring_around(b, y, x * g + 0.002, z * g - 0.002, 0, follows, (-reach_round, reach_round), corners))
    t = b.triangles[material]
    for r in range(len(rows) - 1):
        for i in range(corners - 1):
            a, c = outer[r] + i, outer[r + 1] + i
            t += [(a, c, a + 1), (a + 1, c, c + 1)]
            a, c = inner[r] + i, inner[r + 1] + i
            t += [(a, a + 1, c), (a + 1, c + 1, c)]
        for i, flip in ((0, False), (corners - 1, True)):
            a, c, d, e = outer[r] + i, outer[r + 1] + i, inner[r] + i, inner[r + 1] + i
            t += [(a, c, d), (d, c, e)] if flip else [(a, d, c), (d, e, c)]
    for r, flip in ((0, False), (len(rows) - 1, True)):
        for i in range(corners - 1):
            a, c = outer[r] + i, inner[r] + i
            t += [(a, c, a + 1), (a + 1, c, c + 1)] if flip else [(a, a + 1, c), (a + 1, c + 1, c)]


def person(skin, hair, shirt, trousers, girth=1.0, sleeves=False, vest=None, hat=None, head="short", beard=None, dress=None, apron_of=None, shawl=None, shoes=(0.035, 0.03, 0.03)):
    """A body with its clothes. Colours are linear, as glTF has them."""
    materials, numbers = [], {}

    def coloured(name, colour, rough):
        if colour is not None:
            numbers[name] = len(materials)
            materials.append((name, colour, rough))
        return numbers.get(name)

    m_skin, m_hair = coloured("skin", SKINS[skin], 0.55), coloured("hair", HAIRS[hair], 0.75)
    m_mouth = coloured("mouth", tuple(round(part * share, 4) for part, share in zip(SKINS[skin], (0.62, 0.34, 0.36))), 0.6)
    m_shirt, m_legs, m_shoes = coloured("shirt", shirt, 0.88), coloured("trousers", trousers if dress is None else dress, 0.92), coloured("shoes", shoes, 0.55)
    m_vest, m_hat, m_dress = coloured("vest", vest, 0.85), coloured("hat", hat[1] if hat else None, 0.9), coloured("dress", dress, 0.92)
    m_apron, m_shawl = coloured("apron", apron_of, 0.9), coloured("shawl", shawl, 0.92)
    b = w.Body(len(materials))
    top = m_vest if m_vest is not None else m_shirt
    belt = m_dress if m_dress is not None else m_legs

    def g(y):  # The belly carries most of what somebody weighs more.
        return 1 + (girth - 1) * math.exp(-((y - 1.08) / 0.17) ** 2) * 1.0 + (girth - 1) * 0.35
    s = w.shared
    torso = [
        (0.83, 0.110, 0.085, {"hips": 1}, m_legs), (0.88, 0.150, 0.105, {"hips": 1}, m_legs), (0.95, 0.152, 0.108, {"hips": 1}, belt),
        (1.00, 0.142, 0.100, s("hips", "spine", 0.3), top), (1.05, 0.137, 0.097, s("hips", "spine", 0.5), top),
        (1.12, 0.136, 0.096, s("hips", "spine", 0.85), top), (1.20, 0.146, 0.102, s("spine", "chest", 0.3), top),
        (1.28, 0.162, 0.110, s("spine", "chest", 0.7), top), (1.36, 0.182, 0.112, {"chest": 1}, top), (1.41, 0.186, 0.098, {"chest": 1}, m_shirt),
        (1.45, 0.140, 0.078, {"chest": 1}, m_shirt), (1.485, 0.062, 0.064, s("chest", "neck", 0.5), m_skin),
        (1.53, 0.050, 0.054, {"neck": 1}, m_skin), (1.58, 0.050, 0.052, s("neck", "head", 0.5), m_skin)]
    b.tube([((0, y, 0.028 * (g(y) - 1) / 0.3 if y < 1.3 else 0), (0, 0, deep * g(y)), (wide * (1 + (g(y) - 1) * 0.8), 0, 0), who, m) for y, wide, deep, who, m in torso])
    b.ball((0, 1.665, 0.015), (0.076, 0.112, 0.092), "head", m_skin, 8)
    b.ball((0, 1.655, 0.108), (0.013, 0.022, 0.016), "head", m_skin, 4)
    for x in (-0.03, 0.03):
        b.ball((x, 1.685, 0.094), (0.009, 0.011, 0.012), "head", m_hair, 4)
    b.ball((0, 1.617, 0.097), (0.021, 0.0045, 0.009), "head", m_mouth, 4)
    for x in (-0.077, 0.077):
        b.ball((x, 1.665, 0.01), (0.012, 0.026, 0.017), "head", m_skin, 4)
    if head != "bald":
        b.ball((0, 1.70, -0.008), (0.083, 0.095, 0.092), "head", m_hair, 8)
    if head == "bald":
        b.ball((0, 1.665, -0.022), (0.082, 0.052, 0.080), "head", m_hair, 6)
    if head == "bun":
        b.ball((0, 1.735, -0.098), (0.046, 0.044, 0.042), "head", m_hair, 5)
    if head == "long":
        b.ball((0, 1.60, -0.055), (0.078, 0.125, 0.052), "head", m_hair, 6)
    if beard == "full":
        b.ball((0, 1.588, 0.055), (0.056, 0.052, 0.050), "head", m_hair, 5)
    if beard:
        b.ball((0, 1.628, 0.103), (0.036, 0.010, 0.014), "head", m_hair, 4)
    kind = hat[0] if hat else None
    if kind == "cap":
        b.ball((0, 1.762, -0.012), (0.106, 0.034, 0.112), "head", m_hat, 5)
        b.ball((0, 1.742, 0.090), (0.066, 0.009, 0.046), "head", m_hat, 4)
    if kind == "scarf":
        b.ball((0, 1.700, -0.016), (0.092, 0.104, 0.100), "head", m_hat, 8)
        b.ball((0, 1.612, -0.082), (0.058, 0.050, 0.040), "head", m_hat, 5)
    if kind == "bowler":
        b.ball((0, 1.765, -0.004), (0.090, 0.070, 0.098), "head", m_hat, 6)
        b.ball((0, 1.738, -0.002), (0.122, 0.009, 0.134), "head", m_hat, 4)
    for side in ("l", "r"):
        w.arm(b, side, m_shirt, m_skin, 0.5, m_shirt if sleeves else None)
        shoulder_of(b, side, m_shirt)
        thumb(b, side, m_skin)
        if dress is None:
            w.trouser_leg(b, side, m_legs, m_shoes, 1.0 + (girth - 1) * 0.5)
        else:
            stocking(b, side, m_legs)
        w.shoe(b, side, m_shoes)
    if dress is not None:
        skirt(b, m_dress, wide=1.0 + (girth - 1) * 0.6)
    if apron_of is not None:
        apron(b, m_apron, girth, over_skirt=dress is not None, hem=0.50)
    if shawl is not None:
        b.tube([((0, y, z), (0, 0, deep), (wide, 0, 0), who, m_shawl) for y, z, wide, deep, who in [
            (1.24, -0.012, 0.205, 0.135, {"chest": 1}), (1.33, -0.008, 0.222, 0.138, {"chest": 1}), (1.41, -0.004, 0.212, 0.120, {"chest": 1}),
            (1.47, 0, 0.130, 0.092, {"chest": 1}), (1.50, 0, 0.074, 0.072, w.shared("chest", "neck", 0.5))]])
    return b, materials


# Who they are: a name, how tall as a part of 1.76 m, and what they wear.
PEOPLE = [
    ("carter", 1.00, person("ruddy", "brown", (0.55, 0.52, 0.44), (0.075, 0.052, 0.034), vest=(0.045, 0.040, 0.038), hat=("cap", (0.10, 0.075, 0.05)))),
    ("stoker", 1.03, person("brown", "black", (0.055, 0.10, 0.19), (0.05, 0.085, 0.16), girth=1.22, beard="lip")),
    ("spinner", 0.94, person("pale", "fair", (0.50, 0.47, 0.42), (0.1, 0.1, 0.1), sleeves=True, head="bun", dress=(0.075, 0.11, 0.15), apron_of=(0.55, 0.53, 0.47))),
    ("weaver", 0.92, person("olive", "black", (0.30, 0.10, 0.07), (0.1, 0.1, 0.1), girth=1.1, sleeves=True, dress=(0.13, 0.055, 0.045), hat=("scarf", (0.06, 0.20, 0.17)))),
    ("smith", 1.05, person("pale", "red", (0.33, 0.30, 0.26), (0.06, 0.055, 0.05), girth=1.08, head="bald", beard="full", apron_of=(0.12, 0.055, 0.025))),
    ("hand", 0.97, person("dark", "black", (0.42, 0.16, 0.05), (0.13, 0.11, 0.08), girth=0.95, hat=("cap", (0.05, 0.055, 0.06)))),
    ("packer", 0.95, person("ruddy", "grey", (0.20, 0.23, 0.16), (0.1, 0.1, 0.1), girth=1.14, sleeves=True, head="long", dress=(0.10, 0.10, 0.095), shawl=(0.33, 0.30, 0.27))),
    ("clerk", 1.01, person("olive", "brown", (0.62, 0.60, 0.55), (0.035, 0.036, 0.042), sleeves=True, vest=(0.055, 0.060, 0.080), hat=("bowler", (0.02, 0.018, 0.018)), beard="lip")),
]


def main(directory):
    os.makedirs(directory, exist_ok=True)
    for name, size, (b, materials) in PEOPLE:
        w.save(os.path.join(directory, f"{name}.glb"), b, materials, lambda out: [thin_clip(out, size, *one) for one in CLIPS],
               "examples/millhands/make_figures.py", size)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "figures"))
