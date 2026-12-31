#!/usr/bin/env python3
"""Synthetic checks of tile-edge measurements and the PNG subset used by Load-bearing."""

import contextlib
import io
import math
import runpy
import struct
import unittest
from unittest.mock import patch
import zlib

import check_load_bearing_seams as seams
from lib.make_files import png_chunk


def png(raw, width=2, height=2, palette=None, kind=2, extra=b""):
    header = struct.pack(">IIBBBBB", width, height, 8, 3 if palette is not None else kind, 0, 0, 0)
    colors = png_chunk(b"PLTE", palette) if palette is not None else b""
    return (b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", header) + colors
            + png_chunk(b"IDAT", zlib.compress(raw) + extra) + png_chunk(b"IEND", b""))


def grey(values):
    return b"".join(bytes([v]) * 3 for v in values)


class MeasurementTest(unittest.TestCase):
    def test_periodic_non_square_tile(self):
        # The last-to-first step is one ordinary step along both axes.
        rows = [grey([v + y for v in [0, 4, 8, 4]]) for y in (0, 1, 2, 3, 2, 1)]
        self.assertEqual(seams.measure(rows), ((4, 4, 1), (1, 1, 1)))

    def test_flat_tile(self):
        flat = seams.Steps(0, 0, 0)
        self.assertEqual(seams.measure([grey([42] * 5)] * 3), (flat, flat))
        self.assertEqual(seams.compare(1, 0, 3, 3).ratio, math.inf)

    def test_flat_interior_with_last_column_fault(self):
        # The last column also has one ordinary neighbour. The wrap must not join that average.
        x, y = seams.measure([grey([0, 0, 0, 0, 24])] * 3)
        self.assertEqual(x, (24, 6, 4))
        self.assertEqual(y, (0, 0, 0))

    def test_last_row_fault_in_just_one_channel(self):
        rows = [bytes(12)] * 3 + [bytes([0, 0, 90]) * 4]
        x, y = seams.measure(rows)
        self.assertEqual(x, (0, 0, 0))
        self.assertEqual(y, (30, 10, 3))

    def test_strict_threshold_and_both_faults_in_report(self):
        rows = [grey([v + y for v in [0, 3, 2, 2]]) for y in (0, 0, 0, 20)]
        data = png(b"".join(b"\0" + row for row in rows), 4, 4)
        output = io.StringIO()
        with patch.object(seams, "TILES", ["sample.png"]), patch.object(seams, "read_file", return_value=data):
            with contextlib.redirect_stdout(output):
                seams.main()
        self.assertIn("1.500x", output.getvalue())
        self.assertIn("X,Y", output.getvalue())
        self.assertIn("2 of 2", output.getvalue())

    def test_invalid_rows(self):
        for rows in ([], [None, None], [bytes(6)], [bytes(3)] * 2, [bytes(7)] * 3, [bytes(6), bytes(9)],
                     [bytes(3 * (seams.MAX_SIDE + 1))] * 2, [bytes(6)] * (seams.MAX_SIDE + 1)):
            with self.assertRaises(ValueError):
                seams.measure(rows)

    def test_coverage_matches_material_uses(self):
        materials = runpy.run_path(str(seams.ROOT / seams.GAME / "look.py"))["SURFACES"]
        repeated, single = set(), set()
        for item in materials:
            names = {value + ".png" for key, value in item.items() if key.endswith("_texture")}
            if "repeat_m" in item:
                self.assertEqual(item.get("wrap", "repeat"), "repeat")
                repeated.update(names)
            else:
                single.update(names)
        self.assertEqual(set(seams.TILES), repeated)
        self.assertEqual(set(seams.SINGLE_USE), single)
        self.assertTrue(single.isdisjoint(repeated))


class PNGTest(unittest.TestCase):
    def test_palette_expansion_before_comparison(self):
        data = png(b"\0\0\1\2\0\0\1\2", width=3, palette=grey([30, 80, 30]))
        rows = seams.decode_png(data)
        self.assertEqual(rows, [grey([30, 80, 30])] * 2)
        self.assertEqual(seams.measure(rows)[0], (0, 50, 0))

    def test_rgb_sub_then_up_with_overflow(self):
        data = png(bytes([1, 255, 2, 4, 2, 3, 4, 2, 1, 0, 255, 0, 0, 0]))
        self.assertEqual(seams.decode_png(data), [bytes([255, 2, 4, 1, 5, 8]), bytes([0, 2, 3, 1, 5, 8])])

    def test_bad_png_structure(self):
        raw = bytes(14)
        good = png(raw)
        for data in (b"", good[1:], good[:-1], good + b"x", good[:8] + b"\xff" * 4 + good[12:],
                     good[:29] + b"bad!" + good[33:], png(raw, kind=6), png(b"\x05" + raw[1:]),
                     png(bytes(6), palette=b""), png(bytes(6), palette=b"xx"),
                     png(b"\0\0\1\0\0\0", palette=bytes(3))):
            with self.assertRaises(ValueError):
                seams.decode_png(data)

    def test_bounded_decode(self):
        for data in (png(b"", 0, 2), png(b"", 2, 1), png(b"", 2**31, 2**31),
                     png(bytes(13)), png(bytes(500_000)), png(bytes(14), extra=zlib.compress(b"x")),
                     png(bytes(14)) + bytes(seams.MAX_FILE_BYTES)):
            with self.assertRaises(ValueError):
                seams.decode_png(data)

    def test_corrupt_input_names_the_tile(self):
        with patch.object(seams, "TILES", ["sample.png"]), patch.object(seams, "read_file", return_value=b""):
            with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, "sample.png.*PNG"):
                seams.main()


if __name__ == "__main__":
    unittest.main()
