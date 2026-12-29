#!/usr/bin/env python3
"""Measure the 900-tick rewind window on a one-thread release CLI.

    blood build cabal_cli.main --release -o build/cabal_cli
    python3 scripts/check_rewind.py build/cabal_cli [another-build]
    python3 scripts/check_rewind.py --mill build/cabal_cli
    python3 scripts/check_rewind.py --ticks build/old build/cabal_cli

For each build start a fresh engine per scene. The 5,000 named entities
include either 1,000 or 5,000 separated boxes falling freely under gravity.
Measure the live heap with the history and immediately after releasing it
(macOS heap where available). This process delta includes allocator rounding
and other live changes. RSS can retain freed pages and is reported separately.
Times include JSON RPC, both hashes and pipe round trip.
With --mill, sample the last 900 ticks ending on a checkpoint in shot 4
of Load-bearing instead. Each restore must match both original hashes.
With --ticks, compare two builds on ordinary steps without history and
on repeated captures of one checkpoint. No restores run in this mode.
"""

import argparse
import hashlib
import random
import statistics
import time

from check_demo import Course, Engine


def scene(awake):
    entities = []
    for i in range(5000):
        pos = dict(x=2 * (i % 100), y=1500, z=2 * (i // 100))
        entity = dict(id=dict(index=i, generation=0), name=dict(name=f"Box {i}"),
                      transform=dict(position=pos), hierarchy={})
        if i < awake:
            entity.update(rigid_body={}, collider={})
        entities.append(entity)
    return dict(format="cabal.game", version=2, world=dict(entities=entities))


def hashes(result):
    return result["world_hash"], result["physics_hash"]


def compare_ticks(binaries, awake):
    """Alternate launch order across trials and call order within each pair."""
    steps = ("sim.step", dict(ticks=30), 28)
    captures = ("sim.keep_states", dict(every=30), 48)
    samples = {steps[0]: [], captures[0]: []}
    for trial in range(4):
        engines = []
        try:
            for path in (binaries[::-1] if trial % 2 else binaries):
                engines.append(Engine(path))
            if trial % 2:
                engines.reverse()
            for engine in engines:
                engine.call("scene.load", scene=scene(awake))
                engine.call("sim.step", ticks=60)
            for method, params, calls in (steps, captures):
                for i in range(calls):
                    replies, times = [None, None], [0, 0]
                    for j in (i % 2, 1 - i % 2):
                        start = time.perf_counter_ns()
                        replies[j] = engines[j].call(method, **params)
                        times[j] = (time.perf_counter_ns() - start) / 1e6 / params.get("ticks", 1)
                    assert replies[0] == replies[1], (method, awake, trial, i)
                    samples[method].append(times)
        finally:
            for engine in engines:
                engine.end()
    for method, pairs in samples.items():
        before, after = (statistics.median(column) for column in zip(*pairs))
        ratio = statistics.median(b / a for a, b in pairs)
        print(f"awake={awake} {method} pairs={len(pairs)} median_ms={before:.4f} -> {after:.4f} "
              f"median_paired_change={100 * (ratio - 1):+.2f}%", flush=True)


def mill_history(engine):
    course = Course()
    end = max(tick for name, tick in course.shots if name.startswith("4:"))
    end -= end % 30
    start = end - 900
    expected = {}
    for tick, result, _ in course.play(engine, 30, until=end):
        if tick == start:
            engine.call("sim.keep_states", every=30)
        if tick >= start and tick % 30 == 0:
            assert result["tick"] == tick
            expected[tick] = hashes(result)
    assert list(expected) == list(range(start, end + 1, 30))
    return expected


def box_history(call, awake):
    call("scene.load", scene=scene(awake))
    call("sim.keep_states", every=30)
    status = call("engine.status")
    assert status["physics_body_count"] == awake and status["entity_count"] == 5000
    expected = {0: hashes(status)}
    for tick in range(30, 901, 30):
        expected[tick] = hashes(call("sim.step", ticks=30))
    saved = call("scene.save")["scene"]["world"]["entities"]
    assert sum(e.get("rigid_body", {}).get("linear_vel", {}).get("y", 0) < -1 for e in saved) == awake
    return expected


def run(binary, awake):
    engine = Engine(binary)
    call = engine.call
    try:
        expected = mill_history(engine) if awake is None else box_history(call, awake)
        history = call("sim.list_states")
        ticks = [s["tick"] for s in history["states"]]
        assert history["every"] == 30 and history["max_ticks"] == 900 and history["max_bytes"] == 268435456
        assert ticks and ticks == list(expected)[-len(ticks):]
        assert sum(s["bytes"] for s in history["states"]) == history["bytes"] <= 268435456
        times = []
        rng = random.Random(17)
        trials = ticks + rng.choices(ticks, k=100 - len(ticks))
        rng.shuffle(trials)
        if awake is None:
            # sim.list_states includes the current tick. Finish on the original
            # tick so the complete reply must match, including the byte counts.
            last = trials.index(ticks[-1])
            trials[last], trials[-1] = trials[-1], trials[last]
        for tick in trials:
            start = time.perf_counter_ns()
            result = call("sim.rewind", tick=tick)
            times.append((time.perf_counter_ns() - start) / 1e6)
            assert hashes(result) == expected[tick] and result["tick"] == tick
        # The boxes need no player inputs. Replay from the oldest checkpoint.
        if awake is not None:
            restored = call("sim.rewind", tick=ticks[0])
            assert hashes(restored) == expected[ticks[0]]
            for tick in ticks[1:]:
                replayed = call("sim.step", ticks=30)
                assert hashes(replayed) == expected[tick]
        assert call("sim.list_states") == history
        full, rss = engine.memory()
        call("sim.keep_states", every=0)
        empty, _ = engine.memory()
        delta = full - empty if None not in (full, empty) else Engine.no_count or "unavailable"
        digest = hashlib.sha256(str(expected).encode()).hexdigest()
        label = "load-bearing" if awake is None else f"awake={awake}"
        print(f"{binary} {label} states={len(ticks)} seconds={(ticks[-1] - ticks[0]) / 60:g} "
              f"counted={history['bytes']} heap_delta={delta} rss={rss} "
              f"restore_ms median={statistics.median(times):.3f} max={max(times):.3f} "
              f"over_frame={sum(t > 1000/60 for t in times)}/100 hashes={digest}", flush=True)
        return expected
    finally:
        engine.end()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--mill", action="store_true", help="measure restores throughout the first mill collapse")
    mode.add_argument("--ticks", action="store_true", help="compare time per tick and per capture across two builds")
    parser.add_argument("binary", nargs="+")
    args = parser.parse_args()
    if args.ticks and len(args.binary) != 2:
        parser.error("--ticks requires two binaries, previous and current")
    for count in ([None] if args.mill else [1000, 5000]):
        if args.ticks:
            compare_ticks(args.binary, count)
            continue
        results = [run(binary, count) for binary in args.binary]
        assert all(result == results[0] for result in results)
