#!/usr/bin/env python3
"""Makes the pictures that lie on the ground of the valley: grass, earth, gravel and rock.

    examples/valley/make_ground.py [FOLDER]

Like the mill's pictures they are drawn from formulas and a seeded generator, and repeat without a seam. Each surface is a
map of heights first, without lumps wider than a hand or two: those would show from far away as a pattern. The height also goes into the alpha channel of the colours: where two layers of the ground meet, the
higher one shows, so stones stick out of the grass. After a change run build.py, because the game knows its pictures by
their hash.
"""

import math
import os
import random
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "mill"))
from make_textures import chunk, layers, smooth, write_normals  # noqa: E402  The mill's way to draw and to write files.

SIZE = 512


def write_colors(path, size, ramps, pick):
    """`ramps` are lists of colours from low to high with a number of steps each. `pick(x, y)` answers which ramp, how
    light, and how high the surface is, all from 0 to 1. Each entry of the palette has a height of its own."""
    palette, alphas, first = [], [], []
    for colors, steps in ramps:
        first.append(len(palette))
        for i in range(steps):
            at = i / (steps - 1) * (len(colors) - 1)
            k = min(int(at), len(colors) - 2)
            color = [round(a + (b - a) * (at - k)) for a, b in zip(colors[k], colors[k + 1])]
            palette.append(color)
            alphas.append(round(255 * i / (steps - 1)))
    lines = bytearray()
    for y in range(size):
        lines.append(0)
        for x in range(size):
            ramp, height = pick(x, y)
            steps = ramps[ramp][1]
            lines.append(first[ramp] + round(min(1.0, max(0.0, height)) * (steps - 1)))
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", size.to_bytes(4, "big") * 2 + bytes([8, 3, 0, 0, 0]))
    data += chunk(b"PLTE", b"".join(bytes(c) for c in palette)) + chunk(b"tRNS", bytes(alphas))
    data += chunk(b"IDAT", zlib.compress(bytes(lines), 9)) + chunk(b"IEND", b"")
    with open(path, "wb") as file:
        file.write(data)
    print(f"{os.path.basename(path)}: {size} x {size}, {len(data) / 1000:.0f} kB")


def stretched(rows):
    """The same map from 0 to 1."""
    low, high = min(map(min, rows)), max(map(max, rows))
    return [[(v - low) / (high - low) for v in row] for row in rows]


def pebbles(rng, height, kind, sizes, count, tall):
    """Lays round stones on a map, the later ones into the gaps: a stone that would cover too much of another is left out."""
    size = len(height)
    taken = [bytearray(size) for _ in range(size)]
    for n in range(count):
        t = n / count
        r = sizes[0] + (sizes[1] - sizes[0]) * t
        r *= rng.uniform(0.75, 1.25)
        cx, cy, turn, flat = rng.uniform(0, size), rng.uniform(0, size), rng.uniform(0, math.pi), rng.uniform(0.6, 1.0)
        if taken[int(cy) % size][int(cx) % size]:
            continue
        c, s = math.cos(turn), math.sin(turn)
        lift, corner = rng.uniform(0.75, 1.0) * tall, rng.uniform(2.2, 3.5)
        look = 1 + rng.randrange(3)
        reach = int(r) + 1
        for y in range(int(cy) - reach, int(cy) + reach + 1):
            for x in range(int(cx) - reach, int(cx) + reach + 1):
                dx, dy = x - cx, y - cy
                u, v = abs(c * dx + s * dy) / r, abs(c * dy - s * dx) / (r * flat)
                d = u ** corner + v ** corner
                if d >= 1:
                    continue
                h = lift * (1 - d) ** 0.45 * min(1.0, r / sizes[0] + 0.25)
                row, col = y % size, x % size
                if h > height[row][col]:
                    height[row][col] = h
                    kind[row][col] = look
                    taken[row][col] = 1


def grass(folder):
    """Blades from above, 4 mm to a pixel: thousands of short strokes that rise towards their tips."""
    rng = random.Random(11)
    size = SIZE
    clumps = stretched(layers(rng, size, 17, 17, 3))
    height = [[0.12 * clumps[y][x] for x in range(size)] for y in range(size)]
    kind = [bytearray(size) for _ in range(size)]
    for _ in range(26000):
        x, y = rng.uniform(0, size), rng.uniform(0, size)
        thick = clumps[int(y)][int(x)]
        if rng.random() > 0.35 + thick:
            continue
        way = rng.gauss(0, 1.3) + 7 * clumps[int(y)][int(x)]
        bend = rng.uniform(-0.05, 0.05)
        length = rng.uniform(12, 30)
        top = (0.5 + 0.5 * thick) * rng.uniform(0.6, 1.0)
        look = 1 if rng.random() < 0.8 else 2
        if rng.random() < 0.05:
            look = 3
        for i in range(int(length)):
            x, y, way = x + math.cos(way), y + math.sin(way), way + bend
            t = i / length
            h = top * (0.25 + 0.75 * math.sin(math.pi * min(1.0, 0.15 + t * 0.75)))
            wide = 2 if t < 0.6 else 1
            for k in range(wide):
                row, col = int(y - k * math.cos(way)) % size, int(x + k * math.sin(way)) % size
                if h > height[row][col]:
                    height[row][col] = h
                    kind[row][col] = look
    ramps = [
        ([(28, 25, 16), (46, 44, 24)], 32),
        ([(26, 32, 13), (56, 74, 27), (98, 118, 46)], 80),
        ([(38, 42, 17), (84, 92, 38), (132, 134, 64)], 64),
        ([(62, 54, 30), (120, 104, 60), (168, 150, 96)], 48),
    ]
    write_colors(os.path.join(folder, "grass.png"), size, ramps, lambda x, y: (kind[y][x], height[y][x]))
    write_normals(os.path.join(folder, "grass_normal.png"), size, 2000, [[v * 9 for v in row] for row in height])


def earth(folder):
    """Trodden earth with small stones in it."""
    rng = random.Random(12)
    size = SIZE
    rough, fine = stretched(layers(rng, size, 14, 14, 5)), stretched(layers(rng, size, 64, 64, 3))
    height = [[0.15 + 0.45 * rough[y][x] + 0.12 * fine[y][x] for x in range(size)] for y in range(size)]
    kind = [bytearray(size) for _ in range(size)]
    stones = [[0.0] * size for _ in range(size)]
    pebbles(rng, stones, kind, (11, 3), 520, 0.42)
    for y in range(size):
        for x in range(size):
            if stones[y][x] + 0.32 > height[y][x] and kind[y][x]:
                height[y][x] = stones[y][x] + 0.32
            else:
                kind[y][x] = 0
    ramps = [
        ([(47, 40, 31), (79, 68, 53), (110, 97, 77)], 100),
        ([(70, 64, 56), (128, 118, 104)], 40),
        ([(66, 56, 45), (122, 104, 84)], 40),
        ([(80, 76, 70), (146, 140, 130)], 40),
    ]
    write_colors(os.path.join(folder, "earth.png"), size, ramps, lambda x, y: (kind[y][x], height[y][x]))
    write_normals(os.path.join(folder, "earth_normal.png"), size, 2000, [[v * 22 for v in row] for row in height])


def gravel(folder):
    """Stones of a river, close together, with sand between them."""
    rng = random.Random(13)
    size = SIZE
    sand = stretched(layers(rng, size, 40, 40, 4))
    grain = stretched(layers(rng, size, 90, 90, 2))
    height = [[0.16 * sand[y][x] for x in range(size)] for y in range(size)]
    kind = [bytearray(size) for _ in range(size)]
    pebbles(rng, height, kind, (34, 5), 2600, 0.95)
    for y in range(size):
        for x in range(size):
            height[y][x] = min(1.0, height[y][x] + 0.07 * (grain[y][x] - 0.5))
    ramps = [
        ([(58, 51, 41), (112, 100, 80)], 56),
        ([(52, 52, 51), (112, 111, 107), (142, 140, 134)], 66),
        ([(60, 55, 48), (124, 113, 98), (154, 142, 124)], 66),
        ([(44, 47, 50), (88, 93, 98), (118, 123, 127)], 66),
    ]
    write_colors(os.path.join(folder, "gravel.png"), size, ramps, lambda x, y: (kind[y][x], height[y][x]))
    write_normals(os.path.join(folder, "gravel_normal.png"), size, 2000, [[v * 55 for v in row] for row in height])


def rock(folder):
    """Rock with cracks and ledges: folded noise, laid in beds."""
    rng = random.Random(14)
    size = SIZE
    broad, folds = layers(rng, size, 5, 7, 6), layers(rng, size, 7, 13, 5)
    fine = stretched(layers(rng, size, 48, 48, 4))
    height = []
    for y in range(size):
        row = []
        for x in range(size):
            bed = 7 * y / size + 2.2 * broad[y][x]
            step = bed - math.floor(bed)
            ledge = smooth(0.0, 0.16, step) * (1 - 0.45 * step)
            crack = smooth(0.0, 0.07, abs(folds[y][x]))
            row.append((0.2 + 0.62 * ledge) * (0.35 + 0.65 * crack) + 0.18 * fine[y][x])
        height.append(row)
    height = stretched(height)
    ramps = [([(29, 29, 28), (68, 66, 62), (100, 97, 90), (124, 120, 111)], 128), ([(34, 37, 28), (72, 76, 58), (102, 104, 83)], 96)]
    moss = stretched(layers(rng, size, 11, 11, 4))
    write_colors(os.path.join(folder, "rock.png"), size, ramps, lambda x, y: (1 if moss[y][x] + 0.25 * fine[y][x] > 0.78 else 0, height[y][x]))
    write_normals(os.path.join(folder, "rock_normal.png"), size, 5000, [[v * 150 for v in row] for row in height])


def main():
    folder = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "textures")
    os.makedirs(folder, exist_ok=True)
    for make in (grass, earth, gravel, rock):
        make(folder)


if __name__ == "__main__":
    main()
