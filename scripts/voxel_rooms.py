#!/usr/bin/env python3
"""Measure the grounded-room sample against the forward simulation at 422d39e."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random
import re
import subprocess

REFERENCE = Path(__file__).with_name("voxel_rooms_422d39e.json")
REFERENCE_SHA256 = "64baee2f5dce422caa5d188d1d74a1d62a6d4961b26042f8db19eb14d1979910"
SETS = {"new": (0x422D39E, 2000), "held": (0x7CE8700, 1000), "extra": (0xC04861F, 2000)}
MATERIALS = [1, 2, 3, 4, 6]
# Lowercase means the report called the room sound. The letter records the forward outcome.
CODES = {"clean": "c", "wear": "w", "crack": "k", "split": "s", "timeout": "t"}


def room(r, i, held):
    """One or two floors with or without a central post. Preserve the study's draw order."""
    length, wall, floor = r.randint(32, 94), r.randint(3, 9), r.randint(12, 38)
    depth, slab, rise = r.randint(6, 27), r.randint(2, 12), r.randint(1, 11)
    material = r.choice(MATERIALS)
    z = r.randrange(33 - depth) if held else 2
    top = floor + (r.randint(15, 34) if i % 2 else 0)
    boxes = [[x, 0, z, x + wall, top + rise, z + depth, 1] for x in (0, length - wall)]
    if i % 4 >= 2:
        side = r.randint(2, 7)
        x = r.randint(wall + 1, length - wall - side - 1) if held else (length - side) // 2
        width = min(depth, r.randint(2, 9))
        start = z + (depth - width) // 2
        boxes.append([x, 0, start, x + side, top, start + width, 1])
    boxes.append([wall, floor, z, length - wall, floor + slab, z + depth, material])
    if i % 2:
        boxes.append([wall, top, z, length - wall, top + slab, z + depth,
                      r.choice(MATERIALS) if held else material])
    return boxes


def smaller_room(r, i):
    length, left, right = r.randint(26, 75), r.randint(3, 9), r.randint(3, 9)
    depth, floor = r.randint(4, 18), r.randint(8, 31)
    z = r.randrange(33 - depth)
    material, slab = r.choice(MATERIALS), r.randint(2, 10)
    boxes = [[0, 0, z, left, floor + r.randint(1, 12), z + depth, 1],
             [length - right, 0, z, length, floor + r.randint(1, 12), z + depth, 1]]
    if i % 3 == 0:
        x = r.randint(left + 1, length - right - 5)
        boxes.append([x, 0, z, x + 4, floor, z + min(depth, 5), 1])
    boxes.append([left, floor, z, length - right, floor + slab, z + depth, material])
    return boxes


def fixtures(name):
    seed, count = SETS[name]
    r = random.Random(seed)
    lines = []
    for i in range(count):
        boxes = smaller_room(r, i) if name == "extra" else room(r, i, name == "held")
        if (name == "held" and i % 2 == 0) or (name == "extra" and i % 2):
            boxes = [[z, y, x, z1, y1, x1, m] for x, y, z, x1, y1, z1, m in boxes]
        lines.append(json.dumps(boxes))
    return ("[\n" + ",\n".join(lines) + "\n]\n").encode("ascii")


def check_digest(label, data, expected):
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise ValueError(f"{label} SHA-256 mismatch, got {actual}, expected {expected}")


def samples():
    text = REFERENCE.read_text(encoding="ascii")
    check_digest(REFERENCE.name, text.encode("ascii"), REFERENCE_SHA256)
    reference = json.loads(text)
    for name, (_, count) in SETS.items():
        ref = reference[name]
        codes = "".join(ref["cases"])
        if len(codes) != count or not set(codes.lower()) <= set(CODES.values()):
            raise ValueError(f"{name} needs {count} reference cases")
        data = fixtures(name)
        check_digest(name + " fixtures", data, ref["fixture_sha256"])
        yield name, ref, codes, data


def parse_rows(output, count, ref, verify):
    lines = output.decode("ascii").splitlines()
    if len(lines) != count:
        raise ValueError(f"expected {count} results, got {len(lines)}")
    worlds, results, codes = [], [], []
    elapsed = 0
    for i, line in enumerate(lines):
        fields = line.split()
        if len(fields) != 10 or fields[0] != str(i):
            raise ValueError(f"expected ten fields for room {i}, got {line[:120]!r}")
        outcome, before, after = fields[5], fields[8], fields[9]
        numbers = fields[1:5] + fields[6:8]
        if (outcome not in CODES or any(not re.fullmatch(r"vox1:[0-9a-f]{32}", h) for h in (before, after))
                or any(not n.isdecimal() or len(n) > 20 or int(n) >= 2**64 for n in numbers)):
            raise ValueError(f"invalid result for room {i}: {line[:120]!r}")
        peak, over, joints, ns, ticks, worn = map(int, numbers)
        if (peak > 1_000_000 or over > joints or (over == 0) != (peak <= 1000)
                or not 1 <= ticks <= 400 or (outcome == "timeout" and ticks != 400)
                or (outcome == "wear" and not worn) or (outcome == "clean" and worn)):
            raise ValueError(f"inconsistent result for room {i}: {line[:120]!r}")
        code = CODES[outcome]
        codes.append(code if peak <= 1000 else code.upper())
        elapsed += ns
        worlds.append(before + "\n")
        results.append(" ".join(fields[:4] + fields[5:]) + "\n")
    check_digest("ordered initial world hashes", "".join(worlds).encode(), ref["worlds_sha256"])
    if verify:
        check_digest("422d39e results", "".join(results).encode(), ref["results_sha256"])
        if "".join(codes) != "".join(ref["cases"]):
            raise ValueError("verdict or outcome differs from 422d39e")
    return "".join(codes), elapsed


def misses(predictions, truth):
    # A timeout supplies neither a success nor a failure.
    if len(predictions) != len(truth):
        raise ValueError("prediction and outcome counts differ")
    overloaded, sound = [], []
    for i, (prediction, actual) in enumerate(zip(predictions, truth)):
        if prediction.isupper() and actual.lower() in "cw":
            overloaded.append(i)
        if prediction.islower() and actual.lower() in "ks":
            sound.append(i)
    return overloaded, sound


def summary(name, old, now):
    for version, predictions, truth in (("old/old", old, old), ("run/old", now, old), ("run/run", now, now)):
        over, sound = misses(predictions, truth)
        counts = Counter(truth.lower())
        cells = "".join(f"{counts[c]:8}" for c in CODES.values())
        print(f"{name:6} {version:14}{cells}{len(over):12}{len(sound):12}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path, help="release cabal_voxel_bench executable")
    parser.add_argument("--verify-reference", action="store_true", help="require the original 422d39e results")
    parser.add_argument("--save", type=Path, help="new directory for exact fixtures and raw results")
    args = parser.parse_args()
    name = "setup"
    try:
        batches = list(samples())
        if args.save:
            args.save.mkdir(parents=True)
        comparisons = []
        for name, ref, old, data in batches:
            result = subprocess.run([args.binary.resolve(), "rooms"], input=data, capture_output=True)
            if result.returncode:
                raise ValueError(f"benchmark exited {result.returncode}: {result.stderr.decode(errors='replace').strip()}")
            now, ns = parse_rows(result.stdout, len(old), ref, args.verify_reference)
            comparisons.append((name, old, now, ns))
            if args.save:
                (args.save / (name + ".json")).write_bytes(data)
                (args.save / (name + ".log")).write_bytes(result.stdout)
    except (OSError, ValueError) as error:
        parser.error(f"{name}: {error}")
    print("old = 422d39e, run = supplied binary")
    print("set    report/steps     clean    wear   crack   split timeout  false over false sound")
    for name, old, now, _ in comparisons:
        summary(name, old, now)
    summary("total", "".join(x[1] for x in comparisons), "".join(x[2] for x in comparisons))
    for name, old, now, ns in comparisons:
        over, sound = misses(now, old)
        print(f"{name} run/old false overload IDs {over}, false sound IDs {sound}, reports {ns / 1e6:.3f} ms")
    if args.verify_reference:
        print("All 5000 non-timing results match 422d39e.")


if __name__ == "__main__":
    main()
