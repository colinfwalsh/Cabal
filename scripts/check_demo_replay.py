#!/usr/bin/env python3
"""Check every tick of three minutes of Load-bearing without drawing.

    python3 scripts/check_demo_replay.py ./cabal
    python3 scripts/check_demo_replay.py ./cabal --threads 8
    python3 scripts/check_demo_replay.py ./cabal --write  # after an intentional change
"""
import argparse
import hashlib
from pathlib import Path

from check_demo import Course, Engine, HASH_EVERY

TICKS = 10_800
THREADS = (1, 2, 4, 8, 14)
REFERENCE = Path(__file__).resolve().parents[1] / "tests/determinism/load_bearing.txt"


def replay(binary, course, threads):
    """Group all ticks into one digest per second to keep the reference small."""
    blocks = []
    digest = hashlib.sha256()
    count = 0
    engine = Engine(binary, threads)
    try:
        # Keep simulating the reinforced mill after the last recorded input.
        for count, (tick, answer, _) in enumerate(course.play(engine, 1, until=TICKS), 1):
            if tick != count:
                raise SystemExit(f"--threads {threads}: expected course tick {count}, got {tick}")
            if answer["problems"]:
                raise SystemExit(f"--threads {threads}, course tick {tick}: {answer['problems']}")
            # The simulation tick moves backwards during the three rewinds.
            state = f"{tick} {answer['tick']} {answer['world_hash']} {answer['physics_hash']}\n"
            digest.update(state.encode("ascii"))
            if tick % HASH_EVERY == 0 or tick == TICKS:
                blocks.append(digest.hexdigest())
                digest = hashlib.sha256()
        if count != TICKS:
            raise SystemExit(f"--threads {threads}: expected {TICKS} ticks, got {count}")
        if engine.story("title") != "It holds":
            raise SystemExit(f"--threads {threads}: the reinforced mill did not finish the course")
    finally:
        engine.end()
    if engine.said().strip():
        raise SystemExit(f"--threads {threads}: unexpected engine output: {engine.said()[:300]}")
    return blocks


def compare(expected, actual, threads):
    if len(expected) != len(actual):
        raise SystemExit(f"--threads {threads}: expected {len(expected)} blocks, got {len(actual)}")
    for index, (want, got) in enumerate(zip(expected, actual)):
        if want != got:
            first = index * HASH_EVERY + 1
            raise SystemExit(f"--threads {threads}: first difference in course ticks "
                             f"{first}–{min(TICKS, first + HASH_EVERY - 1)}, expected {want}, got {got}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("binary")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--threads", type=int, choices=THREADS, help="check a single thread count")
    mode.add_argument("--write", action="store_true", help="replace the reference only if all five runs agree")
    args = parser.parse_args()
    course = Course()
    if course.ticks > TICKS:
        parser.error(f"the story takes {course.ticks} ticks, exceeding the {TICKS}-tick replay")
    expected = None if args.write else REFERENCE.read_text().splitlines()
    for threads in ([args.threads] if args.threads else THREADS):
        actual = replay(args.binary, course, threads)
        if expected is None:
            expected = actual
        else:
            compare(expected, actual, threads)
        print(f"--threads {threads}  {TICKS:,} course ticks, {len(actual)} blocks", flush=True)
    if args.write:
        REFERENCE.write_text("\n".join(expected) + "\n")
        print(f"Wrote {REFERENCE}")


if __name__ == "__main__":
    main()
