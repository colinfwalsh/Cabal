# High Noon Cabal asset origins

Run the macOS packaging preflight from the repository root with Python 3 and Bash.
It works offline and stops before looking for Blood or touching the app bundle.

```sh
scripts/build-cowboy-mac-app.sh --audit-only
python3 scripts/test_audit_assets.py
```

[origins.json](origins.json) records one shared origin for the eight GLBs and
`hero_cycles.png`. Each key in `sha256` names one file and inherits the source,
tool, licence and redistribution fields. The packager uses the PNG for
`icon.png` and, when available, `AppIcon.icns`. The Blender scene, contact
sheet and its cell data stay outside the bundle.

## Evidence and limits

- Commit `f08e45db66e9ac8f30d0178cef627aa40a5ed2dd` added the nine files and
  [their recipe](build_cowboy_assets.mjs) on 23 December 2026. The nine files
  still match that commit. The recipe builds geometry and materials, lists the
  eight exports and renders the scene in Cycles. Commit `b04d374` changed how
  the recipe takes its output directory. `source_sha256` identifies the
  **current** recipe. The recipe in the first commit had SHA-256
  `f53d7d36ba50c695475e27078007c62db56bb33967963a7138d847bc114a77e7`.
- The recipe and first commit identify Baku and Blender 5.3. Each GLB names
  `Baku native glTF exporter` in `asset.generator`. The PNG has no tool tag.
  Its attribution comes from the recipe and commit. The exact Baku release,
  Blender patch version, individual asset authorship, prompt and seed are
  unverified. The commit identifies who checked in the files.
- `MIT` and `may_redistribute` refer to the project's [licence declaration](../../README.md#license)
  and [MIT notice](../../LICENSE). [Third-party notices](../../THIRD_PARTY_NOTICES.md)
  list no separate terms for these files. The packager includes the notice in
  `Resources/LICENSE`. There is no independent per-asset rights statement in
  the repository. The audit checks the recorded basis for redistribution and
  byte identity. It cannot establish authorship or clear additional rights.

## Updating a pack

The packager passes the exact filenames it uses to
`python3 scripts/audit_assets.py PACK FILE [FILE ...]`. The checker reads
`assets/PACK/origins.json`, checks the local recipe and repository notice,
and compares the requested set with the digest keys. It also flags any other
GLB or PNG in this directory except `contact_sheet.png`. Paths must be plain
lowercase filenames without symlinks. This first checker supports flat packs
from the same Baku and Blender pipeline under the repository MIT notice.

Review the source, tool and licence evidence before committing any new hashes.
Use `shasum -a 256` on the reviewed files. Update the packaging list and
manifest together, then run both commands above. This check covers the macOS
bundle inputs at preflight time. Keep them unchanged during the build.

## Geometry and scale

Run these independent checks from the repository root with Python 3.9 or later.

```sh
python3 scripts/check_cowboy_meshes.py
python3 scripts/test_cowboy_meshes.py
```

The first command reads the eight GLBs listed in the manifest without checking
their hashes. It reports position counts, triangle counts and the spans of
referenced vertices along X, Y and Z in metres. It reads the actual positions
even if the accessor declares different bounds. A failure names the file and,
for bad geometry, the zero-based primitive and offending vertex, corner or
triangle. Other files still get checked. Unsupported layouts also return a
nonzero exit status. The second command plants defects in memory. It shrinks
and stretches each axis of each real model by 20% in separate tests.

The [recipe](build_cowboy_assets.mjs) builds the models with Z up and exports
them with Y up before staging the scene. Blender X, Z and negative Y become
glTF X, Y and Z respectively. The table gives the 24 recipe targets in metres,
rounded for display. The checker uses the 10% tolerance proposed in the
[content research](../../docs/research/characters-and-content.md#how-an-agent-judges-its-content).

| Model | X | Y | Z | Recipe evidence |
| --- | ---: | ---: | ---: | --- |
| Desert mesa | 12.90403 | 4.80 | 12.47761 | `Mesa_Butte` profile from 0 to 4.8 with radial wobble |
| Emerald bottle | 0.0864 | 0.376 | 0.0864 | Label radius 0.0432 and top of wax seal |
| Revolver | 0.050 | 0.17924 | 0.36176 | Recoil shield diameter, front sight to butt cap, muzzle crown to butt cap |
| Ruby bottle | 0.136 | 0.332 | 0.136 | Glass radius 0.068 and top of stopper |
| Saguaro cactus | 1.425 | 3.20 | 0.44 | Vertical arm centres and radii, trunk height and maximum radius 0.22 |
| Saloon barrel | 0.62 | 0.90 | 0.62 | Body radius 0.31 and top of profile |
| Timber fence | 4.60 | 1.02 | 0.28 | Top rail length, outer post heights and bracket depth |
| Whiskey bottle | 0.0984 | 0.345 | 0.0984 | Label radius 0.0492 and top of cork |

The mesa targets use all 28 angular samples on each of the 11 rings.
`mesa_dimensions` applies the 0.12 wobble from `buildLatheObject` before
taking the difference between the largest and smallest projections on each
horizontal axis. The cactus width runs from the outer edge of the left
vertical arm (−0.62 − 0.115) to that of the right arm (0.58 + 0.11).

For the revolver, `revolver_dimensions` projects the front sight and butt cap
half-sizes at their rotations of 0.22 and 0.46 radians about X. The cap sets
both the bottom and the rear. The muzzle extends half its 0.009 m depth beyond
its centre at 0.242 m. These are nominal spans before bevelling. Faceting
also makes the recoil shield and cactus arms slightly narrower than their
nominal diameters.

The fence shelf sits at 1.00 m and the outer posts extend 0.02 m higher.
Bottle heights include the closures and use the profile coordinates instead
of the rounded comments.

The checker handles one scene, one static root mesh node and one embedded
buffer. It applies the linear part of the column-major matrix or the node's
scale and quaternion rotation. Translation cancels from sizes and edges.
It checks every float32 position for finiteness and accepts triangle lists
with implicit indices or unsigned 8-, 16- or 32-bit indices. It flags a
triangle when twice its area is at most 10⁻¹² times its longest squared edge.
It does not validate closed surfaces, winding, materials, seams or placement.

Each file is limited to 2 MiB including at most 64 KiB of JSON, 256 accessors,
256 buffer views, 32 primitives, 32,768 positions and 98,304 triangle corners.
Repeated references count against the same limits. Hierarchies, sparse data,
compressed geometry, animation, skins and morph targets are unsupported.
