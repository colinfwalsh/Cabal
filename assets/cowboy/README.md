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
