#!/usr/bin/env python3
"""Check a local asset pack against the exact filenames the packager will use.

    python3 scripts/audit_assets.py PACK FILE [FILE ...]
    scripts/build-cowboy-mac-app.sh --audit-only
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

ROOT = Path(__file__).resolve().parent.parent
MAX_MANIFEST_BYTES = 64 * 1024
MAX_SOURCE_BYTES = 1024 * 1024
MAX_ASSET_BYTES = 16 * 1024 * 1024
MAX_ASSETS = 256
# The repository's reviewed MIT notice, including its copyright line.
MIT_SHA256 = "4919e4a213a63fbfd2794b2ea2f17f46079a2180c549b37ecee37a9b2bc605df"


def unique_fields(pairs):
    fields = {}
    for name, value in pairs:
        if name in fields:
            raise ValueError(f"duplicate field {name!r}, use each name once")
        fields[name] = value
    return fields


def read_file(path, limit):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{path}: expected a regular file, no symlinks")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"{path}: exceeds {limit} bytes")
    return data


def verified(path, limit, digest):
    if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError(f"{path}: expected 64 lowercase sha256 digits, got {digest!r}")
    data = read_file(path, limit)
    actual = hashlib.sha256(data).hexdigest()
    if digest != actual:
        raise ValueError(f"{path}: sha256 is {actual}, expected {digest}")
    return data


def check_baku(name, data, recipe):
    if name.endswith(".png"):
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError(f"{name}: expected a PNG image")
        frame = re.search(r"ba\.render\.frame\(\{\s*path:\s*`\$\{ROOT\}/([^`]+)`", recipe)
        if not frame or frame[1] != name or 'render.engine = "CYCLES"' not in recipe:
            raise ValueError(f"{name}: missing Cycles output in source")
        return
    if f'"{name}"' not in recipe or "ba.export.glb(" not in recipe:
        raise ValueError(f"{name}: missing GLB export in source")
    if len(data) < 20 or data[:4] != b"glTF" or data[16:20] != b"JSON":
        raise ValueError(f"{name}: expected a GLB with a JSON chunk")
    size = struct.unpack_from("<I", data, 12)[0]
    if size > len(data) - 20:
        raise ValueError(f"{name}: JSON chunk of {size} bytes exceeds file length")
    doc = json.loads(data[20:20 + size], object_pairs_hook=unique_fields)
    asset = doc.get("asset") if isinstance(doc, dict) else None
    if not isinstance(asset, dict) or asset.get("generator") != "Baku native glTF exporter":
        raise ValueError(f"{name}: expected Baku native glTF exporter in asset.generator")


def audit(root, pack, inputs):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", pack):
        raise ValueError(f"unsafe pack name {pack!r}, expected one directory under assets")
    folder = root / "assets" / pack
    if folder.parent.is_symlink() or folder.is_symlink():
        raise ValueError(f"{folder}: asset directories must not be symlinks")
    record = json.loads(read_file(folder / "origins.json", MAX_MANIFEST_BYTES).decode("utf-8"),
                        object_pairs_hook=unique_fields)
    fields = {"source", "source_sha256", "tool", "licence", "licence_file", "may_redistribute", "sha256"}
    if not isinstance(record, dict):
        raise ValueError("origins.json must contain one object")
    if record.keys() != fields:
        raise ValueError(f"origins.json: missing {sorted(fields - record.keys())}, "
                         f"unexpected {sorted(record.keys() - fields)}")
    if record["licence"] != "MIT" or record["licence_file"] != "LICENSE":
        raise ValueError(f"licence {record['licence']!r} in {record['licence_file']!r}: "
                         "expected the repository MIT notice in LICENSE")
    if record["may_redistribute"] is not True:
        raise ValueError(f"may_redistribute must be true to package these files, got {record['may_redistribute']!r}")
    verified(root / "LICENSE", MAX_MANIFEST_BYTES, MIT_SHA256)

    source = record["source"]
    if not isinstance(source, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,127}\.mjs", source):
        raise ValueError(f"unsafe source {source!r}, expected a local .mjs filename")
    recipe = verified(folder / source, MAX_SOURCE_BYTES, record["source_sha256"]).decode("utf-8")
    if record["tool"] != "Baku / Blender 5.3" or record["tool"] not in recipe:
        raise ValueError(f"tool {record['tool']!r} must match Baku / Blender 5.3 in {source}")

    hashes = record["sha256"]
    if not isinstance(hashes, dict) or not 1 <= len(hashes) <= MAX_ASSETS:
        raise ValueError(f"sha256 must map 1 to {MAX_ASSETS} filenames to their hashes")
    if not 1 <= len(inputs) <= MAX_ASSETS:
        raise ValueError(f"expected 1 to {MAX_ASSETS} packaging inputs, got {len(inputs)}")
    for name in [*hashes, *inputs]:
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,127}\.(glb|png)", name):
            raise ValueError(f"unsafe asset {name!r}, expected a local .glb or .png filename")
    if len(set(inputs)) != len(inputs):
        raise ValueError("duplicate packaging input, list each file once")
    if set(inputs) != hashes.keys():
        raise ValueError(f"packaging inputs and origins.json disagree on {sorted(set(inputs) ^ hashes.keys())}")

    # A new mesh or image needs review even before someone adds it to the copy loop.
    for path in folder.iterdir():
        if pack == "cowboy" and path.name == "contact_sheet.png":
            continue
        if path.suffix.lower() in (".glb", ".png") and path.name not in hashes:
            raise ValueError(f"unlisted {path.name!r}, check the packaging inputs and origins.json")
    for name, digest in hashes.items():
        data = verified(folder / name, MAX_ASSET_BYTES, digest)
        check_baku(name, data, recipe)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pack")
    parser.add_argument("inputs", nargs="+")
    args = parser.parse_args()
    try:
        audit(ROOT, args.pack, args.inputs)
    except (OSError, ValueError, RecursionError) as error:
        raise SystemExit(f"asset audit failed for {args.pack}: {error}")
    print(f"Checked {len(args.inputs)} assets in {args.pack} against origins.json and the repository MIT notice.")
