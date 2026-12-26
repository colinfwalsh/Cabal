"""Builds small pictures, sounds and models for `scripts/fuzz_files.py`, with nothing but Python's own library.

Each function takes a random generator. What it makes is valid, unless `odd` is given: then the file is built
like a good one, with right lengths and checksums, but says something that a reader may not expect.
"""
import json
import math
import struct
import zlib

# The order in which a JPEG file stores the 64 numbers of a block doesn't matter here: they are random anyway.
AC_SYMBOLS = [run << 4 | size for run in range(16) for size in range(1, 11)] + [0x00, 0xF0] + [r << 4 for r in range(1, 15)]
DC_SYMBOLS = list(range(12))


class Bits:
    """Bits in the order in which files store them, the highest first."""

    def __init__(self):
        self.parts = []

    def put(self, value, count):
        if count:
            self.parts.append(f"{value & ((1 << count) - 1):0{count}b}")

    def bytes(self, pad="0"):
        text = "".join(self.parts)
        text += pad * (-len(text) % 8)
        return int(text or "0", 2).to_bytes(len(text) // 8, "big")


# --- PNG ---

def png_chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def png(rnd, width=16, height=16, color=6, bits=8, interlace=0, raw=None, extra=b""):
    row = (width * {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(color, 4) * bits + 7) // 8
    if raw is None:
        raw = b"".join(bytes([rnd.randrange(5)]) + rnd.randbytes(row) for _ in range(height))
    palette = png_chunk(b"PLTE", rnd.randbytes(3 * rnd.choice([1, 2, 16, 256]))) if color == 3 else b""
    return b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, bits, color, 0, 0, interlace)) \
        + extra + palette + png_chunk(b"IDAT", zlib.compress(raw)) + png_chunk(b"IEND", b"")


def odd_png(rnd):
    kind = rnd.randrange(6)
    if kind == 0:
        return png(rnd, rnd.choice([0, 1, 16]), rnd.choice([0, 1, 16]), raw=b"\0" * 200)
    if kind == 1:
        return png(rnd, rnd.randrange(1, 20), rnd.randrange(1, 20), rnd.randrange(8), rnd.choice([1, 2, 4, 8, 16, 3, 0]), rnd.choice([0, 0, 1, 2]))
    if kind == 2:
        return png(rnd, rnd.choice([4096, 4097, 2**31, 2**32 - 1]), rnd.choice([1, 4096, 2**31]), raw=b"\0" * 100)
    if kind == 3:
        return png(rnd, 8, 8, raw=b"\0" * rnd.choice([0, 1, 263, 264, 265, 5_000_000]))
    if kind == 4:
        return png(rnd, 8, 8, 3, raw=(b"\0" + b"\xff" * 8) * 8)
    name = rnd.choice([b"tRNS", b"gAMA", b"iCCP", b"zTXt", b"acTL", b"IDAT", b"PLTE"])
    return png(rnd, 8, 8, extra=png_chunk(name, rnd.randbytes(rnd.choice([0, 1, 6, 300, 5000]))))


# --- JPEG ---

def segment(marker, data):
    return bytes([0xFF, marker]) + struct.pack(">H", len(data) + 2) + data


def size_of(value):
    return abs(value).bit_length()


class Scan:
    """The bits of one scan. Every symbol has a code of 8 bits, so the tables are as simple as they can be."""

    def __init__(self, restart):
        self.restart, self.since, self.out, self.bits, self.turn = restart, 0, b"", Bits(), 0

    def symbol(self, symbols, symbol):
        self.bits.put(symbols.index(symbol), 8)

    def number(self, value):
        size = size_of(value)
        self.bits.put(value if value > 0 else value + (1 << size) - 1, size)

    def close(self):
        self.out += self.bits.bytes("1").replace(b"\xff", b"\xff\x00")
        self.bits = Bits()

    def begin_unit(self):
        """Returns whether a new stretch begins, after which the differences start from 0 again."""
        fresh = self.restart > 0 and self.since == self.restart
        if fresh:
            self.close()
            self.out += bytes([0xFF, 0xD0 + self.turn % 8])
            self.turn, self.since = self.turn + 1, 0
        self.since += 1
        return fresh


def first_ac(scan, block, low, high, shift):
    run = 0
    for k in range(low, high + 1):
        value = (abs(block[k]) >> shift) * (1 if block[k] > 0 else -1)
        if value == 0:
            run += 1
            continue
        while run > 15:
            scan.symbol(AC_SYMBOLS, 0xF0)
            run -= 16
        scan.symbol(AC_SYMBOLS, run << 4 | size_of(value))
        scan.number(value)
        run = 0
    if run:
        scan.symbol(AC_SYMBOLS, 0)


def refine_ac(scan, block, low, high, shift):
    sizes = {k: abs(block[k]) >> shift for k in range(low, high + 1)}
    last, run, waiting = max((k for k in sizes if sizes[k] == 1), default=0), 0, []
    for k in range(low, high + 1):
        if sizes[k] == 0:
            run += 1
            continue
        while run > 15 and k <= last:
            scan.symbol(AC_SYMBOLS, 0xF0)
            for bit in waiting:
                scan.bits.put(bit, 1)
            run, waiting = run - 16, []
        if sizes[k] > 1:
            waiting.append(sizes[k] & 1)
            continue
        scan.symbol(AC_SYMBOLS, run << 4 | 1)
        scan.bits.put(1 if block[k] > 0 else 0, 1)
        for bit in waiting:
            scan.bits.put(bit, 1)
        run, waiting = 0, []
    if run or waiting:
        scan.symbol(AC_SYMBOLS, 0)
        for bit in waiting:
            scan.bits.put(bit, 1)


def jpeg(rnd, odd=False):
    """A small JPEG picture out of random numbers: baseline or progressive, grey or in color."""
    width, height, count = rnd.randrange(1, 40), rnd.randrange(1, 40), rnd.choice([1, 3, 3])
    progressive, restart = rnd.random() < 0.5, rnd.choice([0, 0, 1, 3])
    across, down = rnd.choice([(1, 1), (2, 1), (1, 2), (2, 2)]) if count == 3 else (1, 1)
    factors = [(across, down)] + [(1, 1)] * (count - 1)
    wide, high = -(-width // (8 * across)), -(-height // (8 * down))
    blocks = [{(x, y): [rnd.randrange(-200, 200)] + [rnd.randrange(-60, 60) if rnd.random() < 0.15 else 0 for _ in range(63)]
               for y in range(high * v) for x in range(wide * h)} for h, v in factors]

    def interleaved(scan, dc):
        before = [0] * count
        for my in range(high):
            for mx in range(wide):
                if scan.begin_unit():
                    before = [0] * count
                for c, (h, v) in enumerate(factors):
                    for at in ((mx * h + x, my * v + y) for y in range(v) for x in range(h)):
                        before[c] = dc(scan, blocks[c][at], before[c])

    def first_dc(shift, with_ac):
        def write(scan, block, before):
            value = block[0] >> shift
            scan.symbol(DC_SYMBOLS, size_of(value - before))
            scan.number(value - before)
            if with_ac:
                first_ac(scan, block, 1, 63, 0)
            return value
        return write

    def refine_dc(scan, block, before):
        scan.bits.put(block[0], 1)
        return before

    def one(scan, c, write, *band):
        h, v = factors[c]
        for y in range(-(-(-(-height * v // down)) // 8)):
            for x in range(-(-(-(-width * h // across)) // 8)):
                scan.begin_unit()
                write(scan, blocks[c][x, y], *band)

    scans, every = [], list(range(count))
    if progressive:
        coarse, split = rnd.choice([0, 1]), rnd.choice([5, 20, 62])
        scans.append((every, 0, 0, 0, coarse, lambda s: interleaved(s, first_dc(coarse, False))))
        for c in every:
            for low, high_end in ((1, split), (split + 1, 63)):
                scans.append(([c], low, high_end, 0, coarse, lambda s, c=c, a=low, b=high_end: one(s, c, first_ac, a, b, coarse)))
        if coarse:
            scans.append((every, 0, 0, 1, 0, lambda s: interleaved(s, refine_dc)))
            scans += [([c], 1, 63, 1, 0, lambda s, c=c: one(s, c, refine_ac, 1, 63, 0)) for c in every]
    else:
        scans.append((every, 0, 63, 0, 0, lambda s: interleaved(s, first_dc(0, True))))

    frame, precision, kind = [width, height], 8, 0xC2 if progressive else 0xC0
    if odd:
        what = rnd.randrange(6)
        if what == 0:
            frame[rnd.randrange(2)] = rnd.choice([0, 1, 4096, 4097, 65535])
        elif what == 1:
            precision = rnd.choice([0, 12, 16, 255])
        elif what == 2:
            kind = rnd.choice([0xC1, 0xC3, 0xC5, 0xC9, 0xCA, 0xC0, 0xC2])
        elif what == 3:
            factors = [(rnd.randrange(16), rnd.randrange(16)) for _ in factors]
        elif what == 4:
            rnd.shuffle(scans)
            scans = scans[rnd.randrange(2):] * rnd.choice([1, 1, 2, 30])
        else:
            scans = [(ids, rnd.choice([a, 0, 63, 64, 255]), rnd.choice([b, 0, 63, 64]), rnd.randrange(16), rnd.randrange(16), write) for ids, a, b, _, _, write in scans]
    data = b"\xff\xd8" + segment(0xDB, b"\0" + bytes(rnd.randrange(1, 20) for _ in range(64)))
    data += segment(kind, struct.pack(">BHHB", precision, frame[1], frame[0], count) + b"".join(bytes([c + 1, h << 4 | v, 0]) for c, (h, v) in enumerate(factors)))
    for place, symbols in ((0x00, DC_SYMBOLS), (0x10, AC_SYMBOLS)):
        data += segment(0xC4, bytes([place] + [0] * 7 + [len(symbols)] + [0] * 8 + symbols))
    if restart:
        data += segment(0xDD, struct.pack(">H", restart))
    factors = [(across, down)] + [(1, 1)] * (count - 1)
    for ids, low, high_end, before, now, write in scans:
        scan = Scan(restart)
        write(scan)
        scan.close()
        data += segment(0xDA, bytes([len(ids)] + [x for c in ids for x in (c + 1, 0)] + [low, high_end, before << 4 | now])) + scan.out
    return data + b"\xff\xd9"


# --- Sounds ---

def wav(rnd, odd=False):
    channels, bits, rate = rnd.choice([1, 2]), rnd.choice([8, 16, 24, 32]), rnd.choice([8000, 22050, 44100, 48000])
    kind = 3 if bits == 32 and rnd.random() < 0.5 else 1
    count = rnd.randrange(64, 400) * channels
    body = struct.pack(f"<{count}f", *(rnd.uniform(-1, 1) for _ in range(count))) if kind == 3 else rnd.randbytes(count * bits // 8)
    if odd:
        what = rnd.randrange(5)
        if what == 0:
            channels = rnd.choice([0, 3, 8, 65535])
        elif what == 1:
            bits = rnd.choice([0, 1, 12, 64, 65535])
        elif what == 2:
            rate = rnd.choice([0, 1, 7, 192000, 2**32 - 1])
        elif what == 3:
            kind = rnd.choice([0, 2, 6, 7, 0xFFFE])
        else:
            body = struct.pack("<8f", *rnd.choices([float("nan"), float("inf"), -float("inf"), 1e38, 0.5], k=8))
            kind, bits, channels = 3, 32, 1
    line = channels * bits // 8 & 0xFFFF
    head = struct.pack("<HHIIHH", kind, channels, rate, rate * line & 0xFFFFFFFF, line, bits)
    chunks = b"fmt " + struct.pack("<I", 16) + head + b"data" + struct.pack("<I", len(body)) + body + b"\0" * (len(body) % 2)
    return b"RIFF" + struct.pack("<I", 4 + len(chunks)) + b"WAVE" + chunks


def crc(data, polynomial, width):
    value = 0
    for byte in data:
        value ^= byte << (width - 8)
        for _ in range(8):
            value = (value << 1 ^ (polynomial if value >> (width - 1) & 1 else 0)) & ((1 << width) - 1)
    return value


FIXED = [[], [1], [2, -1], [3, -3, 1], [4, -6, 4, -1]]


def flac(rnd, odd=False):
    """A few short frames of 16 bits, with every way there is to write a stretch of samples."""
    channels, samples = rnd.choice([1, 2]), rnd.choice([16, 64, 192])
    frames = rnd.randrange(64 // samples or 1, 6)
    out = b""
    for number in range(frames):
        head = Bits()
        head.put(0x3FFE, 14)
        head.put(0, 2)
        way = rnd.choice([1, 8, 9, 10]) if channels == 2 else 0
        if odd and rnd.random() < 0.3:
            way = rnd.randrange(16)
        for value, count in ((7, 4), (9, 4), (way if channels == 2 else 0, 4), (4, 3), (0, 1), (number, 8), (samples - 1, 16)):
            head.put(rnd.randrange(1 << count) if odd and rnd.random() < 0.05 else value, count)
        frame = head.bytes()
        frame += bytes([crc(frame, 0x07, 8)])
        body = Bits()
        for side in range(channels):
            depth = 16 + (way == 8 and side == 1) + (way == 9 and side == 0) + (way == 10 and side == 1)
            flac_part(rnd, body, samples, depth, odd)
        frame += body.bytes()
        out += frame + struct.pack(">H", crc(frame, 0x8005, 16))
    total = samples * frames
    if odd and rnd.random() < 0.3:
        total = rnd.choice([0, 1, total - 1, total + 1, 2**36 - 1])
    info = Bits()
    for value, count in ((samples, 16), (samples, 16), (0, 24), (0, 24), (44100, 20), (channels - 1, 3), (15, 5), (total, 36), (0, 128)):
        info.put(rnd.randrange(1 << count) if odd and rnd.random() < 0.04 else value, count)
    return b"fLaC\x80\0\0\x22" + info.bytes() + out


def flac_part(rnd, bits, samples, depth, odd):
    wave = [round(3000 * ((i * 37 % 64) / 32 - 1)) + rnd.randrange(-40, 40) for i in range(samples)]
    way = rnd.choice(["constant", "plain", "fixed", "predicted"])
    order = rnd.randrange(5) if way == "fixed" else rnd.randrange(1, 9)
    code = {"constant": 0, "plain": 1, "fixed": 8 + order, "predicted": 31 + order}[way]
    bits.put(rnd.randrange(64) if odd and rnd.random() < 0.1 else code, 7)
    bits.put(0, 1)
    if way in ("constant", "plain"):
        for value in wave[:1 if way == "constant" else samples]:
            bits.put(value, depth)
        return
    for value in wave[:order]:
        bits.put(value, depth)
    factors, shift = FIXED[order] if way == "fixed" else [rnd.randrange(-60, 60) for _ in range(order)], 0
    if way == "predicted":
        shift = 6
        bits.put(7, 4)
        bits.put(rnd.randrange(32) if odd and rnd.random() < 0.2 else shift, 5)
        for factor in factors:
            bits.put(factor, 8)
    split = rnd.choice([0, 1]) if samples > 16 else 0
    bits.put(rnd.randrange(4) if odd and rnd.random() < 0.1 else 0, 2)
    bits.put(rnd.choice([0, 3, 8, 15]) if odd and rnd.random() < 0.1 else split, 4)
    size = samples >> split
    for part in range(1 << split):
        bits.put(rnd.choice([14, 15]) if odd and rnd.random() < 0.1 else 8, 4)
        for i in range(max(order, part * size), (part + 1) * size):
            guess = sum(f * wave[i - 1 - k] for k, f in enumerate(factors)) >> shift
            left = wave[i] - guess
            folded = left * 2 if left >= 0 else -left * 2 - 1
            bits.put(1, (folded >> 8) + 1)
            bits.put(folded, 8)


# --- Models ---

def glb(tree, binary):
    text = json.dumps(tree).encode()
    text += b" " * (-len(text) % 4)
    binary += b"\0" * (-len(binary) % 4)
    return struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(binary)) \
        + struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(binary), b"BIN\0") + binary


def model(rnd, pictures):
    """A square with every kind of texture. Returns the tree of the file and its bytes."""
    places = struct.pack("<12f", -1, 0, 0, 1, 0, 0, 1, 2, 0, -1, 2, 0)
    normals, spots = struct.pack("<12f", *[0, 0, 1] * 4), struct.pack("<8f", 0, 0, 3, 0, 3, 3, 0, 3)
    corners = struct.pack("<12H", 0, 1, 2, 0, 2, 3, 0, 2, 1, 0, 3, 2)
    binary, views = b"", []
    for part in [places, normals, spots, spots, corners] + pictures:
        binary += b"\0" * (-len(binary) % 4)
        views.append({"buffer": 0, "byteOffset": len(binary), "byteLength": len(part)})
        binary += part
    count = len(pictures)

    def texture(i):
        moved = {"offset": [0.1, 0.2], "rotation": 0.5, "scale": [2, 3]}
        return {"index": i % count, "texCoord": rnd.choice([0, 0, 1]), "extensions": {"KHR_texture_transform": moved}}

    material = {
        "name": "m", "alphaMode": rnd.choice(["OPAQUE", "MASK", "BLEND"]), "alphaCutoff": 0.5, "doubleSided": True,
        "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "baseColorTexture": texture(0), "metallicFactor": 0.5,
                                 "roughnessFactor": 0.5, "metallicRoughnessTexture": texture(1)},
        "normalTexture": {**texture(2), "scale": 1}, "occlusionTexture": {**texture(1), "strength": 1},
        "emissiveTexture": texture(0), "emissiveFactor": [0.1, 0.1, 0.1],
        "extensions": {"KHR_materials_emissive_strength": {"emissiveStrength": 2}}}

    def numbers(view, kind, count, component=5126, **more):
        return {"bufferView": view, "componentType": component, "count": count, "type": kind, **more}

    return {
        "asset": {"version": "2.0"}, "extensionsUsed": ["KHR_texture_transform", "KHR_materials_emissive_strength"],
        "buffers": [{"byteLength": len(binary)}], "bufferViews": views,
        "accessors": [numbers(0, "VEC3", 4, min=[-1, 0, 0], max=[1, 2, 0]), numbers(1, "VEC3", 4), numbers(2, "VEC2", 4),
                      numbers(3, "VEC2", 4), numbers(4, "SCALAR", 12, 5123)],
        "images": [{"bufferView": 5 + i, "mimeType": "image/png"} for i in range(count)],
        "samplers": [{"wrapS": 33071, "wrapT": 33648, "magFilter": 9728}, {}],
        "textures": [{"sampler": i % 2, "source": i} for i in range(count)], "materials": [material],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2, "TEXCOORD_1": 3}, "indices": 4, "material": 0}]}],
        "nodes": [{"mesh": 0}], "scenes": [{"nodes": [0]}], "scene": 0}, binary


# A small person: enough for the engine to find legs, a spine and limbs. Name, what it hangs on, and where.
BONES = [("hips", None, (0, 0.9, 0)), ("spine", 0, (0, 1.1, 0)), ("head", 1, (0, 1.5, 0)), ("hand_l", 1, (0.4, 1.2, 0))]
for _side, _x in (("l", 0.1), ("r", -0.1)):
    _at = len(BONES)
    BONES += [(f"thigh_{_side}", 0, (_x, 0.85, 0)), (f"shin_{_side}", _at, (_x, 0.45, 0.01)),
              (f"foot_{_side}", _at + 1, (_x, 0.08, 0)), (f"toe_{_side}", _at + 2, (_x, 0.05, 0.12))]
ODD_FLOATS = [float("nan"), float("inf"), -float("inf"), 0.0, -1.0, 1e30, -1e30, 1e-30, 3.4e38, 1000.0]


def figure(rnd, odd=False):
    """A person of boxes with a skin and clips that have every kind of keys. Returns the tree of the file and its bytes.
    With `odd`, one of the lists of numbers holds something that it shouldn't, or the joints go in a circle."""
    count = len(BONES)
    places, joints, weights, corners = [], [], [], []
    for number, (_, parent, (x, y, z)) in enumerate(BONES):
        first = len(places) // 3
        for corner in range(8):
            places += [x + (0.05 if corner & 1 else -0.05), max(0, y + (0.1 if corner & 2 else -0.1)), z + (0.05 if corner & 4 else -0.05)]
            joints += [number, parent or 0, 0, 0]
            weights += [0.8, 0.2, 0, 0]
        for a, b, c, d in ((0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)):
            corners += [first + n for n in (a, b, c, a, c, d)]
    binds = []
    for _, _, at in BONES:
        binds += [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, -at[0], -at[1], -at[2], 1]
    # What the lists are made of, so that one of them can be spoilt before it's written.
    lists = [["VEC3", 5126, places], ["VEC4", rnd.choice([5121, 5123]), joints], ["VEC4", 5126, weights],
             ["SCALAR", 5123, corners], ["MAT4", 5126, binds]]
    clips = []
    for name, seconds, wide in (("idle", 2.0, 0.02), ("walk", 1.0, 0.5), ("run", 0.6, 0.9), ("fall", 0.5, 0.3)):
        way, keys = rnd.choice(["STEP", "LINEAR", "CUBICSPLINE"]), rnd.choice([1, 2, 9])
        times = [seconds * k / max(keys - 1, 1) for k in range(keys)]
        clip = {"name": name, "samplers": [], "channels": []}
        lists.append(["SCALAR", 5126, times])
        input_at = len(lists) - 1
        for number, (bone, _, at) in enumerate(BONES):
            if bone.startswith("thigh") or bone == "hips" or rnd.random() < 0.2:
                values, still = [], [0, 0, 0] if bone == "hips" else [0] * 4
                for t in times:
                    swing = wide * math.sin(2 * math.pi * t / seconds + (math.pi if bone.endswith("_r") else 0))
                    value = [at[0], at[1] + 0.02 * swing, at[2]] if bone == "hips" else [math.sin(swing / 2), 0, 0, math.cos(swing / 2)]
                    values += still + value + still if way == "CUBICSPLINE" else value
                lists.append(["VEC3" if bone == "hips" else "VEC4", 5126, values])
                clip["channels"].append({"sampler": len(clip["samplers"]), "target": {"node": number, "path": "translation" if bone == "hips" else "rotation"}})
                clip["samplers"].append({"input": input_at, "output": len(lists) - 1, "interpolation": way})
        clips.append(clip)
    nodes = [{"name": name, "translation": list(sub_places(at, BONES[parent][2]) if parent is not None else at),
              "children": [n for n, bone in enumerate(BONES) if bone[1] == number]} for number, (name, parent, at) in enumerate(BONES)]
    for node in nodes:
        if not node["children"]:
            del node["children"]
    nodes.append({"mesh": 0, "skin": 0})
    if odd:
        spoil(rnd, lists, nodes)
    binary, views, accessors = b"", [], []
    for kind, component, values in lists:
        width = {"SCALAR": 1, "VEC3": 3, "VEC4": 4, "MAT4": 16}[kind]
        part = struct.pack(f"<{len(values)}{ {5121: 'B', 5123: 'H', 5126: 'f'}[component] }", *values)
        binary += b"\0" * (-len(binary) % 4)
        views.append({"buffer": 0, "byteOffset": len(binary), "byteLength": len(part)})
        accessors.append({"bufferView": len(views) - 1, "componentType": component, "count": len(values) // width, "type": kind})
        binary += part
    accessors[0].update(min=[-1, 0, -1], max=[1, 2, 1])
    return {
        "asset": {"version": "2.0"}, "buffers": [{"byteLength": len(binary)}], "bufferViews": views, "accessors": accessors,
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "JOINTS_0": 1, "WEIGHTS_0": 2}, "indices": 3}]}],
        "skins": [{"joints": list(range(count)), "inverseBindMatrices": 4, "skeleton": 0}], "animations": clips,
        "nodes": nodes, "scenes": [{"nodes": [0, count]}], "scene": 0}, binary


def sub_places(a, b):
    return [x - y for x, y in zip(a, b)]


def spoil(rnd, lists, nodes):
    chance = rnd.random()
    if chance < 0.15:  # A circle: a joint hangs on one that hangs on it.
        low = rnd.randrange(1, len(BONES))
        nodes[low].setdefault("children", []).append(rnd.choice([0, low, BONES[low][1]]))
        return
    if chance < 0.3:  # Keys that go back, or stand still.
        times = rnd.choice([entry for entry in lists[5:] if entry[0] == "SCALAR"])[2]
        times[rnd.randrange(len(times))] = rnd.choice([0.0, times[-1], -1.0, 1e9, 1e30])
        times[:] = times[::-1] if rnd.random() < 0.3 else times
        return
    kind, component, values = rnd.choice([lists[1], lists[2], lists[2], lists[4], lists[4], rnd.choice(lists[5:]), rnd.choice(lists)])
    for _ in range(rnd.choice([1, 1, 4, len(values)])):
        at = rnd.randrange(len(values))
        values[at] = rnd.choice(ODD_FLOATS) if component == 5126 else rnd.choice([0, 1, len(BONES) - 1, len(BONES), 127, 255])
