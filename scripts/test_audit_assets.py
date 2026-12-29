#!/usr/bin/env python3
"""Offline tests for the High Noon Cabal package preflight. No build tools needed."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
BUILD = "scripts/build-cowboy-mac-app.sh"
PACK = "assets/cowboy"


class PackageTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.folder = self.root / PACK
        self.folder.mkdir(parents=True)
        for pattern in ("*.glb", "*.png", "*.mjs", "origins.json"):
            for source in (ROOT / PACK).glob(pattern):
                shutil.copyfile(source, self.folder / source.name)
        self.manifest = self.folder / "origins.json"
        self.record = json.loads(self.manifest.read_text())
        shutil.copyfile(ROOT / "LICENSE", self.root / "LICENSE")
        lib = self.root / "scripts/lib"
        lib.mkdir(parents=True)
        for script in (BUILD, "scripts/audit_assets.py"):
            shutil.copyfile(ROOT / script, self.root / script)
        # Stop at the very first build step, even if the preflight is missing.
        (lib / "mac-app.sh").write_text('find_blood() { echo "reached build" >&2; exit 88; }\n')
        self.marker = self.root / "dist/HighNoonCabal.app/existing"
        self.marker.parent.mkdir(parents=True)
        self.marker.write_text("keep")

    def preflight(self, *args):
        return subprocess.run(["bash", self.root / BUILD, *args], cwd=self.root,
                              capture_output=True, text=True, timeout=5)

    def rejected(self, message):
        run = self.preflight()
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertIn("asset audit failed", run.stderr)
        self.assertIn(message, run.stderr)
        self.assertNotIn("Traceback", run.stderr)
        self.assertEqual(self.marker.read_text(), "keep")

    def test_real_pack(self):
        run = self.preflight("--audit-only")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("Checked 9 assets", run.stdout)
        self.assertEqual(self.marker.read_text(), "keep")
        self.assertEqual(self.preflight().returncode, 88)

    def test_unlisted_mesh(self):
        (self.folder / "new.glb").write_text("unlisted")
        self.rejected("new.glb")

    def test_packager_requests_another_image(self):
        build = self.root / BUILD
        build.write_text(build.read_text().replace("ICON_FILE=hero_cycles.png", "ICON_FILE=contact_sheet.png"))
        self.rejected("contact_sheet.png")

    def test_missing_files(self):
        for name in ("origins.json", "hero_cycles.png", "revolver.glb", self.record["source"]):
            with self.subTest(name=name):
                path = self.folder / name
                path.rename(self.root / name)
                self.rejected(name)
                (self.root / name).rename(path)

    def test_tamper(self):
        for path in (self.folder / "hero_cycles.png", self.folder / "ruby_bottle.glb",
                     self.folder / self.record["source"], self.root / "LICENSE"):
            with self.subTest(path=path):
                original = path.rename(self.root / "original")
                path.write_text("substitute")
                self.rejected(f"{path.name}: sha256")
                original.replace(path)

    def test_rehashed_recipe_still_needs_to_name_the_render(self):
        path = self.folder / self.record["source"]
        path.write_text(path.read_text().replace("hero_cycles.png", "other.png"))
        self.record["source_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        self.manifest.write_text(json.dumps(self.record))
        self.rejected("hero_cycles.png: missing Cycles output")

    def test_missing_or_extra_origin(self):
        for name in ("hero_cycles.png", "revolver.glb"):
            with self.subTest(name=name):
                hashes = self.record["sha256"].copy()
                del hashes[name]
                self.manifest.write_text(json.dumps(dict(self.record, sha256=hashes)))
                self.rejected(name)
        self.record["sha256"]["extra.glb"] = "0" * 64
        self.manifest.write_text(json.dumps(self.record))
        self.rejected("extra.glb")

    def test_malformed_manifest(self):
        for data, message in (("{", "line 1"), ("[]", "object"), ("{}", "missing"),
                              ('{"tool":"a","tool":"b"}', "duplicate field"),
                              ('{"sha256":{"a.glb":"x","a.glb":"y"}}', "duplicate field"),
                              (" " * 65537, "exceeds")):
            with self.subTest(message=message):
                self.manifest.write_text(data)
                self.rejected(message)

    def test_origin_fields(self):
        for key, value, message in (
            ("licence", "unknown", "licence"), ("licence_file", "../LICENSE", "licence"),
            ("tool", "unverified", "tool"), ("source", "../other.mjs", "unsafe source"),
            ("source_sha256", None, "sha256"), ("unexpected", True, "unexpected"),
            ("may_redistribute", False, "may_redistribute"), ("may_redistribute", 1, "may_redistribute"),
            ("may_redistribute", "true", "may_redistribute"), ("sha256", [], "sha256"),
        ):
            with self.subTest(key=key, value=value):
                self.manifest.write_text(json.dumps({**self.record, key: value}))
                self.rejected(message)

    def test_unsafe_paths(self):
        for name in ("../a.glb", "/a.glb", "a/b.glb", r"a\b.glb", ".glb", "a\x00.glb"):
            with self.subTest(name=name):
                self.manifest.write_text(json.dumps(dict(self.record, sha256={name: "0" * 64})))
                self.rejected("unsafe asset")

    def test_symlink_even_with_correct_bytes(self):
        for path in (self.manifest, self.folder / "ruby_bottle.glb", self.folder / self.record["source"]):
            with self.subTest(path=path):
                original = path.rename(self.root / "original")
                path.symlink_to(original)
                self.rejected("symlinks")
                original.replace(path)

    def test_pack_directory_symlink(self):
        outside = self.folder.rename(self.root / "outside")
        self.folder.symlink_to(outside)
        self.rejected("symlinks")

    def test_malformed_or_stale_digest(self):
        for digest in (None, "garbage", "0" * 64):
            with self.subTest(digest=digest):
                self.record["sha256"]["revolver.glb"] = digest
                self.manifest.write_text(json.dumps(self.record))
                self.rejected("revolver.glb")


if __name__ == "__main__":
    unittest.main()
