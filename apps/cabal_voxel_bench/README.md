# Checking room loads

This opt-in CPU diagnostic compares the load verdict used by `voxel.check` with what happens when the room carries its own weight. From the repository root with Blood on PATH, dependencies fetched and Python 3 installed, run

```sh
mkdir -p build
blood build cabal_voxel_bench.main --release --lto full -o build/cabal_voxel_bench
python3 scripts/voxel_rooms.py build/cabal_voxel_bench
```

The script uses only the standard library and the [checked-in reference](../../scripts/voxel_rooms_422d39e.json). Add `--save build/room-results` to write exact JSON inputs and raw rows to a new directory. IDs start at zero in each set. Run `python3 scripts/test_voxel_rooms.py` and `blood test apps/cabal_voxel_bench -k 'room boxes'` for quick checks.

## Reading the comparison

Each row names the version providing the report and the version providing the forward steps. **Use `run/old` to compare changes against a fixed target.** `old/old` gives the starting point at `422d39e`. `run/run` checks agreement within the supplied build. The five outcome columns describe the steps. A false overload predicts failure in a room that settles cleanly or with wear alone. A false sound verdict predicts that a room stands when it cracks or sheds material.

Each case starts in its own grounded 3 × 3 × 3 chunk volume with 100 mm voxels and the common materials. No external weights, edits or moving bodies are involved. The benchmark calls `load_report_under` with five listed joints and checks for loose parts. It rejects oversized or loose structures and checks the world hash after each query. Under those conditions the RPC calls the room sound when the peak load is at most 1,000 thousandths of the limit.

The simulation stops on the first crack, split or settlement within 400 `load_step` calls. A split includes fragments and takes precedence over a crack in the same step. A crack includes unlisted cracks. A later split after a recorded crack is unknown. `wear` means settlement with some joint wear and no crack. `clean` means settlement without wear. A `timeout` is inconclusive and excluded from both error counts.

| Set | Seed | Rooms | Layouts | False overloads at 422d39e → a8f51ff |
| --- | --- | ---: | --- | ---: |
| new | `0x422d39e` | 2,000 | One or two floors, with or without a post | 11 → 3 |
| held | `0x7ce8700` | 1,000 | Shifted or transposed layouts, offset posts and mixed floors | 2 → 2 |
| extra | `0xc04861f` | 2,000 | Smaller asymmetric layouts, some partial-depth posts | 13 → 0 |

All 1,753 rooms with damage at `422d39e` were flagged by both builds. These samples exercise specific geometries. The third set was chosen to probe smaller rooms after the two misses in the second set exceeded the retry budget. The earlier historical 2,000 rooms with 41–43 misses could not be reconstructed. See [known limits](../../docs/STATUS.md#known-limits).

## Reproducibility

The [generator](../../scripts/voxel_rooms.py) preserves the order of draws from Python's seeded `random.Random`. The script checks the reference and each generated JSON file by SHA-256. Each batch must return one result per case in order and match the digest of the ordered initial world hashes. An input, format or alignment error exits nonzero. A normal run reports differences without imposing a pass threshold.

The benchmark subcommand `rooms` takes UTF-8 JSON on standard input, up to 256 KiB and 1–2,000 rooms. A room contains 1–6 boxes in fill order. A box is `[x0,y0,z0,x1,y1,z1,material]` with integer voxel coordinates from 0 through 96, nonempty ranges, exclusive upper corners and material 1, 2, 3, 4 or 6. Each output line gives ID, peak in thousandths, joints over limit, total joints, report nanoseconds, outcome, tick, cumulative worn entries, initial hash and final hash. The reported times sum only the load queries in one pass. They exclude room construction, loose queries and simulation. Repeat runs for timing work.

The reference stores one letter per room in order. Lowercase means sound and uppercase means overloaded. The letters c, w, k, s and t denote clean, wear, crack, split and timeout. To **verify the reference** with history available, build the same benchmark against an exported copy of the old engine. In Bash with the normal dependencies already fetched, run

```bash
mkdir -p build
ref=$(mktemp -d build/room-reference.XXXXXX)
git archive 422d39e pkg apps package.lock workspace.blood | tar -x -C "$ref"
cp apps/cabal_voxel_bench/src/{main,rooms}.blood "$ref/apps/cabal_voxel_bench/src/"
mkdir "$ref/.blood"
cp -R .blood/pkgs "$ref/.blood/"
(cd "$ref" && blood build cabal_voxel_bench.main --release --lto full -o cabal_voxel_bench)
python3 scripts/voxel_rooms.py "$ref/cabal_voxel_bench" --verify-reference
```

This checks the letters and the SHA-256 digest of all nine non-timing fields per set, separated by single spaces with a newline after each case. It never updates the reference.
