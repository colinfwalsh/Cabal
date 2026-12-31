#!/usr/bin/env python3
"""Check Load-bearing's four asset directories offline without running any generators."""

import json
import os
from pathlib import Path
import struct

from audit_assets import MAX_MANIFEST_BYTES, MAX_SOURCE_BYTES, MIT_SHA256, read_file, unique_fields, verified

ROOT = Path(__file__).resolve().parents[1]
GAME = "examples/load_bearing"
MILLHANDS = "examples/millhands"
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_GLB_JSON_BYTES = 256 * 1024

LOOK = GAME + "/make_look.py"
SOUNDS = GAME + "/make_sounds.py"
FIGURES = MILLHANDS + "/make_figures.py"
MILL_SOUNDS = MILLHANDS + "/make_sounds.py"

# Reviewed outputs of the generators. Keep this independent of both the directory
# listing and the hashes so dropping a file and its record together still fails.
MODELS = """barrel beams cart charge charge_lit clock_face clouds door fence fence_across gate gate_across
            hammer_handle hammer_head lamp lamp_lit land millstone shutter shutter_across trees_far trees_near
            village weeds""".split()
SURFACES = "brick brick_broken crate gravel iron_plate meadow planks plaster setts stone timber trees".split()
OUTPUTS = {
    LOOK: ({f"models/{name}.glb" for name in MODELS}
           | {f"textures/{name}{suffix}.png" for name in SURFACES for suffix in ("", "_normal")}
           | {"textures/dial.png"}),
    SOUNDS: {f"sounds/{name}.wav" for name in "bell clang door_opens door_shuts fuse hum knock switch wind".split()},
    MILL_SOUNDS: {"sounds/horn.wav", "sounds/press.wav"},
    FIGURES: {f"figures/{name}.glb" for name in "carter clerk hand packer smith spinner stoker weaver".split()},
}
SOURCES = set(OUTPUTS) | {GAME + "/look.py", "examples/mill/make_textures.py", "examples/walker/make_figure.py"}
EVIDENCE = {"tool": "Python 3", "repository_licence": "MIT", "repository_notice": "LICENSE",
            "copied_figures_from": MILLHANDS + "/figures"}


def exact_keys(record, expected, where):
    if not isinstance(record, dict):
        raise ValueError(f"{where} must be an object")
    if record.keys() != expected:
        raise ValueError(f"{where}: missing {sorted(expected - record.keys())}, "
                         f"unexpected {sorted(record.keys() - expected)}")


def directory(path):
    if path.is_symlink() or not path.is_dir():
        raise ValueError(f"{path}: expected a directory, no symlinks")
    return path


def inventory(game):
    for folder in ("figures", "models", "sounds", "textures"):
        missing = {name for group in OUTPUTS.values() for name in group if name.startswith(folder + "/")}
        # Stop at the first unexpected entry. No recursion or unbounded directory list.
        with os.scandir(directory(game / folder)) as entries:
            for entry in entries:
                name = folder + "/" + entry.name
                if name not in missing:
                    raise ValueError(f"unexpected {name!r}, expected only reviewed generator outputs")
                if not entry.is_file(follow_symlinks=False):
                    raise ValueError(f"{name}: expected a regular file, no symlinks or subdirectories")
                missing.remove(name)
        if missing:
            raise ValueError(f"missing files under {game}: {sorted(missing)}")


def check_generator(name, data, generator):
    if len(data) < 20 or data[:4] != b"glTF" or data[16:20] != b"JSON":
        raise ValueError(f"{name}: expected a GLB with a JSON chunk")
    size = struct.unpack_from("<I", data, 12)[0]
    if size > min(len(data) - 20, MAX_GLB_JSON_BYTES):
        raise ValueError(f"{name}: JSON length {size} exceeds file or {MAX_GLB_JSON_BYTES} bytes")
    try:
        doc = json.loads(data[20:20 + size].decode("utf-8"), object_pairs_hook=unique_fields)
    except (ValueError, RecursionError) as error:
        raise ValueError(f"{name}: invalid GLB JSON: {error}") from error
    asset = doc.get("asset") if isinstance(doc, dict) else None
    actual = asset.get("generator") if isinstance(asset, dict) else None
    if actual != generator:
        raise ValueError(f"{name}: asset.generator is {actual!r}, expected {generator}")


def audit(root):
    examples = directory(root / "examples")
    game = directory(examples / "load_bearing")
    millhands = directory(examples / "millhands")
    for folder in (examples / "walker", examples / "mill", millhands / "figures", millhands / "sounds"):
        directory(folder)

    # Only constants from the reviewed inventory are used to open files.
    record = json.loads(read_file(game / "origins.json", MAX_MANIFEST_BYTES).decode("utf-8"),
                        object_pairs_hook=unique_fields)
    exact_keys(record, set(EVIDENCE) | {"source_sha256", "outputs"}, "origins.json")
    for key, expected in EVIDENCE.items():
        if record[key] != expected:
            raise ValueError(f"{key} is {record[key]!r}, expected {expected!r}")
    exact_keys(record["source_sha256"], SOURCES, "source_sha256")
    outputs = record["outputs"]
    exact_keys(outputs, set(OUTPUTS), "outputs")
    for generator, names in OUTPUTS.items():
        exact_keys(outputs[generator], names, generator)

    inventory(game)
    verified(root / "LICENSE", MAX_MANIFEST_BYTES, MIT_SHA256)
    for name in sorted(SOURCES):
        verified(root / name, MAX_SOURCE_BYTES, record["source_sha256"][name])
    for generator, names in OUTPUTS.items():
        for name in sorted(names):
            digest = outputs[generator][name]
            data = verified(game / name, MAX_FILE_BYTES, digest)
            if generator in (FIGURES, MILL_SOUNDS):
                # Shift.prepare copies figures, but synthesizes the horn and press anew.
                verified(millhands / name, MAX_FILE_BYTES, digest)
            if name.endswith(".glb"):
                check_generator(name, data, generator)
            elif name.endswith(".png") and not data.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError(f"{name}: expected a PNG signature")
            elif name.endswith(".wav") and (data[:4] != b"RIFF" or data[8:12] != b"WAVE"):
                raise ValueError(f"{name}: expected a RIFF/WAVE signature")
            if name == "models/door.glb":
                timber = verified(game / "textures/timber.png", MAX_FILE_BYTES, outputs[LOOK]["textures/timber.png"])
                if timber not in data:
                    raise ValueError(f"{name}: expected the embedded textures/timber.png from make_look.py")
    return sum(map(len, OUTPUTS.values()))


if __name__ == "__main__":
    try:
        total = audit(ROOT)
    except (OSError, ValueError, RecursionError) as error:
        raise SystemExit(f"Load-bearing asset audit failed: {error}")
    print(f"Checked {total} Load-bearing assets, {len(SOURCES)} source files and the repository MIT notice.")
