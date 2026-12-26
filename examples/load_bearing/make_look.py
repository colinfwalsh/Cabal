#!/usr/bin/env python3
"""Makes everything in "Load-bearing" that one sees and that isn't built of voxels: the pictures of its surfaces and the
models of its lamps, trees and hills.

    examples/load_bearing/make_look.py              # all of it, about a minute
    examples/load_bearing/make_look.py gravel lamp  # only these

Everything is drawn from formulas and seeded generators, like the pictures of examples/mill, whose tools it uses. So it
belongs to nobody else, and every run gives the same bytes. After a change run build.py, because the game knows its
pictures by their hash.
"""

import importlib.util
import json
import math
import multiprocessing
import os
import random
import struct
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
TEXTURES, MODELS = os.path.join(HERE, "textures"), os.path.join(HERE, "models")
found = importlib.util.spec_from_file_location("mill_textures", os.path.join(HERE, "..", "mill", "make_textures.py"))
drawn = importlib.util.module_from_spec(found)
found.loader.exec_module(drawn)
sys.path.insert(0, HERE)
import look  # noqa: E402  Where the trees and the weeds stand.
smooth, layers, noise, half = drawn.smooth, drawn.layers, drawn.noise, drawn.half


def picture(name):
    return os.path.join(TEXTURES, name + ".png")


def surface(name, size, repeat_mm, ramps, at, bumps=1, patches=None):
    """Draws one surface. `at(x, y)` answers its height in millimetres, the number of a colour ramp and how light it is.
    `bumps` makes the picture of its normals so many times smaller. With `patches`, patches larger than an eighth of the
    picture keep only this part of their difference: from afar they would show how often the picture repeats."""
    rows = [[at(x, y) for x in range(size)] for y in range(size)]
    if patches is not None:
        rows = evened(rows, size, ramps, patches)
    drawn.write_colors(picture(name), size, ramps, lambda x, y: rows[y][x][1:])
    height = [[here[0] for here in row] for row in rows]
    for _ in range(bumps - 1):
        height, size = half(height), size // 2
    drawn.write_normals(picture(name + "_normal"), size, repeat_mm, height)


def evened(rows, size, ramps, keep, parts=8):
    tones = [[0.2126 * r + 0.7152 * g + 0.0722 * b for r, g, b in colors] for colors, _ in ramps]
    step = size // parts

    def tone(kind, light):
        dark, middle, bright = tones[kind]
        light = min(1, max(0, light))
        return dark + (middle - dark) * 2 * light if light < 0.5 else middle + (bright - middle) * (2 * light - 1)

    for _ in range(2):  # What is cut off at black and white makes the first time fall short.
        means = [[sum(tone(kind, light) for row in rows[j * step:(j + 1) * step] for _, kind, light in row[i * step:(i + 1) * step]) / step ** 2
                  for i in range(parts)] for j in range(parts)]
        middle = sum(map(sum, means)) / parts ** 2
        places = [(int(f) % parts, (int(f) + 1) % parts, f % 1) for f in ((n + 0.5) / step - 0.5 + parts for n in range(size))]
        result = []
        for y, row in enumerate(rows):
            a, b, v = places[y]
            across = [(1 - v) * means[a][i] + v * means[b][i] for i in range(parts)]
            line = []
            for x, (height, kind, light) in enumerate(row):
                c, d, u = places[x]
                off = (1 - u) * across[c] + u * across[d] - middle
                line.append((height, kind, light - (1 - keep) * off / (tones[kind][2] - tones[kind][0])))
            result.append(line)
        rows, keep = result, 1 - (1 - keep) * 0.5
    return rows


# ------------------------------------------------------------------------------------------------------------- surfaces

def brick(size=768):
    """1.8 m of an old mill's wall: courses of long sides and courses of short ones in turn. Smoke has darkened it."""
    rng = random.Random(1861)
    repeat, tall, joint = 1800.0, 75.0, 10.0
    wobble, grain, stain, soot = layers(rng, size, 48, 48, 2), layers(rng, size, 180, 180, 2), layers(rng, size, 5, 5, 4), layers(rng, size, 3, 2, 5)
    bricks = [[(rng.uniform(-0.09, 0.09), rng.choice([0, 0, 0, 0, 1, 1, 1, 2, 4]), rng.uniform(-1, 1), rng.uniform(-3, 3)) for _ in range(16)] for _ in range(24)]

    def at(x, y):
        px, py = (x + 0.5) * repeat / size, (y + 0.5) * repeat / size
        course = int(py / tall)
        wide = 112.5 if course % 2 else 225.0
        along = (px + (56.25 if course % 2 else 112.5 * (course // 2 % 2))) % repeat
        light, kind, out, slant = bricks[course][int(along / wide)]
        inside = min(along % wide - joint / 2, wide - joint / 2 - along % wide, py % tall - joint / 2, tall - joint / 2 - py % tall) + 2.2 * wobble[y][x]
        is_brick = smooth(-1.0, 1.0, inside)
        worn = smooth(0.18, 0.5, stain[y][x])  # Where frost has taken the face off.
        height = -7.0 + 7.0 * smooth(-1.0, 5.0, inside) + is_brick * (1.1 * out - 2.5 * worn + slant * (along % wide / wide - 0.5)) + (0.7 + 0.4 * is_brick) * grain[y][x]
        dark = 0.16 * smooth(0.0, 0.55, soot[y][x])
        if is_brick > 0.5:
            return height, kind, 0.52 + light + 0.36 * grain[y][x] + 0.12 * stain[y][x] - dark - 0.2 * (1 - smooth(0, 7, inside))
        return height, 3, 0.4 + 0.42 * grain[y][x] + 0.15 * stain[y][x] - dark - 0.25 * smooth(-3, 0, inside)

    surface("brick", size, repeat, [
        ([(64, 34, 28), (122, 66, 50), (164, 98, 74)], 60), ([(62, 38, 32), (113, 67, 53), (150, 100, 80)], 50),
        ([(52, 36, 34), (97, 62, 54), (132, 94, 82)], 50), ([(84, 78, 70), (130, 122, 110), (172, 164, 150)], 50),
        ([(80, 46, 32), (136, 80, 57), (176, 116, 86)], 40)], at, patches=0.2)


def broken(size=512):
    """0.9 m of the inside of a wall: the picture of examples/mill, whose colours are those of freshly broken brick."""
    drawn.broken_brickwork(TEXTURES, size)


def plaster(size=768):
    """2.4 m of lime plaster on brick: patched, cracked, dark from smoke, and gone in some places."""
    rng = random.Random(1862)
    repeat, tall, wide = 2400.0, 75.0, 225.0
    grain, waves, patches, dirt = layers(rng, size, 160, 160, 2), layers(rng, size, 9, 9, 4), layers(rng, size, 3, 3, 5), layers(rng, size, 2, 4, 6)
    drift = layers(rng, size, 5, 5, 3)
    corners = [[(rng.random(), rng.random()) for _ in range(7)] for _ in range(7)]
    shades = [[rng.uniform(-0.2, 0.2) for _ in range(12)] for _ in range(32)]

    def at(x, y):
        gone = patches[y][x] + 0.12 * waves[y][x]
        off = smooth(0.375, 0.39, gone)
        # Hairlines between plates that came loose from each other, and only in some regions.
        crack, some = 0.0, smooth(0.08, 0.3, drift[y][x])
        if some > 0:
            gx, gy = (x + 0.5) * 7 / size + 0.05 * waves[y][x], (y + 0.5) * 7 / size + 0.05 * waves[y][x - 99]
            i, j, first, second = math.floor(gx), math.floor(gy), 9.0, 9.0
            for b in range(j - 1, j + 2):
                for a in range(i - 1, i + 2):
                    cx, cy = corners[b % 7][a % 7]
                    far = math.hypot(gx - a - cx, gy - b - cy)
                    first, second = (far, first) if far < first else (first, min(second, far))
            crack = (1 - smooth(0.002, 0.012, second - first)) * some
        height = 2.2 * waves[y][x] + 0.35 * grain[y][x] - 1.2 * crack
        light = 0.62 + 0.2 * waves[y][x] + 0.14 * grain[y][x] - 0.5 * smooth(-0.05, 0.6, dirt[y][x]) - 0.3 * crack
        if off <= 0:
            return height, 0, light - 0.12 * smooth(0.3, 0.375, gone)
        px, py = (x + 0.5) * repeat / size, (y + 0.5) * repeat / size
        course = int(py / tall)
        along = (px + (wide / 2 if course % 2 else 0)) % repeat
        inside = min(along % wide, wide - along % wide, py % tall, tall - py % tall) - 5
        face = smooth(-1, 3, inside)
        height -= off * (13 + 4 * (1 - face))
        if off < 0.6:
            return height, 0, 0.95
        light = 0.5 + shades[course][int(along / wide) % 12] + 0.35 * grain[y][x] - 0.3 * (1 - smooth(0.39, 0.46, gone))
        return height, 1 if face > 0.5 else 2, light

    surface("plaster", size, repeat, [
        ([(92, 84, 72), (158, 148, 130), (206, 197, 178)], 130), ([(76, 40, 32), (136, 72, 54), (176, 110, 84)], 70),
        ([(96, 88, 78), (142, 134, 120), (180, 172, 158)], 50)], at)


def stone(size=512):
    """1.6 m of dressed sandstone: blocks of 80 x 40 cm with narrow joints, and the marks of the chisel."""
    rng = random.Random(1869)
    repeat, wide, tall = 1600.0, 800.0, 400.0
    grain, waves, dirt = layers(rng, size, 200, 200, 2), layers(rng, size, 12, 30, 4), layers(rng, size, 3, 4, 5)
    shades = [[rng.uniform(-0.1, 0.1) for _ in range(2)] for _ in range(4)]

    def at(x, y):
        px, py = (x + 0.5) * repeat / size, (y + 0.5) * repeat / size
        course = int(py / tall)
        along = (px + (wide / 2 if course % 2 else 0)) % repeat
        inside = min(along % wide, wide - along % wide, py % tall, tall - py % tall)
        face = smooth(2, 9, inside + 3 * waves[y][x])
        light = 0.6 + shades[course][int(along / wide) % 2] + 0.18 * grain[y][x] + 0.2 * waves[y][x] - 0.5 * smooth(0, 0.6, dirt[y][x]) - 0.45 * (1 - face)
        return 5 * face + 1.4 * waves[y][x] + 0.5 * grain[y][x], 0, light

    surface("stone", size, repeat, [([(66, 60, 51), (134, 122, 103), (184, 172, 150)], 250)], at, patches=0.5)


def timber(size=512):
    """0.6 m of an old post: grain that runs upwards, and long cracks."""
    rng = random.Random(1863)
    repeat = 600.0
    bend, fine, streaks, long = layers(rng, size, 5, 2, 3), layers(rng, size, 200, 5, 2), layers(rng, size, 40, 3, 4), layers(rng, size, 11, 2, 1)

    def at(x, y):
        rings = math.sin(2 * math.pi * ((x + 0.5) / size * 26 + 1.1 * bend[y][x]))
        ring = smooth(0.1, 1.0, rings)
        # As the post dried it split along its grain, here and there and never across.
        crack = (1 - smooth(0.004, 0.022, abs(long[y][x]))) * smooth(0.02, 0.2, bend[y][x - 200] + 0.25 * streaks[y][x - 200])
        height = -0.22 * ring + 0.6 * streaks[y][x] + 0.35 * fine[y][x] - 4 * crack
        return height, 0, 0.52 - 0.09 * ring + 0.42 * streaks[y][x] + 0.24 * fine[y][x] - 0.5 * crack

    surface("timber", size, repeat, [([(34, 28, 23), (102, 86, 69), (156, 137, 112)], 250)], at)


def boards(size=512):
    """1 m: five boards that run to the right, those of examples/mill."""
    drawn.planks(TEXTURES, size)


def gravel(size=768):
    """2 m of trodden gravel: small stones of three kinds in pale grit, with darker damp places and cart ruts worn flat."""
    rng = random.Random(1864)
    repeat, cells = 2000.0, 64
    grain, rough, damp = layers(rng, size, 256, 256, 1), layers(rng, size, 24, 24, 3), layers(rng, size, 3, 3, 4)
    stones = [[(rng.random(), rng.random(), rng.uniform(0.22, 0.62), rng.uniform(-0.2, 0.2), rng.choice([0, 0, 0, 1, 1, 2]), rng.uniform(0.6, 1.0)) for _ in range(cells)] for _ in range(cells)]

    def at(x, y):
        gx, gy = (x + 0.5) * cells / size + 0.1 * rough[y][x], (y + 0.5) * cells / size + 0.1 * rough[y][x - 70]
        i, j = math.floor(gx), math.floor(gy)
        best, kind, light = 0.0, 3, 0.0
        for b in (j - 1, j, j + 1):
            for a in (i - 1, i, i + 1):
                sx, sy, wide, shade, sort, flat = stones[b % cells][a % cells]
                dx, dy = (gx - a - sx) / wide, (gy - b - sy) / wide / flat
                lump = 1 - dx * dx - dy * dy
                if lump * wide > best:
                    best, kind, light = lump * wide, sort, shade
        trodden = smooth(0.0, 0.4, damp[y][x])
        height = 16 * math.sqrt(best) * (1 - 0.5 * trodden) + 1.6 * grain[y][x] + 5 * rough[y][x]
        light += 0.5 + 0.28 * grain[y][x] + 0.14 * rough[y][x] - 0.05 * trodden - 0.35 * (1 - smooth(0.0, 0.16, best)) * (kind < 3)
        return height, kind, light

    surface("gravel", size, repeat, [
        ([(92, 86, 76), (166, 156, 140), (218, 209, 192)], 70), ([(78, 72, 67), (134, 124, 114), (186, 174, 160)], 60),
        ([(108, 94, 78), (180, 160, 134), (222, 206, 182)], 50), ([(88, 79, 66), (150, 137, 116), (196, 182, 160)], 70)], at, patches=0.15)


def setts(size=512):
    """1.2 m of a way paved with small stones, worn round by carts, with grit and a little grass between them."""
    rng = random.Random(1873)
    repeat, rows, joint = 1200.0, 10, 9.0
    tall = repeat / rows
    wobble, grain, green = layers(rng, size, 30, 30, 2), layers(rng, size, 170, 170, 2), layers(rng, size, 5, 5, 3)
    stones, ends = [], []
    for _ in range(rows):
        wide = [rng.uniform(0.8, 1.25) for _ in range(8)]
        ends.append([sum(wide[:k]) * repeat / sum(wide) for k in range(9)])
        stones.append([(rng.uniform(-0.12, 0.12), rng.choice([0, 0, 0, 1, 1, 2]), rng.uniform(-3, 3)) for _ in range(8)])

    def at(x, y):
        py = (y + 0.5) * repeat / size
        row = int(py / tall)
        px = ((x + 0.5) * repeat / size + 37 * row) % repeat
        k = max(k for k in range(8) if ends[row][k] <= px)
        light, kind, out = stones[row][k]
        a, b = px - ends[row][k], ends[row][k + 1] - px
        c, d = py % tall, tall - py % tall
        inside = 1 / math.sqrt(1 / max(0.1, min(a, b)) ** 2 + 1 / max(0.1, min(c, d)) ** 2) - joint / 2 + 4 * wobble[y][x]
        crown = smooth(0, 34, inside)
        height = -14 + 15 * crown + out * crown + 1.1 * grain[y][x]
        if inside < 1.5:
            return height, 4 if green[y][x] > 0.12 else 3, 0.45 + 0.4 * grain[y][x]
        return height, kind, 0.42 + light + 0.2 * crown + 0.3 * grain[y][x] + 0.1 * green[y][x]

    surface("setts", size, repeat, [
        ([(58, 56, 54), (108, 104, 98), (160, 154, 144)], 60), ([(62, 54, 48), (118, 104, 90), (168, 152, 134)], 50),
        ([(46, 48, 52), (86, 88, 92), (136, 136, 136)], 50), ([(52, 44, 34), (92, 80, 62), (136, 122, 98)], 50),
        ([(34, 38, 20), (70, 76, 38), (110, 112, 62)], 40)], at)


def meadow(size=768):
    """6 m of rough pasture in late summer: tufts, thin places and bare earth."""
    rng = random.Random(1865)
    blades, tufts, patches, earth = layers(rng, size, 256, 256, 2), layers(rng, size, 40, 40, 3), layers(rng, size, 4, 4, 5), layers(rng, size, 6, 6, 4)

    def at(x, y):
        bare = smooth(0.2, 0.42, earth[y][x] + 0.2 * tufts[y][x])
        light = 0.5 + 0.34 * blades[y][x] + 0.42 * tufts[y][x] + 0.2 * patches[y][x]
        height = 60 * tufts[y][x] * (1 - bare) + 14 * blades[y][x]
        if bare > 0.5:
            return height, 2, light
        dry = smooth(-0.35, 0.45, patches[y][x] + 0.8 * blades[y][x] + 0.5 * tufts[y][x])
        return height, min(1, int(dry * 2)) * 3 if abs(dry - 0.5) > 0.2 else 1, light

    # Green, between green and dry, bare, dry: no hard edge from one to the other.
    surface("meadow", size, 6000.0, [
        ([(46, 48, 25), (90, 90, 47), (136, 131, 76)], 68), ([(52, 51, 27), (103, 97, 53), (152, 143, 86)], 68),
        ([(56, 48, 32), (104, 91, 63), (146, 129, 96)], 50), ([(59, 55, 30), (116, 105, 59), (166, 153, 95)], 68)], at, bumps=2, patches=0.4)


def iron(size=512):
    """1 m of iron plate, painted dark green long ago, with rust that runs down from where the paint came off."""
    rng = random.Random(1866)
    flakes, grain, runs = layers(rng, size, 6, 6, 5), layers(rng, size, 128, 128, 2), layers(rng, size, 48, 2, 4)
    pitted = layers(rng, size, 40, 40, 3)

    def at(x, y):
        # Rust shows in patches, and below them in streaks.
        above = max(flakes[(y - down) % size][x] - down / 420 for down in (0, 12, 26, 44, 66, 92))
        bare = flakes[y][x] + 0.06 * grain[y][x] > 0.74
        streak = smooth(0.42, 0.85, above + 0.4 * runs[y][x])
        if bare:
            return -0.9 + 0.5 * pitted[y][x] + 0.2 * grain[y][x], 1, 0.5 + 0.5 * pitted[y][x] + 0.3 * grain[y][x]
        if streak > 0.45 + 0.4 * grain[y][x]:
            return 0.1 * grain[y][x], 1, 0.28 + 0.3 * runs[y][x]
        return 0.1 * grain[y][x], 0, 0.5 + 0.16 * grain[y][x] + 0.4 * runs[y][x] - 0.2 * streak + 0.16 * flakes[y][x]

    surface("iron_plate", size, 1000.0, [([(30, 36, 34), (56, 66, 62), (88, 100, 94)], 110), ([(33, 28, 25), (58, 47, 39), (86, 70, 56)], 140)], at, patches=0.3)


def crate(size=192):
    """One side of a crate, 35 cm: five boards behind a frame that is nailed on, and the mark of the mill."""
    rng = random.Random(1867)
    streaks, fine = layers(rng, size, 3, 48, 4), layers(rng, size, 4, 96, 2)
    shades = [rng.uniform(-0.12, 0.12) for _ in range(9)]
    rim = 0.15

    def at(x, y):
        u, v = (x + 0.5) / size, (y + 0.5) / size
        side = min(u, 1 - u) < rim
        ends = min(v, 1 - v) < rim
        if side:  # An upright of the frame. Its grain runs upwards.
            streak, board, gap = streaks[x][y], 5 + (u > 0.5), min(abs(u - rim), abs(1 - rim - u))
        elif ends:
            streak, board, gap = streaks[y][x], 7 + (v > 0.5), min(abs(v - rim), abs(1 - rim - v))
        else:
            along = (v - rim) / (1 - 2 * rim) * 5
            streak, board, gap = streaks[y][x], int(along), min(along % 1, 1 - along % 1) * 0.14
        raised = side or ends
        edge = 1 - smooth(0.002, 0.012, gap)
        nail = raised and any((u - a) ** 2 + (v - b) ** 2 < 0.011 ** 2 for a in (0.075, 0.925) for b in (0.045, 0.105, 0.895, 0.955))
        light = 0.58 + shades[board] + 0.45 * streak + 0.16 * fine[y][x] - (0.5 if raised else 0.7) * edge - (0.1 if not raised else 0)
        # A stencilled ring with a bar through it, worn thin.
        ring = math.hypot(u - 0.5, v - 0.5)
        mark = not raised and (0.13 < ring < 0.18 or ring < 0.24 and abs(v - 0.5) < 0.022) and streak + fine[y][x] * 0.6 > -0.22
        return (4.0 if raised else 0) - 3 * edge + 0.5 * streak, 1 if nail or mark else 0, 0.25 + 0.3 * streak if nail or mark else light

    surface("crate", size, 350.0, [([(58, 42, 28), (138, 106, 70), (190, 158, 114)], 180), ([(24, 22, 22), (52, 46, 42), (84, 74, 66)], 60)], at)


def dial(size=512):
    """The face of the clock, 3 m wide: white enamel in an iron ring, with twelve bars, sixty points and rust from the nails."""
    rng = random.Random(1868)
    stain, fine = layers(rng, size, 5, 3, 5), layers(rng, size, 90, 90, 2)
    rows = []
    for y in range(size):
        row = bytearray()
        for x in range(size):
            # Four places in each pixel, so that no edge is a staircase.
            total = [0.0, 0.0, 0.0]
            for sx, sy in ((0.25, 0.25), (0.75, 0.25), (0.25, 0.75), (0.75, 0.75)):
                u, v = (x + sx) / size * 2 - 1, (y + sy) / size * 2 - 1
                far, angle = math.hypot(u, v), math.degrees(math.atan2(u, -v)) % 360
                hour, minute = (angle + 15) % 30 - 15, (angle + 3) % 6 - 3
                across, tick = far * math.sin(math.radians(hour)), far * math.sin(math.radians(minute))
                quarter = (round(angle / 30) % 3) == 0
                if far > 0.93:
                    color = (30, 30, 32)
                elif 0.6 < far < 0.86 and abs(across) < (0.045 if quarter else 0.026) or 0.885 < far < 0.915 or 0.86 < far < 0.89 and abs(tick) < 0.007 or far < 0.06:
                    color = (26, 26, 30)
                else:
                    worn = 1 - 0.2 * smooth(0.0, 0.5, stain[y][x]) - 0.05 * fine[y][x] - 0.16 * smooth(0.7, 0.93, far)
                    color = (222 * worn, 214 * worn, 194 * worn * (1 - 0.1 * smooth(0.0, 0.5, stain[y][x])))
                for k in range(3):
                    total[k] += color[k] / 4
            row += bytes(min(255, max(0, round(part))) for part in total)
        rows.append(bytes(row))
    drawn.png(picture("dial"), size, rows, 3)


# --------------------------------------------------------------------------------------------------------------- models

def unit(v):
    size = math.sqrt(sum(part * part for part in v)) or 1
    return tuple(part / size for part in v)


def cross(a, b):
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def less(a, b):
    return tuple(x - y for x, y in zip(a, b))


class Model:
    """Triangles by material, and the .glb file made of them. Colours are linear light, as glTF has them."""

    def __init__(self):
        self.materials, self.parts, self.pictures = [], [], []

    def material(self, color, roughness=0.8, metallic=0, glow=None, picture=None, cutoff=None, both=False, seen_through=False):
        """`seen_through`: its own colour whatever light falls on it, and as thick as the picture says."""
        about = {"pbrMetallicRoughness": {"baseColorFactor": [*color, 1], "metallicFactor": metallic, "roughnessFactor": roughness}}
        if glow:
            most = max(glow)
            about["emissiveFactor"] = [round(part / most, 4) for part in glow]
            about["extensions"] = {"KHR_materials_emissive_strength": {"emissiveStrength": most}}
        if picture:
            if picture not in self.pictures:
                self.pictures.append(picture)
            about["pbrMetallicRoughness"]["baseColorTexture"] = {"index": self.pictures.index(picture)}
        if cutoff:
            about.update(alphaMode="MASK", alphaCutoff=cutoff)
        if seen_through:
            about["alphaMode"] = "BLEND"
            about.setdefault("extensions", {})["KHR_materials_unlit"] = {}
        if both:
            about["doubleSided"] = True
        self.materials.append(about)
        self.parts.append(([], [], [], []))
        return len(self.materials) - 1

    def corners(self, material, points, normals, uvs=None):
        """Adds corners and answers the number of the first."""
        places, facing, laid, _ = self.parts[material]
        first = len(places)
        places += points
        facing += normals
        laid += uvs or [(0, 0)] * len(points)
        return first

    def quad(self, material, a, b, c, d, normals=None, uvs=None):
        """Four corners, against the clock for whoever looks at the front."""
        flat = unit(cross(less(b, a), less(c, a)))
        first = self.corners(material, [a, b, c, d], normals or [flat] * 4, uvs)
        self.parts[material][3].extend((first, first + 1, first + 2, first, first + 2, first + 3))

    def box(self, material, low, high, grain=None):
        """`grain` is how many metres the material's picture covers. It runs upwards."""
        (x, y, z), (X, Y, Z) = low, high
        for face in (((X, y, z), (x, y, z), (x, Y, z), (X, Y, z)), ((x, y, Z), (X, y, Z), (X, Y, Z), (x, Y, Z)),
                     ((x, y, z), (x, y, Z), (x, Y, Z), (x, Y, z)), ((X, y, Z), (X, y, z), (X, Y, z), (X, Y, Z)),
                     ((x, Y, Z), (X, Y, Z), (X, Y, z), (x, Y, z)), ((x, y, z), (X, y, z), (X, y, Z), (x, y, Z))):
            self.quad(material, *face, uvs=[((a + c) / grain, -b / grain) for a, b, c in face] if grain else None)

    def bar(self, material, begin, end, wide, deep=None, up=(0, 1, 0)):
        """A straight bar from `begin` to `end`, `wide` across and `deep` the other way."""
        along = unit(less(end, begin))
        side = unit(cross(along, up if abs(sum(a * b for a, b in zip(along, up))) < 0.99 else (1, 0, 0)))
        over = cross(side, along)
        deep = deep or wide
        ring = [[tuple(p + side[k] * sx * wide / 2 + over[k] * sy * deep / 2 for k, p in enumerate(at)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
                for at in (begin, end)]
        for k in range(4):
            n = (k + 1) % 4
            self.quad(material, ring[0][k], ring[0][n], ring[1][n], ring[1][k])
        self.quad(material, *reversed(ring[0]))
        self.quad(material, *ring[1])

    def turned(self, material, profile, sides=16, at=(0, 0, 0), inside=False):
        """A shape from a lathe: `profile` is a list of (radius, height), from the bottom to the top."""
        for (r0, y0), (r1, y1) in zip(profile, profile[1:]):
            size = math.hypot(r1 - r0, y1 - y0) or 1
            out, rise = (y1 - y0) / size, (r0 - r1) / size
            for k in range(sides):
                a, b = 2 * math.pi * k / sides, 2 * math.pi * (k + 1) / sides
                points = [(at[0] + r * math.cos(w), at[1] + y, at[2] + r * math.sin(w)) for r, y, w in ((r0, y0, b), (r0, y0, a), (r1, y1, a), (r1, y1, b))]
                normals = [(out * math.cos(w), rise, out * math.sin(w)) for w in (b, a, a, b)]
                if inside:
                    points.reverse()
                    normals = [tuple(-part for part in normal) for normal in reversed(normals)]
                self.quad(material, *points, normals=normals)

    def join(self, other, place, turn=0, scale=1):
        """Puts another model into this one, turned round by degrees. Materials that are the same become one."""
        w = math.radians(turn)
        c, s = math.cos(w), math.sin(w)
        for about, (points, normals, uvs, order) in zip(other.materials, other.parts):
            if about not in self.materials:
                self.materials.append(about)
                self.parts.append(([], [], [], []))
            number = self.materials.index(about)
            first = self.corners(number, [(place[0] + scale * (c * x + s * z), place[1] + scale * y, place[2] + scale * (c * z - s * x)) for x, y, z in points],
                                 [(c * x + s * z, y, c * z - s * x) for x, y, z in normals], uvs)
            self.parts[number][3].extend(first + n for n in order)
        self.pictures = other.pictures or self.pictures

    def write(self, name, across=False):
        """`across` turns the model by a quarter, for the sides of the mill that run the other way."""
        data, views, accessors, primitives = bytearray(), [], [], []

        def put(values, kind, of, **more):
            code, count = ("I", 5125) if of == "SCALAR" else ("f", 5126)
            flat = values if of == "SCALAR" else [part for value in values for part in value]
            views.append({"buffer": 0, "byteOffset": len(data), "byteLength": 4 * len(flat), "target": kind})
            data.extend(struct.pack(f"<{len(flat)}{code}", *flat))
            accessors.append({"bufferView": len(views) - 1, "componentType": count, "count": len(values), "type": of, **more})
            return len(accessors) - 1

        for number, (places, facing, laid, order) in enumerate(self.parts):
            if not order:
                continue
            if across:
                places, facing = ([(z, y, -x) for x, y, z in list_] for list_ in (places, facing))
            places = [tuple(round(part, 5) for part in place) for place in places]
            uses = {"POSITION": put(places, 34962, "VEC3", min=[min(p[k] for p in places) for k in range(3)], max=[max(p[k] for p in places) for k in range(3)]),
                    "NORMAL": put(facing, 34962, "VEC3")}
            if any(uv != (0, 0) for uv in laid):
                uses["TEXCOORD_0"] = put(laid, 34962, "VEC2")
            primitives.append({"attributes": uses, "indices": put(order, 34963, "SCALAR"), "material": number})
        images = []
        for bytes_ in self.pictures:
            views.append({"buffer": 0, "byteOffset": len(data), "byteLength": len(bytes_)})
            data.extend(bytes_ + bytes(-len(bytes_) % 4))
            images.append({"bufferView": len(views) - 1, "mimeType": "image/png"})
        about = {"asset": {"version": "2.0", "generator": "examples/load_bearing/make_look.py"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
                 "meshes": [{"primitives": primitives}], "materials": self.materials, "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(data)}]}
        used = sorted({name for one in self.materials for name in one.get("extensions", ())})
        if used:
            about["extensionsUsed"] = used
        if images:
            about.update(images=images, textures=[{"source": n} for n in range(len(images))])
        text = json.dumps(about, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        with open(os.path.join(MODELS, name + ".glb"), "wb") as file:
            file.write(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(data)) + struct.pack("<I4s", len(text), b"JSON") + text
                       + struct.pack("<I4s", len(data), b"BIN\0") + data)


def lamp():
    """A shade of green enamel, white inside, and a bulb that hangs a little out of it. Its box is 40 x 24 x 40 cm."""
    for name, lit in (("lamp", False), ("lamp_lit", True)):
        model = Model()
        green, white, brass = model.material((0.02, 0.07, 0.05), 0.35), model.material((0.75, 0.72, 0.64), 0.6), model.material((0.35, 0.24, 0.1), 0.4, 1)
        bulb = model.material((0.9, 0.85, 0.7), 0.3, glow=(60, 42, 22) if lit else None)
        outer = [(0.255, -0.075), (0.25, -0.06), (0.2, -0.02), (0.1, 0.04), (0.055, 0.07), (0.05, 0.115), (0.0, 0.12)]
        model.turned(green, outer, 20)
        model.turned(white, [(max(r - 0.006, 0.0), y - 0.004) for r, y in outer[1:-2]] + [(0.0, 0.066)], 20, inside=True)
        model.turned(white, [(0.249, -0.066), (0.255, -0.075)], 20, inside=True)
        model.turned(brass, [(0.0, -0.01), (0.03, -0.01), (0.03, 0.06)], 10)
        model.turned(bulb, [(0.0, -0.125), (0.025, -0.119), (0.043, -0.1), (0.05, -0.075), (0.043, -0.045), (0.026, -0.02), (0.024, -0.005)], 14)
        model.write(name)


def hammer():
    model = Model()
    ash, worn = model.material((0.34, 0.2, 0.09), 0.55), model.material((0.2, 0.11, 0.05), 0.5)
    model.turned(ash, [(0.0, -0.28), (0.017, -0.278), (0.0185, -0.26), (0.0145, -0.22), (0.0135, 0.0), (0.0145, 0.2), (0.013, 0.28), (0.0, 0.285)], 12)
    model.turned(worn, [(0.0152, -0.2), (0.0156, -0.19), (0.0148, -0.08), (0.0138, -0.07)], 12)
    model.write("hammer_handle")
    model = Model()
    steel, bright = model.material((0.1, 0.1, 0.105), 0.42, 0.9), model.material((0.42, 0.42, 0.43), 0.28, 1)
    # Eight corners, narrower in the middle, with bright faces where it strikes.
    ends = [(-0.086, 0.021), (-0.081, 0.029), (-0.062, 0.031), (-0.044, 0.024), (0.044, 0.024), (0.062, 0.031), (0.081, 0.029), (0.086, 0.021)]

    def ring(z, r):
        return [(r * a, r * b * 1.12, z) for a, b in ((1, 0.42), (0.42, 1), (-0.42, 1), (-1, 0.42), (-1, -0.42), (-0.42, -1), (0.42, -1), (1, -0.42))]

    for n, ((z0, r0), (z1, r1)) in enumerate(zip(ends, ends[1:])):
        low, high = ring(z0, r0), ring(z1, r1)
        for k in range(8):
            model.quad(bright if n in (0, 6) else steel, low[k], low[(k + 1) % 8], high[(k + 1) % 8], high[k])
    for z, r, turn in ((ends[0][0], ends[0][1], -1), (ends[-1][0], ends[-1][1], 1)):
        rim = ring(z, r)
        for k in (0, 2, 4):
            face = [rim[0], rim[k + 1], rim[k + 2], rim[(k + 3) % 8]]
            model.quad(bright, *(face if turn > 0 else reversed(face)), normals=[(0, 0, turn)] * 4)
    model.write("hammer_head")


def charge():
    """Sticks in red paper around a post of 40 cm, held by two straps, with a clockwork on the front. When lit, its lamp glows."""
    for name, lit in (("charge", False), ("charge_lit", True)):
        model = Model()
        red, strap, tin = model.material((0.36, 0.022, 0.016), 0.75), model.material((0.035, 0.028, 0.02), 0.8), model.material((0.3, 0.29, 0.26), 0.4, 0.7)
        eye = model.material((0.5, 0.05, 0.03), 0.3, glow=(160, 22, 6) if lit else None)
        for side in range(4):
            for k in range(6):
                along, out = -0.2 + 0.08 * k, 0.24
                x, z = ((along, -out), (out, along), (-along, out), (-out, -along))[side]
                model.turned(red, [(0.0, -0.185), (0.034, -0.185), (0.037, -0.17), (0.037, 0.17), (0.034, 0.185), (0.0, 0.185)], 8, at=(x, 0, z))
        for y in (-0.1, 0.1):
            for x, z, X, Z in ((-0.285, -0.285, 0.285, -0.272), (-0.285, 0.272, 0.285, 0.285), (-0.285, -0.285, -0.272, 0.285), (0.272, -0.285, 0.285, 0.285)):
                model.box(strap, (x, y - 0.02, z), (X, y + 0.02, Z))
        for turn in (-1, 1):
            model.box(tin, (-0.08, -0.07, min(0.285 * turn, 0.335 * turn)), (0.08, 0.07, max(0.285 * turn, 0.335 * turn)))
            model.box(eye, (0.015, 0.0, min(0.33 * turn, 0.35 * turn)), (0.055, 0.04, max(0.33 * turn, 0.35 * turn)))
        model.write(name)


def plates():
    """Iron in front of a window and of the entry: a plate in a frame with a cross of flat bars, rivets and hinges."""
    for name, wide, high in (("shutter", 1.9, 2.8), ("gate", 3.45, 3.6)):
        for across in (False, True):
            model = Model()
            green = model.material((1, 1, 1), 0.7, 0.2)
            x, y = wide / 2, high / 2
            model.box(green, (-x, -y, -0.012), (x, y, 0.012))
            for turn in (-1, 1):
                z = 0.03 * turn
                rim = 0.09
                for low, top in (((-x, -y), (x, -y + rim)), ((-x, y - rim), (x, y)), ((-x, -y + rim), (-x + rim, y - rim)), ((x - rim, -y + rim), (x, y - rim)),
                                 ((-x + rim, -rim / 2), (x - rim, rim / 2))):
                    model.box(green, (low[0], low[1], min(0, z)), (top[0], top[1], max(0, z)))
                for a, b in (((-x + rim, -y + rim), (x - rim, -rim / 2)), ((-x + rim, y - rim), (x - rim, rim / 2))):
                    model.bar(green, (a[0], a[1], z * 0.6), (b[0], b[1], z * 0.6), 0.02, 0.07)
                for side in (-1, 1):
                    for k in range(9):  # Rivets.
                        rx, ry = side * (x - rim / 2), -y + 0.1 + k * (high - 0.2) / 8
                        model.box(green, (rx - 0.012, ry - 0.012, min(z, z * 1.4)), (rx + 0.012, ry + 0.012, max(z, z * 1.4)))
            model.write(name + ("_across" if across else ""), across)


def door():
    """2.6 x 3.1 m of upright boards on three ledges, with long iron hinges."""
    rng = random.Random(1870)
    model = Model()
    with open(picture("timber"), "rb") as file:
        grain = file.read()
    kinds = [model.material(tuple(part * light for part in (0.42, 0.34, 0.27)), 0.75, picture=grain) for light in (0.8, 1.0, 1.15, 0.9)]
    black = model.material((0.03, 0.03, 0.032), 0.5, 0.8)
    for k in range(13):
        low = -1.3 + 0.2 * k
        model.box(kinds[rng.randrange(4)], (low + 0.004, -1.55, -0.035 + rng.uniform(-0.004, 0.004)), (low + 0.196, 1.55 - rng.uniform(0, 0.012), 0.035), 0.6)
    for y in (-1.2, 0.05, 1.25):
        for turn in (-1, 1):
            model.box(kinds[0], (-1.28, y - 0.09, min(0.03 * turn, 0.06 * turn)), (1.28, y + 0.09, max(0.03 * turn, 0.06 * turn)), 0.6)
            if y:
                model.box(black, (-1.3, y - 0.03, min(0.06 * turn, 0.07 * turn)), (0.7, y + 0.03, max(0.06 * turn, 0.07 * turn)))
    model.write("door")


def fence():
    """23 m of a builder's fence: trestles and two rails with stripes, the lower one plain."""
    rng = random.Random(1871)
    for across in (False, True):
        model = Model()
        wood, red, white = model.material((0.3, 0.2, 0.11), 0.85), model.material((0.42, 0.04, 0.025), 0.7), model.material((0.6, 0.57, 0.5), 0.7)
        for k in range(11):
            x = -11.4 + 2.28 * k
            for lean in (-1, 1):
                model.bar(wood, (x, -0.5, 0.26 * lean), (x + rng.uniform(-0.02, 0.02), 0.42, 0.02 * lean), 0.07, 0.05, up=(1, 0, 0))
        for k in range(46):
            model.box(red if k % 2 else white, (-11.5 + 0.5 * k, 0.24, -0.075), (-11 + 0.5 * k, 0.4, -0.05))
        for k in range(10):
            sag = rng.uniform(-0.03, 0.03)
            model.bar(wood, (-11.4 + 2.28 * k, -0.08 + sag, -0.12), (-11.4 + 2.28 * (k + 1), -0.08 - sag, -0.12), 0.03, 0.12)
        model.write("fence" + ("_across" if across else ""), across)


def clock():
    """A disc of 3 m that carries the picture `dial` by its coordinates, in an iron ring. It looks along -z."""
    model = Model()
    face, sides = model.material((1, 1, 1), 0.35), 48
    for k in range(sides):
        a, b, m = (2 * math.pi * (k + part) / sides for part in (0, 1, 0.5))
        points = [(0, 0, 0)] + [(1.5 * math.cos(w), 1.5 * math.sin(w), 0) for w in (b, m, a)]
        # Seen along +z the right hand is at -x.
        model.quad(face, *points, normals=[(0, 0, -1)] * 4, uvs=[(0.5 - x / 3, 0.5 - y / 3) for x, y, _ in points])
    model.write("clock_face")


def leaves(size=256):
    """The pixels of a twig's end with its leaves; what is between them is a hole."""
    rng = random.Random(1872)
    pixels = [[(60, 70, 34, 0)] * size for _ in range(size)]
    for _ in range(210):
        w, far = rng.uniform(0, 2 * math.pi), 0.44 * math.sqrt(rng.random())
        cx, cy, turn, long = 0.5 + far * math.cos(w), 0.5 + far * math.sin(w), rng.uniform(0, math.pi), rng.uniform(0.035, 0.06)
        light, warm = rng.uniform(0.6, 1.25), rng.uniform(0, 1)
        color = tuple(min(255, round(part * light)) for part in (74 + 34 * warm, 88 + 8 * warm, 36))
        for y in range(max(0, int((cy - long) * size)), min(size, int((cy + long) * size) + 1)):
            for x in range(max(0, int((cx - long) * size)), min(size, int((cx + long) * size) + 1)):
                dx, dy = (x + 0.5) / size - cx, (y + 0.5) / size - cy
                u, v = dx * math.cos(turn) + dy * math.sin(turn), -dx * math.sin(turn) + dy * math.cos(turn)
                if abs(v) < 0.42 * long * (1 - (u / long) ** 2):
                    shade = 0.8 if abs(v) < 0.04 * long else 1
                    pixels[y][x] = (*(round(part * shade) for part in color), 255)
    return pixels


def png_with_holes(size, pixels):
    rows = b"".join(b"\0" + bytes(part for pixel in row for part in pixel) for row in pixels)
    return (b"\x89PNG\r\n\x1a\n" + drawn.chunk(b"IHDR", struct.pack(">IIBBBBB", size, len(pixels), 8, 6, 0, 0, 0))
            + drawn.chunk(b"IDAT", drawn.zlib.compress(rows, 9)) + drawn.chunk(b"IEND", b""))


# Where the pictures of the trees lie in the picture `trees`, 1024 pixels wide: corner, width and height; what each shows
# of its tree in metres: how far to both sides and from where to where in height; and from which side.
TREE_PICTURES = {
    "oak": [((0, 0, 512, 512), (6, -0.6, 11.4), 0), ((512, 0, 512, 512), (6, -0.6, 11.4), 97)],
    "poplar": [((0, 512, 128, 512), (2.3, -0.4, 18), 0), ((128, 512, 128, 512), (2.3, -0.4, 18), 90)],
    "bush": [((256, 512, 448, 256), (3.5, -0.2, 3.8), 0), ((256, 768, 448, 256), (3.5, -0.2, 3.8), 180)],
}


def tree(name):
    """An oak, a poplar or a bush: a trunk, and a crown of cards with leaves, lit as if it were one round body."""
    seed, high, trunk, blobs, cards = {
        "oak": (1873, 11, 3.2, [((0, 7, 0), (4.2, 3.4, 4.2)), ((2.4, 5.8, 1), (2.6, 2.2, 2.6)), ((-2.2, 6, -1.4), (2.8, 2.3, 2.6)), ((0.4, 6, -2.6), (2.4, 2, 2.4))], 230),
        "poplar": (1874, 17, 2.0, [((0, 5.5, 0), (1.5, 3.8, 1.5)), ((0, 10, 0), (1.35, 4.2, 1.35)), ((0, 14, 0), (0.8, 3, 0.8))], 200),
        "bush": (1875, 3, 0.3, [((0, 1.3, 0), (1.8, 1.4, 1.6)), ((1.4, 1, 0.5), (1.3, 1.1, 1.2)), ((-1.3, 1, -0.4), (1.4, 1.1, 1.3))], 90)}[name]
    rng, model = random.Random(seed), Model()
    bark, leaf = model.material((0.07, 0.05, 0.035)), model.material((1, 1, 1))
    wide = 0.035 * high
    model.turned(bark, [(wide * 1.5, -0.2), (wide, 0.6), (wide * 0.75, trunk), (wide * 0.3, high * 0.7)], 9)
    for k in range(5 if name == "oak" else 0):
        w = 2 * math.pi * (k + rng.random() * 0.6) / 5
        model.bar(bark, (0, trunk - 0.3 + 0.4 * k, 0), (2.6 * math.cos(w), trunk + 2 + 0.3 * k, 2.6 * math.sin(w)), 0.2)
    middle = tuple(sum(at[k] for at, _ in blobs) / len(blobs) for k in range(3))
    for _ in range(cards):
        at, radii = rng.choice(blobs)
        way = unit((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1)))
        out = rng.uniform(0.72, 1.0)
        place = tuple(a + r * d * out for a, r, d in zip(at, radii, way))
        size = rng.uniform(0.8, 1.25) * (1.0 if name == "bush" else 1.35 if name == "oak" else 0.95)
        facing = unit(tuple(d + rng.uniform(-0.6, 0.6) for d in way))
        side = unit(cross(facing, unit((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1)))))
        over = cross(facing, side)
        points = [tuple(p + size * (a * s + b * o) for p, s, o in zip(place, side, over)) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        # A poplar is a column: its sides look sideways at every height.
        normals = [unit(tuple((0.75 * (p - m) + 0.75 * d) * (0.15 if name == "poplar" and k == 1 else 1) for k, (p, m, d) in enumerate(zip(point, middle, way)))) for point in points]
        model.quad(leaf, *points, normals=normals, uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])
    return model


def seen_from_afar(model, twig, wide, high, frame, turn):
    """What one sees of a tree along -z after a turn by degrees: rows of (colour, normal, how much is covered)."""
    half_wide, low, top = frame
    w = math.radians(turn)
    c, s, fine = math.cos(w), math.sin(w), 2
    across, down = fine * wide / (2 * half_wide), fine * high / (top - low)
    columns, lines = fine * wide, fine * high
    depth = [[-1e9] * columns for _ in range(lines)]
    shown = [[None] * columns for _ in range(lines)]
    side = len(twig)
    for number, (points, normals, uvs, order) in enumerate(model.parts):
        placed = [((c * x + s * z + half_wide) * across, (top - y) * down, c * z - s * x) for x, y, z in points]
        facing = [(c * x + s * z, y, c * z - s * x) for x, y, z in normals]
        for k in range(0, len(order), 3):
            i, j, l = order[k:k + 3]
            (ax, ay, az), (bx, by, bz), (cx, cy, cz) = placed[i], placed[j], placed[l]
            area = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
            if abs(area) < 1e-6:
                continue
            for y in range(max(0, int(min(ay, by, cy))), min(lines, int(max(ay, by, cy)) + 1)):
                near, out = depth[y], shown[y]
                for x in range(max(0, int(min(ax, bx, cx))), min(columns, int(max(ax, bx, cx)) + 1)):
                    px, py = x + 0.5, y + 0.5
                    q = ((px - ax) * (cy - ay) - (py - ay) * (cx - ax)) / area
                    r = ((bx - ax) * (py - ay) - (by - ay) * (px - ax)) / area
                    p = 1 - q - r
                    if p < 0 or q < 0 or r < 0:
                        continue
                    z = p * az + q * bz + r * cz
                    if z <= near[x]:
                        continue
                    if number:
                        u, v = (p * uvs[i][n] + q * uvs[j][n] + r * uvs[l][n] for n in (0, 1))
                        color = twig[min(side - 1, int(v * side))][min(side - 1, int(u * side))]
                        if color[3] < 128:
                            continue
                    else:
                        color = (74, 63, 53)
                    near[x] = z
                    out[x] = (color, i, j, l, p, q, r, facing)
    # What lies deep in the crown gets little of the sky.
    front = max(max(line) for line in depth)
    rows = []
    for y in range(0, lines, fine):
        row = []
        for x in range(0, columns, fine):
            red = green = blue = nx = ny = nz = 0
            seen = 0
            for v in range(y, y + fine):
                for u in range(x, x + fine):
                    if shown[v][u] is None:
                        continue
                    color, i, j, l, p, q, r, facing = shown[v][u]
                    light = 1 - 0.55 * smooth(0, 1.3 * half_wide, front - depth[v][u])
                    red, green, blue = red + color[0] * light, green + color[1] * light, blue + color[2] * light
                    a, b, d = (p * facing[i][n] + q * facing[j][n] + r * facing[l][n] for n in range(3))
                    # Seen from behind a leaf shows its other side.
                    nx, ny, nz = nx + a, ny + b, nz + max(d, 0.12)
                    seen += 1
            row.append(((red / seen, green / seen, blue / seen), unit((nx, ny, nz)), seen / fine ** 2) if seen else None)
        rows.append(row)
    return rows


def trees():
    """The trees around the yard, each a picture of one that stands upright and looks at the yard: from there nobody sees
    a difference, and a ray meets one surface instead of hundreds. Only those near the yard cast shadows."""
    twig, side = leaves(), 1024
    colors, normals = [[(46, 52, 24, 0)] * side for _ in range(side)], [[(128, 128, 255)] * side for _ in range(side)]
    outlines = {}
    for name, views in TREE_PICTURES.items():
        model = tree(name)
        for (x0, y0, wide, high), frame, turn in views:
            rows = seen_from_afar(model, twig, wide, high, frame, turn)
            there = [pixel[0] for row in rows for pixel in row if pixel]
            between = tuple(round(sum(color[k] for color in there) / len(there)) for k in range(3))
            for y, row in enumerate(rows):
                for x, pixel in enumerate(row):
                    color, normal, seen = pixel or (between, (0, 0, 1), 0)
                    colors[y0 + y][x0 + x] = (*(round(part) for part in color), round(255 * seen))
                    normals[y0 + y][x0 + x] = tuple(round(127.5 + 127.5 * part) for part in normal)
            # Eight strips as wide as what they show, so that little of the card is empty.
            strips = 8
            ends = []
            for k in range(strips):
                at = [x for row in rows[k * high // strips:(k + 1) * high // strips] for x, pixel in enumerate(row) if pixel]
                ends.append((max(min(at) - 2, 0), min(max(at) + 3, wide)) if at else (wide // 2, wide // 2))
            outlines.setdefault(name, []).append([(min(low for low, _ in ends[max(k - 1, 0):k + 1]), max(top for _, top in ends[max(k - 1, 0):k + 1])) for k in range(strips + 1)])
    with open(picture("trees"), "wb") as file:
        file.write(png_with_holes(side, colors))
    drawn.png(picture("trees_normal"), side, [bytes(part for pixel in row for part in pixel) for row in normals], 3)

    for mesh, near in (("trees_near", True), ("trees_far", False)):
        all_ = Model()
        crown = all_.material((1, 1, 1))
        for number, (kind, x, z, turn, scale) in enumerate(look.TREES):
            if (abs(x) < 60 and abs(z) < 80) != near:
                continue
            (x0, y0, wide, high), (half_wide, low, top), _ = TREE_PICTURES[kind][number % 2]
            outline = outlines[kind][number % 2]
            other = -1 if turn % 20 else 1  # Half of them the other way round.
            # It looks at the middle of the yard, but for some degrees.
            ahead = unit((-x, 0, -14 - z))
            right = (ahead[2], 0, -ahead[0])
            for k in range(len(outline) - 1):
                points, uvs = [], []
                for line, end in ((k + 1, 0), (k + 1, 1), (k, 1), (k, 0)):
                    along = outline[line][end] if other == 1 else outline[line][1 - end]
                    out, up = other * scale * (2 * half_wide * along / wide - half_wide), scale * (top - (top - low) * line / (len(outline) - 1))
                    points.append((x + out * right[0], up, z + out * right[2]))
                    uvs.append(((x0 + along) / side, (y0 + high * line / (len(outline) - 1)) / side))
                all_.quad(crown, *points, normals=[ahead] * 4, uvs=uvs)
        all_.write(mesh)


def yard():
    """What stands around in the yard of a mill: a worn-out millstone, a barrel, a cart, a stack of beams, and weeds."""
    rng = random.Random(1874)
    model = Model()
    stone, dark = model.material((0.17, 0.155, 0.13), 0.95), model.material((0.1, 0.09, 0.075), 1)
    # 1.3 m across and 26 cm thick, lying; the furrows are what grinds.
    model.turned(stone, [(0.13, -0.13), (0.62, -0.13), (0.65, -0.1), (0.65, 0.1), (0.62, 0.125), (0.13, 0.13)], 36)
    model.turned(dark, [(0.13, -0.13), (0.13, 0.13)], 18, inside=True)
    for k in range(10):
        for step, (near, far) in enumerate(((0.16, 0.61), (0.3, 0.6), (0.44, 0.6))):
            w = 2 * math.pi * (k + 0.22 * step) / 10
            lean = w + 0.35
            begin = (near * math.cos(w), 0.128, near * math.sin(w))
            model.bar(dark, begin, (begin[0] + (far - near) * math.cos(lean), 0.128, begin[2] + (far - near) * math.sin(lean)), 0.022, 0.012)
    model.write("millstone")

    model = Model()
    staves = [model.material(tuple(part * light for part in (0.2, 0.12, 0.062)), 0.7) for light in (0.75, 1, 1.25)]
    hoop, lid = model.material((0.06, 0.05, 0.045), 0.6, 0.7), model.material((0.17, 0.11, 0.06), 0.8)
    swell = [(0.25, -0.44), (0.285, -0.25), (0.3, 0.0), (0.285, 0.25), (0.25, 0.44)]
    for k in range(18):
        a, b = 2 * math.pi * k / 18, 2 * math.pi * (k + 1) / 18
        for (r0, y0), (r1, y1) in zip(swell, swell[1:]):
            model.quad(staves[(k * 7 + k // 3) % 3], *((r * math.cos(w), y, r * math.sin(w)) for r, y, w in ((r0, y0, b), (r0, y0, a), (r1, y1, a), (r1, y1, b))))
    for y, r in ((-0.36, 0.268), (-0.17, 0.294), (0.17, 0.294), (0.36, 0.268)):
        model.turned(hoop, [(r - 0.01, y - 0.022), (r + 0.006, y - 0.022), (r + 0.006, y + 0.022), (r - 0.01, y + 0.022)], 24)
    model.turned(lid, [(0.24, 0.41), (0.0, 0.41)], 18)
    model.write("barrel")

    model = Model()
    woods = [model.material(tuple(part * light for part in (0.2, 0.135, 0.075)), 0.85) for light in (0.7, 0.9, 1.1, 1.3)]
    iron_, blue = model.material((0.07, 0.06, 0.055), 0.55, 0.8), model.material((0.05, 0.1, 0.13), 0.7)
    for k in range(6):  # A flat cart with low sides, 2.6 x 1.3 m, that rests on its shafts.
        model.box(woods[rng.randrange(4)], (-0.65 + 0.217 * k, 0.72, -1.3), (-0.65 + 0.217 * k + 0.211, 0.76, 1.3))
    for x in (-0.66, 0.62):
        for y in (0.8, 0.98):
            model.box(blue, (x, y, -1.3), (x + 0.04, y + 0.15, 1.3))
        for z in (-1.25, -0.4, 0.4, 1.21):
            model.box(woods[1], (x + (0.04 if x > 0 else -0.04), 0.66, z), (x + (0.08 if x > 0 else 0.0), 1.16, z + 0.05))
        model.bar(woods[2], (x * 0.75, 0.68, -1.2), (x * 0.6, 0.28, -2.9), 0.08)
        model.box(woods[0], (x * 0.8 - 0.05, 0.6, -1.3), (x * 0.8 + 0.05, 0.72, 1.3))
    for y in (0.8, 0.98):
        model.box(blue, (-0.62, y, 1.27), (0.62, y + 0.15, 1.31))
    model.bar(iron_, (-0.85, 0.55, 0.1), (0.85, 0.55, 0.1), 0.06)
    for x in (-0.82, 0.82):
        for k in range(12):
            a, b = 2 * math.pi * k / 12, 2 * math.pi * (k + 1) / 12
            place = lambda r, w: (x, 0.55 + r * math.sin(w), 0.1 + r * math.cos(w))  # noqa: E731
            model.bar(woods[1], place(0.485, a - 0.02), place(0.485, b + 0.02), 0.08, 0.07, up=(1, 0, 0))
            model.bar(iron_, place(0.535, a - 0.02), place(0.535, b + 0.02), 0.025, 0.075, up=(1, 0, 0))
            model.bar(woods[2], place(0.06, a), place(0.46, a), 0.04, 0.04)
        model.bar(woods[0], (x - 0.09, 0.55, 0.1), (x + 0.09, 0.55, 0.1), 0.17)
    model.write("cart")

    model = Model()
    woods = [model.material(tuple(part * light for part in (0.27, 0.185, 0.1)), 0.85) for light in (0.65, 0.85, 1, 1.2)]
    ends = model.material((0.36, 0.26, 0.15), 0.9)
    for layer in range(4):  # Beams of 4 m on bearers.
        for k in range(5 - layer % 2):
            low, y = -0.66 + 0.27 * k + 0.13 * (layer % 2), 0.1 + 0.27 * layer
            slip = rng.uniform(-0.16, 0.16)
            model.box(woods[rng.randrange(4)], (low, y, -2 + slip), (low + 0.24, y + 0.22, 2 + slip))
            for z, out in ((-2 + slip, -0.002), (2 + slip, 0.002)):
                model.box(ends, (low + 0.006, y + 0.006, min(z, z + out)), (low + 0.234, y + 0.214, max(z, z + out)))
        for z in (-1.4, 0.0, 1.4):
            model.box(woods[0], (-0.7, 0.05 + 0.27 * layer - 0.05 * (layer == 0), z - 0.04), (0.7, 0.1 + 0.27 * layer, z + 0.04))
    model.write("beams")

    # Two metres of weeds for the foot of a wall. The cards stand across each other.
    model = Model()
    blades = model.material((1, 1, 1), 0.95, picture=grass(), cutoff=0.4, both=True)
    for _ in range(26):
        x, z, w, wide, high = rng.uniform(-1, 1), rng.uniform(-0.05, 0.3), rng.uniform(0, math.pi), rng.uniform(0.2, 0.34), rng.uniform(0.16, 0.5)
        dx, dz = wide * math.cos(w), wide * math.sin(w)
        points = [(x - dx, -0.02, z - dz), (x + dx, -0.02, z + dz), (x + dx, high, z + dz), (x - dx, high, z - dz)]
        model.quad(blades, *points, normals=[(0, 1, 0)] * 4, uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])
    around = Model()
    for x, z, turn, scale in look.weeds():
        around.join(model, (x, 0, z), turn, scale)
    around.write("weeds")


def grass(size=128):
    """Blades of dry and green grass, as a picture with holes."""
    rng = random.Random(1875)
    rows = [[(92, 88, 46, 0)] * size for _ in range(size)]
    for _ in range(46):
        foot, lean, long = rng.uniform(0.12, 0.88) * size, rng.uniform(-0.5, 0.5), rng.uniform(0.35, 0.98) * size
        color = rng.choice([(74, 82, 36), (96, 98, 46), (128, 116, 62), (150, 134, 80)])
        for step in range(int(long)):
            t = step / long
            middle, wide = foot + lean * size * t * t, 2.4 * (1 - t) + 0.5
            for x in range(max(0, int(middle - wide)), min(size, int(middle + wide) + 1)):
                light = 0.6 + 0.5 * t
                rows[size - 1 - step][x] = (*(min(255, int(part * light)) for part in color), 255)
    return png_with_holes(size, rows)


def land():
    """Hills around the yard, from 110 m to 5 km away: pastures, stubble, ploughed earth and woods, each a patch. The
    near ground isn't part of it, because things land there."""
    rng = random.Random(1876)
    model = Model()
    kinds = [model.material(color, 0.95) for color in ((0.085, 0.1, 0.035), (0.2, 0.17, 0.075), (0.12, 0.075, 0.042), (0.03, 0.042, 0.018), (0.12, 0.13, 0.05))]
    slow = [(rng.uniform(0, 6.28), rng.uniform(0, 6.28)) for _ in range(12)]

    def high(x, z):
        far = math.hypot(x, z)
        waves = sum(math.sin((x * math.cos(a) + z * math.sin(a)) / (240 + 95 * k) + b) for k, (a, b) in enumerate(slow)) / 4.2
        ridge = 1 - abs(math.sin(x / 1500 + slow[0][1]) * math.cos(z / 1350 + slow[1][1]))
        rise = smooth(190, 1900, far)
        return -0.6 + rise * (34 + 24 * waves + 150 * smooth(900, 4200, far) * ridge)

    rings = [110 * (5000 / 110) ** (k / 34) for k in range(35)]
    sides = 120
    grid = [[(r * math.cos(2 * math.pi * k / sides), 0, r * math.sin(2 * math.pi * k / sides)) for k in range(sides)] for r in rings]
    grid = [[(x, high(x, z), z) for x, _, z in ring] for ring in grid]

    def normal(x, z):
        step = 12
        return unit((high(x - step, z) - high(x + step, z), 2 * step, high(x, z - step) - high(x, z + step)))

    # Fields: each patch belongs to the nearest of these places, measured in the logarithm of the distance.
    seeds = [(rng.uniform(math.log(100), math.log(5200)), rng.uniform(0, 2 * math.pi), rng.choice([0, 0, 0, 1, 1, 2, 3, 3, 4, 4])) for _ in range(330)]
    for i in range(len(rings) - 1):
        for k in range(sides):
            n = (k + 1) % sides
            a, b, c, d = grid[i][k], grid[i][n], grid[i + 1][n], grid[i + 1][k]
            x, z = (a[0] + c[0]) / 2, (a[2] + c[2]) / 2
            deep, angle = math.log(math.hypot(x, z)), math.atan2(z, x) % (2 * math.pi)
            kind = min(seeds, key=lambda s: ((s[0] - deep) * 1.3) ** 2 + min(abs(s[1] - angle), 2 * math.pi - abs(s[1] - angle)) ** 2)[2]
            model.quad(kinds[kind], a, b, c, d, normals=[normal(p[0], p[2]) for p in (a, b, c, d)])
    model.write("land")


# Where the sun stands, as in look.py: a cloud is bright on the side that faces it.
SUN_COMPASS, SUN_HEIGHT = 312, 13
CLOUDS_UP_TO = 52  # degrees above the horizon


def clouds(size=3072):
    """The clouds of a dry evening, all round and up to 52 degrees: thin streaks high up, and below them long banks with
    flat feet that come nearer to each other towards the horizon. The picture is on the inside of a shell 700 m away, so
    the haze of the evening lies in front of it and takes the clouds away where they touch the hills."""
    rng = random.Random(1878)
    grids = [[[rng.uniform(-1, 1) for _ in range(64)] for _ in range(64)] for _ in range(4)]

    def waves(which, x, y, count):
        """Noise on noise at a place, which needs no border: it repeats after 64 waves."""
        total, strong = 0.0, 0.5
        for k in range(count):
            grid = grids[(which + k) % 4]
            i, j = math.floor(x), math.floor(y)
            u, v = x - i, y - j
            u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
            row, below = grid[j & 63], grid[(j + 1) & 63]
            a, b, c, d = row[i & 63], row[(i + 1) & 63], below[i & 63], below[(i + 1) & 63]
            top = a + (b - a) * u
            total += strong * (top + (c + (d - c) * u - top) * v)
            strong *= 0.52
            x, y = 2.03 * x + 11.7, 2.03 * y + 5.3
        return total

    angle = math.radians(SUN_COMPASS)
    sun_x, sun_z = math.sin(angle), math.cos(angle)
    sun_y = math.sin(math.radians(SUN_HEIGHT))

    def bank(px, pz, far):
        """How thick the low clouds are at a place on their layer."""
        # Long in one direction, as the wind lays them, and only in some parts of the sky.
        along, over = 0.94 * px + 0.34 * pz, -0.34 * px + 0.94 * pz
        place = waves(1, along * 0.16 + 3, over * 0.3, 2)
        fine = waves(0, along * 0.62, over * 1.5, 6 if far < 9 else 4)
        return fine + 0.75 * place - 0.1

    tall = size // 6
    rows = []
    for y in range(tall):
        up = math.radians(CLOUDS_UP_TO * (1 - (y + 0.5) / tall))
        rise, flat = math.sin(up), math.cos(up)
        # The layers are bent like the earth is, so that they end at the horizon.
        far_low, far_high = 1 / (rise + 0.045), 1 / (rise + 0.09)
        fade_low, fade_high = smooth(0, 0.05, rise) * (1 - smooth(0.45, 0.68, rise)), smooth(0.03, 0.2, rise) * (1 - smooth(0.62, 0.78, rise))
        row = []
        for x in range(size):
            w = 2 * math.pi * (x + 0.5) / size
            dx, dz = math.sin(w) * flat, math.cos(w) * flat
            toward = dx * sun_x + dz * sun_z + 0.2 * rise * sun_y  # 1 in front of the sun, -1 with the sun behind one's back.
            near_sun = smooth(0.25, 1.0, toward)
            # Streaks of ice: pulled long by the wind, torn across it.
            hx, hz = dx * far_high, dz * far_high
            bend = 0.5 * waves(2, hx * 0.5, hz * 0.5, 2)
            streak = waves(3, (0.8 * hx + 0.6 * hz) * 0.75 + bend, (-0.6 * hx + 0.8 * hz) * 1.9 + 2.6 * bend, 5)
            veil = smooth(0.04, 0.8, streak + 0.8 * waves(1, hx * 0.32 + 9, hz * 0.32, 2)) * fade_high * 0.5
            # Banks.
            px, pz = dx * far_low, dz * far_low
            thick = bank(px, pz, far_low)
            body = smooth(0.0, 0.34, thick) * fade_low
            red, green, blue, cover = 1.0, 0.66 + 0.1 * near_sun, 0.48 + 0.02 * near_sun, veil
            light = 0.42 + 0.5 * near_sun
            if body > 0.004:
                # Light comes from the sun's side and gets lost in the cloud on the way.
                step = 0.16 + 0.02 * far_low
                before = bank(px + sun_x * step, pz + sun_z * step, far_low)
                lit = min(1, max(0, 0.55 + 1.5 * (thick - before))) * (1 - 0.6 * smooth(0.12, 0.6, thick))
                edge = 1 - smooth(0.0, 0.3, thick)
                shine = 0.2 + 0.55 * lit + near_sun * (0.75 * edge + 0.2 * lit)
                # Lit parts are the colour of the late sun, the others that of the sky above them.
                warm = min(1, 0.25 + 0.9 * lit + 0.5 * near_sun * edge)
                one = (0.5 + 0.5 * warm, 0.47 + 0.2 * warm, 0.58 - 0.16 * warm)
                part = body * 0.9
                cover = part + veil * (1 - part)
                share = part / cover
                red, green, blue = (share * a * shine + (1 - share) * b * light for a, b in zip(one, (red, green, blue)))
            else:
                red, green, blue = red * light, green * light, blue * light
            row.append((*(min(255, round(255 * max(0, part) ** (1 / 2.2))) for part in (red, green, blue)), round(255 * smooth(0.012, 0.03, cover) * min(1, cover))))
        rows.append(row)

    model = Model()
    sky = model.material((0.32, 0.32, 0.32), picture=png_with_holes(size, rows), both=True, seen_through=True)
    sides, steps, away = 96, 16, 700
    for k in range(sides):
        for n in range(steps):
            low, left = tall * (steps - n) // steps, size * k // sides
            if not any(pixel[3] for row in rows[max(0, low - tall // steps - 2):low + 2] for pixel in row[max(0, left - 2):left + size // sides + 2]):
                continue  # Clear sky needs no triangles, which every ray would have to look at.
            points, uvs = [], []
            for a, b in ((k, n), (k + 1, n), (k + 1, n + 1), (k, n + 1)):
                w, up = 2 * math.pi * a / sides, math.radians(CLOUDS_UP_TO * b / steps)
                points.append((away * math.sin(w) * math.cos(up), away * math.sin(up), away * math.cos(w) * math.cos(up)))
                uvs.append((a / sides, 1 - b / steps))
            model.quad(sky, *points, normals=[unit(tuple(-part for part in p)) for p in points], uvs=uvs)
    model.write("clouds")


def village():
    """What a mill of a hundred years ago has around it: rows of brick cottages, a church, and two tall chimneys, one
    with a band of pale brick. They stand where one sees them over the wall."""
    rng = random.Random(1877)
    model = Model()
    brick, slate, pale, glass = (model.material(color, 0.9, both=True) for color in ((0.17, 0.075, 0.05), (0.05, 0.055, 0.065), (0.32, 0.28, 0.21), (0.02, 0.025, 0.03)))

    def house(x, z, turn, wide, deep, high, roof, wall=brick):
        c, s = math.cos(turn), math.sin(turn)

        def put(px, y, pz):
            return x + px * c + pz * s, y, z - px * s + pz * c

        a, b, h = wide / 2, deep / 2, high
        ring = [(-a, -b), (a, -b), (a, b), (-a, b)]
        for k in range(4):
            (px, pz), (qx, qz) = ring[(k + 1) % 4], ring[k]
            model.quad(wall, put(px, 0, pz), put(qx, 0, qz), put(qx, h, qz), put(px, h, pz))
        for side in (-1, 1):  # Gables, and the roof with its eaves.
            tri = [put(side * a, h, -side * -b), put(side * a, h, -side * b), put(side * a, h + roof, 0)]
            model.quad(wall, tri[0], tri[1], tri[2], tri[2], normals=[unit((side * c, 0, -side * s))] * 4)
            e, o = a + 0.3, 1.08
            low = h - (o - 1) * roof
            model.quad(slate, put(side * e, low, side * b * o), put(side * e, h + roof, 0), put(-side * e, h + roof, 0), put(-side * e, low, side * b * o))
            for k in range(int(wide // 3)):
                px = -a + 1.5 + 3 * k
                for y in (1, h - 1.9)[:1 if h < 4 else 2]:
                    n = side * (b + 0.03)
                    model.quad(glass, put(px + side * 0.45, y, n), put(px - side * 0.45, y, n), put(px - side * 0.45, y + 1.4, n), put(px + side * 0.45, y + 1.4, n)) if side < 0 else model.quad(
                        glass, put(px - 0.45, y, n), put(px + 0.45, y, n), put(px + 0.45, y + 1.4, n), put(px - 0.45, y + 1.4, n))
        for k in range(int(wide // 8) + 1):
            px = -a + 0.8 + k * (wide - 1.6) / max(1, wide // 8)
            corners = [put(px + dx, 0, dz) for dx, dz in ((-0.45, -0.45), (0.45, -0.45), (0.45, 0.45), (-0.45, 0.45))]
            top = h + roof + 1.3
            for m in range(4):
                (qx, _, qz), (rx, _, rz) = corners[(m + 1) % 4], corners[m]
                model.quad(wall, (qx, h, qz), (rx, h, rz), (rx, top, rz), (qx, top, qz))

    for x, z, turn, count, step in ((-150, 190, 0.35, 5, 26), (40, 235, -0.12, 6, 27), (190, 90, 1.35, 4, 27), (175, -110, 1.75, 4, 27), (-60, -190, 0.1, 5, 27)):
        for k in range(count):
            away = (k - count / 2) * step
            house(x + away * math.cos(turn), z - away * math.sin(turn), turn + rng.uniform(-0.03, 0.03), rng.choice([22, 23, 24]), 8, rng.choice([5.2, 5.6]), 3.2)
    house(-70, 330, 0.5, 30, 12, 9, 7, pale)
    house(-88, 339.8, 0.5, 8, 8, 24, 3, pale)
    model.turned(pale, [(5.6, 26), (3.0, 34), (0.0, 47)], 8, at=(-88, 0, 339.8))
    for x, z, high in ((128, 300, 52), (228, 20, 44)):
        model.turned(brick, [(3.4, 0), (2.2, high * 0.86)], 16, at=(x, 0, z))
        model.turned(pale, [(2.2, high * 0.86), (2.5, high * 0.88), (2.5, high * 0.91), (2.1, high * 0.93)], 16, at=(x, 0, z))
        model.turned(brick, [(2.1, high * 0.93), (2.4, high), (0.0, high)], 16, at=(x, 0, z))
        house(x + 14, z + 10, 0.3, 40, 16, 8, 4)
    model.write("village")


SURFACES = {"brick": brick, "broken": broken, "plaster": plaster, "stone": stone, "timber": timber, "boards": boards, "gravel": gravel, "setts": setts, "meadow": meadow,
            "iron": iron, "crate": crate, "dial": dial}
THINGS = {"lamp": lamp, "hammer": hammer, "charge": charge, "plates": plates, "door": door, "fence": fence, "clock": clock, "trees": trees, "yard": yard, "land": land, "village": village, "clouds": clouds}


def make(name):
    {**SURFACES, **THINGS}[name]()
    return name


def main(names):
    unknown = [name for name in names if name not in SURFACES and name not in THINGS]
    if unknown:
        sys.exit(f"unknown: {', '.join(unknown)}. There are {', '.join([*SURFACES, *THINGS])}")
    for folder in (TEXTURES, MODELS):
        os.makedirs(folder, exist_ok=True)
    with multiprocessing.Pool() as pool:
        names = names or [*SURFACES, *THINGS]
        # The door is made of boards from the picture of the timber, so it comes after that.
        for now in ([name for name in names if name != "door"], [name for name in names if name == "door"]):
            for name in pool.imap_unordered(make, now):
                print(name, flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
