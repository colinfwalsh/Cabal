#!/usr/bin/env python3
"""Check every tick of three minutes of Load-bearing without drawing.

    python3 scripts/check_demo_replay.py ./cabal
    python3 scripts/check_demo_replay.py ./cabal --threads 8
    python3 scripts/check_demo_replay.py ./cabal --timing
    python3 scripts/check_demo_replay.py ./cabal --write  # after an intentional change
"""
import argparse
import hashlib
import math
from pathlib import Path

from check_demo import Course, Engine, HASH_EVERY, shift_times

TICKS = 10_800
THREADS = (1, 2, 4, 8, 14)
REFERENCE = Path(__file__).resolve().parents[1] / "tests/determinism/load_bearing.txt"


def replay(binary, course, threads, samples=None):
    """Group all ticks into one digest per second to keep the reference small."""
    blocks = []
    digest = hashlib.sha256()
    count = 0
    engine = Engine(binary, threads)
    try:
        # Keep simulating the reinforced mill after the last recorded input.
        for count, (tick, answer, spent) in enumerate(course.play(engine, 1, until=TICKS), 1):
            if tick != count:
                raise SystemExit(f"--threads {threads}: expected course tick {count}, got {tick}")
            if answer["problems"]:
                raise SystemExit(f"--threads {threads}, course tick {tick}: {answer['problems']}")
            if samples is not None:
                samples.append((answer["tick"], spent))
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


def report_timing(course, samples):
    """Report a single play, including the quiet ticks after the last shot."""
    if len(samples) != TICKS:
        raise SystemExit(f"Expected {TICKS} timing samples, got {len(samples)}")
    times, ordinary, rewinds = [], [], []
    before = 0
    for tick, (simulation, seconds) in enumerate(samples, 1):
        if seconds is None or not math.isfinite(seconds) or seconds < 0:
            raise SystemExit(f"Invalid timing at course tick {tick}: {seconds}")
        times.append(seconds * 1000)
        group = ordinary if simulation == before + 1 else rewinds
        group.append((times[-1], tick))
        before = simulation

    # Only the recorded course has shot numbers. Use the same charge as check_demo.
    _, falling = shift_times(course, times, [step for step in ordinary if step[1] <= course.ticks])

    def peak(name, steps):
        if not steps:
            raise SystemExit(f"No {name} timing samples")
        ms, tick = max(steps)
        return f"{name} {ms:.3f} ms at {tick}"

    missed = sum(ms > 12 for ms, _ in ordinary)
    late = sum(ms > 16.6 for ms, _ in rewinds)
    collapse = [step for step in falling if course.shot(step[1]) == "4"]
    replayed = [step for step in falling if course.shot(step[1]) == "5"]
    print(f"  Timing {'FAILED' if missed or late else 'OK'}, {peak('worst step', ordinary + rewinds)}")
    print(f"  {peak('ordinary', ordinary)}, {missed}/{len(ordinary)} over 12 ms")
    print(f"  {peak('rewind', rewinds)}, {late}/{len(rewinds)} over 16.6 ms")
    print(f"  {peak('collapse', collapse)}, {peak('replay', replayed)}")
    return missed == late == 0


def time_replays(binary, course, expected):
    print("Headless sim.step wall times including hashes, one thread. Positions are course ticks. No rendered frames.")
    failed = 0
    for run in range(1, 6):
        print(f"Run {run}/5", flush=True)
        samples = []
        compare(expected, replay(binary, course, 1, samples), 1)
        print(f"  Replay OK for {TICKS:,} ticks")
        if not report_timing(course, samples):
            failed += 1
    if failed:
        print(f"Timing FAILED in {failed}/5 runs. All five replays matched.")
        raise SystemExit(3)
    print("Timing and replay OK in all five runs")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("binary")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--threads", type=int, choices=THREADS, help="check a single thread count")
    mode.add_argument("--timing", action="store_true", help="time five fresh one-thread replays, exit 3 for missed budgets")
    mode.add_argument("--write", action="store_true", help="replace the reference only if all five runs agree")
    args = parser.parse_args()
    course = Course()
    if course.ticks > TICKS:
        parser.error(f"the story takes {course.ticks} ticks, exceeding the {TICKS}-tick replay")
    expected = None if args.write else REFERENCE.read_text().splitlines()
    if args.timing:
        return time_replays(args.binary, course, expected)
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
