#!/usr/bin/env python3
"""Compare B8, B1 and B9 in two fresh release builds. See docs/STATUS.md."""

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CASES = {"B8": ["B8a", "B8b"], "B1": ["B1"], "B9": ["B9"]}
COUNTS = ("bodies", "awake", "contact_pairs", "warmup_ticks", "ticks")


def build(revision, directory, side, env):
    # Reuse the path, never the previous build's Blood store or output file.
    src = directory / "src"
    src.mkdir()
    archive = subprocess.check_output(
        ["git", "archive", revision, "apps", "pkg", "workspace.blood", "package.lock"], cwd=ROOT
    )
    subprocess.run(["tar", "-xf", "-"], cwd=src, input=archive, check=True)
    if (src / "package.lock").read_bytes() != (ROOT / "package.lock").read_bytes():
        raise ValueError(f"{revision} needs a different package.lock. Compare revisions using the checkout's lock.")
    shutil.copytree(ROOT / ".blood/pkgs", src / ".blood/pkgs")
    subprocess.run(["blood", "build", "cabal_bench.main", "--release", "-o", "cabal_bench"],
                   cwd=src, env=env, check=True)
    binary = directory / side / "cabal_bench"
    binary.parent.mkdir()
    (src / "cabal_bench").rename(binary)
    shutil.rmtree(src)
    return binary


def validate(report, case, runs, reference):
    rows = report["rows"]
    if report["unit"] != "ms" or [r["key"] for r in rows] != CASES[case]:
        raise ValueError(f"expected {CASES[case]} in ms, got {report}")
    for row in rows:
        key = row["key"]
        if row["runs_agree"] is not True or type(row["runs"]) is not int or row["runs"] != runs:
            raise ValueError(f"{key} expected {runs} agreeing runs, got {row}")
        if not re.fullmatch("[0-9a-f]{64}", row["hash"]):
            raise ValueError(f"{key} invalid hash {row['hash']!r}")
        for field in COUNTS:
            if type(row[field]) is not int or row[field] < 0:
                raise ValueError(f"{key} invalid {field} {row[field]!r}")
        if type(row["sleeping_on"]) is not bool:
            raise ValueError(f"{key} invalid sleeping_on {row['sleeping_on']!r}")
        move = row["largest_move_m"]
        if type(move) not in (int, float) or not math.isfinite(move) or move < 0:
            raise ValueError(f"{key} invalid largest_move_m {move!r}")
        for field in ("average_ms", "worst_ms"):
            time = row[field]
            if type(time) not in (int, float) or not math.isfinite(time) or time <= 0:
                raise ValueError(f"{key} invalid {field} {time!r}")
        for field in (*COUNTS, "hash", "sleeping_on", "largest_move_m"):
            expected = reference.setdefault((key, field), row[field])
            if row[field] != expected:
                raise ValueError(f"{key} {field} changed from {expected} to {row[field]}")
    return rows


def launch(binary, case, threads, runs, env):
    # Keep the same relative path without rewriting either executable between launches.
    cmd = ["./cabal_bench", "speed", "--only", case, "--threads", str(threads), "--runs", str(runs), "--json"]
    return json.loads(subprocess.check_output(cmd, cwd=binary.parent, env=env))


def compare(binaries, pairs, env, log):
    reference = {}
    print("Runs 1 = fresh process, 5 = fastest of five in one process")
    print("case threads runs pairs median A/B (ms), median paired change (all, A first, B first), p95 A/B (ms)")
    for case in CASES:
        for threads in (1, 8):
            for runs in ([1, 5] if case == "B8" else [1]):
                results = []
                for i in range(pairs):
                    pair = {}
                    for side in ("AB" if i % 2 == 0 else "BA"):
                        report = launch(binaries[side], case, threads, runs, env)
                        print(json.dumps(dict(pair=i + 1, side=side, case=case, threads=threads, runs=runs,
                                              report=report)), file=log)
                        try:
                            pair[side] = validate(report, case, runs, reference)
                        except (KeyError, ValueError, TypeError) as error:
                            label = f"{case}, {threads} threads, {runs} runs, pair {i + 1}, {side}"
                            raise ValueError(f"{label}: {error}") from error
                    results.append(pair)
                for j, key in enumerate(CASES[case]):
                    ab = [(p["A"][j]["average_ms"], p["B"][j]["average_ms"]) for p in results]
                    changes = [(b / a - 1) * 100 for a, b in ab]
                    change = statistics.median(changes)
                    a_first = statistics.median(changes[::2])
                    b_first = statistics.median(changes[1::2])
                    a, b = map(sorted, zip(*ab))
                    p95 = math.ceil(0.95 * pairs) - 1
                    print(f"{key} {threads} {runs} {pairs} {statistics.median(a):.4f} / {statistics.median(b):.4f}"
                          f" {change:+.2f}% {a_first:+.2f}% {b_first:+.2f}% {a[p95]:.4f} / {b[p95]:.4f}", flush=True)
    for key in ("B8a", "B8b", "B1", "B9"):
        print(key, reference[key, "hash"], "bodies", reference[key, "bodies"],
              "awake", reference[key, "awake"], "pairs", reference[key, "contact_pairs"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before")
    parser.add_argument("after")
    parser.add_argument("--pairs", type=int, default=10, help="even number per setting, 2 to 100")
    args = parser.parse_args()
    if not 2 <= args.pairs <= 100 or args.pairs % 2:
        parser.error(f"--pairs must be even and between 2 and 100, got {args.pairs}")
    if not (ROOT / ".blood/pkgs").is_dir():
        parser.error("missing .blood/pkgs, run blood pkg fetch first")
    env = os.environ.copy()
    for key in ("BLOOD_DB", "CABAL_GPU", "CABAL_SPEAKERS"):
        env.pop(key, None)
    try:
        version = subprocess.check_output(["blood", "--version"], env=env, text=True).strip()
        print(version)
        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / "build") as tmp:
            binaries = {}
            metadata = {"blood": version}
            for side, rev in zip("AB", (args.before, args.after)):
                commit = subprocess.check_output(
                    ["git", "rev-parse", "--verify", "--end-of-options", rev + "^{commit}"],
                    cwd=ROOT, text=True).strip()
                binaries[side] = build(commit, Path(tmp), side, env)
                digest = hashlib.sha256(binaries[side].read_bytes()).hexdigest()
                print(side, commit, "executable SHA256", digest)
                metadata[side] = dict(commit=commit, sha256=digest)
            with tempfile.NamedTemporaryFile("w", dir=ROOT / "build", prefix="physics-",
                                             suffix=".jsonl", delete=False) as log:
                print("Raw results", log.name)
                print(json.dumps(metadata), file=log)
                compare(binaries, args.pairs, env, log)
    except (OSError, subprocess.CalledProcessError, KeyError, TypeError, ValueError) as error:
        parser.error(f"comparison failed ({error})")


if __name__ == "__main__":
    main()
