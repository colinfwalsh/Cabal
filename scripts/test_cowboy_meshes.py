#!/usr/bin/env python3
"""In-memory fixtures for the offline geometry check."""

import contextlib
import io
import math
import struct
import unittest
from unittest.mock import patch

import check_cowboy_meshes as check
from lib.make_files import glb


def triangle(points=((0, 0, 0), (1, 0, 0), (0, 2, 0)), indices=(0, 1, 2)):
    # Interleaved positions, a leading attribute, a nonzero view offset and padded BIN.
    vertices = b"".join(struct.pack("<I3f", 99, *point) for point in points)
    corners = bytes(indices)
    binary = b"abcd" + vertices + corners
    return {
        "asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}],
        "accessors": [
            {"type": "VEC3", "componentType": 5126, "count": len(points), "bufferView": 0, "byteOffset": 4,
             "min": [0, 0, 0], "max": [1, 2, 0]},
            {"type": "SCALAR", "componentType": 5121, "count": len(corners), "bufferView": 1}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 4, "byteLength": len(vertices), "byteStride": 16},
            {"buffer": 0, "byteOffset": 4 + len(vertices), "byteLength": len(corners)}],
        "buffers": [{"byteLength": len(binary)}]}, binary


class GeometryTest(unittest.TestCase):
    def setUp(self):
        self.doc, self.binary = triangle()
        self.node = self.doc["nodes"][0]

    def measure(self):
        return check.measure(glb(self.doc, self.binary))

    def test_transformed_bounds(self):
        self.node.update(scale=[-2, 3, 4], translation=[10, 20, 30], rotation=[0, 0, math.sqrt(.5), math.sqrt(.5)])
        vertices, triangles, size = self.measure()
        self.assertEqual((vertices, triangles), (3, 1))
        self.assertAlmostEqual(size[0], 6)
        self.assertAlmostEqual(size[1], 2)
        self.assertEqual(size[2], 0)

    def test_column_major_matrix(self):
        self.node["matrix"] = [0, 2, 0, 0, -3, 0, 0, 0, 0, 0, 1, 0, 5, 7, 8, 1]
        self.assertEqual(self.measure()[2], (6, 2, 0))

    def test_centimetres_and_false_metadata(self):
        self.doc, self.binary = triangle(((0, 0, 0), (100, 0, 0), (0, 200, 0)))
        with self.assertRaisesRegex(ValueError, "Y.*200.*2"):
            check.check_scale(self.measure()[2], {"Y": 2})
        self.doc["nodes"][0]["scale"] = [.01] * 3
        check.check_scale(self.measure()[2], {"Y": 2})

    def test_ten_percent_includes_float32_endpoints(self):
        for height in (.9, 1.1):
            size = check.measure(glb(*triangle(((0, 0, 0), (1, 0, 0), (0, height, 0)))))[2]
            check.check_scale(size, {"Y": 1})
        for height in (.899, 1.101):
            with self.assertRaisesRegex(ValueError, "Y span"):
                check.check_scale((1, height, 0), {"Y": 1})

    def test_each_model_rejects_distortion_on_each_axis(self):
        for name, targets in check.DIMENSIONS.items():
            data = check.read_file(check.FOLDER / name, check.MAX_FILE_BYTES)
            check.check_scale(check.measure(data)[2], targets)
            doc, binary = check.unpack(data)
            node = doc["nodes"][0]
            original = node.get("scale", [1, 1, 1])
            for i, axis in enumerate("XYZ"):
                for factor in (.8, 1.2):
                    with self.subTest(model=name, axis=axis, factor=factor):
                        node["scale"] = original.copy()
                        node["scale"][i] *= factor
                        size = check.measure(glb(doc, bytes(binary)))[2]
                        with self.assertRaisesRegex(ValueError, f"{axis} span"):
                            check.check_scale(size, targets)

    def test_unused_position_does_not_change_size_but_must_be_finite(self):
        for value in (50, math.nan, math.inf, -math.inf):
            self.doc, self.binary = triangle(((0, 0, 0), (1, 0, 0), (0, 2, 0), (value, 0, 0)))
            if value == 50:
                self.assertEqual(self.measure()[2], (1, 2, 0))
            else:
                with self.assertRaisesRegex(ValueError, "POSITION.*3.*finite"):
                    self.measure()

    def test_indices(self):
        for indices, problem in [((0, 1, 3), "index 3"), ((0, 1), "multiple of 3"),
                                 ((0, 1, 1), "degenerate"), ((0, 1, 255), "index 255")]:
            with self.subTest(indices=indices), self.assertRaisesRegex(ValueError, problem):
                check.measure(glb(*triangle(indices=indices)))

    def test_uint32_and_unindexed(self):
        self.doc["accessors"][1]["componentType"] = 5125
        self.binary = self.binary[:-3] + struct.pack("<3I", 0, 1, 2)
        self.doc["bufferViews"][1]["byteLength"] = 12
        self.doc["buffers"][0]["byteLength"] = len(self.binary)
        self.assertEqual(self.measure(), (3, 1, (1, 2, 0)))
        del self.doc["meshes"][0]["primitives"][0]["indices"]
        self.assertEqual(self.measure(), (3, 1, (1, 2, 0)))

    def test_collinear_or_collapsed(self):
        self.node["scale"] = [1, 0, 1]
        with self.assertRaisesRegex(ValueError, "degenerate"):
            self.measure()
        with self.assertRaisesRegex(ValueError, "degenerate"):
            check.measure(glb(*triangle(((0, 0, 0), (1, 1, 1), (2, 2, 2)))))

    def test_bad_references_and_ranges(self):
        for table, key, value in [
            ("accessors", "count", 2**62), ("accessors", "bufferView", -1),
            ("accessors", "byteOffset", 8), ("accessors", "byteOffset", 1),
            ("accessors", "count", True), ("bufferViews", "byteStride", 4),
            ("bufferViews", "byteOffset", 2**60), ("bufferViews", "byteLength", 47),
            ("buffers", "byteLength", len(self.binary) - 1), ("nodes", "mesh", False),
            ("nodes", "rotation", [0, 0, 0, 0]), ("nodes", "translation", [1, 2, math.inf]),
            ("nodes", "scale", [1, 3e38, 1]), ("nodes", "matrix", [0] * 16),
        ]:
            with self.subTest(table=table, key=key, value=value), self.assertRaises(ValueError):
                doc, binary = triangle()
                doc[table][0][key] = value
                check.measure(glb(doc, binary))

    def test_bad_container(self):
        good = glb(self.doc, self.binary)
        for invalid in (good[:15], good[:-1], good + b"x", b"GLTF" + good[4:],
                        good[:12] + b"\xff" * 4 + good[16:], good.replace(b"BIN\0", b"DATA"),
                        glb([], b""), glb({"padding": "x" * check.MAX_JSON_BYTES}, b"")):
            with self.assertRaises(ValueError):
                check.measure(invalid)

    def test_unsupported(self):
        for table, key, value in [("nodes", "children", [1]), ("nodes", "skin", 0),
                                  ("accessors", "sparse", {}), ("buffers", "uri", "external.bin")]:
            with self.subTest(table=table), self.assertRaises(check.Unsupported):
                doc, binary = triangle()
                doc[table][0][key] = value
                check.measure(glb(doc, binary))

    def test_second_primitive_checked(self):
        self.doc["meshes"][0]["primitives"].append({"attributes": {"POSITION": 0}, "indices": 99})
        with self.assertRaisesRegex(ValueError, "primitive 1.*99"):
            self.measure()

    def test_repeated_accessors_consume_the_total_budget(self):
        self.doc["meshes"][0]["primitives"] *= 2
        for limit in ("MAX_INDICES", "MAX_VERTICES"):
            with patch.object(check, limit, 5), self.assertRaisesRegex(ValueError, "primitive 1.*count"):
                self.measure()
        self.doc["meshes"][0]["primitives"] *= check.MAX_PRIMITIVES
        with self.assertRaisesRegex(check.Unsupported, "primitives"):
            self.measure()

    def test_report_continues_after_a_bad_asset(self):
        read = check.read_file

        def with_defect(path, limit):
            if path.name == "desert_mesa.glb":
                return glb(*triangle(indices=(0, 2, 2)))
            return read(path, limit)

        out, err = io.StringIO(), io.StringIO()
        with patch.object(check, "read_file", with_defect), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(check.main(), 1)
        self.assertIn("desert_mesa.glb: failed: primitive 0: degenerate triangle 0", err.getvalue())
        self.assertIn("whiskey_bottle.glb", out.getvalue())


if __name__ == "__main__":
    unittest.main()
