#!/usr/bin/env python3
"""Exercise the offline audit in a temporary copy, without executing the recipes."""

import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest

import audit_load_bearing as check


class OriginTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.game = self.root / check.GAME
        self.manifest = self.game / "origins.json"
        paths = {"LICENSE", check.GAME + "/origins.json"} | check.SOURCES
        for generator, outputs in check.OUTPUTS.items():
            paths.update(check.GAME + "/" + name for name in outputs)
            if generator in (check.FIGURES, check.MILL_SOUNDS):
                paths.update(check.MILLHANDS + "/" + name for name in outputs)
        for name in paths:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(check.ROOT / name, path)
        self.record = json.loads(self.manifest.read_text())

    def rejected(self, reason):
        with self.assertRaisesRegex(ValueError, reason):
            check.audit(self.root)

    def rejected_record(self, reason):
        self.manifest.write_text(json.dumps(self.record))
        self.rejected(reason)

    def test_real_assets(self):
        self.assertEqual(check.audit(check.ROOT), 68)
        self.assertEqual(check.audit(self.root), 68)

    def test_missing_asset_even_without_record(self):
        name = "models/gate.glb"
        (self.game / name).unlink()
        self.rejected("missing.*" + name)
        del self.record["outputs"][check.LOOK][name]
        self.rejected_record("missing.*" + name)

    def test_unexpected_entries(self):
        for name in ("models/other.glb", "textures/.hidden", "sounds/readme.txt", "figures/nested"):
            with self.subTest(name=name):
                path = self.game / name
                if name.endswith("nested"):
                    path.mkdir()
                else:
                    path.touch()
                self.rejected("unexpected.*" + name)
                if path.is_dir():
                    path.rmdir()
                else:
                    path.unlink()

    def test_missing_original_or_helper_record(self):
        (self.root / "examples/millhands/figures/carter.glb").unlink()
        self.rejected("millhands/figures/carter.glb")
        del self.record["source_sha256"]["examples/mill/make_textures.py"]
        self.rejected_record("missing.*make_textures.py")

    def test_changed_assets_and_inputs(self):
        for name in ("models/clock_face.glb", "textures/dial.png", "sounds/bell.wav", "figures/hand.glb",
                     "../millhands/figures/smith.glb", "../millhands/sounds/press.wav",
                     "make_look.py", "../mill/make_textures.py", "../walker/make_figure.py", "../../LICENSE"):
            with self.subTest(name=name):
                path = (self.game / name).resolve()
                saved = path.rename(self.root / "original")
                path.write_bytes(b"substitute")
                self.rejected(f"{path.name}: sha256")
                saved.replace(path)

    def test_unsafe_paths(self):
        for name in ("../models/gate.glb", "/tmp/file", "figures/sub/a.glb", "textures/a\0.png", r"sounds\a.wav"):
            with self.subTest(name=name):
                group = self.record["outputs"][check.LOOK]
                group[name] = "0" * 64
                self.rejected_record("unexpected")
                del group[name]
        self.record["source_sha256"]["../../outside.py"] = "0" * 64
        self.rejected_record("source_sha256.*unexpected")

    def test_symlinks_even_when_bytes_match(self):
        for path in (self.game / "origins.json", self.game / "sounds/hum.wav", self.game / "figures",
                     self.root / "examples/millhands/figures", self.root / "examples/millhands",
                     self.root / "examples/walker/make_figure.py", self.root / "examples", self.root / "LICENSE"):
            with self.subTest(path=path):
                original = path.rename(self.root / "original")
                path.symlink_to(original)
                self.rejected("symlinks")
                path.unlink()
                original.rename(path)

    def test_changed_evidence(self):
        for key, value in (("tool", "unknown"), ("repository_licence", "CC0"), ("repository_notice", "../LICENSE"),
                           ("copied_figures_from", "examples/load_bearing/figures")):
            with self.subTest(key=key):
                old = self.record[key]
                self.record[key] = value
                self.rejected_record(key)
                self.record[key] = old

    def test_wrong_generator_for_sound(self):
        groups = self.record["outputs"]
        groups[check.SOUNDS]["sounds/horn.wav"] = groups[check.MILL_SOUNDS].pop("sounds/horn.wav")
        self.rejected_record("unexpected.*horn.wav")

    def test_generator_tag_after_rehash(self):
        name = "models/gate.glb"
        data = (self.game / name).read_bytes().replace(b"make_look.py", b"fake_look.py")
        (self.game / name).write_bytes(data)
        self.record["outputs"][check.LOOK][name] = hashlib.sha256(data).hexdigest()
        self.rejected_record("gate.glb.*asset.generator")

    def test_rehashed_wrong_format(self):
        for source, name, kind in ((check.LOOK, "textures/dial.png", "PNG"), (check.SOUNDS, "sounds/hum.wav", "WAVE")):
            with self.subTest(name=name):
                path = self.game / name
                original = path.read_bytes()
                path.write_bytes(b"")
                self.record["outputs"][source][name] = hashlib.sha256(b"").hexdigest()
                self.rejected_record(f"{name}.*{kind}")
                path.write_bytes(original)
                self.record["outputs"][source][name] = hashlib.sha256(original).hexdigest()

    def test_rehashed_timber_must_still_match_door(self):
        name = "textures/timber.png"
        data = (self.game / "textures/crate.png").read_bytes()
        (self.game / name).write_bytes(data)
        self.record["outputs"][check.LOOK][name] = hashlib.sha256(data).hexdigest()
        self.rejected_record("door.glb.*timber.png")

    def test_malformed_or_missing_records(self):
        for text, message in (("{", "line 1"), ("[]", "object"), ("{}", "missing"),
                              ('{"outputs":{"x":1,"x":2}}', "duplicate field"),
                              (" " * (check.MAX_MANIFEST_BYTES + 1), "exceeds")):
            with self.subTest(message=message):
                self.manifest.write_text(text)
                self.rejected(message)
        for digest in (None, 5, "short", "0" * 64):
            with self.subTest(digest=digest):
                self.record["outputs"][check.SOUNDS]["sounds/fuse.wav"] = digest
                self.rejected_record("fuse.wav.*sha256")
        self.manifest.unlink()
        self.rejected("origins.json")

    def test_size_limits(self):
        with (self.game / "sounds/bell.wav").open("wb") as stream:
            stream.truncate(check.MAX_FILE_BYTES + 1)
        self.rejected("bell.wav.*exceeds")
        header = b"glTF" + bytes(8) + b"\xff" * 4 + b"JSON"
        with self.assertRaisesRegex(ValueError, "JSON length"):
            check.check_generator("large.glb", header, check.LOOK)


if __name__ == "__main__":
    unittest.main()
