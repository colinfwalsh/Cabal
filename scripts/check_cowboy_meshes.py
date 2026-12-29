#!/usr/bin/env python3
"""Check High Noon Cabal's static GLBs offline, independently of their hashes."""

import json
import math
from pathlib import Path
import struct
import sys

from audit_assets import MAX_MANIFEST_BYTES, read_file, unique_fields

FOLDER = Path(__file__).resolve().parents[1] / "assets/cowboy"
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_JSON_BYTES = 64 * 1024
MAX_NUMBER_CHARS = 64
MAX_PRIMITIVES = 32
MAX_ENTRIES = 256
MAX_VERTICES = 32768
MAX_INDICES = 3 * MAX_VERTICES
MAX_STRIDE = 252
MAX_FLOAT = 3.4028234663852886e38


def mesa_dimensions():
    """Project Mesa_Butte's 11 rings as sampled by buildLatheObject."""
    radii = (6.2, 5.2, 4.4, 4.0, 3.3, 3.1, 2.7, 2.6, 2.45, 2.38, 2.25)
    xs, zs = [], []
    for i, radius in enumerate(radii):
        for segment in range(28):
            a = math.tau * segment / 28
            wobble = .12 * math.sin(3*a + 1.1*i) * math.cos(2*a - .7*i)
            r = radius * (1 + wobble)
            xs.append(r * math.cos(a))
            zs.append(-r * math.sin(a))  # Blender Y becomes glTF -Z.
    return {"X": max(xs) - min(xs), "Y": 4.8, "Z": max(zs) - min(zs)}


def revolver_dimensions():
    """Nominal outer spans before addBox bevels the sight and butt cap."""
    # Both boxes rotate about Blender X. Project their half-sizes onto Blender Z and Y.
    sight_top = .049 + .010 * math.sin(.22) + .008 * math.cos(.22)
    cap_bottom = -.106 - .021 * math.sin(.46) - .0055 * math.cos(.46)
    cap_back = -.094 - .021 * math.cos(.46) - .0055 * math.sin(.46)
    muzzle_front = .242 + .009 / 2
    return {"X": 2 * .025, "Y": sight_top - cap_bottom, "Z": muzzle_front - cap_back}


# Metres from build_cowboy_assets.mjs, before staging the scene. See assets/cowboy/README.md.
DIMENSIONS = {
    "desert_mesa.glb": mesa_dimensions(),
    "emerald_bottle.glb": {"X": .0864, "Y": .376, "Z": .0864},
    "revolver.glb": revolver_dimensions(),
    "ruby_bottle.glb": {"X": .136, "Y": .332, "Z": .136},
    "saguaro_cactus.glb": {"X": (.58 + .11) - (-.62 - .115), "Y": 3.2, "Z": .44},
    "saloon_barrel.glb": {"X": .62, "Y": .90, "Z": .62},
    "timber_fence.glb": {"X": 4.60, "Y": 1.02, "Z": .28},
    "whiskey_bottle.glb": {"X": .0984, "Y": .345, "Z": .0984},
}
TOLERANCE = .10
FLOAT32_EPSILON = 2**-23


class Unsupported(ValueError):
    """Outside the static, single-node subset checked here."""


def integer(value, name, high, low=0):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} must be an integer in {low}..{high}, got {value!r:.80}")
    return value


def objects(doc, name, limit):
    items = doc.get(name)
    if not isinstance(items, list) or not items:
        raise ValueError(f"{name} must be a nonempty array of objects")
    if len(items) > limit:
        raise Unsupported(f"{len(items)} {name}, supported maximum {limit}")
    if not all(isinstance(item, dict) for item in items):
        raise ValueError(f"{name} must contain objects")
    return items


def json_number(text):
    if len(text) > MAX_NUMBER_CHARS or not math.isfinite(float(text)):
        raise ValueError(f"expected a finite JSON number up to {MAX_NUMBER_CHARS} characters, got {text[:64]}")
    return float(text) if any(c in text for c in ".Ee") else int(text)


def unpack(data):
    if not 28 <= len(data) <= MAX_FILE_BYTES:
        raise ValueError(f"GLB size {len(data)} outside 28..{MAX_FILE_BYTES} bytes")
    magic, version, length, size, kind = struct.unpack_from("<4sIII4s", data)
    if (magic, version, length, kind) != (b"glTF", 2, len(data), b"JSON"):
        raise ValueError("expected GLB 2 header with exact file length and first chunk JSON")
    if size % 4 or size > min(MAX_JSON_BYTES, len(data) - 28):
        raise ValueError(f"JSON length {size} exceeds file or {MAX_JSON_BYTES} bytes, or is unaligned")
    count, kind = struct.unpack_from("<I4s", data, 20 + size)
    if kind != b"BIN\0" or count % 4 or count != len(data) - 28 - size:
        raise ValueError(f"expected one aligned BIN chunk filling the file, got {kind!r} length {count}")
    doc = json.loads(data[20:20 + size].decode("utf-8"), object_pairs_hook=unique_fields,
                     parse_int=json_number, parse_float=json_number, parse_constant=json_number)
    if not isinstance(doc, dict) or not isinstance(doc.get("asset"), dict) or doc["asset"].get("version") != "2.0":
        raise ValueError("expected glTF asset.version 2.0")
    buffer = objects(doc, "buffers", 1)[0]
    if "uri" in buffer:
        raise Unsupported("expected embedded BIN, found buffer URI")
    length = integer(buffer.get("byteLength"), "buffer.byteLength", count, max(1, count - 3))
    return doc, memoryview(data)[28 + size:28 + size + length]


def transform(doc):
    """Linear part of the single root transform. Translation cancels from every size and edge."""
    scene = objects(doc, "scenes", 1)[0]
    node = objects(doc, "nodes", 1)[0]
    integer(doc.get("scene", 0), "scene", 0)
    if scene.get("nodes") != [0] or type(scene["nodes"][0]) is not int:
        raise ValueError("expected scene root nodes [0]")
    if {"children", "skin", "weights", "extensions"} & node.keys() or "animations" in doc or "skins" in doc:
        raise Unsupported("expected a static mesh without child nodes, skin, animation, weights or extensions")
    integer(node.get("mesh"), "node.mesh", 0)

    def vector(key, default):
        values = node.get(key, default)
        if (not isinstance(values, list) or len(values) != len(default)
                or any(type(x) not in (float, int) or abs(x) > MAX_FLOAT for x in values)):
            raise ValueError(f"node.{key} must have {len(default)} finite float32 components")
        return values

    if "matrix" in node:
        if {"translation", "rotation", "scale"} & node.keys():
            raise ValueError("node.matrix cannot accompany translation, rotation or scale")
        matrix = vector("matrix", [0] * 16)
        if matrix[3::4] != [0, 0, 0, 1]:
            raise ValueError("expected affine column-major node.matrix with last row [0, 0, 0, 1]")
        return [matrix[i:12:4] for i in range(3)]

    vector("translation", [0, 0, 0])
    scale = vector("scale", [1, 1, 1])
    x, y, z, w = vector("rotation", [0, 0, 0, 1])
    if abs(math.hypot(x, y, z, w) - 1) > 1e-5:
        raise ValueError("node.rotation must be a unit quaternion")
    rows = [(1 - 2*(y*y + z*z), 2*(x*y - z*w), 2*(x*z + y*w)),
            (2*(x*y + z*w), 1 - 2*(x*x + z*z), 2*(y*z - x*w)),
            (2*(x*z - y*w), 2*(y*z + x*w), 1 - 2*(x*x + y*y))]
    return [[r * s for r, s in zip(row, scale)] for row in rows]


def elements(accessors, views, binary, index, positions, remaining):
    name = "POSITION" if positions else "indices"
    item = accessors[integer(index, name + " accessor", len(accessors) - 1)]
    if "sparse" in item or "extensions" in item or item.get("normalized", False) is not False:
        raise Unsupported(f"{name} requires dense, uncompressed and unnormalized data")
    view = views[integer(item.get("bufferView"), name + " bufferView", len(views) - 1)]
    if "extensions" in view:
        raise Unsupported(f"{name} bufferView has extensions")
    component = integer(item.get("componentType"), "componentType", 65535)
    fmt = {5126: "<3f"} if positions else {5121: "<B", 5123: "<H", 5125: "<I"}
    if component not in fmt or item.get("type") != ("VEC3" if positions else "SCALAR"):
        raise Unsupported(f"{name} requires float32 VEC3 positions and unsigned SCALAR indices")
    reader = struct.Struct(fmt[component])
    count = integer(item.get("count"), name + " count", remaining, 1)
    integer(view.get("buffer"), "bufferView.buffer", 0)
    start = integer(view.get("byteOffset", 0), "view.byteOffset", len(binary))
    length = integer(view.get("byteLength"), "view.byteLength", len(binary) - start, 1)
    offset = integer(item.get("byteOffset", 0), name + " byteOffset", length)
    stride = integer(view.get("byteStride", reader.size), "byteStride", MAX_STRIDE, reader.size)
    alignment = 4 if positions else reader.size
    if start % alignment or offset % alignment or stride % alignment or (not positions and "byteStride" in view):
        raise ValueError(f"{name} needs {alignment}-byte alignment and indices must be tightly packed")
    if (count - 1) * stride + reader.size > length - offset:
        raise ValueError(f"{count} {name} elements at offset {offset} with stride {stride} exceed {length}-byte view")
    return [reader.unpack_from(binary, start + offset + i * stride) for i in range(count)]


def degenerate(a, b, c):
    """Compare twice the area to the longest squared edge, independent of scale and corner order."""
    x, y, z = (i - j for i, j in zip(b, a))
    u, v, w = (i - j for i, j in zip(c, a))
    area2 = math.hypot(y*w - z*v, z*u - x*w, x*v - y*u)
    longest2 = max(x*x + y*y + z*z, u*u + v*v + w*w, (x-u)**2 + (y-v)**2 + (z-w)**2)
    return area2 <= 1e-12 * longest2


def measure(data):
    doc, binary = unpack(data)
    matrix = transform(doc)
    accessors = objects(doc, "accessors", MAX_ENTRIES)
    views = objects(doc, "bufferViews", MAX_ENTRIES)
    mesh = objects(doc, "meshes", 1)[0]
    primitives = objects(mesh, "primitives", MAX_PRIMITIVES)
    if doc.get("extensionsRequired") or "extensions" in mesh or "weights" in mesh:
        raise Unsupported("required extensions or mesh deformation")
    low, high = [math.inf] * 3, [-math.inf] * 3
    vertices = indices = 0
    for number, primitive in enumerate(primitives):
        try:
            if integer(primitive.get("mode", 4), "mode", 6) != 4 or {"targets", "extensions"} & primitive.keys():
                raise Unsupported("expected static TRIANGLES without morphs or compression")
            attrs = primitive.get("attributes")
            if not isinstance(attrs, dict) or "POSITION" not in attrs:
                raise ValueError("missing attributes.POSITION")
            coords = elements(accessors, views, binary, attrs["POSITION"], True, MAX_VERTICES - vertices)
            vertices += len(coords)
            points = []
            for i, point in enumerate(coords):
                if not all(map(math.isfinite, point)):
                    raise ValueError(f"POSITION vertex {i} must be finite, got {point}")
                transformed = tuple(sum(r * p for r, p in zip(row, point)) for row in matrix)
                if any(abs(v) > MAX_FLOAT for v in transformed):
                    raise ValueError(f"POSITION vertex {i} exceeds float32 range after transform")
                points.append(transformed)
            if "indices" in primitive:
                index = primitive["indices"]
                corners = elements(accessors, views, binary, index, False, MAX_INDICES - indices)
                restart = {5121: 255, 5123: 65535, 5125: 4294967295}[accessors[index]["componentType"]]
                ids = [i for i, in corners]
            else:
                ids, restart = range(len(points)), -1
            indices += len(ids)
            if indices > MAX_INDICES or len(ids) % 3:
                raise ValueError(f"expected a multiple of 3 indices, total at most {MAX_INDICES}, got {len(ids)}")
            for at, i in enumerate(ids):
                if i >= len(points) or i == restart:
                    raise ValueError(f"index {i} at corner {at}, expected 0..{len(points)-1} excluding restart")
                for axis, pos in enumerate(points[i]):
                    low[axis] = min(low[axis], pos)
                    high[axis] = max(high[axis], pos)
            for at in range(0, len(ids), 3):
                a, b, c = ids[at:at + 3]
                if degenerate(points[a], points[b], points[c]):
                    raise ValueError(f"degenerate triangle {at // 3} at vertices {a}, {b}, {c} after node transform")
        except ValueError as error:
            raise type(error)(f"primitive {number}: {error}") from error
    return vertices, indices // 3, tuple(b - a for a, b in zip(low, high))


def check_scale(size, targets):
    for axis, expected in targets.items():
        actual = size["XYZ".index(axis)]
        # The inclusive endpoints also get rounded when the exporter writes float32 positions.
        if abs(actual - expected) > (TOLERANCE + FLOAT32_EPSILON) * expected:
            raise ValueError(f"{axis} span {actual:.6g} m, expected {expected:g} m ±{TOLERANCE:.0%} from recipe")


def main():
    record = json.loads(read_file(FOLDER / "origins.json", MAX_MANIFEST_BYTES), object_pairs_hook=unique_fields,
                        parse_int=json_number, parse_float=json_number, parse_constant=json_number)
    if not isinstance(record, dict) or not isinstance(record.get("sha256"), dict):
        raise ValueError("origins.json requires a sha256 filename map")
    names = {name for name in record["sha256"] if name.lower().endswith(".glb")}
    if names != DIMENSIONS.keys():
        raise ValueError(f"missing origin or unknown dimensions for {sorted(names ^ DIMENSIONS.keys())}")
    failures = 0
    for name, targets in DIMENSIONS.items():
        try:
            vertices, triangles, size = measure(read_file(FOLDER / name, MAX_FILE_BYTES))
            check_scale(size, targets)
            spans = " × ".join(f"{v:.6g}" for v in size)
            unknown = "".join(axis for axis in "XYZ" if axis not in targets)
            note = f", no target for {unknown}" if unknown else ""
            print(f"{name}: {vertices} vertices, {triangles} triangles, XYZ {spans} m, checked {''.join(targets)}{note}")
        except (OSError, ValueError, RecursionError) as error:
            status = "unsupported" if isinstance(error, Unsupported) else "failed"
            print(f"{name}: {status}: {error}", file=sys.stderr)
            failures += 1
    return int(failures > 0)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, RecursionError) as error:
        sys.exit(f"cannot read cowboy mesh list: {error}")
