#!/usr/bin/env python3
"""Report tile-edge step ratios for Load-bearing. Only input errors fail the command."""

import math
from operator import sub
import struct
import sys
from typing import NamedTuple
import zlib

from audit_assets import read_file
from audit_load_bearing import GAME, LOOK, MAX_FILE_BYTES, OUTPUTS, ROOT, directory

MAX_SIDE = 1024
LIMIT = 1.5
# look.SURFACES uses repeat_m on the other ten colour/normal pairs.
SINGLE_USE = {
    "crate.png": "one crate face",
    "crate_normal.png": "one crate face",
    "dial.png": "clamped clock face",
    "trees.png": "clamped tree atlas",
    "trees_normal.png": "clamped tree atlas",
}
TEXTURES = {path.removeprefix("textures/") for path in OUTPUTS[LOOK] if path.startswith("textures/")}
TILES = sorted(TEXTURES - SINGLE_USE.keys())


def decode_png(data):
    """The 8-bit RGB and indexed PNG subset emitted by mill/make_textures.py."""
    if len(data) > MAX_FILE_BYTES or not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError(f"expected a PNG up to {MAX_FILE_BYTES} bytes")
    offset = 8

    def chunk(expected):
        nonlocal offset
        if offset + 12 > len(data):
            raise ValueError(f"missing or truncated {expected!r} chunk")
        length, tag = struct.unpack_from(">I4s", data, offset)
        end = offset + 8 + length
        if tag != expected or end + 4 > len(data):
            raise ValueError(f"expected complete {expected!r} chunk, got {tag!r} length {length}")
        if zlib.crc32(data[offset + 4:end]) != struct.unpack_from(">I", data, end)[0]:
            raise ValueError(f"bad CRC for {tag!r}")
        body = data[offset + 8:end]
        offset = end + 4
        return body

    header = chunk(b"IHDR")
    if len(header) != 13:
        raise ValueError("expected 13-byte IHDR")
    width, height, depth, kind, compression, filtering, interlace = struct.unpack(">IIBBBBB", header)
    if not (2 <= width <= MAX_SIDE and 2 <= height <= MAX_SIDE):
        raise ValueError(f"size {width}x{height}, each side must be 2..{MAX_SIDE}")
    if kind not in (2, 3) or (depth, compression, filtering, interlace) != (8, 0, 0, 0):
        raise ValueError("expected non-interlaced 8-bit RGB or indexed PNG")
    channels = 3 if kind == 2 else 1
    if kind == 3:
        table = chunk(b"PLTE")
        if not 3 <= len(table) <= 768 or len(table) % 3:
            raise ValueError("expected 1..256 RGB palette entries")
        palette = [table[i:i + 3] for i in range(0, len(table), 3)]
    compressed = chunk(b"IDAT")
    if chunk(b"IEND") or offset != len(data):
        raise ValueError("expected empty IEND with no trailing bytes")

    stride = 1 + width * channels
    size = height * stride
    stream = zlib.decompressobj()
    try:
        raw = stream.decompress(compressed, size + 1)
    except zlib.error as error:
        raise ValueError(f"invalid PNG deflate stream: {error}") from error
    if len(raw) != size or not stream.eof or stream.unused_data:
        raise ValueError(f"expected one complete PNG stream of {size} decoded bytes")

    rows = []
    previous = bytes(stride - 1)
    for start in range(0, size, stride):
        mode = raw[start]
        row = bytearray(raw[start + 1:start + stride])
        if mode == 1:  # Sub
            for i in range(channels, len(row)):
                row[i] = (row[i] + row[i - channels]) & 255
        elif mode == 2:  # Up
            row = bytes((v + p) & 255 for v, p in zip(row, previous))
        elif mode != 0:
            raise ValueError(f"unsupported row filter {mode}, expected None, Sub or Up")
        previous = row
        if kind == 3:
            if max(row) >= len(palette):
                raise ValueError("pixel index outside PNG palette")
            rows.append(b"".join(palette[i] for i in row))
        else:
            rows.append(bytes(row))
    return rows


class Steps(NamedTuple):
    edge: float
    ordinary: float
    ratio: float


def compare(edge, interior, pairs, span):
    # There are 'pairs' pixel pairs at the wrap and span - 1 times as many inside.
    # Form the ratio from integer sums so equality at 1.5 is never rounded down.
    ratio = edge * (span - 1) / interior if interior else (math.inf if edge else 0.0)
    return Steps(edge / (3 * pairs), interior / (3 * pairs * (span - 1)), ratio)


def difference(a, b):
    return sum(map(abs, map(sub, a, b)))


def measure(rows):
    """Mean absolute step per RGB channel, first along X and then along Y."""
    height = len(rows)
    if (not 2 <= height <= MAX_SIDE or not isinstance(rows[0], bytes)
            or not 6 <= len(rows[0]) <= 3 * MAX_SIDE or len(rows[0]) % 3):
        raise ValueError(f"expected RGB rows with sides of 2..{MAX_SIDE} pixels")
    width = len(rows[0]) // 3
    edge_x = inside_x = inside_y = 0
    for y, row in enumerate(rows):
        if not isinstance(row, bytes) or len(row) != width * 3:
            raise ValueError(f"row {y} must contain {width * 3} RGB bytes")
        edge_x += difference(row[:3], row[-3:])
        inside_x += difference(row[:-3], row[3:])
        if y:
            inside_y += difference(rows[y - 1], row)
    return (compare(edge_x, inside_x, height, width),
            compare(difference(rows[0], rows[-1]), inside_y, width, height))


def main():
    directory(ROOT / "examples")
    folder = directory(directory(ROOT / GAME) / "textures")
    print(f"Mean absolute RGB byte step. Proposed ratio < {LIMIT}x. Normal maps use the same byte diagnostic.")
    print(f"{'Tile':28} {'X wrap / inside  ratio':>25}   {'Y wrap / inside  ratio':>25}   Miss")
    misses = {"colour": 0, "normal": 0}
    for name in TILES:
        try:
            steps = measure(decode_png(read_file(folder / name, MAX_FILE_BYTES)))
        except (OSError, ValueError) as error:
            raise ValueError(f"{name}: {error}") from error
        bad = [axis for axis, item in zip("XY", steps) if item.ratio >= LIMIT]
        misses["normal" if name.endswith("_normal.png") else "colour"] += len(bad)
        columns = []
        for item in steps:
            ratio = "flat" if not item.edge and not item.ordinary else f"{item.ratio:.3f}x"
            columns.append(f"{item.edge:7.3f} / {item.ordinary:7.3f} {ratio:>8}")
        print(f"{name:28} {'   '.join(columns)}   {','.join(bad) or '-'}")
    print(f"{sum(misses.values())} of {2 * len(TILES)} axis comparisons missed the proposal "
          f"({misses['colour']} colour, {misses['normal']} normal). Report only.")
    for name, reason in SINGLE_USE.items():
        print(f"Excluded {name} ({reason})")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        sys.exit(f"Cannot measure Load-bearing seams: {error}")
