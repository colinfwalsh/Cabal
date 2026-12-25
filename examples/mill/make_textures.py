#!/usr/bin/env python3
"""Makes the pictures on the mill's walls, floors and columns: brickwork, broken brickwork, planks and cast iron.

    examples/mill/make_textures.py [FOLDER]

Everything here is drawn from formulas and a seeded generator, so the pictures belong to nobody else and every run gives
the same pixels. They repeat without a seam. Each surface is a map of heights in millimetres first; its normals and most
of its colours follow from that. After a change run textured.py, because the game knows its pictures by their hash.
"""

import math
import os
import random
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))


def smooth(low, high, x):
    t = min(1.0, max(0.0, (x - low) / (high - low)))
    return t * t * (3 - 2 * t)


def noise(rng, size, wide, high):
    """Smooth random values from -1 to 1 for `size` x `size` pixels: `wide` x `high` waves that meet at the borders."""
    grid = [[rng.uniform(-1, 1) for _ in range(wide)] for _ in range(high)]
    places = []
    for x in range(size):
        at = x * wide / size
        i = int(at)
        places.append((i, (i + 1) % wide, smooth(0, 1, at - i)))
    out = []
    for y in range(size):
        at = y * high / size
        i = int(at)
        t = smooth(0, 1, at - i)
        line = [a + (b - a) * t for a, b in zip(grid[i], grid[(i + 1) % high])]
        out.append([line[a] + (line[b] - line[a]) * s for a, b, s in places])
    return out


def layers(rng, size, wide, high, count):
    """Noise on noise, each layer twice as fine and half as strong."""
    maps = [(noise(rng, size, min(size, wide << i), min(size, high << i)), 0.5 ** (i + 1)) for i in range(count)]
    return [[sum(m[y][x] * k for m, k in maps) for x in range(size)] for y in range(size)]


# --- Files ---

def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def png(path, size, rows, channels, palette=None):
    """`rows` are bytes. With a palette of up to 256 colours each pixel is one byte."""
    kind = 3 if palette else {1: 0, 3: 2}[channels]
    lines = bytearray()
    before = bytes(size * channels)
    for row in rows:
        if palette:
            lines += b"\0" + row
        else:
            # The difference from the pixel above or at the left, whichever is smaller in this line.
            up = bytes((a - b) & 255 for a, b in zip(row, before))
            left = bytes((a - b) & 255 for a, b in zip(row, bytes(channels) + row))
            cost = [sum(min(v, 256 - v) for v in line) for line in (up, left)]
            lines += (b"\2" + up) if cost[0] <= cost[1] else (b"\1" + left)
            before = row
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, kind, 0, 0, 0))
    if palette:
        data += chunk(b"PLTE", b"".join(bytes(c) for c in palette))
    data += chunk(b"IDAT", zlib.compress(bytes(lines), 9)) + chunk(b"IEND", b"")
    with open(path, "wb") as file:
        file.write(data)
    print(f"{os.path.basename(path)}: {size} x {size}, {len(data) / 1000:.0f} kB")


def write_colors(path, size, ramps, pick):
    """`ramps` are lists of colours from dark to light with a number of steps each. `pick(x, y)` answers which ramp and
    how light, from 0 to 1."""
    palette, first = [], []
    for colors, steps in ramps:
        first.append((len(palette), steps))
        for i in range(steps):
            at = i / (steps - 1) * (len(colors) - 1)
            k = min(int(at), len(colors) - 2)
            palette.append([round(a + (b - a) * (at - k)) for a, b in zip(colors[k], colors[k + 1])])
    rows = []
    for y in range(size):
        row = bytearray()
        for x in range(size):
            ramp, light = pick(x, y)
            begin, steps = first[ramp]
            row.append(begin + round(min(1.0, max(0.0, light)) * (steps - 1)))
        rows.append(bytes(row))
    png(path, size, rows, 1, palette)


def write_normals(path, size, repeat_mm, height):
    """Normals as glTF has them: red to the right, green up, blue out of the surface."""
    step = 2 * repeat_mm / size
    rows = []
    for y in range(size):
        above, here, below = height[y - 1], height[y], height[(y + 1) % size]
        row = bytearray()
        for x in range(size):
            nx = (here[x - 1] - here[(x + 1) % size]) / step
            ny = (below[x] - above[x]) / step
            k = 1 / math.sqrt(nx * nx + ny * ny + 1)
            row += bytes((round(127.5 + 127.5 * nx * k), round(127.5 + 127.5 * ny * k), round(127.5 + 127.5 * k)))
        rows.append(bytes(row))
    png(path, size, rows, 3)


def half(height):
    """The same map with half as many values each way."""
    return [[(a[x] + a[x + 1] + b[x] + b[x + 1]) / 4 for x in range(0, len(a), 2)] for a, b in zip(height[::2], height[1::2])]


# --- Surfaces ---

def brickwork(folder, size=512):
    """0.9 m: four bricks of 215 x 65 mm by twelve courses, with joints of 10 mm."""
    rng = random.Random(1851)
    repeat, wide, tall, joint = 900.0, 225.0, 75.0, 10.0
    wobble, grain, stain = layers(rng, size, 24, 24, 2), layers(rng, size, 96, 96, 2), layers(rng, size, 3, 3, 3)
    bricks = [[(rng.uniform(-0.17, 0.17), rng.choice([0, 0, 0, 1, 1, 2]), rng.uniform(-1, 1)) for _ in range(4)] for _ in range(12)]
    height, look = [], []
    for y in range(size):
        lines, looks = [], []
        for x in range(size):
            px, py = (x + 0.5) * repeat / size, (y + 0.5) * repeat / size
            course = int(py / tall)
            along = (px + (wide / 2 if course % 2 else 0)) % repeat
            brick = int(along / wide)
            light, kind, out = bricks[course][brick]
            # Millimetres from the edge of the brick, which is a little uneven.
            inside = min(along % wide - joint / 2, wide - joint / 2 - along % wide,
                         py % tall - joint / 2, tall - joint / 2 - py % tall) + 1.6 * wobble[y][x]
            is_brick = smooth(-1.0, 1.0, inside)
            lines.append(-5.0 + 5.0 * smooth(-1.0, 4.0, inside) + is_brick * 0.6 * out + (0.5 + 0.3 * is_brick) * grain[y][x])
            if is_brick > 0.5:
                looks.append((kind, 0.5 + light + 0.42 * grain[y][x] + 0.2 * stain[y][x] - 0.22 * (1 - smooth(0, 5, inside))))
            else:
                looks.append((3, 0.5 + 0.5 * grain[y][x] + 0.35 * stain[y][x] - 0.25 * smooth(-3, 0, inside)))
        height.append(lines)
        look.append(looks)
    reds = [((92, 44, 34), (150, 74, 54), (186, 108, 82)), 68]
    browns = [((82, 42, 34), (132, 70, 52), (170, 104, 80)), 60]
    burnt = [((56, 38, 36), (96, 62, 54), (138, 96, 82)), 60]
    mortar = [((118, 110, 98), (168, 160, 146), (200, 194, 182)), 60]
    write_colors(os.path.join(folder, "brick.png"), size, [reds, browns, burnt, mortar], lambda x, y: look[y][x])
    write_normals(os.path.join(folder, "brick_normal.png"), size, repeat, height)


def broken_brickwork(folder, size=512):
    """0.9 m of the inside of a wall: lumps of brick that broke at all angles, with crumbs of mortar between them."""
    rng = random.Random(1852)
    repeat, cells = 900.0, 14
    grain, rough = layers(rng, size, 96, 96, 2), layers(rng, size, 12, 12, 4)
    lumps = [[(rng.random(), rng.random(), rng.uniform(-0.32, 0.32), rng.uniform(-0.32, 0.32), rng.uniform(-6, 6),
               rng.uniform(-0.2, 0.2), rng.random() < 0.2) for _ in range(cells)] for _ in range(cells)]
    height, look = [], []
    for y in range(size):
        lines, looks = [], []
        for x in range(size):
            gx, gy = (x + 0.5) * cells / size + 0.35 * rough[y][x], (y + 0.5) * cells / size + 0.35 * rough[y][x - 90]
            i, j = math.floor(gx), math.floor(gy)
            near, second, found = 9.0, 9.0, None
            for b in (j - 1, j, j + 1):
                for a in (i - 1, i, i + 1):
                    lump = lumps[b % cells][a % cells]
                    dx, dy = gx - a - lump[0], gy - b - lump[1]
                    far = dx * dx + dy * dy
                    if far < near:
                        near, second, found = far, near, (lump, dx, dy)
                    elif far < second:
                        second = far
            lump, dx, dy = found
            edge = math.sqrt(second) - math.sqrt(near)
            mm = repeat / cells
            top = lump[4] + (dx * lump[2] + dy * lump[3]) * mm + 5.0 * rough[y][x]
            solid = smooth(0.0, 0.22, edge)
            lines.append(-9.0 + solid * (9.0 + top) + 0.9 * grain[y][x])
            shade = 0.5 + lump[5] + 0.4 * grain[y][x] + 0.35 * rough[y][x] - 0.4 * (1 - solid)
            looks.append((1 if lump[6] or edge < 0.05 else 0, shade))
        height.append(lines)
        look.append(looks)
    fresh = [((104, 42, 26), (172, 80, 52), (208, 126, 92)), 150]
    mortar = [((112, 100, 88), (170, 158, 142), (206, 198, 184)), 100]
    write_colors(os.path.join(folder, "brick_broken.png"), size, [fresh, mortar], lambda x, y: look[y][x])
    write_normals(os.path.join(folder, "brick_broken_normal.png"), size // 2, repeat, half(height))


def planks(folder, size=512):
    """1 m: five boards of 200 mm that run to the right, each with one joint and its own grain."""
    rng = random.Random(1853)
    repeat, boards = 1000.0, 5
    bend, fine, streaks = layers(rng, size, 2, 5, 2), layers(rng, size, 6, 256, 1), layers(rng, size, 3, 48, 3)
    kinds = [(rng.uniform(-0.12, 0.12), rng.random() * repeat, rng.uniform(4, 7), rng.uniform(0, 100), rng.randrange(2)) for _ in range(boards)]
    height, look = [], []
    for y in range(size):
        lines, looks = [], []
        for x in range(size):
            px, py = (x + 0.5) * repeat / size, (y + 0.5) * repeat / size
            tall = repeat / boards
            board = int(py / tall)
            light, cut, rings, shift, kind = kinds[board]
            across = py % tall
            gap = min(across, tall - across, abs((px - cut + repeat / 2) % repeat - repeat / 2) + 0.5)
            # Year rings, cut lengthwise.
            wave = math.sin(2 * math.pi * (across / tall * rings + shift + 1.1 * bend[y][x]))
            ring = smooth(0.2, 1.0, wave)
            lines.append(-3.0 * (1 - smooth(1.0, 4.0, gap)) - 0.35 * ring + 0.25 * streaks[y][x] + 0.12 * fine[y][x])
            looks.append((kind, 0.58 + light - 0.26 * ring + 0.3 * streaks[y][x] + 0.16 * fine[y][x] - 0.5 * (1 - smooth(1.0, 3.5, gap))))
        height.append(lines)
        look.append(looks)
    warm = [((44, 28, 18), (122, 84, 52), (176, 134, 90)), 120]
    grey = [((42, 30, 22), (112, 82, 56), (166, 132, 98)), 120]
    write_colors(os.path.join(folder, "planks.png"), size, [warm, grey], lambda x, y: look[y][x])
    write_normals(os.path.join(folder, "planks_normal.png"), size, repeat, height)


def cast_iron(folder, size=256):
    """0.5 m of iron as it was cast, dull and with rust. The second picture says in green how rough it is and in blue how much metal shows."""
    rng = random.Random(1854)
    rust, grain = layers(rng, size, 5, 5, 5), layers(rng, size, 64, 64, 2)
    covered = [[smooth(0.16, 0.3, rust[y][x] + 0.08 * grain[y][x]) for x in range(size)] for y in range(size)]
    metal = [((92, 92, 96), (128, 128, 132), (156, 156, 158)), 64]
    brown = [((54, 26, 16), (112, 56, 30), (156, 90, 48)), 128]

    def pick(x, y):
        if covered[y][x] < 0.5:
            return 0, 0.5 + 0.45 * grain[y][x] - 0.5 * covered[y][x]
        return 1, 0.42 + 0.9 * (rust[y][x] - 0.3) + 0.4 * grain[y][x]

    write_colors(os.path.join(folder, "iron.png"), size, [metal, brown], pick)
    rows = []
    for y in range(size):
        row = bytearray()
        for x in range(size):
            c = covered[y][x]
            row += bytes((0, round(255 * min(1.0, max(0.0, 0.66 + 0.26 * c + 0.06 * grain[y][x]))), round(255 * (1 - c))))
        rows.append(bytes(row))
    png(os.path.join(folder, "iron_rough_metal.png"), size, rows, 3)


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "textures")
    os.makedirs(target, exist_ok=True)
    for surface in (brickwork, broken_brickwork, planks, cast_iron):
        surface(target)
